"""PICK-QUALITY (user question 2026-12-02): rank every TRIAD candidate by its realised R and ask whether the models'
picks are really the better ones. Descriptive only; nothing in the live stack changes.

Per brain: pool = every candidate with a walk-forward (out-of-sample) score and its own realised net R
(TREND: INTRA-5 C+D, TP2 R; SWARM: INTRA-F-6 arm F, F15 R; LEVELS: v1.2 breaks, no-TP R, 2019-25 only - 2026 is lockbox).
Picks = the live threshold rule (before position caps). Each candidate's R is its stand-alone outcome.
Measures (per year):
  rho        Spearman(score, R) over all candidates; rho_day = mean within-day Spearman (day effect removed)
  R pick / R all / R random / R oracle   random = same number of picks per day drawn at random from that day's
             candidates (200 draws); oracle = the same number of best-R candidates of that day (hindsight)
  capture    (pick - random) / (oracle - random): share of the hindsight gap the model closes
  top25/bot25  share of picks that landed in their day's best / worst quarter by realised R (chance = 25%)
  pctl       mean within-day percentile of the picks' realised R (chance = 50)
Writes reports/triad_pick_quality.md.
"""
import sys

import numpy as np
import pandas as pd

from tsr import config, intra5, intraf

P = config.DATA / "processed"
RNG = np.random.default_rng(7)


def monthly_thr(R, thr_fn):
    months = pd.period_range(R.m.min(), R.m.max(), freq="M"); tdays = R.groupby("m").d.nunique()
    thr = np.full(len(R), np.inf)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy()
        if prev.sum():
            thr[(R.m == M).to_numpy()] = thr_fn(R.p.to_numpy()[prev], int(tdays.reindex(months[k - 3:k]).fillna(0).sum()))
    return thr


def add_time(R):
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    R["year"] = pd.DatetimeIndex(R.d).year
    return R


def trend():
    R = pd.read_parquet(P / "intra5_rows.parquet", columns=["entry_idx", "entry_time"])
    R["p"] = np.load(P / "intra5_scores_regens.npy"); R["r"] = np.load(P / "intra5_dev_tp2_r.npy")
    R = add_time(R[np.isfinite(R.p)].reset_index(drop=True))
    R["pick"] = R.p.to_numpy() >= monthly_thr(R, intra5.threshold)
    first = R.loc[R.pick, "m"].min()
    R = R[R.m >= first].reset_index(drop=True)
    # live book takes one side per entry minute (best score)
    k = R[R.pick].sort_values(["entry_idx", "p"], ascending=[True, False]).drop_duplicates("entry_idx").index
    R["pick"] = R.index.isin(k)
    return R


def swarm():
    U = pd.read_parquet(P / "intra_fx_step3_pool.parquet")
    R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["i", "side", "entry_time"])
    R0["r"] = pd.read_parquet(P / "intra_f_stop_labels.parquet", columns=["r_F15"]).r_F15.to_numpy()
    R = U.merge(R0, on=["i", "side"], how="left", validate="one_to_one").rename(columns={"score": "p"})
    R = add_time(R[np.isfinite(R.p)].reset_index(drop=True))
    R["pick"] = R.p.to_numpy() >= monthly_thr(R, intraf.threshold)
    R = R[R.m >= R.loc[R.pick, "m"].min()].reset_index(drop=True)
    k = R[R.pick].sort_values(["i", "p"], ascending=[True, False]).drop_duplicates("i").index
    R["pick"] = R.index.isin(k)
    return R


def levels():
    from tsr import calendar as cal_mod
    from tsr.costs import GOLD_FXPRO_RAW as COST
    from tsr.data import load_bars
    from tsr.pipeline import build_trades, walk_forward
    bars = load_bars("XAUUSD")
    t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
    p, _ = walk_forward(t, X)
    ref = np.sort(p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)])
    R = t[["entry_time", "entry_idx", "side", "r"]].assign(p=p)
    R = add_time(R[np.isfinite(R.p)].reset_index(drop=True))
    pct = 100 * (1 - np.searchsorted(ref, R.p.to_numpy(), side="right") / len(ref))
    R["pick"] = pct <= 5.0
    return R


def spearman_day(g):
    if len(g) < 3 or g.r.nunique() < 2:
        return np.nan
    return g.p.rank().corr(g.r.rank())


def analyse(R, name):
    R = R.copy()
    R["pr"] = R.groupby("d").r.rank(pct=True)            # within-day realised percentile (1 = best)
    rows = []
    for per, G in list(R.groupby("year")) + [("ALL", R)]:
        days = G.groupby("d")
        pk = G[G.pick]
        if len(pk) < 5:
            continue
        n_by_day = pk.groupby("d").size()
        # oracle and random: same picks per day, from the same day's candidates
        orc, rnd = [], np.zeros(200)
        for d, n in n_by_day.items():
            r = days.get_group(d).r.to_numpy()
            n = min(n, len(r))
            orc.append(np.sort(r)[-n:].sum())
            rnd += np.array([RNG.choice(r, n, replace=False).sum() for _ in range(200)])
        npk = n_by_day.sum()
        R_pick, R_orc, R_rnd = pk.r.mean(), sum(orc) / npk, rnd.mean() / npk
        rows.append({"brain": name, "year": per, "cand/day": len(G) / G.d.nunique(), "picks/day": len(pk) / G.d.nunique(),
                     "rho": G.p.rank().corr(G.r.rank()), "rho_day": days.apply(spearman_day).mean(),
                     "R all": G.r.mean(), "R random": R_rnd, "R pick": R_pick,
                     "rand p95": np.quantile(rnd / npk, 0.95), "R oracle": R_orc,
                     "capture": (R_pick - R_rnd) / (R_orc - R_rnd),
                     "top25": (pk.pr > 0.75).mean(), "bot25": (pk.pr <= 0.25).mean(), "pctl": 100 * pk.pr.mean(),
                     "win pick": (pk.r > 0).mean(), "win all": (G.r > 0).mean()})
    # decile table on ALL (score percentile within its calendar month, to remove model drift)
    R["sdec"] = (R.groupby("m").p.rank(pct=True) * 10).clip(upper=9.999).astype(int) + 1
    dec = R.groupby("sdec").agg(n=("r", "size"), R=("r", "mean"), win=("r", lambda x: (x > 0).mean()),
                                pctl_in_day=("pr", lambda x: 100 * x.mean()))
    # where do the realised-best candidates come from?  top 10% by R in each day: share picked vs pick rate
    top10 = R[R.pr > 0.9]
    recall = {"brain": name, "pick rate (all)": R.pick.mean(), "picked among day's top 10% by R": top10.pick.mean(),
              "picked among day's bottom 10%": R[R.pr <= 0.1].pick.mean()}
    return pd.DataFrame(rows), dec, recall


def main():
    which = sys.argv[1:] or ["TREND", "SWARM", "LEVELS"]
    fns = {"TREND": trend, "SWARM": swarm, "LEVELS": levels}
    out, decs, recs = [], {}, []
    for n in which:
        R = fns[n]()
        R.to_parquet(P / f"pick_quality_{n.lower()}.parquet")
        a, dec, rec = analyse(R, n)
        out.append(a); decs[n] = dec; recs.append(rec)
        pd.set_option("display.width", 260)
        print(a.round(3).to_string(index=False)); print(dec.round(3).to_string()); print(rec, flush=True)
    T = pd.concat(out)
    md = [__doc__, "## Picks vs random vs hindsight-best (same picks per day)", T.round(3).to_markdown(index=False),
          "## Recall of the realised-best candidates", pd.DataFrame(recs).round(3).to_markdown(index=False)]
    for n, dec in decs.items():
        md += [f"## {n}: realised R by score decile (10 = highest score, ranked within month)", dec.round(3).to_markdown()]
    (config.REPORTS / "triad_pick_quality.md").write_text("\n\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
