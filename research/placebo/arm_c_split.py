"""Follow-up to the frozen event placebo (descriptive, after the result; not part of the frozen decision).
Arm C split: twins BEFORE vs AFTER the real entry, net and gross of costs, and by level family.
Same twin construction as event_placebo.py (same day and side, 30-90 min away, >0.25 H1 ATR from every level,
before the real trade's forced exit). Twin value = mean over ALL eligible minutes (the expectation of the 200 draws).
    D:/trading_senior/.venv/Scripts/python.exe research/placebo/arm_c_split.py
"""
from __future__ import annotations

import dataclasses
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
from run_t4 import COST, CUT, OUT, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import LEVEL_COLS  # noqa: E402
from tsr.levels import build_levels, htf_atr  # noqa: E402
from tsr.pipeline import GROUP_CODE, build_trades, trades_from_events  # noqa: E402

PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
ZERO = dataclasses.replace(COST, commission_per_lot_side=0.0, spread_mult=0.0, spread_add=0.0, min_spread=0.0,
                           slip_market=0.0, slip_stop=0.0)
NBOOT, SEED = 2000, 20261209


def boot(z, col, rng):
    z = z[np.isfinite(z[col])]
    g = z.groupby("day")[col].agg(["sum", "size"])
    bi = rng.integers(len(g), size=(NBOOT, len(g)))
    bm = g["sum"].to_numpy()[bi].sum(1) / g["size"].to_numpy()[bi].sum(1)
    lo, hi = np.percentile(bm, [2.5, 97.5])
    return len(z), z[col].mean(), lo, hi


def main():
    rng = np.random.default_rng(SEED)
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    lv = build_levels(bars, round_step=25.0); atr = np.asarray(htf_atr(bars, "1h", 24), dtype="float64")
    t, _ = build_trades(bars, cal, COST, 25.0)
    tg, _ = build_trades(bars, cal, ZERO, 25.0)
    assert (t.entry_idx.to_numpy() == tg.entry_idx.to_numpy()).all()
    t["r0"] = tg.r.to_numpy()
    first = t.drop_duplicates(["entry_idx", "side"]).set_index(["entry_idx", "side"])
    R0 = pd.read_parquet(os.path.join(OUT, "t11_book_Y_C.parquet")).reset_index(drop=True)
    kk = list(zip(R0.entry_idx, R0.side))
    R0["r0"] = first.loc[kk, "r0"].to_numpy()
    fe = pd.DatetimeIndex(first.loc[kk, "force_exit_ts"].to_numpy())
    fe = fe.tz_localize("UTC") if fe.tz is None else fe
    day = lv["day"].to_numpy(); mins = lv["mins"].to_numpy(); idx = bars.index; c = bars.close.to_numpy()
    dist = np.abs(lv[LEVEL_COLS].to_numpy() - c[:, None]); dist[~np.isfinite(dist)] = np.inf
    okbar = (mins >= 30) & (mins < 22 * 60) & (dist.min(axis=1) > 0.25 * atr) & np.isfinite(atr)
    cand = []
    for r_, (ei, sd) in enumerate(zip(R0.entry_idx.to_numpy(), R0.side.to_numpy())):
        si = ei - 1; ts = idx[si]
        lo = idx.searchsorted(ts - pd.Timedelta(minutes=90)); hi = idx.searchsorted(ts + pd.Timedelta(minutes=90), side="right")
        j = np.arange(lo, hi); j = j[j + 1 < len(idx)]
        dt = (idx[j] - ts).total_seconds() / 60
        k = (np.abs(dt) >= 30) & (day[j] == day[si]) & okbar[j] & (idx[j + 1] < fe[r_])
        cand += [(r_, jj, sd, d_ > 0) for jj, d_ in zip(j[k], dt[k])]
    C = pd.DataFrame(cand, columns=["rid", "i", "side", "after"])
    U = C.drop_duplicates(["i", "side"]).reset_index(drop=True)
    ev = pd.DataFrame({"i": U.i, "kind": np.where(U.side > 0, "break_up", "break_down"), "level": c[U.i], "group": "TWIN",
                       "level_col": "twin", "tkey": U.i * 2 + (U.side > 0)})
    for nm, cm in (("r", COST), ("r0", ZERO)):
        tc, _ = trades_from_events(bars, cal, cm, ev, lv=lv, group_code=GROUP_CODE)
        m = pd.Series(tc.r.to_numpy(), index=tc.tkey.to_numpy()); m = m[~m.index.duplicated()]
        C[nm] = m.reindex((C.i * 2 + (C.side > 0)).to_numpy()).to_numpy()
    C = C[np.isfinite(C.r) & np.isfinite(C.r0)]
    for sub, cc in (("all", C), ("before", C[~C.after]), ("after", C[C.after])):
        g = cc.groupby("rid")[["r", "r0"]].mean()
        R0[f"tw_{sub}"] = g.r.reindex(R0.index).to_numpy(); R0[f"tw0_{sub}"] = g.r0.reindex(R0.index).to_numpy()
        R0[f"d_{sub}"] = R0.r - R0[f"tw_{sub}"]; R0[f"d0_{sub}"] = R0.r0 - R0[f"tw0_{sub}"]
    R0["day"] = trading_day(R0.entry_time)
    both = np.isfinite(R0.d_before) & np.isfinite(R0.d_after)
    L = [f"=== arm C split {pd.Timestamp.now()} (descriptive follow-up, not part of the frozen decision)",
         f"real trades {len(R0)}; with before-twins {np.isfinite(R0.d_before).sum()}, with after-twins {np.isfinite(R0.d_after).sum()}, with both {both.sum()}",
         "columns: n | real mean | twin mean | paired diff | 95% CI (day bootstrap)"]
    for pn, (a, b) in PER.items():
        L.append(f"\n--- {pn}")
        z0 = R0[(R0.entry_time >= a) & (R0.entry_time < b)]
        for sub in ("all", "before", "after"):
            for lab, z in ((sub, z0), (sub + " [trades with both]", z0[both.loc[z0.index]])):
                if lab.startswith("all ["):
                    continue
                for net, (rc, tc_, dc) in (("net", ("r", f"tw_{sub}", f"d_{sub}")), ("gross", ("r0", f"tw0_{sub}", f"d0_{sub}"))):
                    zz = z[np.isfinite(z[dc])]
                    n, md, lo, hi = boot(z, dc, rng)
                    L.append(f"{lab:28s} {net:5s} n {n:4d} | real {zz[rc].mean():+.3f} | twin {zz[tc_].mean():+.3f} | diff {md:+.3f} [{lo:+.3f}, {hi:+.3f}]")
        L.append("by family (AFTER twins, net): " + ", ".join(
            f"{g} n {np.isfinite(q.d_after).sum()} {q.d_after.mean():+.3f}" for g, q in z0.groupby("group")))
        L.append("by family (ALL twins, net):   " + ", ".join(
            f"{g} n {np.isfinite(q.d_all).sum()} {q.d_all.mean():+.3f}" for g, q in z0.groupby("group")))
        L.append(f"cost in R: real {(z0.r0 - z0.r).mean():.3f}, twins (all) {(z0.tw0_all - z0.tw_all).mean():.3f}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(HERE, "out", "arm_c_split.txt"), "w", encoding="utf-8").write(txt)
    R0.to_parquet(os.path.join(HERE, "out", "arm_c_split.parquet"))


if __name__ == "__main__":
    main()
