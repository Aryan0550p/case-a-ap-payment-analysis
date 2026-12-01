"""Three-tier explainable duplicate invoice detection engine with negative controls."""

from typing import Any, Dict, List, Tuple
import pandas as pd
from rapidfuzz import fuzz


def detect_duplicate_invoices(
    silver_invoices: pd.DataFrame,
    silver_payments: pd.DataFrame,
    silver_company: pd.DataFrame,
    silver_vendors: pd.DataFrame,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Identify true duplicate invoices, fuzzy near-misses, and negative controls.

    Tier 1: Exact normalized key (canonical_vendor_id, doc_type='INVOICE',
            invoice_num_norm, currency, amount).
    Tier 2: RapidFuzz guardrail checking residual same-vendor pairs for disguised typos.
    Tier 3: Negative controls proving cross-vendor shared numbers and credits are excluded.
    """
    tols = config["tolerances"]
    dd_cfg = config["duplicate_detection"]
    pay_tol = float(tols.get("payment_full_tol", 0.01))

    # Aggregate payments per invoice
    pay_agg = (
        silver_payments.groupby(["source_erp", "invoice_ref"])
        .agg(
            pay_count=("payment_id", "count"),
            total_paid=("amount_paid_clean", "sum"),
            first_payment_date=("payment_date_dt", "min"),
            last_payment_date=("payment_date_dt", "max"),
            payment_methods=("payment_method", lambda s: ",".join(sorted(set(s)))),
        )
        .reset_index()
        .rename(columns={"invoice_ref": "invoice_id"})
    )

    inv = silver_invoices.merge(pay_agg, on=["source_erp", "invoice_id"], how="left")
    inv["pay_count"] = inv["pay_count"].fillna(0).astype(int)
    inv["total_paid"] = inv["total_paid"].fillna(0.0).round(2)
    inv["is_paid_in_full"] = (inv["doc_type"] == "INVOICE") & (inv["total_paid"] >= inv["amount"] - pay_tol)
    inv["is_any_paid"] = inv["pay_count"] > 0

    inv = inv.merge(
        silver_company[["company_code", "entity_name", "segment", "region"]],
        on="company_code",
        how="left",
    )
    inv = inv.merge(
        silver_vendors[["vendor_id", "vendor_name", "vendor_category", "payment_terms", "vendor_status"]],
        on="vendor_id",
        how="left",
    )

    # Tier 1: Exact normalized duplicate detection on standard INVOICE records
    std_mask = inv["doc_type"] == "INVOICE"
    dup_key = ["canonical_vendor_id", "invoice_num_norm", "currency", "amount"]
    std_sorted = inv[std_mask].sort_values(["canonical_vendor_id", "invoice_num_norm", "invoice_date", "invoice_id"]).copy()
    group_counts = std_sorted.groupby(dup_key)["invoice_id"].transform("count")
    dup_candidates = std_sorted[group_counts > 1].copy()

    # Build deterministic group IDs and primary vs duplicate copy flags
    dup_pairs_rows: List[Dict[str, Any]] = []
    copy_ids = set()
    group_map: Dict[str, str] = {}

    if not dup_candidates.empty:
        grp_idx = 0
        for _, grp in dup_candidates.groupby(dup_key, sort=True):
            grp_idx += 1
            gid = f"DUP-{grp_idx:03d}"
            grp_sorted = grp.sort_values(["invoice_date", "invoice_id"]).reset_index(drop=True)
            primary = grp_sorted.iloc[0]
            group_map[primary["invoice_id"]] = gid

            for copy_pos in range(1, len(grp_sorted)):
                copy = grp_sorted.iloc[copy_pos]
                copy_ids.add(copy["invoice_id"])
                group_map[copy["invoice_id"]] = gid

                orig_paid = bool(primary["is_any_paid"])
                dup_paid = bool(copy["is_any_paid"])
                if orig_paid and dup_paid:
                    p_status = "DOUBLE_PAID"
                    action = "URGENT: Recover duplicate payment from vendor / apply credit"
                elif orig_paid and not dup_paid:
                    p_status = "ORIGINAL_PAID_DUP_OPEN"
                    action = "Block duplicate copy immediately in ERP payment run"
                elif not orig_paid and dup_paid:
                    p_status = "DUP_PAID_ORIG_OPEN"
                    action = "Block primary entry; reconcile payment reference"
                else:
                    p_status = "BOTH_OPEN"
                    action = "Cancel duplicate copy prior to upcoming payment run"

                # Classify mutation mechanism between primary & duplicate invoice_num
                p_num = primary["invoice_num"]
                c_num = copy["invoice_num"]
                if p_num == c_num:
                    variation = "Exact text re-entry (new ERP ID)"
                elif p_num.upper() == c_num.upper():
                    variation = "Case difference (lowercase prefix)"
                elif p_num.replace("-", "") == c_num.replace("-", ""):
                    variation = "Missing/extra hyphen"
                else:
                    variation = "Added/removed leading zeros"

                dup_pairs_rows.append({
                    "duplicate_group_id": gid,
                    "source_erp": copy["source_erp"],
                    "company_code": copy["company_code"],
                    "segment": copy["segment"],
                    "vendor_id": copy["canonical_vendor_id"],
                    "vendor_name": copy["vendor_name"],
                    "original_invoice_id": primary["invoice_id"],
                    "duplicate_invoice_id": copy["invoice_id"],
                    "original_invoice_num": p_num,
                    "duplicate_invoice_num": c_num,
                    "normalized_invoice_num": copy["invoice_num_norm"],
                    "variation_type": variation,
                    "original_invoice_date": primary["invoice_date"].strftime("%Y-%m-%d"),
                    "duplicate_invoice_date": copy["invoice_date"].strftime("%Y-%m-%d"),
                    "days_apart": int((copy["invoice_date"] - primary["invoice_date"]).days),
                    "due_month": copy["due_month"],
                    "currency": copy["currency"],
                    "local_amount": float(copy["amount"]),
                    "fx_rate_usd": float(copy["fx_rate_usd"]),
                    "exposure_usd": float(copy["amount_usd"]),
                    "original_paid": orig_paid,
                    "duplicate_paid": dup_paid,
                    "double_paid_flag": orig_paid and dup_paid,
                    "payment_status": p_status,
                    "recommended_action": action,
                })

    inv["is_duplicate_copy"] = inv["invoice_id"].isin(copy_ids)
    inv["duplicate_group_id"] = inv["invoice_id"].map(group_map).fillna("")

    # Tier 2: RapidFuzz near-miss guardrail (excluding already caught Tier 1 pairs)
    alnum_thresh = int(dd_cfg.get("fuzzy_alnum_threshold", 85))
    digits_thresh = int(dd_cfg.get("fuzzy_digits_threshold", 85))
    max_days = int(dd_cfg.get("fuzzy_max_days_apart", 30))
    amt_tol = float(dd_cfg.get("fuzzy_amount_rel_tol", 0.02))

    fuzzy_near_misses: List[Dict[str, Any]] = []
    for vid, grp in inv[std_mask].groupby("canonical_vendor_id"):
        rows = grp.to_dict("records")
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                r1, r2 = rows[i], rows[j]
                if r1["duplicate_group_id"] and r1["duplicate_group_id"] == r2["duplicate_group_id"]:
                    continue
                dd = abs((r1["invoice_date"] - r2["invoice_date"]).days)
                if dd > max_days:
                    continue
                alnum_sim = fuzz.ratio(r1["invoice_num_alnum"], r2["invoice_num_alnum"])
                dig_sim = fuzz.ratio(r1["invoice_num_digits"], r2["invoice_num_digits"])
                amt_rel = abs(r1["amount"] - r2["amount"]) / max(abs(r1["amount"]), abs(r2["amount"]), 1.0)
                if (alnum_sim >= alnum_thresh or dig_sim >= digits_thresh) and amt_rel <= amt_tol:
                    fuzzy_near_misses.append({
                        "vendor_id": vid,
                        "invoice_id_1": r1["invoice_id"],
                        "invoice_id_2": r2["invoice_id"],
                        "num_1": r1["invoice_num"],
                        "num_2": r2["invoice_num"],
                        "alnum_sim": alnum_sim,
                        "digits_sim": dig_sim,
                        "amt_1": r1["amount"],
                        "amt_2": r2["amount"],
                        "days_apart": dd,
                    })

    # Tier 3: Negative Controls - Cross-vendor shared normalized invoice numbers
    cross_vendor_norm = inv[std_mask].copy()
    num_vendor_counts = cross_vendor_norm.groupby("invoice_num_norm")["canonical_vendor_id"].transform("nunique")
    neg_controls = (
        cross_vendor_norm[num_vendor_counts > 1]
        .sort_values(["invoice_num_norm", "canonical_vendor_id"])
        [[
            "source_erp",
            "company_code",
            "invoice_id",
            "canonical_vendor_id",
            "vendor_name",
            "invoice_num",
            "invoice_num_norm",
            "invoice_date",
            "currency",
            "amount",
            "amount_usd",
        ]]
        .copy()
    )

    bridge_df = pd.DataFrame(dup_pairs_rows)
    return {
        "invoices_enriched": inv,
        "duplicate_pairs": bridge_df,
        "fuzzy_near_misses": pd.DataFrame(fuzzy_near_misses),
        "negative_controls": neg_controls,
    }
