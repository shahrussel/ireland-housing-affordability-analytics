#!/usr/bin/env python3
"""
irish_tax.py
Deterministic Irish PAYE + USC + PRSI Net Take-Home Pay Calculator (Single Person, Class A1).

Statutory parameters follow Revenue.ie Budget 2025 and Budget 2026 schedules:
  - PAYE (Income Tax):
      * Standard rate cut-off point (SRCOP): €44,000 @ 20%, balance @ 40%
      * Tax credits: Personal Credit (€2,000) + Employee PAYE Credit (€2,000) = €4,000
  - USC (Universal Social Charge):
      * Exempt if annual gross income <= €13,000
      * 2025 bands: 0.5% to €12,012 | 2% to €27,382 | 3% to €70,044 | 8% above €70,044
      * 2026 bands: 0.5% to €12,012 | 2% to €28,700 | 3% to €70,044 | 8% above €70,044
  - PRSI (Class A1 Employee):
      * Exempt if weekly earnings <= €352 (€18,304/year)
      * 2025 effective annualised rate: 4.125% (4.1% Jan-Sep, 4.2% Oct-Dec)
      * 2026 effective annualised rate: 4.2375% (4.2% Jan-Sep, 4.35% Oct-Dec)
"""
from __future__ import annotations

from dataclasses import dataclass

TAX_RULES = {
    2025: {
        "srcop": 44_000.0,
        "std_rate": 0.20,
        "high_rate": 0.40,
        "credits": 4_000.0,
        "usc_exempt": 13_000.0,
        "usc_bands": [
            (12_012.0, 0.005),
            (27_382.0, 0.02),
            (70_044.0, 0.03),
            (float("inf"), 0.08),
        ],
        "prsi_exempt": 18_304.0,  # €352/week * 52
        "prsi_rate": 0.04125,     # 4.1% (9m) + 4.2% (3m)
    },
    2026: {
        "srcop": 44_000.0,
        "std_rate": 0.20,
        "high_rate": 0.40,
        "credits": 4_000.0,
        "usc_exempt": 13_000.0,
        "usc_bands": [
            (12_012.0, 0.005),
            (28_700.0, 0.02),
            (70_044.0, 0.03),
            (float("inf"), 0.08),
        ],
        "prsi_exempt": 18_304.0,
        "prsi_rate": 0.042375,    # 4.2% (9m) + 4.35% (3m)
    },
}


@dataclass(frozen=True)
class IrishNetPayBreakdown:
    tax_year: int
    gross_annual_eur: float
    paye_eur: float
    usc_eur: float
    prsi_eur: float
    total_tax_eur: float
    net_annual_eur: float
    net_monthly_eur: float
    effective_tax_rate_pct: float


def calculate_irish_net_pay(gross_annual_eur: float, tax_year: int = 2025) -> IrishNetPayBreakdown:
    """Compute deterministic single-person Irish net take-home pay (PAYE + USC + PRSI)."""
    if gross_annual_eur < 0:
        raise ValueError("gross_annual_eur must be non-negative")
    rules = TAX_RULES.get(tax_year, TAX_RULES[2025])

    gross = float(gross_annual_eur)
    if gross == 0.0:
        return IrishNetPayBreakdown(tax_year, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    # 1. PAYE Income Tax
    std_part = min(gross, rules["srcop"]) * rules["std_rate"]
    high_part = max(0.0, gross - rules["srcop"]) * rules["high_rate"]
    paye = max(0.0, std_part + high_part - rules["credits"])

    # 2. USC
    if gross <= rules["usc_exempt"]:
        usc = 0.0
    else:
        usc = 0.0
        prev_cap = 0.0
        for cap, rate in rules["usc_bands"]:
            taxable = max(0.0, min(gross, cap) - prev_cap)
            usc += taxable * rate
            prev_cap = cap
            if gross <= cap:
                break

    # 3. PRSI (Class A1)
    prsi = 0.0 if gross <= rules["prsi_exempt"] else gross * rules["prsi_rate"]

    total_tax = paye + usc + prsi
    net_annual = max(0.0, gross - total_tax)
    eff_rate = (total_tax / gross) * 100.0

    return IrishNetPayBreakdown(
        tax_year=tax_year,
        gross_annual_eur=round(gross, 2),
        paye_eur=round(paye, 2),
        usc_eur=round(usc, 2),
        prsi_eur=round(prsi, 2),
        total_tax_eur=round(total_tax, 2),
        net_annual_eur=round(net_annual, 2),
        net_monthly_eur=round(net_annual / 12.0, 2),
        effective_tax_rate_pct=round(eff_rate, 2),
    )


if __name__ == "__main__":
    for label, salary in [("Hospitality", 24_320), ("All Sectors Avg", 52_589), ("ICT", 89_712)]:
        res = calculate_irish_net_pay(salary, tax_year=2025)
        print(
            f"{label:16s} | Gross €{res.gross_annual_eur:>9,.2f} | "
            f"PAYE €{res.paye_eur:>8,.2f} | USC €{res.usc_eur:>7,.2f} | PRSI €{res.prsi_eur:>7,.2f} | "
            f"Net €{res.net_annual_eur:>9,.2f} ({res.effective_tax_rate_pct:.1f}% eff. tax)"
        )
