"""Meta-labeling filter: reusable, leakage-safe protocol.

Input  events  (shared interface): event_id, t, pos, setup, side, entry_price, sl, tp,
                max_bars, atr_ref, ev_* ; labels win, r, t_exit (exit known), entry_pos, exit_pos
       X       market-context features at t (causal, one row per event, same order)
Output oos frame: p_raw, p_win (calibrated), selected, grade, fold, tau ...

Protocol (see DESIGN.md):
  * walk-forward, expanding window, retrain every `retrain` (default quarterly);
  * training rows = events whose label is RESOLVED before test_start - embargo (purge by t_exit);
  * inner time-ordered blocks inside the training window:  FIT | gap | ES | gap | CAL
    FIT -> model, ES -> early stopping only, CAL -> calibrator + threshold + grade cuts;
  * sample weights = average uniqueness (Lopez de Prado 2018, AFML ch.4) computed inside FIT/ES;
  * test labels are never read before the predictions/threshold of that fold are frozen.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# ----------------------------------------------------------------------------- features
# directional columns of research/ml/dataset.py: sign flips for shorts, so the model
# learns "with / against the trade" instead of "up / down"
SIGNED = ["ret_1", "ret_2", "ret_4", "ret_8", "ret_16", "ret_32", "ret_96", "ema_20", "ema_50", "ema_200",
          "body", "day_ret", "pd_ret", "d_ret5", "d_ema_20", "d_ema_50"]
CENTERED = {"rsi_14": 50.0, "rpos_16": 0.5, "rpos_96": 0.5, "day_pos": 0.5}
SWAPPED = [("upwick", "lowick"), ("pdh", "pdl"), ("asia_h", "asia_l")]   # (toward-target, away)


def side_align(X: pd.DataFrame, side: np.ndarray) -> pd.DataFrame:
    s = np.asarray(side, float)
    Z = X.copy()
    for c in SIGNED:
        if c in Z:
            Z[c] = Z[c] * s
    for c, mid in CENTERED.items():
        if c in Z:
            Z[c] = (Z[c] - mid) * s
    for a, b in SWAPPED:
        if a in Z and b in Z:
            xa, xb = X[a].to_numpy(), X[b].to_numpy()
            if a == "upwick":                       # wick against the trade / with the trade
                Z["wick_against"] = np.where(s > 0, xa, xb)
                Z["wick_with"] = np.where(s > 0, xb, xa)
            else:                                   # distance to the level in trade direction (>0 = beyond)
                Z[a + "_fwd"] = np.where(s > 0, xa, -xb)
                Z[a + "_back"] = np.where(s > 0, xb, -xa)
            Z = Z.drop(columns=[a, b])
    Z["side"] = s
    return Z


def resolved_outcome_features(ev: pd.DataFrame, windows=(25, 100), by: str | None = "setup",
                              known_col: str = "t_exit") -> pd.DataFrame:
    """Rolling stats of outcomes RESOLVED strictly before each event's decision time t.
    An outcome is usable at t only if ev[known_col] < t (t_exit = close of the exit bar).
    Shadow outcomes of all candidates (traded or not) are used, so the EA must track
    every candidate virtually.  Leakage test: tests/test_filter_leakage.py."""
    out = pd.DataFrame(index=ev.index)
    groups = [("all", ev.index)] if by is None else list(ev.groupby(by).groups.items())
    for _, idx in groups:
        g = ev.loc[idx]
        order = np.argsort(g[known_col].to_numpy(), kind="stable")
        known = g[known_col].to_numpy()[order]
        win = g["win"].to_numpy(float)[order]
        r = g["r"].to_numpy(float)[order]
        cw, cr = np.r_[0, np.cumsum(win)], np.r_[0, np.cumsum(r)]
        k = np.searchsorted(known, g["t"].to_numpy(), side="left")   # resolved count: known < t
        for w in windows:
            lo = np.maximum(k - w, 0)
            nn = (k - lo).astype(float)
            with np.errstate(invalid="ignore", divide="ignore"):
                out.loc[idx, f"res_win_{w}"] = np.where(nn >= w // 2, (cw[k] - cw[lo]) / nn, np.nan)
                out.loc[idx, f"res_r_{w}"] = np.where(nn >= w // 2, (cr[k] - cr[lo]) / nn, np.nan)
        # staleness: minutes since the most recent resolution
        last = np.where(k > 0, known[np.maximum(k - 1, 0)], np.datetime64("NaT"))
        out.loc[idx, "res_age_min"] = (g["t"].to_numpy() - last) / np.timedelta64(1, "m")
    return out


# ----------------------------------------------------------------------------- weights
def uniqueness(entry_pos: np.ndarray, exit_pos: np.ndarray) -> np.ndarray:
    """Average uniqueness (AFML ch.4.4): u_i = mean over the bars of event i of 1/c_t,
    c_t = number of events alive at bar t. Positions are M1 bar indices (inclusive)."""
    a = np.asarray(entry_pos, np.int64)
    b = np.asarray(exit_pos, np.int64)
    base = a.min()
    a0, b0 = a - base, b - base
    n = int(b0.max()) + 2
    d = np.zeros(n)
    np.add.at(d, a0, 1)
    np.add.at(d, b0 + 1, -1)
    c = np.cumsum(d)[:-1]
    inv = np.where(c > 0, 1.0 / np.maximum(c, 1), 0.0)
    cs = np.r_[0, np.cumsum(inv)]
    return (cs[b0 + 1] - cs[a0]) / (b0 - a0 + 1)


# ----------------------------------------------------------------------------- splits
@dataclass
class Config:
    test_start: str = "2018-01-01"
    test_end: str = "2023-12-31 23:59"
    retrain: str = "QS"              # pandas offset: quarterly retrain + test block
    embargo: pd.Timedelta = pd.Timedelta(days=1)
    cal_months: int = 9              # CAL block (calibrator + threshold), most recent
    es_months: int = 3               # ES block (early stopping), before CAL
    window_years: float | None = None  # None = expanding; else rolling length
    target_per_day: float = 5.5
    thr_mode: str = "rate"           # rate | lcb
    rate_band: tuple = (3.0, 8.0)    # allowed trades/day when thr_mode = lcb
    grade_q: tuple = (0.30, 0.80)    # inside the selected set: < q0 -> C, >= q1 -> A
    calib: str = "isotonic"          # isotonic | platt | none
    use_weights: bool = True
    seed: int = 7
    n_jobs: int = 3
    lgb_params: dict = field(default_factory=lambda: dict(
        n_estimators=2000, learning_rate=0.03, num_leaves=15, min_child_samples=400,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0, verbose=-1))


def folds(cfg: Config):
    starts = pd.date_range(cfg.test_start, cfg.test_end, freq=cfg.retrain)
    ends = list(starts[1:] - pd.Timedelta(minutes=1)) + [pd.Timestamp(cfg.test_end)]
    return list(zip(starts, ends))


def train_mask(ev: pd.DataFrame, test_start, cfg: Config) -> np.ndarray:
    """Purge: label must be resolved before test_start - embargo."""
    m = (ev["t_exit"] < test_start - cfg.embargo).to_numpy()
    if cfg.window_years:
        m = m & (ev["t"] >= test_start - pd.DateOffset(days=int(365.25 * cfg.window_years))).to_numpy()
    return m


def inner_blocks(ev_tr: pd.DataFrame, test_start, cfg: Config):
    """FIT | ES | CAL in time order, each purged from the next by t_exit + embargo."""
    cal_a = test_start - pd.DateOffset(months=cfg.cal_months)
    es_a = cal_a - pd.DateOffset(months=cfg.es_months)
    t, te = ev_tr["t"], ev_tr["t_exit"]
    fit = (te < es_a - cfg.embargo).to_numpy()
    es = ((t >= es_a) & (te < cal_a - cfg.embargo)).to_numpy()
    cal = (t >= cal_a).to_numpy()
    return fit, es, cal


# ----------------------------------------------------------------------------- models
def fit_lgb(X, y, w, Xv, yv, wv, cfg: Config, objective="binary"):
    import lightgbm as lgb
    p = dict(cfg.lgb_params, random_state=cfg.seed, n_jobs=cfg.n_jobs)
    M = lgb.LGBMClassifier if objective == "binary" else lgb.LGBMRegressor
    m = M(**p)
    m.fit(X, y, sample_weight=w, eval_set=[(Xv, yv)], eval_sample_weight=[wv],
          callbacks=[lgb.early_stopping(100, verbose=False)])
    return m


def fit_lr(X, y, w, *_):
    m = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.05, max_iter=2000))
    m.fit(X, y, logisticregression__sample_weight=w)
    return m


def predict(m, X):
    return m.predict_proba(X)[:, 1] if hasattr(m, "predict_proba") else m.predict(X)


class Calibrator:
    def __init__(self, method="isotonic"):
        self.method = method

    def fit(self, s, y):
        s, y = np.asarray(s, float), np.asarray(y, float)
        if self.method == "isotonic":
            self.m = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(s, y)
        elif self.method == "platt":
            self.m = LogisticRegression(C=1e6, max_iter=1000).fit(s.reshape(-1, 1), y)
        return self

    def __call__(self, s):
        s = np.asarray(s, float)
        if self.method == "isotonic":
            return self.m.predict(s)
        if self.method == "platt":
            return self.m.predict_proba(s.reshape(-1, 1))[:, 1]
        return s

    def table(self):
        """Piecewise-linear knots for MQL5 (isotonic): x = raw score, y = p_win."""
        if self.method == "isotonic":
            return pd.DataFrame({"x": self.m.X_thresholds_, "y": self.m.y_thresholds_})
        if self.method == "platt":
            return pd.DataFrame({"a": self.m.coef_.ravel(), "b": self.m.intercept_})
        return pd.DataFrame()


def n_days(t: pd.Series) -> int:
    return max(int(pd.Series(pd.to_datetime(t)).dt.normalize().nunique()), 1)


def day_bootstrap(vals: np.ndarray, days: np.ndarray, stat=np.mean, n=300, seed=0, q=(0.05, 0.95)):
    """Block bootstrap by day: same-day candidates are correlated, resample whole days."""
    rng = np.random.default_rng(seed)
    codes, uniq = pd.factorize(days)
    groups = [np.flatnonzero(codes == i) for i in range(len(uniq))]
    if not groups:
        return np.nan, np.nan
    out = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        idx = np.concatenate([groups[i] for i in pick])
        out.append(stat(vals[idx]))
    return tuple(np.quantile(out, q))


def choose_threshold(p, r, t, cfg: Config) -> float:
    """Threshold on calibrated p chosen on CAL only (never on the test fold).
    rate: tau gives target_per_day on CAL on average (a threshold, not a daily quota).
    lcb : among taus whose CAL rate is in rate_band, maximise the 5% day-bootstrap
          lower bound of mean net R (robust to a lucky spike)."""
    p, r = np.asarray(p), np.asarray(r)
    nd = n_days(t)
    if cfg.thr_mode == "rate":
        k = int(round(cfg.target_per_day * nd))
        k = min(max(k, 1), len(p))
        return float(np.sort(p)[::-1][k - 1])
    days = pd.to_datetime(pd.Series(t)).dt.normalize().to_numpy()
    best, best_tau = -np.inf, None
    for rate in np.arange(cfg.rate_band[0], cfg.rate_band[1] + 1e-9, 0.5):
        k = min(int(round(rate * nd)), len(p))
        tau = float(np.sort(p)[::-1][k - 1])
        sel = p >= tau
        lo, _ = day_bootstrap(r[sel], days[sel], n=200, seed=1)
        if lo > best:
            best, best_tau = lo, tau
    return best_tau


def grade(p, tau, cuts):
    g = np.full(len(p), "", dtype=object)
    g[p >= tau] = "C"
    g[p >= cuts[0]] = "B"
    g[p >= cuts[1]] = "A"
    g[p < tau] = ""
    return g


# ----------------------------------------------------------------------------- walk-forward
def walk_forward(ev: pd.DataFrame, F: pd.DataFrame, cfg: Config, models=("lgb", "lr"),
                 shuffle_control=False, log=print) -> tuple[pd.DataFrame, pd.DataFrame]:
    """ev and F share the same RangeIndex. Returns (oos, fold_table)."""
    rows, outs = [], []
    feats = list(F.columns)
    rng = np.random.default_rng(cfg.seed)
    for a, b in folds(cfg):
        trm = train_mask(ev, a, cfg)
        tem = ((ev["t"] >= a) & (ev["t"] <= b)).to_numpy()
        if tem.sum() == 0:
            continue
        etr, Ftr = ev[trm], F[trm]
        fit, es, cal = inner_blocks(etr, a, cfg)
        w_all = np.ones(trm.sum())
        if cfg.use_weights:
            fe = fit | es
            w_all[fe] = uniqueness(etr["entry_pos"].to_numpy()[fe], etr["exit_pos"].to_numpy()[fe])
            w_all[fe] /= w_all[fe].mean()
        y_tr = etr["win"].to_numpy()
        r_tr = etr["r"].to_numpy()
        if shuffle_control:
            perm = rng.permutation(len(y_tr))
            y_tr, r_tr = y_tr[perm], r_tr[perm]
        o = ev.loc[tem, ["event_id", "t", "setup", "side", "win", "r"]].copy()
        o["fold"] = str(a.date())
        for mname in models:
            Xf, Xe, Xc, Xt = Ftr[fit], Ftr[es], Ftr[cal], F[tem]
            if mname == "lgb":
                m = fit_lgb(Xf, y_tr[fit], w_all[fit], Xe, y_tr[es], w_all[es], cfg)
            elif mname == "lgb_reg":
                m = fit_lgb(Xf, np.clip(r_tr[fit], -1.5, 1.5), w_all[fit], Xe, np.clip(r_tr[es], -1.5, 1.5),
                            w_all[es], cfg, objective="regression")
            else:
                m = fit_lr(Xf, y_tr[fit], w_all[fit])
            s_cal, s_te = predict(m, Xc), predict(m, Xt)
            if mname == "lgb_reg":            # ranks by predicted R; "p" = isotonic P(win | score)
                cb = Calibrator("isotonic").fit(s_cal, y_tr[cal])
            else:
                cb = Calibrator(cfg.calib).fit(s_cal, y_tr[cal])
            p_cal, p_te = cb(s_cal), cb(s_te)
            # ---- everything below uses CAL only; test labels untouched
            if mname == "lgb_reg":            # threshold on the continuous score (isotonic has ties)
                tau = choose_threshold(s_cal, r_tr[cal], etr["t"][cal], cfg)
                sel_cal, sel_te = s_cal >= tau, s_te >= tau
                cuts = np.quantile(s_cal[sel_cal], cfg.grade_q)
                g = grade(s_te, tau, cuts)
            else:
                tau = choose_threshold(p_cal + 1e-9 * s_cal, r_tr[cal], etr["t"][cal], cfg)
                key_cal, key_te = p_cal + 1e-9 * s_cal, p_te + 1e-9 * s_te   # tie-break by raw score
                sel_cal, sel_te = key_cal >= tau, key_te >= tau
                cuts = np.quantile(key_cal[sel_cal], cfg.grade_q)
                g = grade(key_te, tau, cuts)
            o[f"s_{mname}"], o[f"p_{mname}"], o[f"sel_{mname}"], o[f"grade_{mname}"] = s_te, p_te, sel_te, g
            yt = o["win"].to_numpy()
            rows.append({
                "fold": str(a.date()), "model": mname, "n_fit": int(fit.sum()), "n_es": int(es.sum()),
                "n_cal": int(cal.sum()), "n_test": int(tem.sum()),
                "best_iter": getattr(m, "best_iteration_", np.nan), "tau": tau,
                "rate_cal": sel_cal.sum() / n_days(etr["t"][cal]), "rate_test": sel_te.sum() / n_days(o["t"]),
                "auc_test": roc_auc_score(yt, s_te) if len(np.unique(yt)) > 1 else np.nan,
                "win_cal_sel": y_tr[cal][sel_cal].mean(), "r_cal_sel": r_tr[cal][sel_cal].mean(),
                "win_test_sel": yt[sel_te].mean() if sel_te.any() else np.nan,
                "r_test_sel": o["r"].to_numpy()[sel_te].mean() if sel_te.any() else np.nan,
                "win_test_all": yt.mean(), "r_test_all": o["r"].mean(),
            })
            log(f"{a.date()} {mname:7s} fit {fit.sum():6d} cal {cal.sum():6d} test {tem.sum():5d} "
                f"AUC {rows[-1]['auc_test']:.3f} rate {rows[-1]['rate_cal']:.1f}->{rows[-1]['rate_test']:.1f}/d "
                f"win {rows[-1]['win_test_sel']:.3f} r {rows[-1]['r_test_sel']:+.3f} (all {rows[-1]['r_test_all']:+.3f})")
        outs.append(o)
    return pd.concat(outs, ignore_index=True), pd.DataFrame(rows)


# ----------------------------------------------------------------------------- reports
def summarize(o: pd.DataFrame, sel: np.ndarray) -> dict:
    r, w = o["r"].to_numpy()[sel], o["win"].to_numpy()[sel]
    days = o["t"].dt.normalize().to_numpy()
    all_days = o["t"].dt.normalize().nunique()
    gp, gl = r[r > 0].sum(), -r[r < 0].sum()
    lo, hi = day_bootstrap(r, days[sel]) if sel.sum() > 30 else (np.nan, np.nan)
    wl, wh = day_bootstrap(w.astype(float), days[sel]) if sel.sum() > 30 else (np.nan, np.nan)
    per_day = pd.Series(sel, index=days).groupby(level=0).sum()
    return {"n": int(sel.sum()), "per_day": sel.sum() / all_days, "zero_days": float((per_day == 0).mean()),
            "win": w.mean() if len(w) else np.nan, "win_lo": wl, "win_hi": wh,
            "mean_r": r.mean() if len(r) else np.nan, "r_lo": lo, "r_hi": hi,
            "pf": gp / gl if gl > 0 else np.nan}


def ece(p, y, bins=10):
    p, y = np.asarray(p), np.asarray(y)
    q = np.quantile(p, np.linspace(0, 1, bins + 1))
    idx = np.clip(np.searchsorted(q, p, side="right") - 1, 0, bins - 1)
    e = 0.0
    for i in range(bins):
        m = idx == i
        if m.any():
            e += m.mean() * abs(p[m].mean() - y[m].mean())
    return e


def calib_z(p, y, window=150):
    """Rolling calibration z-score of realised wins vs predicted p over the last
    `window` selected trades: z = (sum y - sum p) / sqrt(sum p(1-p))."""
    p, y = pd.Series(np.asarray(p, float)), pd.Series(np.asarray(y, float))
    num = (y - p).rolling(window).sum()
    den = np.sqrt((p * (1 - p)).rolling(window).sum())
    return (num / den).to_numpy()


def calib_z_by_day(t, p, y, window_days=20):
    """Kill-switch statistic, day-clustered (same-day trades are correlated:
    design effect ~2.8 in the prototype). For each trading day d:
      z_d = sum_{last W days} (y - p) / sqrt(sum_{last W days} (sum_day (y - p))^2)
    Returns a Series indexed by day. Rule (DESIGN.md): warn z < -2, stop z < -3."""
    df = pd.DataFrame({"d": pd.to_datetime(pd.Series(t)).dt.normalize().to_numpy(),
                       "e": np.asarray(y, float) - np.asarray(p, float)})
    e = df.groupby("d")["e"].sum()
    return e.rolling(window_days).sum() / np.sqrt((e ** 2).rolling(window_days).sum())
