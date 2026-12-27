"""Two user ideas on v1.2's own scores (2026-11-24). Rules and gates agreed with the user BEFORE running.

IDEA 1 — tiered risk: top 2% at 2R, 2–5% at 1R (= v1.2), plus the 5–10% band at s = 0.25R or 0.5R.
  ≤ 3 open positions; a 5–10% trade is only taken while fewer than 2 positions are open (one slot kept for top trades).
  PASS: total R higher AND return ÷ max DD not lower than v1.2, in OOS 2019–22 and VALID 2023–25, Raw and Standard costs.
IDEA 2 — the worst-scored breaks (bottom 10% / bottom 20% of OOS scores): do not enter at the break; wait at the
  break's STOP level (break entry ∓ 1.5 × H1 ATR), order live until the break's normal exit time (news / 16:55 NY):
  2A (user's) LIMIT in the break's direction at the stop level; SL 1.5 × H1 ATR further; exit at the break entry price
     (TP 1R) or no TP (to news / 16:55).
  2B (opposite) STOP order AGAINST the break at the stop level (joins the failure); SL back at the break entry price
     (1.5 × H1 ATR); TP 1R or no TP.
  Check first: do bad-scored breaks really hit their stop more often than others?
  Layer at 0.5R next to v1.2 (dropped if opposite an open v1.2 position). PASS: layer positive in OOS and VALID AND
  combined return ÷ max DD above v1.2's in both (Raw).
v1.2 = frozen walk-forward model (default seed), percentiles against OOS 2019–22 scores.
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS, CostModel
from tsr.data import load_bars

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
STANDARD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
bars = load_bars("XAUUSD")
idx = bars.index

t, X = pl.build_trades(bars, cal, RAW, gi["round_step"], k=1.5)
p, _ = pl.walk_forward(t, X)
t["p_raw"] = p
ref = np.sort(p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)])
t["pct"] = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
ts_, _ = pl.build_trades(bars, cal, STANDARD, gi["round_step"], k=1.5)
assert len(ts_) == len(t) and (ts_.sig_i.to_numpy() == t.sig_i.to_numpy()).all()
t["r_std"] = ts_.r.to_numpy()
t = t[np.isfinite(t.p_raw) & (t.period != "train-only")].copy()
t["A"] = t.sl_dist / 1.5


def curve(tr, col="pnl"):
    out = {}
    for per, g in tr.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize())[col].sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = {"trades": len(g), "total_R": g[col].sum(), "max_dd": dd,
                    "ret_dd": g[col].sum() / abs(dd) if dd < 0 else np.inf}
    return out


# ---------------- IDEA 1
def tier_book(s3):
    c = t[t.pct <= 10].sort_values(["entry_idx", "p_raw"], ascending=[True, False]).drop_duplicates(["entry_idx", "side"])
    w = np.select([c.pct <= 2, c.pct <= 5], [2.0, 1.0], s3)
    c = c.assign(w=w)
    c = c[c.w > 0]                       # zero-weight rows must not occupy position slots
    open_, keep = [], []
    for r in c.itertuples():
        open_ = [x for x in open_ if x >= r.entry_idx]
        cap = 3 if r.w >= 1 else 2
        if len(open_) >= cap:
            continue
        open_.append(r.exit_idx)
        keep.append(r.Index)
    b = c.loc[keep].copy()
    b["pnl"], b["pnl_std"] = b.w * b.r, b.w * b.r_std
    return b


rows1 = []
for lab, s3 in (("v1.2 (top 5%, 2% at 2×)", 0.0), ("+ 5–10% at 0.25R", 0.25), ("+ 5–10% at 0.5R", 0.5)):
    b = tier_book(s3)
    b = b[b.w > 0]
    for cl, col in (("Raw", "pnl"), ("Standard", "pnl_std")):
        for per, v in curve(b, col).items():
            rows1.append({"book": lab, "costs": cl, "period": per, **v,
                          "band_5_10_avg_r": b[(b.w < 1) & (b.period == per)][col.replace("pnl", "r")].mean()
                          if s3 else np.nan})
R1 = pd.DataFrame(rows1)
base1 = R1[R1.book.str.startswith("v1.2")].set_index(["costs", "period"])
pass1 = {}
for lab in R1.book.unique()[1:]:
    g = R1[R1.book == lab].set_index(["costs", "period"])
    pass1[lab] = bool(((g.total_R > base1.total_R) & (g.ret_dd >= base1.ret_dd)).all())

# ---------------- IDEA 2
v12 = tier_book(0.0)
v12 = v12[v12.w > 0]
hit = t.assign(band=pd.cut(t.pct, [0, 5, 50, 80, 90, 100], labels=["top 5%", "5–50%", "50–80%", "bottom 10–20%", "bottom 10%"]))
hits = hit.groupby(["period", "band"], observed=True).agg(breaks=("r", "size"), stop_hit=("reason", lambda s: (s == "sl").mean()),
                                                          avg_r=("r", "mean")).reset_index()


def bad_layer(bottom, mode, tp):
    c = t[t.pct >= 100 - bottom].drop_duplicates(["entry_idx", "side"])
    zone = c.sl0.to_numpy()
    s = c.side.to_numpy()
    A = c.A.to_numpy()
    if mode == "2A":
        side, etype, sl = s, "limit", zone - s * 1.5 * A
    else:
        side, etype, sl = -s, "stop", zone + s * 1.5 * A
    o = pd.DataFrame({"ts": c.ts.to_numpy(), "side": side, "entry_type": etype, "entry_price": zone,
                      "expiry_bars": 1400, "sl": sl, "tp_r": tp, "force_exit_ts": c.force_exit_ts.to_numpy(),
                      "period": c.period.to_numpy()})
    out = {}
    for cl, cost in (("Raw", RAW), ("Standard", STANDARD)):
        r = simulate(bars, o, cost)
        r = r[r.filled].copy()
        ve, vx, vs = v12.entry_idx.to_numpy(), v12.exit_idx.to_numpy(), v12.side.to_numpy()
        ok = [not (vs[(ve <= e) & (vx >= e)] != sd).any() for e, sd in zip(r.entry_idx, r.side)]
        r = r[ok]
        r["w"] = 0.5
        r["pnl"] = r.w * r.r
        out[cl] = (r, len(c))
    return out


rows2 = []
base_c = curve(v12)
for bottom in (10, 20):
    for mode in ("2A", "2B"):
        for tp in (1.0, np.nan):
            res = bad_layer(bottom, mode, tp)
            for cl, (r, n_src) in res.items():
                comb = curve(pd.concat([v12[["entry_time", "period", "pnl"]], r[["entry_time", "period", "pnl"]]]))
                for per in ("OOS 2019-22", "VALID 2023-26"):
                    g = r[r.period == per]
                    rows2.append({"layer": f"{mode} bottom {bottom}% TP {'1R' if tp == 1.0 else 'none'}", "costs": cl,
                                  "period": per, "fill_rate": len(r) / max(n_src, 1), "trades": len(g),
                                  "win": (g.r > 0).mean(), "avg_r": g.r.mean(), "total_R_layer": g.pnl.sum(),
                                  "v1.2_ret_dd": base_c[per]["ret_dd"], "combined_ret_dd": comb[per]["ret_dd"]})
R2 = pd.DataFrame(rows2)
pass2 = {}
for lab in R2.layer.unique():
    g = R2[(R2.layer == lab) & (R2.costs == "Raw")].set_index("period")
    pass2[lab] = bool(((g.avg_r > 0) & (g.combined_ret_dd > g["v1.2_ret_dd"])).all())

md = ["# Tiered risk and bad-break re-entries (gold, v1.2 scores, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      "## Idea 1 — tiered risk\n", R1.round(3).to_markdown(index=False),
      "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in pass1.items()),
      "\n## Idea 2 — check: stop-hit rate by model score band (Template A)\n", hits.round(3).to_markdown(index=False),
      "\n## Idea 2 — layers at 0.5R\n", R2.round(3).to_markdown(index=False),
      "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in pass2.items())]
(config.REPORTS / "tiers_and_bad_breaks.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
