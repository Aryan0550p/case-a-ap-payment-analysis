"""Integration tests for 3-tier duplicate-invoice detection and negative controls."""

from pathlib import Path
import sys

CODE_ROOT = Path(__file__).resolve().parent.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from src.bronze import load_bronze_tables
from src.config_loader import load_config, resolve_input_dir
from src.duplicate_detector import detect_duplicate_invoices
from src.kpis import compute_all_analytics
from src.silver import run_silver_pipeline


def test_duplicate_detection_counts_exposure_and_negative_controls():
    cfg = load_config()
    bronze = load_bronze_tables(resolve_input_dir(), cfg["expected_source_schemas"])
    silver = run_silver_pipeline(bronze, cfg)
    dups = detect_duplicate_invoices(
        silver["silver_invoices"],
        silver["silver_payments"],
        silver["silver_company"],
        silver["silver_vendors"],
        cfg,
    )
    ana = compute_all_analytics(bronze, silver, dups, cfg)
    ds = ana["duplicate_summary"]

    assert ds["duplicate_count"] == 18
    assert abs(ds["total_exposure_usd"] - 239219.67) < 0.02
    assert ds["already_paid_count"] == 3
    assert abs(ds["already_paid_usd"] - 43363.87) < 0.02
    assert ds["fuzzy_near_miss_unmatched"] == 0

    # Verify cross-vendor identical normalized invoice numbers (negative controls) are NOT flagged
    neg_ids = set(dups["negative_controls"]["invoice_id"])
    dup_ids = set(dups["duplicate_pairs"]["duplicate_invoice_id"]) | set(dups["duplicate_pairs"]["original_invoice_id"])
    assert len(neg_ids) >= 4
    assert neg_ids.isdisjoint(dup_ids)

    # Verify no credit memos appear in duplicate pairs
    inv_types = dups["invoices_enriched"].set_index("invoice_id")["doc_type"].to_dict()
    for dup_id in dups["duplicate_pairs"]["duplicate_invoice_id"]:
        assert inv_types[dup_id] == "INVOICE"
