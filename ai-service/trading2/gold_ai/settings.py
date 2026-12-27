"""Paths and frozen configuration. Every run works from the repository root."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "gold_ai"
CONFIG = PKG / "config"
REGISTRY = PKG / "registry"
REPORTS = PKG / "reports"

M1_PATH = ROOT / "data/processed/gold_m1.parquet"          # Raw account, bid, server time (naive)
TICK_M1_PATH = ROOT / "data/processed/gold_m1_ticks.parquet"  # Standard account, from ticks, UTC
NEWS_PATH = ROOT / "data/processed/news.parquet"           # UTC
DRIVERS_ROOT = Path("D:/trading_senior/data")              # read in place (owner permission)

SERVER_TZ = "Europe/Athens"


@lru_cache
def load_yaml(name: str) -> dict:
    with open(CONFIG / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def costs() -> dict:
    return load_yaml("costs.yaml")
