"""Gold warehouse builder: persists Bronze, Silver, and Gold Star Schema to SQLite."""

from pathlib import Path
from typing import Any, Dict
import sqlite3
import pandas as pd


def _prep_sqlite_df(df: pd.DataFrame) -> pd.DataFrame:
    """Convert Timestamp/Period columns to ISO strings so SQLite types remain consistent."""
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.strftime("%Y-%m-%d").fillna("")
        elif out[col].dtype == "Int64":
            out[col] = out[col].astype("float").where(out[col].notna(), None)
    return out


def build_gold_warehouse(
    db_path: Path,
    bronze: Dict[str, pd.DataFrame],
    silver: Dict[str, Any],
    dup_res: Dict[str, Any],
    kpi_results: Dict[str, pd.DataFrame],
) -> None:
    """Write complete Bronze/Silver/Gold Star Schema into SQLite database atomically."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    inv = dup_res["invoices_enriched"]

    # Build dim_date spanning all invoice_date, due_date, and payment_date values
    all_dates = pd.concat([
        inv["invoice_date"].dropna(),
        inv["due_date"].dropna(),
        silver["silver_payments"]["payment_date_dt"].dropna(),
    ]).drop_duplicates().sort_values()

    dim_date = pd.DataFrame({
        "date_key": all_dates.dt.strftime("%Y-%m-%d"),
        "year": all_dates.dt.year,
        "quarter": "Q" + all_dates.dt.quarter.astype(str),
        "month_num": all_dates.dt.month,
        "year_month": all_dates.dt.to_period("M").astype(str),
        "month_label": all_dates.dt.strftime("%b-%Y"),
        "day_of_week": all_dates.dt.day_name(),
    }).reset_index(drop=True)

    fact_invoices_cols = [
        "source_erp", "company_code", "company_code_raw", "invoice_id", "fiscal_year",
        "doc_type", "vendor_id", "vendor_id_raw", "canonical_vendor_id",
        "invoice_num", "invoice_num_raw", "invoice_num_norm", "invoice_num_alnum", "invoice_num_digits",
        "invoice_date", "invoice_month", "posting_date", "due_date", "due_date_raw", "due_month",
        "currency", "currency_raw", "amount", "amount_raw", "fx_rate_usd", "amount_usd", "amount_raw_usd",
        "po_number", "has_po_flag", "pay_count", "total_paid", "first_payment_date", "last_payment_date",
        "payment_methods", "is_paid_in_full", "is_duplicate_copy", "duplicate_group_id",
        "vendor_unmapped_flag", "vendor_recovered_flag", "company_code_repaired_flag",
        "currency_repaired_flag", "credit_sign_fixed_flag", "decimal_shift_1000x_flag",
        "due_date_issue", "due_date_repaired_flag", "bronze_row_num", "bronze_row_hash",
    ]
    fact_invoices = inv[fact_invoices_cols].copy()

    tables = {
        # Bronze raw lineage tables
        "bronze_ap_invoices_sap": bronze["ap_invoices_sap"],
        "bronze_ap_invoices_oracle": bronze["ap_invoices_oracle"],
        "bronze_ap_payments": bronze["ap_payments"],
        "bronze_vendor_master": bronze["vendor_master"],
        "bronze_company_codes": bronze["company_codes"],
        "bronze_fx_rates": bronze["fx_rates"],
        # Gold Kimball Star Schema
        "dim_company": silver["silver_company"],
        "dim_vendor": silver["silver_vendors"],
        "dim_fx_rate": silver["silver_fx"],
        "dim_date": dim_date,
        "fact_invoices": fact_invoices,
        "fact_payments": silver["silver_payments"],
        "bridge_duplicate_invoices": dup_res["duplicate_pairs"],
        # Audit & Data Marts
        "dq_audit_log": silver["dq_audit_log"],
        "etl_reconciliation": silver["reconciliation"],
        "mart_kpi_segment_month": kpi_results["segment_month"],
        "mart_kpi_company_month": kpi_results["company_month"],
        "mart_negative_controls": dup_res["negative_controls"],
    }

    with sqlite3.connect(db_path) as conn:
        for tbl_name, df in tables.items():
            _prep_sqlite_df(df).to_sql(tbl_name, conn, if_exists="replace", index=False)

        # Create analytical indexes for fast SQL queries
        conn.executescript("""
            CREATE INDEX IF NOT EXISTS idx_fact_inv_pk ON fact_invoices(source_erp, invoice_id);
            CREATE INDEX IF NOT EXISTS idx_fact_inv_cc_due ON fact_invoices(company_code, due_month, doc_type);
            CREATE INDEX IF NOT EXISTS idx_fact_inv_dup ON fact_invoices(canonical_vendor_id, invoice_num_norm);
            CREATE INDEX IF NOT EXISTS idx_fact_pay_ref ON fact_payments(source_erp, invoice_ref);
            CREATE INDEX IF NOT EXISTS idx_dim_vendor_pk ON dim_vendor(vendor_id);
            CREATE INDEX IF NOT EXISTS idx_dim_company_pk ON dim_company(company_code);
        """)
        conn.commit()
