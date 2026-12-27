"""Range engine v1 (owner request 2026-12-11): fade stretched moves back to the day's VWAP.

Aim: earn on the back-and-forth days, where the zones and LEVELS engines tend to lose.
- VWAP of the trading day (from 17:00 NY), tick-volume weighted on typical price, from completed minutes only.
- Stretch: close is >= STRETCH x ATR_H1 away from VWAP. The extreme (high for an up-stretch) is tracked while stretched.
- Trigger: the first close back inside (STRETCH - BACK) x ATR_H1 = the move starts to turn. Decision at that close,
  entry next minute open, direction toward VWAP.
- Stop: beyond the stretch extreme + 0.2 ATR_H1, at least 1 ATR_H1 from the fill.
- Target: VWAP at the decision minute. Skip if the target is under 0.5R away.
- Exit: stop, target or the day's forced exit. Same costs and minute rules as the zones engine.
- One trade per stretch; a side re-arms only after price comes back within REARM x ATR_H1 of VWAP. No trades in the
  first hour of the trading day (VWAP too young).
v2 (owner choice 2026-12-11): range regime read from the last 6 completed H1 bars (efficiency ratio
|close now - close 6h ago| / sum of |hourly changes| <= 0.3), stretch 2.0 ATR, trigger back inside 1.75 ATR.
Two target versions: v2h = half-way to VWAP, v2v = VWAP.

Run: python -m gold_ai.experiments.range_build v2h -> gold_ai/datasets/range_v2h/trades.parquet
"""
from __future__ import annotations

import time

import numba
import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..settings import costs
from .zones_build import DATASETS, KEY, PURPOSE, simulate, wilder_atr_h1

OUT = DATASETS / "range_v1"
STRETCH, BACK, REARM, BUF, MIN_RISK, MIN_RR, WARMUP = 1.5, 0.25, 0.5, 0.2, 1.0, 0.5, 60
CONFIGS = {
    "v1": dict(stretch=1.5, er_max=None, target="vwap", min_rr=0.5),
    "v2h": dict(stretch=2.0, er_max=0.3, target="half", min_rr=0.3),
    "v2v": dict(stretch=2.0, er_max=0.3, target="vwap", min_rr=0.5),
}


def er_h1(b: pd.DataFrame, n: int = 6) -> np.ndarray:
    """Efficiency ratio of the last n completed H1 closes, usable from the next hour, on each M1 bar."""
    h = b["close"].resample("1h").last().dropna()
    er = (h - h.shift(n)).abs() / h.diff().abs().rolling(n).sum()
    er.index = er.index + pd.Timedelta(hours=1)
    return er.reindex(b.index, method="ffill").to_numpy()


@numba.njit(cache=True)
def triggers(h, l, c, vwap, atr, newday, mins_in_day, stretch, back, rearm):
    """Returns arrays (k, side, extreme) of fade triggers. side -1 = fade an up-stretch (sell)."""
    n = len(c)
    ks = np.empty(n, np.int64)
    sd = np.empty(n, np.int64)
    ex = np.empty(n)
    m = 0
    st_up, st_dn = 0, 0          # 0 armed, 1 stretched, 2 waiting to re-arm
    ext_up, ext_dn = 0.0, 0.0
    for k in range(n):
        if newday[k]:
            st_up, st_dn = 0, 0
        a = atr[k]
        if not np.isfinite(a) or a <= 0 or not np.isfinite(vwap[k]):
            continue
        dev = (c[k] - vwap[k]) / a
        # up side (sell fades)
        if st_up == 2 and dev <= rearm:
            st_up = 0
        if st_up == 0 and dev >= stretch:
            st_up, ext_up = 1, h[k]
        elif st_up == 1:
            ext_up = max(ext_up, h[k])
            if dev <= stretch - back:
                if mins_in_day[k] >= 0:
                    ks[m], sd[m], ex[m] = k, -1, ext_up
                    m += 1
                st_up = 2
        # down side (buy fades)
        if st_dn == 2 and dev >= -rearm:
            st_dn = 0
        if st_dn == 0 and dev <= -stretch:
            st_dn, ext_dn = 1, l[k]
        elif st_dn == 1:
            ext_dn = min(ext_dn, l[k])
            if dev >= -(stretch - back):
                if mins_in_day[k] >= 0:
                    ks[m], sd[m], ex[m] = k, 1, ext_dn
                    m += 1
                st_dn = 2
    return ks[:m], sd[:m], ex[:m]


def day_vwap(b: pd.DataFrame) -> np.ndarray:
    tp = (b["high"] + b["low"] + b["close"]) / 3
    v = b["tick_volume"].clip(lower=1).astype(float)
    g = b["tday"]
    return ((tp * v).groupby(g).cumsum() / v.groupby(g).cumsum()).to_numpy()


def build(cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = prepare_bars(load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE + " (range engine)"))
    o, hh, ll, cc = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    spr = b["spread_px"].to_numpy(np.float64)
    tns = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    ok_entry = (~b["entry_ban"].to_numpy()) & (~b["news_block"].to_numpy()) & (spr <= c_["max_spread_pts"] * c_["point"])
    vw = day_vwap(b)
    atr = wilder_atr_h1(b).reindex(b.index, method="ffill").to_numpy()
    tday = b["tday"].to_numpy()
    newday = np.r_[True, tday[1:] != tday[:-1]]
    idx_in_day = b.groupby("tday").cumcount().to_numpy()
    mins = np.where(idx_in_day >= WARMUP, 0, -1)
    er = er_h1(b)
    ks, sides, exts = triggers(hh, ll, cc, vw, atr, newday, mins, cfg["stretch"], BACK, REARM)
    rows = []
    for k, s, ext in zip(ks, sides, exts):
        j = k + 1
        if j >= len(b) or tns[j] - tns[k] != 60_000_000_000 or not ok_entry[j] or tns[j] >= flat[j] - 15 * 60_000_000_000:
            continue
        if tday[j] != tday[k]:
            continue
        if cfg["er_max"] is not None and not (er[k] <= cfg["er_max"]):
            continue
        a = atr[k]
        fill = o[j] + spr[j] if s > 0 else o[j]
        stop = ext - BUF * a if s > 0 else ext + BUF * a
        risk = s * (fill - stop)
        floored = risk < MIN_RISK * a
        if floored:
            stop, risk = fill - s * MIN_RISK * a, MIN_RISK * a
        tgt = vw[k] if cfg["target"] == "vwap" else fill + 0.5 * (vw[k] - fill)
        if s * (tgt - fill) < cfg["min_rr"] * risk:
            continue
        xi, xpx, why = simulate(o, hh, ll, spr, tns, flat[j], j, s, stop, tgt)
        if xi < 0:
            continue
        rows.append({"k": k, "j": j, "xi": xi, "t_dec": b.index[k] + pd.Timedelta(minutes=1), "tday": tday[k],
                     "side": int(s), "atr": a, "vwap": vw[k], "ext": ext, "fill": fill, "stop": stop, "tgt": tgt,
                     "floored": floored, "risk": risk, "er6": er[k], "exit_px": xpx, "why": int(why),
                     "r": (s * (xpx - fill) - comm) / risk})
    return pd.DataFrame(rows), b


def main(name: str = "v1") -> None:
    t0 = time.time()
    out = DATASETS / f"range_{name}"
    out.mkdir(parents=True, exist_ok=True)
    tr, _ = build(CONFIGS[name])
    tr.to_parquet(out / "trades.parquet")
    tr["y"] = pd.to_datetime(tr.tday).dt.year
    print(f"{len(tr)} trades in {time.time() - t0:.0f}s, {len(tr) / tr.tday.nunique():.2f} per trading day with a trade")
    print("rew/risk median", ((tr.tgt - tr.fill).abs() / tr.risk).median().round(2), "| floored", tr.floored.mean().round(2),
          "| exits", tr.why.value_counts(normalize=True).round(3).to_dict())
    print(tr.groupby("y").r.agg(["size", "mean", "sum"]).round(3).to_string())


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "v1")
