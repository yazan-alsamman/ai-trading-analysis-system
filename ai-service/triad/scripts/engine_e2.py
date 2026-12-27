"""Engine phase E2 — the full engine on development data (gold, 2016 → 2026-01-09). docs/ENGINE_DESIGN.md §2–3 (v2.1).

Pipeline: all families → cool-down → one row per event (+ minute block) → context + block + level map + short range +
walk-forward daily range forecast → Template A labels (Raw costs) → walk-forward LightGBM, 3-seed average score.
Threshold fixed on OOS 2019–22 = the stricter of (a) ≈ 2.5 candidate trades per trading day and (b) isotonic
expected net R ≥ +0.05R; top fifth of the selected at 2×. Engine book at 0.5R next to frozen v1.2:
≤ 3 engine positions; engine signal dropped if v1.2 trades the same minute & direction or if it opposes any open
position (either book); max 4 engine signals per day.

Gates (fixed in the design): in OOS and VALID the combined book (v1.2 + engine 0.5R) beats v1.2 alone on
return ÷ max DD; engine-only trades positive in both; engine-only day-clustered t ≥ 2 in OOS; the engine beats a
context-only null (same pipeline without the event block, on random minutes matched by hour); cost level that
will be traded; delay stress reported.
"""
import pickle
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from scipy.stats import norm
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import Ridge

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS, CostModel
from tsr.daily import build_daily
from tsr.data import load_bars
from tsr.engine.events import Ctx, all_events
from tsr.engine.features import add_range_arrays, context_features, row_features
from tsr.engine.label import template_a
from tsr.engine.points import cooldown, event_rows
from tsr.features import context_arrays

T0 = time.time()
OUT = config.DATA / "engine"
OUT.mkdir(exist_ok=True)
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
STANDARD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)   # ≈ 0.33 typical spread, no commission
bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal, gi["round_step"])
arr = add_range_arrays(context_arrays(bars, ctx.lv), bars)
SEEDS = (0, 1, 2)
TARGET_PER_DAY, MIN_EXP_R, ENGINE_SIZE, MAX_PER_DAY = 2.5, 0.05, 0.5, 4
log = []


def note(s):
    log.append(s)
    print(f"[{time.time() - T0:5.0f}s] {s}", flush=True)


# ------------------------------------------------------------------ daily range forecast, walk-forward by year
D = build_daily(bars, ctx.lv, arr, cal)
h_, l_ = bars.high.to_numpy(), bars.low.to_numpy()
D["y"] = np.log(np.array([(h_[i + 1:x + 1].max() - l_[i + 1:x + 1].min()) for i, x in zip(D.i, D.x)]) / D.atr_d1)
VF = [c for c in D.columns if c not in ("day", "i", "x", "ts", "move_atr", "dir_up", "trend_day", "atr_d1", "atr_h1", "y")]
D["year"] = D.ts.dt.year
vol_fc = pd.Series(np.nan, index=pd.to_datetime(D.day))
for Y in range(2018, 2027):
    tr, te = (D.year < Y).to_numpy(), (D.year == Y).to_numpy()
    if tr.sum() < 300 or te.sum() == 0:
        continue
    Xv = D[VF].astype(float)
    med = Xv[tr].median()
    mu, sd = Xv[tr].fillna(med).mean(), Xv[tr].fillna(med).std().replace(0, 1)
    r = Ridge(alpha=10).fit((Xv[tr].fillna(med) - mu) / sd, D.y[tr])
    vol_fc.iloc[np.flatnonzero(te)] = r.predict((Xv[te].fillna(med) - mu) / sd)
note(f"daily range forecast: {vol_fc.notna().sum()} days")


def add_vol(X, i):
    day = pd.to_datetime(ctx.day[i])
    v = vol_fc.reindex(day).to_numpy()
    X["vol_fc_day"] = np.where(ctx.mins[i] >= 480, v, np.nan)       # known from 01:59 NY
    return X


# ------------------------------------------------------------------ rows, features, labels (engine)
ev = cooldown(all_events(ctx), bars.index)
rows = event_rows(ev, ctx.day)
X = add_vol(row_features(arr, rows), rows.i.to_numpy())
t = template_a(bars, cal, RAW, rows.i.to_numpy(), rows.side.to_numpy(), ctx.atr_h1, ctx.day)
k = t.filled.to_numpy()
t, X, rows = t[k].reset_index(drop=True), X[k].reset_index(drop=True), rows[k].reset_index(drop=True)
note(f"engine rows: {len(t):,} (events after cool-down {len(ev):,})")


def wf_ensemble(t, X):
    ps = []
    for s in SEEDS:
        pl.PARAMS["random_state"] = s
        p, _ = pl.walk_forward(t, X)
        ps.append(p)
    pl.PARAMS.pop("random_state", None)
    return np.mean(ps, axis=0)


t["p"] = wf_ensemble(t, X)
note("engine walk-forward done")

OOS = (t.period == "OOS 2019-22").to_numpy()
oos_days = pd.Series(bars.index[t.sig_i[OOS]]).dt.normalize().nunique()


def threshold(t, oos_mask, n_days):
    """stricter of (a) ≈ TARGET_PER_DAY candidate (minute, side) per day and (b) isotonic E[R] ≥ MIN_EXP_R (OOS)."""
    o = t[oos_mask & np.isfinite(t.p)]
    best = o.groupby(["entry_idx", "side"]).p.max().sort_values(ascending=False).to_numpy()
    n_target = int(TARGET_PER_DAY * n_days)
    thr_a = best[min(n_target, len(best) - 1)]
    iso = IsotonicRegression(out_of_bounds="clip").fit(o.p, o.r)
    grid = np.sort(o.p.unique())
    fit = iso.predict(grid)
    ok = np.flatnonzero(fit >= MIN_EXP_R)
    thr_b = grid[ok[0]] if len(ok) else np.inf
    thr = max(thr_a, thr_b)
    sel = best[best >= thr]
    thr2 = np.quantile(sel, 0.8) if len(sel) else np.inf
    return thr, thr2, thr_a, thr_b, iso


thr, thr2, thr_a, thr_b, iso = threshold(t, OOS, oos_days)
note(f"threshold: a(2.5/day)={thr_a:.4f} b(E[R]≥0.05)={thr_b:.4f} → {thr:.4f}; 2× above {thr2:.4f}")

# ------------------------------------------------------------------ v1.2 frozen book (default seed, as validated)
t12, X12 = pl.build_trades(bars, cal, RAW, gi["round_step"], k=1.5)
p12, _ = pl.walk_forward(t12, X12)
ref12 = p12[(t12.period == "OOS 2019-22").to_numpy() & np.isfinite(p12)]
v12 = pl.apply_v12(t12, p12, ref12, bars, RAW)
v12 = v12[v12.period != "train-only"].reset_index(drop=True)
note(f"v1.2 book: {len(v12)} trades")


def engine_book(t, thr, thr2, v12):
    c = t[(t.p >= thr) & (t.period != "train-only")].sort_values(["entry_idx", "p"], ascending=[True, False])
    c = c.drop_duplicates(["entry_idx", "side"])
    v_e, v_x, v_s = v12.entry_idx.to_numpy(), v12.exit_idx.to_numpy(), v12.side.to_numpy()
    v_key = set(zip(v_e, v_s))
    open_e, taken, per_day = [], [], {}
    for r in c.itertuples():
        e = r.entry_idx
        if (e, r.side) in v_key:
            continue
        m = (v_e <= e) & (v_x >= e)
        if (v_s[m] != r.side).any():
            continue
        open_e = [p for p in open_e if p[1] >= e]
        if len(open_e) >= 3 or any(p[2] != r.side for p in open_e):
            continue
        d = bars.index[e].normalize()
        if per_day.get(d, 0) >= MAX_PER_DAY:
            continue
        per_day[d] = per_day.get(d, 0) + 1
        open_e.append((e, r.exit_idx, r.side))
        taken.append(r.Index)
    b = t.loc[taken].copy()
    b["w"] = np.where(b.p >= thr2, 2.0, 1.0) * ENGINE_SIZE
    b["pnl"] = b.w * b.r
    return b


eng = engine_book(t, thr, thr2, v12)
note(f"engine book: {len(eng)} trades")


def curve_stats(trades, label):
    out = []
    for per, g in trades.groupby("period"):
        daily = g.groupby(g.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = daily.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out.append({"book": label, "period": per, "trades": len(g), "total_R": g.pnl.sum(), "max_dd_R": dd,
                    "ret_over_dd": g.pnl.sum() / abs(dd) if dd < 0 else np.inf,
                    "R_per_risk": g.pnl.sum() / g.w.sum(), "flat_avg_r": g.r.mean()})
    return out


def day_t(g):
    d = g.groupby(g.entry_time.dt.normalize()).r.sum()
    return d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if len(d) > 2 else np.nan


comb = pd.concat([v12[["entry_time", "period", "pnl", "w", "r"]], eng[["entry_time", "period", "pnl", "w", "r"]]])
S = pd.DataFrame(curve_stats(v12, "v1.2 alone") + curve_stats(eng, "engine only (0.5R)") +
                 curve_stats(comb, "v1.2 + engine"))
tvals = {per: day_t(g) for per, g in eng.groupby("period")}

# ------------------------------------------------------------------ context-only null on random minutes
rng = np.random.default_rng(42)
elig = np.flatnonzero((ctx.mins >= 30) & (ctx.mins < 1320) & np.isfinite(ctx.atr_h1))
hrs = ctx.mins // 60
want = pd.Series(hrs[rows.i.to_numpy()]).value_counts()
pick = []
for hh, n in want.items():
    pool = elig[hrs[elig] == hh]
    pick.append(rng.choice(pool, size=min(n, len(pool)), replace=False))
ni = np.sort(np.concatenate(pick))
ns = rng.choice([-1, 1], size=len(ni))
Xn = add_vol(context_features(arr, ni, ns), ni)
tn = template_a(bars, cal, RAW, ni, ns, ctx.atr_h1, ctx.day)
k = tn.filled.to_numpy()
tn, Xn = tn[k].reset_index(drop=True), Xn[k].reset_index(drop=True)
tn["p"] = wf_ensemble(tn, Xn)
OOSn = (tn.period == "OOS 2019-22").to_numpy()
thr_n, thr2_n, *_ = threshold(tn, OOSn, oos_days)
null = engine_book(tn, thr_n, thr2_n, v12)
S = pd.concat([S, pd.DataFrame(curve_stats(null, "context-only null (0.5R)"))])
note(f"context-only null: {len(null)} trades")

# ------------------------------------------------------------------ bootstrap, deflated Sharpe
boot = {}
for per, g in eng.groupby("period"):
    d = g.groupby(g.entry_time.dt.normalize()).r.sum().to_numpy()
    n_tr = len(g)
    ms = [rng.choice(d, size=len(d), replace=True).sum() / n_tr for _ in range(2000)]
    boot[per] = (np.percentile(ms, 2.5), np.percentile(ms, 97.5))
N_TRIALS = 400                                   # rough cumulative count of tested variants in RESEARCH_LOG
dsr = {}
for per, g in eng.groupby("period"):
    d = g.groupby(g.entry_time.dt.normalize()).r.sum()
    sr = d.mean() / d.std(ddof=1)
    T = len(d)
    sk, ku = d.skew(), d.kurt() + 3
    g_ = 0.5772
    sr0 = np.sqrt(1 / T) * ((1 - g_) * norm.ppf(1 - 1 / N_TRIALS) + g_ * norm.ppf(1 - 1 / (N_TRIALS * np.e)))
    dsr[per] = norm.cdf((sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2))

# ------------------------------------------------------------------ Standard costs and entry delay (re-simulate)
def resim(trades, cost, delay=0):
    i = trades.sig_i.to_numpy() + delay
    r = template_a(bars, cal, cost, i, trades.side.to_numpy(), np.r_[ctx.atr_h1], ctx.day)
    out = trades[["period", "w"]].copy()
    out["r"] = r.r.to_numpy()
    out["pnl"] = out.w * out.r
    out["entry_time"] = r.entry_time.to_numpy()
    return out.dropna(subset=["r"])


v12s = v12.copy()
v12s["sig_i"] = bars.index.searchsorted(v12s.entry_time) - 1
stress = []
for lab, cost, dl in (("Standard costs", STANDARD, 0), ("Raw, entry +1 bar", RAW, 1), ("Raw, entry +2 bars", RAW, 2)):
    a, b = resim(v12s, cost, dl), resim(eng, cost, dl)
    stress += curve_stats(a, f"v1.2 — {lab}") + curve_stats(b, f"engine — {lab}") + \
        curve_stats(pd.concat([a, b]), f"v1.2 + engine — {lab}")
STRESS = pd.DataFrame(stress)

# ------------------------------------------------------------------ informational
dv = v12.groupby(v12.entry_time.dt.normalize()).pnl.sum()
de = eng.groupby(eng.entry_time.dt.normalize()).pnl.sum()
corr = {per: pd.concat([dv, de], axis=1).fillna(0).loc[lambda x: (x.index < pd.Timestamp("2023-01-01", tz="UTC")) ==
                                                         (per == "OOS 2019-22")].corr().iloc[0, 1]
        for per in ("OOS 2019-22", "VALID 2023-26")}
o = t[OOS].copy()
o["band"] = pd.qcut(o.p.rank(pct=True), [0, .5, .8, .9, .95, .975, .99, 1.0],
                    labels=["0-50%", "50-80%", "80-90%", "90-95%", "95-97.5%", "97.5-99%", "top 1%"])
bands = o.groupby("band", observed=True).agg(rows=("r", "size"), avg_r=("r", "mean"))
from tsr.engine.points import FAMILY_CODE  # noqa: E402
inv = {v: k for k, v in FAMILY_CODE.items()}
fam = eng.join(rows[["row_family"]], how="left").assign(family=lambda x: x.row_family.map(inv)) \
    .groupby(["period", "family"]).agg(trades=("r", "size"), avg_r=("r", "mean")).reset_index()

# ------------------------------------------------------------------ gates
def g(book, per, col):
    return S[(S.book == book) & (S.period == per)][col].iloc[0]


gates = {}
for per in ("OOS 2019-22", "VALID 2023-26"):
    gates[f"{per}: combined ret÷DD > v1.2"] = g("v1.2 + engine", per, "ret_over_dd") > g("v1.2 alone", per, "ret_over_dd")
    gates[f"{per}: engine-only trades positive"] = g("engine only (0.5R)", per, "flat_avg_r") > 0
    gates[f"{per}: engine beats context-only null"] = g("engine only (0.5R)", per, "R_per_risk") > \
        g("context-only null (0.5R)", per, "R_per_risk")
gates["OOS 2019-22: engine-only day-clustered t ≥ 2"] = tvals.get("OOS 2019-22", 0) >= 2
G = pd.DataFrame({"gate": list(gates), "pass": list(gates.values())})
days_per = {per: g_.entry_time.dt.normalize().nunique() for per, g_ in eng.groupby("period")}

md = ["# Engine E2 — full engine on development data (gold)\n", __doc__.replace("\n", "  \n"),
      "## Run notes\n", "  \n".join(log), "\n## Books (Raw costs)\n", S.round(3).to_markdown(index=False),
      f"\nEngine-only day-clustered t: { {k: round(v, 2) for k, v in tvals.items()} }; "
      f"bootstrap 95% CI of R per trade (day blocks): { {k: tuple(round(x, 3) for x in v) for k, v in boot.items()} }; "
      f"deflated Sharpe (N={N_TRIALS} trials): { {k: round(v, 3) for k, v in dsr.items()} }.  ",
      f"Daily PnL correlation engine vs v1.2: { {k: round(v, 3) for k, v in corr.items()} }.\n",
      "## Gates\n", G.to_markdown(index=False),
      f"\n**E2 {'PASS' if G['pass'].all() else 'FAIL'}** (all gates must pass; costs and delay below are reported).\n",
      "## Stress: Standard costs and entry delay\n", STRESS.round(3).to_markdown(index=False),
      "\n## OOS 2019–22: net R by score band (all engine rows)\n", bands.round(3).to_markdown(),
      "\n## Engine trades by the family of the selected row\n", fam.round(3).to_markdown(index=False)]
(config.REPORTS / "engine_e2.md").write_text("\n".join(md), encoding="utf-8")
with open(OUT / "e2_state.pkl", "wb") as f:
    pickle.dump({"thr": thr, "thr2": thr2, "thr_a": thr_a, "thr_b": thr_b, "eng": eng, "S": S, "gates": gates}, f)
print("\n".join(md[4:]))
