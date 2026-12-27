"""FILTER-1 (research_v3/experiments/registered/FILTER-1.md): rule pre-filters before the TREND and SWARM models.
usage: python -u scripts/filter1.py [smoke]
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
import uni_book as UB  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.levels import htf_atr  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/FILTER-1_results.md"
SEEDS = (0, 1, 2)
SMOKE = len(sys.argv) > 1 and sys.argv[1] == "smoke"
GRID = {"R1": [("R1 a=3", 3.0), ("R1 a=4", 4.0), ("R1 a=5", 5.0)], "R2": [("R2", None)], "R3": [("R3", None)],
        "R4": [("R4 b=0.3", 0.3), ("R4 b=0.5", 0.5)]}
TREND_WIN = {"DEV 2019-23": ("2019-01", "2023-12"), "2024": ("2024-01", "2024-12"), "2025": ("2025-01", "2025-12"),
             "2026": ("2026-01", "2026-11")}
SWARM_WIN = {"2025-04..12": ("2025-04", "2025-12"), "2026": ("2026-01", "2026-11")}


def rule_mask(D, name, A):
    """D: frame with with_trigger / trend_h4 / ahead_1; A: H1 ATR in $."""
    m = np.ones(len(D), bool)
    for part in name.split(" + "):
        if part.startswith("R1"):
            m &= A >= float(part.split("=")[1])
        elif part == "R2":
            m &= D.with_trigger.to_numpy() == 1
        elif part == "R3":
            m &= np.nan_to_num(D.trend_h4.to_numpy(), nan=-1.0) > 0
        elif part.startswith("R4"):
            m &= D.ahead_1.to_numpy() >= float(part.split("=")[1])
    return m


def tday(t):
    return (t.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date


def book(U, p, per_day, start, tdays):
    """live selection: threshold = score quantile giving per_day picks/trading day over the previous 3 months (same pool)."""
    months = pd.period_range(U.m.min(), U.m.max(), freq="M")
    thr = np.full(len(U), np.inf)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = U.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        if prev.sum():
            nd = int(tdays.reindex(months[k - 3:k]).fillna(0).sum())
            thr[(U.m == M).to_numpy()] = np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0))
    sel = np.isfinite(p) & (p >= thr) & (U.m >= start).to_numpy()
    B = U[sel].assign(score=p[sel])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def window(U, B, lo, hi):
    lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
    days = pd.Index(sorted(U[(U.m >= lo) & (U.m <= hi)].d.unique()))
    g = B[(B.m >= lo) & (B.m <= hi)]
    return UB.metrics(g.r.groupby(g.d).sum().reindex(days, fill_value=0.0), g)


# ------------------------------------------------------------------ TREND
def trend_data():
    R = pd.read_parquet(P / "intra5_rows.parquet")
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = tday(R.entry_time)
    R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
    return R


def trend_scores(R, name):
    f = P / f"filter1_trend_{name.replace(' ', '').replace('=', '').replace('+', '_')}.npy"
    if f.exists() and not SMOKE:
        return np.load(f)
    mask = rule_mask(R, name, R.risk.to_numpy()) if name != "BASE" else np.ones(len(R), bool)
    X, y = R[intra5.FEAT], R.r.to_numpy()
    months = pd.period_range("2017-01", "2026-11", freq="M")
    if SMOKE:
        months = months[:3]
    ps = []
    for seed in SEEDS[:1] if SMOKE else SEEDS:
        p = np.full(len(R), np.nan); t0 = time.time()
        for M in months:
            tr = mask & ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = mask & (R.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            p[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], np.clip(y[tr], -1.2, 4.0)).predict(X[te])
        ps.append(p); print(f"TREND {name} seed {seed} {time.time() - t0:.0f}s kept {mask.mean():.1%}", flush=True)
    p = np.nanmean(np.vstack(ps), axis=0)
    if not SMOKE:
        np.save(f, p)
    return p


def trend_eval(R, p, mask=None):
    U = R[["entry_idx", "entry_time", "m", "d"]].assign(r=R.r2)
    tdays = U.groupby("m").d.nunique()
    q = p.copy()
    if mask is not None:
        q[~mask] = np.nan
    B = book(U, q, intra5.PER_DAY, pd.Period("2017-04", "M"), tdays)
    return {w: window(U, B, lo, hi) for w, (lo, hi) in TREND_WIN.items()}


# ------------------------------------------------------------------ SWARM (as scripts/triad_oracle_rank.py swarm())
def swarm_data():
    from factory_common import load
    SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
    BASEF = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
    GROUPS = ["lab", "strat", "levels", "six"]
    FEATS = BASEF + [f"{k}_{g}" for g in GROUPS for k in ("same", "opp")]
    R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet"); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
    assert (L2.i.to_numpy() == R0.i.to_numpy()).all()
    bars = load()["bars"]; idx = bars.index
    R0["A"] = htf_atr(bars, "1h", 24).to_numpy()[R0.i.to_numpy()]
    R0["r"] = L2.r_F15.to_numpy(); R0["exit_idx"] = L2.x_F15.to_numpy()
    keep = (R0.stop_atr >= 0.6).to_numpy() & ~L2.news_block.to_numpy() & np.isfinite(R0.r.to_numpy()) & (R0.entry_time < "2026-11-06")
    R0 = R0[keep].reset_index(drop=True)
    R0["exit_time"] = idx[np.clip(R0.exit_idx.to_numpy().astype(np.int64), 0, len(idx) - 1)]
    R0["m"] = R0.entry_time.dt.tz_convert(None).dt.to_period("M"); R0["d"] = tday(R0.entry_time)
    S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
    tab = open(config.REPORTS / "intra_fx_step1.md", encoding="utf-8").read()
    ok = [f for f in S.family.unique() if f"| {f} " in tab and "feed parity < 70%" not in tab.split(f"| {f} ")[1].split("\n")[0]]
    S = S[S.family.isin(ok)]
    sig_t = (R0.entry_time - pd.Timedelta(minutes=1)).dt.as_unit("ns").astype("int64").to_numpy() + 60_000_000_000
    for g in GROUPS:
        for sd in (1.0, -1.0):
            tt = np.sort(S[(S.group == g) & (S.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
            R0[f"_c{g}{int(sd)}"] = np.searchsorted(tt, sig_t, "right") - np.searchsorted(tt, sig_t - 30 * 60_000_000_000, "right")
    for g in GROUPS:
        R0[f"same_{g}"] = np.where(R0.side > 0, R0[f"_c{g}1"], R0[f"_c{g}-1"])
        R0[f"opp_{g}"] = np.where(R0.side > 0, R0[f"_c{g}-1"], R0[f"_c{g}1"])
    FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet"); FAM = FAM[FAM.family.isin(SIX)]
    return R0, FAM, SIX, FEATS


def swarm_pool(D, name):
    R0, FAM, SIX, FEATS = D
    f = P / f"filter1_swarm_{name.replace(' ', '').replace('=', '').replace('+', '_')}.parquet"
    if f.exists() and not SMOKE:
        return pd.read_parquet(f)
    SCORED = pd.period_range("2025-01", "2026-11", freq="M")
    if SMOKE:
        SCORED = SCORED[:2]
    parts = []
    for fam in SIX[:2] if SMOKE else SIX:
        g = FAM[FAM.family == fam].drop_duplicates("i", keep="first")
        X = R0.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        mask = rule_mask(X, name, X.A.to_numpy()) if name != "BASE" else np.ones(len(X), bool)
        ps = []
        for seed in SEEDS[:1] if SMOKE else SEEDS:
            q = np.full(len(X), np.nan)
            for M in SCORED:
                ms = M.start_time.tz_localize("UTC")
                tr = mask & ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = mask & (X.m == M).to_numpy()
                if te.sum() == 0 or tr.sum() < 2000:
                    continue
                q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, FEATS], np.clip(X.r.to_numpy()[tr], -1.2, 4.0)).predict(X.loc[te, FEATS])
            ps.append(q)
        parts.append(X[["i", "side", "entry_idx", "entry_time", "m", "d", "r"]].assign(score=np.nanmean(np.vstack(ps), axis=0)))
        print(f"SWARM {name} {fam} kept {mask.mean():.1%}", flush=True)
    A = pd.concat(parts, ignore_index=True).dropna(subset=["score"])
    A = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).sort_values(["i", "side"]).reset_index(drop=True)
    if not SMOKE:
        A.to_parquet(f)
    return A


def swarm_eval(D, pools):
    R0 = D[0]
    U = R0[["i", "side", "entry_idx", "entry_time", "m", "d", "r"]].drop_duplicates(["i", "side"]).sort_values(["i", "side"]).reset_index(drop=True)
    tdays = U.groupby("m").d.nunique()
    out = {}
    for nm, pl in pools.items():
        p = U[["i", "side"]].merge(pl[["i", "side", "score"]], on=["i", "side"], how="left").score.to_numpy()
        B = book(U, p, 7, pd.Period("2025-04", "M"), tdays)
        out[nm] = {w: window(U, B, lo, hi) for w, (lo, hi) in SWARM_WIN.items()}
    return out


def table(res):
    rows = []
    for nm, ws in res.items():
        for w, m in ws.items():
            rows.append({"variant": nm, "window": w, **m})
    return pd.DataFrame(rows)


def main():
    pd.set_option("display.width", 400); pd.set_option("display.max_columns", 40)
    R = trend_data()
    if SMOKE:
        p = trend_scores(R, "R2 + R4 b=0.3"); print("smoke trend ok, scored", np.isfinite(p).sum())
        D = swarm_data(); pl = swarm_pool(D, "R3"); print("smoke swarm ok", len(pl), pl.score.describe().round(3).to_dict())
        return
    live = np.load(P / "intra5_scores_regens.npy")
    res, sc = {}, {}
    sc["BASE"] = trend_scores(R, "BASE")
    ok = np.isfinite(sc["BASE"]) & np.isfinite(live)
    print("parity BASE vs stored live TREND scores: corr", round(np.corrcoef(sc["BASE"][ok], live[ok])[0, 1], 3), flush=True)
    res["BASE"] = trend_eval(R, sc["BASE"])
    res["LIVE stored"] = trend_eval(R, live)
    for rule, vals in GRID.items():
        for nm, _ in vals:
            sc[nm] = trend_scores(R, nm); res[nm] = trend_eval(R, sc[nm])
            res[f"SEL-ONLY {nm}"] = trend_eval(R, sc["BASE"], rule_mask(R, nm, R.risk.to_numpy()))
    dev = lambda nm: res[nm]["DEV 2019-23"]["Sharpe"]  # noqa: E731
    kept = []
    for rule, vals in GRID.items():
        best = max((nm for nm, _ in vals), key=dev)
        print(rule, "best", best, round(dev(best), 3), "BASE", round(dev("BASE"), 3), flush=True)
        if dev(best) > dev("BASE"):
            kept.append(best)
    combo = " + ".join(kept)
    print("COMBO:", combo or "(none)", flush=True)
    if len(kept) >= 2:
        sc[combo] = trend_scores(R, combo); res[combo] = trend_eval(R, sc[combo])
    T = table(res)

    # TREND verdict
    if kept:
        wins = sum(res[combo][y]["Sharpe"] > res["BASE"][y]["Sharpe"] for y in ("2024", "2025", "2026"))
        win_c = np.mean([res[combo][y]["win %"] for y in ("2024", "2025", "2026")])
        win_b = np.mean([res["BASE"][y]["win %"] for y in ("2024", "2025", "2026")])
        t_ok = wins >= 2 and win_c >= win_b
        tv = f"TREND COMBO `{combo}`: Sharpe beats BASE in {wins}/3 test years; mean win % {win_c:.1f} vs BASE {win_b:.1f} -> {'RECOMMENDED' if t_ok else 'FAIL'}"
    else:
        tv = "TREND: no rule beat BASE on DEV Sharpe -> FAIL (single rules shown for information)"
    print(tv, flush=True)

    # SWARM: BASE + COMBO + each kept single rule (info); if nothing kept, all best singles as info
    D = swarm_data()
    names = ["BASE"] + ([combo] if len(kept) >= 2 else []) + (kept if kept else [max((n for n, _ in v), key=dev) for v in GRID.values()])
    pools = {nm: swarm_pool(D, nm) for nm in dict.fromkeys(names)}
    sres = swarm_eval(D, pools); S = table(sres)
    if kept:
        c = sres[combo]; b = sres["BASE"]
        s_ok = all(c[w]["Sharpe"] > b[w]["Sharpe"] for w in SWARM_WIN) and np.mean([c[w]["win %"] for w in SWARM_WIN]) >= np.mean([b[w]["win %"] for w in SWARM_WIN])
        sv = f"SWARM COMBO `{combo}`: Sharpe " + ", ".join(f"{w} {c[w]['Sharpe']:.2f} vs {b[w]['Sharpe']:.2f}" for w in SWARM_WIN) + f" -> {'RECOMMENDED' if s_ok else 'FAIL'}"
    else:
        sv = "SWARM: no COMBO (nothing kept on TREND DEV) -> FAIL (single rules shown for information)"
    print(sv, flush=True)

    md = ["# FILTER-1 results\n", "Spec: research_v3/experiments/registered/FILTER-1.md\n",
          "## TREND (5 picks per trading day, TP2 R)\n", T.round(2).to_markdown(index=False),
          f"\nKept on DEV: {kept or 'none'}; COMBO = {combo or '(none)'}\n",
          "## SWARM (7 picks per trading day, F15 R)\n", S.round(2).to_markdown(index=False),
          "\n## Registered decision\n", f"- {tv}", f"- {sv}"]
    OUT.write_text("\n".join(md), encoding="utf-8")
    cols = ["variant", "window", "/day", "win %", "R/trade", "totR", "Sharpe", "maxDD", "longest DD days", "pos months", "top10 days % of R"]
    print(T[cols].round(2).to_string(index=False)); print(S[cols].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
