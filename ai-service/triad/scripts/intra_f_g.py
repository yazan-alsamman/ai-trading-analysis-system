"""INTRA-F Phase G (docs/INTRA_F.md): daily / weekly closed-P&L loss stops on TOP-7-6. One run. Writes reports/intra_f_g.md."""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"
# 2025 TOP-7-6 book (same code path as Phase A3 EXT)
src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0]
src = (src.replace("intra_f_a2_rows.parquet", "intra_f_a3m_rows.parquet").replace("intra_f_a2_fam.parquet", "intra_f_a3m_fam.parquet")
       .replace('"COMPRESS", "PULLBACK"]', '"COMPRESS", "PULLBACK", "PREVBAR"]'))
ns = {}
exec(src, ns)
allrows = []
for f in ns["FIVE"]:
    X, feats = ns["rows"]([f]); p = ns["score"](X, feats); allrows.append(X.assign(score=p))
    print(f, "scored", flush=True)
ALL = pd.concat(allrows, ignore_index=True)
U = ALL.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
T25 = ns["one_side"](ns["select"](U.drop(columns="score"), U.score.to_numpy(), 7))
T25 = T25[T25.m >= pd.Period("2025-04", "M")][["entry_idx", "exit_idx", "entry_time", "r"]]
T26 = pd.read_parquet(P / "intra_f_e2_books.parquet")
T26 = T26[T26.book == "TOP-7"][["entry_idx", "exit_idx", "entry_time", "r"]]


def tday(ts):
    ny = pd.DatetimeIndex(ts).tz_convert("America/New_York")
    return (ny - pd.Timedelta(hours=18)).tz_localize(None).normalize() + pd.Timedelta(days=1)


def apply(B, kind, X):
    B = B.sort_values("entry_idx").reset_index(drop=True)
    if kind is None:
        return B
    d = tday(B.entry_time)
    key = d if kind == "DAILY" else d.to_period("W-FRI").start_time
    key = np.asarray(key)
    keep = np.zeros(len(B), bool)
    taken_exit, taken_r, taken_key = [], [], []
    for k in range(len(B)):
        e = B.entry_idx.iat[k]
        closed = sum(r for x, r, kk in zip(taken_exit, taken_r, taken_key) if kk == key[k] and x < e)
        if closed > -X:
            keep[k] = True
            taken_exit.append(B.exit_idx.iat[k]); taken_r.append(B.r.iat[k]); taken_key.append(key[k])
            if len(taken_key) > 400:                       # only the current period matters
                cut = [j for j, kk in enumerate(taken_key) if kk == key[k]]
                taken_exit = [taken_exit[j] for j in cut]; taken_r = [taken_r[j] for j in cut]; taken_key = [taken_key[j] for j in cut]
    return B[keep]


def stats(B):
    d = tday(B.entry_time)
    day = B.r.groupby(np.asarray(d)).sum(); eq = day.sort_index().cumsum(); mdd = (eq - eq.cummax()).min()
    wk = B.r.groupby(np.asarray(d.to_period("W-FRI").start_time)).sum()
    s = (B.sort_values("entry_idx").r.to_numpy() <= 0).astype(int)
    run = mx = 0
    for v in s:
        run = run + 1 if v else 0; mx = max(mx, run)
    return {"trades": len(B), "totR": B.r.sum(), "R": B.r.mean(), "maxDD R": mdd, "ret/DD": B.r.sum() / abs(mdd),
            "worst week R": wk.min(), "longest losing streak": mx, "$ maxDD (0.01)": 15 * mdd}


rows = []
for per, B in (("2025-04→12", T25), ("2026 (info)", T26)):
    for kind, X in [(None, 0)] + [("DAILY", x) for x in (3, 5, 8)] + [("WEEKLY", x) for x in (8, 12, 20)]:
        rows.append({"period": per, "rule": "none" if kind is None else f"{kind} −{X}R", **stats(apply(B, kind, X))})
T = pd.DataFrame(rows)
base = T[T.rule == "none"].set_index("period")
acc = []
for rule, g in T[T.rule != "none"].groupby("rule", sort=False):
    g = g.set_index("period")
    ok = all(g.loc[p, "totR"] >= 0.9 * base.loc[p, "totR"] and g.loc[p, "maxDD R"] > base.loc[p, "maxDD R"] for p in base.index)
    acc.append({"rule": rule, "ACCEPTABLE": ok,
                **{f"profit kept {p}": f"{g.loc[p, 'totR'] / base.loc[p, 'totR']:.0%}" for p in base.index},
                **{f"DD change {p}": f"{g.loc[p, 'maxDD R'] / base.loc[p, 'maxDD R'] - 1:+.0%}" for p in base.index}})
A = pd.DataFrame(acc)
md = ["# INTRA-F Phase G — daily / weekly loss stops on TOP-7-6 ($15, no target)\n", "Pre-registration: docs/INTRA_F.md (Phase G). One run.\n",
      T.round(3).to_markdown(index=False), "\n## Verdict per rule\n", A.to_markdown(index=False)]
(config.REPORTS / "intra_f_g.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
