"""Unit tests for deterministic DQ cleaning, parsing, normalization, and FX repair rules."""

from pathlib import Path
import sys
import pandas as pd

CODE_ROOT = Path(__file__).resolve().parent.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from src.dq_rules import (
    AuditLog,
    normalize_invoice_number,
    normalize_vendor_id,
    normalize_vendor_name,
    parse_decimal_amount,
    parse_oracle_date,
    parse_sap_date,
    parse_term_days,
)
from src.fx_engine import clean_fx_rates


def test_normalize_vendor_id():
    assert normalize_vendor_id("100158") == "0000100158"
    assert normalize_vendor_id(" 100001 ") == "0000100001"
    assert normalize_vendor_id("0000100050") == "0000100050"
    assert normalize_vendor_id("") == ""


def test_normalize_invoice_number_handles_case_hyphens_and_zeros():
    assert normalize_invoice_number("INV-0299672")[0] == "INV-299672"
    assert normalize_invoice_number("INV-299672")[0] == "INV-299672"
    assert normalize_invoice_number("inv-460882")[0] == "INV-460882"
    assert normalize_invoice_number("INV52778")[0] == "INV-52778"
    assert normalize_invoice_number("BILL136018")[0] == "BILL-136018"
    assert normalize_invoice_number("TI-087622")[0] == "TI-87622"


def test_parse_oracle_date_mm_dd_yyyy_and_dd_mon_yyyy():
    dt1, fmt1 = parse_oracle_date("03/10/2026")
    assert fmt1 == "MM/DD/YYYY"
    assert dt1 == pd.Timestamp("2026-03-10")

    dt2, fmt2 = parse_oracle_date("02/04/2026")
    assert fmt2 == "MM/DD/YYYY"
    assert dt2 == pd.Timestamp("2026-02-04")

    dt3, fmt3 = parse_oracle_date("27-MAY-2026")
    assert fmt3 == "DD-MON-YYYY"
    assert dt3 == pd.Timestamp("2026-05-27")


def test_parse_sap_date_and_amounts_and_terms():
    assert parse_sap_date("20260530") == pd.Timestamp("2026-05-30")
    assert parse_sap_date("") is None
    assert parse_decimal_amount("1,193,476.72") == 1193476.72
    assert parse_decimal_amount("-3231.32") == -3231.32
    assert parse_term_days("NT45") == 45
    assert parse_term_days("2/10NT30") == 30
    assert parse_term_days("") is None
    assert normalize_vendor_name("  Pioneer Facility Services Inc. ") == "PIONEER FACILITY SERVICES INC"


def test_clean_fx_rates_repairs_inversion_dup_and_missing():
    fx_raw = pd.DataFrame([
        {"rate_month": "2026-03", "from_currency": "EUR", "to_currency": "USD", "avg_rate": "1.070357"},
        {"rate_month": "2026-03", "from_currency": "EUR", "to_currency": "USD", "avg_rate": "1.086412"},
        {"rate_month": "2026-04", "from_currency": "EUR", "to_currency": "USD", "avg_rate": "1.066350"},
        {"rate_month": "2026-05", "from_currency": "EUR", "to_currency": "USD", "avg_rate": "1.070238"},
        {"rate_month": "2026-03", "from_currency": "INR", "to_currency": "USD", "avg_rate": "0.013412"},
        {"rate_month": "2026-04", "from_currency": "INR", "to_currency": "USD", "avg_rate": "73.828"},
        {"rate_month": "2026-05", "from_currency": "INR", "to_currency": "USD", "avg_rate": "0.013437"},
        {"rate_month": "2026-03", "from_currency": "BRL", "to_currency": "USD", "avg_rate": "0.189935"},
        {"rate_month": "2026-04", "from_currency": "BRL", "to_currency": "USD", "avg_rate": "0.188053"},
        {"rate_month": "2026-06", "from_currency": "BRL", "to_currency": "USD", "avg_rate": "0.192676"},
    ])
    audit = AuditLog()
    cleaned = clean_fx_rates(
        fx_raw,
        {"fx_inr_inversion_repair": True, "fx_eur_2026_03_strategy": "mean", "fx_brl_2026_05_strategy": "linear_interp"},
        audit,
    )
    inr_apr = cleaned[(cleaned["from_currency"] == "INR") & (cleaned["rate_month"] == "2026-04")]["avg_rate_clean"].iloc[0]
    assert abs(inr_apr - (1.0 / 73.828)) < 1e-5
    eur_mar = cleaned[(cleaned["from_currency"] == "EUR") & (cleaned["rate_month"] == "2026-03")]["avg_rate_clean"]
    assert len(eur_mar) == 1
    assert abs(eur_mar.iloc[0] - 1.078385) < 1e-6
    brl_may = cleaned[(cleaned["from_currency"] == "BRL") & (cleaned["rate_month"] == "2026-05")]["avg_rate_clean"].iloc[0]
    assert abs(brl_may - round((0.188053 + 0.192676) / 2, 6)) < 1e-6
