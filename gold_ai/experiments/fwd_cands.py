"""FORWARD runners, stage 1: the raw candidate families behind MODEL / $50 / COMP, regenerated from any bars.

Each family is rebuilt with its original rule function and then labelled with the single exit the books use
(S2_T2_HEOD: stop 2 ATR_H1, target 2R, hold to the forced exit), exactly like cand_lab.evaluate restricted to it.
Driver-market families (silver / S&P / USDJPY) read the trading_senior driver files; in FORWARD mode they are read
through the FORWARD period (key OPEN-FORWARD) instead of SEMI_HOLDOUT. No source file is edited.

Run (checks, no FORWARD): python -m gold_ai.experiments.fwd_cands check
  1) reproduction: every family on the full history == its saved cand_lab parquet (rows, side, r)
  2) truncation: bars cut at 2026-10-06 give the same rows before 2026-10-05 as the full history
"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd

from ..periods import guard
from ..settings import DRIVERS_ROOT, REPORTS, costs
from . import cand_families as F1
from . import cand_families2 as F
from . import cand_families3 as G
from . import cand_families4 as H
from .cand_lab import FAMILIES, entries_ok, sim_all
from .cand_pool import DIP8, LAB, POOL16, POOL_EXIT, X6
from .fwd_data import KEY_SEMI, load_bars

_MODE = {"through": "SEMI_HOLDOUT", "key": KEY_SEMI}
FWD_DRIVER_DIR = DRIVERS_ROOT.parent.parent / "trading2" / "data"     # owner's MT5 exports for the FORWARD weeks


def driver_rows(sym: str) -> pd.DataFrame:
    """trading_senior driver M1 (processed + lockbox); in FORWARD mode plus the owner's MT5 export
    (data/<sym>_M1_*.csv or data/#<sym>_M1_*.csv, server time -> UTC, same as the gold CSV), rows after the stored end only."""
    parts = [pd.read_parquet(DRIVERS_ROOT / sub / f"{sym}_M1.parquet") for sub in ("processed/drivers", "lockbox/drivers")]
    d = pd.concat(parts)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    if _MODE["through"] == "FORWARD":
        from ..data.bars import server_to_utc
        from .fwd_data import csv_to_m1
        for f in sorted(FWD_DRIVER_DIR.glob(f"{sym}_M1_*.csv")) + sorted(FWD_DRIVER_DIR.glob(f"#{sym}_M1_*.csv")):
            c = csv_to_m1(f); c.index = server_to_utc(c.index)
            c.index = c.index.tz_localize("UTC") if c.index.tz is None else c.index.tz_convert("UTC")
            c = c.rename(columns={"tickvol": "tick_volume"})
            d = pd.concat([d, c[c.index > d.index.max()][[k for k in d.columns if k in c.columns]]])
    return d


def _driver_close(b: pd.DataFrame, sym: str, key: str) -> np.ndarray:
    """cand_families4.driver_close with the period taken from the runner mode (same cleaning rule)."""
    d = driver_rows(sym)[["close"]]
    d.index = d.index.as_unit("ns")
    d = guard(d, through=_MODE["through"], key=_MODE["key"], purpose=f"FORWARD runners: driver [{sym}]")["close"]
    r = np.log(d).diff()
    med = r.abs().rolling(60, min_periods=20).median().shift(1)
    d = d.where(~(r.abs() > 10 * med)).ffill()
    return d.reindex(b.index.as_unit("ns"), method="ffill", tolerance=pd.Timedelta(minutes=2)).to_numpy()


H.driver_close = _driver_close            # the rule functions look the name up in their module at call time


def rules(b: pd.DataFrame) -> dict:
    K = _MODE["key"]
    r = {n: (lambda n=n: FAMILIES[n](b)) for n in POOL16 if n in FAMILIES}
    r.update({
        "x_extreme_10d": lambda: F1.extreme_cross(b, 10), "x_extreme_20d": lambda: F1.extreme_cross(b, 20),
        "rsi_dip_trend": lambda: F.rsi_dip_trend(b), "rsi_m5_30_h4": lambda: F.rsi_dip(b, "5min", 30, "4h"),
        "failed_break_trend": lambda: F.failed_break_trend(b), "down_streak_trend": lambda: F.down_streak_trend(b),
        "rsi2_m15_trend": lambda: F.rsi2_m15_trend(b), "zscore_dip_trend": lambda: F.zscore_dip_trend(b),
        "vwap_dip_trend": lambda: F.vwap_dip_trend(b), "drop_from_high_trend": lambda: F.drop_from_high_trend(b),
        "silver_gap": lambda: H.silver_gap(b, K), "spx_haven": lambda: H.haven_flow(b, K, "USSPX500", -1),
        "jpy_haven": lambda: H.haven_flow(b, K, "USDJPY", -1), "fix_pm_follow": lambda: H.london_fix(b, "15:00", fade=False),
        "fix_am_follow": lambda: H.london_fix(b, "10:30", fade=False), "autocorr_switch": lambda: H.autocorr_switch(b),
        "r50_retouch": lambda: F1.round_all(b, 50.0, retouch_atr=1.0), "composite_macd": lambda: G.composite_macd(b),
    })
    return r


SAVED = {**{n: f"{n}.parquet" for n in POOL16}, **{n: f"n_{n}.parquet" for n in DIP8 + X6 + ["composite_macd"]},
         "r50_retouch": "r50_retouch_S2T2.parquet"}


def label(b: pd.DataFrame, cand: pd.DataFrame) -> pd.DataFrame:
    """cand_lab.evaluate restricted to S2_T2_HEOD (same filter, same simulator, same row order)."""
    c = costs(); comm = c["commission_lot_rt"] / c["contract_oz"]
    cand = cand[entries_ok(b, cand["m"].to_numpy())].reset_index(drop=True)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    js = (cand["m"].to_numpy() + 1).astype(np.int64); sides = cand["side"].to_numpy().astype(np.int64)
    risk = (2.0 * b["atr"].to_numpy()[cand["m"].to_numpy()]).astype(np.float64)
    r, g, w = sim_all(o, h, l, b["spread_px"].to_numpy(np.float64), b.index.as_unit("ns").asi8,
                      b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), js, sides, risk, 2.0, np.int64(0), comm)
    d = pd.DataFrame({"m": cand["m"], "j": js, "side": sides, "tday": b["tday"].to_numpy()[js],
                      "ny_hour": b["ny_mod"].to_numpy()[js] // 60, "exit": POOL_EXIT, "r": r, "gross": g, "why": w})
    return d.dropna(subset=["r"]).reset_index(drop=True)


def build_all(b: pd.DataFrame, names=None) -> dict[str, pd.DataFrame]:
    R = rules(b)
    return {n: label(b, R[n]()) for n in (names or list(SAVED))}


def set_forward(key: str) -> None:
    _MODE.update(through="FORWARD", key=key)


def check(names=None) -> None:
    b = load_bars(); bc = load_bars(cut="2026-10-06")
    R, Rc = rules(b), rules(bc)
    lines = []
    for n in names or list(SAVED):
        t0 = time.time()
        f = label(b, R[n]()); s = pd.read_parquet(LAB / SAVED[n]); s = s[s["exit"] == POOL_EXIT]
        same = len(f) == len(s) and (f["m"].to_numpy() == s["m"].to_numpy()).all() and (f["side"].to_numpy() == s["side"].to_numpy()).all()
        rmax = float(np.abs(f["r"].to_numpy() - s["r"].to_numpy()).max()) if same else np.nan
        c = label(bc, Rc[n]())
        fk, ck = f[f["tday"] < "2026-10-05"], c[c["tday"] < "2026-10-05"]
        tr = len(fk) == len(ck) and (fk["m"].to_numpy() == ck["m"].to_numpy()).all() and np.allclose(fk["r"], ck["r"], atol=1e-12)
        line = (f"{n:22s} saved {len(s):6d} new {len(f):6d} same_rows {same} max|dr| {rmax:.1e} | "
                f"cut-invariant {tr} ({len(fk)} vs {len(ck)}) | {time.time() - t0:.0f}s")
        print(line, flush=True); lines.append(line)
    (REPORTS / "fwd_cands_check.txt").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check(sys.argv[2:] or None)
