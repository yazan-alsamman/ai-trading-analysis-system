"""TREND COMMITTEE (user idea 2026-12-02): shared decision instead of one model - the live model picks, an AVOID model
(oracle within-day percentile, ORC-PCT) can veto, a TAIL model (P(TP2 reached)) helps order. Research only; live untouched.

Models (all walk-forward monthly, trailing 12 months, 3 seeds, the live INTRA-5 features):
  LIVE  = stored C+D regression (intra5_scores_regens.npy)
  AVOID = ORC-PCT from scripts/triad_oracle_rank.py (label = within-day percentile of TP2 R)
  TAIL  = classifier, label TP2 R >= 1.5 (TP2 reached, 17.8% of rows)
All percentiles are CAUSAL: a score's percentile is taken against the previous 3 months' scores of that model.
Variants (cut c = AVOID percentile floor):
  DROP(c)  live book as is, then drop picks with AVOID pct < c            (fewer trades)
  REPL(c)  only candidates with AVOID pct >= c are eligible; live score + live 5/day threshold on eligible ones
  COMM(c)  eligible as REPL; score = mean(LIVE pct, TAIL pct); 5/day threshold
  c in {0.2, 0.33, 0.5, 0.66}.

REGISTERED RULE (written before running; caveat: a post-hoc look at DROP 0.2/0.33/0.5 on both windows was already seen,
reports in chat 2026-12-02):
  1. DESIGN 2017-04..2023-12: per variant family pick the c with the best daily Sharpe; then pick the ONE family whose
     chosen c has the best design Sharpe. Nothing else is chosen.
  2. TEST 2024-01..2026-11 for that single choice. PASS only if ALL hold:
     a. R/trade, daily Sharpe and maxDD all better than LIVE;
     b. R/trade better than LIVE in at least 2 of 2024 / 2025 / 2026;
     c. Sharpe above the 95th percentile of a placebo that removes/replaces the same share of live picks at random
        (200 draws; for DROP random drop, for REPL/COMM random eligibility with the same share).
Writes reports/trend_committee.md. Next step only if PASS: shadow flag in the live service (no trade change).
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

sys.path.insert(0, "scripts")
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
RNG = np.random.default_rng(11)
CUTS = (0.2, 0.33, 0.5, 0.66)
DESIGN = ("2017-04", "2023-12"); TEST = ("2024-01", "2026-11")

R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
R["pr"] = R.groupby("d").r2.rank(pct=True)
MONTHS = pd.period_range("2017-01", "2026-11", freq="M")
TDAYS = R.groupby("m").d.nunique()


def tail_scores():
    f = P / "trend_committee_TAIL.npy"
    if f.exists():
        return np.load(f)
    X = R[intra5.FEAT]; y = (R.r2.to_numpy() >= 1.5).astype(int); ps = []
    for seed in (0, 1, 2):
        p = np.full(len(R), np.nan); t0 = time.time()
        for M in MONTHS:
            tr = ((R.m >= M - 12) & (R.m < M)).to_numpy() & np.isfinite(R.r2.to_numpy()); te = (R.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            p[te] = LGBMClassifier(**PARAMS, random_state=seed).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        ps.append(p); print(f"TAIL seed {seed} {time.time() - t0:.0f}s", flush=True)
    s = np.nanmean(np.vstack(ps), axis=0); np.save(f, s); return s


def causal_pct(s):
    """Percentile of each score against the previous 3 months' scores of the same model (no look-ahead)."""
    out = np.full(len(s), np.nan); mm = R.m.to_numpy()
    for k, M in enumerate(MONTHS):
        if k < 3:
            continue
        ref = s[R.m.isin(MONTHS[k - 3:k]).to_numpy() & np.isfinite(s)]
        te = (mm == M) & np.isfinite(s)
        if len(ref):
            out[te] = np.searchsorted(np.sort(ref), s[te], side="right") / len(ref)
    return out


def book(p):
    thr = np.full(len(R), np.inf)
    for k, M in enumerate(MONTHS):
        if k < 3:
            continue
        prev = R.m.isin(MONTHS[k - 3:k]).to_numpy() & np.isfinite(p)
        if prev.sum():
            nd = int(TDAYS.reindex(MONTHS[k - 3:k]).fillna(0).sum())
            thr[(R.m == M).to_numpy()] = intra5.threshold(p[prev], nd)
    sel = np.isfinite(p) & (p >= thr) & (R.m >= pd.Period("2017-04", "M")).to_numpy()
    B = R[sel].assign(score=p[sel])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


ALLD = pd.Index(sorted(R[R.m >= pd.Period("2017-04", "M")].d.unique()))


def metrics(B, lo, hi):
    lo_, hi_ = pd.Period(lo, "M"), pd.Period(hi, "M")
    days = pd.Index([d for d in ALLD if lo_ <= pd.Period(d, "M") <= hi_])
    g = B[(B.m >= lo_) & (B.m <= hi_)]
    day = g.r2.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"picks/day": len(g) / len(days), "R/trade": g.r2.mean(), "t": g.r2.mean() / (g.r2.std() / np.sqrt(len(g))),
            "totR": g.r2.sum(), "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd),
            "in day bot25": (g.pr <= .25).mean(), "in day top25": (g.pr > .75).mean()}


def main():
    live = np.load(P / "intra5_scores_regens.npy")
    avoid = np.load(P / "oracle_rank_trend_ORC-PCT.npy")
    tail = tail_scores()
    a_pct, l_pct, t_pct = causal_pct(avoid), causal_pct(live), causal_pct(tail)
    LIVEB = book(live)
    comm = (l_pct + t_pct) / 2
    books = {("LIVE", 0): LIVEB}
    for c in CUTS:
        books[("DROP", c)] = LIVEB[a_pct[LIVEB.index] >= c]
        elig = a_pct >= c
        books[("REPL", c)] = book(np.where(elig, live, np.nan))
        books[("COMM", c)] = book(np.where(elig, comm, np.nan))
    rows = []
    for (fam, c), B in books.items():
        for w, (lo, hi) in (("DESIGN 2017-23", DESIGN), ("TEST 2024-26", TEST)):
            rows.append({"variant": fam, "cut": c, "window": w, **metrics(B, lo, hi)})
    T = pd.DataFrame(rows)
    D = T[T.window.str.startswith("DESIGN") & (T.variant != "LIVE")]
    best_c = D.loc[D.groupby("variant").Sharpe.idxmax()]
    pick = best_c.loc[best_c.Sharpe.idxmax()]
    fam, c = pick.variant, pick.cut
    B = books[(fam, c)]
    lt, vt = metrics(LIVEB, *TEST), metrics(B, *TEST)
    yrs = {}
    for y in (2024, 2025, 2026):
        yrs[y] = (metrics(B, f"{y}-01", f"{y}-12" if y < 2026 else "2026-11")["R/trade"],
                  metrics(LIVEB, f"{y}-01", f"{y}-12" if y < 2026 else "2026-11")["R/trade"])
    # placebo: same share removed / same eligibility share, at random
    share_keep = (a_pct[np.isfinite(a_pct)] >= c).mean() if fam != "DROP" else len(B) / len(LIVEB)
    plc = []
    for _ in range(200):
        if fam == "DROP":
            Pb = LIVEB[RNG.random(len(LIVEB)) < share_keep]
        else:
            el = RNG.random(len(R)) < share_keep
            Pb = book(np.where(el, live if fam == "REPL" else comm, np.nan))
        plc.append(metrics(Pb, *TEST)["Sharpe"])
    p95 = float(np.quantile(plc, 0.95))
    ca = vt["R/trade"] > lt["R/trade"] and vt["Sharpe"] > lt["Sharpe"] and vt["maxDD"] > lt["maxDD"]
    cb = sum(v > l for v, l in yrs.values()) >= 2
    cc = vt["Sharpe"] > p95
    verdict = "PASS" if (ca and cb and cc) else "FAIL"
    md = [__doc__, "## All variants (design and test shown; only the design decides)", T.round(3).to_markdown(index=False),
          "## Design choice", best_c[["variant", "cut", "Sharpe", "R/trade", "maxDD"]].round(3).to_markdown(index=False),
          f"Chosen: **{fam} c={c}**",
          "## Test 2024-26", pd.DataFrame({"LIVE": lt, f"{fam} {c}": vt}).round(3).to_markdown(),
          "Per year R/trade (variant, live): " + ", ".join(f"{y}: {v:+.3f} vs {l:+.3f}" for y, (v, l) in yrs.items()),
          f"Placebo Sharpe (200 random, same share kept {share_keep:.0%}): median {np.median(plc):.2f}, p95 {p95:.2f}",
          f"a (R, Sharpe, DD all better) {ca} | b (>= 2 of 3 years) {cb} | c (above placebo p95) {cc}",
          f"## VERDICT: {verdict}"]
    (config.REPORTS / "trend_committee.md").write_text("\n\n".join(md), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(T.round(3).to_string(index=False)); print("\n".join(md[4:]))


if __name__ == "__main__":
    main()
