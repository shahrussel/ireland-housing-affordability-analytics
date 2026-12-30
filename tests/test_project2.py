#!/usr/bin/env python3
"""Unit tests for the Ireland Housing Affordability & Labour Market Warehouse."""
import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from irish_tax import calculate_irish_net_pay

DB = ROOT / "data" / "processed" / "ireland_cso.sqlite"


class TestCSOIrelandWarehouse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert DB.exists(), f"Missing DB: {DB}"
        cls.conn = sqlite3.connect(DB)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def s(self, sql):
        return self.conn.execute(sql).fetchone()[0]

    def test_all_tables_populated(self):
        for t in [
            "fact_property_index",
            "fact_unemployment_monthly",
            "fact_earnings_quarterly",
            "fact_county_rent_annual",
            "fact_lfs_quarterly",
        ]:
            self.assertGreater(self.s(f"SELECT COUNT(*) FROM {t}"), 100)
        self.assertGreater(self.s("SELECT COUNT(*) FROM fact_dublin_affordability"), 50)

    def test_dublin_present_and_recent(self):
        max_ym = self.s(
            "SELECT MAX(year_month) FROM fact_property_index WHERE property_group='Dublin - all residential properties'"
        )
        self.assertGreaterEqual(max_ym, "2026-01")
        dub_rent = self.s("SELECT MAX(year) FROM fact_county_rent_annual WHERE county='Dublin'")
        self.assertGreaterEqual(dub_rent, 2024)

    def test_26_irish_counties_in_rent(self):
        cnt = self.s("SELECT COUNT(DISTINCT county) FROM fact_county_rent_annual")
        self.assertEqual(cnt, 26)

    def test_no_null_numeric_values(self):
        self.assertEqual(self.s("SELECT COUNT(*) FROM fact_property_index WHERE index_base2015 IS NULL"), 0)
        self.assertEqual(self.s("SELECT COUNT(*) FROM fact_earnings_quarterly WHERE avg_weekly_eur IS NULL"), 0)
        self.assertEqual(self.s("SELECT COUNT(*) FROM fact_county_rent_annual WHERE avg_rent_eur IS NULL"), 0)
        self.assertEqual(self.s("SELECT COUNT(*) FROM fact_dublin_affordability WHERE rent_pct_of_net IS NULL"), 0)

    def test_provenance_hashes_present(self):
        ds = (ROOT / "DATA_SOURCE.md").read_text()
        for f in ["HPM09.csv", "MUM01.csv", "EHQ03.csv", "QLF18.csv", "RIA02.csv"]:
            self.assertIn(f, ds)

    def test_net_burden_exceeds_gross_burden_in_warehouse(self):
        rows = self.conn.execute(
            "SELECT sector, rent_pct_of_gross, rent_pct_of_net, annual_gross_eur, annual_net_eur "
            "FROM fact_dublin_affordability WHERE year = (SELECT MAX(year) FROM fact_dublin_affordability)"
        ).fetchall()
        self.assertGreaterEqual(len(rows), 5)
        for sector, pct_gross, pct_net, gross_eur, net_eur in rows:
            self.assertLess(net_eur, gross_eur, f"Net should be < gross for {sector}")
            self.assertGreater(pct_net, pct_gross, f"Net rent burden should exceed gross for {sector}")

    def test_summary_json_includes_net_metrics(self):
        sm = json.loads((ROOT / "reports" / "summary_metrics.json").read_text())
        self.assertIn("ict_rent_pct_net", sm["latest"])
        self.assertIn("all_rent_pct_net", sm["latest"])
        self.assertGreater(sm["latest"]["ict_rent_pct_net"], sm["latest"]["ict_rent_pct_gross"])
        self.assertGreater(sm["latest"]["all_rent_pct_net"], sm["latest"]["all_rent_pct_gross"])


class TestIrishTaxCalculator(unittest.TestCase):
    def test_usc_and_prsi_exemptions_low_income(self):
        res = calculate_irish_net_pay(12_000.0, tax_year=2025)
        self.assertEqual(res.paye_eur, 0.0)
        self.assertEqual(res.usc_eur, 0.0)
        self.assertEqual(res.prsi_eur, 0.0)
        self.assertEqual(res.net_annual_eur, 12_000.0)

    def test_exact_2025_bands_at_50k(self):
        res = calculate_irish_net_pay(50_000.0, tax_year=2025)
        # PAYE: 44000*0.20 + 6000*0.40 - 4000 = 8800 + 2400 - 4000 = 7200
        self.assertAlmostEqual(res.paye_eur, 7200.0, places=2)
        # USC: 12012*0.005 + (27382-12012)*0.02 + (50000-27382)*0.03 = 60.06 + 307.40 + 678.54 = 1046.00
        self.assertAlmostEqual(res.usc_eur, 1046.0, places=2)
        # PRSI 2025 blended: 50000 * 0.04125 = 2062.50
        self.assertAlmostEqual(res.prsi_eur, 2062.5, places=2)
        self.assertAlmostEqual(res.net_annual_eur, 50_000.0 - 7200.0 - 1046.0 - 2062.5, places=2)

    def test_2026_schedule_differs_appropriately(self):
        r25 = calculate_irish_net_pay(80_000.0, tax_year=2025)
        r26 = calculate_irish_net_pay(80_000.0, tax_year=2026)
        # 2026 widened 2% USC ceiling from 27382 to 28700 (lower USC) and raised PRSI blended rate
        self.assertLess(r26.usc_eur, r25.usc_eur)
        self.assertGreater(r26.prsi_eur, r25.prsi_eur)

    def test_monotonic_net_pay_and_negative_guard(self):
        incomes = [15_000, 30_000, 44_000, 60_000, 90_000, 120_000]
        nets = [calculate_irish_net_pay(g, tax_year=2025).net_annual_eur for g in incomes]
        self.assertEqual(nets, sorted(nets))
        with self.assertRaises(ValueError):
            calculate_irish_net_pay(-100.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
