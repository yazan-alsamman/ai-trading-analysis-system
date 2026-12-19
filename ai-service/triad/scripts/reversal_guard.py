"""Reversal model as a GUARD for v1.2 (2026-11-25). Rules and gate fixed before running.

Guard signal: a reversal-model candidate (new 4 h high → expected DOWN reversal, or new 4 h low → UP) scored in the model's
top G% (G = 2 or 5; percentiles of OOS 2019–22 scores of its own wait-k model), from the k = 0, 1, 2, 3 models.
EXIT  : a v1.2 position whose direction the reversal threatens (long vs a top signal, short vs a bottom signal) is closed at
        the open of the next M1 bar after the signal.
SKIP  : a v1.2 entry is not taken if a threatening guard signal fired in the 30 minutes up to its signal bar.
Variants: EXIT, SKIP, EXIT+SKIP × G. v1.2 = frozen walk-forward model (default seed), top 5% / 2% at 2×, ≤ 3 positions, Raw costs.
GATE: return ÷ max drawdown higher than v1.2's in BOTH OOS 2019–22 and VALID 2023–25.
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
bars = load_bars("XAUUSD")
idx = bars.index
t, X = pl.build_trades(bars, cal, RAW, gi["round_step"], k=1.5)
p, _ = pl.walk_forward(t, X)
ref = np.sort(p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)])
t["p_raw"] = p
t["pct"] = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
cand = t[np.isfinite(p) & (t.period != "train-only") & (t.pct <= 5)].copy()
cand["w"] = np.where(cand.pct <= 2, 2.0, 1.0)

S = pd.concat([pd.read_parquet(config.DATA / "reversal" / f"scores_k{k}.parquet") for k in (0, 1, 2, 3)])
S = S[S.period != "train-only"]


def book(c):
    d = run_portfolio(c, bars, RAW, max_pos=3, direction="any")
    d = d.merge(c[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"])
    d["pnl"] = d.w * d.r
    return d


def stats(d, name):
    out = []
    for per, g in d.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out.append({"variant": name, "period": per, "trades": len(g), "total_R": g.pnl.sum(), "max_dd_R": dd,
                    "ret_dd": g.pnl.sum() / abs(dd), "R_per_risk": g.pnl.sum() / g.w.sum(),
                    "worst_day_R": dly.min()})
    return out


rows = stats(book(cand), "v1.2 (no guard)")
for G in (2, 5):
    sg = S[S.pct <= G]
    sig_i = sg.m1_i.to_numpy()
    sig_dir = sg.dirn.to_numpy()                       # +1 = top signal (threatens longs)
    order = np.argsort(sig_i)
    sig_i, sig_dir = sig_i[order], sig_dir[order]
    # SKIP: remove candidates with a threatening signal in the 30 minutes up to their signal bar
    c_skip = cand.copy()
    bad = []
    for r in c_skip.itertuples():
        a, b = np.searchsorted(sig_i, r.sig_i - 30), np.searchsorted(sig_i, r.sig_i, side="right")
        bad.append(bool((sig_dir[a:b] == r.side).any()))
    c_skip = c_skip[~np.array(bad)]

    def with_exit(c):
        o = c.copy()
        fe = pd.DatetimeIndex(o.force_exit_ts)
        new_fe = []
        for r, f in zip(o.itertuples(), fe):
            e = int(idx.searchsorted(r.ts, side="right"))          # entry bar
            x = int(idx.searchsorted(f, side="left"))
            a, b = np.searchsorted(sig_i, e), np.searchsorted(sig_i, x)
            hit = np.flatnonzero(sig_dir[a:b] == r.side)
            new_fe.append(idx[min(sig_i[a + hit[0]] + 1, len(idx) - 1)] if len(hit) else f)
        o["force_exit_ts"] = pd.DatetimeIndex(new_fe)
        cols = ["ts", "side", "entry_type", "sl_dist", "tp_r", "time_stop_bars", "force_exit_ts"]
        s_ = simulate(bars, o[cols], RAW)
        o = o.assign(r=s_.r.to_numpy(), exit_idx=s_.exit_idx.to_numpy(), reason=s_.reason.to_numpy(),
                     entry_idx=s_.entry_idx.to_numpy(), mfe_r=s_.mfe_r.to_numpy())
        return o

    for name, c in ((f"EXIT (top {G}%)", with_exit(cand)), (f"SKIP (top {G}%)", c_skip),
                    (f"EXIT + SKIP (top {G}%)", with_exit(c_skip))):
        rows += stats(book(c), name)
R = pd.DataFrame(rows)
base = R[R.variant == "v1.2 (no guard)"].set_index("period").ret_dd
verdict = {v: bool((R[R.variant == v].set_index("period").ret_dd > base).all()) for v in R.variant.unique()[1:]}
md = ["# Reversal model as a guard for v1.2 (gold, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      R.round(3).to_markdown(index=False), "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in verdict.items())]
(config.REPORTS / "reversal_guard.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
