"""INTRA-F Phase B2 (docs/INTRA_F.md): open-position caps on the SEPARATE book. Rebuilds the SEPARATE book exactly as
scripts/intra_f_b.py (same code path) and saves it. One run. Writes reports/intra_f_caps.md."""
import numpy as np
import pandas as pd

from tsr import config

src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("POOL5, feats5 = rows(FIVE")[0]
exec(src)                                               # defines R, rows(), score(), select(), one_side(), SEP, WIN ...
SEP.to_parquet(config.DATA / "processed" / "intra_f_sep_book.parquet")


def capped(B, cap):
    if cap is None:
        return B
    B = B.sort_values(["entry_idx", "score"], ascending=[True, False])
    keep, open_exits = [], []
    for k, e, x in zip(B.index, B.entry_idx.to_numpy(), B.exit_idx.to_numpy()):
        open_exits = [z for z in open_exits if z >= e]
        if len(open_exits) < cap:
            keep.append(k); open_exits.append(x)
    return B.loc[keep]


rows_ = []
for cap in (None, 20, 10, 5, 3):
    Bc = capped(SEP, cap)
    for wn, months in WIN.items():
        g = Bc[Bc.m.isin(months)]
        days = sorted(R[R.m.isin(months)].d.unique())
        day = g.groupby("d").r.sum().reindex(days, fill_value=0.0); eq = day.cumsum(); mdd = (eq - eq.cummax()).min()
        n = len(g)
        rows_.append({"cap": "none" if cap is None else cap, "window": wn, "trades/day": n / len(days), "R": g.r.mean(),
                      "t": g.r.mean() / (g.r.std() / np.sqrt(n)), "totR": day.sum(), "worst day R": day.min(), "maxDD R": mdd,
                      "ret/DD": day.sum() / abs(mdd), "$ total (0.01 lot)": 15 * day.sum(), "$ maxDD": 15 * mdd,
                      "worst day % of $3k": 100 * 15 * day.min() / 3000, "maxDD % of $3k": 100 * 15 * mdd / 3000,
                      "maxDD % of $4k": 100 * 15 * mdd / 4000, "months": len(months)})
T = pd.DataFrame(rows_)
T["VIABLE"] = T.groupby("cap").apply(lambda g: bool(((g.R >= 0.10) & (g.t >= 2)).all())).reindex(T.cap).to_numpy()
md = ["# INTRA-F Phase B2 — open-position caps on the SEPARATE book ($15 stop, no target)\n",
      "Pre-registration: docs/INTRA_F.md (Phase B2). One run. % of account are additive (0.01 lot, $15 per R).\n",
      T.round(2).to_markdown(index=False)]
(config.REPORTS / "intra_f_caps.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print(T.round(2).to_string(index=False))
