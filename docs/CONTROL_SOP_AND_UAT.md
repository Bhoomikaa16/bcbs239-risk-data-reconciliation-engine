# BCBS 239 Standard Operating Procedure (SOP), Business Requirements & UAT Matrix

This governance document formalizes the **Business Requirements (BRD)**, **BAU T+0 Control Runbook**, **Escalation SLA Governance**, and **User Acceptance Testing (UAT) Traceability** for the BCBS 239 Risk Data Reconciliation & Control Testing Engine.

---

## 1. Business Requirements & Control Design Matrix

| Req ID | JD / Regulatory Driver | Control / SQL / Python Artifact | Acceptance Threshold |
|---|---|---|---|
| **BR-01** | Canonical FX normalization & duplicate prevention (`P3 Accuracy`) | `sql/02_control_checks.sql` (`fx_normalized_core`, `c1_uniqueness`, `core_dedup`) | 100% of local-currency duplicate notionals (`JPY`, `EUR`, `GBP`, `INR`) converted to USD before summation; 0 duplicate rows enter `core_dedup`. |
| **BR-02** | Bi-directional referential integrity (`P4 Completeness`) | `sql/01_book_tie_out.sql` + `sql/02_control_checks.sql` (`c5_referential_integrity`) | Flags both Core-missing-in-Collateral (`15`) and Collateral-only orphan pledges (`12`), plus unmapped FX currencies (`0`). |
| **BR-03** | Multi-attribute completeness without masking (`P4 Completeness`) | `sql/02_control_checks.sql` (`c2_completeness`) | Evaluates missing `credit_rating`, missing `collateral_value`, and non-`VERIFIED` `pledge_status` as independent break records. |
| **BR-04** | Dynamic batch SLA & bounded FX shock pricing (`P5 Timeliness`) | `src/control_engine.py` (`--as-of`, `--sla-hours 4.0`, `fx_3sigma_shock_pct`) | Parameterized against batch cutoff (`MAX(booking_timestamp)`); stale FX risk priced at 3-sigma daily currency volatility (`2.5%–3.5%`). |
| **BR-05** | Basel III haircut-adjusted Net EAD & RWA (`P3 Accuracy`) | `sql/03_basel_rwa_impact.sql` + `c6_collateral_adequacy` | Unverified pledges receive zero CRM; `Net EAD = max(0, Gross_USD - Col_USD * (1 - Haircut))`; unrated loans carry conservative `150%` RW (`75%` surcharge vs `BBB`). |
| **BR-06** | Counterparty concentration & owner SLA routing (`Issue Log Tracking`) | `outputs/borrower_break_concentration.csv`, `outputs/attestation_report.json` | Every exception row carries `borrower_id`, `root_cause_owner`, and bounded `remediation_sla_hours` (`1h`, `2h`, `4h`, `24h`). |
| **BR-07** | Daily Regulatory Pack, DoD Variance & Excel Reporting (`Stakeholder Reporting`) | `outputs/BCBS239_Control_Pack.xlsx`, `outputs/executive_commentary.md`, `app/dashboard.py` | Produces 7-sheet formatted Excel pack, DoD variance commentary, and automated `RED / AMBER / GREEN` reporting gate. |

---

## 2. BAU T+0 Control Runbook & Attestation Protocol

1. **T+0 Batch Ingestion (`17:59 UTC`):** Execute `python src/control_engine.py` against daily feeds (`core_loan_ledger.csv`, `collateral_db.csv`, `market_fx_feed.csv`).
2. **Gate Evaluation (`outputs/attestation_report.json`):**
   - **`RED - REPORTING BLOCKED`** (`p1_critical_breaks > 0`): External CCAR / FR Y-14Q submission is frozen. Mandatory immediate escalation triggered to owning teams below.
   - **`AMBER - CONDITIONAL SIGN-OFF`** (`p1_critical_breaks == 0` and `p2_high_breaks > 0 or p3_medium_breaks > 0`): Temporary sign-off requires Risk Controller written variance note (`outputs/executive_commentary.md`) and T+1 cure commitment.
   - **`GREEN - ATTESTED`** (`P1 = P2 = P3 = 0`): Clean ledger attestation approved for downstream capital reporting.
3. **DoD Variance Review (`outputs/daily_control_history.csv`):** Middle Office reconciles Day-over-Day movement in `total_rwa_b`, `rating_surcharge_rwa_m`, and `dq_pass_rate_pct` inside Tab 2 of `app/dashboard.py` and distributes `outputs/BCBS239_Control_Pack.xlsx`.

### Mandatory SLA Escalation Matrix

| Severity | Root-Cause Owner | Remediation Scope | SLA | Escalation Path |
|---|---|---|---:|---|
| **P3 - MEDIUM** (Vendor Feed) | Market Data Vendor / Feed Ops | Re-poll stale `EUR`/`JPY` FX rates (>4.0h lag) | **1 hr** | Risk Coverage Tech Support |
| **P1 - CRITICAL** | Trade Capture / Front Office | Quarantine/purge exact & divergent `C1` duplicates | **2 hrs** | Desk Chief Operating Officer |
| **P1 - CRITICAL** | Credit Risk Rating Team | Backfill missing ratings (`150%` -> `75%` RW release) | **4 hrs** | Credit Risk Officer |
| **P1 - CRITICAL** | Collateral Operations | Upload missing collateral valuations (`>$1M` EAD) | **4 hrs** | Middle Office Head |
| **P1 - CRITICAL** | Sub-Ledger Interface / Ops | Patch cross-ledger notional drift (`>2%` delta) | **4 hrs** | Product Control VP |
| **P1 - CRITICAL** | Reconciliation / Reference Data | Clear bidirectional `C5` Core/Collateral orphans | **4 hrs** | Reference Data Governance |
| **P2 - HIGH** | Legal / Collateral Ops / Margin Desk | Verify legal pledges & review `>25%` unsecured EAD | **24 hrs** | Counterparty Credit Committee |

---

## 3. User Acceptance Testing (UAT) Traceability Matrix

All UAT acceptance criteria are continuously verified via `pytest -v` (`tests/test_controls.py`) and interactive Streamlit `AppTest` checks:

| UAT ID | Test Case (`tests/test_controls.py`) | Expected UAT Result | Status |
|---|---|---|---|
| **UAT-01** | `test_c1_fx_conversion_and_divergent_duplicates` | Exact JPY/EUR USD conversion (`$6,700.00` & `$108,500.00`) and divergent flagging. | Verified |
| **UAT-02** | `test_duplicate_quarantine_prevents_downstream_double_counting` | `C1` duplicates quarantined once; `C2` & `C4` emit strictly `1` break per unique trade. | Verified |
| **UAT-03** | `test_bidirectional_orphan_detection` | Flags Core-only, Collateral-only, and Unmapped FX currency simultaneously. | Verified |
| **UAT-04** | `test_multi_null_completeness_not_masked` | Single trade missing rating + collateral + pledge emits all 3 `C2` breaks. | Verified |
| **UAT-05** | `test_dynamic_as_of_sla_and_bounded_fx_shock` | Dynamic cutoff compares `feed_timestamp` correctly; `C4` uses 3.5% FX shock (`$2,450`). | Verified |
| **UAT-06** | `test_book_tie_out_and_basel_rwa_math` | Haircut Net EAD (`$280k`), 50% RW (`$140k`), and 8% CET1 (`$11.2k`) match hand-calc. | Verified |
| **UAT-07** | `test_attestation_gate_and_borrower_attribution` | Clean batch yields `GREEN - ATTESTED`; unrated injection yields `RED` + 75% RW surcharge. | Verified |
| **UAT-08** | `test_excel_pack_and_executive_commentary` | Multi-sheet `.xlsx` pack & `.md` DoD variance commentary reconcile to `attestation_report.json`. | Added in UAT Suite |
