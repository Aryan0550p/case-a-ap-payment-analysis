"""Executes standalone SQL analytical scripts against SQLite Gold warehouse and checks parity."""

from pathlib import Path
import sqlite3
from typing import Any, Dict
import pandas as pd


def execute_sql_verification(
    db_path: Path,
    sql_dir: Path,
    analytics: Dict[str, Any],
) -> Dict[str, pd.DataFrame]:
    """Run SQL views and analytical verification queries, asserting exact Python/SQL parity."""
    with sqlite3.connect(db_path) as conn:
        for script_name in sorted(p.name for p in sql_dir.glob("*.sql")):
            sql_text = (sql_dir / script_name).read_text(encoding="utf-8")
            if script_name.startswith("01_"):
                conn.executescript(sql_text)
        conn.commit()

        sql_kpi = pd.read_sql_query((sql_dir / "02_kpi_on_time.sql").read_text(encoding="utf-8"), conn)
        sql_dup = pd.read_sql_query((sql_dir / "03_duplicate_detection.sql").read_text(encoding="utf-8"), conn)
        sql_rec = pd.read_sql_query((sql_dir / "04_reconciliation_audit.sql").read_text(encoding="utf-8"), conn)
        sql_ctl = pd.read_sql_query((sql_dir / "05_controls_leakage.sql").read_text(encoding="utf-8"), conn)

    # Assert 100% parity between Python segment_month KPIs and SQL query 02_kpi_on_time.sql
    py_kpi = analytics["segment_month"][
        ["segment", "due_month", "total_invoices", "paid_on_time", "on_time_pct", "usd_on_time_pct"]
    ].sort_values(["segment", "due_month"]).reset_index(drop=True)
    sq_cmp = sql_kpi[
        ["segment", "due_month", "total_invoices_due", "paid_on_time_count", "on_time_pct", "usd_weighted_on_time_pct"]
    ].rename(columns={
        "total_invoices_due": "total_invoices",
        "paid_on_time_count": "paid_on_time",
        "usd_weighted_on_time_pct": "usd_on_time_pct",
    }).sort_values(["segment", "due_month"]).reset_index(drop=True)

    pd.testing.assert_frame_equal(py_kpi, sq_cmp, check_dtype=False, rtol=1e-4, atol=0.02)

    # Assert duplicate totals match SQL query 03_duplicate_detection.sql
    ds = analytics["duplicate_summary"]
    assert int(sql_dup.loc[0, "duplicate_invoice_count"]) == ds["duplicate_count"]
    assert abs(float(sql_dup.loc[0, "total_duplicate_exposure_usd"]) - ds["total_exposure_usd"]) <= 0.02
    assert int(sql_dup.loc[0, "already_double_paid_count"]) == ds["already_paid_count"]

    # Assert zero reconciliation variance
    assert (sql_rec["variance"] == 0).all(), f"Reconciliation variance detected:\n{sql_rec}"
    assert (sql_rec["reconciled_ok"] == 1).all()

    return {
        "sql_kpi": sql_kpi,
        "sql_dup": sql_dup,
        "sql_rec": sql_rec,
        "sql_ctl": sql_ctl,
    }
