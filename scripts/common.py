"""Folders and settings shared by every script.

In a script:  from common import RAW, PROCESSED, load_config
"""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
FIGURES = ROOT / "figures"


def load_config(name: str = "tangier") -> dict:
    """Load config/<name>.yaml, e.g. "tangier" or "sources"."""
    with open(CONFIG / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
