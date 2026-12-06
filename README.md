# Automated BCBS 239 Risk Data Reconciliation, Basel RWA/EAD & Control Testing Engine

An automated multi-ledger data reconciliation, Basel III Standardized RWA attribution, and control-testing pipeline built in **Python** and **SQL**, aligned with **BCBS 239 (Principles for Effective Risk Data Aggregation and Risk Reporting)** governance standards.

---

## Architecture & Control Design

```mermaid
flowchart LR
    A["Core Loan Ledger<br/>(10,050 rows | 5 CCYs)"] --> D["SQLite Staging + Quarantine Gate<br/>(C1 Uniqueness -> core_dedup)"]
    B["Collateral Management DB<br/>(9,997 rows | Haircuts & Pledge Status)"] --> D
    C["Market FX Feed<br/>(USD, EUR, GBP, INR, JPY + SLA)"] --> D
    D --> E["sql/01_book_tie_out.sql<br/>Book-to-Book Control Totals & Orphans"]
    D --> F["sql/02_control_checks.sql<br/>C1-C6 Controls (Zero Double-Counting)"]
    D --> G["sql/03_basel_rwa_impact.sql<br/>Haircut Net EAD & Basel III RWA"]
    E & F & G --> H["Audit Outputs, Attestation Gate & 7-Day Trend<br/>Tie-Out | Exception Log | RWA | Streamlit | Pytest"]
```

### Key Risk Control Safeguards
1. **Quarantined Deduplication Gate (`C1` $\rightarrow$ `core_dedup`):** Exact and value-divergent duplicate `trade_id` bookings are flagged and converted to USD via `market_fx_feed` first, then quarantined into canonical `core_dedup` (`10,000` unique trades) so duplicate records never double-count downstream completeness, accuracy, or timeliness exceptions.
2. **Bi-Directional Referential Integrity (`C5`):** Replaces lossy `INNER JOIN` patterns with bidirectional anti-joins catching **both** Core trades missing from Collateral DB (`15`) and orphan Collateral pledges missing from Core Ledger (`12`), plus unmapped FX currencies.
3. **Independent Multi-Attribute Completeness (`C2`):** Independently evaluates `credit_rating IS NULL`, `collateral_value IS NULL`, and `pledge_status != 'VERIFIED'` so multi-fault trades never mask secondary missing attributes.
4. **Dynamic Batch SLA & Realistic FX Shock Valuation (`C4`):** Uses parameterized `--as-of` (defaulting to `MAX(booking_timestamp)`) rather than hardcoded dates, and prices stale FX risk via currency-specific 3-sigma daily valuation shocks (`2.5%–3.5%`) instead of falsely inflating gross notional as 100% loss.
5. **Basel III Standardized Net EAD & RWA Impact (`C6` + `03_basel_rwa_impact.sql`):** Incorporates `haircut_pct` and `pledge_status` to compute `Net Unsecured EAD = max(0, Gross_USD - Collateral_USD * (1 - Haircut))` (denying credit risk mitigation on unverified pledges) and applies Basel Standardized Risk Weights (`AAA/AA = 20%`, `A = 50%`, `BBB = 75%`, `BB = 100%`, `B = 150%`, `UNRATED_MISSING = 150%` conservative penalty).

---

## Book-to-Book Ledger Tie-Out Summary (`as_of = 2026-12-05 17:59:00`)

| Tie-Out Metric | Count | Amount (USD) |
|---|---:|---:|
| **Core Loan Ledger (Raw)** | `10,050` | `$23,616,832,397.86` |
| **Less: C1 Duplicate Inflation** | `50` | `-$119,427,703.92` |
| **Core Loan Ledger (Deduplicated Canonical)** | `10,000` | `$23,497,404,693.94` |
| **Matched Trades (Core vs. Collateral)** | `9,985` | Core `$23,472,064,211.78` vs. Col `$23,477,431,227.70` (`+$5,367,015.92` variance) |
| **Core Missing in Collateral DB (C5)** | `15` | `$25,340,482.16` |
| **Collateral-Only Orphan Pledges (C5)** | `12` | `16,273,697.66` (local notional) |
| **Clean Core Trades (Data Quality C1–C3, C5)** | `9,471` (`94.71%`) | `4,535` (`45.35%`) pass all `C1–C6` controls (`3,015` FX SLA, `3,031` >25% unsecured tail) |
| **Regulatory Reporting Gate (`attestation_report.json`)** | **`RED - REPORTING BLOCKED`** | `423` P1 Critical, `3,168` P2 High, `3,015` P3 Medium; `+$48.75M` unrated RWA surcharge (`$3.90M` CET1) |

---

## Executive BCBS 239 Control & Financial Impact Summary

| Control ID | BCBS 239 Principle | Severity | Metric Definition | Breaks | Gross Notional Touched | Direct Impact at Risk | Incremental RWA Impact |
|---|---|---|---|---:|---:|---:|---:|
| **BCBS-C1-UNIQUENESS** | P3 - Accuracy & Integrity | `P1 - CRITICAL` | Duplicate Excess Notional (USD) | `50` | `$120.19M` | **`$119.43M`** | `$89.57M` |
| **BCBS-C2-COMPLETENESS** | P4 - Completeness | `P1 - CRITICAL` | 8% Capital Penalty on RWA Surcharge | `159` | `$335.99M` | **`$3.90M`** | `$48.75M` |
| **BCBS-C2-COMPLETENESS** | P4 - Completeness | `P1 - CRITICAL` | Unmitigated Net EAD (Missing Col >$1M) | `105` | `$334.82M` | **`$334.82M`** | `$219.93M` |
| **BCBS-C2-COMPLETENESS** | P4 - Completeness | `P2 - HIGH` | Unmitigated Net EAD (Missing Col/Unverified) | `90` | `$121.78M` | **`$121.78M`** | `$72.91M` |
| **BCBS-C3-ACCURACY** | P3 - Accuracy & Integrity | `P1 - CRITICAL` | Cross-Ledger Notional Delta (>2%) | `82` | `$185.96M` | **`$5.66M`** | `$5.66M` |
| **BCBS-C3-ACCURACY** | P3 - Accuracy & Integrity | `P2 - HIGH` | Cross-Ledger Notional Delta (0.01%–2%) | `47` | `$97.83M` | **`$1.23M`** | `$1.23M` |
| **BCBS-C4-TIMELINESS** | P5 - Timeliness | `P3 - MEDIUM` | 3-Sigma Daily FX Valuation Shock (EUR/JPY) | `3,015` | `$6,973.10M` | **`$174.41M`** | `$174.41M` |
| **BCBS-C5-REFERENTIAL** | P4 - Completeness | `P1 - CRITICAL` | Unmatched Orphan Trade Exposure | `27` | `$41.61M` | **`$41.61M`** | `$41.61M` |
| **BCBS-C6-COLLATERAL** | P3 - Accuracy & Integrity | `P2 - HIGH` | Haircut-Adjusted Unsecured EAD (>25%) | `3,031` | `$7,302.46M` | **`$2,337.00M`** | `$1,371.61M` |

---

## Basel III Standardized EAD & RWA Summary

Across the `10,000` canonical trades (`$23.50B` gross notional), haircut-adjusted verified collateral (`$18.82B`) reduces **Net Unsecured EAD** to **`$4.75B`**, generating **`$2.84B` in Basel III RWA** and **`$227.20M` in 8% CET1 capital requirement** (including `$97.49M` RWA / `$7.80M` CET1 on `159` unrated/missing-rating loans penalized at `150%` RW).

![BCBS 239 Control & RWA Dashboard](outputs/figures/reconciliation_dashboard.png)

---

## Setup, Execution & Automated Tests

```bash
# 1. Create virtual environment & install pinned dependencies
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2. Generate synthetic multi-ledger feeds (optional — pre-generated in data/)
python src/generate_ledgers.py

# 3. Execute BCBS 239 reconciliation, tie-out, Basel RWA & chart export
python src/control_engine.py

# 4. Run pytest control regression suite (FX conversion, quarantine, orphans, RWA, attestation)
pytest -v

# 5. Launch interactive BCBS 239 Control & Sign-Off Workbench
streamlit run app/dashboard.py
```

---

## Repository Structure

```text
bcbs239-risk-data-reconciliation-engine/
├── .streamlit/
│   └── config.toml                   # Corporate Risk light UI theme
├── app/
│   └── dashboard.py                    # 3-tab Streamlit Control Pack, What-If Gate Simulator & Triage UI
├── data/
│   ├── core_loan_ledger.csv
│   ├── collateral_db.csv
│   └── market_fx_feed.csv
├── docs/
│   └── CONTROL_SOP_AND_UAT.md          # BRD, BAU escalation SLA runbook & UAT traceability matrix
├── outputs/
│   ├── figures/reconciliation_dashboard.png
│   ├── BCBS239_Control_Pack.xlsx       # 7-sheet formatted Excel Executive & P1 Remediation Pack
│   ├── attestation_report.json         # Automated RED/AMBER/GREEN CCAR reporting gate & SLA queue
│   ├── book_tie_out_summary.csv
│   ├── borrower_break_concentration.csv
│   ├── daily_control_history.csv       # 7-day Run-over-Run control & RWA trajectory
│   ├── exception_audit_log.csv
│   ├── executive_commentary.md         # Auto-drafted DoD variance & Risk Committee briefing
│   ├── executive_control_summary.csv
│   └── rwa_control_impact.csv
├── sql/
│   ├── 01_book_tie_out.sql
│   ├── 02_control_checks.sql
│   └── 03_basel_rwa_impact.sql
├── src/
│   ├── __init__.py
│   ├── generate_ledgers.py
│   └── control_engine.py
├── tests/
│   └── test_controls.py
├── .gitignore
├── requirements.txt
└── README.md
```
