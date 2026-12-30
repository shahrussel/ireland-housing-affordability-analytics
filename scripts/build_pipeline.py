#!/usr/bin/env python3
"""
build_pipeline.py — Ireland Housing, Rent & Labour Market Analytics (CSO.ie Open Data)
Joins HPM09, MUM01, EHQ03, QLF18, and RIA02 into SQLite + CSVs + Charts + Interactive Dashboard,
including a deterministic Irish 2025/2026 PAYE + USC + PRSI net take-home affordability model.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from irish_tax import calculate_irish_net_pay

ROOT = SCRIPT_DIR.parent
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"
FIG_DIR = ROOT / "reports" / "figures"
REP_DIR = ROOT / "reports"
DASH_DIR = ROOT / "dashboard"

for d in (PROC_DIR, FIG_DIR, REP_DIR, DASH_DIR):
    d.mkdir(parents=True, exist_ok=True)

SHORT_SECTOR_MAP = {
    "Information and communication (J)": "ICT (J)",
    "Financial and insurance activities (K)": "Finance & Ins (K)",
    "Professional, scientific and technical activities (M)": "Prof/Sci/Tech (M)",
    "Industry (B to E)": "Industry (B-E)",
    "All NACE economic sectors": "All Sectors Avg",
    "Human health and social work activities (Q)": "Health & Social (Q)",
    "Wholesale and retail trade; repair of motor vehicles and motorcycles (G)": "Retail & Trade (G)",
    "Accommodation and food service activities (I)": "Hospitality (I)",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_tlist_m1(val) -> tuple[str, int]:
    s = str(val)
    return f"{s[:4]}-{s[4:6]}", int(s[:4])


def main():
    # Hash all raw CSO files
    hashes = {}
    for fname in ["HPM09.csv", "MUM01.csv", "EHQ03.csv", "QLF18.csv", "RIA02.csv"]:
        p = RAW_DIR / fname
        assert p.exists(), f"Missing {p}"
        hashes[fname] = (round(p.stat().st_size / (1024 * 1024), 2), sha256_file(p))

    # 1. HPM09 — Property Price Index (Base 2015=100)
    hpm = pd.read_csv(RAW_DIR / "HPM09.csv", low_memory=False)
    hpm_idx = hpm[
        (hpm["Statistic Label"] == "Residential Property Price Index")
        & (hpm["Type of Residential Property"].isin([
            "National - all residential properties",
            "Dublin - all residential properties",
            "National excluding Dublin - all residential properties",
            "Dublin - houses",
            "Dublin - apartments",
        ]))
    ].copy()
    hpm_idx["VALUE"] = pd.to_numeric(hpm_idx["VALUE"], errors="coerce")
    hpm_idx = hpm_idx.dropna(subset=["VALUE"])
    ym_yr = hpm_idx["TLIST(M1)"].map(parse_tlist_m1)
    hpm_idx["year_month"] = [a for a, _ in ym_yr]
    hpm_idx["year"] = [b for _, b in ym_yr]
    fact_rppi = hpm_idx[["year_month", "year", "Type of Residential Property", "VALUE"]].rename(
        columns={"Type of Residential Property": "property_group", "VALUE": "index_base2015"}
    ).sort_values(["property_group", "year_month"]).reset_index(drop=True)
    fact_rppi["yoy_pct"] = (fact_rppi.groupby("property_group")["index_base2015"].pct_change(12) * 100).round(2)

    # 2. MUM01 — Monthly Unemployment Rate (%)
    mum = pd.read_csv(RAW_DIR / "MUM01.csv", low_memory=False)
    mum_r = mum[
        (mum["Statistic Label"] == "Seasonally Adjusted Monthly Unemployment Rate")
        & (mum["Sex"] == "Both sexes")
        & (mum["Age Group"].isin(["15 - 74 years", "15 - 24 years", "25 - 74 years"]))
    ].copy()
    mum_r["VALUE"] = pd.to_numeric(mum_r["VALUE"], errors="coerce")
    mum_r = mum_r.dropna(subset=["VALUE"])
    ym_yr = mum_r["TLIST(M1)"].map(parse_tlist_m1)
    mum_r["year_month"] = [a for a, _ in ym_yr]
    mum_r["year"] = [b for _, b in ym_yr]
    fact_unemp = mum_r[["year_month", "year", "Age Group", "VALUE"]].rename(
        columns={"Age Group": "age_group", "VALUE": "unemployment_rate"}
    ).sort_values(["age_group", "year_month"]).reset_index(drop=True)

    # 3. EHQ03 — Average Weekly Earnings by Sector (Quarterly)
    ehq = pd.read_csv(RAW_DIR / "EHQ03.csv", low_memory=False)
    target_sectors = list(SHORT_SECTOR_MAP.keys())
    ehq_w = ehq[
        (ehq["Statistic Label"] == "Average Weekly Earnings")
        & (ehq["Type of Employee"] == "All employees")
        & (ehq["Economic Sector NACE Rev 2"].isin(target_sectors))
    ].copy()
    ehq_w["VALUE"] = pd.to_numeric(ehq_w["VALUE"], errors="coerce")
    ehq_w = ehq_w.dropna(subset=["VALUE"])
    ehq_w["year"] = ehq_w["Quarter"].str[:4].astype(int)
    ehq_w["annualised_eur"] = (ehq_w["VALUE"] * 52).round(2)
    fact_earn = ehq_w[["Quarter", "year", "Economic Sector NACE Rev 2", "VALUE", "annualised_eur"]].rename(
        columns={"Quarter": "quarter", "Economic Sector NACE Rev 2": "sector", "VALUE": "avg_weekly_eur"}
    ).sort_values(["sector", "quarter"]).reset_index(drop=True)

    # 4. RIA02 — RTB Annual Average Monthly Rent (Euro)
    ria = pd.read_csv(RAW_DIR / "RIA02.csv", low_memory=False)
    ria["VALUE"] = pd.to_numeric(ria["VALUE"], errors="coerce")
    ria_clean = ria.dropna(subset=["VALUE"]).copy()
    fact_rent = ria_clean[["Year", "Location", "Number of Bedrooms", "Property Type", "VALUE"]].rename(
        columns={"Year": "year", "Location": "county", "Number of Bedrooms": "bedrooms", "Property Type": "property_type", "VALUE": "avg_rent_eur"}
    ).copy()
    fact_rent["year"] = fact_rent["year"].astype(int)

    ireland_counties = {
        "Carlow", "Cavan", "Clare", "Cork", "Donegal", "Dublin", "Galway", "Kerry",
        "Kildare", "Kilkenny", "Laois", "Leitrim", "Limerick", "Longford", "Louth",
        "Mayo", "Meath", "Monaghan", "Offaly", "Roscommon", "Sligo", "Tipperary",
        "Waterford", "Westmeath", "Wexford", "Wicklow",
    }
    county_rent = fact_rent[
        (fact_rent["county"].isin(ireland_counties))
        & (fact_rent["bedrooms"] == "All bedrooms")
        & (fact_rent["property_type"] == "All property types")
    ].sort_values(["year", "county"]).reset_index(drop=True)

    # 5. QLF18 — Employment & Participation rates
    qlf = pd.read_csv(RAW_DIR / "QLF18.csv", low_memory=False)
    qlf_r = qlf[
        (qlf["Sex"] == "Both sexes")
        & (qlf["Statistic Label"].isin([
            "ILO Employment Rate (15 - 64 years)",
            "ILO Participation Rate (15 years and over )",
            "Persons aged 15 years and over in Employment",
        ]))
        & (qlf["Age Group"].isin(["15 - 64 years", "15 years and over"]))
    ].copy()
    qlf_r["VALUE"] = pd.to_numeric(qlf_r["VALUE"], errors="coerce")
    qlf_r = qlf_r.dropna(subset=["VALUE"])
    fact_lfs = qlf_r[["Quarter", "Statistic Label", "Age Group", "UNIT", "VALUE"]].rename(
        columns={"Quarter": "quarter", "Statistic Label": "metric", "Age Group": "age_group", "UNIT": "unit", "VALUE": "value"}
    ).reset_index(drop=True)

    # Save Tableau-ready CSVs + SQLite DB
    fact_rppi.to_csv(PROC_DIR / "fact_property_index.csv", index=False)
    fact_unemp.to_csv(PROC_DIR / "fact_unemployment_monthly.csv", index=False)
    fact_earn.to_csv(PROC_DIR / "fact_earnings_quarterly.csv", index=False)
    county_rent.to_csv(PROC_DIR / "fact_county_rent_annual.csv", index=False)
    fact_lfs.to_csv(PROC_DIR / "fact_lfs_quarterly.csv", index=False)

    sqlite_path = PROC_DIR / "ireland_cso.sqlite"
    if sqlite_path.exists():
        sqlite_path.unlink()
    conn = sqlite3.connect(sqlite_path)
    fact_rppi.to_sql("fact_property_index", conn, index=False)
    fact_unemp.to_sql("fact_unemployment_monthly", conn, index=False)
    fact_earn.to_sql("fact_earnings_quarterly", conn, index=False)
    county_rent.to_sql("fact_county_rent_annual", conn, index=False)
    fact_lfs.to_sql("fact_lfs_quarterly", conn, index=False)
    conn.commit()

    # Cross-dataset Affordability table (Dublin rent vs sector annual gross AND net take-home pay)
    afford = pd.read_sql_query("""
        WITH ae AS (
            SELECT year, sector, ROUND(AVG(avg_weekly_eur) * 52, 2) AS annual_gross_eur
            FROM fact_earnings_quarterly
            WHERE sector IN (
                'All NACE economic sectors',
                'Information and communication (J)',
                'Financial and insurance activities (K)',
                'Professional, scientific and technical activities (M)',
                'Wholesale and retail trade; repair of motor vehicles and motorcycles (G)',
                'Accommodation and food service activities (I)'
            )
            GROUP BY year, sector
        )
        SELECT r.year, ae.sector,
               ROUND(r.avg_rent_eur, 2) AS dublin_monthly_rent_eur,
               ae.annual_gross_eur,
               ROUND(100.0 * (r.avg_rent_eur * 12) / ae.annual_gross_eur, 1) AS rent_pct_of_gross
        FROM fact_county_rent_annual r
        JOIN ae ON r.year = ae.year
        WHERE r.county = 'Dublin'
        ORDER BY r.year, ae.sector
    """, conn)

    # Apply deterministic Irish 2025/2026 PAYE + USC + PRSI net take-home calculator
    tax_rows = []
    for row in afford.itertuples():
        tax_yr = 2026 if int(row.year) >= 2026 else 2025
        bd = calculate_irish_net_pay(float(row.annual_gross_eur), tax_year=tax_yr)
        annual_rent = float(row.dublin_monthly_rent_eur) * 12.0
        rent_pct_net = round(100.0 * annual_rent / bd.net_annual_eur, 1) if bd.net_annual_eur > 0 else 0.0
        tax_rows.append({
            "sector_short": SHORT_SECTOR_MAP.get(row.sector, row.sector),
            "tax_year_schedule": tax_yr,
            "paye_eur": bd.paye_eur,
            "usc_eur": bd.usc_eur,
            "prsi_eur": bd.prsi_eur,
            "total_tax_eur": bd.total_tax_eur,
            "effective_tax_rate_pct": bd.effective_tax_rate_pct,
            "annual_net_eur": bd.net_annual_eur,
            "monthly_net_eur": bd.net_monthly_eur,
            "rent_pct_of_net": rent_pct_net,
        })
    afford = pd.concat([afford.reset_index(drop=True), pd.DataFrame(tax_rows)], axis=1)
    afford.to_csv(PROC_DIR / "dublin_rent_affordability.csv", index=False)
    afford.to_sql("fact_dublin_affordability", conn, index=False, if_exists="replace")
    conn.commit()
    conn.close()

    # Headline latest snapshots
    latest_rppi_ym = fact_rppi["year_month"].max()
    dub_rppi_latest = float(fact_rppi[(fact_rppi["year_month"] == latest_rppi_ym) & (fact_rppi["property_group"] == "Dublin - all residential properties")]["index_base2015"].iloc[0])
    exd_rppi_latest = float(fact_rppi[(fact_rppi["year_month"] == latest_rppi_ym) & (fact_rppi["property_group"] == "National excluding Dublin - all residential properties")]["index_base2015"].iloc[0])
    nat_rppi_yoy = float(fact_rppi[(fact_rppi["year_month"] == latest_rppi_ym) & (fact_rppi["property_group"] == "National - all residential properties")]["yoy_pct"].iloc[0])

    latest_unemp_ym = fact_unemp["year_month"].max()
    unemp_latest = float(fact_unemp[(fact_unemp["year_month"] == latest_unemp_ym) & (fact_unemp["age_group"] == "15 - 74 years")]["unemployment_rate"].iloc[0])

    latest_rent_yr = int(county_rent["year"].max())
    dub_rent_latest = float(county_rent[(county_rent["year"] == latest_rent_yr) & (county_rent["county"] == "Dublin")]["avg_rent_eur"].iloc[0])

    latest_earn_q = fact_earn["quarter"].max()
    latest_earn_yr = int(latest_earn_q[:4])
    ict_earn_latest = float(fact_earn[(fact_earn["quarter"] == latest_earn_q) & (fact_earn["sector"] == "Information and communication (J)")]["annualised_eur"].iloc[0])
    all_earn_latest = float(fact_earn[(fact_earn["quarter"] == latest_earn_q) & (fact_earn["sector"] == "All NACE economic sectors")]["annualised_eur"].iloc[0])
    hosp_earn_latest = float(fact_earn[(fact_earn["quarter"] == latest_earn_q) & (fact_earn["sector"] == "Accommodation and food service activities (I)")]["annualised_eur"].iloc[0])

    # Affordability latest year (2025)
    aff_yr = int(afford["year"].max())
    aff_latest = afford[afford["year"] == aff_yr].sort_values("rent_pct_of_net").reset_index(drop=True)
    ict_aff = aff_latest[aff_latest["sector"] == "Information and communication (J)"].iloc[0]
    all_aff = aff_latest[aff_latest["sector"] == "All NACE economic sectors"].iloc[0]

    # --- 4 Publication-Grade Charts ---
    NAVY, TEAL, AMBER, CORAL, SLATE = "#1e3a5f", "#0f766e", "#d97706", "#dc2626", "#64748b"
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#cbd5e1"})

    # Chart 1: RPPI Dublin vs Outside Dublin (2005–2026)
    fig, ax = plt.subplots(figsize=(10.5, 4.7), dpi=160)
    rppi_sub = fact_rppi[fact_rppi["property_group"].isin([
        "Dublin - all residential properties",
        "National excluding Dublin - all residential properties",
        "National - all residential properties",
    ])].copy()
    rppi_sub["dt"] = pd.to_datetime(rppi_sub["year_month"] + "-01")
    for grp, col, lbl, lw in [
        ("Dublin - all residential properties", NAVY, "Dublin (All Properties)", 2.2),
        ("National excluding Dublin - all residential properties", TEAL, "Rest of Ireland (Ex-Dublin)", 2.0),
        ("National - all residential properties", SLATE, "National Average", 1.5),
    ]:
        s = rppi_sub[rppi_sub["property_group"] == grp]
        ax.plot(s["dt"], s["index_base2015"], color=col, linewidth=lw, label=lbl)
    ax.axhline(100, color="#cbd5e1", linestyle="--", linewidth=1)
    ax.text(pd.Timestamp("2005-06-01"), 102, "2015 Base = 100", fontsize=7.5, color=SLATE)
    ax.set_ylabel("Property Price Index (2015 = 100)", fontweight="bold")
    ax.set_title(f"Ireland Residential Property Price Index: Dublin vs Rest of Ireland (to {latest_rppi_ym})", color=NAVY, pad=12)
    ax.legend(frameon=False, loc="upper left", fontsize=8.5)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "01_rppi_dublin_vs_national.png", bbox_inches="tight")
    plt.close(fig)

    # Chart 2: Top 12 Irish Counties by RTB Average Monthly Rent (Latest Year)
    top_counties = county_rent[county_rent["year"] == latest_rent_yr].sort_values("avg_rent_eur", ascending=False).head(12).sort_values("avg_rent_eur", ascending=True)
    fig, ax = plt.subplots(figsize=(9.8, 4.9), dpi=160)
    cols = [CORAL if c == "Dublin" else NAVY for c in top_counties["county"]]
    ax.barh(top_counties["county"], top_counties["avg_rent_eur"], color=cols, height=0.62)
    for i, r in enumerate(top_counties.itertuples()):
        ax.text(r.avg_rent_eur + 25, i, f"€{r.avg_rent_eur:,.0f}/mo", va="center", fontsize=8.2, fontweight="bold" if r.county == "Dublin" else "normal")
    ax.set_xlim(0, top_counties["avg_rent_eur"].max() * 1.22)
    ax.xaxis.set_major_formatter(mtick.StrMethodFormatter("€{x:,.0f}"))
    ax.set_title(f"Top 12 Irish Counties by Average Monthly Rent (RTB / CSO RIA02, {latest_rent_yr})", color=NAVY, pad=12)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "02_county_rents_ireland.png", bbox_inches="tight")
    plt.close(fig)

    # Chart 3: Ireland Annualised Earnings by Sector (Latest Quarter) vs Monthly Unemployment Trend
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(11.2, 4.7), dpi=160)
    es = fact_earn[fact_earn["quarter"] == latest_earn_q].copy()
    es["short"] = es["sector"].map(SHORT_SECTOR_MAP)
    es["net_annual_eur"] = es["annualised_eur"].map(lambda g: calculate_irish_net_pay(float(g), tax_year=latest_earn_yr).net_annual_eur)
    es["eff_tax_pct"] = es["annualised_eur"].map(lambda g: calculate_irish_net_pay(float(g), tax_year=latest_earn_yr).effective_tax_rate_pct)
    es = es.sort_values("annualised_eur", ascending=True)
    ecols = [TEAL if s == "ICT (J)" else (SLATE if s == "All Sectors Avg" else NAVY) for s in es["short"]]
    axL.barh(es["short"], es["annualised_eur"] / 1000, color=ecols, height=0.60)
    for i, r in enumerate(es.itertuples()):
        axL.text(r.annualised_eur / 1000 + 1.2, i, f"€{r.annualised_eur/1000:.1f}k", va="center", fontsize=8)
    axL.set_xlim(0, es["annualised_eur"].max() / 1000 * 1.24)
    axL.xaxis.set_major_formatter(mtick.StrMethodFormatter("€{x:.0f}k"))
    axL.set_title(f"Annualised Gross Earnings ({latest_earn_q})", color=NAVY, fontsize=10.5)

    u_sub = fact_unemp[(fact_unemp["age_group"] == "15 - 74 years") & (fact_unemp["year"] >= 2015)].copy()
    u_sub["dt"] = pd.to_datetime(u_sub["year_month"] + "-01")
    axR.plot(u_sub["dt"], u_sub["unemployment_rate"], color=CORAL, linewidth=2.0)
    axR.fill_between(u_sub["dt"], u_sub["unemployment_rate"], color=CORAL, alpha=0.10)
    axR.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axR.set_title(f"Unemployment Rate 15–74 (2015 to {latest_unemp_ym})", color=NAVY, fontsize=10.5)
    axR.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout(pad=1.6)
    fig.savefig(FIG_DIR / "03_sector_earnings_and_unemployment.png", bbox_inches="tight")
    plt.close(fig)

    # Chart 4: Two-Panel Dublin Affordability — (Left) Historical Gross Trend, (Right) 2025 Gross vs Net Take-Home
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(11.8, 4.9), dpi=160)
    for sec, col, lbl in [
        ("Information and communication (J)", TEAL, "ICT (J)"),
        ("All NACE economic sectors", NAVY, "All Sectors Avg"),
        ("Wholesale and retail trade; repair of motor vehicles and motorcycles (G)", AMBER, "Retail & Trade (G)"),
        ("Accommodation and food service activities (I)", CORAL, "Hospitality (I)"),
    ]:
        s = afford[afford["sector"] == sec].sort_values("year")
        axL.plot(s["year"], s["rent_pct_of_gross"], color=col, marker="o", markersize=3.2, linewidth=1.9, label=lbl)
    axL.axhline(30, color="#64748b", linestyle="--", linewidth=1.0)
    axL.text(2008.2, 31.5, "30% Gross Benchmark", fontsize=7.6, color=SLATE)
    axL.xaxis.set_major_locator(mtick.MaxNLocator(integer=True))
    axL.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axL.set_ylabel("Annual Rent as % of Gross Pay", fontweight="bold")
    axL.set_title(f"Historical Dublin Rent % of Gross Pay (2008–{aff_yr})", color=NAVY, fontsize=10.3)
    axL.legend(frameon=False, loc="upper left", fontsize=7.8, ncol=2)
    axL.grid(axis="y", linestyle="--", alpha=0.35)

    aff_plot = aff_latest.sort_values("rent_pct_of_net", ascending=True)
    y_pos = np.arange(len(aff_plot))
    bar_h = 0.36
    axR.barh(y_pos - bar_h / 2, aff_plot["rent_pct_of_gross"], height=bar_h, color="#94a3b8", label="Gross Pay %")
    axR.barh(y_pos + bar_h / 2, aff_plot["rent_pct_of_net"], height=bar_h, color=CORAL, label="Net Take-Home % (PAYE+USC+PRSI)")
    for i, r in enumerate(aff_plot.itertuples()):
        axR.text(r.rent_pct_of_gross + 1.5, i - bar_h / 2, f"{r.rent_pct_of_gross:.1f}%", va="center", fontsize=7.6, color="#475569")
        axR.text(r.rent_pct_of_net + 1.5, i + bar_h / 2, f"{r.rent_pct_of_net:.1f}%", va="center", fontsize=7.8, fontweight="bold", color=CORAL)
    axR.set_yticks(y_pos)
    axR.set_yticklabels(aff_plot["sector_short"], fontsize=8.5)
    axR.set_xlim(0, aff_plot["rent_pct_of_net"].max() * 1.24)
    axR.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axR.axvline(30, color="#64748b", linestyle="--", linewidth=0.9)
    axR.set_title(f"{aff_yr} Dublin Rent Burden: Gross vs Net Take-Home", color=NAVY, fontsize=10.3)
    axR.legend(frameon=False, loc="lower right", fontsize=7.8)
    axR.grid(axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout(pad=1.6)
    fig.savefig(FIG_DIR / "04_dublin_rent_affordability.png", bbox_inches="tight")
    plt.close(fig)

    # DATA_SOURCE.md
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows_md = "\n".join(f"| `{k}` | https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/{k.replace('.csv','')}/CSV/1.0/en | {sz} MB | `{h}` |" for k, (sz, h) in hashes.items())
    (ROOT / "DATA_SOURCE.md").write_text(f"""# Data Source & Provenance

- **Publisher:** Central Statistics Office Ireland (`data.cso.ie` / PxStat REST API v1)
- **License:** Irish Public Sector Information (Open Data, attribution required)
- **Refreshed At:** {now_utc}
- **Tax Schedule Reference:** Revenue.ie Budget 2025 / 2026 Single-Person PAYE, USC & Class A1 PRSI bands (`scripts/irish_tax.py`)

| File | Official Endpoint | Size | SHA-256 |
|---|---|---:|---|
{rows_md}
""", encoding="utf-8")

    # Save summary JSON
    summary = {
        "latest": {
            "rppi_ym": latest_rppi_ym,
            "dublin_rppi": dub_rppi_latest,
            "ex_dublin_rppi": exd_rppi_latest,
            "national_rppi_yoy": nat_rppi_yoy,
            "unemp_ym": latest_unemp_ym,
            "unemp_rate": unemp_latest,
            "rent_yr": latest_rent_yr,
            "dublin_monthly_rent": dub_rent_latest,
            "earn_q": latest_earn_q,
            "ict_annual_eur": ict_earn_latest,
            "all_annual_eur": all_earn_latest,
            "hosp_annual_eur": hosp_earn_latest,
            "aff_yr": aff_yr,
            "ict_rent_pct_gross": float(ict_aff["rent_pct_of_gross"]),
            "ict_rent_pct_net": float(ict_aff["rent_pct_of_net"]),
            "all_rent_pct_gross": float(all_aff["rent_pct_of_gross"]),
            "all_rent_pct_net": float(all_aff["rent_pct_of_net"]),
            "ict_net_annual_eur": float(ict_aff["annual_net_eur"]),
            "all_net_annual_eur": float(all_aff["annual_net_eur"]),
        },
        "top_counties": top_counties.sort_values("avg_rent_eur", ascending=False).to_dict(orient="records"),
        "earnings_latest": es[["short", "avg_weekly_eur", "annualised_eur", "net_annual_eur", "eff_tax_pct"]].sort_values("annualised_eur", ascending=False).to_dict(orient="records"),
        "afford_latest": aff_latest.to_dict(orient="records"),
        "rppi_annual": rppi_sub.groupby(["year", "property_group"], as_index=False)["index_base2015"].mean().round(1).pivot(index="year", columns="property_group", values="index_base2015").reset_index().fillna(0).to_dict(orient="records"),
    }
    (REP_DIR / "summary_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Standalone Interactive HTML Dashboard (Apple/Google-inspired visual hierarchy)
    dj = json.dumps(summary)
    (DASH_DIR / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ireland Housing Affordability &amp; Labour Analytics — CSO.ie</title>
<style>
  :root {{
    --bg: #f5f5f7;
    --surface: #ffffff;
    --surface-muted: #f8fafc;
    --text: #1d1d1f;
    --muted: #6e6e73;
    --border: rgba(15, 23, 42, 0.08);
    --blue: #0071e3;
    --navy: #1d3557;
    --teal: #0f766e;
    --coral: #d93025;
    --amber: #d97706;
    --shadow: 0 1px 2px rgba(15,23,42,0.04), 0 8px 24px rgba(15,23,42,0.04);
  }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    -webkit-font-smoothing: antialiased;
    padding: 28px 20px 44px;
    line-height: 1.45;
  }}
  .wrap {{ max-width: 1180px; margin: 0 auto; }}
  .hero {{
    display: flex; justify-content: space-between; align-items: flex-end; flex-wrap: wrap; gap: 16px;
    margin-bottom: 24px;
  }}
  .eyebrow {{ font-size: 0.75rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--blue); margin-bottom: 6px; }}
  h1 {{ font-size: 1.85rem; font-weight: 700; letter-spacing: -0.025em; color: var(--text); }}
  .sub {{ font-size: 0.92rem; color: var(--muted); margin-top: 4px; max-width: 720px; }}
  .pill {{
    background: var(--surface); border: 1px solid var(--border); color: var(--text);
    padding: 7px 14px; border-radius: 999px; font-size: 0.78rem; font-weight: 600;
    box-shadow: 0 1px 2px rgba(0,0,0,0.03);
  }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .kpi {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    padding: 18px 18px 16px; box-shadow: var(--shadow);
  }}
  .kpi .lbl {{ font-size: 0.74rem; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .val {{ font-size: 1.55rem; font-weight: 700; letter-spacing: -0.02em; margin-top: 6px; font-variant-numeric: tabular-nums; }}
  .kpi.coral .val {{ color: var(--coral); }}
  .kpi.teal .val {{ color: var(--teal); }}
  .kpi.blue .val {{ color: var(--blue); }}
  .kpi .hint {{ font-size: 0.78rem; color: var(--muted); margin-top: 4px; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  @media(max-width: 880px) {{ .grid {{ grid-template-columns: 1fr; }} }}
  .card {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 18px;
    padding: 22px; box-shadow: var(--shadow);
  }}
  .full {{ grid-column: 1 / -1; }}
  .card-head {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 14px; }}
  h2 {{ font-size: 1.05rem; font-weight: 650; letter-spacing: -0.015em; color: var(--text); }}
  .card-note {{ font-size: 0.82rem; color: var(--muted); margin-top: 2px; }}
  .segmented {{
    display: inline-flex; background: #eceef2; padding: 3px; border-radius: 10px; gap: 2px;
  }}
  .segmented button {{
    border: none; background: transparent; padding: 6px 13px; border-radius: 8px;
    font-size: 0.8rem; font-weight: 600; color: var(--muted); cursor: pointer; transition: all 0.15s ease;
  }}
  .segmented button.active {{
    background: var(--surface); color: var(--text); box-shadow: 0 1px 3px rgba(0,0,0,0.08);
  }}
  .bar-row {{ display: flex; align-items: center; gap: 10px; margin-bottom: 10px; font-size: 0.84rem; }}
  .bar-lbl {{ width: 145px; flex-shrink: 0; font-weight: 500; color: var(--text); }}
  .bar-track {{ flex: 1; background: #eef1f5; height: 12px; border-radius: 999px; overflow: hidden; position: relative; }}
  .bar-fill {{ height: 100%; border-radius: 999px; transition: width 0.25s ease; background: var(--navy); }}
  .bar-fill.dub {{ background: var(--coral); }}
  .bar-fill.net {{ background: var(--coral); }}
  .bar-fill.gross {{ background: var(--blue); }}
  .bar-fill.ok {{ background: var(--teal); }}
  .bar-val {{ width: 92px; text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
  th, td {{ padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
  th {{ color: var(--muted); font-size: 0.73rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }}
  tr:last-child td {{ border-bottom: none; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .tag {{
    display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.74rem; font-weight: 600;
  }}
  .tag.high {{ background: #fde8e8; color: #b91c1c; }}
  .tag.mid {{ background: #fef3c7; color: #92400e; }}
  .tag.ok {{ background: #dcfce7; color: #166534; }}
  .calc-grid {{ display: grid; grid-template-columns: 1.1fr 1fr; gap: 18px; align-items: center; }}
  @media(max-width: 780px) {{ .calc-grid {{ grid-template-columns: 1fr; }} }}
  .slider-wrap {{ background: var(--surface-muted); border: 1px solid var(--border); border-radius: 14px; padding: 16px; }}
  .slider-wrap input[type=range] {{ width: 100%; accent-color: var(--blue); margin: 10px 0; }}
  .presets {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
  .presets button {{
    border: 1px solid var(--border); background: var(--surface); border-radius: 999px;
    padding: 4px 10px; font-size: 0.75rem; font-weight: 500; cursor: pointer; color: var(--text);
  }}
  .presets button:hover {{ border-color: var(--blue); color: var(--blue); }}
  .calc-out {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }}
  .mini {{ background: var(--surface-muted); border: 1px solid var(--border); border-radius: 12px; padding: 12px; }}
  .mini .ml {{ font-size: 0.72rem; color: var(--muted); text-transform: uppercase; font-weight: 600; }}
  .mini .mv {{ font-size: 1.12rem; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
  .foot {{ text-align: center; font-size: 0.78rem; color: var(--muted); margin-top: 22px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div>
      <div class="eyebrow">Central Statistics Office Ireland &middot; PxStat Open Data</div>
      <h1>Ireland Housing Affordability &amp; Labour Market</h1>
      <div class="sub">Official CSO statistics (HPM09, RIA02, EHQ03, MUM01, QLF18) paired with deterministic Revenue.ie 2025/2026 PAYE, USC &amp; Class A1 PRSI net take-home modelling.</div>
    </div>
    <span class="pill" id="coveragePill">CSO.ie Data</span>
  </div>

  <div class="kpis" id="kpis"></div>

  <div class="grid">
    <div class="card full">
      <div class="card-head">
        <div>
          <h2>Dublin Annual Rent Burden: Gross vs Net Take-Home (<span id="affYr"></span>)</h2>
          <div class="card-note">Toggle between pre-tax gross earnings and post-tax single-person take-home pay (PAYE + USC + PRSI).</div>
        </div>
        <div class="segmented" role="tablist" aria-label="Gross or Net view">
          <button id="btnBoth" class="active" onclick="setMode('both')">Side-by-Side</button>
          <button id="btnNet" onclick="setMode('net')">Net Take-Home</button>
          <button id="btnGross" onclick="setMode('gross')">Gross Pay</button>
        </div>
      </div>
      <div id="affBars" style="margin-bottom:16px;"></div>
      <table id="affTbl"></table>
    </div>

    <div class="card full">
      <div class="card-head">
        <div>
          <h2>Interactive Irish 2025 PAYE + USC + PRSI Rent Burden Calculator</h2>
          <div class="card-note">Single person, Class A1 PRSI, €44,000 SRCOP, €4,000 combined credits, against 2025 Dublin average rent (<span id="calcRentLbl"></span>).</div>
        </div>
      </div>
      <div class="calc-grid">
        <div class="slider-wrap">
          <div style="display:flex;justify-content:space-between;align-items:baseline;">
            <span style="font-size:0.82rem;font-weight:600;color:var(--muted);">Annual Gross Salary</span>
            <span id="salVal" style="font-size:1.35rem;font-weight:700;font-variant-numeric:tabular-nums;">€52,589</span>
          </div>
          <input id="salSlider" type="range" min="20000" max="150000" step="500" value="52589" oninput="updateCalc(this.value)">
          <div class="presets">
            <button onclick="setSal(24320)">Hospitality (€24.3k)</button>
            <button onclick="setSal(38518)">Retail (€38.5k)</button>
            <button onclick="setSal(52589)">All-Sector Avg (€52.6k)</button>
            <button onclick="setSal(63837)">Prof/Tech (€63.8k)</button>
            <button onclick="setSal(89712)">ICT Avg (€89.7k)</button>
          </div>
        </div>
        <div class="calc-out" id="calcOut"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <h2>Top 12 Irish Counties — Avg Monthly Rent (<span id="rentYr"></span>)</h2>
          <div class="card-note">RTB / CSO RIA02 (all bedrooms, all property types)</div>
        </div>
      </div>
      <div id="rentBars"></div>
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <h2>Annualised Sector Earnings (<span id="earnQ"></span>)</h2>
          <div class="card-note">CSO EHQ03 gross pay &amp; estimated 2026 net take-home</div>
        </div>
      </div>
      <table id="earnTbl"></table>
    </div>
  </div>

  <div class="foot">Sources: Central Statistics Office Ireland (data.cso.ie) &middot; Revenue.ie 2025/2026 PAYE/USC/PRSI Schedules</div>
</div>
<script>
const D = {dj}, L = D.latest;
const eur = n => "€" + Math.round(n).toLocaleString("en-IE");
let mode = "both";

document.getElementById("coveragePill").textContent = `Updated through ${{L.unemp_ym}} · RPPI ${{L.rppi_ym}}`;
document.getElementById("rentYr").textContent = L.rent_yr;
document.getElementById("earnQ").textContent = L.earn_q;
document.getElementById("affYr").textContent = L.aff_yr;
document.getElementById("calcRentLbl").textContent = eur(L.dublin_monthly_rent) + "/mo";

document.getElementById("kpis").innerHTML = [
  ["coral", "Dublin Avg Rent", eur(L.dublin_monthly_rent) + "/mo", `${{eur(L.dublin_monthly_rent * 12)}}/yr (RIA02 ${{L.rent_yr}})`],
  ["coral", "All-Sector Net Burden", L.all_rent_pct_net.toFixed(1) + "%", `vs ${{L.all_rent_pct_gross.toFixed(1)}}% of gross pay`],
  ["teal", "ICT Net Burden", L.ict_rent_pct_net.toFixed(1) + "%", `vs ${{L.ict_rent_pct_gross.toFixed(1)}}% of gross pay`],
  ["blue", "Dublin RPPI", L.dublin_rppi.toFixed(1), `Ex-Dublin ${{L.ex_dublin_rppi.toFixed(1)}} (2015=100)`],
  ["", "ICT Annual Gross", eur(L.ict_annual_eur), `All-sector avg ${{eur(L.all_annual_eur)}} (${{L.earn_q}})`],
  ["teal", "Unemployment (15–74)", L.unemp_rate.toFixed(1) + "%", `Seasonally adjusted (${{L.unemp_ym}})`],
].map(([c,l,v,h]) => `<div class="kpi ${{c}}"><div class="lbl">${{l}}</div><div class="val">${{v}}</div><div class="hint">${{h}}</div></div>`).join("");

function badge(pct) {{
  if (pct <= 35) return `<span class="tag ok">${{pct.toFixed(1)}}%</span>`;
  if (pct <= 60) return `<span class="tag mid">${{pct.toFixed(1)}}%</span>`;
  return `<span class="tag high">${{pct.toFixed(1)}}%</span>`;
}}

function renderAfford() {{
  const maxPct = Math.max(...D.afford_latest.map(a => a.rent_pct_of_net), 100);
  document.getElementById("affBars").innerHTML = D.afford_latest.map(a => {{
    if (mode === "gross") {{
      return `<div class="bar-row"><span class="bar-lbl">${{a.sector_short}}</span><div class="bar-track"><div class="bar-fill gross" style="width:${{Math.min(100, 100*a.rent_pct_of_gross/maxPct).toFixed(1)}}%"></div></div><span class="bar-val">${{a.rent_pct_of_gross.toFixed(1)}}% gross</span></div>`;
    }}
    if (mode === "net") {{
      return `<div class="bar-row"><span class="bar-lbl">${{a.sector_short}}</span><div class="bar-track"><div class="bar-fill net" style="width:${{Math.min(100, 100*a.rent_pct_of_net/maxPct).toFixed(1)}}%"></div></div><span class="bar-val">${{a.rent_pct_of_net.toFixed(1)}}% net</span></div>`;
    }}
    return `<div class="bar-row">
      <span class="bar-lbl">${{a.sector_short}}</span>
      <div style="flex:1;display:flex;flex-direction:column;gap:4px;">
        <div class="bar-track"><div class="bar-fill gross" style="width:${{Math.min(100, 100*a.rent_pct_of_gross/maxPct).toFixed(1)}}%"></div></div>
        <div class="bar-track"><div class="bar-fill net" style="width:${{Math.min(100, 100*a.rent_pct_of_net/maxPct).toFixed(1)}}%"></div></div>
      </div>
      <span class="bar-val" style="width:130px;font-size:0.79rem;">${{a.rent_pct_of_gross.toFixed(1)}}% &rarr; <span style="color:var(--coral)">${{a.rent_pct_of_net.toFixed(1)}}%</span></span>
    </div>`;
  }}).join("");

  document.getElementById("affTbl").innerHTML = `<tr>
    <th>Sector</th><th class="num">Gross / yr</th><th class="num">Est. Tax</th><th class="num">Net / yr</th><th class="num">Rent % Gross</th><th class="num">Rent % Net</th>
  </tr>` + D.afford_latest.map(a => `<tr>
    <td><strong>${{a.sector_short}}</strong></td>
    <td class="num">${{eur(a.annual_gross_eur)}}</td>
    <td class="num">${{eur(a.total_tax_eur)}} (${{a.effective_tax_rate_pct.toFixed(1)}}%)</td>
    <td class="num"><strong>${{eur(a.annual_net_eur)}}</strong></td>
    <td class="num">${{a.rent_pct_of_gross.toFixed(1)}}%</td>
    <td class="num">${{badge(a.rent_pct_of_net)}}</td>
  </tr>`).join("");
}}

function setMode(m) {{
  mode = m;
  document.getElementById("btnBoth").classList.toggle("active", m === "both");
  document.getElementById("btnNet").classList.toggle("active", m === "net");
  document.getElementById("btnGross").classList.toggle("active", m === "gross");
  renderAfford();
}}

function calcIrishTax2025(gross) {{
  const paye = Math.max(0, Math.min(gross, 44000) * 0.20 + Math.max(0, gross - 44000) * 0.40 - 4000);
  let usc = 0;
  if (gross > 13000) {{
    usc += Math.min(gross, 12012) * 0.005;
    usc += Math.max(0, Math.min(gross, 27382) - 12012) * 0.02;
    usc += Math.max(0, Math.min(gross, 70044) - 27382) * 0.03;
    usc += Math.max(0, gross - 70044) * 0.08;
  }}
  const prsi = gross <= 18304 ? 0 : gross * 0.04125;
  const total = paye + usc + prsi;
  const net = Math.max(0, gross - total);
  return {{ paye, usc, prsi, total, net, eff: gross > 0 ? (total / gross) * 100 : 0 }};
}}

function updateCalc(val) {{
  const g = Number(val);
  document.getElementById("salVal").textContent = eur(g);
  const t = calcIrishTax2025(g);
  const annualRent = L.dublin_monthly_rent * 12;
  const pctGross = (annualRent / g) * 100;
  const pctNet = (annualRent / t.net) * 100;
  document.getElementById("calcOut").innerHTML = `
    <div class="mini"><div class="ml">Net Take-Home / mo</div><div class="mv">${{eur(t.net / 12)}}</div></div>
    <div class="mini"><div class="ml">Effective Tax Rate</div><div class="mv">${{t.eff.toFixed(1)}}%</div></div>
    <div class="mini"><div class="ml">Rent % of Gross</div><div class="mv" style="color:var(--blue)">${{pctGross.toFixed(1)}}%</div></div>
    <div class="mini"><div class="ml">Rent % of Net</div><div class="mv" style="color:var(--coral)">${{pctNet.toFixed(1)}}%</div></div>
  `;
}}
function setSal(v) {{ document.getElementById("salSlider").value = v; updateCalc(v); }}

const maxRent = Math.max(...D.top_counties.map(c => c.avg_rent_eur));
document.getElementById("rentBars").innerHTML = D.top_counties.map(c =>
  `<div class="bar-row"><span class="bar-lbl">${{c.county}}</span><div class="bar-track"><div class="bar-fill ${{c.county==="Dublin"?"dub":""}}" style="width:${{(100*c.avg_rent_eur/maxRent).toFixed(1)}}%"></div></div><span class="bar-val">${{eur(c.avg_rent_eur)}}/mo</span></div>`
).join("");

document.getElementById("earnTbl").innerHTML = `<tr><th>Sector</th><th class="num">Gross / yr</th><th class="num">Est. Net / yr</th><th class="num">Eff. Tax</th></tr>` +
  D.earnings_latest.map(e => `<tr><td>${{e.short}}</td><td class="num">${{eur(e.annualised_eur)}}</td><td class="num"><strong>${{eur(e.net_annual_eur)}}</strong></td><td class="num">${{e.eff_tax_pct.toFixed(1)}}%</td></tr>`).join("");

renderAfford();
updateCalc(52589);
</script>
</body>
</html>""", encoding="utf-8")

    print(
        f"PROJECT #2 DONE: Dublin rent €{dub_rent_latest:,.2f}/mo ({latest_rent_yr}) | "
        f"ICT gross {ict_aff['rent_pct_of_gross']:.1f}% -> net {ict_aff['rent_pct_of_net']:.1f}% | "
        f"All-sector gross {all_aff['rent_pct_of_gross']:.1f}% -> net {all_aff['rent_pct_of_net']:.1f}% | "
        f"Unemp {unemp_latest:.1f}% ({latest_unemp_ym}) | RPPI Dublin {dub_rppi_latest} ({latest_rppi_ym})"
    )


if __name__ == "__main__":
    main()
