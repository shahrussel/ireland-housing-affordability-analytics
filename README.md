# Ireland Housing, Rent & Labour Market Analytics (`CSO.ie`)

A Dublin-focused **Python, SQL, and BI** analytics warehouse joining **5 official datasets** from Ireland's **Central Statistics Office (`data.cso.ie` PxStat API)** through **2026**, paired with a deterministic **Revenue.ie 2025/2026 PAYE + USC + PRSI net take-home pay calculator** to measure true post-tax Dublin rent burden across economic sectors.

---

## Key Verified Findings

| Indicator | Latest Value | Source Table |
|---|---:|---|
| **Dublin Avg Monthly Rent** *(All bedrooms/types)* | **€2,158.80/mo** *(€25,906/yr)* | `RIA02` (RTB, **2025**) |
| **Dublin Property Price Index** *(Base 2015=100)* | **180.2** | `HPM09` (**Oct 2026**) |
| **Rest of Ireland RPPI (Ex-Dublin)** *(Base 2015=100)* | **243.7** *(National YoY **+4.4%**)* | `HPM09` (**Oct 2026**) |
| **ICT Sector Annualised Gross Earnings** *(NACE J)* | **€88,197.72/yr** *(€1,696/wk)* | `EHQ03` (**2026Q3**) |
| **All-Sector Average Annualised Gross Earnings** | **€53,687.92/yr** *(€1,032/wk)* | `EHQ03` (**2026Q3**) |
| **Hospitality Sector Annualised Gross Earnings** *(NACE I)* | **€26,756.08/yr** *(€515/wk)* | `EHQ03` (**2026Q3**) |
| **Monthly Unemployment Rate (15–74, SA)** | **4.7%** | `MUM01` (**Nov 2026**) |

### Dublin Rent Affordability: Gross vs Net Take-Home Pay (2025)

Using the deterministic Irish 2025 single-person tax schedule (`scripts/irish_tax.py`: €44,000 SRCOP @ 20%/40%, €4,000 combined Personal + Employee credits, 2025 USC bands, and Class A1 PRSI at 4.125% blended), post-tax rent burdens are dramatically higher than headline gross ratios:

| Sector (NACE Rev. 2) | 2025 Gross / yr | Est. Tax (Eff. %) | 2025 Net / yr | Rent % of Gross | **Rent % of Net Take-Home** |
|---|---:|---:|---:|---:|---:|
| **ICT (`J`)** | €89,712 | €30,006 (33.5%) | €59,706 | 28.9% | **43.4%** |
| **Finance & Insurance (`K`)** | €80,471 | €25,189 (31.3%) | €55,282 | 32.2% | **46.9%** |
| **Prof / Sci / Tech (`M`)** | €63,837 | €16,829 (26.4%) | €47,008 | 40.6% | **55.1%** |
| **All Sectors Average** | €52,589 | €11,529 (21.9%) | €41,060 | 49.3% | **63.1%** |
| **Wholesale & Retail (`G`)** | €38,518 | €5,994 (15.6%) | €32,524 | 67.3% | **79.7%** |
| **Hospitality (`I`)** | €24,320 | €2,173 (8.9%) | €22,147 | 106.5% | **117.0%** |

> Even in Ireland's highest-paying major sector (**ICT**), an average single earner spends **43.4% of net take-home pay** on an average Dublin rent, while the economy-wide average earner faces a **63.1% net rent burden** (vs 49.3% gross).

### Methodological Notes
- **Tax Model Scope:** Net take-home estimates model a single PAYE employee (Class A1 PRSI) without pension relief, BIK, or joint assessment. Both 2025 and 2026 Revenue.ie schedules are implemented in [`scripts/irish_tax.py`](scripts/irish_tax.py) and replicated in SQL in [`sql/02_ireland_analysis_queries.sql`](sql/02_ireland_analysis_queries.sql).
- **Part-Time Mix:** Sectors such as Hospitality (`I`) and Retail (`G`) have a higher share of part-time employees, reducing average weekly earnings per employee in CSO `EHQ03`.
- **Property Index Base Year:** `HPM09` is indexed to `2015 = 100`. A higher ex-Dublin index (`243.7` vs `180.2`) reflects faster cumulative percentage growth since 2015 rather than higher euro prices than Dublin.

---

## Visual Showcase

| Property Price Index (Dublin vs Rest of IE) | Top 12 Irish Counties by Rent |
|---|---|
| ![RPPI Dublin vs National](reports/figures/01_rppi_dublin_vs_national.png) | ![County Rents](reports/figures/02_county_rents_ireland.png) |

| Sector Earnings & Unemployment | Dublin Affordability: Historical & Gross vs Net |
|---|---|
| ![Sector Earnings & Unemployment](reports/figures/03_sector_earnings_and_unemployment.png) | ![Dublin Affordability](reports/figures/04_dublin_rent_affordability.png) |

- **Interactive HTML Dashboard:** [dashboard/index.html](dashboard/index.html) *(includes Gross vs Net Take-Home toggle and live Irish PAYE/USC/PRSI rent burden calculator)*
- **Scheduled Refresh Pipeline:** [.github/workflows/refresh_cso.yml](.github/workflows/refresh_cso.yml) · [DATA_CHANGELOG.md](DATA_CHANGELOG.md)
- **Data Provenance & SHA-256:** [DATA_SOURCE.md](DATA_SOURCE.md)
- **SQL Warehouse & Analysis:** [sql/01_schema_postgresql.sql](sql/01_schema_postgresql.sql) · [sql/02_ireland_analysis_queries.sql](sql/02_ireland_analysis_queries.sql)
- **Tableau Public Guide:** [tableau/TABLEAU_PUBLIC_BUILD_GUIDE.md](tableau/TABLEAU_PUBLIC_BUILD_GUIDE.md)

---

## How to Reproduce

```bash
python3 scripts/fetch_cso_data.py     # Fetches live CSVs from ws.cso.ie
python3 scripts/build_pipeline.py     # Builds SQLite + CSVs + charts + dashboard
python3 tests/test_project2.py        # Runs warehouse & Irish tax calculator tests
```
