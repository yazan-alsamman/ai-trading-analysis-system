"""INTRA-F Phase M (docs/INTRA_F.md): INTRA-F-6 on another market. Dev data only (lockbox untouched).
usage: python scripts/intra_f_mm.py EURUSD      → data/processed/intra_f_mm_<SYM>_{rows,fam,books}.parquet, reports/intra_f_mm_<SYM>.json
       python scripts/intra_f_mm.py --summary   → reports/intra_f_mm.md"""
import json
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import calendar as cal_mod
from tsr import config, intra5
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.features import add_range_arrays, context_features
from tsr.features import context_arrays, next_news_utc
from tsr.levels import build_levels, day_end_utc, htf_atr
from tsr.pipeline import PARAMS
from tsr.setups import level_events

P = config.DATA / "processed"
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
FEATS = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TEST = pd.period_range("2025-04", "2025-12", freq="M")
MARKETS = ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF", "XAGUSD", "NAS100"]


def build(sym):
    cost, rstep = INSTRUMENTS[sym]["cost"], INSTRUMENTS[sym]["round_step"]
    bars = load_bars(sym); bars = bars[bars.index >= pd.Timestamp("2022-01-01", tz="UTC")]
    idx = bars.index
    lv = build_levels(bars, rstep)
    A = htf_atr(bars, "1h", 24).to_numpy()
    mins, tday = lv["mins"].to_numpy(), lv["day"].to_numpy()
    okm = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)
    b = {"lv": lv, "A": A, "mins": mins, "day": tday, "okm": okm}
    o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
    N = len(c)
    # monthly-fixed stop = 0.9 × median H1 ATR of the previous 250 trading days
    dA = pd.Series(A).groupby(tday).median()
    roll = dA.rolling(250, min_periods=120).median().shift(1)
    mon = pd.PeriodIndex(pd.DatetimeIndex(roll.index), freq="M")
    stop_m = pd.Series(roll.to_numpy(), index=mon).groupby(level=0).first()
    stop_bar = 0.9 * pd.Series(pd.PeriodIndex(pd.DatetimeIndex(tday), freq="M")).map(stop_m).to_numpy()
    inwin = (idx >= pd.Timestamp("2024-01-01", tz="UTC")) & (idx < pd.Timestamp("2026-01-01", tz="UTC"))
    ok = okm & inwin & np.isfinite(stop_bar)
    fam = []

    def cool(cands, side, gap, name):
        for sd in (1, -1):
            last = -10 ** 9
            for i in cands[side == sd]:
                if i - last >= gap:
                    fam.append((i, sd, name)); last = i

    C0 = intra5.candidates(bars, b)
    pb = C0[C0.ctype == 0]; pb = pb[ok[pb.i.to_numpy()]]
    fam += [(i, t, "PULLBACK") for i, t in zip(pb.i, pb.trig)]
    ev = level_events(bars, lv); ev = ev[ev.kind.str.startswith("break")]; ev = ev[ok[ev.i.to_numpy()]]
    fam += [(i, t, "LEVEL") for i, t in zip(ev.i, np.where(ev.kind == "break_up", 1, -1))]
    newday = np.r_[True, tday[1:] != tday[:-1]]
    rh = pd.Series(h).groupby(tday).cummax().shift(1).to_numpy().copy(); rl = pd.Series(l).groupby(tday).cummin().shift(1).to_numpy().copy()
    rh[newday] = np.nan; rl[newday] = np.nan
    with np.errstate(invalid="ignore"):
        u, d = np.flatnonzero(ok & (c > rh)), np.flatnonzero(ok & (c < rl))
    cc = np.r_[u, d]; ss = np.r_[np.ones(len(u), int), -np.ones(len(d), int)]; o_ = np.argsort(cc, kind="stable")
    cool(cc[o_], ss[o_], 15, "DAYEXT")
    H, L = pd.Series(h), pd.Series(l)
    hi60 = H.shift(1).rolling(60).max().to_numpy(); lo60 = L.shift(1).rolling(60).min().to_numpy()
    with np.errstate(invalid="ignore"):
        tight = (hi60 - lo60) <= 0.6 * A
        u, d = np.flatnonzero(ok & tight & (c > hi60)), np.flatnonzero(ok & tight & (c < lo60))
    cc = np.r_[u, d]; ss = np.r_[np.ones(len(u), int), -np.ones(len(d), int)]; o_ = np.argsort(cc, kind="stable")
    cool(cc[o_], ss[o_], 60, "COMPRESS")
    m5 = bars[["open", "high", "low", "close"]].resample("5min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = m5.close.shift()
    tr5 = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
    atr5 = tr5.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rng5, body5 = (m5.high - m5.low).to_numpy(), (m5.close - m5.open).to_numpy()
    imp = (rng5 >= 1.5 * atr5.shift(1).to_numpy()) & (np.abs(body5) >= 0.6 * rng5)
    last_m1 = idx.searchsorted(m5.index + pd.Timedelta(minutes=5), side="left") - 1
    for j in np.flatnonzero(imp & (last_m1 >= 0) & (last_m1 < N)):
        i = last_m1[j]
        if ok[i] and idx[i] == m5.index[j] + pd.Timedelta(minutes=4):
            fam.append((i, int(np.sign(body5[j])), "IMPULSE"))
    hr = idx.floor("h"); hk = pd.factorize(hr)[0]
    hh_ = pd.Series(h).groupby(hk).transform("max").to_numpy(); ll_ = pd.Series(l).groupby(hk).transform("min").to_numpy()
    starts = np.flatnonzero(np.r_[True, hk[1:] != hk[:-1]])
    ph = np.full(N, np.nan); pl_ = np.full(N, np.nan)
    for a_, b_ in zip(starts[1:], np.r_[starts[2:], N]):
        if hr[a_] - hr[a_ - 1] == pd.Timedelta(hours=1):
            ph[a_:b_] = hh_[a_ - 1]; pl_[a_:b_] = ll_[a_ - 1]
    with np.errstate(invalid="ignore"):
        for mask, sd in ((ok & (c > ph), 1), (ok & (c < pl_), -1)):
            ii = np.flatnonzero(mask)
            if len(ii):
                fam += [(i, sd, "PREVBAR") for i in pd.Series(ii).groupby(hk[ii]).first().to_numpy()]
    FAM = pd.DataFrame(fam, columns=["i", "trig", "family"]).astype({"i": int, "trig": int})
    FAM = FAM[(FAM.trig != 0) & (FAM.i < N - 2)].drop_duplicates(["i", "family", "trig"])
    U = np.unique(FAM.i.to_numpy())
    R = pd.DataFrame({"i": np.repeat(U, 2), "side": np.tile([1, -1], len(U))})
    i = R.i.to_numpy(); s = R.side.to_numpy(); st = stop_bar[i]
    a = add_range_arrays(context_arrays(bars, lv), bars)
    R = pd.concat([R, context_features(a, i, s)[intra5.CTX].reset_index(drop=True)], axis=1)
    k5 = np.searchsorted((m5.index + pd.Timedelta(minutes=5)).asi8, (idx[i] + pd.Timedelta(minutes=1)).asi8, side="right") - 1
    R["stop"] = st; R["stop_atr"] = st / A[i]; R["noise"] = atr5.to_numpy()[k5] / st
    low15 = np.array([l[j - 14:j + 1].min() for j in i]); high15 = np.array([h[j - 14:j + 1].max() for j in i])
    R["inv"] = np.where(s > 0, c[i] - low15, high15 - c[i]) / st
    R["mins_open"] = mins[i]
    cal = cal_mod.load_all()
    fe = day_end_utc(tday[i])
    nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": st, "force_exit_ts": fe}), cost)
    for k in ("r", "filled", "entry_idx", "exit_idx", "entry_time"):
        R[k] = t[k].to_numpy()
    R = R[R.filled].reset_index(drop=True)
    R["exit_time"] = idx[np.minimum(R.exit_idx.to_numpy().astype(int), N - 1)]
    R.to_parquet(P / f"intra_f_mm_{sym}_rows.parquet"); FAM.to_parquet(P / f"intra_f_mm_{sym}_fam.parquet")
    print(sym, "rows", R.shape, FAM.family.value_counts().to_dict(), flush=True)


def run(sym):
    R = pd.read_parquet(P / f"intra_f_mm_{sym}_rows.parquet"); FAM = pd.read_parquet(P / f"intra_f_mm_{sym}_fam.parquet")
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    r_by = pd.Series(R.r.to_numpy(), index=pd.MultiIndex.from_arrays([R.i, R.side]))

    def score(X):
        ps = []
        for seed in (0, 1, 2):
            q = np.full(len(X), np.nan)
            for M in SCORED:
                ms = M.start_time.tz_localize("UTC")
                tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
                if te.sum() == 0 or tr.sum() < 2000:
                    continue
                q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, FEATS], X.r[tr].clip(-1.2, 4.0)).predict(X.loc[te, FEATS])
            ps.append(q)
        return np.nanmean(np.vstack(ps), axis=0)

    def select(X, p, k):
        tdays = X.groupby("m").d.nunique(); sel = np.zeros(len(X), bool)
        for M in TEST:
            prevm = [M - 3, M - 2, M - 1]; prev = X.m.isin(prevm).to_numpy() & np.isfinite(p)
            if not all(pm in SCORED for pm in prevm) or prev.sum() == 0:
                continue
            nd = int(tdays.reindex(prevm).fillna(0).sum())
            sel |= (X.m == M).to_numpy() & np.isfinite(p) & (p >= np.quantile(p[prev], 1 - min(k * nd / prev.sum(), 1.0)))
        B = X[sel].assign(score=p[sel])
        return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")

    parts, alls = [], []
    for f in SIX:
        g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
        X = R.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        p = score(X); alls.append(X.assign(score=p)); parts.append(select(X, p, 5))
    ALL = pd.concat(alls, ignore_index=True)
    SEP = pd.concat(parts).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
    Uq = ALL.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
    TOP = select(Uq.drop(columns="score"), Uq.score.to_numpy(), 7)
    pool = ALL.drop_duplicates(["i", "side"])
    days = sorted(R[R.m.isin(TEST)].d.unique())
    gold = pd.read_parquet(P / "intra_f_family_books.parquet")
    gold = gold.sort_values("r").drop_duplicates(["i", "side"])
    gold_d = gold.groupby("d").r.sum().reindex(days, fill_value=0.0)
    i5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"].reindex(days, fill_value=0.0)
    res = {"market": sym}
    for name, B in (("TOP-7", TOP), ("SEPARATE", SEP)):
        g = B[B.m.isin(TEST)]; pl = pool[pool.m.isin(TEST)]
        ps_, pp_ = [], []
        for seed in range(20):
            rng = np.random.default_rng(seed); flip = rng.random(len(g)) < .5
            sides = np.where(flip, -g.side.to_numpy(), g.side.to_numpy())
            ps_.append(np.nanmean(r_by.reindex(list(zip(g.i.to_numpy(), sides))).to_numpy()))
            pick = []
            for M, gm in g.groupby("m"):
                pm = np.flatnonzero((pl.m == M).to_numpy()); pick += list(rng.choice(pm, size=min(len(gm), len(pm)), replace=False))
            pp_.append(pl.r.to_numpy()[pick].mean())
        day = g.groupby("d").r.sum().reindex(days, fill_value=0.0); eq = day.cumsum(); mdd = float((eq - eq.cummax()).min())
        mon = g.groupby("m").r.sum(); tot = float(g.r.sum()); n = len(g)
        R_ = float(g.r.mean()); t_ = float(R_ / (g.r.std() / np.sqrt(n))) if n > 2 else float("nan")
        sk = R_ - float(np.median(ps_)); share = float(mon.max() / tot) if tot > 0 else float("nan")
        res[name] = {"trades/day": n / len(days), "R": R_, "t": t_, "totR": tot, "P-SIDE q95": float(np.quantile(ps_, .95)),
                     "P-PICK q95": float(np.quantile(pp_, .95)), "skill": sk, "max month share": share, "maxDD R": mdd,
                     "ret/DD": tot / abs(mdd) if mdd < 0 else float("nan"), "corr gold SEP-6": float(day.corr(gold_d)),
                     "corr INTRA-5": float(day.corr(i5)), "positive months": f"{int((mon > 0).sum())}/{len(mon)}",
                     "PASS": bool(R_ > 0 and t_ >= 2 and R_ > np.quantile(ps_, .95) and R_ > np.quantile(pp_, .95)
                                  and share <= 0.5 and sk >= 0.05)}
    raw = R.merge(FAM.drop_duplicates("i")[["i", "trig"]], on="i"); raw = raw[(raw.side == raw.trig) & raw.m.isin(TEST)]
    res["RAW trigger side R"] = float(raw.r.mean()); res["median stop"] = float(R.stop.median())
    json.dump(res, open(config.REPORTS / f"intra_f_mm_{sym}.json", "w"), indent=1)
    pd.concat([TOP.assign(book="TOP-7"), SEP.assign(book="SEPARATE")]).to_parquet(P / f"intra_f_mm_{sym}_books.parquet")
    print(json.dumps(res, indent=1), flush=True)


def summary():
    rows = []
    for sym in MARKETS:
        f = config.REPORTS / f"intra_f_mm_{sym}.json"
        if not f.exists():
            continue
        j = json.load(open(f))
        for bk in ("TOP-7", "SEPARATE"):
            rows.append({"market": sym, "book": bk, **j[bk], "RAW R": j["RAW trigger side R"], "median stop": j["median stop"]})
    T = pd.DataFrame(rows)
    md = ["# INTRA-F Phase M — INTRA-F-6 on the other markets (TEST 2025-04 → 12, dev data only, lockbox untouched)\n",
          "Pre-registration: docs/INTRA_F.md (Phase M). Stop = 0.9 × median H1 ATR (previous 250 days), monthly. Gold reference "
          "(same window): TOP-7-6 +0.358R, SEPARATE ≈ +0.21R.\n", T.round(3).to_markdown(index=False)]
    (config.REPORTS / "intra_f_mm.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[2:]))


if __name__ == "__main__":
    if sys.argv[1] == "--summary":
        summary()
    else:
        build(sys.argv[1]); run(sys.argv[1])
