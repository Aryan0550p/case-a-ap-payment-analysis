"""Deterministic data-quality, parsing, normalization, and audit logging helpers."""

from dataclasses import dataclass, asdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from typing import Dict, List, Optional, Tuple
import pandas as pd


@dataclass
class AuditEvent:
    """Single traceable data-quality audit record."""

    rule_id: str
    table_name: str
    record_key: str
    column_name: str
    severity: str       # INFO | REPAIRED | FLAGGED | DEDUPLICATED | QUARANTINED
    action_taken: str
    raw_value: str
    clean_value: str
    reason: str


class AuditLog:
    """Collects structured DQ audit records across ETL stages."""

    def __init__(self) -> None:
        self.events: List[AuditEvent] = []

    def log(
        self,
        rule_id: str,
        table_name: str,
        record_key: str,
        column_name: str,
        severity: str,
        action_taken: str,
        raw_value: object,
        clean_value: object,
        reason: str,
    ) -> None:
        self.events.append(
            AuditEvent(
                rule_id=rule_id,
                table_name=table_name,
                record_key=str(record_key),
                column_name=column_name,
                severity=severity,
                action_taken=action_taken,
                raw_value="" if raw_value is None else str(raw_value),
                clean_value="" if clean_value is None else str(clean_value),
                reason=reason,
            )
        )

    def to_dataframe(self) -> pd.DataFrame:
        if not self.events:
            return pd.DataFrame(columns=list(AuditEvent.__dataclass_fields__.keys()))
        return pd.DataFrame([asdict(e) for e in self.events])


def normalize_vendor_id(raw_id: str) -> str:
    """Zero-pad numeric supplier IDs to SAP/Master 10-digit canonical format."""
    cleaned = raw_id.strip()
    if not cleaned:
        return ""
    if cleaned.isdigit():
        return cleaned.zfill(10)
    return cleaned


def normalize_vendor_name(raw_name: str) -> str:
    """Trim whitespace and normalize case/punctuation for master entity matching."""
    s = re.sub(r"\s+", " ", raw_name.strip()).upper()
    s = re.sub(r"[.,]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize_invoice_number(raw_num: str) -> Tuple[str, str, str]:
    """Return (canonical_norm, alnum_only, digits_no_leading_zeros) for duplicate matching.

    Example: 'INV-0299672' -> ('INV-299672', 'INV0299672', '299672')
             'inv-460882'  -> ('INV-460882', 'INV460882', '460882')
             'INV52778'    -> ('INV-52778',  'INV52778',  '52778')
    """
    s = re.sub(r"\s+", "", raw_num.strip().upper())
    m = re.match(r"^([A-Z]+)[-_/\.]*0*(\d+)$", s)
    if m:
        canon = f"{m.group(1)}-{m.group(2)}"
    else:
        canon = re.sub(r"[^A-Z0-9]", "", s)
    alnum = re.sub(r"[^A-Z0-9]", "", s)
    digits = re.sub(r"\D", "", s).lstrip("0") or "0"
    return canon, alnum, digits


def parse_term_days(payment_terms: str) -> Optional[int]:
    """Convert payment terms code (NT30, NT45, NT60, NT90, 2/10NT30) into net due days."""
    pt = payment_terms.strip().upper()
    if not pt:
        return None
    if pt == "2/10NT30":
        return 30
    m = re.match(r"^NT(\d+)$", pt)
    return int(m.group(1)) if m else None


def parse_sap_date(raw_date: str) -> Optional[pd.Timestamp]:
    """Parse SAP YYYYMMDD date string strictly; return None if blank."""
    s = raw_date.strip()
    if not s:
        return None
    return pd.to_datetime(s, format="%Y%m%d", errors="raise")


def parse_oracle_date(raw_date: str) -> Tuple[Optional[pd.Timestamp], str]:
    """Parse Oracle DD-MON-YYYY or MM/DD/YYYY date string; return (Timestamp, format_tag).

    All slash-formatted Oracle INVOICE_DATE values were empirically verified as MM/DD/YYYY
    against GL_DATE (0-5d lag) and DUE_DATE - INVOICE_DATE == vendor payment_terms.
    """
    s = raw_date.strip()
    if not s:
        return None, "EMPTY"
    if "/" in s:
        return pd.to_datetime(s, format="%m/%d/%Y", errors="raise"), "MM/DD/YYYY"
    return pd.to_datetime(s, format="%d-%b-%Y", errors="raise"), "DD-MON-YYYY"


def parse_iso_date(raw_date: str) -> Optional[pd.Timestamp]:
    """Parse ISO YYYY-MM-DD date string."""
    s = raw_date.strip()
    if not s:
        return None
    return pd.to_datetime(s, format="%Y-%m-%d", errors="raise")


def parse_decimal_amount(raw_amt: str) -> float:
    """Parse numeric amount possibly containing thousands commas, rounding to 2 decimals."""
    s = raw_amt.strip().replace(",", "")
    try:
        dec = Decimal(s).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return float(dec)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid monetary amount: {raw_amt!r}") from exc


def build_id_range_lookup(
    rows: pd.DataFrame,
    id_col: str,
    entity_col: str,
    valid_entities: set,
) -> List[Tuple[int, int, str]]:
    """Build contiguous (min_id, max_id, entity) intervals from valid sequential ERP IDs."""
    valid = rows[rows[entity_col].isin(valid_entities)].copy()
    valid["_id_num"] = valid[id_col].astype(int)
    valid = valid.sort_values("_id_num")
    valid["_grp"] = (valid[entity_col] != valid[entity_col].shift(1)).cumsum()
    blocks: List[Tuple[int, int, str]] = []
    for (_, ent), grp in valid.groupby(["_grp", entity_col]):
        blocks.append((int(grp["_id_num"].min()), int(grp["_id_num"].max()), str(ent)))
    return blocks


def infer_entity_from_id_blocks(
    invoice_id: str,
    blocks: List[Tuple[int, int, str]],
) -> Optional[str]:
    """Return the entity whose contiguous ERP ID block surrounds `invoice_id`."""
    try:
        num = int(invoice_id)
    except ValueError:
        return None
    for low, high, ent in blocks:
        if low <= num <= high:
            return ent
    return None
