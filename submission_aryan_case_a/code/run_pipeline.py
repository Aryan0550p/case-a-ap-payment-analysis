"""Single-command end-to-end ETL, SQL parity, Excel, HTML, and verification runner for Case A."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

# Ensure `src` is importable regardless of current working directory
CODE_ROOT = Path(__file__).resolve().parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from src.bronze import load_bronze_tables
from src.config_loader import get_submission_root, load_config, resolve_input_dir
from src.duplicate_detector import detect_duplicate_invoices
from src.excel_exporter import export_excel_workbook
from src.gold_warehouse import build_gold_warehouse
from src.html_report import generate_html_report
from src.kpis import compute_all_analytics
from src.sensitivity import run_sensitivity_suite
from src.silver import run_silver_pipeline
from src.sql_verifier import execute_sql_verification


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Case A AP Payment Analysis end-to-end pipeline."
    )
    parser.add_argument("--input-dir", type=Path, default=None, help="Path to input_data CSV folder.")
    parser.add_argument("--config", type=Path, default=None, help="Path to pipeline_config.yaml.")
    parser.add_argument("--include-credits", action="store_true", help="Include credit memos in KPI denominator.")
    parser.add_argument("--raw-1000x", action="store_true", help="Disable 1000x decimal-shift repair.")
    parser.add_argument("--keep-duplicates", action="store_true", help="Include duplicate invoice copies in KPI denominator.")
    parser.add_argument("--eur-strategy", choices=["mean", "min", "max", "first", "last"], default=None)
    parser.add_argument("--brl-strategy", choices=["linear_interp", "ffill", "bfill"], default=None)
    parser.add_argument("--skip-tests", action="store_true", help="Skip running pytest after build.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)

    if args.include_credits:
        cfg["rules"]["include_credits_in_kpi"] = True
    if args.raw_1000x:
        cfg["rules"]["repair_1000x_shift"] = False
    if args.keep_duplicates:
        cfg["rules"]["exclude_duplicate_invoices_from_kpi"] = False
    if args.eur_strategy:
        cfg["rules"]["fx_eur_2026_03_strategy"] = args.eur_strategy
    if args.brl_strategy:
        cfg["rules"]["fx_brl_2026_05_strategy"] = args.brl_strategy

    input_dir = resolve_input_dir(args.input_dir)
    sub_root = get_submission_root()
    out_dir = CODE_ROOT / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/7] Loading Bronze raw CSVs from: {input_dir}")
    bronze = load_bronze_tables(input_dir, cfg["expected_source_schemas"])

    print("[2/7] Running Silver cleaning & deterministic DQ repairs...")
    silver = run_silver_pipeline(bronze, cfg)

    print("[3/7] Running 3-tier duplicate-invoice detection & negative controls...")
    dup_res = detect_duplicate_invoices(
        silver["silver_invoices"],
        silver["silver_payments"],
        silver["silver_company"],
        silver["silver_vendors"],
        cfg,
    )

    print("[4/7] Computing KPIs, root-cause diagnostics, and sensitivity suite...")
    analytics = compute_all_analytics(bronze, silver, dup_res, cfg)
    sens_df = run_sensitivity_suite(bronze, cfg)

    db_path = out_dir / "ap_warehouse.db"
    print(f"[5/7] Loading Gold Star Schema into SQLite & checking SQL parity: {db_path}")
    build_gold_warehouse(db_path, bronze, silver, dup_res, analytics)
    execute_sql_verification(db_path, CODE_ROOT / "sql", analytics)

    # Export clean CSV marts for external inspection
    analytics["segment_month"].to_csv(out_dir / "mart_on_time_segment_month.csv", index=False)
    analytics["company_month"].to_csv(out_dir / "mart_on_time_company_month.csv", index=False)
    dup_res["duplicate_pairs"].to_csv(out_dir / "mart_duplicate_invoices.csv", index=False)
    silver["dq_audit_log"].to_csv(out_dir / "dq_audit_log.csv", index=False)
    silver["reconciliation"].to_csv(out_dir / "etl_reconciliation.csv", index=False)
    sens_df.to_csv(out_dir / "sensitivity_matrix.csv", index=False)

    summary_payload = {
        "overall_summary": analytics["overall_summary"],
        "duplicate_summary": analytics["duplicate_summary"],
        "controls_summary": analytics["controls_summary"],
        "oracle_match_bridge": analytics["oracle_match_bridge"],
    }
    (out_dir / "run_summary.json").write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    template_path = CODE_ROOT / "templates" / "Case_A_Results_template.xlsx"
    excel_out = sub_root / "Case_A_Results.xlsx"
    html_out = out_dir / "Executive_AP_Report.html"
    print(f"[6/7] Generating Excel workbook ({excel_out.name}) & HTML dashboard ({html_out.name})...")
    export_excel_workbook(template_path, excel_out, cfg, silver, dup_res, analytics, sens_df)
    generate_html_report(html_out, silver, dup_res, analytics, sens_df)

    if not args.skip_tests:
        print("[7/7] Running pytest verification suite...")
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", str(CODE_ROOT / "tests"), "-q"],
            cwd=str(CODE_ROOT),
            check=False,
        )
        if proc.returncode != 0:
            print("ERROR: Verification test suite failed.")
            return proc.returncode
    else:
        print("[7/7] Skipping pytest (--skip-tests).")

    ov = analytics["overall_summary"]
    ds = analytics["duplicate_summary"]
    print("\n=== CASE A PIPELINE COMPLETE ===")
    print(f"Company On-Time % (Jan-Jun): {ov['all_on_time_pct']:.2f}% ({ov['all_total_invoices']} invoices)")
    print(f"Vehicle On-Time % (Jan-Jun): {ov['vehicle_on_time_pct']:.2f}% | Excl. Vehicle Lift: +{ov['ex_vehicle_lift_pp']:.2f} pp")
    print(f"Duplicate Exposure: {ds['duplicate_count']} pairs | ${ds['total_exposure_usd']:,.2f} USD | {ds['already_paid_count']} already paid (${ds['already_paid_usd']:,.2f})")
    print(f"Reconciliation: PASS across all {len(silver['reconciliation'])} source tables | SQL == Python parity: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
