import os
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

np.random.seed(42)
os.makedirs("data", exist_ok=True)

N_TRADES = 10000
base_time = datetime(2026, 12, 5, 18, 0, 0)

# 1. Core Loan Ledger
trade_ids = [f"TRD-{100000 + i}" for i in range(N_TRADES)]
currencies = np.random.choice(["USD", "EUR", "GBP", "INR", "JPY"], size=N_TRADES, p=[0.45, 0.25, 0.15, 0.10, 0.05])
ratings = np.random.choice(["AAA", "AA", "A", "BBB", "BB", "B", None], size=N_TRADES, p=[0.15, 0.20, 0.25, 0.20, 0.10, 0.085, 0.015])
notionals = np.round(np.random.uniform(100_000, 5_000_000, size=N_TRADES), 2)

core_df = pd.DataFrame({
    "trade_id": trade_ids,
    "borrower_id": [f"BOR-{np.random.randint(1000, 3500)}" for _ in range(N_TRADES)],
    "notional_amount": notionals,
    "currency": currencies,
    "credit_rating": ratings,
    "booking_timestamp": [base_time - timedelta(minutes=np.random.randint(1, 180)) for _ in range(N_TRADES)]
})

# Inject 50 duplicate trade_id entries (Uniqueness Break)
duplicates = core_df.sample(50, random_state=42).copy()
core_df = pd.concat([core_df, duplicates], ignore_index=True)

# 2. Collateral Management DB
collateral_df = pd.DataFrame({
    "trade_id": trade_ids,
    "recorded_notional": notionals.copy(),
    "collateral_value": np.round(notionals * np.random.uniform(0.75, 1.15, size=N_TRADES), 2),
    "haircut_pct": np.random.choice([0.05, 0.10, 0.15, 0.25], size=N_TRADES),
    "pledge_status": "VERIFIED"
})

# Inject 150 missing collateral values (Completeness Break)
missing_idx = np.random.choice(N_TRADES, size=150, replace=False)
collateral_df.loc[missing_idx, "collateral_value"] = np.nan

# Inject 120 cross-system notional variances > 0.01% (Accuracy Break)
mismatch_idx = np.random.choice(N_TRADES, size=120, replace=False)
collateral_df.loc[mismatch_idx, "recorded_notional"] *= np.random.uniform(1.005, 1.04, size=120)

# 3. Market FX Feed (Timeliness Break on EUR & JPY)
fx_df = pd.DataFrame({
    "currency": ["USD", "EUR", "GBP", "INR", "JPY"],
    "fx_rate_to_usd": [1.0000, 1.0850, 1.2720, 0.0119, 0.0067],
    "feed_timestamp": [
        base_time - timedelta(minutes=10),
        base_time - timedelta(hours=14),  # Stale > 4 hrs
        base_time - timedelta(minutes=25),
        base_time - timedelta(minutes=15),
        base_time - timedelta(hours=9),   # Stale > 4 hrs
    ]
})

core_df.to_csv("data/core_loan_ledger.csv", index=False)
collateral_df.to_csv("data/collateral_db.csv", index=False)
fx_df.to_csv("data/market_fx_feed.csv", index=False)

print(f"[SUCCESS] Generated 3 banking ledgers in ./data/ ({len(core_df)} core records).")