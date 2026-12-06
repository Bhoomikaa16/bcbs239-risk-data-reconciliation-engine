-- =============================================================================
-- 03_basel_rwa_impact.sql
-- Purpose: Basel III Standardized Risk-Weighted Assets (RWA) & Net EAD impact
--          quantifying capital distortion from missing ratings & unverified/null collateral.
-- =============================================================================

-- @name: rwa_by_rating_bucket
WITH trade_exposures AS (
    SELECT
        c.trade_id,
        COALESCE(c.credit_rating, 'UNRATED_MISSING') AS rating_bucket,
        c.notional_amount * COALESCE(fx.fx_rate_to_usd, 0.0) AS gross_notional_usd,
        CASE
            WHEN col.trade_id IS NOT NULL AND col.collateral_value IS NOT NULL AND col.pledge_status = 'VERIFIED'
            THEN col.collateral_value * COALESCE(fx.fx_rate_to_usd, 0.0) * (1.0 - col.haircut_pct)
            ELSE 0.0
        END AS effective_collateral_usd,
        CASE c.credit_rating
            WHEN 'AAA' THEN 0.20
            WHEN 'AA'  THEN 0.20
            WHEN 'A'   THEN 0.50
            WHEN 'BBB' THEN 0.75
            WHEN 'BB'  THEN 1.00
            WHEN 'B'   THEN 1.50
            ELSE 1.50  -- Conservative unrated/missing rating capital penalty (150% RW)
        END AS applied_risk_weight,
        CASE
            WHEN c.credit_rating IS NULL THEN 0.75  -- Expected benchmark RW if rated investment grade avg
            ELSE (
                CASE c.credit_rating
                    WHEN 'AAA' THEN 0.20
                    WHEN 'AA'  THEN 0.20
                    WHEN 'A'   THEN 0.50
                    WHEN 'BBB' THEN 0.75
                    WHEN 'BB'  THEN 1.00
                    WHEN 'B'   THEN 1.50
                    ELSE 1.50
                END
            )
        END AS baseline_rated_rw
    FROM core_dedup c
    LEFT JOIN collateral_db col ON c.trade_id = col.trade_id
    LEFT JOIN market_fx_feed fx ON c.currency = fx.currency
)
SELECT
    rating_bucket,
    COUNT(*) AS trade_count,
    ROUND(SUM(gross_notional_usd), 2) AS gross_notional_usd,
    ROUND(SUM(effective_collateral_usd), 2) AS effective_collateral_usd,
    ROUND(SUM(MAX(0.0, gross_notional_usd - effective_collateral_usd)), 2) AS net_unsecured_ead_usd,
    MAX(applied_risk_weight) AS basel_risk_weight,
    ROUND(SUM(MAX(0.0, gross_notional_usd - effective_collateral_usd) * applied_risk_weight), 2) AS total_rwa_usd,
    ROUND(SUM(MAX(0.0, gross_notional_usd - effective_collateral_usd) * baseline_rated_rw), 2) AS benchmark_rwa_usd,
    ROUND(SUM(MAX(0.0, gross_notional_usd - effective_collateral_usd) * (applied_risk_weight - baseline_rated_rw)), 2) AS rating_surcharge_rwa_usd,
    ROUND(SUM(MAX(0.0, gross_notional_usd - effective_collateral_usd) * applied_risk_weight) * 0.08, 2) AS cet1_capital_8pct_usd
FROM trade_exposures
GROUP BY rating_bucket
ORDER BY
    CASE rating_bucket
        WHEN 'AAA' THEN 1
        WHEN 'AA'  THEN 2
        WHEN 'A'   THEN 3
        WHEN 'BBB' THEN 4
        WHEN 'BB'  THEN 5
        WHEN 'B'   THEN 6
        ELSE 7
    END;
