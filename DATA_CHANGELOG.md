# Data Changelog

Automated monthly refreshes are configured in [`.github/workflows/refresh_cso.yml`](.github/workflows/refresh_cso.yml) (15th of each month at 07:00 UTC + manual `workflow_dispatch`). Each refresh pulls the latest CSV cubes from the Central Statistics Office Ireland PxStat REST API (`ws.cso.ie`), rebuilds the SQLite warehouse and visual assets, runs `tests/test_project2.py`, and records new coverage here whenever upstream CSO digests change.

## 2026-12-30 (Baseline Verified Snapshot + Irish PAYE/USC/PRSI Net Model)
- **HPM09** (`Residential Property Price Index`, Base 2015=100): through `2026-10` — Dublin `180.2`, Ex-Dublin `243.7`, National YoY `+4.4%`.
- **RIA02** (`RTB Annual Average Monthly Rent`, 26 counties): through `2025` — Dublin `€2,158.80/mo` (`€25,905.60/yr`).
- **EHQ03** (`Average Weekly Earnings by NACE Sector`): through `2026Q3` — ICT `€88,197.72/yr`, All Sectors `€53,687.92/yr`, Hospitality `€26,756.08/yr`.
- **MUM01** (`Seasonally Adjusted Monthly Unemployment Rate`): through `2026-11` — `4.7%` (ages 15–74).
- **QLF18** (`Labour Force Survey`): quarterly employment & participation rates loaded.
- **Methodology update**: Added deterministic Revenue.ie 2025/2026 single-person PAYE + USC + Class A1 PRSI net take-home pay calculator (`scripts/irish_tax.py`) and `fact_dublin_affordability` warehouse table.
