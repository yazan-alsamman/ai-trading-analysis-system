"""Confluence SIZING on v1.2 picks (2026-11-26, after confluence.py PART 2 failed). Fixed before running.
v1.2 already stacks one position per broken level (n_bar levels in the same bar → n_bar positions). Variants on top:
  CONF+   rows of a stacked pick (n_bar ≥ 2) at 1.5 × their v1.2 weight
  ALONE-  picks that break a single level (n_bar = 1) at 0.5 × their v1.2 weight
PASS (3-seed mean, both OOS 2019–22 and VALID 2023–25): total R ÷ |max DD| ≥ BASE × 1.10. 2 trials."""
import sys
sys.argv = [sys.argv[0]]
import numpy as np, pandas as pd
import confluence as C
from tsr import config
from tsr.pipeline import apply_v12
t = C.t
oos = (t.period == "OOS 2019-22").to_numpy()
nb = t.drop_duplicates(["entry_idx", "side"]).set_index(["entry_idx", "side"]).n_bar
rows = []
for s in range(3):
    p = C.wf(C.X, s)
    d = apply_v12(t, p, p[oos & np.isfinite(p)], C.bars, C.COST)
    d["n_bar"] = nb.reindex(pd.MultiIndex.from_frame(d[["entry_idx", "side"]])).to_numpy()
    for name, mult in (("BASE", np.ones(len(d))), ("CONF+", np.where(d.n_bar >= 2, 1.5, 1.0)), ("ALONE-", np.where(d.n_bar == 1, 0.5, 1.0))):
        dd = d.assign(pnl=d.pnl * mult, w=d.w * mult)
        st = C.stats(dd)
        st = {k: v for k, v in st.items() if not k.startswith("2026")}
        for q in ("OOS", "VALID"):
            st[f"{q} ret/DD"] = st[f"{q} total R"] / abs(st[f"{q} maxDD"])
        rows.append({"variant": name, "seed": s, **st})
R = pd.DataFrame(rows)
M = R.groupby("variant").mean(numeric_only=True).drop(columns="seed")
b = M.loc["BASE"]
ver = {v: all(M.loc[v, f"{q} ret/DD"] >= 1.10 * b[f"{q} ret/DD"] for q in ("OOS", "VALID")) for v in ("CONF+", "ALONE-")}
md = [__doc__.replace("\n", "  \n"), "## 3-seed means\n", M.round(3).to_markdown(), "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in ver.items())]
(config.REPORTS / "confluence_sizing.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
