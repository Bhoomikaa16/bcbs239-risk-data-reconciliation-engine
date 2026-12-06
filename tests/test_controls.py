"""Automated verification suite for BCBS 239 reconciliation controls and Basel RWA math."""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import load_workbook
import numpy as np
import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.control_engine import (
    export_excel_control_pack,
    generate_executive_commentary,
    run_reconciliation_controls,
)

SQL_DIR = ROOT_DIR / "sql"


def _write_fixture_csvs(
    data_dir: Path,
    core_rows: list[dict],
    col_rows: list[dict],
    fx_rows: list[dict],
) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(core_rows).to_csv(data_dir / "core_loan_ledger.csv", index=False)
    pd.DataFrame(col_rows).to_csv(data_dir / "collateral_db.csv", index=False)
    pd.DataFrame(fx_rows).to_csv(data_dir / "market_fx_feed.csv", index=False)


def test_c1_fx_conversion_and_divergent_duplicates(tmp_path: Path) -> None:
    """C1 must convert duplicate exposure to USD (not local JPY/EUR) and detect divergent notionals."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-1", "borrower_id": "BOR-1", "notional_amount": 1_000_000.0, "currency": "JPY", "credit_rating": "A", "booking_timestamp": "2028-03-15 09:50:00"},
            {"trade_id": "TRD-1", "borrower_id": "BOR-1", "notional_amount": 1_000_000.0, "currency": "JPY", "credit_rating": "A", "booking_timestamp": "2028-03-15 09:50:00"},
            {"trade_id": "TRD-2", "borrower_id": "BOR-2", "notional_amount": 100_000.0, "currency": "EUR", "credit_rating": "AA", "booking_timestamp": "2028-03-15 09:45:00"},
            {"trade_id": "TRD-2", "borrower_id": "BOR-2", "notional_amount": 110_000.0, "currency": "EUR", "credit_rating": "AA", "booking_timestamp": "2028-03-15 09:55:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-1", "recorded_notional": 1_000_000.0, "collateral_value": 1_000_000.0, "haircut_pct": 0.05, "pledge_status": "VERIFIED"},
            {"trade_id": "TRD-2", "recorded_notional": 110_000.0, "collateral_value": 110_000.0, "haircut_pct": 0.05, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "JPY", "fx_rate_to_usd": 0.0067, "fx_3sigma_shock_pct": 0.035, "feed_timestamp": "2028-03-15 09:50:00"},
            {"currency": "EUR", "fx_rate_to_usd": 1.0850, "fx_3sigma_shock_pct": 0.025, "feed_timestamp": "2028-03-15 09:50:00"},
        ],
    )
    res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    c1 = res["exceptions"].loc[res["exceptions"]["control_id"] == "BCBS-C1-UNIQUENESS"].set_index("trade_id")

    assert c1.loc["TRD-1", "direct_impact_at_risk_usd"] == pytest.approx(6_700.0, abs=1e-2)
    assert c1.loc["TRD-1", "issue_type"] == "Exact Duplicate Trade Booking"
    assert c1.loc["TRD-2", "direct_impact_at_risk_usd"] == pytest.approx(108_500.0, abs=1e-2)
    assert c1.loc["TRD-2", "issue_type"] == "Divergent Duplicate Trade Booking"


def test_duplicate_quarantine_prevents_downstream_double_counting(tmp_path: Path) -> None:
    """Downstream C2/C3/C4 must run on core_dedup so duplicate trades are never double-counted."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-DUP", "borrower_id": "BOR-1", "notional_amount": 500_000.0, "currency": "EUR", "credit_rating": None, "booking_timestamp": "2028-03-15 10:00:00"},
            {"trade_id": "TRD-DUP", "borrower_id": "BOR-1", "notional_amount": 500_000.0, "currency": "EUR", "credit_rating": None, "booking_timestamp": "2028-03-15 10:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-DUP", "recorded_notional": 500_000.0, "collateral_value": 500_000.0, "haircut_pct": 0.10, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "EUR", "fx_rate_to_usd": 1.10, "fx_3sigma_shock_pct": 0.025, "feed_timestamp": "2028-03-15 00:00:00"},
        ],
    )
    res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    exc = res["exceptions"]

    assert (exc["control_id"] == "BCBS-C1-UNIQUENESS").sum() == 1
    assert (exc["control_id"] == "BCBS-C2-COMPLETENESS").sum() == 1
    assert (exc["control_id"] == "BCBS-C4-TIMELINESS").sum() == 1


def test_bidirectional_orphan_detection(tmp_path: Path) -> None:
    """C5 must detect Core-missing-in-Collateral, Collateral-only orphans, and unmapped FX currencies."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-CORE-ONLY", "borrower_id": "BOR-1", "notional_amount": 100_000.0, "currency": "USD", "credit_rating": "A", "booking_timestamp": "2028-03-15 10:00:00"},
            {"trade_id": "TRD-NO-FX", "borrower_id": "BOR-2", "notional_amount": 200_000.0, "currency": "CHF", "credit_rating": "AA", "booking_timestamp": "2028-03-15 10:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-NO-FX", "recorded_notional": 200_000.0, "collateral_value": 200_000.0, "haircut_pct": 0.05, "pledge_status": "VERIFIED"},
            {"trade_id": "TRD-COL-ORPHAN", "recorded_notional": 300_000.0, "collateral_value": 250_000.0, "haircut_pct": 0.05, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "USD", "fx_rate_to_usd": 1.0, "fx_3sigma_shock_pct": 0.0, "feed_timestamp": "2028-03-15 09:50:00"},
        ],
    )
    res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    c5 = res["exceptions"].loc[res["exceptions"]["control_id"] == "BCBS-C5-REFERENTIAL"]
    assert set(c5["issue_type"]) == {"CORE_MISSING_IN_COLLATERAL", "COLLATERAL_ORPHAN_PLEDGE", "UNMAPPED_FX_CURRENCY"}


def test_multi_null_completeness_not_masked(tmp_path: Path) -> None:
    """A trade missing rating, collateral value, and verified pledge must trigger all 3 flags."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-MULTI", "borrower_id": "BOR-1", "notional_amount": 500_000.0, "currency": "USD", "credit_rating": None, "booking_timestamp": "2028-03-15 10:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-MULTI", "recorded_notional": 500_000.0, "collateral_value": np.nan, "haircut_pct": 0.10, "pledge_status": "PENDING_LEGAL"},
        ],
        fx_rows=[
            {"currency": "USD", "fx_rate_to_usd": 1.0, "fx_3sigma_shock_pct": 0.0, "feed_timestamp": "2028-03-15 09:55:00"},
        ],
    )
    res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    c2_issues = set(res["exceptions"].loc[res["exceptions"]["control_id"] == "BCBS-C2-COMPLETENESS", "issue_type"])
    assert c2_issues == {
        "Missing Credit Rating",
        "Missing Collateral Valuation",
        "Unverified Pledge Status (PENDING_LEGAL)",
    }


def test_dynamic_as_of_sla_and_bounded_fx_shock(tmp_path: Path) -> None:
    """C4 must use dynamic as_of timestamp and apply 3-sigma FX shock rather than 100% notional."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-USD", "borrower_id": "BOR-1", "notional_amount": 1_000_000.0, "currency": "USD", "credit_rating": "AAA", "booking_timestamp": "2028-06-01 12:00:00"},
            {"trade_id": "TRD-JPY", "borrower_id": "BOR-2", "notional_amount": 10_000_000.0, "currency": "JPY", "credit_rating": "AAA", "booking_timestamp": "2028-06-01 12:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-USD", "recorded_notional": 1_000_000.0, "collateral_value": 1_000_000.0, "haircut_pct": 0.05, "pledge_status": "VERIFIED"},
            {"trade_id": "TRD-JPY", "recorded_notional": 10_000_000.0, "collateral_value": 10_000_000.0, "haircut_pct": 0.05, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "USD", "fx_rate_to_usd": 1.0, "fx_3sigma_shock_pct": 0.0, "feed_timestamp": "2028-06-01 11:50:00"},
            {"currency": "JPY", "fx_rate_to_usd": 0.007, "fx_3sigma_shock_pct": 0.035, "feed_timestamp": "2028-06-01 02:00:00"},
        ],
    )
    res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    c4 = res["exceptions"].loc[res["exceptions"]["control_id"] == "BCBS-C4-TIMELINESS"]

    assert len(c4) == 1
    assert c4.iloc[0]["trade_id"] == "TRD-JPY"
    # Gross = 10M * 0.007 = $70,000; 3.5% shock = $2,450 (NOT $70,000)
    assert c4.iloc[0]["gross_notional_usd"] == pytest.approx(70_000.0, abs=1e-2)
    assert c4.iloc[0]["direct_impact_at_risk_usd"] == pytest.approx(2_450.0, abs=1e-2)


def test_book_tie_out_and_basel_rwa_math(tmp_path: Path) -> None:
    """Verify Net Unsecured EAD = max(0, Notional - Col*(1-Haircut)) and Basel III RWA math."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-A", "borrower_id": "BOR-1", "notional_amount": 1_000_000.0, "currency": "USD", "credit_rating": "A", "booking_timestamp": "2028-06-01 12:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-A", "recorded_notional": 1_000_000.0, "collateral_value": 800_000.0, "haircut_pct": 0.10, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "USD", "fx_rate_to_usd": 1.0, "fx_3sigma_shock_pct": 0.0, "feed_timestamp": "2028-06-01 11:55:00"},
        ],
    )
    res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    rwa = res["rwa"].iloc[0]

    # Effective collateral = 800k * 0.90 = 720k; Net EAD = 280k; RWA (50% for A) = 140k; CET1 8% = 11.2k
    assert rwa["effective_collateral_usd"] == pytest.approx(720_000.0, abs=1e-2)
    assert rwa["net_unsecured_ead_usd"] == pytest.approx(280_000.0, abs=1e-2)
    assert rwa["total_rwa_usd"] == pytest.approx(140_000.0, abs=1e-2)
    assert rwa["cet1_capital_8pct_usd"] == pytest.approx(11_200.0, abs=1e-2)


def test_attestation_gate_and_borrower_attribution(tmp_path: Path) -> None:
    """Attestation gate must return GREEN when clean and RED when P1 unrated/missing breaks exist."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-CLEAN", "borrower_id": "BOR-OK", "notional_amount": 1_000_000.0, "currency": "USD", "credit_rating": "AA", "booking_timestamp": "2028-06-01 12:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-CLEAN", "recorded_notional": 1_000_000.0, "collateral_value": 1_000_000.0, "haircut_pct": 0.05, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "USD", "fx_rate_to_usd": 1.0, "fx_3sigma_shock_pct": 0.0, "feed_timestamp": "2028-06-01 11:55:00"},
        ],
    )
    clean_res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    assert clean_res["attestation"]["reporting_gate_status"] == "GREEN - ATTESTED"
    assert clean_res["attestation"]["dq_pass_rate_pct"] == 100.0

    # Inject unrated trade -> triggers RED gate and exact 75% RW surcharge (150% vs 75%)
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-UNRATED", "borrower_id": "BOR-BAD", "notional_amount": 1_000_000.0, "currency": "USD", "credit_rating": None, "booking_timestamp": "2028-06-01 12:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-UNRATED", "recorded_notional": 1_000_000.0, "collateral_value": 800_000.0, "haircut_pct": 0.10, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "USD", "fx_rate_to_usd": 1.0, "fx_3sigma_shock_pct": 0.0, "feed_timestamp": "2028-06-01 11:55:00"},
        ],
    )
    red_res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    assert red_res["attestation"]["reporting_gate_status"] == "RED - REPORTING BLOCKED"
    assert red_res["attestation"]["rating_surcharge_rwa_usd"] == pytest.approx(280_000.0 * 0.75, abs=1e-2)
    assert "BOR-BAD" in set(red_res["borrowers"]["borrower_id"])


def test_excel_pack_and_executive_commentary(tmp_path: Path) -> None:
    """Exported multi-sheet Excel pack and DoD commentary must match attestation figures."""
    data_dir, out_dir = tmp_path / "data", tmp_path / "outputs"
    _write_fixture_csvs(
        data_dir,
        core_rows=[
            {"trade_id": "TRD-E1", "borrower_id": "BOR-E1", "notional_amount": 1_000_000.0, "currency": "USD", "credit_rating": None, "booking_timestamp": "2028-06-01 12:00:00"},
        ],
        col_rows=[
            {"trade_id": "TRD-E1", "recorded_notional": 1_000_000.0, "collateral_value": 800_000.0, "haircut_pct": 0.10, "pledge_status": "VERIFIED"},
        ],
        fx_rows=[
            {"currency": "USD", "fx_rate_to_usd": 1.0, "fx_3sigma_shock_pct": 0.0, "feed_timestamp": "2028-06-01 11:55:00"},
        ],
    )
    res = run_reconciliation_controls(data_dir=data_dir, sql_dir=SQL_DIR, out_dir=out_dir)
    trend = pd.DataFrame(
        [
            {"batch_date": "2028-05-31", "trades_processed": 1, "reporting_gate": "GREEN - ATTESTED", "p1_critical": 0, "p2_high": 0, "p3_medium": 0, "dq_pass_rate_pct": 100.0, "full_pass_rate_pct": 100.0, "total_rwa_b": 0.0002, "rating_surcharge_rwa_m": 0.0},
            {"batch_date": "2028-06-01", "trades_processed": 1, "reporting_gate": "RED - REPORTING BLOCKED", "p1_critical": 1, "p2_high": 0, "p3_medium": 0, "dq_pass_rate_pct": 0.0, "full_pass_rate_pct": 0.0, "total_rwa_b": 0.0004, "rating_surcharge_rwa_m": 0.21},
        ]
    )
    xlsx_path = export_excel_control_pack(out_dir=out_dir, results=res, trend_df=trend)
    md_path = generate_executive_commentary(out_dir=out_dir, results=res, trend_df=trend)

    wb = load_workbook(xlsx_path, read_only=True)
    assert set(wb.sheetnames) >= {
        "1_Executive_Gate",
        "2_Control_Summary",
        "3_Basel_RWA_CET1",
        "4_Owner_SLA_Queue",
        "5_Top20_Borrowers",
        "6_P1_Critical_Breaks",
        "7_DoD_Trend",
    }
    wb.close()

    md_text = md_path.read_text(encoding="utf-8")
    assert "RED - REPORTING BLOCKED" in md_text
    assert "Day-over-Day (DoD) Risk Movement" in md_text
