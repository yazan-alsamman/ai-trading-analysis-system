"""FORWARD runner piece: the old project's entry moments (trading_senior scripts/intra_fx_signals.py --feed fxpro),
needed by T_SWARM ARM F's consensus features. Runs the sandbox copy of the script with the OLD project's interpreter,
from the sandbox copy of its code (D:/forward_sandbox/ai-service), changing only the input CSV and the output folder.

    cd D:/forward_sandbox/ai-service
    C:/Users/LENOVO/Desktop/ai-trading-analysis-system/ai-service/.venv/Scripts/python.exe \
        D:/trading2/research/forward/fwd_fx_signals.py check        # history CSV -> must equal the stored file
    ... fwd_fx_signals.py forward OPEN-FORWARD                       # history + sealed FORWARD CSV (owner's go-ahead)
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path("D:/forward_sandbox/trading_senior/scripts/intra_fx_signals.py")
ROOT = Path("D:/trading2")
HIST_CSV = Path("D:/trading_senior/data/raw/GOLD_M1_201501020000_202611052359.csv")
FWD_CSV = ROOT / "data" / "GOLD_M1_202611060100_202612112359.csv"
FWD_SHA = "b8a8004f2347da1ac7af9687484bee0c6fe27cf5fc4440e3d1d594d29a733465"
RUNS = Path("D:/forward_sandbox/runs")
STORED = Path("D:/trading_senior/data/processed/intra_fx_sig_fxpro.parquet")


def run(csv: Path, out: Path) -> pd.DataFrame:
    out.mkdir(parents=True, exist_ok=True)
    src = SRC.read_text(encoding="utf-8")
    for a, b in (('OUT = Path(r"D:\\trading_senior\\data\\processed")', f'OUT = Path(r"{out}")'),
                 ('FX_EXPORT = Path(r"D:\\trading_senior\\data\\raw\\GOLD_M1_201501020000_202611052359.csv")', f'FX_EXPORT = Path(r"{csv}")')):
        assert a in src, a
        src = src.replace(a, b)
    sys.argv = ["intra_fx_signals.py", "--feed", "fxpro"]
    exec(compile(src, "sandbox:intra_fx_signals.py", "exec"), {"__name__": "__main__"})
    return pd.read_parquet(out / "intra_fx_sig_fxpro.parquet")


def check() -> None:
    S = run(HIST_CSV, RUNS / "signals_check")
    T = pd.read_parquet(STORED)
    k = ["family", "group", "time_utc", "dir"]
    m = S.merge(T, on=k, how="outer", indicator=True, suffixes=("", "_s"))
    v = m["_merge"].value_counts().to_dict()
    line = f"signals on the history CSV vs stored: new {len(S)} stored {len(T)} | {v}"
    print(line)
    (ROOT / "gold_ai" / "reports" / "fwd_fx_signals_check.txt").write_text(line, encoding="utf-8")


def forward(key: str) -> None:
    if key != "OPEN-FORWARD":
        raise PermissionError("FORWARD opens only with the owner's go-ahead")
    if hashlib.sha256(FWD_CSV.read_bytes()).hexdigest() != FWD_SHA:
        raise RuntimeError("FORWARD CSV fingerprint changed")
    comb = RUNS / "gold_m1_hist_plus_forward.csv"
    with open(comb, "wb") as w:
        w.write(HIST_CSV.read_bytes())
        with open(FWD_CSV, "rb") as f:
            next(f)
            for ln in f:
                w.write(ln)
    run(comb, RUNS / "signals_forward")


if __name__ == "__main__":
    os.chdir("D:/forward_sandbox/ai-service")
    sys.path.insert(0, os.getcwd())
    if sys.argv[1:2] == ["check"]:
        check()
    elif sys.argv[1:2] == ["forward"]:
        forward(sys.argv[2] if len(sys.argv) > 2 else "")
