"""End-to-end reconciliation, SQL/Python parity, idempotency, and Excel workbook audit tests."""

from pathlib import Path
import sys
import openpyxl
import pandas as pd

CODE_ROOT = Path(__file__).resolve().parent.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from src.bronze import load_bronze_tables
from src.config_loader import get_submission_root, load_config, resolve_input_dir
from src.duplicate_detector import detect_duplicate_invoices
from src.gold_warehouse import build_gold_warehouse
from src.kpis import compute_all_analytics
from src.silver import run_silver_pipeline
from src.sql_verifier import execute_sql_verification


def test_reconciliation_repairs_and_sql_parity():
    cfg = load_config()
    bronze = load_bronze_tables(resolve_input_dir(), cfg["expected_source_schemas"])
    silver = run_silver_pipeline(bronze, cfg)
    rec = silver["reconciliation"]

    assert (rec["rows_in"] + rec["rows_imputed"] == rec["rows_loaded"] + rec["rows_deduped"] + rec["rows_quarantined"]).all()
    assert (rec["rows_quarantined"] == 0).all()
    assert rec["reconciled_ok"].all()

    inv = silver["silver_invoices"].set_index("invoice_id")
    # Specific high-risk repairs verified
    assert inv.loc["5100000894", "company_code"] == "IE01"
    assert inv.loc["5100001692", "company_code"] == "DE01"   # NOT US01!
    assert inv.loc["880609", "company_code"] == "GB01"
    assert inv.loc["880117", "amount"] == 30995.55
    assert inv.loc["880855", "amount"] == 101883.51
    assert inv.loc["5100000484", "due_month"] == "2026-03"  # Imputed via 0000100112 NT30

    # Verify idempotency across two Silver runs
    silver_2 = run_silver_pipeline(bronze, cfg)
    pd.testing.assert_frame_equal(silver["reconciliation"], silver_2["reconciliation"])

    dups = detect_duplicate_invoices(
        silver["silver_invoices"], silver["silver_payments"], silver["silver_company"], silver["silver_vendors"], cfg
    )
    ana = compute_all_analytics(bronze, silver, dups, cfg)
    db_path = CODE_ROOT / "output" / "ap_warehouse.db"
    build_gold_warehouse(db_path, bronze, silver, dups, ana)
    execute_sql_verification(db_path, CODE_ROOT / "sql", ana)


def test_excel_workbook_structure_formulas_and_charts():
    wb_path = get_submission_root() / "Case_A_Results.xlsx"
    assert wb_path.is_file(), f"Workbook not found at {wb_path}"
    wb = openpyxl.load_workbook(wb_path, data_only=False)

    required_tabs = [
        "Submission",
        "On-Time Payment %",
        "Duplicate-Invoice Exposure",
        "Root Cause & Controls",
        "DQ Audit & Reconciliation",
        "AI Declaration",
    ]
    for tab in required_tabs:
        assert tab in wb.sheetnames, f"Missing required tab: {tab}"

    # Verify one-line purpose in B2 of every analytical tab
    for tab in ["On-Time Payment %", "Duplicate-Invoice Exposure", "Root Cause & Controls", "DQ Audit & Reconciliation"]:
        b2 = wb[tab]["B2"].value
        assert isinstance(b2, str) and len(b2.strip()) > 15

    # Verify ALL 5 Submission Key Numbers are formula-linked & zero Excel error tokens anywhere
    ws_sub = wb["Submission"]
    assert "NO-GO" in str(ws_sub["D10"].value)
    assert "Global AP Leader" in str(ws_sub["D11"].value)
    for key_row in range(16, 21):
        assert str(ws_sub.cell(key_row, 3).value).startswith("="), f"Key number row {key_row} not formula-linked"
    assert "Method" in str(wb["On-Time Payment %"]["B37"].value)
    assert "Method" in str(wb["Duplicate-Invoice Exposure"]["B42"].value)

    ws_ai = wb["AI Declaration"]
    assert ws_ai["D11"].value == "Yes"
    for r in range(3, 12):
        assert ws_ai.cell(r, 4).value is not None

    # Verify embedded native Excel charts
    assert len(wb["On-Time Payment %"]._charts) == 2
    assert len(wb["Duplicate-Invoice Exposure"]._charts) == 1
    assert len(wb["Root Cause & Controls"]._charts) == 1

    # Verify zero formula error tokens in any cell
    error_tokens = ("#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#N/A", "#NUM!")
    for name in wb.sheetnames:
        ws = wb[name]
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if isinstance(val, str):
                    for err in error_tokens:
                        assert err not in val, f"Formula error {err} found in {name}: {val}"
