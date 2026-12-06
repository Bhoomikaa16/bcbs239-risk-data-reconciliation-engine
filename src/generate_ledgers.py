"""Synthetic multi-ledger banking feed generator for BCBS 239 reconciliation testing.

Generates Core Loan Ledger, Collateral Management DB, and Market FX Feed with
deterministic data-quality, cross-ledger accuracy, FX SLA, collateral haircut,
and bi-directional referential integrity breaks.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for synthetic banking ledger generation."""
    parser = argparse.ArgumentParser(description="Generate multi-ledger BCBS 239 test feeds.")
    parser.add_argument("--n-trades", type=int, default=10_000, help="Number of unique base loans.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
    parser.add_argument(
        "--as-of",
        type=str,
        default="2026-12-05 18:00:00",
        help="Batch cutoff timestamp (YYYY-MM-DD HH:MM:SS).",
    )
    parser.add_argument("--out-dir", type=Path, default=Path("data"), help="Output directory for CSV feeds.")
    return parser.parse_args()


def generate_all_ledgers(
    n_trades: int = 10_000,
    seed: int = 42,
    as_of_str: str = "2026-12-05 18:00:00",
    out_dir: Path = Path("data"),
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate Core Loan Ledger, Collateral DB, and Market FX Feed CSVs."""
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    base_time = datetime.strptime(as_of_str, "%Y-%m-%d %H:%M:%S")

    # 1. Core Loan Ledger
    trade_ids = np.array([f"TRD-{100000 + i}" for i in range(n_trades)])
    currencies = rng.choice(["USD", "EUR", "GBP", "INR", "JPY"], size=n_trades, p=[0.45, 0.25, 0.15, 0.10, 0.05])
    ratings = rng.choice(
        ["AAA", "AA", "A", "BBB", "BB", "B", None],
        size=n_trades,
        p=[0.15, 0.20, 0.25, 0.20, 0.10, 0.085, 0.015],
    )
    notionals = np.round(rng.uniform(100_000, 5_000_000, size=n_trades), 2)
    borrowers = [f"BOR-{int(b)}" for b in rng.integers(1000, 3500, size=n_trades)]
    booking_ts = [base_time - timedelta(minutes=int(m)) for m in rng.integers(1, 180, size=n_trades)]

    core_df = pd.DataFrame(
        {
            "trade_id": trade_ids,
            "borrower_id": borrowers,
            "notional_amount": notionals,
            "currency": currencies,
            "credit_rating": ratings,
            "booking_timestamp": booking_ts,
        }
    )

    # C1 Break: Inject 50 duplicate trade_id bookings (40 exact + 10 value-divergent)
    dup_indices = rng.choice(n_trades, size=min(50, n_trades), replace=False)
    duplicates = core_df.iloc[dup_indices].copy().reset_index(drop=True)
    if len(duplicates) >= 10:
        duplicates.loc[:9, "notional_amount"] = np.round(duplicates.loc[:9, "notional_amount"] * 1.03, 2)
    core_df = pd.concat([core_df, duplicates], ignore_index=True)

    # 2. Collateral Management DB
    collateral_df = pd.DataFrame(
        {
            "trade_id": trade_ids,
            "recorded_notional": notionals.copy(),
            "collateral_value": np.round(notionals * rng.uniform(0.75, 1.15, size=n_trades), 2),
            "haircut_pct": rng.choice([0.05, 0.10, 0.15, 0.25], size=n_trades),
            "pledge_status": "VERIFIED",
        }
    )

    # C2 Break: Missing collateral values (150 trades) & unverified pledges (45 trades)
    missing_idx = rng.choice(n_trades, size=min(150, n_trades), replace=False)
    collateral_df.loc[missing_idx, "collateral_value"] = np.nan

    unverified_pool = np.setdiff1d(np.arange(n_trades), missing_idx)
    unverified_idx = rng.choice(unverified_pool, size=min(45, len(unverified_pool)), replace=False)
    collateral_df.loc[unverified_idx, "pledge_status"] = rng.choice(
        ["PENDING_LEGAL", "UNVERIFIED"], size=len(unverified_idx)
    )

    # C3 Break: Cross-ledger notional variances > 0.01% (120 trades)
    mismatch_idx = rng.choice(n_trades, size=min(120, n_trades), replace=False)
    collateral_df.loc[mismatch_idx, "recorded_notional"] = np.round(
        collateral_df.loc[mismatch_idx, "recorded_notional"] * rng.uniform(1.005, 1.04, size=len(mismatch_idx)), 2
    )

    # C5 Break (Referential Integrity): 15 Core trades missing in Collateral + 12 orphan Collateral pledges
    drop_from_col = rng.choice(n_trades, size=min(15, n_trades), replace=False)
    collateral_df = collateral_df.drop(index=drop_from_col).reset_index(drop=True)

    orphan_n = 12
    orphan_rows = pd.DataFrame(
        {
            "trade_id": [f"TRD-{999000 + i}" for i in range(orphan_n)],
            "recorded_notional": np.round(rng.uniform(250_000, 2_500_000, size=orphan_n), 2),
            "collateral_value": np.round(rng.uniform(200_000, 2_200_000, size=orphan_n), 2),
            "haircut_pct": rng.choice([0.05, 0.10, 0.15], size=orphan_n),
            "pledge_status": "VERIFIED",
        }
    )
    collateral_df = pd.concat([collateral_df, orphan_rows], ignore_index=True)

    # 3. Market FX Feed (EUR 14h & JPY 9h stale > 4h SLA, with realistic 3-sigma daily shocks)
    fx_df = pd.DataFrame(
        {
            "currency": ["USD", "EUR", "GBP", "INR", "JPY"],
            "fx_rate_to_usd": [1.0000, 1.0850, 1.2720, 0.0119, 0.0067],
            "fx_3sigma_shock_pct": [0.0000, 0.0250, 0.0280, 0.0320, 0.0350],
            "feed_timestamp": [
                base_time - timedelta(minutes=10),
                base_time - timedelta(hours=14),
                base_time - timedelta(minutes=25),
                base_time - timedelta(minutes=15),
                base_time - timedelta(hours=9),
            ],
        }
    )

    core_df.to_csv(out_dir / "core_loan_ledger.csv", index=False)
    collateral_df.to_csv(out_dir / "collateral_db.csv", index=False)
    fx_df.to_csv(out_dir / "market_fx_feed.csv", index=False)
    return core_df, collateral_df, fx_df


def main() -> None:
    """Generate synthetic feeds and print summary."""
    args = parse_args()
    core_df, col_df, fx_df = generate_all_ledgers(
        n_trades=args.n_trades,
        seed=args.seed,
        as_of_str=args.as_of,
        out_dir=args.out_dir,
    )
    print(
        f"[SUCCESS] Generated ledgers in {args.out_dir}: "
        f"core={len(core_df):,} rows, collateral={len(col_df):,} rows, fx={len(fx_df)} currencies."
    )


if __name__ == "__main__":
    main()
