"""PORTFOLIO-2 (docs/PORTFOLIO2.md): dedup / exposure cap, score sizing and monthly ERC on v1.2 + INTRA-5 C+D TP2 + INTRA-F F15.
One run. Writes reports/portfolio2.md."""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"
END = pd.Timestamp("2026-11-05").date()
H = {"H1 2025-04→12": (pd.Timestamp("2025-04-01").date(), pd.Timestamp("2025-12-31").date()),
     "H2 2026-01→11-05": (pd.Timestamp("2026-01-01").date(), END)}
BASE_W = {"V12": 1.0, "I5": 0.5, "IF": 0.25}

V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").rename(columns={"exit_idx_tp2": "exit_idx", "r_tp2": "r", "s": "score"})
IF = pd.read_parquet(P / "intra_f_stop_books.parquet"); IF = IF[IF.variant == "F15"]
T = pd.concat([I5.assign(book="I5")[["book", "entry_idx", "exit_idx", "side", "r", "score", "d", "m"]],
               IF.assign(book="IF")[["book", "entry_idx", "exit_idx", "side", "r", "score", "d", "m"]]], ignore_index=True)
T = T[T.d >= pd.Timestamp("2024-10-01").date()].sort_values(["entry_idx", "book"], kind="stable").reset_index(drop=True)
T["w"] = T.book.map(BASE_W)
rows = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["entry_time"])
alld = set(rows.entry_time.dt.tz_convert("America/New_York").dt.date) | set(V12.index) | set(T.d)
DATES = sorted(d for d in alld if pd.Timestamp("2024-10-01").date() <= d <= END)
EVAL = [d for d in DATES if d >= pd.Timestamp("2025-04-01").date()]


# ---------- levers on trade weights ----------
def dedup(T, mode):
    e, x, s, b = T.entry_idx.to_numpy(), T.exit_idx.to_numpy(), T.side.to_numpy(), T.book.to_numpy()
    w = T.w.to_numpy().copy(); touched = np.zeros(len(T), bool)
    for j in range(len(T)):
        lo = np.searchsorted(e, e[j] - 30, "left")
        k = np.arange(lo, j)
        k = k[(b[k] != b[j]) & (s[k] == s[j]) & (x[k] > e[j]) & (w[k] > 0)]
        if len(k):
            touched[j] = True
            w[j] = w[j] * 0.5 if mode == "half" else 0.0
    return w, touched.mean()


def cap(T, X):
    e, x, s = T.entry_idx.to_numpy(), T.exit_idx.to_numpy(), T.side.to_numpy()
    w = T.w.to_numpy().copy(); skipped = np.zeros(len(T), bool)
    for j in range(len(T)):
        k = np.arange(0, j); k = k[(x[k] > e[j]) & (s[k] == s[j]) & (w[k] > 0)]
        if w[k].sum() + w[j] > X + 1e-9:
            w[j] = 0.0; skipped[j] = True
    return w, skipped.mean()


def score_mult(T, books):
    mult = np.ones(len(T))
    for bk in books:
        g = T[T.book == bk]
        for M in sorted(g.m.unique()):
            prev = g[g.m.isin([M - 3, M - 2, M - 1])].score.to_numpy()
            cur = (T.book == bk).to_numpy() & (T.m == M).to_numpy()
            if len(prev) < 30:
                continue
            med = np.median(prev)
            if not np.isfinite(med) or med <= 0:
                continue
            norm = np.mean(np.clip(prev / med, 0.5, 2.0))
            mult[cur] = np.clip(T.score.to_numpy()[cur] / med, 0.5, 2.0) / norm
    return mult


# ---------- daily book series ----------
def book_daily(T, w):
    out = {}
    for bk in ("I5", "IF"):
        m = (T.book == bk).to_numpy()
        out[bk] = pd.Series(T.r.to_numpy()[m] * w[m], index=T.d.to_numpy()[m]).groupby(level=0).sum().reindex(DATES, fill_value=0.0)
    out["V12"] = V12.reindex(DATES, fill_value=0.0)
    return pd.DataFrame(out)


def erc(Dn):
    """Dn: daily R per book at 1 unit. Returns daily portfolio with monthly ERC weights (BASE ex-ante std)."""
    bw = pd.Series(BASE_W)
    per = pd.Series([pd.Period(d, "M") for d in Dn.index], index=Dn.index)
    port = pd.Series(0.0, index=Dn.index); W = {}
    for M in sorted(per.unique()):
        cur = (per == M).to_numpy()
        past = Dn[(per < M).to_numpy()]
        IFstart = T[T.book == "IF"].d.min()
        hist = past.iloc[-63:]
        sd = hist.std()
        if "IF" in sd and (hist.index < IFstart).any():
            sd["IF"] = hist.loc[hist.index >= IFstart, "IF"].std() if (hist.index >= IFstart).sum() >= 20 else 0.0
        w = bw.copy()
        ok = sd > 0
        if ok.sum() >= 2:
            raw = pd.Series(0.0, index=bw.index); raw[ok] = 1 / sd[ok]
            cov = hist.cov()
            def exa(v):
                return float(np.sqrt(v @ cov.to_numpy() @ v))
            fixed = bw.where(~ok, 0.0)
            # scale only the ERC part so the ex-ante std of the whole equals BASE's
            target = exa(bw[cov.columns].to_numpy())
            lo, hi = 0.0, 1e6
            for _ in range(80):
                c = (lo + hi) / 2
                v = (fixed + c * raw)[cov.columns].to_numpy()
                lo, hi = (c, hi) if exa(v) < target else (lo, c)
            w = fixed + c * raw
        W[str(M)] = w.round(3).to_dict()
        port[cur] = (Dn[cur] * w[Dn.columns]).sum(axis=1)
    return port, W


def stats(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return {"totR": x.sum(), "Sharpe": x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan, "maxDD": mdd,
            "ret/DD": x.sum() / abs(mdd) if mdd < 0 else np.nan, "worst day": x.min()}


def portfolio(w=None, mult=None, use_erc=False):
    w = T.w.to_numpy() if w is None else w
    w = w * (1 if mult is None else mult)
    Dd = book_daily(T, w)
    if use_erc:
        Dn = book_daily(T, (w > 0).astype(float) * (1 if mult is None else mult))
        p, W = erc(Dn)
        return p, W
    return Dd.sum(axis=1), None


variants, info = {}, {}
variants["BASE"], _ = portfolio()
for nm, mode in (("L1a DEDUP-HALF", "half"), ("L1b DEDUP-SKIP", "skip")):
    w, sh = dedup(T, mode); variants[nm], _ = portfolio(w); info[nm] = f"{sh:.1%} of INTRA trades touched"
for nm, X in (("L1c CAP-3", 3.0), ("L1d CAP-5", 5.0)):
    w, sh = cap(T, X); variants[nm], _ = portfolio(w); info[nm] = f"{sh:.1%} of INTRA trades skipped"
for nm, bks in (("L2a SCORE-I5", ["I5"]), ("L2b SCORE-IF", ["IF"]), ("L2c SCORE-BOTH", ["I5", "IF"])):
    variants[nm], _ = portfolio(mult=score_mult(T, bks))
variants["L3 ERC"], WERC = portfolio(use_erc=True)

res = []
for nm, x in variants.items():
    for hn, (a, b) in H.items():
        z = x[[(a <= d <= b) for d in x.index]]
        res.append({"variant": nm, "window": hn, **stats(z)})
R = pd.DataFrame(res)
base = R[R.variant == "BASE"].set_index("window")


def passes(nm):
    g = R[R.variant == nm].set_index("window")
    return bool(all(g.loc[h, "Sharpe"] > base.loc[h, "Sharpe"] and g.loc[h, "ret/DD"] > base.loc[h, "ret/DD"] for h in H))


PASS = {nm: passes(nm) for nm in variants if nm != "BASE"}
sh_sum = R.groupby("variant").Sharpe.sum()
pick = lambda pre: max([n for n in PASS if n.startswith(pre) and PASS[n]], key=lambda n: sh_sum[n], default=None)  # noqa: E731
l1, l2, l3 = pick("L1"), pick("L2"), ("L3 ERC" if PASS["L3 ERC"] else None)
combo_desc = [n for n in (l1, l2, l3) if n]
if len(combo_desc) >= 2:
    w = None
    if l1:
        w = dedup(T, "half" if "HALF" in l1 else "skip")[0] if "DEDUP" in l1 else cap(T, 3.0 if "3" in l1 else 5.0)[0]
    mult = score_mult(T, {"L2a SCORE-I5": ["I5"], "L2b SCORE-IF": ["IF"], "L2c SCORE-BOTH": ["I5", "IF"]}[l2]) if l2 else None
    cx, _ = portfolio(w, mult, use_erc=bool(l3))
    for hn, (a, b) in H.items():
        z = cx[[(a <= d <= b) for d in cx.index]]
        res.append({"variant": "COMBO " + " + ".join(combo_desc), "window": hn, **stats(z)})
    R = pd.DataFrame(res)
    PASS["COMBO " + " + ".join(combo_desc)] = passes("COMBO " + " + ".join(combo_desc))
corr = book_daily(T, T.w.to_numpy()).loc[EVAL].corr().round(3)
md = ["# PORTFOLIO-2 — portfolio-level levers (v1.2 + INTRA-5 C+D TP2 + INTRA-F F15)\n",
      "Pre-registration: docs/PORTFOLIO2.md. One run. Windows seen before → selection, not a test. Units: v1.2 R.\n",
      R.round(3).to_markdown(index=False), "\n## Verdict per lever (Sharpe AND ret/DD > BASE in both windows)\n",
      "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" + (f" ({info[k]})" if k in info else "") for k, v in PASS.items()),
      "\n## Daily correlation of the books (2025-04 → 2026-11-05, BASE sizes)\n", corr.to_markdown(),
      "\n## ERC weights by month (v1.2-R units per book unit)\n", pd.DataFrame(WERC).T.to_markdown()]
(config.REPORTS / "portfolio2.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:5]))
print(corr)
