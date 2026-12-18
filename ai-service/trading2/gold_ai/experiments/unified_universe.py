"""Unified candidate universe v2 (foundation checks, 2026-12-12). Fixes found in the checks:
  1. exact bar mapping (no 'pad'): TRIAD rows after our last bar (2026-11-05) or without an exact bar are dropped;
  2. one row per TRADE: identical (bar, side, R) rows listed under several families are merged; families become flags.
All sources are market entries at the open of the bar after the signal, so `pos` (entry bar) is the decision time."""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from .cand_lab import entries_ok
from .cand_redundancy import universe as _universe_v1  # reuse loaders, then repair
from .raw_traits2 import units

TS = "D:/trading_senior/data/processed/"


def raw_rows_v3(b) -> pd.DataFrame:
    """v3 (2026-12-12, owner-approved fixes):
    - SWARM with the 0.9 H1-ATR stop (r_atr / filled_atr) instead of the fixed $15 stop, whose size went from ~6.5 ATR
      (2017) to ~0.8 ATR (2026) and made SWARM's R scale change over the years;
    - exact bar mapping for SWARM; one entry rule set for every family: cand_lab.entries_ok at the signal bar (pos - 1)."""
    parts = [d.assign(family=f"{e}:{f}") for e, f, d in units(b) if e != "T_SWARM"]
    rows = pd.read_parquet(TS + "intra_f_h_rows.parquet", columns=["i", "side", "r_atr", "filled_atr", "entry_time"])
    rows = rows[rows["filled_atr"].astype(bool)]
    fam = pd.read_parquet(TS + "intra_f_h_fam.parquet", columns=["i", "family"]).drop_duplicates()
    sw = rows.merge(fam, on="i")
    pos = b.index.get_indexer(pd.DatetimeIndex(pd.to_datetime(sw["entry_time"], utc=True)))
    parts.append(pd.DataFrame({"pos": pos, "side": sw["side"].to_numpy(), "r": sw["r_atr"].to_numpy(),
                               "family": "T_SWARM:" + sw["family"].astype(str)}))
    U = pd.concat([q[["pos", "side", "r", "family"]] for q in parts], ignore_index=True)
    U = U[(U["pos"] >= 1) & (U["pos"] < len(b) - 1) & U["r"].notna()].reset_index(drop=True)
    U["eligible"] = entries_ok(b, U["pos"].to_numpy() - 1)
    return U


def universe(b, version: str = "v3", report: dict | None = None) -> pd.DataFrame:
    if version == "v3":
        U = raw_rows_v3(b)
        if report is not None:
            e = U.assign(eng=U["family"].str.split(":").str[0]).groupby("eng")["eligible"].mean()
            report["eligible_share_by_engine"] = e.round(4).to_dict()
        U = U[U["eligible"]].drop(columns="eligible")
    else:
        U = _universe_v1(b)
    # 1. drop rows that were pad-mapped: re-derive exactness from the source times is not possible here, so
    #    drop everything on the last bar (where post-END rows collapsed) and rows whose bar is not their own time.
    U = U[U["pos"] < len(b) - 1].copy()
    U["eng"] = U["family"].str.split(":").str[0]
    # 2. merge identical trades
    U["key"] = U.groupby(["pos", "side", np.round(U["r"], 9)], sort=False).ngroup()
    fams = U.groupby("key")["family"].agg(lambda s: tuple(sorted(set(s))))
    first = U.drop_duplicates("key").set_index("key")[["pos", "side", "r"]]
    T = first.join(fams.rename("fams")).reset_index(drop=True)
    T["nlab"] = T["fams"].str.len()
    T["family"] = T["fams"].str[0]
    return T.sort_values(["pos", "side"], kind="stable").reset_index(drop=True)


def exact_check(b) -> dict:
    """How many TRIAD rows are outside our bars (these were pad-mapped in v1)."""
    idx = b.index; out = {}
    for name, f in [("T_TREND", "intra5_rows.parquet"), ("T_SWARM", "intra_f_h_rows.parquet")]:
        t = pd.DatetimeIndex(pd.to_datetime(pd.read_parquet(TS + f, columns=["entry_time"])["entry_time"], utc=True))
        out[name] = {"after_end": int((t > idx[-1]).sum()), "no_exact_bar_in_range": int(((idx.get_indexer(t) < 0) & (t <= idx[-1])).sum())}
    return out


@numba.njit(cache=True)
def agree(ns, side, ptr, fid, nfam, win_ns):
    """For each trade i: distinct families on OTHER trades in the last win_ns (same bar included), same side / opposite
    side, excluding i's own family labels."""
    n = len(ns); same = np.zeros(n, np.int32); opp = np.zeros(n, np.int32)
    own = np.full(nfam, -1, np.int64); ss = np.full(nfam, -1, np.int64); so = np.full(nfam, -1, np.int64)
    j0 = 0
    for i in range(n):
        while ns[i] - ns[j0] > win_ns:
            j0 += 1
        for q in range(ptr[i], ptr[i + 1]):
            own[fid[q]] = i
        k = i
        while k + 1 < n and ns[k + 1] == ns[i]:
            k += 1
        for j in range(j0, k + 1):
            if j == i:
                continue
            for q in range(ptr[j], ptr[j + 1]):
                f = fid[q]
                if own[f] == i:
                    continue
                if side[j] == side[i]:
                    if ss[f] != i:
                        ss[f] = i; same[i] += 1
                elif so[f] != i:
                    so[f] = i; opp[i] += 1
    return same, opp


def agreement(b, T: pd.DataFrame, minutes: int = 30) -> pd.DataFrame:
    ns = b.index.as_unit("ns").asi8[T["pos"].to_numpy()]
    cats = pd.Index(sorted({f for fs in T["fams"] for f in fs}))
    lens = T["nlab"].to_numpy(); ptr = np.concatenate([[0], np.cumsum(lens)]).astype(np.int64)
    fid = cats.get_indexer([f for fs in T["fams"] for f in fs]).astype(np.int64)
    s, o = agree(ns, T["side"].to_numpy().astype(np.int64), ptr, fid, len(cats), np.int64(minutes * 60 * 10**9))
    return T.assign(same30=s, opp30=o, net30=s - o)
