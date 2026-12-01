"""Bronze layer: string-first raw ingestion, schema validation, and lineage stamping."""

import hashlib
from pathlib import Path
from typing import Dict, List
import pandas as pd


SOURCE_FILES = {
    "ap_invoices_sap": "ap_invoices_sap.csv",
    "ap_invoices_oracle": "ap_invoices_oracle.csv",
    "ap_payments": "ap_payments.csv",
    "vendor_master": "vendor_master.csv",
    "company_codes": "company_codes.csv",
    "fx_rates": "fx_rates.csv",
}


def _row_sha256(values: List[str]) -> str:
    payload = "\x1f".join(values).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def load_bronze_tables(
    input_dir: Path,
    expected_schemas: Dict[str, List[str]],
) -> Dict[str, pd.DataFrame]:
    """Load all 6 source CSVs strictly as strings with provenance and contract checks."""
    bronze: Dict[str, pd.DataFrame] = {}

    for table_name, filename in SOURCE_FILES.items():
        csv_path = input_dir / filename
        if not csv_path.is_file():
            raise FileNotFoundError(f"Missing required source file: {csv_path}")

        df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
        expected_cols = expected_schemas[table_name]
        if list(df.columns) != expected_cols:
            raise ValueError(
                f"Schema mismatch in {filename}: expected {expected_cols}, got {list(df.columns)}"
            )
        if df.empty:
            raise ValueError(f"Source file {filename} is empty.")

        # Preserve exact 1-based CSV data row number (row 2 in CSV = data row 1) and row hash.
        df = df.copy()
        df["bronze_source_file"] = filename
        df["bronze_row_num"] = range(1, len(df) + 1)
        data_cols = expected_cols
        df["bronze_row_hash"] = [
            _row_sha256(row) for row in df[data_cols].itertuples(index=False, name=None)
        ]
        bronze[table_name] = df

    return bronze
