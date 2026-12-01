"""Configuration and path resolution utilities for Case A pipeline."""

from pathlib import Path
from typing import Any, Dict, Optional
import yaml


def get_code_root() -> Path:
    """Return the root path of the `code/` directory."""
    return Path(__file__).resolve().parent.parent


def get_submission_root() -> Path:
    """Return the submission folder (`submission_aryan_case_a/`)."""
    return get_code_root().parent


def resolve_input_dir(explicit_dir: Optional[Path] = None) -> Path:
    """Locate `input_data/` deterministically across standard working layouts."""
    candidates = []
    if explicit_dir is not None:
        candidates.append(Path(explicit_dir))
    sub_root = get_submission_root()
    candidates.extend([
        sub_root.parent / "input_data",
        sub_root / "input_data",
        Path.cwd() / "input_data",
    ])
    for cand in candidates:
        if cand.is_dir() and (cand / "company_codes.csv").is_file():
            return cand.resolve()
    raise FileNotFoundError(
        "Could not locate input_data directory containing company_codes.csv. "
        f"Searched: {[str(c) for c in candidates]}"
    )


def load_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load YAML pipeline configuration."""
    path = Path(config_path) if config_path else get_code_root() / "config" / "pipeline_config.yaml"
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
