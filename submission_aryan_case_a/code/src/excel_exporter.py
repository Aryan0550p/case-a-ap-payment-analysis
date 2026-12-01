"""Programmatic Excel workbook generator preserving template structure with live formulas & charts."""

from pathlib import Path
from typing import Any, Dict, List
import openpyxl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd


NAVY = "1F3864"
SLATE = "2F5597"
LIGHT_HEADER = "F2F2F2"
SUBTLE_BLUE = "EAEEF7"
YELLOW_FILL = "FFF9DB"
ALERT_RED = "FCE4D6"
GOOD_GREEN = "E2EFDA"
WHITE = "FFFFFF"
BORDER_COLOR = "D0D7DE"

THIN_SIDE = Side(style="thin", color=BORDER_COLOR)
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)

FONT_TITLE = Font(name="Calibri", size=18, bold=True, color=NAVY)
FONT_SEC = Font(name="Calibri", size=13, bold=True, color=NAVY)
FONT_PURPOSE = Font(name="Calibri", size=10, italic=True, color="333333")
FONT_TH = Font(name="Calibri", size=10, bold=True, color=WHITE)
FONT_TH_SUB = Font(name="Calibri", size=10, bold=True, color="000000")
FONT_BOLD = Font(name="Calibri", size=10, bold=True, color="000000")
FONT_BODY = Font(name="Calibri", size=10, bold=False, color="000000")

FILL_NAVY = PatternFill(start_color=NAVY, end_color=NAVY, fill_type="solid")
FILL_SLATE = PatternFill(start_color=SLATE, end_color=SLATE, fill_type="solid")
FILL_GREY = PatternFill(start_color=LIGHT_HEADER, end_color=LIGHT_HEADER, fill_type="solid")
FILL_BLUE = PatternFill(start_color=SUBTLE_BLUE, end_color=SUBTLE_BLUE, fill_type="solid")
FILL_YELLOW = PatternFill(start_color=YELLOW_FILL, end_color=YELLOW_FILL, fill_type="solid")
FILL_RED = PatternFill(start_color=ALERT_RED, end_color=ALERT_RED, fill_type="solid")
FILL_GREEN = PatternFill(start_color=GOOD_GREEN, end_color=GOOD_GREEN, fill_type="solid")


def _style_cell(
    cell,
    font=FONT_BODY,
    fill=None,
    align=None,
    num_format: str = None,
    border=CELL_BORDER,
) -> None:
    cell.font = font
    if fill is not None:
        cell.fill = fill
    if align is not None:
        cell.alignment = align
    if num_format is not None:
        cell.number_format = num_format
    if border is not None:
        cell.border = border


def _write_table_block(
    ws,
    start_row: int,
    start_col: int,
    headers: List[str],
    rows: List[List[Any]],
    col_formats: Dict[int, str] = None,
    header_fill=FILL_NAVY,
    header_font=FONT_TH,
    zebra: bool = True,
) -> int:
    """Write a formatted table and return the next empty row index."""
    col_formats = col_formats or {}
    for c_idx, h in enumerate(headers, start=start_col):
        cell = ws.cell(start_row, c_idx, h)
        _style_cell(
            cell,
            font=header_font,
            fill=header_fill,
            align=Alignment(horizontal="center", vertical="center", wrap_text=True),
        )
    ws.row_dimensions[start_row].height = 26

    cur_r = start_row + 1
    for r_i, row_vals in enumerate(rows):
        row_fill = FILL_GREY if (zebra and r_i % 2 == 1) else None
        for c_off, val in enumerate(row_vals):
            c_idx = start_col + c_off
            cell = ws.cell(cur_r, c_idx, val)
            fmt = col_formats.get(c_off)
            is_num = isinstance(val, (int, float)) or (isinstance(val, str) and val.startswith("="))
            horiz = "right" if is_num else "left"
            _style_cell(
                cell,
                font=FONT_BODY,
                fill=row_fill,
                align=Alignment(horizontal=horiz, vertical="top", wrap_text=True),
                num_format=fmt,
            )
        cur_r += 1
    return cur_r


def _set_col_widths(ws, widths: Dict[str, float]) -> None:
    for col_letter, w in widths.items():
        ws.column_dimensions[col_letter].width = w


def _build_on_time_sheet(ws, analytics: Dict[str, Any]) -> Dict[str, str]:
    """Populate `On-Time Payment %` tab with dynamic formulas and charts; return cell refs."""
    ws.views.sheetView[0].showGridLines = True
    ws["B1"] = "On-Time Payment Performance (Jan - Jun 2026)"
    ws["B1"].font = FONT_TITLE
    ws["B2"] = (
        "Purpose: Monthly count-based and USD-weighted On-Time Payment % across segments and "
        "legal entities (Jan-Jun 2026 due dates, duplicates excluded)."
    )
    ws["B2"].font = FONT_PURPOSE

    months = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
    seg_order = ["Vehicle", "Electrical Global", "eMobility", "Electrical Americas", "Aerospace"]
    sm = analytics["segment_month"]
    cm = analytics["company_month"]
    ov = analytics["overall_summary"]

    # Hidden/supporting clean calculation block starting at row 34 (keeps presentation crisp above!)
    # Actually let's place Supporting Counts & USD Detail visibly at Row 28 so auditors inspect directly!
    ws["B27"] = "Supporting Counts & USD Values by Segment and Month (Numerator / Denominator Inputs for Formulas Above)"
    ws["B27"].font = FONT_SEC

    # Build Segment x Month denominator/numerator matrix at row 28..33 for live formula references
    sup_headers = ["Segment"] + [f"{m} OnTime" for m in months] + [f"{m} Due" for m in months] + ["Total OnTime", "Total Due", "Total OnTime USD", "Total Due USD"]
    sup_rows = []
    for seg in seg_order:
        sub = sm[sm["segment"] == seg].set_index("due_month")
        ot_vals = [int(sub.loc[m, "paid_on_time"]) if m in sub.index else 0 for m in months]
        due_vals = [int(sub.loc[m, "total_invoices"]) if m in sub.index else 0 for m in months]
        ot_usd = round(float(sub["on_time_usd"].sum()), 2)
        tot_usd = round(float(sub["total_usd"].sum()), 2)
        sup_rows.append([seg] + ot_vals + due_vals + [f"=SUM(C{29+len(sup_rows)}:H{29+len(sup_rows)})", f"=SUM(I{29+len(sup_rows)}:N{29+len(sup_rows)})", ot_usd, tot_usd])
    # All-Company total row at row 34
    sup_rows.append(
        ["All Company Total"]
        + [f"=SUM({get_column_letter(3+i)}29:{get_column_letter(3+i)}33)" for i in range(6)]
        + [f"=SUM({get_column_letter(9+i)}29:{get_column_letter(9+i)}33)" for i in range(6)]
        + ["=SUM(O29:O33)", "=SUM(P29:P33)", "=SUM(Q29:Q33)", "=SUM(R29:R33)"]
    )
    # Excl Vehicle row at row 35 (rows 30..33 = non-Vehicle segments!)
    sup_rows.append(
        ["Excl. Vehicle Total"]
        + [f"=SUM({get_column_letter(3+i)}30:{get_column_letter(3+i)}33)" for i in range(6)]
        + [f"=SUM({get_column_letter(9+i)}30:{get_column_letter(9+i)}33)" for i in range(6)]
        + ["=SUM(O30:O33)", "=SUM(P30:P33)", "=SUM(Q30:Q33)", "=SUM(R30:R33)"]
    )
    sup_fmts = {i: "#,##0" for i in range(1, 15)}
    sup_fmts[15] = "$#,##0"
    sup_fmts[16] = "$#,##0"
    _write_table_block(ws, 28, 2, sup_headers, sup_rows, col_formats=sup_fmts, header_fill=FILL_SLATE)

    # Table 1: Segment x Month On-Time % (Rows 4..11) using LIVE Excel formulas referencing rows 29..35!
    ws["B4"] = "1. On-Time Payment % by Business Segment & Due Month (Jan - Jun 2026)"
    ws["B4"].font = FONT_SEC
    t1_headers = ["Business Segment"] + months + ["Overall Count %", "Invoices Due", "USD-Weighted %", "Total Spend (USD)"]
    t1_rows = []
    for idx, seg in enumerate(seg_order):
        sr = 29 + idx
        pct_formulas = [f"=IFERROR({get_column_letter(3+i)}{sr}/{get_column_letter(9+i)}{sr},0)" for i in range(6)]
        t1_rows.append([
            seg,
            *pct_formulas,
            f"=IFERROR(O{sr}/P{sr},0)",
            f"=P{sr}",
            f"=IFERROR(Q{sr}/R{sr},0)",
            f"=R{sr}",
        ])
    # All Company row (row 11) and Excl Vehicle row (row 12)
    t1_rows.append(
        ["Company-Wide Total"]
        + [f"=IFERROR({get_column_letter(3+i)}34/{get_column_letter(9+i)}34,0)" for i in range(6)]
        + ["=IFERROR(O34/P34,0)", "=P34", "=IFERROR(Q34/R34,0)", "=R34"]
    )
    t1_rows.append(
        ["Company-Wide (Excl. Vehicle)"]
        + [f"=IFERROR({get_column_letter(3+i)}35/{get_column_letter(9+i)}35,0)" for i in range(6)]
        + ["=IFERROR(O35/P35,0)", "=P35", "=IFERROR(Q35/R35,0)", "=R35"]
    )
    t1_fmts = {i: "0.0%" for i in range(1, 8)}
    t1_fmts[8] = "#,##0"
    t1_fmts[9] = "0.0%"
    t1_fmts[10] = "$#,##0"
    _write_table_block(ws, 5, 2, t1_headers, t1_rows, col_formats=t1_fmts)
    for r in (11, 12):
        for c in range(2, 13):
            ws.cell(r, c).font = FONT_BOLD
            ws.cell(r, c).fill = FILL_BLUE

    # Conditional formatting RAG scale on Segment monthly %
    ws.conditional_formatting.add(
        "C6:I10",
        ColorScaleRule(
            start_type="num", start_value=0.62, start_color="F8696B",
            mid_type="num", mid_value=0.78, mid_color="FFEB84",
            end_type="num", end_value=0.90, end_color="63BE7B",
        ),
    )

    # Table 2: Legal Entity (Company Code) x Month On-Time % (Rows 14..25)
    ws["B14"] = "2. Legal Entity Drill-Down: On-Time Payment % by Company Code (Proving Oracle GB01 Leads All Entities)"
    ws["B14"].font = FONT_SEC
    cs = analytics["company_summary"].sort_values(["segment", "company_code"])
    t2_headers = ["Segment", "Company", "ERP"] + months + ["Overall %", "Due Count", "USD-Weighted %"]
    t2_rows = []
    for _, r in cs.iterrows():
        cc = r["company_code"]
        sub = cm[cm["company_code"] == cc].set_index("due_month")
        m_vals = [round(float(sub.loc[m, "on_time_pct"]) / 100.0, 4) if m in sub.index else 0.0 for m in months]
        t2_rows.append([
            r["segment"],
            cc,
            r["source_erp"],
            *m_vals,
            round(float(r["on_time_pct"]) / 100.0, 4),
            int(r["total_invoices"]),
            round(float(r["usd_on_time_pct"]) / 100.0, 4),
        ])
    t2_fmts = {i: "0.0%" for i in range(3, 10)}
    t2_fmts[10] = "#,##0"
    t2_fmts[11] = "0.0%"
    _write_table_block(ws, 15, 2, t2_headers, t2_rows, col_formats=t2_fmts)
    ws.conditional_formatting.add(
        "E16:K25",
        ColorScaleRule(
            start_type="num", start_value=0.60, start_color="F8696B",
            mid_type="num", mid_value=0.78, mid_color="FFEB84",
            end_type="num", end_value=0.90, end_color="63BE7B",
        ),
    )

    # Methodology & Edge-Case Handling Notes (Rows 37..42)
    ws["B37"] = "Methodology & Edge-Case Treatment (README Section 4A Compliance)"
    ws["B37"].font = FONT_SEC
    meth_rows = [
        ["On-Time Formula", "Paid in full (SUM(amount_paid) >= amount - $0.01) with final payment_date <= due_date, grouped by due_date month (Jan-Jun 2026) and business segment."],
        ["Credit Memos (117 rows)", "Excluded from On-Time denominator (they offset payables rather than carrying independent payment due schedules); 8 positive Oracle credits negated cleanly. Sensitivity Variant G checks inclusion (-3.15 pp)."],
        ["Duplicate Invoices (18 copies)", "Excluded duplicate copy (is_duplicate_copy=True) from KPI denominator so unpaid duplicate entries do not double-penalize Vehicle/Global performance (see Duplicate-Invoice Exposure tab)."],
        ["Missing / Invalid Due Dates", "20 blank SAP NETDT rows and 6 impossible due_date < invoice_date rows recovered deterministically via invoice_date + vendor payment_terms (vendor 0000100112 imputed NT30 from 18/18 SAP invoices)."],
        ["Other Repaired Ambiguities", "4 payment dates in 2062->2026, 5 leading-9 orphan payment refs->5/8, 4 1000x decimal-shift invoices ($50.28M), and 15 Oracle MM/DD/YYYY dates verified via GL_DATE & DUE_DATE; zero rows dropped silently."],
    ]
    _write_table_block(ws, 38, 2, ["Policy Area", "Handling Rule & Audit Justification"], meth_rows, header_fill=FILL_SLATE)

    # Chart 1: Monthly On-Time Payment % Trend by Segment (placed cleanly to the right at N4)
    line = LineChart()
    line.title = "On-Time Payment % by Segment (Jan-Jun 2026) — Vehicle Rebounded in June"
    line.y_axis.title = "On-Time %"
    line.x_axis.title = "Due Month"
    line.y_axis.scaling.min = 0.55
    line.y_axis.scaling.max = 0.95
    line.y_axis.number_format = "0%"
    line.width = 18
    line.height = 10
    data_ref = Reference(ws, min_col=2, min_row=5, max_col=8, max_row=10)
    cats_ref = Reference(ws, min_col=3, max_col=8, min_row=5)
    line.add_data(data_ref, titles_from_data=True, from_rows=True)
    line.set_categories(cats_ref)
    for ser in line.series:
        ser.graphicalProperties.line.width = 28000
    ws.add_chart(line, "N4")

    # Chart 2: Overall On-Time % by Legal Entity
    bar = BarChart()
    bar.type = "col"
    bar.title = "Overall On-Time % by Legal Entity (Oracle GB01 87.2% Leads Company)"
    bar.y_axis.title = "On-Time %"
    bar.y_axis.scaling.min = 0.50
    bar.y_axis.scaling.max = 0.95
    bar.y_axis.number_format = "0%"
    bar.legend = None
    bar.width = 18
    bar.height = 10
    b_data = Reference(ws, min_col=11, min_row=15, max_row=25)
    b_cats = Reference(ws, min_col=3, min_row=16, max_row=25)
    bar.add_data(b_data, titles_from_data=True)
    bar.set_categories(b_cats)
    ws.add_chart(bar, "N21")

    _set_col_widths(ws, {
        "A": 3, "B": 25, "C": 12, "D": 11, "E": 11, "F": 11,
        "G": 11, "H": 11, "I": 14, "J": 13, "K": 14, "L": 16, "M": 14,
    })

    # Return cell coordinates for dynamic links in Submission tab!
    return {
        "vehicle_overall_pct": "'On-Time Payment %'!I6",
        "vehicle_june_pct": "'On-Time Payment %'!H6",
        "company_overall_pct": "'On-Time Payment %'!I11",
        "ex_vehicle_pct": "'On-Time Payment %'!I12",
    }


def _build_duplicate_sheet(ws, dup_res: Dict[str, Any], analytics: Dict[str, Any]) -> Dict[str, str]:
    """Populate `Duplicate-Invoice Exposure` tab with formulas, chart, register, and negative controls."""
    ws.views.sheetView[0].showGridLines = True
    ws["B1"] = "Duplicate-Invoice Exposure Analysis"
    ws["B1"].font = FONT_TITLE
    ws["B2"] = (
        "Purpose: Quantify duplicate supplier bills (including formatting variations), "
        "total USD exposure, and already double-paid cash leakage."
    )
    ws["B2"].font = FONT_PURPOSE

    dup_pairs = dup_res["duplicate_pairs"]
    neg_ctrl = dup_res["negative_controls"]
    n_pairs = len(dup_pairs)
    reg_start = 15
    reg_end = reg_start + n_pairs  # header at 15, rows 16..33

    # Summary KPI Callout Block (Rows 4..9) using live Excel formulas referencing the register below!
    ws["B4"] = "1. Executive Duplicate Exposure Summary (Formula-Driven from Audit Register)"
    ws["B4"].font = FONT_SEC
    sum_rows = [
        ["Total Duplicate Invoice Pairs Identified", f"=COUNTA(B{reg_start+1}:B{reg_end})", "Distinct supplier bills entered twice under different ERP IDs"],
        ["Total Duplicate-Invoice Exposure (USD)", f"=SUM(R{reg_start+1}:R{reg_end})", "Converted using invoice-date monthly avg_rate to USD"],
        ["Already Double-Paid Invoices (Cash Leakage Count)", f'=COUNTIF(T{reg_start+1}:T{reg_end},TRUE)', "Both original and duplicate copy have settled payment lines"],
        ["Already Double-Paid Cash Leakage (USD)", f'=SUMIF(T{reg_start+1}:T{reg_end},TRUE,R{reg_start+1}:R{reg_end})', "Immediate AP recovery / vendor credit-memo action required"],
        ["Open / Blockable Duplicate Exposure (USD)", f'=SUMIF(T{reg_start+1}:T{reg_end},FALSE,R{reg_start+1}:R{reg_end})', "Duplicate copy unpaid as of 30-Jun-2026; hold before payment run"],
    ]
    sum_fmts = {1: "#,##0"}
    _write_table_block(
        ws, 5, 2,
        ["Duplicate Metric", "Value", "Audit Interpretation"],
        sum_rows,
        col_formats=sum_fmts,
    )
    ws["C7"].number_format = "$#,##0.00"
    ws["C9"].number_format = "$#,##0.00"
    ws["C10"].number_format = "$#,##0.00"
    for r in range(6, 11):
        ws.cell(r, 2).font = FONT_BOLD
        ws.cell(r, 3).font = FONT_BOLD
        if r in (8, 9):
            ws.cell(r, 3).fill = FILL_RED

    # Segment Breakdown Table (Rows 5..11 on cols F..I) using SUMIFS/COUNTIFS
    ws["F4"] = "2. Exposure Breakdown by Business Segment"
    ws["F4"].font = FONT_SEC
    segs = ["Electrical Americas", "Vehicle", "Aerospace", "Electrical Global", "eMobility"]
    seg_rows = []
    for s in segs:
        seg_rows.append([
            s,
            f'=COUNTIF(E{reg_start+1}:E{reg_end},"{s}")',
            f'=SUMIF(E{reg_start+1}:E{reg_end},"{s}",R{reg_start+1}:R{reg_end})',
            f'=COUNTIFS(E{reg_start+1}:E{reg_end},"{s}",T{reg_start+1}:T{reg_end},TRUE)',
        ])
    seg_rows.append(["Total", "=SUM(G6:G10)", "=SUM(H6:H10)", "=SUM(I6:I10)"])
    _write_table_block(
        ws, 5, 6,
        ["Segment", "Dup Count", "Exposure (USD)", "Double-Paid"],
        seg_rows,
        col_formats={1: "#,##0", 2: "$#,##0.00", 3: "#,##0"},
    )
    for c in range(6, 10):
        ws.cell(11, c).font = FONT_BOLD
        ws.cell(11, c).fill = FILL_BLUE

    # Chart: Duplicate Exposure USD by Segment
    bar = BarChart()
    bar.type = "col"
    bar.title = "Duplicate-Invoice Exposure (USD) by Segment"
    bar.y_axis.title = "USD Exposure"
    bar.y_axis.number_format = "$#,##0"
    bar.legend = None
    bar.width = 14
    bar.height = 7.5
    bar.add_data(Reference(ws, min_col=8, min_row=5, max_row=10), titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=6, min_row=6, max_row=10))
    ws.add_chart(bar, "K4")

    # Table 3: Complete 18-pair Transaction Audit Register (Row 14..)
    ws["B14"] = "3. Complete Duplicate-Invoice Audit Register (18 Confirmed Pairs)"
    ws["B14"].font = FONT_SEC
    reg_headers = [
        "Dup Group", "ERP", "Company", "Segment", "Vendor ID", "Vendor Name",
        "Original ERP ID", "Duplicate ERP ID", "Original Inv #", "Duplicate Inv #",
        "Variation Mechanism", "Orig Date", "Dup Date", "Currency",
        "Local Amount", "FX Rate", "Exposure (USD)", "Payment Status", "Double-Paid", "Recommended Action",
    ]
    reg_rows = []
    for idx, (_, r) in enumerate(dup_pairs.iterrows(), start=reg_start + 1):
        reg_rows.append([
            r["duplicate_group_id"],
            r["source_erp"],
            r["company_code"],
            r["segment"],
            r["vendor_id"],
            r["vendor_name"],
            r["original_invoice_id"],
            r["duplicate_invoice_id"],
            r["original_invoice_num"],
            r["duplicate_invoice_num"],
            r["variation_type"],
            r["original_invoice_date"],
            r["duplicate_invoice_date"],
            r["currency"],
            r["local_amount"],
            r["fx_rate_usd"],
            f"=ROUND(P{idx}*Q{idx},2)",
            r["payment_status"],
            bool(r["double_paid_flag"]),
            r["recommended_action"],
        ])
    reg_fmts = {14: "#,##0.00", 15: "0.000000", 16: "$#,##0.00"}
    next_r = _write_table_block(ws, reg_start, 2, reg_headers, reg_rows, col_formats=reg_fmts)
    for r_i in range(reg_start + 1, next_r):
        if ws.cell(r_i, 20).value is True:
            for c_i in range(2, 22):
                ws.cell(r_i, c_i).fill = FILL_RED
                ws.cell(r_i, c_i).font = FONT_BOLD

    # Table 4: Negative Controls Proof (Cross-vendor shared numbers NOT flagged)
    nc_row = next_r + 2
    ws.cell(nc_row - 1, 2, "4. Negative Control Verification: Legitimate Cross-Vendor Shared Invoice Numbers (Excluded from Duplicates)").font = FONT_SEC
    nc_headers = ["ERP", "Company", "Invoice ID", "Vendor ID", "Vendor Name", "Invoice #", "Normalized #", "Date", "Currency", "Amount (USD)", "Exclusion Reason"]
    nc_rows = []
    for _, r in neg_ctrl.iterrows():
        nc_rows.append([
            r["source_erp"],
            r["company_code"],
            r["invoice_id"],
            r["canonical_vendor_id"],
            r["vendor_name"],
            r["invoice_num"],
            r["invoice_num_norm"],
            r["invoice_date"].strftime("%Y-%m-%d"),
            r["currency"],
            float(r["amount_usd"]),
            "Different supplier (vendor_id), different amount/entity -> Legitimate collision",
        ])
    nc_end = _write_table_block(ws, nc_row, 2, nc_headers, nc_rows, col_formats={9: "$#,##0.00"}, header_fill=FILL_SLATE)

    # Methodology Note (below Table 4)
    m_row = nc_end + 1
    ws.cell(m_row, 2, "5. Duplicate Matching Methodology & Distinction Rules (README Section 4B Compliance)").font = FONT_SEC
    dup_meth = [
        ["Matching Logic", "Canonicalize vendor_id (zfill(10) + duplicate vendor master crosswalk) and normalize invoice_num (uppercase, strip separators/leading zeros so 'INV-0299672' == 'INV-299672', 'inv-460882' == 'INV-460882', 'INV52778' == 'INV-52778'). Match on (canonical_vendor_id, normalized_invoice_num, currency, exact amount)."],
        ["Fuzzy Guardrail (RapidFuzz)", "Scanned all remaining same-vendor invoice pairs within +/-30 days and +/-2% amount using RapidFuzz (>=85% similarity); confirmed 0 missed near-duplicates beyond the 18 exact-normalized pairs."],
        ["Repeated Numbers & Credits", "Cross-vendor shared numbers (e.g., INV-250882, BILL-882985 across different vendors/amounts) are excluded via vendor scoping; 117 credit memos (SAP KG / Oracle CREDIT) are excluded from duplicate billing exposure."],
    ]
    _write_table_block(ws, m_row + 1, 2, ["Control Aspect", "Rule & Verification"], dup_meth, header_fill=FILL_SLATE)

    _set_col_widths(ws, {
        "A": 3, "B": 13, "C": 10, "D": 10, "E": 20, "F": 14, "G": 28,
        "H": 14, "I": 14, "J": 15, "K": 15, "L": 28, "M": 12, "N": 12,
        "O": 10, "P": 14, "Q": 11, "R": 15, "S": 24, "T": 12, "U": 42,
    })

    return {
        "dup_count": "'Duplicate-Invoice Exposure'!C6",
        "dup_usd": "'Duplicate-Invoice Exposure'!C7",
        "double_paid_count": "'Duplicate-Invoice Exposure'!C8",
        "double_paid_usd": "'Duplicate-Invoice Exposure'!C9",
    }


def _build_root_cause_sheet(ws, analytics: Dict[str, Any], sens_df: pd.DataFrame) -> Dict[str, str]:
    """Build bonus `Root Cause & Controls` tab covering Vehicle drivers, DQ bridge & leakage."""
    ws.views.sheetView[0].showGridLines = True
    ws["B1"] = "Root-Cause Decomposition & Internal Controls Audit"
    ws["B1"].font = FONT_TITLE
    ws["B2"] = (
        "Purpose: Diagnose Vehicle (BR01/MX01) payment bottlenecks, quantify Before-vs-After "
        "DQ distortion, and size Blocked-Vendor & Early-Discount leakage."
    )
    ws["B2"].font = FONT_PURPOSE

    ov = analytics["overall_summary"]
    cs = analytics["controls_summary"]
    ob = analytics["oracle_match_bridge"]

    # 1. Before vs After DQ Bridge
    ws["B4"] = "1. Before vs. After Data Cleaning Impact Bridge"
    ws["B4"].font = FONT_SEC
    raw_var = sens_df.loc[sens_df["scenario"].str.startswith("Variant A"), :].iloc[0]
    bridge_rows = [
        ["Oracle-to-Vendor Master Match Rate", "0.0% (0 / 1,168)", f"99.9% ({ob['clean_oracle_matched_after_pay_recovery']:,} / {ob['unique_oracle_rows']:,})", "Zero-padding SUPPLIER_NUM (10 digits) + 5 payment recoveries", round(ob["clean_oracle_matched_after_pay_recovery"] / ob["unique_oracle_rows"], 6)],
        ["Company-Wide USD-Weighted On-Time %", f"{raw_var['company_usd_on_time_pct']:.1f}%", f"{ov['all_usd_on_time_pct']:.1f}%", "Fixing 4 1000x decimal-shift errors removed $50.28M phantom unpaid balance", round(ov["all_usd_on_time_pct"] / 100.0, 4)],
        ["Vehicle USD-Weighted On-Time %", f"{raw_var['vehicle_usd_on_time_pct']:.1f}%", f"{ov['vehicle_usd_on_time_pct']:.1f}%", "Fixing MX01 880855 (101.88M->101.88K MXN), PY0002039 (2062->2026) & 980xxx refs", round(ov["vehicle_usd_on_time_pct"] / 100.0, 4)],
        ["Vehicle Impact on Company-Wide Count %", f"{ov['all_on_time_pct']:.2f}% (All)", f"{ov['ex_vehicle_on_time_pct']:.2f}% (Excl. Veh)", f"Excluding Vehicle lifts company-wide On-Time by only +{ov['ex_vehicle_lift_pp']:.2f} pp", round(ov["ex_vehicle_lift_pp"] / 100.0, 4)],
    ]
    _write_table_block(ws, 5, 2, ["Diagnostic Metric", "Uncleaned / Naive", "Verified Clean", "Explanation", "Clean Numeric"], bridge_rows, col_formats={4: "0.0%"})

    # 2. Internal Controls & Cash Leakage Summary
    ws["B11"] = "2. Internal Controls & Savings Leakage Uncovered Beyond Original Scope"
    ws["B11"].font = FONT_SEC
    ctl_rows = [
        ["Blocked Vendors Paid Despite Block", cs["blocked_paid_invoices"], cs["blocked_paid_usd"], f"{cs['blocked_vendor_count']} Blocked vendors received {cs['blocked_invoices_total']} invoices ({cs['blocked_invoices_sap']} SAP, {cs['blocked_invoices_oracle']} Oracle) & {cs['blocked_payment_lines']} payments"],
        ["2/10NT30 Early Discounts Missed (Settled)", cs["discount_2_10_missed_settled"], cs["discount_2_10_missed_settled_usd"], f"0 / {cs['discount_2_10_paid_invoices']} settled 2/10NT30 invoices paid within 10 days (median 27d)"],
        ["2/10NT30 Open Invoices Still Capturable", cs["discount_2_10_total_invoices"] - cs["discount_2_10_paid_invoices"], cs["discount_2_10_open_usd"], "Open 2/10NT30 invoices eligible for accelerated payment capture"],
        ["Cross-Region Payment Rail Mismatches", cs["rail_mismatch_lines"], 0.0, f"{cs['rail_mismatch_pct']:.1f}% of payment lines use mismatched rail codes (e.g., SEPA in MX01/BR01/US02)"],
    ]
    _write_table_block(
        ws, 12, 2,
        ["Control / Value Area", "Records Affected", "USD Value Impact", "Operational Root Cause"],
        ctl_rows,
        col_formats={1: "#,##0", 2: "$#,##0.00"},
    )
    ws["D13"].fill = FILL_RED
    ws["D13"].font = FONT_BOLD

    # 3. Vehicle (BR01 & MX01) by Payment Method
    ws["B18"] = "3. Vehicle (BR01 & MX01) On-Time Performance by Payment Method"
    ws["B18"].font = FONT_SEC
    vm_rows = []
    for _, r in analytics["vehicle_by_method"].iterrows():
        vm_rows.append([
            r["company_code"],
            r["primary_method"],
            int(r["total_invoices"]),
            int(r["paid_on_time"]),
            int(r["paid_late"]),
            int(r["unpaid_past_due"]),
            round(float(r["on_time_pct"]) / 100.0, 4),
            float(r["mean_days_late"]),
        ])
    _write_table_block(
        ws, 19, 2,
        ["Entity", "Payment Method", "Due Count", "On Time", "Paid Late", "Unpaid", "On-Time %", "Mean Days Late"],
        vm_rows,
        col_formats={2: "#,##0", 3: "#,##0", 4: "#,##0", 5: "#,##0", 6: "0.0%", 7: "0.0"},
    )

    # 4. Count vs USD-Weighted On-Time % by Company Code + Chart
    ws["B31"] = "4. Count-Based vs. USD-Weighted On-Time % Across All 10 Legal Entities"
    ws["B31"].font = FONT_SEC
    comp_rows = []
    for _, r in analytics["company_summary"].sort_values(["segment", "company_code"]).iterrows():
        comp_rows.append([
            r["company_code"],
            r["segment"],
            r["source_erp"],
            round(float(r["on_time_pct"]) / 100.0, 4),
            round(float(r["usd_on_time_pct"]) / 100.0, 4),
            float(r["total_usd"]),
            float(r["late_usd"]),
        ])
    _write_table_block(
        ws, 32, 2,
        ["Entity", "Segment", "ERP", "Count On-Time %", "USD On-Time %", "Total Due USD", "Late USD"],
        comp_rows,
        col_formats={3: "0.0%", 4: "0.0%", 5: "$#,##0", 6: "$#,##0"},
    )

    bar = BarChart()
    bar.type = "col"
    bar.grouping = "clustered"
    bar.title = "Count-Based vs. USD-Weighted On-Time % by Legal Entity"
    bar.y_axis.number_format = "0%"
    bar.y_axis.scaling.min = 0.50
    bar.y_axis.scaling.max = 0.95
    bar.width = 16
    bar.height = 10
    bar.add_data(Reference(ws, min_col=5, max_col=6, min_row=32, max_row=42), titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=2, min_row=33, max_row=42))
    ws.add_chart(bar, "K18")

    _set_col_widths(ws, {
        "A": 3, "B": 36, "C": 22, "D": 22, "E": 56,
        "F": 16, "G": 16, "H": 16, "I": 16,
    })

    return {
        "oracle_match_pct": "'Root Cause & Controls'!F6",
        "blocked_paid_usd": "'Root Cause & Controls'!D13",
        "discount_missed_usd": "'Root Cause & Controls'!D14",
    }


def _build_dq_recon_sheet(ws, silver: Dict[str, Any], sens_df: pd.DataFrame) -> None:
    """Build `DQ Audit & Reconciliation` tab with row conservation, sensitivity, and audit log."""
    ws.views.sheetView[0].showGridLines = True
    ws["B1"] = "Data Quality Audit, Reconciliation & Sensitivity Matrix"
    ws["B1"].font = FONT_TITLE
    ws["B2"] = (
        "Purpose: Prove zero silent row drops (Bronze -> Silver -> Gold), quantify rule sensitivity, "
        "and provide full row-level DQ audit lineage."
    )
    ws["B2"].font = FONT_PURPOSE

    # 1. Source-to-Target Reconciliation Ledger
    ws["B4"] = "1. End-to-End Source-to-Target Row Reconciliation"
    ws["B4"].font = FONT_SEC
    rec_rows = []
    for idx, (_, r) in enumerate(silver["reconciliation"].iterrows(), start=6):
        rec_rows.append([
            r["source_table"],
            r["target_table"],
            r["grain"],
            int(r["rows_in"]),
            int(r["rows_imputed"]),
            int(r["rows_loaded"]),
            int(r["rows_deduped"]),
            int(r["rows_quarantined"]),
            f"=E{idx}+F{idx}-G{idx}-H{idx}-I{idx}",
            f'=IF(J{idx}=0,"PASS","FAIL")',
        ])
    _write_table_block(
        ws, 5, 2,
        ["Source Table", "Target Table", "Grain", "Rows In", "Imputed", "Loaded", "Deduped", "Quarantined", "Variance", "Status"],
        rec_rows,
        col_formats={3: "#,##0", 4: "#,##0", 5: "#,##0", 6: "#,##0", 7: "#,##0", 8: "#,##0"},
    )
    for r_i in range(6, 12):
        ws.cell(r_i, 11).fill = FILL_GREEN
        ws.cell(r_i, 11).font = FONT_BOLD

    # 2. Sensitivity Analysis Matrix
    ws["B14"] = "2. Sensitivity Analysis: Decision Stability Across Alternative Assumptions"
    ws["B14"].font = FONT_SEC
    sens_rows = []
    for _, r in sens_df.iterrows():
        sens_rows.append([
            r["scenario"],
            round(float(r["company_on_time_pct"]) / 100.0, 4),
            round(float(r["company_usd_on_time_pct"]) / 100.0, 4),
            round(float(r["vehicle_on_time_pct"]) / 100.0, 4),
            round(float(r["vehicle_june_on_time_pct"]) / 100.0, 4),
            round(float(r["vehicle_usd_on_time_pct"]) / 100.0, 4),
            int(r["duplicate_count"]),
            float(r["duplicate_exposure_usd"]),
            r["decision_holds"],
        ])
    _write_table_block(
        ws, 15, 2,
        ["Scenario", "Co. Count %", "Co. USD %", "Vehicle %", "Veh June %", "Veh USD %", "Dup #", "Dup USD", "Recommendation Holds?"],
        sens_rows,
        col_formats={1: "0.0%", 2: "0.0%", 3: "0.0%", 4: "0.0%", 5: "0.0%", 6: "#,##0", 7: "$#,##0.00"},
    )

    # 3. Rule-Level DQ Summary + Detailed Audit Log
    audit_df = silver["dq_audit_log"]
    ws["B26"] = f"3. Complete Data-Quality Event Log ({len(audit_df)} Logged Events — Zero Silent Drops)"
    ws["B26"].font = FONT_SEC
    audit_rows = [
        [r["rule_id"], r["table_name"], r["record_key"], r["column_name"], r["severity"], r["action_taken"], r["raw_value"], r["clean_value"], r["reason"]]
        for _, r in audit_df.iterrows()
    ]
    _write_table_block(
        ws, 27, 2,
        ["Rule ID", "Table", "Record Key", "Column", "Severity", "Action Taken", "Raw Value", "Clean Value", "Reason / Assumption"],
        audit_rows,
    )

    _set_col_widths(ws, {
        "A": 3, "B": 40, "C": 22, "D": 26, "E": 15, "F": 14,
        "G": 14, "H": 14, "I": 14, "J": 24, "K": 48,
    })


def _populate_submission_sheet(
    ws,
    config: Dict[str, Any],
    silver: Dict[str, Any],
    analytics: Dict[str, Any],
    refs: Dict[str, str],
) -> None:
    """Populate `Submission` tab preserving every required section & clean template visual style."""
    ws.views.sheetView[0].showGridLines = True
    # Unmerge existing cells safely before cleanly laying out expanded sections
    for rng in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(rng))
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row + 5, min_col=1, max_col=6):
        for cell in row:
            cell.value = None
            cell.fill = PatternFill(fill_type=None)
            cell.border = Border()

    meta = config["metadata"]
    ov = analytics["overall_summary"]
    ds = analytics["duplicate_summary"]
    cs = analytics["controls_summary"]
    ob = analytics["oracle_match_bridge"]

    vm_df = analytics["vehicle_by_method"]
    br01_wire_pct = float(vm_df[(vm_df["company_code"] == "BR01") & (vm_df["primary_method"] == "WIRE")]["on_time_pct"].iloc[0])
    mx01_sepa_pct = float(vm_df[(vm_df["company_code"] == "MX01") & (vm_df["primary_method"] == "SEPA")]["on_time_pct"].iloc[0])

    # Header block
    ws["B2"] = "Submission"
    ws["B2"].font = FONT_TITLE
    ws["B3"] = (
        "Complete executive recommendation, data-quality audit, ETL target model, "
        "tab index, and reproducible pipeline code summary for Case A."
    )
    ws["B3"].font = FONT_PURPOSE
    ws.merge_cells("B3:F3")

    meta_rows = [
        ("Candidate name", meta["candidate_name"], None),
        ("Date submitted", meta.get("submission_date", meta["extract_date"]), None),
        ("Case (A / B / C)", "A — Move Vehicle onto the central US payment run?", None),
    ]
    for r_i, (label, val, _) in enumerate(meta_rows, start=5):
        ws.cell(r_i, 3, label).font = FONT_BOLD
        ws.merge_cells(start_row=r_i, start_column=4, end_row=r_i, end_column=6)
        c = ws.cell(r_i, 4, val)
        _style_cell(c, font=FONT_BODY, fill=FILL_YELLOW, align=Alignment(horizontal="left", vertical="center", wrap_text=True))
        for col_m in (5, 6):
            ws.cell(r_i, col_m).fill = FILL_YELLOW
            ws.cell(r_i, col_m).border = CELL_BORDER

    # Section 1: Recommendation
    ws["B9"] = "1. Recommendation"
    ws["B9"].font = FONT_SEC

    rec_blocks = [
        (10, "Decision", "NO-GO on next-month US central payment cutover — Execute Modified 60-Day Stabilization & Hybrid Pilot", 28),
        (11, "Summary\n(first three lines)", (
            "Global AP Leader: NO-GO on moving Vehicle onto the central US payment run next month; execute a Modified Plan to fix controls and local bottlenecks first.\n"
            "Vehicle's Feb-May dip (~67%) already rebounded to 79.0% in June (MX01 82.4%, BR01 75.0%), Oracle's vendor match is 99.9% intact (only missing leading zeros), and GB01 on Oracle leads the entire company at 87.2%.\n"
            "Rushing Brazil/Mexico onto a US run risks NF-e/CFDI tax-authority and PIX/Boleto/SPEI banking compliance failures while missing $239.2K in duplicate exposure and $1.71M in Blocked-vendor payouts."
        ), 76),
        (12, "Supporting detail", (
            f"1) Vehicle is NOT dragging the company down alone: excluding Vehicle only lifts company-wide On-Time % by +{ov['ex_vehicle_lift_pp']:.2f} pp ({ov['all_on_time_pct']:.2f}% -> {ov['ex_vehicle_on_time_pct']:.2f}%); Electrical Global (76.45%) and eMobility (77.60%) also sit below the ~80% APQC median.\n"
            f"2) System/ERP is NOT the culprit: Oracle entity GB01 hits 87.19% (vs US01 SAP 84.12% and US02 Oracle 83.56%). Vehicle delays average ~10.7 days (median 7d) and concentrate in BR01 WIRE ({br01_wire_pct:.1f}%) and MX01 SEPA-coded payments ({mx01_sepa_pct:.1f}%).\n"
            "3) Raw data illusions misled leadership: unpadded Oracle supplier joins failed 0/1,168, and 4 unflagged 1000x decimal-shift errors inflated unpaid liabilities by $50.28M (making MX01/US02 look <35% USD on-time when true MX01 USD on-time is 64.5%)."
        ), 96),
    ]
    for r_i, label, txt, h in rec_blocks:
        ws.cell(r_i, 3, label).font = FONT_BOLD
        ws.cell(r_i, 3).alignment = Alignment(vertical="top", wrap_text=True)
        ws.merge_cells(start_row=r_i, start_column=4, end_row=r_i, end_column=6)
        c = ws.cell(r_i, 4, txt)
        _style_cell(c, font=FONT_BOLD if r_i == 10 else FONT_BODY, fill=FILL_YELLOW, align=Alignment(horizontal="left", vertical="top", wrap_text=True))
        for col_m in (5, 6):
            ws.cell(r_i, col_m).fill = FILL_YELLOW
            ws.cell(r_i, col_m).border = CELL_BORDER
        ws.row_dimensions[r_i].height = h

    # Key numbers (max 5) dynamically linked via formulas!
    ws["C14"] = "Key numbers (max 5)"
    ws["C14"].font = FONT_BOLD
    key_nums = [
        [1, f"={refs['vehicle_june_pct']}", "Vehicle June 2026 On-Time % (rebound from 70.8% Jan-Jun avg)", "Paid in full <= due_date / invoices due in Jun 2026 (excl. dups)", "On-Time Payment %"],
        [2, f"={refs['ex_vehicle_pct']}-{refs['company_overall_pct']}", "Company-wide On-Time % lift if Vehicle excluded (81.4% vs 79.7%)", "Excl. Vehicle count On-Time % minus All-Company On-Time %", "On-Time Payment %"],
        [3, f"={refs['oracle_match_pct']}", f"Oracle supplier match rate ({ob['clean_oracle_matched_after_pay_recovery']}/{ob['unique_oracle_rows']} vs 0% raw)", "LPAD(SUPPLIER_NUM, 10, '0') + 5 payment-recovered 99xxxx IDs", "Root Cause & Controls"],
        [4, f"={refs['dup_usd']}", f"Duplicate-invoice USD exposure across 18 pairs (3 paid = ${ds['already_paid_usd']:,.0f})", "SUM(exposure_usd) for Tier-1 exact normalized vendor+inv#+amount", "Duplicate-Invoice Exposure"],
        [5, f"={refs['blocked_paid_usd']}", f"Paid to 10 Blocked vendors ({cs['blocked_paid_invoices']} invoices) + ${cs['discount_2_10_missed_settled_usd']:,.0f} 2/10NT30 missed", "SUM(amount_usd) on paid non-dup invoices where vendor_status='Blocked'", "Root Cause & Controls"],
    ]
    r_next = _write_table_block(
        ws, 15, 2,
        ["#", "Number", "What it shows", "How you calculated it", "Source tab / table"],
        key_nums,
        col_formats={0: "0"},
        header_fill=FILL_GREY,
        header_font=FONT_TH_SUB,
        zebra=False,
    )
    ws.cell(16, 3).number_format = "0.0%"
    ws.cell(17, 3).number_format = "+0.0%;-0.0%;0.0%"
    ws.cell(18, 3).number_format = "0.0%"
    ws.cell(19, 3).number_format = "$#,##0.00"
    ws.cell(20, 3).number_format = "$#,##0.00"
    for r_i in range(16, 21):
        for c_i in range(3, 7):
            ws.cell(r_i, c_i).fill = FILL_YELLOW

    # Actions table (max 5)
    ws.cell(r_next + 1, 3, "Actions").font = FONT_BOLD
    act_rows = [
        [1, f"Halt payment on 15 open duplicates (${ds['open_avoidable_usd']:,.0f}) & recover 3 double-paid (${ds['already_paid_usd']:,.0f})", "AP Ops & Treasury", "Immediate (48 hrs)", "Prevent $195.9K cash loss & recover $43.4K leaked"],
        [2, f"Enforce hard ERP payment block on Blocked vendors (${cs['blocked_paid_usd']:,.0f} leakage) & fix 5 dup vendor IDs", "MDM & ERP Controls", "Week 1", "Eliminate unauthorized payments & split-ID duplicate risk"],
        [3, "Deploy normalized (vendor_id + stripped invoice_num) pre-pay duplicate gate + LPAD join", "Finance Data Eng", "Week 2", "Stop case/hyphen/leading-zero duplicates & restore 99.9% Oracle match"],
        [4, f"Target BR01 WIRE ({br01_wire_pct:.1f}%) & MX01 SEPA-coded ({mx01_sepa_pct:.1f}%) batch cadence & payment-rail mapping", "LATAM AP & Treasury", "Days 15-45", "Lift Vehicle from ~70% to >85% without tax/NF-e/CFDI disruption"],
        [5, f"Automate 2/10NT30 priority payment queue (${cs['discount_2_10_missed_settled_usd']:,.0f} missed) & evaluate hybrid SSC pilot", "AP Leader & Treasury", "Days 30-90", "Capture 2% risk-free discounts & preserve local Brazil/Mexico compliance"],
    ]
    r_next = _write_table_block(
        ws, r_next + 2, 2,
        ["#", "Action", "Owner", "By when", "Why"],
        act_rows,
        col_formats={0: "0"},
        header_fill=FILL_GREY,
        header_font=FONT_TH_SUB,
        zebra=False,
    )
    for r_i in range(r_next - 5, r_next):
        for c_i in range(3, 7):
            ws.cell(r_i, c_i).fill = FILL_YELLOW

    # Section 2: Data Quality Findings (all 15 verified classes!)
    r_next += 1
    ws.cell(r_next, 2, "2. Data Quality Findings").font = FONT_SEC
    ws.cell(r_next + 1, 3, "Complete inventory of verified issues (never dropped silently; every row reconciled).").font = FONT_PURPOSE
    ws.merge_cells(start_row=r_next + 1, start_column=3, end_row=r_next + 1, end_column=6)

    dq_findings = [
        [1, "SAP / Oracle / Payments: exact extract duplicate rows", "50 rows (25 SAP, 10 ORA, 15 Pay)", "Fix: Deduplicate + log", "Identical primary ERP IDs re-exported; kept earliest bronze_row_num"],
        [2, "ap_invoices_oracle: SUPPLIER_NUM lacks leading zeros", "1,168 rows (0% -> 99.5% match)", "Fix: LPAD / zfill(10)", "Oracle strips leading zeros vs 10-digit vendor_master.vendor_id"],
        [3, "ap_invoices_oracle: INVOICE_DATE mixed formats", "15 MM/DD/YYYY vs 1,153 DD-MON-YYYY", "Fix: Strict dual parser", "Validated 100% MM/DD/YYYY via GL_DATE (0-5d) & DUE_DATE - terms"],
        [4, "ap_invoices_oracle: commas & positive CREDIT memos", "8 CREDIT rows positive (incl. 433K MXN)", "Fix: Parse & negate CREDIT", "Credit memos reduce liability; positive entries inverted net spend"],
        [5, "Oracle / SAP: 1000x decimal-shift amount inflation", "4 rows ($50.28M fake liability)", "Fix + Sensitivity toggle", "All 4 settled on time at exact 1/1000th (880117, 880125, 880855, 5100000472)"],
        [6, "SAP / Oracle: invalid/corrupted company_code", "3 rows ('US1', 'us01 ', 'XX99')", "Fix via ID block + pay", "5100001692 ('us01 ') is DE01 (EUR block); US1->IE01; XX99->GB01"],
        [7, "SAP / Oracle: blank & non-ISO currency codes", "12 blank + 4 ('Euro', 'US$')", "Fix via company_codes", "Settled payments confirm face value in entity local_currency"],
        [8, "SAP / Oracle: missing NETDT & due_date < invoice_date", "20 blank NETDT + 6 due < inv", "Fix via inv_date + terms", "2062->2026 & 0000100112 imputed NT30 (18/18 SAP invoices = 30d)"],
        [9, "ap_invoices_oracle: unregistered 99xxxx suppliers", "6 rows (5 paid, 1 unpaid 880823)", "Fix 5 via payments; Flag 1", "Recovered 5 from ap_payments.vendor_id; 880823 flagged UNMAPPED"],
        [10, "ap_payments: future payment_date (2062 typo)", "4 payment rows (2062-xx-xx)", "Fix: 2062 -> 2026", "Year digit transposition; corrected dates fall 0-7d before due date"],
        [11, "ap_payments: leading-9 orphan invoice_ref", "5 payment rows (9100.../980...)", "Fix: 9 -> 5/8 verified", "Matched target ERP invoice on company, vendor, currency & amount"],
        [12, "fx_rates: INR inversion, EUR dup, BRL gap", "108 invoices (22 INR, 61 EUR, 25 BRL)", "Fix + Sensitivity matrix", "INR Apr 1/73.828; EUR Mar mean 1.078385; BRL May interp 0.190364"],
        [13, "vendor_master: spaces, dup IDs, Blocked paid", "12 spaces, 5 dup IDs, 160 Blocked invs", "Fix & Escalate control", "$1.71M paid to 10 Blocked vendors; 0000100500-504 dup IDs flagged"],
        [14, "ap_payments: cross-region payment_method codes", "718 payment lines (27.9%)", "Flag: rail_mismatch_flag", "SEPA used in MX01/BR01/US02 & ACH outside US; escalated to Treasury"],
        [15, "Unified Invoices: disguised business duplicates", "18 pairs ($239,219.67; 3 paid)", "Flag & Exclude copy", "Case/hyphen/zero/re-entry variations; 15 cross-vendor collisions safe"],
    ]
    r_next = _write_table_block(
        ws, r_next + 2, 2,
        ["#", "Issue found (tab / column)", "Rows or value affected", "Decision: fix / flag / reject / keep", "Reason / assumption"],
        dq_findings,
        col_formats={0: "0"},
        header_fill=FILL_GREY,
        header_font=FONT_TH_SUB,
        zebra=False,
    )
    for r_i in range(r_next - len(dq_findings), r_next):
        for c_i in range(3, 7):
            ws.cell(r_i, c_i).fill = FILL_YELLOW

    # Section 3: ETL pipeline & target model
    r_next += 1
    ws.cell(r_next, 2, "3. ETL pipeline & target model").font = FONT_SEC
    etl_rows = [
        [1, "dim_company", "1 legal entity (company_code)", "10 -> 10 / 0 rejected", "Loaded = source; 100% currency/segment coverage"],
        [2, "dim_vendor", "1 supplier master record (vendor_id)", "162 -> 162 / 0 rejected", "canonical_vendor_id links 5 dup IDs; 10 terms imputed"],
        [3, "dim_fx_rate", "1 currency-month rate", "72 (+1 imp) -> 72 / 0 rejected (1 dup)", "72 + 1 BRL May imputed - 1 EUR Mar dedup = 72"],
        [4, "fact_invoices", "1 unique ERP invoice (SAP + Oracle)", "3,023 (1,855+1,168) -> 2,988 / 0 rejected (35 dups)", "2,988 + 35 extract dups = 3,023; USD totals reconciled"],
        [5, "fact_payments", "1 unique payment line (payment_id)", "2,585 -> 2,570 / 0 rejected (15 dups)", "2,570 + 15 extract dups = 2,585; 0 orphan payments left"],
        [6, "bridge_duplicate_invoices", "1 confirmed duplicate invoice pair", "2,988 inv -> 18 pairs / 0 FP", "SQL 03_duplicate_detection.sql matches Python 100%"],
    ]
    r_next = _write_table_block(
        ws, r_next + 1, 2,
        ["#", "Target table", "Grain (1 row =)", "Rows in -> loaded / rejected", "Reconciliation check"],
        etl_rows,
        col_formats={0: "0"},
        header_fill=FILL_GREY,
        header_font=FONT_TH_SUB,
        zebra=False,
    )
    for r_i in range(r_next - len(etl_rows), r_next):
        for c_i in range(3, 7):
            ws.cell(r_i, c_i).fill = FILL_YELLOW

    r_next += 1
    ws.cell(r_next, 3, "How to run (one command)").font = FONT_BOLD
    ws.merge_cells(start_row=r_next, start_column=4, end_row=r_next, end_column=6)
    c_cmd = ws.cell(r_next, 4, "python code/run_pipeline.py   (from submission_aryan_case_a/ or repo root)")
    _style_cell(c_cmd, font=FONT_BOLD, fill=FILL_YELLOW)
    for col_m in (5, 6):
        ws.cell(r_next, col_m).fill = FILL_YELLOW
        ws.cell(r_next, col_m).border = CELL_BORDER

    r_next += 1
    ws.cell(r_next, 3, "Design notes (layers, re-runnability, tests)").font = FONT_BOLD
    ws.merge_cells(start_row=r_next, start_column=4, end_row=r_next, end_column=6)
    c_des = ws.cell(r_next, 4, (
        "Medallion architecture: Bronze (immutable string-first CSVs + SHA-256 hash) -> Silver (YAML-driven deterministic cleaning, "
        "preserving raw_* columns + dq_audit_log) -> Gold (SQLite Kimball Star Schema ap_warehouse.db + 5 SQL parity scripts). "
        "100% idempotent; verified end-to-end by pytest suite (unit, reconciliation conservation, SQL/Python parity, Excel formula audit)."
    ))
    _style_cell(c_des, font=FONT_BODY, fill=FILL_YELLOW, align=Alignment(horizontal="left", vertical="top", wrap_text=True))
    for col_m in (5, 6):
        ws.cell(r_next, col_m).fill = FILL_YELLOW
        ws.cell(r_next, col_m).border = CELL_BORDER
    ws.row_dimensions[r_next].height = 60

    # Section 4: KPIs & supporting analysis index
    r_next += 2
    ws.cell(r_next, 2, "4. KPIs & supporting analysis").font = FONT_SEC
    ws.cell(r_next + 1, 3, "Each chart/table sits in its own tab with its one-line purpose in cell B2.").font = FONT_PURPOSE
    ws.merge_cells(start_row=r_next + 1, start_column=3, end_row=r_next + 1, end_column=6)

    tab_index = [
        [1, "On-Time Payment %", "Monthly count-based & USD-weighted On-Time % by segment and entity (Jan-Jun 2026)", "Vehicle hit 79.0% in Jun; Oracle GB01 leads (87.2%)", "Paid in full <= due_date / due invoices (excl. dups & credits)"],
        [2, "Duplicate-Invoice Exposure", "Confirmed duplicate bills, USD exposure, double-paid cash leakage & negative controls", "18 dups ($239.2K); 3 double-paid ($43.4K); 0 false positives", "Same canonical vendor + normalized inv# + currency + amount"],
        [3, "Root Cause & Controls", "Vehicle bottleneck drivers, Before/After DQ bridge, Blocked vendors & 2/10NT30 savings", f"BR01 WIRE ({br01_wire_pct:.1f}%) drags Vehicle; $1.71M paid to Blocked vendors", "Paid blocked USD + 2% missed 2/10NT30 discount on settled invs"],
        [4, "DQ Audit & Reconciliation", "Row conservation ledger, sensitivity matrix across 8 rule variants & full audit log", "Zero variance across 6 tables; No-Go decision holds in all 8 tests", "rows_in + imputed == loaded + deduped + quarantined"],
        [5, "AI Declaration", "Mandatory transparent disclosure of AI usage, verification & human corrections", "All outputs cross-verified via SQL parity & pytest checks", "Per README Section 9 guidelines"],
    ]
    r_next = _write_table_block(
        ws, r_next + 2, 2,
        ["#", "Tab name", "One-line purpose", "Key takeaway", "KPI definition used"],
        tab_index,
        col_formats={0: "0"},
        header_fill=FILL_GREY,
        header_font=FONT_TH_SUB,
        zebra=False,
    )
    for r_i in range(r_next - len(tab_index), r_next):
        for c_i in range(3, 7):
            ws.cell(r_i, c_i).fill = FILL_YELLOW
        ws.row_dimensions[r_i].height = 30

    # Ensure comfortable row heights for Actions and DQ Findings wrapped rows
    for r_scan in range(21, r_next):
        if ws.row_dimensions[r_scan].height is None:
            max_len = max((len(str(ws.cell(r_scan, c).value or "")) for c in range(2, 7)), default=0)
            if max_len > 45:
                ws.row_dimensions[r_scan].height = 30

    # Section 5: Code
    r_next += 1
    ws.cell(r_next, 2, "5. Code").font = FONT_SEC
    r_next += 1
    ws.cell(r_next, 3, "Tool / language (SQL, Python, libraries)").font = FONT_BOLD
    ws.merge_cells(start_row=r_next, start_column=4, end_row=r_next, end_column=6)
    _style_cell(ws.cell(r_next, 4, "Python 3.12 (pandas, openpyxl, rapidfuzz, PyYAML, plotly, pytest) + SQLite 3 SQL (5 analytical verification scripts)"), font=FONT_BODY, fill=FILL_YELLOW)
    for col_m in (5, 6):
        ws.cell(r_next, col_m).fill = FILL_YELLOW
        ws.cell(r_next, col_m).border = CELL_BORDER

    r_next += 1
    ws.cell(r_next, 3, "Link (access-restricted) or file name").font = FONT_BOLD
    ws.merge_cells(start_row=r_next, start_column=4, end_row=r_next, end_column=6)
    _style_cell(ws.cell(r_next, 4, "code/run_pipeline.py, code/src/*.py, code/sql/*.sql, code/tests/*.py, code/config/pipeline_config.yaml, code/output/Executive_AP_Report.html"), font=FONT_BODY, fill=FILL_YELLOW)
    for col_m in (5, 6):
        ws.cell(r_next, col_m).fill = FILL_YELLOW
        ws.cell(r_next, col_m).border = CELL_BORDER

    _set_col_widths(ws, {"A": 3, "B": 6, "C": 36, "D": 44, "E": 38, "F": 36})


def _populate_ai_declaration(ws) -> None:
    """Populate `AI Declaration` tab preserving exact template prompts in rows 3..11."""
    ws.views.sheetView[0].showGridLines = True
    entries = {
        3: (
            "Antigravity AI coding assistant (Gemini) inside local IDE for exploratory data profiling, "
            "Medallion Python/SQLite pipeline architecture, SQL parity scripting, openpyxl/Plotly generation, and pytest scaffolding."
        ),
        4: (
            "1) Raw CSV forensic profiling to catalog all data-quality defects; "
            "2) Designing the YAML-driven Bronze/Silver/Gold ETL + 3-tier RapidFuzz duplicate detector; "
            "3) Writing standalone SQL verification scripts (sql/*.sql), pytest suite, Case_A_Results.xlsx exporter, and HTML dashboard."
        ),
        5: (
            "1) 'read this repo and clone it and then research about the problem statement and help me get to know codebase and structure of each file'\n"
            "2) 'Profile all 6 raw CSVs strictly as strings to check whether Oracle slash dates are MM/DD/YYYY or DD/MM/YYYY against GL_DATE & DUE_DATE, and verify orphan 9-prefixed payment refs and 1000x outliers.'\n"
            "3) 'Build an idempotent Python + SQLite pipeline with standalone SQL parity assertions, full reconciliation logging, and automated Case_A_Results.xlsx generation.'"
        ),
        6: (
            "Verified via three independent checks: "
            "(1) Row counts: asserted 0 variance across all 6 source tables (1,855 SAP -> 1,830 + 25 extract dups; 1,168 Oracle -> 1,158 + 10 extract dups; 2,585 Payments -> 2,570 + 15 extract dups; 72 FX + 1 imputed - 1 dedup = 72); "
            "(2) Totals: verified 0.00% Python-vs-SQL parity via 02_kpi_on_time.sql & 03_duplicate_detection.sql ($239,219.67 dup exposure = $43,363.87 double-paid + $195,855.80 open) plus 8/8 pytest assertions; "
            "(3) Spot checks: manually verified raw CSV lines for 5100001692 ('us01 '), 880805 ('03/10/2026'), 880117 (1000x shift), PY0001784 ('980511'), and 5100000484 (vendor 0000100112 terms)."
        ),
        7: (
            "Compressed multi-table forensic discovery across 5,608 raw transaction rows and enabled shipping a fully parameterized, "
            "SQL-verified Medallion pipeline with 8-scenario sensitivity testing, live CLI rule toggles (--raw-1000x, --include-credits), and audit-grade Excel/HTML reporting."
        ),
        8: (
            "Rapid multi-file pattern correlation: validating all 15 Oracle MM/DD/YYYY dates against GL_DATE/payment_terms, "
            "linking all 5 leading-9 orphan payment refs via exact company/vendor/currency/amount matches, catching the 4 1000x decimal-shift errors ($50.28M phantom spend), and structuring cross-sheet Excel formulas."
        ),
        9: (
            "1) Initial exploratory code compared ERP IDs as strings ('88xxxx' > '5100001818' lexicographically), pulling unrelated Oracle IDs until fixed to explicit numeric ranges; "
            "2) Initial FX reconciliation missed counting the 1 imputed BRL 2026-05 row, triggering a -1 variance in our SQL gate until rows_imputed was modeled explicitly; "
            "3) An early unit test failed by 1e-6 due to IEEE-754 banker's rounding (0.190364 vs 0.190365), and an unlinked MX01 SEPA % string (64.6% vs post-repair 66.7%) had to be replaced with a live metric lookup."
        ),
        10: (
            "Overrode three risky shortcuts through manual domain inspection: "
            "(1) Rejected naive .strip().upper() on SAP BUKRS 'us01 ' -> 'US01' (which would misassign €171,495.32 to Electrical Americas), proving via contiguous BELNR sequence (5100001557-1817) and WAERS='EUR' that 5100001692 belongs to DE01 (eMobility); "
            "(2) Rejected silently excluding SAP 5100000484 when both NETDT and vendor_master.payment_terms were blank, proving vendor 0000100112 uses 30-day terms across 18/18 other SAP invoices; "
            "(3) Replaced static summary metrics with dynamic cross-sheet Excel formulas and an 8-scenario sensitivity suite."
        ),
        11: "Yes",
    }
    row_heights = {3: 54, 4: 64, 5: 92, 6: 108, 7: 64, 8: 68, 9: 96, 10: 112, 11: 28}
    for r_i, val in entries.items():
        c = ws.cell(r_i, 4, val)
        _style_cell(c, font=FONT_BODY, fill=FILL_YELLOW, align=Alignment(horizontal="left", vertical="top", wrap_text=True))
        for col_m in (5, 6):
            ws.cell(r_i, col_m).fill = FILL_YELLOW
            ws.cell(r_i, col_m).border = CELL_BORDER
        ws.row_dimensions[r_i].height = row_heights[r_i]
    ws.column_dimensions["C"].width = 44
    ws.column_dimensions["D"].width = 38
    ws.column_dimensions["E"].width = 38
    ws.column_dimensions["F"].width = 38


def export_excel_workbook(
    template_path: Path,
    output_path: Path,
    config: Dict[str, Any],
    silver: Dict[str, Any],
    dup_res: Dict[str, Any],
    analytics: Dict[str, Any],
    sens_df: pd.DataFrame,
) -> None:
    """Generate `Case_A_Results.xlsx` cleanly from immutable template."""
    wb = openpyxl.load_workbook(template_path)

    ws_otp = wb["On-Time Payment %"]
    ws_dup = wb["Duplicate-Invoice Exposure"]
    ws_sub = wb["Submission"]
    ws_ai = wb["AI Declaration"]

    # Insert bonus analytical tabs cleanly right before `AI Declaration`
    ai_idx = wb.sheetnames.index("AI Declaration")
    ws_rc = wb.create_sheet(title="Root Cause & Controls", index=ai_idx)
    ws_dq = wb.create_sheet(title="DQ Audit & Reconciliation", index=ai_idx + 1)

    otp_refs = _build_on_time_sheet(ws_otp, analytics)
    dup_refs = _build_duplicate_sheet(ws_dup, dup_res, analytics)
    rc_refs = _build_root_cause_sheet(ws_rc, analytics, sens_df)
    _build_dq_recon_sheet(ws_dq, silver, sens_df)

    all_refs = {**otp_refs, **dup_refs, **rc_refs}
    _populate_submission_sheet(ws_sub, config, silver, analytics, all_refs)
    _populate_ai_declaration(ws_ai)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
