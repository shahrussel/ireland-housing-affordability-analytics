# Tableau Public Build Guide — Ireland Housing, Rent & Labour (CSO.ie)

Tableau Public runs natively on macOS and lets you publish a live recruiter-clickable link.

1. Download **Tableau Public** (free).
2. Connect to **Text file** and load from `data/processed/`:
   - `fact_property_index.csv`
   - `fact_county_rent_annual.csv`
   - `fact_earnings_quarterly.csv`
   - `fact_unemployment_monthly.csv`
   - `dublin_rent_affordability.csv`
3. Build **4 worksheets** + **1 Story / Dashboard**:
   - **Sheet 1:** Dual-line chart of `index_base2015` (Dublin vs Ex-Dublin vs National), reference line at `100`.
   - **Sheet 2:** Ireland filled map (set Geographic Role of `county` to **County**, country **Ireland**) or horizontal bar chart of `avg_rent_eur` filtered to latest year.
   - **Sheet 3:** Sector earnings bar chart (`annualised_eur`) paired with unemployment trend line (`15 - 74 years`).
   - **Sheet 4:** Dublin rent as `% of gross annual pay` over time, with a **30% reference line**.
4. Publish to Tableau Public and paste the live URL into your `README.md` and LinkedIn Featured section.
