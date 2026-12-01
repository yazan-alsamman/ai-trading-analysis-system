"""Pullback lab on higher timeframes: M5, M15, H1 (user 2026-11-27). Gold 2016–2020 ONLY. Fixed before running.

Per timeframe TF (bars built from M1, label = bar open):
  IMPULSE: within ≤ 24 TF bars price moves ≥ 6 × ATR14(TF) from the window's extreme to a new 24-bar extreme; the leg extends while
           new extremes come; PULLBACK starts at a 20% retrace. M5 / M15: inside one trading day, outcome by 16:55 NY.
           H1: may cross days, outcome within 120 H1 bars (≈ 5 days).
  1. Diagnostic: P(retest the extreme before the origin | the pullback reached depth f) vs random walk 1 − f.
  2. States: every TF bar inside the pullback with depth 20–80%. Trade at the next bar's open: stop = pullback low − 0.1 ATR(TF)
     (at least 0.5 ATR(TF) away), target 2R, out 16:55 NY (M5 / M15) or after 120 H1 bars (H1, swap charged). FxPro Raw costs.
     Features on the TF's own candles: wick, engulfing, break of the last 1 / 2 bars' high, higher lows, bounce, bars since the low,
     depth, pullback age, tick volume, impulse size / length / straightness, H1 trend, H4 slope, day move, vol regime, clock.
  3. Model as teacher: LightGBM on 2016–18 → 2019–20, first signal per pullback at top 20 / 10 / 5 / 2%.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from numba import njit

from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.explain import shap_summary
from tsr.features import context_arrays
from tsr.levels import build_levels, day_end_utc
from tsr.pipeline import PARAMS

RAW = INSTRUMENTS["XAUUSD"]["cost"]
m1 = load_bars("XAUUSD", end="2021-01-01")
lv1 = build_levels(m1, 25.0)
a1 = context_arrays(m1, lv1)
FS = np.array([0.3, 0.4, 0.5, 0.6, 0.7])
REVERSE = False
STOPK = None        # if set: stop = STOPK × H1 ATR from the entry (instead of the pullback low)


@njit(cache=True)
def scan(h, l, A, dnum, end_b, W, K, RMIN, FS, cross_days, horizon):
    n = len(h)
    rec = []
    state = 0
    H0 = 0.0; L0 = 0.0; tH = 0; tL = 0; d0 = -1
    i = W
    while i < n:
        if not np.isfinite(A[i]):
            state = 0; i += 1; continue
        if state == 1 and not cross_days and dnum[i] != d0:
            state = 0
        if state == 0:
            lo = l[i - W]; tl = i - W; hi = h[i - W]
            for k in range(i - W, i + 1):
                if l[k] < lo:
                    lo = l[k]; tl = k
                if h[k] > hi:
                    hi = h[k]
            if h[i] >= hi and h[i] - lo >= K * A[i] and tl < i:
                state = 1; H0 = h[i]; tH = i; L0 = lo; tL = tl; d0 = dnum[i]
            i += 1; continue
        if h[i] > H0:
            H0 = h[i]; tH = i; i += 1; continue
        leg = H0 - L0
        if H0 - l[i] >= RMIN * leg:
            last = end_b[i] if not cross_days else min(i + horizon, n - 1)
            dmax = 0.0; out = -1; tout = -1
            jf = np.full(len(FS), -1)
            j = i
            while j <= last:
                if l[j] <= L0:
                    out = 0; tout = j; dmax = 1.0
                    for q in range(len(FS)):
                        if jf[q] < 0:
                            jf[q] = j
                    break
                dep = (H0 - l[j]) / leg
                if dep > dmax:
                    dmax = dep
                for q in range(len(FS)):
                    if jf[q] < 0 and dep >= FS[q]:
                        jf[q] = j
                if j > i and h[j] >= H0:
                    out = 1; tout = j; break
                j += 1
            rec.append((tL, tH, i, H0, L0, A[tH], dmax, out, tout))
            state = 0
            i = max(j, i) + 1
            continue
        i += 1
    return rec


@njit(cache=True)
def states(tpb, tH, H0, L0, tout, h, l, c, end_b, cross_days, horizon):
    out = []
    n = len(h)
    for k in range(len(tpb)):
        leg = H0[k] - L0[k]
        stop_at = tout[k] if tout[k] >= 0 else (end_b[tpb[k]] if not cross_days else min(tpb[k] + horizon, n - 1))
        low = 1e18; tlow = tpb[k]
        for j in range(tH[k] + 1, stop_at):
            if l[j] < low:
                low = l[j]; tlow = j
            if j < tpb[k]:
                continue
            dnow = (H0[k] - c[j]) / leg
            if 0.2 <= dnow <= 0.8:
                out.append((k, j, low, tlow, (H0[k] - low) / leg, dnow))
    return out


def run_tf(tf):
    rule = f"{tf}min"
    b = m1.resample(rule, label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                                            "tick_volume": "sum"}).dropna()
    close_ts = b.index + pd.Timedelta(minutes=tf - 1)                  # last M1 bar inside the TF bar
    ny = (b.index + pd.Timedelta(minutes=tf - 1)).tz_convert("America/New_York")
    day = (ny + pd.Timedelta(hours=6)).tz_localize(None).normalize()
    dnum = (day - pd.Timestamp("2000-01-01")).days.to_numpy()
    pc = b.close.shift()
    tr = np.maximum(b.high - b.low, np.maximum((b.high - pc).abs(), (b.low - pc).abs()))
    A = tr.rolling(14).mean().shift(1).to_numpy()
    de = day_end_utc(pd.DatetimeIndex(day))
    end_b = (b.index.searchsorted(de, side="left") - 1).astype(np.int64)
    cross = tf >= 60
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    mi = m1.index.searchsorted(close_ts, side="right") - 1                 # M1 index of the TF bar's last minute
    rows = []
    for side in (1, -1):
        hh, ll, cc = (h, l, c) if side > 0 else (-l, -h, -c)
        R = scan(hh, ll, A, dnum, end_b, 24, 6.0, 0.2, FS, cross, 120)
        df = pd.DataFrame(R, columns=["tL", "tH", "tpb", "H0", "L0", "Atf", "dmax", "out", "tout"])
        st = pd.DataFrame(states(df.tpb.to_numpy().astype(np.int64), df.tH.to_numpy().astype(np.int64), df.H0.to_numpy(),
                                 df.L0.to_numpy(), df.tout.to_numpy().astype(np.int64), hh, ll, cc, end_b, cross, 120),
                          columns=["k", "j", "plow", "tlow", "depth_max", "depth_now"])
        df["side"] = side
        if side < 0:
            df["H0"], df["L0"] = -df.H0, -df.L0
            st["plow"] = -st.plow
        st["side"] = side
        st["imp"] = st.k + (0 if side > 0 else 10**7)
        rows.append((df, st))
    I = pd.concat([r[0] for r in rows], ignore_index=True)
    S = pd.concat([r[1].merge(r[0].reset_index().rename(columns={"index": "k"})[["k", "tL", "tH", "H0", "L0"]], on="k") for r in rows],
                  ignore_index=True)
    yrs = b.index[I.tpb.to_numpy()].year
    out = {"tf": tf, "impulses": len(I), "per day": len(I) / len(np.unique(day)),
           "retest %": np.mean(I.out == 1), "fail %": np.mean(I.out == 0)}
    diag = []
    for f in FS:
        r_ = I[(I.dmax >= f) & (I.out >= 0)]
        diag.append({"tf": f"M{tf}" if tf < 60 else "H1", "pullback reached": f"{f:.0%}", "n": len(r_),
                     "P(retest)": (r_.out == 1).mean(), "random walk": 1 - f, "edge": (r_.out == 1).mean() - (1 - f)})
    # trades from states
    j = S.j.to_numpy()
    s = S.side.to_numpy().astype(float)
    At = A[j]
    e_ref = c[j]
    sl = S.plow.to_numpy() - s * 0.1 * At
    sl = np.where(s * (e_ref - sl) < 0.5 * At, e_ref - s * 0.5 * At, sl)
    if STOPK is not None:
        sl = e_ref - s * STOPK * a1["atr_h1"][mi[j]]
    risk = s * (e_ref - sl)
    ts = m1.index[mi[j]]
    fe = (pd.DatetimeIndex(de[j]) if not cross else ts + pd.Timedelta(minutes=120 * tf))
    t = simulate(m1, pd.DataFrame({"ts": ts, "side": s.astype(int), "entry_type": "market", "sl": sl, "tp": e_ref + s * 2 * risk,
                                   "force_exit_ts": fe}), RAW)
    if cross:
        t = apply_swap(t, -6.3, 1.6)
    S["r"] = np.where(t.filled, t.r, np.nan)
    S["r_gross"] = np.where(t.filled, t.r_gross, np.nan)
    if REVERSE:
        tr_ = simulate(m1, pd.DataFrame({"ts": ts, "side": -s.astype(int), "entry_type": "market", "sl": e_ref + s * risk,
                                         "tp": e_ref - s * 2 * risk, "force_exit_ts": fe}), RAW)
        if cross:
            tr_ = apply_swap(tr_, -6.3, 1.6)
        S["rev_r"] = np.where(tr_.filled, tr_.r, np.nan)
        S["rev_gross"] = np.where(tr_.filled, tr_.r_gross, np.nan)
        S["year"] = b.index[j].year
        return S
    S["year"] = b.index[j].year
    S["risk_atr_h1"] = risk / a1["atr_h1"][mi[j]]
    # features on TF candles
    rng_ = np.maximum(h - l, 1e-9)
    wickL = (np.minimum(o, c) - l) / rng_; wickS = (h - np.maximum(o, c)) / rng_
    tvv = b.tick_volume.to_numpy("float64")
    cumv = np.cumsum(tvv)
    absd = np.abs(np.diff(c, prepend=c[0])); cum = np.cumsum(absd)
    tH, tL = S.tH.to_numpy(), S.tL.to_numpy()
    leg = (S.H0 - S.L0).abs().to_numpy()
    m1j = mi[j]
    F = pd.DataFrame({
        "bars_since_low": j - S.tlow.to_numpy(), "pullback_bars": j - tH, "depth_now": S.depth_now, "depth_max": S.depth_max,
        "bounce_atr": s * (c[j] - S.plow.to_numpy()) / At, "risk_atr": risk / At,
        "wick": np.where(s > 0, wickL[j], wickS[j]), "wick_prev": np.where(s > 0, wickL[j - 1], wickS[j - 1]),
        "engulf": np.where(s > 0, c[j] > h[j - 1], c[j] < l[j - 1]).astype(int),
        "break2": np.where(s > 0, c[j] > np.maximum(h[j - 1], h[j - 2]), c[j] < np.minimum(l[j - 1], l[j - 2])).astype(int),
        "higher_low": np.where(s > 0, l[j] > l[j - 1], h[j] < h[j - 1]).astype(int) + np.where(s > 0, l[j - 1] > l[j - 2], h[j - 1] < h[j - 2]).astype(int),
        "tv_pb_vs_imp": ((cumv[j] - cumv[tH]) / np.maximum(j - tH, 1)) / np.maximum((cumv[tH] - cumv[tL]) / np.maximum(tH - tL, 1), 1e-9),
        "leg_atr": leg / At, "impulse_bars": tH - tL, "impulse_eff": leg / np.maximum(cum[tH] - cum[tL], 1e-9),
        "trend_h1": s * (a1["close"][m1j] - a1["ema50_h1"][m1j]) / a1["atr_h1"][m1j],
        "slope_h4": s * (a1["ema20_h4"][m1j] - a1["ema20_h4_prev"][m1j]) / a1["atr_h1"][m1j],
        "day_move": s * (a1["close"][m1j] - a1["day_open"][m1j]) / a1["atr_d1"][m1j], "vol_regime": a1["vol_regime"][m1j],
        "mins": a1["mins"][m1j], "side": s})
    D = pd.concat([S[["imp", "j", "year", "r", "risk_atr_h1"]], F], axis=1).dropna(subset=["r"]).reset_index(drop=True)
    FE = list(F.columns)
    base = D.groupby("year").r.mean()
    first = D.sort_values("j").drop_duplicates("imp")
    out.update({"states": len(D), "median stop (H1 ATR)": D.risk_atr_h1.median(), "all states net R": D.r.mean(),
                "first state per pullback net R": first.r.mean(), "by year (all states)": " ".join(f"{y % 100}:{v:+.2f}" for y, v in base.items())})
    tr_, te_ = (D.year <= 2018).to_numpy(), (D.year >= 2019).to_numpy()
    mdl = LGBMRegressor(**{**PARAMS, "min_child_samples": 100 if tf >= 15 else 300}).fit(D.loc[tr_, FE], D.r[tr_])
    D.loc[te_, "p"] = mdl.predict(D.loc[te_, FE])
    mrows = []
    for qq in (20, 10, 5, 2):
        thr = np.nanpercentile(D.p[te_], 100 - qq)
        sel = D[te_ & (D.p >= thr).to_numpy()].sort_values("j").drop_duplicates("imp")
        mrows.append({"tf": f"M{tf}" if tf < 60 else "H1", "top %": qq, "trades 2019–20": len(sel), "net R": sel.r.mean(),
                      "t": sel.r.mean() / (sel.r.std() / np.sqrt(len(sel))) if len(sel) > 2 else np.nan,
                      "2019": sel[sel.year == 2019].r.mean(), "2020": sel[sel.year == 2020].r.mean()})
    sh = shap_summary(mdl, D.loc[tr_, FE].sample(min(20000, int(tr_.sum())), random_state=0), top=6)
    return out, diag, mrows, sh


if __name__ == "__main__":
    R0, R1, R2, SH = [], [], [], []
    for tf in (5, 15, 60):
        o_, d_, m_, sh = run_tf(tf)
        R0.append(o_); R1 += d_; R2 += m_
        SH.append(f"**{'M' + str(tf) if tf < 60 else 'H1'}**\n\n" + sh.round(4).to_markdown(index=False))
        print(o_, flush=True)
    md = [__doc__.replace("\n", "  \n"), "## Overview per timeframe\n", pd.DataFrame(R0).round(3).to_markdown(index=False),
          "\n## 1. P(retest the extreme | pullback reached f) vs random walk\n", pd.DataFrame(R1).round(3).to_markdown(index=False),
          "\n## 2. Model as teacher (2016–18 → 2019–20, first signal per pullback, net R at 2R)\n", pd.DataFrame(R2).round(3).to_markdown(index=False),
          "\n### What the models use\n", "\n\n".join(SH)]
    (config.REPORTS / "lab_pullback_tf.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[1:6]))
