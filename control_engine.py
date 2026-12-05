import os
import sqlite3
import pandas as pd

os.makedirs("outputs", exist_ok=True)

def run_reconciliation_controls():
    conn = sqlite3.connect(":memory:")

    core_df = pd.read_csv("data/core_loan_ledger.csv")
    collateral_df = pd.read_csv("data/collateral_db.csv")
    fx_df = pd.read_csv("data/market_fx_feed.csv")

    core_df.to_sql("core_loan_ledger", conn, index=False, if_exists="replace")
    collateral_df.to_sql("collateral_db", conn, index=False, if_exists="replace")
    fx_df.to_sql("market_fx_feed", conn, index=False, if_exists="replace")

    exceptions = []

    # CONTROL C1: Uniqueness Check (Duplicate Trade IDs)
    q_dup = """
    SELECT trade_id, borrower_id, notional_amount, currency, COUNT(*) AS dup_count
    FROM core_loan_ledger
    GROUP BY trade_id
    HAVING COUNT(*) > 1
    """
    df_dup = pd.read_sql_query(q_dup, conn)
    for _, row in df_dup.iterrows():
        exceptions.append({
            "control_id": "BCBS-C1-UNIQUENESS",
            "trade_id": row["trade_id"],
            "severity": "P1 - CRITICAL",
            "issue_type": "Duplicate Trade Booking",
            "details": f"Trade ID repeated {row['dup_count']} times in Core Ledger",
            "exposure_at_risk_usd": round(row["notional_amount"], 2)
        })

    # CONTROL C2: Completeness Check (Missing Credit Rating or Collateral Value)
    q_comp = """
    SELECT c.trade_id, c.borrower_id, c.notional_amount, c.credit_rating,
           col.collateral_value, fx.fx_rate_to_usd
    FROM core_loan_ledger c
    LEFT JOIN collateral_db col ON c.trade_id = col.trade_id
    LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
    WHERE c.credit_rating IS NULL OR col.collateral_value IS NULL
    """
    df_comp = pd.read_sql_query(q_comp, conn)
    for _, row in df_comp.iterrows():
        usd_val = row["notional_amount"] * row["fx_rate_to_usd"]
        missing_field = "credit_rating" if pd.isna(row["credit_rating"]) else "collateral_value"
        severity = "P1 - CRITICAL" if (missing_field == "credit_rating" or usd_val > 1_000_000) else "P2 - HIGH"
        exceptions.append({
            "control_id": "BCBS-C2-COMPLETENESS",
            "trade_id": row["trade_id"],
            "severity": severity,
            "issue_type": f"Missing Mandatory Attribute ({missing_field})",
            "details": f"Null {missing_field} blocks RWA / EAD regulatory calculation",
            "exposure_at_risk_usd": round(usd_val, 2)
        })

    # CONTROL C3: Cross-Ledger Notional Accuracy Check (> 0.01% Tolerance)
    q_acc = """
    SELECT c.trade_id, c.notional_amount AS core_amt, col.recorded_notional AS col_amt,
           ABS(c.notional_amount - col.recorded_notional) / c.notional_amount AS variance_pct,
           fx.fx_rate_to_usd
    FROM core_loan_ledger c
    INNER JOIN collateral_db col ON c.trade_id = col.trade_id
    INNER JOIN market_fx_feed fx ON c.currency = fx.currency
    WHERE ABS(c.notional_amount - col.recorded_notional) / c.notional_amount > 0.0001
    """
    df_acc = pd.read_sql_query(q_acc, conn)
    for _, row in df_acc.iterrows():
        diff_usd = abs(row["core_amt"] - row["col_amt"]) * row["fx_rate_to_usd"]
        severity = "P1 - CRITICAL" if row["variance_pct"] > 0.02 else "P2 - HIGH"
        exceptions.append({
            "control_id": "BCBS-C3-ACCURACY",
            "trade_id": row["trade_id"],
            "severity": severity,
            "issue_type": "Cross-Ledger Notional Mismatch",
            "details": f"Variance {row['variance_pct']*100:.2f}% exceeds 0.01% reconciliation threshold",
            "exposure_at_risk_usd": round(diff_usd, 2)
        })

    # CONTROL C4: Timeliness Check (FX Feed Latency > 4 Hours)
    q_time = """
    SELECT c.trade_id, c.currency, c.notional_amount, fx.fx_rate_to_usd,
           (JULIANDAY('2026-12-05 18:00:00') - JULIANDAY(fx.feed_timestamp)) * 24 AS lag_hours
    FROM core_loan_ledger c
    INNER JOIN market_fx_feed fx ON c.currency = fx.currency
    WHERE (JULIANDAY('2026-12-05 18:00:00') - JULIANDAY(fx.feed_timestamp)) * 24 > 4.0
    """
    df_time = pd.read_sql_query(q_time, conn)
    for _, row in df_time.iterrows():
        usd_val = row["notional_amount"] * row["fx_rate_to_usd"]
        exceptions.append({
            "control_id": "BCBS-C4-TIMELINESS",
            "trade_id": row["trade_id"],
            "severity": "P3 - MEDIUM",
            "issue_type": f"Stale FX Rate Feed ({row['currency']})",
            "details": f"FX feed delayed by {row['lag_hours']:.1f} hrs (> 4.0 hr SLA)",
            "exposure_at_risk_usd": round(usd_val, 2)
        })

    # Save Exception Audit Log
    exc_df = pd.DataFrame(exceptions)
    exc_df.insert(0, "break_id", [f"BRK-{5000 + i}" for i in range(len(exc_df))])
    exc_df.to_csv("outputs/exception_audit_log.csv", index=False)

    # Save Executive Control Summary
    summary_df = exc_df.groupby(["control_id", "severity"]).agg(
        total_breaks=("break_id", "count"),
        total_exposure_usd=("exposure_at_risk_usd", "sum")
    ).reset_index()
    summary_df["total_exposure_usd"] = summary_df["total_exposure_usd"].round(2)
    summary_df.to_csv("outputs/executive_control_summary.csv", index=False)

    print("\n================ BCBS 239 CONTROL EXECUTION SUMMARY ================")
    print(summary_df.to_string(index=False))
    print(f"\n[SUCCESS] Audit logs saved to ./outputs/ (Total Exceptions Flagged: {len(exc_df)})")

if __name__ == "__main__":
    run_reconciliation_controls()