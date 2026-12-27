"""Ranking study for LEVELS candidates. Plan: RANK_PLAN.md (frozen, sha in RANK_PLAN.sha256). Descriptive, not a trial.
    D:/trading_senior/.venv/Scripts/python.exe research/rank/rank_study.py
Data to 2026-06-30 only (HOLDOUT and later untouched).
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRanker

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
sys.path.insert(0, os.path.join(HERE, "..", "cands"))
from run_t4 import COST, CUT  # noqa: E402
from screen_p3 import drv, z5  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.levels import build_levels  # noqa: E402
from tsr.pipeline import PARAMS, build_trades  # noqa: E402

OUT = os.path.join(HERE, "out")
PER = {"OLD 2019-23": ("2019-01-01", "2024-01-01"), "RECENT 2024-26H1": ("2024-01-01", "2026-07-01")}
LVCOLS = ["pdh", "pdl", "pwh", "pwl", "ash", "asl", "h4h", "h4l", "rnd_up", "rnd_dn"]
NEW = ["eu_dir", "ag_dir", "confl", "same_before"]
TOPS = (0.02, 0.05, 0.10, 0.20)
ARMS = {"R0": ("clf", "base", "C"), "R1": ("rank", "base", "Q"), "R2": ("clf", "new", "C"), "R3": ("rank", "new", "Q"),
        "R4": ("clf", "base", "T1")}


def tday(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def new_features(t, bars):
    si = t.sig_i.to_numpy()
    s = t.side.to_numpy()
    _, zeu = z5(drv("EURUSD", bars.index)); _, zag = z5(drv("SILVER", bars.index))
    f = pd.DataFrame(index=t.index)
    f["eu_dir"] = s * zeu[si]            # EURUSD up = USD weak = gold up
    f["ag_dir"] = s * zag[si]
    lv = build_levels(bars, round_step=25.0)[LVCOLS].to_numpy("float64")[si]
    atr = t.sl_dist.to_numpy() / 1.5
    near = np.abs(lv - t.level.to_numpy()[:, None]) <= 0.25 * atr[:, None]
    own = np.array([[c == lc for c in LVCOLS] for lc in t.level_col.to_numpy()])
    f["confl"] = (near & ~own & np.isfinite(lv)).sum(axis=1)
    order = t.sort_values("entry_time").index
    f.loc[order, "same_before"] = t.loc[order].groupby(["day", "side"]).cumcount().to_numpy()
    return f


def periods_year():
    return [(pd.Timestamp(f"{y}-01-01", tz="UTC"), min(pd.Timestamp(f"{y + 1}-01-01", tz="UTC"), CUT)) for y in range(2018, 2027)]


def fit_arm(t, X, kind, label):
    if label == "C":
        y = (t.r > 0).astype(int).to_numpy()
    elif label == "T1":
        y = (t.mfe_r >= 1.0).astype(int).to_numpy()          # reached +1R before the stop / forced exit
    else:
        pct = t.groupby("tday").r.rank(pct=True).to_numpy()
        y = np.clip(np.floor(pct * 5 - 1e-9), 0, 4).astype(int)  # 5 grades within the day
    p = np.full(len(t), np.nan)
    for s, e in periods_year():
        tr = ((t.entry_time < s) & (t.exit_time < s)).to_numpy()
        te = ((t.entry_time >= s) & (t.entry_time < e)).to_numpy()
        if not te.any():
            continue
        if kind == "clf":
            p[te] = LGBMClassifier(**PARAMS).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        else:
            idx = np.flatnonzero(tr)
            idx = idx[np.argsort(t.tday.to_numpy()[idx], kind="stable")]
            grp = pd.Series(t.tday.to_numpy()[idx]).value_counts(sort=False).reindex(pd.unique(t.tday.to_numpy()[idx])).to_numpy()
            m = LGBMRanker(**PARAMS, objective="lambdarank").fit(X.iloc[idx], y[idx], group=grp)
            p[te] = m.predict(X[te])
    return p


def causal_top(t, p, q):
    """month M: keep scores >= the (1-q) quantile of OOS scores in the 12 months before M."""
    keep = np.zeros(len(t), bool)
    et = t.entry_time
    for s in pd.date_range(pd.Timestamp("2019-01-01", tz="UTC"), CUT, freq="MS"):
        e = s + pd.DateOffset(months=1)
        ref = p[((et >= s - pd.DateOffset(months=12)) & (et < s)).to_numpy()]
        ref = ref[np.isfinite(ref)]
        m = ((et >= s) & (et < e)).to_numpy()
        if len(ref) and m.any():
            keep[m] = p[m] >= np.quantile(ref, 1 - q)
    return keep


def evaluate(t, p, tops0=None):
    out = {}
    for pn, (a, b) in PER.items():
        m = ((t.tday >= a) & (t.tday < b)).to_numpy() & np.isfinite(p)
        g = t[m].assign(p=p[m])
        ic = g.groupby("tday").apply(lambda x: x.p.rank().corr(x.r.rank()) if len(x) >= 5 else np.nan).dropna()
        row = {"dayIC": ic.mean(), "dayIC_t": ic.mean() / ic.std() * np.sqrt(len(ic)), "globalIC": g.p.rank().corr(g.r.rank())}
        for q in TOPS:
            k = causal_top(t, p, q)[m]
            row[f"top{int(q*100)}_R"], row[f"top{int(q*100)}_win"], row[f"top{int(q*100)}_n"] = g.r[k].mean(), (g.r[k] > 0).mean() * 100, k.sum()
        for k_ in (1, 3):
            row[f"day_top{k_}_R"] = g.sort_values("p", ascending=False).groupby("tday").head(k_).r.mean()
        k5 = causal_top(t, p, 0.05)[m]
        sel = g[k5]
        row["top5_long_R"], row["top5_short_R"] = sel.r[sel.side > 0].mean(), sel.r[sel.side < 0].mean()
        if tops0 is not None:
            base = tops0[m]
            row["top5_overlap_R0%"] = (k5 & base).sum() / max(k5.sum(), 1) * 100
        out[pn] = row
    return out


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "RANK_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "RANK_PLAN.sha256")).read().split()[0], "plan changed"
    os.makedirs(OUT, exist_ok=True)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    t0 = time.time()
    L = [f"=== Ranking study {pd.Timestamp.now()}  plan {h[:16]} (matches frozen)"]
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    t, X = build_trades(bars, cal, COST, 25.0)
    t = t.reset_index(drop=True); X = X.reset_index(drop=True)
    t["tday"] = tday(t.entry_time)
    F = new_features(t, bars)
    XN = pd.concat([X, F], axis=1)
    L.append(f"candidates {len(t):,}; new features: " + ", ".join(f"{c} mean {F[c].mean():+.2f}" for c in NEW))
    print(f"built ({time.time()-t0:.0f}s)", flush=True)
    P = {}
    for arm, (kind, feats, label) in ARMS.items():
        P[arm] = fit_arm(t, X if feats == "base" else XN, kind, label)
        print(f"{arm} done ({time.time()-t0:.0f}s)", flush=True)
    old = pd.read_parquet(os.path.join(HERE, "..", "trials", "out", "t11_scores.parquet"))
    if len(old) == len(t):
        L.append(f"check R0 vs trial-11 p_Y_C: max |diff| {np.nanmax(np.abs(P['R0'] - old.p_Y_C.to_numpy())):.2e}")
    tops0 = causal_top(t, P["R0"], 0.05)
    res = {a: evaluate(t, P[a], None if a == "R0" else tops0) for a in ARMS}
    for pn in PER:
        T = pd.DataFrame({a: res[a][pn] for a in ARMS}).T
        L += [f"\n--- {pn} ---", T.round(3).to_string()]
    # success rule (RANK_PLAN section 5)
    L.append("\nsuccess rule (both periods): dayIC >= 0.08; top10 R >= R0 top10 + 0.03; top5 R >= R0 top5")
    passed = []
    for a in ("R1", "R2", "R3", "R4"):
        ok = {}
        for pn in PER:
            r, b = res[a][pn], res["R0"][pn]
            ok[pn] = (r["dayIC"] >= 0.08, r["top10_R"] >= b["top10_R"] + 0.03, r["top5_R"] >= b["top5_R"])
        flag = all(all(v) for v in ok.values())
        L.append(f"  {a}: " + "; ".join(f"{pn} {''.join('P' if x else 'F' for x in v)}" for pn, v in ok.items()) + f"  => {'PASS' if flag else 'fail'}")
        if flag:
            passed.append(a)
    order = ["R2", "R4", "R1", "R3"]
    win = next((a for a in order if a in passed), None)
    L.append(f"\n=> {'winner: ' + win + ' (goes to forward as a paper book)' if win else 'no arm passes: stop ranking research, LEVELS stays as is'}"
             f"   ({time.time()-t0:.0f}s)")
    pd.DataFrame({f"p_{a}": P[a] for a in ARMS}).assign(entry_time=t.entry_time, side=t.side, r=t.r).to_parquet(
        os.path.join(OUT, "rank_scores.parquet"))
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUT, "rank_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
