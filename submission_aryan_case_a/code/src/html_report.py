"""Self-contained interactive HTML executive dashboard generator (offline Plotly)."""

import html
from pathlib import Path
from typing import Any, Dict
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio


def _build_plotly_divs(
    dup_res: Dict[str, Any],
    analytics: Dict[str, Any],
) -> Dict[str, str]:
    sm = analytics["segment_month"]
    cs = analytics["company_summary"].sort_values("on_time_pct", ascending=True)
    dup_df = dup_res["duplicate_pairs"]
    vm = analytics["vehicle_by_method"]

    # 1. Monthly Trend by Segment
    fig1 = go.Figure()
    palette = {
        "Vehicle": "#D9381E",
        "Electrical Global": "#E67E22",
        "eMobility": "#8E44AD",
        "Electrical Americas": "#2980B9",
        "Aerospace": "#16A085",
    }
    for seg in ["Vehicle", "Electrical Global", "eMobility", "Electrical Americas", "Aerospace"]:
        sub = sm[sm["segment"] == seg]
        fig1.add_trace(go.Scatter(
            x=sub["due_month"],
            y=sub["on_time_pct"],
            mode="lines+markers+text",
            name=seg,
            text=[f"{v:.1f}%" for v in sub["on_time_pct"]],
            textposition="top center" if seg in ("Vehicle", "Aerospace") else "bottom center",
            line=dict(width=4 if seg == "Vehicle" else 2.2, color=palette[seg]),
            marker=dict(size=9 if seg == "Vehicle" else 6),
        ))
    fig1.add_hline(y=80.0, line_dash="dash", line_color="#64748B", annotation_text="APQC Cross-Industry Median (~80%)")
    fig1.update_layout(
        title="On-Time Payment % by Segment (Jan-Jun 2026) — Vehicle Rebounded to 79.0% in June",
        yaxis_title="On-Time Payment %",
        xaxis_title="Due Month",
        yaxis=dict(range=[55, 96]),
        template="plotly_white",
        height=420,
        margin=dict(t=55, l=50, r=25, b=45),
    )

    # 2. Count vs USD-Weighted On-Time % by Legal Entity
    fig2 = go.Figure(data=[
        go.Bar(name="Count-Based On-Time %", x=cs["company_code"] + " (" + cs["source_erp"] + ")", y=cs["on_time_pct"], marker_color="#1F3864"),
        go.Bar(name="USD-Weighted On-Time %", x=cs["company_code"] + " (" + cs["source_erp"] + ")", y=cs["usd_on_time_pct"], marker_color="#4B8BBE"),
    ])
    fig2.update_layout(
        barmode="group",
        title="Legal Entity Performance: Oracle GB01 (87.2%) Leads Company; BR01/MX01 Trail on Large Invoices",
        yaxis_title="On-Time %",
        yaxis=dict(range=[50, 96]),
        template="plotly_white",
        height=420,
        margin=dict(t=55, l=50, r=25, b=65),
    )

    # 3. Duplicate Exposure USD by Segment & Double-Paid vs Open
    dup_seg = dup_df.groupby(["segment", "double_paid_flag"], as_index=False)["exposure_usd"].sum()
    segs = sorted(dup_df["segment"].unique())
    open_vals = [float(dup_seg[(dup_seg["segment"] == s) & (~dup_seg["double_paid_flag"])]["exposure_usd"].sum()) for s in segs]
    paid_vals = [float(dup_seg[(dup_seg["segment"] == s) & (dup_seg["double_paid_flag"])]["exposure_usd"].sum()) for s in segs]
    fig3 = go.Figure(data=[
        go.Bar(name="Open / Blockable Duplicate ($195.9K)", x=segs, y=open_vals, marker_color="#F39C12"),
        go.Bar(name="Already Double-Paid Leakage ($43.4K)", x=segs, y=paid_vals, marker_color="#C0392B"),
    ])
    fig3.update_layout(
        barmode="stack",
        title="Duplicate-Invoice Exposure ($239,220 USD Across 18 Pairs)",
        yaxis_title="USD Exposure",
        template="plotly_white",
        height=390,
        margin=dict(t=55, l=50, r=25, b=45),
    )

    # 4. Vehicle On-Time % by Payment Method
    br01_wire_pct = float(vm[(vm["company_code"] == "BR01") & (vm["primary_method"] == "WIRE")]["on_time_pct"].iloc[0])
    mx01_sepa_pct = float(vm[(vm["company_code"] == "MX01") & (vm["primary_method"] == "SEPA")]["on_time_pct"].iloc[0])
    fig4 = go.Figure()
    for cc, color in [("BR01", "#C0392B"), ("MX01", "#2471A3")]:
        sub = vm[vm["company_code"] == cc]
        fig4.add_trace(go.Bar(
            name=cc,
            x=sub["primary_method"],
            y=sub["on_time_pct"],
            text=[f"{v:.1f}%" for v in sub["on_time_pct"]],
            textposition="outside",
            marker_color=color,
        ))
    fig4.update_layout(
        barmode="group",
        title=f"Vehicle Root Cause: BR01 WIRE ({br01_wire_pct:.1f}%) & MX01 SEPA-Coded ({mx01_sepa_pct:.1f}%) Bottlenecks",
        yaxis_title="On-Time %",
        yaxis=dict(range=[0, 100]),
        template="plotly_white",
        height=390,
        margin=dict(t=55, l=50, r=25, b=45),
    )

    return {
        "trend": pio.to_html(fig1, full_html=False, include_plotlyjs=True),
        "entity": pio.to_html(fig2, full_html=False, include_plotlyjs=False),
        "dups": pio.to_html(fig3, full_html=False, include_plotlyjs=False),
        "vehicle": pio.to_html(fig4, full_html=False, include_plotlyjs=False),
    }


def _df_to_html_table(df: pd.DataFrame) -> str:
    headers = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    body_rows = []
    for _, row in df.iterrows():
        cells = "".join(f"<td>{html.escape(str(v))}</td>" for v in row.tolist())
        body_rows.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{headers}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"


def generate_html_report(
    output_path: Path,
    silver: Dict[str, Any],
    dup_res: Dict[str, Any],
    analytics: Dict[str, Any],
    sens_df: pd.DataFrame,
) -> None:
    """Write self-contained offline interactive executive HTML dashboard."""
    figs = _build_plotly_divs(dup_res, analytics)
    ov = analytics["overall_summary"]
    ds = analytics["duplicate_summary"]
    cs = analytics["controls_summary"]
    ob = analytics["oracle_match_bridge"]

    dup_table_df = dup_res["duplicate_pairs"][[
        "duplicate_group_id", "company_code", "segment", "vendor_name",
        "original_invoice_id", "duplicate_invoice_id", "original_invoice_num",
        "duplicate_invoice_num", "variation_type", "currency", "local_amount",
        "exposure_usd", "payment_status", "recommended_action",
    ]].copy()
    dup_table_df["local_amount"] = dup_table_df["local_amount"].map(lambda x: f"{x:,.2f}")
    dup_table_df["exposure_usd"] = dup_table_df["exposure_usd"].map(lambda x: f"${x:,.2f}")

    recon_table_html = _df_to_html_table(silver["reconciliation"])
    sens_table_html = _df_to_html_table(sens_df)
    dup_table_html = _df_to_html_table(dup_table_df)

    jun_veh = float(
        analytics["segment_month"]
        .query("segment == 'Vehicle' and due_month == '2026-06'")["on_time_pct"]
        .iloc[0]
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Case A — Global AP Payment Performance & Duplicate Audit</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; background: #F4F6F9; color: #1E293B; }}
  header {{ background: #1F3864; color: #FFF; padding: 26px 40px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 24px; }}
  header p {{ margin: 0; opacity: 0.88; font-size: 14px; }}
  main {{ max-width: 1380px; margin: 24px auto; padding: 0 24px 48px; }}
  .decision-banner {{ background: #FFF8E6; border-left: 6px solid #D97706; padding: 18px 22px; border-radius: 6px; margin-bottom: 22px; box-shadow: 0 1px 4px rgba(0,0,0,0.06); }}
  .decision-banner h2 {{ margin: 0 0 8px 0; color: #92400E; font-size: 18px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
  .kpi {{ background: #FFF; padding: 16px 18px; border-radius: 8px; box-shadow: 0 1px 4px rgba(0,0,0,0.06); border-top: 4px solid #1F3864; }}
  .kpi .label {{ font-size: 12px; text-transform: uppercase; color: #64748B; font-weight: 600; }}
  .kpi .val {{ font-size: 26px; font-weight: 700; color: #0F172A; margin: 6px 0 4px; }}
  .kpi .sub {{ font-size: 12px; color: #475569; }}
  .chart-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 24px; }}
  .card {{ background: #FFF; padding: 18px 20px; border-radius: 8px; box-shadow: 0 1px 4px rgba(0,0,0,0.06); margin-bottom: 20px; overflow-x: auto; }}
  .card h3 {{ margin: 0 0 12px 0; color: #1F3864; font-size: 16px; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 12.5px; }}
  th {{ background: #1F3864; color: #FFF; text-align: left; padding: 8px 10px; }}
  td {{ border-bottom: 1px solid #E2E8F0; padding: 7px 10px; }}
  tr:nth-child(even) {{ background: #F8FAFC; }}
  @media (max-width: 1000px) {{ .chart-grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>Case A — Global AP Payment Performance &amp; Duplicate Exposure Audit</h1>
  <p>Prepared by {html.escape(str(silver['reconciliation'].iloc[0]['source_table'] and 'Aryan Desai | Finance Data Engineering'))} &bull; Extract Cutoff: 30-Jun-2026 &bull; Medallion Python + SQLite SQL Pipeline</p>
</header>
<main>
  <div class="decision-banner">
    <h2>Executive Decision: NO-GO on Next-Month US Central Payment Cutover — Execute Modified 60-Day Stabilization Plan</h2>
    <p style="margin:0; line-height:1.5;">
      <strong>1) Premise Refuted:</strong> Vehicle's Feb–May dip (~67%) already rebounded to <strong>{jun_veh:.1f}% in June</strong> (MX01 82.4%, BR01 75.0%), and excluding Vehicle lifts company-wide On-Time % by only <strong>+{ov['ex_vehicle_lift_pp']:.2f} pp</strong> ({ov['all_on_time_pct']:.2f}% → {ov['ex_vehicle_on_time_pct']:.2f}%).<br/>
      <strong>2) ERP &amp; Vendor Data Are Healthy:</strong> Oracle UK (<strong>GB01</strong>) leads the entire company at <strong>87.2%</strong>, and Oracle supplier matching is <strong>99.9%</strong> ({ob['clean_oracle_matched_after_pay_recovery']}/{ob['unique_oracle_rows']}) once zero-padded.<br/>
      <strong>3) Immediate Priorities:</strong> Halt 15 open duplicate bills (<strong>${ds['open_avoidable_usd']:,.2f}</strong>), recover 3 double-paid duplicates (<strong>${ds['already_paid_usd']:,.2f}</strong>), enforce blocks on 10 Blocked vendors paid <strong>${cs['blocked_paid_usd']:,.2f}</strong>, and resolve BR01 WIRE / MX01 payment-rail delays before any Brazil NF-e/PIX or Mexico CFDI/SPEI centralization.
    </p>
  </div>

  <div class="kpi-grid">
    <div class="kpi"><div class="label">Company On-Time %</div><div class="val">{ov['all_on_time_pct']:.2f}%</div><div class="sub">{ov['all_total_invoices']:,} due invoices (${ov['all_total_usd']/1e6:.2f}M USD)</div></div>
    <div class="kpi"><div class="label">Vehicle Jun Rebound</div><div class="val">{jun_veh:.1f}%</div><div class="sub">Up from 70.8% Jan-Jun avg (MX01 82.4%, BR01 75.0%)</div></div>
    <div class="kpi"><div class="label">Oracle Vendor Match</div><div class="val">99.9%</div><div class="sub">0% raw join &rarr; {ob['zfill_oracle_matched_before_pay_recovery']}/{ob['unique_oracle_rows']} zfill + 5 pay-recovered</div></div>
    <div class="kpi"><div class="label">Duplicate Exposure</div><div class="val">${ds['total_exposure_usd']:,.2f}</div><div class="sub">{ds['duplicate_count']} pairs ({ds['already_paid_count']} double-paid = ${ds['already_paid_usd']:,.2f})</div></div>
    <div class="kpi"><div class="label">Blocked Vendor Paid</div><div class="val">${cs['blocked_paid_usd']:,.2f}</div><div class="sub">{cs['blocked_paid_invoices']} paid invoices across {cs['blocked_vendor_count']} Blocked vendors</div></div>
    <div class="kpi"><div class="label">2/10NT30 Missed Disc.</div><div class="val">${cs['discount_2_10_missed_settled_usd']:,.2f}</div><div class="sub">0 / {cs['discount_2_10_paid_invoices']} settled invoices paid within 10d</div></div>
  </div>

  <div class="chart-grid">
    <div class="card">{figs['trend']}</div>
    <div class="card">{figs['entity']}</div>
    <div class="card">{figs['dups']}</div>
    <div class="card">{figs['vehicle']}</div>
  </div>

  <div class="card">
    <h3>Complete Duplicate-Invoice Audit Register ({ds['duplicate_count']} Confirmed Pairs)</h3>
    {dup_table_html}
  </div>

  <div class="card">
    <h3>Sensitivity Matrix (8 Analytical Rule Variants)</h3>
    {sens_table_html}
  </div>

  <div class="card">
    <h3>Source-to-Target ETL Reconciliation Ledger</h3>
    {recon_table_html}
  </div>
</main>
</body>
</html>"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(page, encoding="utf-8")
