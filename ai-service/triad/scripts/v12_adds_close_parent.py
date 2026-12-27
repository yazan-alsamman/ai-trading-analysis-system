"""If an ADD is stopped out, also close its v1.2 parent at that price (user question 2026-11-27). Analysis on 2019–2025
(walk-forward v1.2 + the add variants of v12_adds.py, WIDE stop). Parent's new R = side × (add's stop fill − parent entry) − costs,
÷ parent risk, only if the parent was still open then. Shows: books, how many parents were cut, what they got vs what they would
have made (cut winners vs saved losers)."""
import io
import sys
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

sys.argv = [sys.argv[0]]
with redirect_stdout(io.StringIO()):
    import v12_adds as V
from tsr import config

P = V.P.copy()
comm = 2 * V.COST.commission_per_unit_side
rows, cut_rows = [], []
for N in (30, 15):
    ad = V.adds_for(N, "WIDE")
    stopped = ad[ad.reason == "sl"].sort_values("exit_idx").drop_duplicates("parent")       # first stopped add per parent
    newP = P.copy()
    m = stopped.exit_idx.to_numpy() < P.exit_idx.to_numpy()[stopped.parent.to_numpy()]
    st = stopped[m]
    k = st.parent.to_numpy()
    side = P.side.to_numpy()[k]
    r_new = (side * (st.exit_px.to_numpy() - P.entry_px.to_numpy()[k]) - comm) / P.risk.to_numpy()[k]
    newP.loc[k, "r"] = r_new
    newP.loc[k, "exit_idx"] = st.exit_idx.to_numpy()
    newP["pnl"] = newP.w * newP.r
    old = P.r.to_numpy()[k]
    yrs = P.entry_time.dt.year.to_numpy()[k]
    for pn, (a, b) in (("OOS", (2019, 2022)), ("VALID", (2023, 2025))):
        mm = (yrs >= a) & (yrs <= b)
        cut_rows.append({"N": N, "period": pn, "parents cut early": int(mm.sum()),
                         "their R if kept": old[mm].mean(), "their R when cut": r_new[mm].mean(),
                         "cut winners (would end > +1R)": int((old[mm] > 1).sum()), "saved losers (would end at −1R or worse)": int((old[mm] <= -0.99).sum())})
    for size in (0.5, 1.0):
        rows.append({"book": f"N{N} WIDE ×{size}: v1.2 + adds", **V.book_stats(P.pnl.to_numpy(), ad, size)})
        rows.append({"book": f"N{N} WIDE ×{size}: v1.2 + adds + CLOSE PARENT", **V.book_stats(newP.pnl.to_numpy(), ad, size)})
    rows.append({"book": f"N{N}: v1.2 with the close-parent rule, NO adds", **V.book_stats(newP.pnl.to_numpy(), ad.iloc[:0], 0.0)})
R = pd.DataFrame([{"book": "v1.2 alone", **V.book_stats(P.pnl.to_numpy(), ad.iloc[:0], 0.0)}] + rows).set_index("book")
C = pd.DataFrame(cut_rows)
md = [__doc__.replace("\n", "  \n"), "## Books (R; ret/DD = total ÷ max drawdown)\n", R.round(2).to_markdown(),
      "\n## The parents that the rule closes early\n", C.round(3).to_markdown(index=False)]
(config.REPORTS / "v12_adds_close_parent.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
