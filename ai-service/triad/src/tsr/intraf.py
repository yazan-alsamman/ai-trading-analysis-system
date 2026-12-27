"""INTRA-F-6 FIX shared logic for live (docs/INTRA_F.md Phase F; research: scripts/intra_f_a2_build.py, intra_f_a3e_build.py,
intra_f_stop.py variant F15).

Six candidate families (M1 closes, 30 min after 18:00 NY → 16:50 NY): PULLBACK, LEVEL, DAYEXT, COMPRESS, IMPULSE, PREVBAR.
Rows = both sides of each candidate minute. Template: market at the next M1 open, $15 stop, no target, exit 16:55 NY or 5 min
before the next USD high-impact release. Phase F rules: no entry when $15 / H1 ATR < 0.6, no entry when that release is ≤ 5 min
after the signal close. Model: a C+D model per family (3 LightGBM regressions on net R clipped −1.2…4, seeds 0/1/2), trained
monthly on the previous 12 months; score of a (minute, side) = the best family score; threshold = quantile giving 7 picks per
trading day over the previous 3 months' out-of-sample scores; one side per minute (higher score).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import intra5
from .engine.features import add_range_arrays, context_features
from .features import context_arrays, next_news_utc
from .levels import day_end_utc
from .setups import level_events

STOP = 15.0
SKIP_STOP_ATR = 0.6
PER_DAY = 7
FAMS = ["PULLBACK", "LEVEL", "DAYEXT", "COMPRESS", "IMPULSE", "PREVBAR"]
BASE_FEAT = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
# arm F (docs/INTRA_FX.md, passed 2025 + the one 2026 test): consensus of the user's old strategies (37 parity-passing
# families, moments from scripts/oldsig_gen.py): moments on the same / opposite side in the 30 min up to the signal close
GROUPS = ["lab", "strat", "levels", "six"]
CONS = [f"{k}_{g}" for g in GROUPS for k in ("same", "opp")]
FEAT = BASE_FEAT + CONS                                          # identical order in training and live
# the ai-service folder this triad/ sits in; on another machine (VPS) set TSR_OLD_PROJECT to its path
OLD_PROJECT = __import__("os").environ.get("TSR_OLD_PROJECT", str(__import__("pathlib").Path(__file__).resolve().parents[3]))
OLD_PYTHON = OLD_PROJECT + r"\.venv\Scripts\python.exe"
CONS_WINDOW_NS = 30 * 60_000_000_000


def _cool(cands, side, gap):
    out = []
    for sd in (1, -1):
        last = -10 ** 9
        for i in cands[side == sd]:
            if i - last >= gap:
                out.append((i, sd)); last = i
    return out


def _m5(bars):
    m5 = bars[["open", "high", "low", "close"]].resample("5min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = m5.close.shift()
    tr5 = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
    return m5, tr5.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()


def families(bars: pd.DataFrame, b: dict, start_i: int = 0) -> pd.DataFrame:
    """Candidates (i, trig, family) with i >= start_i; chains (cool-downs, firsts) run from the start of `bars`."""
    idx = bars.index
    o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
    N = len(c); A, tday = b["A"], b["day"]
    ok = b["okm"] & np.isfinite(A)
    fam = []
    # PULLBACK (INTRA-5 definition)
    C0 = intra5.candidates(bars, b)
    pb = C0[C0.ctype == 0]; pb = pb[ok[pb.i.to_numpy()]]
    fam += [(i, t, "PULLBACK") for i, t in zip(pb.i, pb.trig)]
    # LEVEL (v1.2 first close-through breaks)
    ev = level_events(bars, b["lv"]); ev = ev[ev.kind.str.startswith("break")]; ev = ev[ok[ev.i.to_numpy()]]
    fam += [(i, t, "LEVEL") for i, t in zip(ev.i, np.where(ev.kind == "break_up", 1, -1))]
    # DAYEXT
    newday = np.r_[True, tday[1:] != tday[:-1]]
    run_hi = pd.Series(h).groupby(tday).cummax().shift(1).to_numpy().copy()
    run_lo = pd.Series(l).groupby(tday).cummin().shift(1).to_numpy().copy()
    run_hi[newday] = np.nan; run_lo[newday] = np.nan
    with np.errstate(invalid="ignore"):
        up, dn = ok & (c > run_hi), ok & (c < run_lo)
    cand = np.r_[np.flatnonzero(up), np.flatnonzero(dn)]; sd = np.r_[np.ones(up.sum(), int), -np.ones(dn.sum(), int)]
    o_ = np.argsort(cand, kind="stable")
    fam += [(i, s, "DAYEXT") for i, s in _cool(cand[o_], sd[o_], 15)]
    # COMPRESS
    H, L = pd.Series(h), pd.Series(l)
    hi60 = H.shift(1).rolling(60).max().to_numpy(); lo60 = L.shift(1).rolling(60).min().to_numpy()
    with np.errstate(invalid="ignore"):
        tight = (hi60 - lo60) <= 0.6 * A
        up, dn = ok & tight & (c > hi60), ok & tight & (c < lo60)
    cand = np.r_[np.flatnonzero(up), np.flatnonzero(dn)]; sd = np.r_[np.ones(up.sum(), int), -np.ones(dn.sum(), int)]
    o_ = np.argsort(cand, kind="stable")
    fam += [(i, s, "COMPRESS") for i, s in _cool(cand[o_], sd[o_], 60)]
    # IMPULSE (completed M5 bar)
    m5, atr5 = _m5(bars)
    rng5, body5 = (m5.high - m5.low).to_numpy(), (m5.close - m5.open).to_numpy()
    imp = (rng5 >= 1.5 * atr5.shift(1).to_numpy()) & (np.abs(body5) >= 0.6 * rng5)
    last_m1 = idx.searchsorted(m5.index + pd.Timedelta(minutes=5), side="left") - 1
    for j in np.flatnonzero(imp & (last_m1 >= 0) & (last_m1 < N)):
        i = last_m1[j]
        if ok[i] and idx[i] == m5.index[j] + pd.Timedelta(minutes=4):
            fam.append((i, int(np.sign(body5[j])), "IMPULSE"))
    # PREVBAR (first close beyond the previous completed H1 candle within the current hour, per side)
    hr = idx.floor("h"); hk = pd.factorize(hr)[0]
    hh_ = pd.Series(h).groupby(hk).transform("max").to_numpy(); ll_ = pd.Series(l).groupby(hk).transform("min").to_numpy()
    starts = np.flatnonzero(np.r_[True, hk[1:] != hk[:-1]])
    prev_hi = np.full(N, np.nan); prev_lo = np.full(N, np.nan)
    for a_, b_ in zip(starts[1:], np.r_[starts[2:], N]):
        if hr[a_] - hr[a_ - 1] == pd.Timedelta(hours=1):
            prev_hi[a_:b_] = hh_[a_ - 1]; prev_lo[a_:b_] = ll_[a_ - 1]
    with np.errstate(invalid="ignore"):
        for mask, sv in ((ok & (c > prev_hi), 1), (ok & (c < prev_lo), -1)):
            ii = np.flatnonzero(mask)
            if len(ii):
                fam += [(i, sv, "PREVBAR") for i in pd.Series(ii).groupby(hk[ii]).first().to_numpy()]
    F = pd.DataFrame(fam, columns=["i", "trig", "family"]).drop_duplicates(["i", "family", "trig"])
    F = F.drop_duplicates(["i", "family"], keep="first")          # research: one trigger side per family & minute
    return F[F.i >= start_i].reset_index(drop=True)


def rows(bars: pd.DataFrame, b: dict, F: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    """Unique candidate minutes × both sides: features, forced exit, and the Phase F entry rules (`allowed`)."""
    idx = bars.index
    h, l, c = (bars[k].to_numpy() for k in ("high", "low", "close"))
    U = np.unique(F.i.to_numpy())
    R = pd.DataFrame({"i": np.repeat(U, 2), "side": np.tile([1, -1], len(U))})
    if R.empty:
        return R
    i = R.i.to_numpy(); s = R.side.to_numpy()
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    R = pd.concat([R, context_features(a, i, s)[intra5.CTX].reset_index(drop=True)], axis=1)
    m5, atr5 = _m5(bars)
    k5 = np.searchsorted((m5.index + pd.Timedelta(minutes=5)).asi8, (idx[i] + pd.Timedelta(minutes=1)).asi8, side="right") - 1
    R["stop_atr"] = STOP / b["A"][i]
    R["noise"] = atr5.to_numpy()[k5] / STOP
    low15 = np.array([l[max(j - 14, 0):j + 1].min() for j in i]); high15 = np.array([h[max(j - 14, 0):j + 1].max() for j in i])
    R["inv"] = np.where(s > 0, c[i] - low15, high15 - c[i]) / STOP
    R["mins_open"] = b["mins"][i]
    R["sig_close"] = idx[i] + pd.Timedelta(minutes=1)
    fe = day_end_utc(b["day"][i])
    nxt = next_news_utc(cal, pd.DatetimeIndex(R.sig_close)) - pd.Timedelta(minutes=5)
    R["news_block"] = np.asarray(nxt.notna() & (nxt <= pd.DatetimeIndex(R.sig_close)))
    R["force_exit"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    R["allowed"] = (R.stop_atr >= SKIP_STOP_ATR).to_numpy() & ~R.news_block.to_numpy()
    R["sl_dist"] = STOP
    return R


def old_moments(bars: pd.DataFrame, work_dir, frm: pd.Timestamp | None = None) -> pd.DataFrame:
    """The old project's strategy moments on these UTC bars (its own code, run by its own interpreter; see oldsig_gen.py)."""
    import subprocess
    from pathlib import Path
    work = Path(work_dir); work.mkdir(parents=True, exist_ok=True)
    inp, out = work / "oldsig_bars.parquet", work / "oldsig_moments.parquet"
    bars[["open", "high", "low", "close", "tick_volume", "spread"]].to_parquet(inp)
    gen = Path(__file__).resolve().parents[2] / "scripts" / "oldsig_gen.py"
    cmd = [OLD_PYTHON, str(gen), "--bars", str(inp), "--out", str(out)] + (["--from", str(frm.tz_convert(None))] if frm is not None else [])
    r = subprocess.run(cmd, cwd=OLD_PROJECT, capture_output=True, text=True, env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode != 0:
        raise RuntimeError("oldsig_gen failed: " + (r.stderr or r.stdout)[-600:])
    return pd.read_parquet(out)


def add_consensus(R: pd.DataFrame, M: pd.DataFrame) -> pd.DataFrame:
    """Counts of old-strategy moments per group, same / opposite side, in (signal close − 30 min, signal close]."""
    st = pd.DatetimeIndex(R.sig_close).as_unit("ns").asi8
    side = R.side.to_numpy()
    for g in GROUPS:
        c = {}
        for sd in (1.0, -1.0):
            tt = np.sort(M[(M.group == g) & (M.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
            c[sd] = np.searchsorted(tt, st, "right") - np.searchsorted(tt, st - CONS_WINDOW_NS, "right")
        R[f"same_{g}"] = np.where(side > 0, c[1.0], c[-1.0])
        R[f"opp_{g}"] = np.where(side > 0, c[-1.0], c[1.0])
    return R


def family_rows(R: pd.DataFrame, F: pd.DataFrame, fam: str) -> pd.DataFrame:
    g = F[F.family == fam][["i", "trig"]]
    X = R.merge(g, on="i")
    X["with_trigger"] = (X.side == X.trig).astype(int)
    return X


def predict(models, X: pd.DataFrame) -> np.ndarray:
    return np.mean([m.predict(X[FEAT]) for m in models], axis=0)


def best_scores(models_by_fam: dict, R: pd.DataFrame, F: pd.DataFrame) -> pd.DataFrame:
    """Score every allowed (minute, side) with each of its families' models; keep the best family score."""
    parts = []
    Ra = R[R.allowed]
    for fam in FAMS:
        X = family_rows(Ra, F, fam)
        if len(X):
            parts.append(X.assign(score=predict(models_by_fam[fam], X), family=fam))
    if not parts:
        return Ra.iloc[:0].assign(score=[], family=[])
    A = pd.concat(parts, ignore_index=True)
    return A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)


def threshold(prev_scores: np.ndarray, n_trading_days: int) -> float:
    q = 1 - min(PER_DAY * n_trading_days / len(prev_scores), 1.0)
    return float(np.quantile(prev_scores, q))


def select(S: pd.DataFrame, thr: float) -> pd.DataFrame:
    S = S[S.score >= thr]
    return S.sort_values(["i", "score"], ascending=[True, False]).drop_duplicates("i")
