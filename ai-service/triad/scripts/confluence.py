"""Level confluence in v1.2 (user follow-up 2026-11-26). Questions and gate fixed before running.

Each v1.2 break row gets (all known at the signal bar):
  n_bar        rows breaking in the same bar and direction (what makes v1.2 stack positions)
  n_close      of those, levels within 0.10 × H1 ATR of this row's level (truly the same price)
  cluster      known levels (all v1.2 level columns, broken or not) within ±0.25 × H1 ATR of this row's level, this one excluded
  bar_atr      the break bar's range ÷ H1 ATR (a big bar crosses several levels)
PART 1 (description, raw pool and v1.2 picks; OOS 2019–22 and VALID 2023–25): avg net R by n_bar, by n_close vs "same bar but
  different prices", by cluster, and n_bar inside bar-size quintiles (is it confluence or just a big bar?).
PART 2 (test): v1.2 + the four confluence features, same pipeline, 3 seeds (seed 0 = v1.2 default). PASS if the 3-seed mean in
  BOTH OOS and VALID has total R ≥ BASE × 1.10, R per unit risk ≥ BASE − 0.02, max DD no worse than BASE × 1.20.
  Only a PASS gets the one-shot 2026 test (`--final`, v1.2 lockbox protocol: model on all dev data, thresholds from walk-forward
  OOS 2019–2025 scores); 2026 PASS = total R > BASE 2026 total R with DD no worse than BASE × 1.20.
"""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import LEVEL_COLS
from tsr.levels import build_levels, htf_atr
from tsr.pipeline import PARAMS, apply_v12, build_trades

FINAL = "--final" in sys.argv
bars = load_bars("XAUUSD", allow_lockbox=FINAL)
cal = cal_mod.load_all() if FINAL else cal_mod.load()
t, X = build_trades(bars, cal, COST, 25.0, k=1.5)
lv = build_levels(bars, 25.0)
A = htf_atr(bars, "1h", 24).to_numpy()
h, l = bars.high.to_numpy(), bars.low.to_numpy()
i, a = t.sig_i.to_numpy(), A[t.sig_i.to_numpy()]
key = pd.Series(list(zip(i, t.side)))
t["n_bar"] = key.map(key.value_counts()).to_numpy()
lvl = t.level.to_numpy()
grp = pd.DataFrame({"k": key, "lvl": lvl, "a": a})
n_close = np.ones(len(t))
for k, g in grp.groupby("k").groups.items():
    if len(g) > 1:
        v = lvl[g]
        n_close[g] = (np.abs(v[:, None] - v[None, :]) <= 0.10 * a[g][0]).sum(1)
t["n_close"] = n_close
M = np.column_stack([lv[c].to_numpy()[i] for c in LEVEL_COLS])
t["cluster"] = (np.abs(M - lvl[:, None]) <= 0.25 * a[:, None]).sum(1) - 1
t["bar_atr"] = (h[i] - l[i]) / a
CF = ["n_bar", "n_close", "cluster", "bar_atr"]
Xc = pd.concat([X, t[CF].reset_index(drop=True)], axis=1)


def wf(XX, seed, dev=None):
    year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
    y = (t.r > 0).astype(int).to_numpy()
    p = np.full(len(t), np.nan)
    for Y in range(2019, 2026):
        tr, te = year < Y, (year == Y) & (dev if dev is not None else True)
        if te.any():
            p[te] = LGBMClassifier(**PARAMS, random_state=seed or None).fit(XX[tr], y[tr]).predict_proba(XX[te])[:, 1]
    return p


def stats(d):
    out = {}
    for per, m in (("OOS", d.entry_time < pd.Timestamp("2023-01-01", tz="UTC")),
                   ("VALID", (d.entry_time >= pd.Timestamp("2023-01-01", tz="UTC")) & (d.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))),
                   ("2026", d.entry_time >= pd.Timestamp(config.LOCKBOX_START))):
        g = d[m]
        eq = np.cumsum(g.pnl.to_numpy())
        out[f"{per} trades"], out[f"{per} total R"] = len(g), g.pnl.sum()
        out[f"{per} R/risk"] = g.pnl.sum() / max(g.w.sum(), 1e-9)
        out[f"{per} maxDD"] = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(eq) else 0.0
    return out


md = [__doc__.replace("\n", "  \n")]
if not FINAL:
    p0 = wf(X, 0)
    oos = (t.period == "OOS 2019-22").to_numpy()
    ref = np.sort(p0[oos & np.isfinite(p0)])
    pct = 100 * (1 - np.searchsorted(ref, p0, side="right") / len(ref))
    per = np.where(oos, "OOS", np.where(t.entry_time.dt.year.between(2023, 2025), "VALID", ""))
    t["per"], t["pick"] = per, pct <= 5
    t["same_bar_kind"] = np.select([t.n_bar == 1, t.n_close >= 2], ["alone", "same price"], "same bar, other price")

    def tab(by, df):
        g = df[df.per != ""].groupby([by, "per"]).r.agg(["size", "mean"]).unstack("per")
        return g.round(3).to_markdown()

    md += ["## PART 1 — description (net R per row)\n"]
    for col, f in (("n_bar", lambda s: s.clip(upper=4)), ("same_bar_kind", None), ("cluster", lambda s: s.clip(upper=3))):
        d = t.assign(**{col: f(t[col]) if f else t[col]})
        md += [f"### by {col} — ALL breaks\n", tab(col, d), f"\n### by {col} — v1.2 picks (top 5%)\n", tab(col, d[d.pick]), ""]
    d = t[t.per != ""].copy()
    d["bar size quintile"] = pd.qcut(d.bar_atr.rank(method="first"), 5, labels=["Q1 small", "Q2", "Q3", "Q4", "Q5 big"])
    d["stack"] = np.where(d.n_bar > 1, "n_bar>1", "alone")
    for lab, dd in (("ALL breaks", d), ("v1.2 picks", d[d.pick])):
        g = dd.groupby(["bar size quintile", "stack"], observed=True).r.agg(["size", "mean"]).unstack("stack")
        md += [f"### confluence inside bar-size quintiles — {lab} (OOS+VALID)\n", g.round(3).to_markdown(), ""]
    # PART 2
    rows = []
    for name, XX in (("BASE", X), ("BASE+confluence", Xc)):
        for s in range(3):
            p = p0 if (name == "BASE" and s == 0) else wf(XX, s)
            ref = p[oos & np.isfinite(p)]
            rows.append({"config": name, "seed": s, **stats(apply_v12(t, p, ref, bars, COST))})
            print(rows[-1], flush=True)
    R = pd.DataFrame(rows)
    Mn = R.groupby("config").mean(numeric_only=True).drop(columns="seed")
    b, c = Mn.loc["BASE"], Mn.loc["BASE+confluence"]
    ok = all(c[f"{q} total R"] >= 1.10 * b[f"{q} total R"] and c[f"{q} R/risk"] >= b[f"{q} R/risk"] - 0.02
             and c[f"{q} maxDD"] >= 1.20 * b[f"{q} maxDD"] for q in ("OOS", "VALID"))
    md += ["## PART 2 — confluence features in the model (3 seeds)\n", R.round(3).to_markdown(index=False),
           "\n### 3-seed means\n", Mn.round(3).to_markdown(), f"\n**{'PASS' if ok else 'FAIL'}**"]
    (config.REPORTS / "confluence.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[1:]))
else:
    dev = (t.entry_time < pd.Timestamp(config.LOCKBOX_START)).to_numpy()
    rows = []
    for name, XX in (("BASE", X), ("BASE+confluence", Xc)):
        p_wf = wf(XX, 0, dev)
        ref = p_wf[np.isfinite(p_wf)]
        p = np.full(len(t), np.nan)
        p[~dev] = LGBMClassifier(**PARAMS).fit(XX[dev], (t.r[dev] > 0).astype(int)).predict_proba(XX[~dev])[:, 1]
        rows.append({"config": name, **stats(apply_v12(t[~dev].reset_index(drop=True), p[~dev], ref, bars, COST))})
    R = pd.DataFrame(rows)
    (config.REPORTS / "confluence_2026.md").write_text(R.round(3).to_markdown(index=False), encoding="utf-8")
    print(R.round(3).to_string())
