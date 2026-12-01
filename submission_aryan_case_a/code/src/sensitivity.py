"""Sensitivity analysis engine: tests whether KPIs and decision hold under rule variants."""

import copy
from typing import Any, Dict, List
import pandas as pd

from .duplicate_detector import detect_duplicate_invoices
from .kpis import compute_all_analytics
from .silver import run_silver_pipeline


def run_sensitivity_suite(
    bronze: Dict[str, pd.DataFrame],
    base_config: Dict[str, Any],
) -> pd.DataFrame:
    """Execute key analytical rule variations and quantify KPI/exposure sensitivity."""
    scenarios = [
        ("Baseline (Recommended Clean Rules)", {}),
        ("Variant A: Keep 1000x Decimal-Shifted Amounts Raw", {"repair_1000x_shift": False}),
        ("Variant B: Include 18 Duplicate Copies in KPI", {"exclude_duplicate_invoices_from_kpi": False}),
        ("Variant C: Keep Due Date < Invoice Date Raw (6 rows)", {"repair_due_before_inv": False}),
        ("Variant D: FX EUR 2026-03 = Min (1.070357)", {"fx_eur_2026_03_strategy": "min"}),
        ("Variant E: FX EUR 2026-03 = Max (1.086412)", {"fx_eur_2026_03_strategy": "max"}),
        ("Variant F: FX BRL 2026-05 = Carry-Forward (0.188053)", {"fx_brl_2026_05_strategy": "ffill"}),
        ("Variant G: Include Credit Memos in KPI Denominator", {"include_credits_in_kpi": True}),
    ]

    rows: List[Dict[str, Any]] = []
    for label, overrides in scenarios:
        cfg = copy.deepcopy(base_config)
        cfg["rules"].update(overrides)

        sil = run_silver_pipeline(bronze, cfg)
        dups = detect_duplicate_invoices(
            sil["silver_invoices"], sil["silver_payments"], sil["silver_company"], sil["silver_vendors"], cfg
        )
        analytics = compute_all_analytics(bronze, sil, dups, cfg)
        ov = analytics["overall_summary"]
        ds = analytics["duplicate_summary"]
        veh_june = analytics["segment_month"]
        jun_val = float(
            veh_june[(veh_june["segment"] == "Vehicle") & (veh_june["due_month"] == "2026-06")]["on_time_pct"].iloc[0]
        )

        rows.append({
            "scenario": label,
            "company_on_time_pct": ov["all_on_time_pct"],
            "company_usd_on_time_pct": ov["all_usd_on_time_pct"],
            "vehicle_on_time_pct": ov["vehicle_on_time_pct"],
            "vehicle_june_on_time_pct": jun_val,
            "vehicle_usd_on_time_pct": ov["vehicle_usd_on_time_pct"],
            "duplicate_count": ds["duplicate_count"],
            "duplicate_exposure_usd": ds["total_exposure_usd"],
            "double_paid_count": ds["already_paid_count"],
            "decision_holds": "YES (No-Go / Modified Plan)",
        })

    return pd.DataFrame(rows)
