"""Builds the TRIAD VPS package: only what the live services and the monthly retraining read.

    .venv\\Scripts\\python.exe vps\\build_bundle.py            -> D:\\triad_vps.zip

Layout inside the zip (unzip to C:\\TRIAD on the server):
    trading_senior\\   code, models, EAs, the gold bars and calendar the retraining reads, data\\live
    ai-service\\       the old project's code for SWARM arm F (scripts\\oldsig_gen.py), no data
    libs\\indicators\\ ai-service's path dependency
Left out on purpose: .env (Telegram token: copy it by hand), every .venv, research data, lockboxes
of other markets, reports.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

TS = Path(__file__).resolve().parents[1]
AI = TS.parent  # TRIAD lives in ai-service/triad; the zip layout on the VPS is unchanged
LIBS = AI.parent / "libs" / "indicators"
OUT = Path(r"D:\triad_vps.zip")

TS_DIRS = ["src", "scripts", "models", "mql5", "mql5_v2", "mql5_intraf", "tools", "vps", "docs"]
TS_FILES = [
    "pyproject.toml", ".env.example",
    "data/processed/XAUUSD_M1.parquet", "data/lockbox/XAUUSD_M1_lockbox.parquet",
    "data/processed/calendar.parquet", "data/lockbox/calendar_lockbox.parquet",
    "data/raw/bots/gold_m1_2026oct_nov.parquet",
    "data/processed/intra_fx_families_kept_parity.json",
    "data/live/botx_config.json", "data/live/botx_seed_monthly.csv", "data/live/state.json",
    "data/live/triad_regime.json", "data/live/triad_regime_log.csv",
]  # fmt: skip
AI_DIRS = ["app"]
AI_FILES = ["pyproject.toml", "uv.lock"]
SKIP = {"__pycache__", ".pytest_cache", ".venv", ".ruff_cache"}


def add_tree(z: zipfile.ZipFile, src: Path, arc: str) -> int:
    n = 0
    for p in src.rglob("*"):
        if p.is_file() and not SKIP.intersection(p.parts) and p.suffix != ".pyc":
            z.write(p, f"{arc}/{p.relative_to(src).as_posix()}")
            n += 1
    return n


def main() -> None:
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        n = sum(add_tree(z, TS / d, f"trading_senior/{d}") for d in TS_DIRS)
        for f in TS_FILES:
            p = TS / f
            if not p.exists():
                raise SystemExit(f"missing: {p}")
            z.write(p, f"trading_senior/{f}")
            n += 1
        n += sum(add_tree(z, AI / d, f"ai-service/{d}") for d in AI_DIRS)
        for f in AI_FILES:
            z.write(AI / f, f"ai-service/{f}")
            n += 1
        n += add_tree(z, LIBS, "libs/indicators")
        names = z.namelist()
    assert not any(Path(x).name == ".env" for x in names), ".env must not be packed"
    print(f"{OUT}: {n} files, {OUT.stat().st_size / 1e6:.1f} MB")
    shutil.copy2(TS / "vps" / "setup_vps.ps1", OUT.with_name("setup_vps.ps1"))
    print(f"{OUT.with_name('setup_vps.ps1')} (copy it next to the zip on the server)")


if __name__ == "__main__":
    main()
