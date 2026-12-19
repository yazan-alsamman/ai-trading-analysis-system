"""ONE look at Nasdaq 2026 for the confluence finding (user 2026-11-26). Fixed before running.

Protocol = the NQ v1.1 lockbox test: BASE levels, model trained on ALL dev events (< 2026-01-10), threshold = 98th percentile of the
walk-forward scores 2019–2025, entries from 2026-01-10 to the end of the data, SL 1 × H1 ATR, TP 3R, news / 16:55 exits, ≤ 3
positions, 1R. Seeds 0 (= v1.1 default), 1, 2 reported; the verdict uses their mean.
Split of the picks: n_bar = levels broken in the same bar and direction (1 vs ≥ 2).
HYPOTHESIS (from 2020–25: ≥2 levels +0.49 / +0.80R vs 1 level +0.10 / +0.05R):
  CONF-ONLY book (trade only picks with ≥ 2 levels) has avg R > 0 AND above the 1-level picks' avg R. Expect only ~5–10 trades:
  a sign, not a proof.
"""
import sys

sys.argv = [sys.argv[0], "--final"]
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

import nq_research as N
from tsr import config
from tsr.pipeline import PARAMS

CUT = pd.Timestamp(config.LOCKBOX_START)
t, X = N.pool("BASE")
dev = (t.entry_time < CUT).to_numpy()
td, Xd = t[dev].reset_index(drop=True), X[dev].reset_index(drop=True)
key = pd.Series(list(zip(t.sig_i, t.side)))
t["n_bar"] = key.map(key.value_counts()).to_numpy()
L = t[~dev].reset_index(drop=True)
rows = []
for seed in range(3):
    p_wf = N.wf(td, Xd, seed)
    ref = p_wf[(td.entry_time < pd.Timestamp("2026-01-01", tz="UTC")).to_numpy() & np.isfinite(p_wf)]
    thr = np.quantile(ref, 0.98)
    mdl = LGBMClassifier(**PARAMS, random_state=seed or None).fit(Xd, (td.r > 0).astype(int))
    p = mdl.predict_proba(X[~dev].reset_index(drop=True))[:, 1]
    LL = L.assign(p_raw=p)
    pick = p >= thr
    for name, sel in (("ALL picks (= v1.1)", pick), ("CONF-ONLY (≥2 levels)", pick & (LL.n_bar >= 2).to_numpy()),
                      ("1-level picks only", pick & (LL.n_bar == 1).to_numpy())):
        s = LL[sel].reset_index(drop=True)
        if len(s) == 0:
            rows.append({"seed": seed, "book": name, "trades": 0})
            continue
        o = s[["ts", "side", "entry_type", "sig_i", "p_raw", "force_exit_ts"]].copy()
        o["sl_dist"] = N.atr[s.sig_i.to_numpy()]
        o["tp_r"] = 3.0
        tt = N.simulate(N.nq, o, N.COST)
        tt = tt[tt.filled].assign(period="2026")
        d = N.run_portfolio(tt, N.nq, N.COST, 3, "any")
        eq = d.r.cumsum().to_numpy()
        rows.append({"seed": seed, "book": name, "trades": len(d), "win": (d.r > 0).mean(), "avg R": d.r.mean(),
                     "total R": d.r.sum(), "maxDD": (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min(),
                     "TP hits": int((d.reason == "tp").sum())})
R = pd.DataFrame(rows)
M = R.groupby("book", sort=False).mean(numeric_only=True).drop(columns="seed")
conf, one = M.loc["CONF-ONLY (≥2 levels)", "avg R"], M.loc["1-level picks only", "avg R"]
ok = conf > 0 and conf > one
md = [__doc__.replace("\n", "  \n"), "## 2026, 3-seed mean\n", M.round(3).to_markdown(), "\n## per seed\n",
      R.round(3).to_markdown(index=False), f"\n**{'PASS' if ok else 'FAIL'}** — CONF-ONLY {conf:+.3f}R vs 1-level {one:+.3f}R"]
(config.REPORTS / "nq_confluence_2026.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
