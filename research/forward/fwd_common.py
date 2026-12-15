"""Shared pieces of the trading_senior FORWARD runners (run with D:/trading_senior/.venv/Scripts/python.exe).
tsr and the trading_senior data are only read; every output goes to D:/trading2."""
from __future__ import annotations

import hashlib
import os

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod  # noqa: F401  (re-exported)
from tsr import config
from tsr.data import load_bars, normalize, read_mt5_csv

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FWD_CSV = os.path.join(ROOT, "data", "GOLD_M1_202611060100_202612112359.csv")
FWD_SHA = "b8a8004f2347da1ac7af9687484bee0c6fe27cf5fc4440e3d1d594d29a733465"
TS_P = config.DATA / "processed"
OUT = os.path.join(ROOT, "research", "forward", "out")
REPORTS = os.path.join(ROOT, "gold_ai", "reports")
HIST_END = pd.Timestamp("2026-11-05 22:00", tz="UTC")     # end of the research bars (17:00 New York)
PSEUDO_START = pd.Timestamp("2026-10-05 21:00", tz="UTC")  # pseudo-forward: new days from 2026-10-06 (summer time)
FWD_END = pd.Timestamp("2026-12-12 00:00", tz="UTC")


def bars(end: pd.Timestamp, forward_key: str | None = None) -> pd.DataFrame:
    """dev + lockbox gold bars (to 2026-11-05 21:59), plus the sealed FORWARD CSV only with the owner's key."""
    full = load_bars("XAUUSD", allow_lockbox=True)
    if forward_key is not None:
        if forward_key != "OPEN-FORWARD":
            raise PermissionError("FORWARD opens only with the owner's go-ahead")
        if hashlib.sha256(open(FWD_CSV, "rb").read()).hexdigest() != FWD_SHA:
            raise RuntimeError("FORWARD CSV fingerprint changed")
        f = normalize(read_mt5_csv(FWD_CSV), "XAUUSD")
        full = pd.concat([full, f[f.index > full.index.max()][full.columns]])
    return full[full.index < end]


class stable_sorts:
    """Context: every pandas sort_values / sort_index is stable. trading_senior sorts same-minute events with the
    default quicksort, whose tie order depends on the whole table's length; new days use a stable order instead."""
    def __enter__(self):
        self.o1, self.o2 = pd.DataFrame.sort_values, pd.Series.sort_values
        o1, o2 = self.o1, self.o2
        def s1(self_, *a, **k):
            k.setdefault("kind", "mergesort"); return o1(self_, *a, **k)
        def s2(self_, *a, **k):
            k.setdefault("kind", "mergesort"); return o2(self_, *a, **k)
        pd.DataFrame.sort_values, pd.Series.sort_values = s1, s2
        return self

    def __exit__(self, *exc):
        pd.DataFrame.sort_values, pd.Series.sort_values = self.o1, self.o2


def cmp(a: pd.DataFrame, z: pd.DataFrame, t: str, r: str, w: str | None = None) -> str:
    k = [t, "side"]
    a = a.assign(_n=a.groupby(k).cumcount()); z = z.assign(_n=z.groupby(k).cumcount())
    m = a.merge(z, on=k + ["_n"], how="outer", indicator=True, suffixes=("", "_2"))
    b = m[m["_merge"] == "both"]; v = m["_merge"].value_counts().to_dict()
    pa = a[r] * (a[w] if w else 1); pz = z[r] * (z[w] if w else 1)
    s = (f"{len(a)} vs {len(z)} | both {v.get('both', 0)} only-1st {v.get('left_only', 0)} only-2nd {v.get('right_only', 0)}"
         f" | max |dr| {np.abs(b[r] - b[r + '_2']).max():.1e}")
    if w:
        s += f" max |dw| {np.abs(b[w] - b[w + '_2']).max():.1e}"
    return s + f" | sum {pa.sum():+.2f} vs {pz.sum():+.2f}"


def write_report(name: str, lines: list[str]) -> None:
    open(os.path.join(REPORTS, name), "w", encoding="utf-8").write("\n".join(lines))
