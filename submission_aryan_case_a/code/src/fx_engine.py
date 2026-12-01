"""FX rate cleaning, inversion repair, deduplication, and missing-month imputation."""

from typing import Dict
import pandas as pd
from .dq_rules import AuditLog


def clean_fx_rates(
    fx_raw: pd.DataFrame,
    rules: Dict,
    audit: AuditLog,
) -> pd.DataFrame:
    """Clean monthly FX rates (`from_currency -> USD`) and log every repair."""
    df = fx_raw.copy()
    df["avg_rate_raw"] = df["avg_rate"].astype(str)
    df["avg_rate_clean"] = pd.to_numeric(df["avg_rate"], errors="raise")
    df["fx_flag"] = "CLEAN"

    # 1. Detect and fix inverted rates (e.g., INR 2026-04 = 73.828 vs median ~0.013)
    if rules.get("fx_inr_inversion_repair", True):
        medians = df.groupby("from_currency")["avg_rate_clean"].transform("median")
        inverted_mask = (df["avg_rate_clean"] > medians * 5.0) | (df["avg_rate_clean"] < medians * 0.2)
        for idx, row in df[inverted_mask].iterrows():
            old_val = row["avg_rate_clean"]
            new_val = round(1.0 / old_val, 6)
            df.at[idx, "avg_rate_clean"] = new_val
            df.at[idx, "fx_flag"] = "REPAIRED_INVERSION"
            audit.log(
                rule_id="DQ-12A",
                table_name="fx_rates",
                record_key=f"{row['rate_month']}|{row['from_currency']}",
                column_name="avg_rate",
                severity="REPAIRED",
                action_taken="Reciprocal 1 / rate applied",
                raw_value=old_val,
                clean_value=new_val,
                reason=(
                    f"Rate {old_val} deviated >5x from {row['from_currency']} median "
                    f"({medians.loc[idx]:.6f}); inverted USD/{row['from_currency']} quote."
                ),
            )

    # 2. Resolve duplicate (rate_month, from_currency, to_currency) rows
    eur_strat = rules.get("fx_eur_2026_03_strategy", "mean")
    dup_mask = df.duplicated(subset=["rate_month", "from_currency", "to_currency"], keep=False)
    if dup_mask.any():
        dup_groups = df[dup_mask].groupby(["rate_month", "from_currency", "to_currency"])
        resolved_rows = []
        for (rm, fc, tc), grp in dup_groups:
            vals = grp["avg_rate_clean"].tolist()
            if eur_strat == "mean":
                chosen = round(float(grp["avg_rate_clean"].mean()), 6)
            elif eur_strat == "min":
                chosen = float(grp["avg_rate_clean"].min())
            elif eur_strat == "max":
                chosen = float(grp["avg_rate_clean"].max())
            elif eur_strat == "first":
                chosen = float(grp["avg_rate_clean"].iloc[0])
            elif eur_strat == "last":
                chosen = float(grp["avg_rate_clean"].iloc[-1])
            else:
                raise ValueError(f"Unsupported fx_eur_2026_03_strategy: {eur_strat}")

            first_row = grp.iloc[0].copy()
            first_row["avg_rate_clean"] = chosen
            first_row["fx_flag"] = f"DEDUP_{eur_strat.upper()}"
            resolved_rows.append(first_row)
            audit.log(
                rule_id="DQ-12B",
                table_name="fx_rates",
                record_key=f"{rm}|{fc}",
                column_name="avg_rate",
                severity="REPAIRED",
                action_taken=f"Resolved duplicate key via strategy='{eur_strat}'",
                raw_value=vals,
                clean_value=chosen,
                reason=f"Duplicate FX entries for {rm} {fc}->{tc}; unified deterministically.",
            )
        df = pd.concat([df[~dup_mask], pd.DataFrame(resolved_rows)], ignore_index=True)

    # 3. Fill missing currency-month combinations (e.g., BRL 2026-05)
    all_months = sorted(df["rate_month"].unique())
    all_currencies = sorted(df["from_currency"].unique())
    brl_strat = rules.get("fx_brl_2026_05_strategy", "linear_interp")
    grid = pd.MultiIndex.from_product(
        [all_months, all_currencies, ["USD"]],
        names=["rate_month", "from_currency", "to_currency"],
    ).to_frame(index=False)

    merged = grid.merge(df, on=["rate_month", "from_currency", "to_currency"], how="left")
    merged = merged.sort_values(["from_currency", "rate_month"]).reset_index(drop=True)

    missing_mask = merged["avg_rate_clean"].isna()
    if missing_mask.any():
        for curr in merged.loc[missing_mask, "from_currency"].unique():
            c_idx = merged["from_currency"] == curr
            s = merged.loc[c_idx, "avg_rate_clean"].copy()
            if brl_strat == "linear_interp":
                filled = s.interpolate(method="linear")
            elif brl_strat == "ffill":
                filled = s.ffill()
            elif brl_strat == "bfill":
                filled = s.bfill()
            else:
                raise ValueError(f"Unsupported fx_brl_2026_05_strategy: {brl_strat}")

            for idx in merged[c_idx & missing_mask].index:
                val = round(float(filled.loc[idx]), 6)
                merged.at[idx, "avg_rate_clean"] = val
                merged.at[idx, "avg_rate_raw"] = ""
                merged.at[idx, "fx_flag"] = f"IMPUTED_{brl_strat.upper()}"
                audit.log(
                    rule_id="DQ-12C",
                    table_name="fx_rates",
                    record_key=f"{merged.at[idx, 'rate_month']}|{curr}",
                    column_name="avg_rate",
                    severity="REPAIRED",
                    action_taken=f"Imputed missing rate via strategy='{brl_strat}'",
                    raw_value="MISSING",
                    clean_value=val,
                    reason=f"Missing FX rate for {merged.at[idx, 'rate_month']} {curr}->USD.",
                )

    keep_cols = [
        "rate_month",
        "from_currency",
        "to_currency",
        "avg_rate_raw",
        "avg_rate_clean",
        "fx_flag",
    ]
    return merged[keep_cols].sort_values(["from_currency", "rate_month"]).reset_index(drop=True)
