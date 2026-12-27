"""BUILD_PLAN v1.2, stage 2: combine P1 (trial 11 Y_C book) and P2 (stage-1 scores, E1 exit); 6 variants S x A.
Implementation choices: STAGE2_IMPL.md (written before the run).
    D:/trading_senior/.venv/Scripts/python.exe research/engine/stage2.py
"""
from __future__ import annotations

import hashlib
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
from run_t4 import CUT, ROOT  # noqa: E402
from tsr.data import load_bars  # noqa: E402

OUT = os.path.join(HERE, "out")
TOUT = os.path.join(ROOT, "research/trials/out/")
PROC = "D:/trading_senior/data/processed/"
P2F = ["PULLBACK", "DAYEXT", "COMPRESS", "IMPULSE", "PREVBAR", "REJECT", "STRETCH"]
PICKS, MAXOPEN, SIDECAP, KILLCOST = 5, 3, 4, 0.08
RECENT = ("2024-01-01", "2026-07-01")
OLD = ("2019-01-01", "2024-01-01")
HALVES = {"H_a 2024-01..2025-06": ("2024-01-01", "2025-07-01"), "H_b 2025-07..2026-06": ("2025-07-01", "2026-07-01")}
HALFYEARS = [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01"), ("2025-01-01", "2025-07-01"),
             ("2025-07-01", "2026-01-01"), ("2026-01-01", "2026-07-01")]
VARIANTS = [(s, a) for s in ("S0", "S1", "S2") for a in ("A0", "A1")]


def td(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def month_of(ts):
    return pd.DatetimeIndex(ts).tz_localize(None).to_period("M")


# ---------------------------------------------------------------- P2 picks
def minute_scores(R2):
    D = R2[R2.family.isin(P2F) & np.isfinite(R2.p)]
    D = D.sort_values("p", ascending=False).drop_duplicates(["i", "side"]).drop_duplicates("i")
    D = D.rename(columns={"p": "score", "r_e1": "r", "r_e1_s": "r_s", "exit_e1": "exit_time"})
    D = D[["i", "side", "family", "score", "r", "r_s", "entry_time", "exit_time", "sig_time", "session", "cost_r"]].copy()
    D["day"] = td(D.sig_time)
    return D.sort_values("i").reset_index(drop=True)


def session_picks(S, days):
    sm = month_of(S.sig_time)
    dm = pd.Series(1, index=pd.DatetimeIndex(days).to_period("M")).groupby(level=0).size()
    sc, ses = S.score.to_numpy(), S.session.to_numpy()
    keep = np.zeros(len(S), bool)
    for M in sorted(set(sm)):
        prev = np.asarray((sm >= M - 3) & (sm < M))
        if prev.sum() == 0 or (sm.min() > M - 3):
            continue
        nd = dm.reindex(pd.period_range(M - 3, M - 1, freq="M")).fillna(0).sum()
        cur = np.asarray(sm == M)
        for s in ("ASIA", "LONDON", "NY"):
            ps = prev & (ses == s)
            k = int(round(PICKS * nd * ps.sum() / prev.sum()))
            v = np.sort(sc[ps])[::-1]
            if k < 1 or len(v) < k:
                continue
            keep |= cur & (ses == s) & (sc >= v[k - 1])
    return S[keep].reset_index(drop=True)


def trend_dir(bars, days):
    dc = bars.close.groupby(td(bars.index)).last()
    sig = np.sign(dc - dc.shift(63)).shift(1)           # known at the start of the day
    return sig.reindex(pd.DatetimeIndex(days)).ffill()


def cost_off(S_all, days):
    g = S_all.groupby("day").cost_r.median()             # daily median, then 20-day median of pooled values
    arr = S_all.groupby("day").cost_r.apply(np.asarray).reindex(pd.DatetimeIndex(days))
    out, vals = {}, list(arr.to_numpy())
    for k, d in enumerate(arr.index):
        prev = [x for x in vals[max(0, k - 20):k] if isinstance(x, np.ndarray)]
        out[d] = bool(len(prev) >= 5 and np.median(np.concatenate(prev)) > KILLCOST)
    return pd.Series(out), g


def agree_weights(X):
    t = ((pd.DatetimeIndex(X.sig_time) - pd.Timestamp("1970-01-01", tz="UTC")) / pd.Timedelta(seconds=1)).to_numpy()
    sd, fam = X.side.to_numpy(), X.family.to_numpy()
    w = np.full(len(X), 0.5)
    order = np.argsort(t)
    for side in (1, -1):
        idx = order[sd[order] == side]
        tt = t[idx]
        for a, j in enumerate(idx):
            lo = np.searchsorted(tt, tt[a] - 1800, side="left")
            prev = idx[lo:a]
            prev = prev[t[prev] < t[j]]
            if (fam[prev] != fam[j]).any():
                w[j] = 1.0
    return w


def take(X):
    X = X.sort_values(["entry_time", "score"], ascending=[True, False])
    ent, ext = X.entry_time.to_numpy(), X.exit_time.to_numpy()
    dd, sd, ss = X.day.to_numpy(), X.side.to_numpy(), X.session.to_numpy()
    openx, cnt, keep = {}, {}, np.zeros(len(X), bool)      # plan v1.2: caps per session of entry
    for k in range(len(X)):
        o = [e for e in openx.get(ss[k], []) if e > ent[k]]
        key = (ss[k], dd[k], sd[k])
        if len(o) >= MAXOPEN or cnt.get(key, 0) >= SIDECAP:
            openx[ss[k]] = o
            continue
        keep[k] = True; o.append(ext[k]); openx[ss[k]] = o; cnt[key] = cnt.get(key, 0) + 1
    return X[keep].copy()


def kill(paper, days):
    d = paper.groupby("day").pnl.sum().reindex(pd.DatetimeIndex(days), fill_value=0.0).to_numpy()
    on = np.ones(len(d), bool); state = True
    for k in range(len(d)):
        if state and k >= 60 and d[k - 60:k].sum() < 0:
            state = False
        elif not state and d[max(0, k - 20):k].sum() > 0:
            state = True
        on[k] = state
    return pd.Series(on, index=pd.DatetimeIndex(days))


def p2_book(picks, s, a, tdir, coff, days):
    X = picks.copy()
    if s in ("S1", "S2"):
        X = X[X.side.to_numpy() == tdir.reindex(X.day).to_numpy()]
    if s == "S2":
        X = X[~coff.reindex(X.day).fillna(False).to_numpy().astype(bool)]
    X = X.reset_index(drop=True)
    X["w"] = agree_weights(X) if a == "A1" else 0.5
    paper = take(X)
    paper["pnl"], paper["pnl_s"] = paper.w * paper.r, paper.w * paper.r_s
    on = kill(paper, days)
    live = paper[on.reindex(paper.day).to_numpy()]
    return paper, live, on


# ---------------------------------------------------------------- metrics
def giveback(x, q=0.95, h=20):
    big = x[x >= x[x != 0].quantile(q)].index
    pos = {d: i for i, d in enumerate(x.index)}
    g = np.array([x.iloc[pos[d] + 1: pos[d] + 1 + h].sum() / x[d] for d in big if pos[d] + h < len(x)])
    return (np.median(g), (g < -0.5).mean() * 100) if len(g) else (np.nan, np.nan)


def max_open_risk(E):
    ev = pd.concat([pd.DataFrame({"t": pd.DatetimeIndex(E.entry_time), "dw": E.w.to_numpy()}),
                    pd.DataFrame({"t": pd.DatetimeIndex(E.exit_time), "dw": -E.w.to_numpy()})])
    ev = ev.sort_values(["t", "dw"])                    # exits before entries at the same minute
    return ev.dw.cumsum().max()


def sharpe(x):
    return x.mean() / x.std(ddof=1) * np.sqrt(252) if x.std(ddof=1) > 0 else np.nan


def metrics(E, days, per, oth):
    a, b = per
    dd_ = pd.DatetimeIndex(days); dd_ = dd_[(dd_ >= a) & (dd_ < b)]
    e = E[(E.day >= a) & (E.day < b)]
    x = e.groupby("day").pnl.sum().reindex(dd_, fill_value=0.0)
    xs = e.groupby("day").pnl_s.sum().reindex(dd_, fill_value=0.0)
    eq = x.cumsum().to_numpy(); mdd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min())
    act = x[x != 0]
    wk = x.groupby(x.index.to_period("W")).sum(); mo = x.groupby(x.index.to_period("M")).sum()
    gb, gb50 = giveback(x)
    p2 = e[e.src == "P2"]
    ses = p2.session.value_counts(normalize=True) * 100
    out = {"trades": len(e), "trades/day": len(e) / len(dd_), "P2/day": len(p2) / len(dd_),
           "win%": (e.r > 0).mean() * 100, "mean_R": e.r.mean(), "total_R": x.sum(), "total_R_cost2(P2)": xs.sum(),
           "Sharpe": sharpe(x), "max_dd": mdd, "ret/dd": x.sum() / abs(mdd) if mdd < 0 else np.nan,
           "pos_days%": (act > 0).mean() * 100, "pos_weeks%": (wk[wk != 0] > 0).mean() * 100,
           "pos_months%": (mo > 0).mean() * 100, "giveback_med": gb, "bigdays_gb>50%": gb50,
           "max_open_risk": max_open_risk(e) if len(e) else np.nan,
           "P2_mean_R": p2.r.mean(), "P2_win%": (p2.r > 0).mean() * 100, "P2_total": p2.pnl.sum(),
           "P2_asia%": ses.get("ASIA", 0), "P2_london%": ses.get("LONDON", 0), "P2_ny%": ses.get("NY", 0)}
    for n, s in oth.items():
        out[f"corr_{n}"] = np.corrcoef(x, s.reindex(dd_, fill_value=0.0))[0, 1]
    return out


def others():
    i5 = pd.read_parquet(PROC + "intra5_cd_tp2_book.parquet")
    sw = pd.read_parquet(PROC + "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
    out = {}
    for n, d, c in (("SWARM", sw, "r"), ("TREND", i5, "r_tp2")):
        out[n] = pd.Series(d[c].to_numpy(), index=td(d.entry_time)).groupby(level=0).sum()
    return out


def main():
    h = hashlib.sha256(open(os.path.join(ROOT, "research/BUILD_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/BUILD_PLAN.sha256")).read().split()[0], "plan changed"
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    lines = [f"=== Stage 2 run {pd.Timestamp.now()}  plan {h[:16]} (matches frozen v1.2)"]
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[bars.index < CUT]
    # P1
    L = pd.read_parquet(TOUT + "t11_book_Y_C.parquet")
    assert (bars.index[L.entry_idx.to_numpy()] == pd.DatetimeIndex(L.entry_time)).all(), "P1 index mismatch"
    L["exit_time"] = bars.index[L.exit_idx.to_numpy()]
    L["day"] = td(L.entry_time); L["src"] = "P1"; L["pnl_s"] = L.pnl; L["session"] = "P1"
    P1 = L[["src", "entry_time", "exit_time", "side", "r", "w", "pnl", "pnl_s", "day", "session"]]
    # P2
    R2 = pd.read_parquet(os.path.join(OUT, "s1_p2_rows.parquet"))
    S_all = minute_scores(R2)
    days = pd.DatetimeIndex(sorted(set(td(R2.sig_time))))
    days = days[(days.dayofweek != 5) & (days >= "2018-01-01")]
    picks = session_picks(S_all, days)
    tdir = trend_dir(bars, days)
    coff, _ = cost_off(S_all, days)
    oth = others()
    lines.append(f"P2 picks before filters/caps: {len(picks):,}; per day RECENT "
                 f"{((picks.day >= RECENT[0]) & (picks.day < RECENT[1])).sum() / ((days >= RECENT[0]) & (days < RECENT[1])).sum():.2f}")

    res, books = {}, {}
    for s, a in VARIANTS:
        name = f"{s}+{a}"
        paper, live, on = p2_book(picks, s, a, tdir, coff, days)
        for lab, p2 in ((name, live), (name + " (no kill)", paper)):
            p2 = p2.assign(src="P2")[["src", "entry_time", "exit_time", "side", "r", "r_s", "w", "pnl", "pnl_s", "day",
                                      "session", "family"]]
            E = pd.concat([P1.assign(r_s=P1.r, family="P1"), p2], ignore_index=True)
            E = E[(E.day >= OLD[0]) & (E.day < RECENT[1])].sort_values("entry_time").reset_index(drop=True)
            books[lab] = E
            row = {"RECENT": metrics(E, days, RECENT, oth), "OLD": metrics(E, days, OLD, oth)}
            for hn, hp in HALVES.items():
                row[hn] = metrics(E, days, hp, oth)
            row["halfyear_meanR"] = [E[(E.day >= a_) & (E.day < b_)].r.mean() for a_, b_ in HALFYEARS]
            row["kill_off%_RECENT"] = (~on[(on.index >= RECENT[0]) & (on.index < RECENT[1])]).mean() * 100
            row["kill_off%_OLD"] = (~on[(on.index >= OLD[0]) & (on.index < OLD[1])]).mean() * 100
            res[lab] = row
        books[name].to_parquet(os.path.join(OUT, f"s2_trades_{name.replace('+', '_')}.parquet"))
    # references
    p1only = P1.assign(r_s=P1.r, family="P1")
    p1only = p1only[(p1only.day >= OLD[0]) & (p1only.day < RECENT[1])]
    res["P1 alone"] = {"RECENT": metrics(p1only, days, RECENT, oth), "OLD": metrics(p1only, days, OLD, oth)}
    for hn, hp in HALVES.items():
        res["P1 alone"][hn] = metrics(p1only, days, hp, oth)

    cols = ["trades/day", "P2/day", "win%", "mean_R", "total_R", "total_R_cost2(P2)", "Sharpe", "max_dd", "ret/dd",
            "pos_days%", "pos_weeks%", "pos_months%", "giveback_med", "bigdays_gb>50%", "max_open_risk", "P2_mean_R",
            "P2_win%", "P2_total", "P2_asia%", "P2_london%", "P2_ny%", "corr_SWARM", "corr_TREND"]
    for per in ("RECENT", "OLD"):
        T = pd.DataFrame({k: v[per] for k, v in res.items()}).T[cols]
        main6 = T.loc[[f"{s}+{a}" for s, a in VARIANTS]]
        T.loc["MEDIAN of 6"] = main6.median()
        lines += [f"\n--- {per} ({RECENT if per == 'RECENT' else OLD}) ---", T.round(3).to_string()]
    H = pd.DataFrame({k: {hn: v[hn]["Sharpe"] for hn in HALVES} for k, v in res.items()}).T
    lines += ["\nSharpe by half of the judging period:", H.round(3).to_string()]
    HY = pd.DataFrame({k: v["halfyear_meanR"] for k, v in res.items() if "halfyear_meanR" in v},
                      index=[a_[:7] for a_, _ in HALFYEARS]).T
    lines += ["mean R per trade by half-year:", HY.round(3).to_string()]
    K = pd.DataFrame({k: {"off% RECENT": v["kill_off%_RECENT"], "off% OLD": v["kill_off%_OLD"]}
                      for k, v in res.items() if "kill_off%_RECENT" in v and "no kill" not in k}).T
    lines += ["P2 live kill, share of days off:", K.round(1).to_string()]

    # ---- rule 0
    def passes(k):
        hy = np.array(res[k]["halfyear_meanR"], float)
        return res[k]["RECENT"]["mean_R"] > 0 and (np.nan_to_num(hy, nan=-1) > 0).sum() >= 4
    names = [f"{s}+{a}" for s, a in VARIANTS]
    shp = {k: res[k]["RECENT"]["Sharpe"] for k in names}
    hs = {k: [res[k][hn]["Sharpe"] for hn in HALVES] for k in names}
    filt = {k: passes(k) for k in names}
    D = "S0+A0"
    lines.append("\nrule 0:")
    for k in names:
        lines.append(f"  {k}: filter {'P' if filt[k] else 'F'}  Sharpe {shp[k]:.3f}  halves {hs[k][0]:.3f} / {hs[k][1]:.3f}  "
                     f"win% {res[k]['RECENT']['win%']:.1f}")
    if filt[D]:
        beat = [k for k in names if k != D and filt[k] and shp[k] >= shp[D] + 0.3
                and all(hs[k][j] > hs[D][j] for j in range(2))]
        pool = beat
        lines.append(f"  default {D} passes the filter; alternatives that beat it: {beat or 'none'}")
    else:
        pool = [k for k in names if filt[k]]
        lines.append(f"  default {D} FAILS the filter; passers: {pool or 'none'}")
    if not pool:
        win = D if filt[D] else None
    else:
        pool = sorted(pool, key=lambda k: -shp[k])
        win = pool[0]
        if len(pool) > 1 and shp[pool[1]] >= 0.9 * shp[pool[0]]:
            win = max(pool[:2], key=lambda k: res[k]["RECENT"]["win%"])
    lines.append(f"  => stage-2 winner: {win}")
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(OUT, "s2_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
