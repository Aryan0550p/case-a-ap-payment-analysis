# Case A — AP Payment Analysis Pipeline (`code/`)

## Quick Start (Single Command)

Run the entire ETL pipeline, SQLite warehouse build, Python-vs-SQL parity verification, `Case_A_Results.xlsx` workbook generator, `Executive_AP_Report.html` dashboard generator, and `pytest` suite with one command:

```bash
python code/run_pipeline.py
```

(Works whether run from `submission_aryan_case_a/` or the repository root `python submission_aryan_case_a/code/run_pipeline.py`.)

## Live Rule Overrides (CLI & YAML)

All business logic and repair switches are externalized in `config/pipeline_config.yaml` and exposed as CLI flags for fast sensitivity or live rule changes:

```bash
# Example: Keep 1000x decimal-shift errors unrepaired
python code/run_pipeline.py --raw-1000x

# Example: Include credit memos in the KPI denominator
python code/run_pipeline.py --include-credits

# Example: Switch EUR 2026-03 duplicate FX rate policy or BRL 2026-05 imputation
python code/run_pipeline.py --eur-strategy min --brl-strategy ffill
```

## Architecture (Medallion + Kimball Star Schema)

- `src/bronze.py` — String-first CSV extraction, contract validation, row-level provenance (`bronze_row_num`, SHA-256 `bronze_row_hash`).
- `src/dq_rules.py` — Deterministic parsers and normalizers (`zfill(10)` vendor IDs, strict Oracle `MM/DD/YYYY` vs `DD-MON-YYYY` parser, normalized invoice numbers, contiguous ERP ID block inference).
- `src/fx_engine.py` — Fixes inverted `INR 2026-04` (`73.828` → `1/73.828`), deduplicates `EUR 2026-03`, imputes missing `BRL 2026-05`.
- `src/silver.py` — Cleans & unifies SAP + Oracle invoices and payments with full `dq_audit_log` and `reconciliation` conservation checks (`rows_in + rows_imputed == rows_loaded + rows_deduped + rows_quarantined`).
- `src/duplicate_detector.py` — 3-tier duplicate detection (normalized exact match + `rapidfuzz` near-miss guardrail + cross-vendor negative controls).
- `src/kpis.py` & `src/sensitivity.py` — On-Time Payment % (count & USD-weighted), Vehicle root-cause diagnostics, Blocked-vendor & `2/10NT30` discount leakage, and 8-scenario sensitivity suite.
- `src/gold_warehouse.py` & `sql/*.sql` — Builds `output/ap_warehouse.db` (SQLite) and runs 5 standalone SQL verification queries asserting 0.00% variance vs Python.
- `src/excel_exporter.py` & `src/html_report.py` — Programmatically builds `Case_A_Results.xlsx` (from `templates/Case_A_Results_template.xlsx`) with live Excel formulas, conditional formatting, native charts, and an offline Plotly HTML report.
- `tests/` — `pytest` unit, duplicate-detection, reconciliation, SQL-parity, idempotency, and workbook audit tests.
