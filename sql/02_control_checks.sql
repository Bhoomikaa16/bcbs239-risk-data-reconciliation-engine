-- =============================================================================
-- 02_control_checks.sql
-- Purpose: BCBS 239 Control Suite (C1-C6) executed with proper FX conversion,
--          quarantined deduplication (core_dedup), bidirectional orphan detection,
--          and parameterized SLA cutoffs.
-- =============================================================================

-- @name: c1_uniqueness
SELECT
    c.trade_id,
    MIN(c.borrower_id) AS borrower_id,
    MIN(c.currency) AS currency,
    COUNT(*) AS dup_count,
    MIN(c.notional_amount) AS min_notional_local,
    MAX(c.notional_amount) AS max_notional_local,
    ROUND(SUM(c.notional_amount) - MAX(c.notional_amount), 2) AS excess_notional_local,
    ROUND((SUM(c.notional_amount) - MAX(c.notional_amount)) * COALESCE(fx.fx_rate_to_usd, 0.0), 2) AS excess_notional_usd,
    ROUND(MAX(c.notional_amount) * COALESCE(fx.fx_rate_to_usd, 0.0), 2) AS base_notional_usd,
    CASE
        WHEN MIN(c.notional_amount) != MAX(c.notional_amount) OR COUNT(DISTINCT c.currency) > 1 THEN 1
        ELSE 0
    END AS is_divergent_dup
FROM core_loan_ledger c
LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
GROUP BY c.trade_id, fx.fx_rate_to_usd
HAVING COUNT(*) > 1
ORDER BY excess_notional_usd DESC, c.trade_id;

-- @name: c2_completeness
SELECT
    c.trade_id,
    c.borrower_id,
    c.currency,
    ROUND(c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0), 2) AS gross_notional_usd,
    CASE WHEN c.credit_rating IS NULL THEN 1 ELSE 0 END AS missing_rating_flag,
    CASE WHEN col.trade_id IS NOT NULL AND col.collateral_value IS NULL THEN 1 ELSE 0 END AS missing_collateral_flag,
    CASE WHEN col.trade_id IS NOT NULL AND col.pledge_status != 'VERIFIED' THEN 1 ELSE 0 END AS unverified_pledge_flag,
    COALESCE(col.pledge_status, 'MISSING_RECORD') AS pledge_status,
    COALESCE(col.haircut_pct, 0.0) AS haircut_pct,
    ROUND(
        CASE
            WHEN col.trade_id IS NOT NULL AND col.collateral_value IS NOT NULL AND col.pledge_status = 'VERIFIED'
            THEN MAX(0.0, (c.notional_amount - col.collateral_value * (1.0 - col.haircut_pct)) * COALESCE(fx.fx_rate_to_usd, 0.0))
            ELSE c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0)
        END,
        2
    ) AS net_unsecured_ead_usd
FROM core_dedup c
LEFT JOIN collateral_db col ON c.trade_id = col.trade_id
LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
WHERE c.credit_rating IS NULL
   OR (col.trade_id IS NOT NULL AND (col.collateral_value IS NULL OR col.pledge_status != 'VERIFIED'))
ORDER BY gross_notional_usd DESC, c.trade_id;

-- @name: c3_accuracy
SELECT
    c.trade_id,
    c.borrower_id,
    c.currency,
    c.notional_amount AS core_notional_local,
    col.recorded_notional AS col_notional_local,
    ABS(c.notional_amount - col.recorded_notional) / c.notional_amount AS variance_pct,
    ROUND(c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0), 2) AS gross_notional_usd,
    ROUND(ABS(c.notional_amount - col.recorded_notional) * COALESCE(fx.fx_rate_to_usd, 0.0), 2) AS variance_delta_usd
FROM core_dedup c
INNER JOIN collateral_db col ON c.trade_id = col.trade_id
LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
WHERE ABS(c.notional_amount - col.recorded_notional) / c.notional_amount > :tol_pct
ORDER BY variance_delta_usd DESC, c.trade_id;

-- @name: c4_timeliness
SELECT
    c.trade_id,
    c.borrower_id,
    c.currency,
    ROUND(c.notional_amount * fx.fx_rate_to_usd, 2) AS gross_notional_usd,
    ROUND((JULIANDAY(:as_of) - JULIANDAY(fx.feed_timestamp)) * 24.0, 2) AS lag_hours,
    fx.fx_3sigma_shock_pct,
    ROUND(c.notional_amount * fx.fx_rate_to_usd * fx.fx_3sigma_shock_pct, 2) AS fx_shock_risk_usd
FROM core_dedup c
INNER JOIN market_fx_feed fx ON c.currency = fx.currency
WHERE (JULIANDAY(:as_of) - JULIANDAY(fx.feed_timestamp)) * 24.0 > :sla_hours
ORDER BY fx_shock_risk_usd DESC, c.trade_id;

-- @name: c5_referential_integrity
SELECT
    'CORE_MISSING_IN_COLLATERAL' AS break_subtype,
    c.trade_id,
    c.borrower_id,
    c.currency,
    ROUND(c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0), 2) AS gross_notional_usd,
    'Trade exists in Core Loan Ledger but missing in Collateral DB' AS details
FROM core_dedup c
LEFT JOIN collateral_db col ON c.trade_id = col.trade_id
LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
WHERE col.trade_id IS NULL

UNION ALL

SELECT
    'COLLATERAL_ORPHAN_PLEDGE' AS break_subtype,
    col.trade_id,
    'ORPHAN_NO_BORROWER' AS borrower_id,
    'UNKNOWN' AS currency,
    ROUND(col.recorded_notional, 2) AS gross_notional_usd,
    'Orphan pledge in Collateral DB with no matching Core Loan Ledger trade' AS details
FROM collateral_db col
LEFT JOIN core_dedup c ON col.trade_id = c.trade_id
WHERE c.trade_id IS NULL

UNION ALL

SELECT
    'UNMAPPED_FX_CURRENCY' AS break_subtype,
    c.trade_id,
    c.borrower_id,
    c.currency,
    ROUND(c.notional_amount, 2) AS gross_notional_usd,
    'Core Loan currency missing from Market FX Feed' AS details
FROM core_dedup c
LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
WHERE fx.currency IS NULL
ORDER BY break_subtype, trade_id;

-- @name: c6_collateral_adequacy
WITH base AS (
    SELECT
        c.trade_id,
        c.borrower_id,
        c.currency,
        c.notional_amount * fx.fx_rate_to_usd AS gross_notional_usd,
        col.collateral_value * fx.fx_rate_to_usd * (1.0 - col.haircut_pct) AS adj_collateral_usd,
        col.haircut_pct,
        col.pledge_status
    FROM core_dedup c
    INNER JOIN collateral_db col ON c.trade_id = col.trade_id
    INNER JOIN market_fx_feed fx ON c.currency = fx.currency
    WHERE col.collateral_value IS NOT NULL
)
SELECT
    trade_id,
    borrower_id,
    currency,
    ROUND(gross_notional_usd, 2) AS gross_notional_usd,
    ROUND(adj_collateral_usd, 2) AS adj_collateral_usd,
    haircut_pct,
    pledge_status,
    ROUND(MAX(0.0, gross_notional_usd - CASE WHEN pledge_status = 'VERIFIED' THEN adj_collateral_usd ELSE 0.0 END), 2) AS net_unsecured_ead_usd,
    ROUND(100.0 * MAX(0.0, gross_notional_usd - CASE WHEN pledge_status = 'VERIFIED' THEN adj_collateral_usd ELSE 0.0 END) / gross_notional_usd, 2) AS unsecured_pct
FROM base
WHERE pledge_status = 'VERIFIED'
  AND MAX(0.0, gross_notional_usd - adj_collateral_usd) > 0.25 * gross_notional_usd
ORDER BY net_unsecured_ead_usd DESC, trade_id;
