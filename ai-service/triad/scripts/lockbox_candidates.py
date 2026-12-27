"""ONE-SHOT 2026 tests of the four gold candidates. Each is marked used after it runs. Do not re-run after changes.

Pre-registered before seeing any 2026 result for these candidates (2026-11-23).
Period: entries 2026-01-10 → end of the gold data (2026-11-05). Gold FxPro Raw costs; gold swap where held overnight.
Models (where used) are trained on ALL dev events (entries before 2026-01-10); thresholds are percentiles of the
walk-forward OOS scores 2019–2025 (same rule as the earlier lockbox tests). Book: up to 3 open positions.

1 COMPRESS-BO   NR7 / narrow week (NR4) / ATR5÷ATR20 ≤ 0.75 → first M1 close beyond the prior day's (week's) range,
                one per day; SL 1×H1 ATR, TP 1.5R, exit ≤ 48h.                      PASS: avg R > 0 and max DD ≥ −16R
2 VP-ACC v2     3 consecutive M30 closes outside the 3-day composite value area → continue; model top 25%;
                SL 2×H1 ATR, no TP, 5 min before USD high news / 16:55 NY.          PASS: avg R > 0 and max DD ≥ −19R
3 GOLD SWING    Donchian 55 long, SMA50 > SMA200, stop 2×daily ATR, exit after 15 days. PASS: avg R > 0 and max DD ≥ −9R
4 INTRA-POOL    batch-4 intraday events pooled, model top 2%, v1.2 exits (SL 1.5×H1 ATR, no TP, news / 16:55).
                                                                                      PASS: avg R > 0 and max DD ≥ −30R
"""
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels, htf_atr
from tsr.pipeline import PARAMS, trades_from_events, walk_forward
from tsr.portfolio import run_portfolio
from tsr.profile import day_profiles
from tsr.swing import day_closes, donchian_regime

CUT = pd.Timestamp(config.LOCKBOX_START)
cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
cal = cal.drop_duplicates("value_id").sort_values("ts")
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD", allow_lockbox=True)
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
idx = bars.index
c = bars.close.to_numpy()
hours = (mins >= 30) & (mins < 22 * 60)
RESULTS = {}


def book_stats(name: str, t: pd.DataFrame, dd_limit: float) -> pd.DataFrame:
    t = t[t.entry_time >= CUT].copy()
    t["period"] = "2026"
    if "p_raw" not in t:
        t["p_raw"] = 0.0
    d = run_portfolio(t, bars, cost, 3, "any") if len(t) else t
    eq = d.r.cumsum().to_numpy() if len(d) else np.array([0.0])
    dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(d) else 0.0
    avg = float(d.r.mean()) if len(d) else float("nan")
    RESULTS[name] = {"verdict": "PASS" if (len(d) > 0 and avg > 0 and dd >= dd_limit) else "FAIL",
                     "trades": int(len(d)), "avg_r": avg, "total_R": float(d.r.sum()) if len(d) else 0.0,
                     "max_dd_R": dd, "dd_limit": dd_limit, "win_rate": float((d.r > 0).mean()) if len(d) else float("nan"),
                     "t": float(d.r.mean() / d.r.std(ddof=1) * np.sqrt(len(d))) if len(d) > 2 else float("nan")}
    return d


def mark(name: str) -> bool:
    f = config.LOCKBOX_DIR / f"USED_cand_{name}.json"
    if f.exists():
        print(f"{name}: already used → skipped")
        return False
    return True


def seal(name: str):
    (config.LOCKBOX_DIR / f"USED_cand_{name}.json").write_text(
        json.dumps({"used_at": datetime.now(timezone.utc).isoformat(), **RESULTS[name]}, indent=1))


def wf_ref(t: pd.DataFrame, X: pd.DataFrame) -> np.ndarray:
    dev = (t.entry_time < CUT).to_numpy()
    p, _ = walk_forward(t[dev].reset_index(drop=True), X[dev].reset_index(drop=True))
    td = t[dev].reset_index(drop=True)
    return p[(td.entry_time < pd.Timestamp("2026-01-01", tz="UTC")).to_numpy() & np.isfinite(p)]


monthly = {}
# ---------------- 1 COMPRESS-BO
if mark("COMPRESS"):
    g = bars.groupby(day)
    D = pd.DataFrame({"h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
    D["rng"] = D.h - D.l
    pc = D.c.shift()
    tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
    D["nr7"] = D.rng == D.rng.rolling(7).min()
    D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
    P = D.shift(1)
    gw = bars.groupby(week)
    W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
    W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
    PW = W.shift(1)
    ph, pl = P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy()

    def brk(hi, lo, active, grp):
        up, dn = active & (c > hi), active & (c < lo)
        ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
        ev["g"] = grp[ev.i.to_numpy()]
        return ev.sort_values("i").drop_duplicates("g")[["i", "s"]]
    ev = pd.concat([brk(ph, pl, hours & (P.nr7.reindex(day).to_numpy() == True), day),  # noqa: E712
                    brk(PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(),
                        hours & (PW.nr4.reindex(week).to_numpy() == True), week),  # noqa: E712
                    brk(ph, pl, hours & (P.volc.reindex(day).to_numpy() == True), day)]).sort_values("i")  # noqa: E712
    ev["d"] = day[ev.i.to_numpy()]
    ev = ev.drop_duplicates("d")
    si, side = ev.i.to_numpy(), ev.s.to_numpy()
    si, side = si[si < len(c) - 2], side[si < len(c) - 2]
    o = pd.DataFrame({"ts": idx[si], "side": side, "entry_type": "market", "sl_dist": atr[si], "tp_r": 1.5,
                      "force_exit_ts": idx[si] + pd.Timedelta(hours=48)})
    t = simulate(bars, o, cost)
    t = apply_swap(t[t.filled], -6.3, 1.6)
    d = book_stats("COMPRESS", t, -16.0)
    monthly["COMPRESS"] = d.groupby(d.entry_time.dt.strftime("%m")).r.sum()
    seal("COMPRESS")

# ---------------- 2 VP-ACC v2
if mark("VPACC2"):
    PROF = day_profiles(bars, day, 3)
    m30 = bars.resample("30min", label="left", closed="left").agg({"close": "last"}).dropna()
    li = idx.searchsorted(m30.index + pd.Timedelta(minutes=30)) - 1
    ok = (li > 0) & (li < len(c) - 2)
    m30, li = m30[ok], li[ok]
    d30, c30 = day[li], m30.close.to_numpy()
    vah = np.array([PROF[x]["vah"] if x in PROF else np.nan for x in d30])
    val = np.array([PROF[x]["val"] if x in PROF else np.nan for x in d30])
    poc = np.array([PROF[x]["poc"] if x in PROF else np.nan for x in d30])
    pos = np.select([c30 > vah, c30 < val], [1, -1], 0)
    run = pos != 0
    for j in (1, 2):
        run &= np.r_[[False] * j, (pos[j:] == pos[:-j]) & (d30[j:] == d30[:-j])]
    df = pd.DataFrame({"j": np.flatnonzero(run), "s": pos[run], "d": d30[run]}).drop_duplicates(["d", "s"])
    j = df.j.to_numpy()
    ev = pd.DataFrame({"i": li[j], "kind": np.where(df.s > 0, "break_up", "break_down"),
                       "level": np.where(df.s > 0, vah[j], val[j]), "group": "VPACC", "level_col": "VPACC",
                       "va_width": (vah - val)[j], "dist_poc": np.abs(c30[j] - poc[j])})
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=2.0)
    a_sig = t.sl_dist.to_numpy() / 2.0
    X["va_width_atr"] = t.va_width.to_numpy() / a_sig
    X["dist_poc_atr"] = t.dist_poc.to_numpy() / a_sig
    thr = np.quantile(wf_ref(t, X), 0.75)
    dev = (t.entry_time < CUT).to_numpy()
    model = LGBMClassifier(**PARAMS).fit(X[dev], (t.r[dev] > 0).astype(int))
    t["p_raw"] = model.predict_proba(X)[:, 1]
    d = book_stats("VPACC2", t[t.p_raw >= thr], -19.0)
    monthly["VPACC2"] = d.groupby(d.entry_time.dt.strftime("%m")).r.sum()
    seal("VPACC2")

# ---------------- 3 GOLD SWING (Donchian 55 long)
if mark("GOLDSWING"):
    dd_ = day_closes(bars, lv)
    o = donchian_regime(dd_, 55, 15, 2.0, "cross", False)
    t = simulate(bars, o, cost)
    t = apply_swap(t[t.filled], -6.3, 1.6)
    d = book_stats("GOLDSWING", t, -9.0)
    monthly["GOLDSWING"] = d.groupby(d.entry_time.dt.strftime("%m")).r.sum() if len(d) else pd.Series(dtype=float)
    seal("GOLDSWING")

# ---------------- 4 INTRA-POOL top 2%
if mark("INTRAPOOL"):
    src = open("scripts/screen_batch4.py", encoding="utf-8").read().split("v = pd.read_parquet")[0]
    src = src.replace('bars = load_bars("XAUUSD")', 'bars = load_bars("XAUUSD", allow_lockbox=True)')
    ns = {}
    exec(compile(src, "screen_batch4", "exec"), ns)
    SIG = ns["SIG"]
    keep = [k for k in SIG if not k.startswith(("D (contrast)", "H MICRO ROUND $5"))]
    fam = {k: n for n, k in enumerate(keep)}
    parts = [pd.DataFrame({"i": np.asarray(SIG[k][0], dtype=int), "side": np.asarray(SIG[k][1], dtype=int), "fam": fam[k]})
             for k in keep]
    E = pd.concat(parts).query("side != 0")
    E = E[(E.i > 0) & (E.i < len(c) - 2)].sort_values(["i", "fam"]).drop_duplicates("i")
    ev = pd.DataFrame({"i": E.i.to_numpy(), "kind": np.where(E.side > 0, "break_up", "break_down"),
                       "level": c[E.i.to_numpy()], "group": "POOL", "level_col": "POOL", "fam": E.fam.to_numpy()})
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=1.5)
    X["fam"] = t.fam.to_numpy()
    thr = np.quantile(wf_ref(t, X), 0.98)
    dev = (t.entry_time < CUT).to_numpy()
    model = LGBMClassifier(**PARAMS).fit(X[dev], (t.r[dev] > 0).astype(int))
    t["p_raw"] = model.predict_proba(X)[:, 1]
    d = book_stats("INTRAPOOL", t[t.p_raw >= thr], -30.0)
    monthly["INTRAPOOL"] = d.groupby(d.entry_time.dt.strftime("%m")).r.sum()
    seal("INTRAPOOL")

res = pd.DataFrame(RESULTS).T
md = ["# 2026 one-shot tests of the four gold candidates\n",
      "Pre-registered PASS: avg R per trade > 0 and max drawdown within each candidate's limit.\n",
      res.to_markdown(), "\n## R by month (2026)\n", pd.DataFrame(monthly).round(2).to_markdown()]
(config.REPORTS / "lockbox_candidates.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
