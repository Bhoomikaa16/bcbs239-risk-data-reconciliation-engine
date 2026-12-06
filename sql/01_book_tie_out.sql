-- =============================================================================
-- 01_book_tie_out.sql
-- Purpose: Top-level Book-to-Book Control Totals & Referential Reconciliation
--          comparing Core Loan Ledger (raw vs deduplicated) against Collateral DB.
-- =============================================================================

-- @name: book_control_totals
WITH core_raw_usd AS (
    SELECT
        COUNT(*) AS core_raw_rows,
        COUNT(DISTINCT c.trade_id) AS unique_core_trades,
        COUNT(*) - COUNT(DISTINCT c.trade_id) AS duplicate_core_rows,
        ROUND(SUM(c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0)), 2) AS core_raw_usd
    FROM core_loan_ledger c
    LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
),
core_dedup_usd AS (
    SELECT
        COUNT(*) AS core_dedup_trades,
        ROUND(SUM(c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0)), 2) AS core_dedup_usd,
        SUM(CASE WHEN fx.currency IS NULL THEN 1 ELSE 0 END) AS unmapped_fx_trades
    FROM core_dedup c
    LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
),
matched_reconciled AS (
    SELECT
        COUNT(*) AS matched_trade_count,
        ROUND(SUM(c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0)), 2) AS matched_core_usd,
        ROUND(SUM(col.recorded_notional * COALESCE(fx.fx_rate_to_usd, 0.0)), 2) AS matched_collateral_usd
    FROM core_dedup c
    INNER JOIN collateral_db col ON c.trade_id = col.trade_id
    LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
),
orphans AS (
    SELECT
        (SELECT COUNT(*)
         FROM core_dedup c
         LEFT JOIN collateral_db col ON c.trade_id = col.trade_id
         WHERE col.trade_id IS NULL) AS core_missing_in_collateral,
        (SELECT ROUND(COALESCE(SUM(c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0)), 0.0), 2)
         FROM core_dedup c
         LEFT JOIN collateral_db col ON c.trade_id = col.trade_id
         LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
         WHERE col.trade_id IS NULL) AS core_missing_in_collateral_usd,
        (SELECT COUNT(*)
         FROM collateral_db col
         LEFT JOIN core_dedup c ON col.trade_id = c.trade_id
         WHERE c.trade_id IS NULL) AS collateral_only_orphans,
        (SELECT ROUND(COALESCE(SUM(col.recorded_notional), 0.0), 2)
         FROM collateral_db col
         LEFT JOIN core_dedup c ON col.trade_id = c.trade_id
         WHERE c.trade_id IS NULL) AS collateral_only_orphan_local_amt
)
SELECT
    r.core_raw_rows,
    r.unique_core_trades,
    r.duplicate_core_rows,
    r.core_raw_usd,
    ROUND(r.core_raw_usd - d.core_dedup_usd, 2) AS duplicate_inflation_usd,
    d.core_dedup_usd,
    (SELECT COUNT(*) FROM collateral_db) AS collateral_rows,
    m.matched_trade_count,
    m.matched_core_usd,
    m.matched_collateral_usd,
    ROUND(m.matched_collateral_usd - m.matched_core_usd, 2) AS matched_book_variance_usd,
    o.core_missing_in_collateral,
    o.core_missing_in_collateral_usd,
    o.collateral_only_orphans,
    o.collateral_only_orphan_local_amt,
    d.unmapped_fx_trades
FROM core_raw_usd r
CROSS JOIN core_dedup_usd d
CROSS JOIN matched_reconciled m
CROSS JOIN orphans o;
