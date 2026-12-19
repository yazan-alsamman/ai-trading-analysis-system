"""INTRA-F Phase A3 (docs/INTRA_F.md): round-2 source tournament (7 new families) + the extension test. One run.
Writes reports/intra_f_a3.md."""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"
R2, F2 = pd.read_parquet(P / "intra_f_a2_rows.parquet"), pd.read_parquet(P / "intra_f_a2_fam.parquet")
R3, F3 = pd.read_parquet(P / "intra_f_a3_rows.parquet"), pd.read_parquet(P / "intra_f_a3_fam.parquet")
cols = [c for c in R2.columns if c in R3.columns]
pd.concat([R2[cols], R3[cols]]).drop_duplicates(["i", "side"]).reset_index(drop=True).to_parquet(P / "intra_f_a3m_rows.parquet")
pd.concat([F2, F3]).drop_duplicates(["i", "family", "trig"]).reset_index(drop=True).to_parquet(P / "intra_f_a3m_fam.parquet")
src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0]
src = src.replace("intra_f_a2_rows.parquet", "intra_f_a3m_rows.parquet").replace("intra_f_a2_fam.parquet", "intra_f_a3m_fam.parquet")
src = src.replace('FAM = FAM[FAM.family.isin(FIVE)]', '')
ns = {}
exec(src, ns)
FIVE = ns["FIVE"]; FAM = ns["FAM"]
NEW = ["PREVBAR", "HTFEXT", "SESSBRK", "REFPX", "SECOND-PUSH", "POSTNEWS", "MA-TURN"]
scored, picks = {}, {}


def fam_book(f):
    X, feats = ns["rows"]([f])
    if len(X) < 4000:
        return None, None
    p = ns["score"](X, feats)
    scored[f] = X.assign(score=p, fam=f)
    B = ns["select"](X, p, 5).assign(fam=f); picks[f] = B
    return X, B


rows = []
for f in NEW:
    X, B = fam_book(f)
    if B is None or len(B) == 0:
        rows.append({"family": f, "note": "too few rows / no picks"}); print(f, "skipped", flush=True); continue
    o, _ = ns["evaluate"](f, ns["one_side"](B), X)
    m, r = o[0], o[1]
    useful = (m["R"] > m["P-SIDE q95"]) and (m["R"] > m["P-PICK q95"]) and m["t"] >= 2 and m["max month share"] <= 0.5 \
        and m["skill (R − P-SIDE med)"] >= 0.05 and r["R"] > 0
    rows.append({"family": f, "cand/day": X[X.m.isin(ns["WIN"]["MAIN"])].i.nunique() / len(set(X[X.m.isin(ns["WIN"]["MAIN"])].d)),
                 "picks/day": m["picks/day"], "R": m["R"], "t": m["t"], "P-SIDE q95": m["P-SIDE q95"], "P-PICK q95": m["P-PICK q95"],
                 "skill": m["skill (R − P-SIDE med)"], "max month share": m["max month share"], "worst month R": m["worst month R"],
                 "ROBUST R": r["R"], "corr INTRA-5": m["corr INTRA-5"], "USEFUL": useful})
    print(f, "done", flush=True)
T = pd.DataFrame(rows)
useful = T[T.get("USEFUL", False) == True].family.tolist() if "USEFUL" in T else []  # noqa: E712
md = ["# INTRA-F Phase A3 — candidate-source tournament, round 2 ($15 stop, no target)\n",
      "Pre-registration: docs/INTRA_F.md (Phase A3). One run. MAIN = 2025-07 → 12, ROBUST = 2025-04 → 06.\n",
      T.round(3).to_markdown(index=False), f"\nUSEFUL new families: {useful or 'none'}"]

# extension test
if useful:
    for f in FIVE:
        fam_book(f)
    def books(fams):
        sep = ns["one_side"](pd.concat([picks[f] for f in fams], ignore_index=True))
        ALL = pd.concat([scored[f] for f in fams], ignore_index=True)
        U = ALL.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
        top = ns["one_side"](ns["select"](U.drop(columns="score"), U.score.to_numpy(), 7))
        pool = ALL.drop_duplicates(["i", "side"])
        return sep, top, pool
    out = []
    res = {}
    for tag, fams in (("BASE (5)", FIVE), ("EXT (5 + new)", FIVE + useful)):
        sep, top, pool = books(fams)
        for bk, B in (("SEPARATE", sep), ("TOP-7", top)):
            o, _ = ns["evaluate"](f"{bk} {tag}", B, pool)
            out += o; res[(bk, tag)] = {x["window"]: x for x in o}
    E = pd.DataFrame(out)
    dec = []
    for bk in ("SEPARATE", "TOP-7"):
        b, e = res[(bk, "BASE (5)")], res[(bk, "EXT (5 + new)")]
        ok = (e["MAIN"]["totR"] >= b["MAIN"]["totR"] and e["MAIN"]["R"] >= b["MAIN"]["R"] - 0.01 and e["MAIN"]["skill (R − P-SIDE med)"] >= 0.05
              and e["MAIN"]["max month share"] <= 0.5 and e["ROBUST"]["R"] >= b["ROBUST"]["R"] - 0.02)
        dec.append({"book": bk, "extension adopted": ok})
    md += ["\n## Extension test\n", E.drop(columns=["corr INTRA-5"]).round(3).to_markdown(index=False), "\n", pd.DataFrame(dec).to_markdown(index=False)]
(config.REPORTS / "intra_f_a3.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
