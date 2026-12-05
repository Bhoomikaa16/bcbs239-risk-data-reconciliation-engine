# Automated Risk Data Reconciliation & Control Testing Engine (BCBS 239)

An automated multi-ledger data reconciliation and control-testing pipeline built in **Python** and **SQL**, aligned with **BCBS 239 (Principles for Effective Risk Data Aggregation and Risk Reporting)** governance standards.

## Architecture
```text
+--------------------+     +--------------------+     +--------------------+
|  Core Loan Ledger  |     |   Collateral DB    |     |   Market FX Feed   |
|  (10,050 Trades)   |     |  (Pledge & Haircut)|     |  (Live FX Rates)   |
+---------+----------+     +---------+----------+     +---------+----------+
          |                          |                          |
          +--------------------------+--------------------------+
                                     |
                                     v
                  +-------------------------------------+
                  |     SQL & Python Control Engine     |
                  |  - C1: Uniqueness (Duplicate IDs)   |
                  |  - C2: Completeness (Null Checks)   |
                  |  - C3: Accuracy (>0.01% Variance)   |
                  |  - C4: Timeliness (>4hr Feed SLA)   |
                  +------------------+------------------+
                                     |
                                     v
                  +-------------------------------------+
                  |   Severity Triage & Audit Outputs   |
                  |  - P1 / P2 / P3 Risk Classification |
                  |  - Exposure-at-Risk ($ USD) Impact  |
                  +-------------------------------------+