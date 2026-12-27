"""FORWARD runners, stage 0: bars for any cut date, and the FORWARD CSV -> M1 parquet converter.

- load_bars(cut=None): the same bars as cand_lab.load(), optionally truncated at `cut` (UTC, exclusive) BEFORE every
  derived column is computed. Used for the pseudo-forward check (cut 2026-10-06, then compare the last month).
- load_bars(forward_key="OPEN-FORWARD"): history + the FORWARD parquet appended (only after the owner's go-ahead).
- build_forward_parquet(key): converts the sealed FORWARD CSV with the same rules as research/clean_data.py, after
  checking its sha256 against FORWARD_SEAL.md. Never overwrites the history parquet.
- csv_to_m1(path): the conversion itself (tested on the history CSV, never on the FORWARD file before the go-ahead).
"""
from __future__ import annotations

import hashlib

import pandas as pd

from ..data.bars import server_to_utc
from ..labeling.sampler import prepare_bars
from ..periods import guard
from ..registry import log_access
from ..settings import M1_PATH, ROOT
from .zones_build import wilder_atr_h1

KEY_SEMI = "OPEN-SEMI-HOLDOUT"
FWD_CSV = ROOT / "data" / "GOLD_M1_202611060100_202612112359.csv"
FWD_SHA = "b8a8004f2347da1ac7af9687484bee0c6fe27cf5fc4440e3d1d594d29a733465"
FWD_PARQ = ROOT / "data" / "processed" / "gold_m1_forward.parquet"


def csv_to_m1(path) -> pd.DataFrame:
    """MT5 tab CSV -> M1 frame (server time, naive), dropping the fake isolated 00:00 summary bars like clean_data.py."""
    df = pd.read_csv(path, sep="\t")
    df.columns = [c.strip("<>").lower() for c in df.columns]
    df["time"] = pd.to_datetime(df["date"] + " " + df["time"], format="%Y.%m.%d %H:%M:%S")
    df = df.drop(columns=["date"]).set_index("time").rename(columns={"tickvol": "tick_volume", "vol": "real_volume"})
    t = df.index.to_series(); gap = t.shift(-1) - t
    fake = (df.index.hour == 0) & (df.index.minute == 0) & (df["spread"] == 0) & (gap > pd.Timedelta(minutes=30))
    out = df[~fake]
    out.index = out.index.as_unit("us")                       # same unit as the history parquet
    return out


def build_forward_parquet(key: str) -> pd.DataFrame:
    if key != "OPEN-FORWARD":
        raise PermissionError("the FORWARD file opens only with the owner's go-ahead (key OPEN-FORWARD)")
    h = hashlib.sha256(FWD_CSV.read_bytes()).hexdigest()
    if h != FWD_SHA:
        raise RuntimeError(f"FORWARD CSV fingerprint changed: {h[:12]} != {FWD_SHA[:12]}")
    log_access("FORWARD", key, "FORWARD runners: convert the sealed CSV to M1 parquet")
    f = csv_to_m1(FWD_CSV)
    last = pd.read_parquet(M1_PATH).index.max()
    if f.index.min() <= last:
        raise RuntimeError(f"FORWARD bars overlap the history ({f.index.min()} <= {last})")
    f.to_parquet(FWD_PARQ)
    return f


def load_bars(cut=None, forward_key: str | None = None, purpose: str = "FORWARD runners") -> pd.DataFrame:
    m = pd.read_parquet(M1_PATH)
    if forward_key is not None:
        if not FWD_PARQ.exists():
            raise FileNotFoundError("run build_forward_parquet first")
        m = pd.concat([m, pd.read_parquet(FWD_PARQ)[m.columns]])
    srv = m.index; m.index = server_to_utc(srv); m.index.name = "open_utc"; m["srv"] = srv
    m = m.drop(columns=["real_volume"], errors="ignore")
    if cut is not None:
        m = m[m.index < pd.Timestamp(cut, tz="UTC")]
    m["spread_f"] = m["spread"].where(m["spread"] > 0).ffill().bfill()
    m = guard(m, through="FORWARD" if forward_key else "SEMI_HOLDOUT", key=forward_key or KEY_SEMI, purpose=purpose)
    b = prepare_bars(m)
    b["atr"] = wilder_atr_h1(b).reindex(b.index, method="ffill").to_numpy()
    return b
