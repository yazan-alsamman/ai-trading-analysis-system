"""MICRO Step 0 (docs/MICRO.md): is there direction information in micro-only (M1/M5/M15) features at a 0.4 %-of-price
distance? Walk-forward by year 2020-2025 (train on earlier years from 2019). Writes reports/micro_step0.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numba import njit
from sklearn.metrics import roc_auc_score

sys.path.insert(0, "src")
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

RNG = np.random.default_rng(20261130)
S_PCT, H_MIN, MOVE_MIN = 0.004, 240, 120
b = load_bars("XAUUSD", start="2018-12-01", end="2026-01-01")
idx = b.index; n = len(b)
o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
tv, spr = b.tick_volume.to_numpy().astype(float), b.spread.to_numpy()
ny = idx.tz_convert("America/New_York").tz_localize(None)
td = (ny + pd.Timedelta(hours=6)).normalize(); tod = ny.hour * 60 + ny.minute

# ---------------- decision moments: M5 closes 18:30 -> 14:55 NY, history contiguous, no news in the next 10 min
cand = np.flatnonzero((ny.minute % 5 == 4) & ((tod >= 18 * 60 + 30) | (tod <= 14 * 60 + 55)) & (td.dayofweek < 5))
cand = cand[(cand > 300) & (cand < n - 2)]
cand = cand[(idx[cand] - idx[cand - 240]) <= pd.Timedelta(minutes=260)]
cal = cal_mod.load_all(); ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts
evn = np.sort(pd.DatetimeIndex(ev).tz_convert("UTC").as_unit("ns").asi8)
t_ns = idx.as_unit("ns").asi8                                   # index is datetime64[us]: force ns
k = np.searchsorted(evn, t_ns[cand], side="right")
nxt = np.where(k < len(evn), evn[np.minimum(k, len(evn) - 1)], np.iinfo(np.int64).max)
cand = cand[(nxt - t_ns[cand]) > 10 * 60_000_000_000]
day_end = (pd.DatetimeIndex(td[cand]) + pd.Timedelta(hours=16, minutes=55)).tz_localize("America/New_York").tz_convert("UTC")
hz = np.minimum(t_ns[cand] + H_MIN * 60_000_000_000, day_end.as_unit("ns").asi8)
jend = np.searchsorted(t_ns, hz, side="right") - 1
jmove = np.searchsorted(t_ns, np.minimum(t_ns[cand] + MOVE_MIN * 60_000_000_000, day_end.as_unit("ns").asi8), side="right") - 1
print("moments", len(cand), flush=True)


@njit(cache=True)
def first_hit(o, h, l, c, cand, jend, jmove, spct):
    m = len(cand); lab = np.zeros(m, np.int8); mv = np.zeros(m, np.int8); xpx = np.zeros(m); ent = np.zeros(m)
    for q in range(m):
        i = cand[q]; e = o[i + 1]; ent[q] = e; S = spct * c[i]; up = e + S; dn = e - S
        xpx[q] = c[max(jend[q], i + 1)]
        for j in range(i + 1, jend[q] + 1):
            hu = h[j] >= up; hd = l[j] <= dn
            if hu or hd:
                lab[q] = 2 if (hu and hd) else (1 if hu else -1)
                if j <= jmove[q]:
                    mv[q] = 1
                break
    return lab, mv, xpx, ent


lab, mv, xpx, ent = first_hit(o, h, l, c, cand, jend, jmove, S_PCT)

# ---------------- micro features
B = b[["open", "high", "low", "close"]]
m5 = B.resample("5min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
pc = m5.close.shift(); tr = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
m5["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
rng5 = (m5.high - m5.low).replace(0, np.nan)
m5["body"] = (m5.close - m5.open) / rng5; m5["uw"] = (m5.high - m5[["open", "close"]].max(axis=1)) / rng5
m5["lw"] = (m5[["open", "close"]].min(axis=1) - m5.low) / rng5; m5["cl"] = (m5.close - m5.low) / rng5
m15 = B.resample("15min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
r15 = (m15.high - m15.low).replace(0, np.nan)
m15f = pd.DataFrame({"m15_body": (m15.close - m15.open) / r15, "m15_uw": (m15.high - m15[["open", "close"]].max(axis=1)) / r15,
                     "m15_lw": (m15[["open", "close"]].min(axis=1) - m15.low) / r15, "m15_cl": (m15.close - m15.low) / r15})
t = idx[cand]
bk5 = t - pd.Timedelta(minutes=4)                                  # the M5 bucket that just closed
F = pd.DataFrame(index=np.arange(len(cand)))
atr5 = m5.atr.reindex(bk5).to_numpy()
for lag in (0, 1, 2):
    sh = m5[["body", "uw", "lw", "cl"]].shift(lag).reindex(bk5)
    for col in sh:
        F[f"m5_{col}_{lag}"] = sh[col].to_numpy()
bk15 = (t + pd.Timedelta(minutes=1)).floor("15min") - pd.Timedelta(minutes=15)     # last COMPLETED M15 bucket
for col in m15f:
    F[col] = m15f[col].reindex(bk15).to_numpy()
cs = pd.Series(c); hs = pd.Series(h); ls = pd.Series(l)
for nn in (1, 3, 5, 10, 15, 30, 60):
    F[f"ret{nn}"] = (c[cand] - c[cand - nn]) / atr5
for w in (30, 60):
    hh = hs.rolling(w).max().to_numpy()[cand]; ll = ls.rolling(w).min().to_numpy()[cand]
    F[f"pos{w}"] = (c[cand] - ll) / np.where(hh - ll > 0, hh - ll, np.nan); F[f"rng{w}"] = (hh - ll) / atr5
    ph = hs.shift(1).rolling(w).max().to_numpy()[cand]; pl = ls.shift(1).rolling(w).min().to_numpy()[cand]
    F[f"brk{w}"] = np.where(c[cand] > ph, 1, np.where(c[cand] < pl, -1, 0))
d1 = cs.diff()
F["volr"] = (d1.rolling(15).std() / d1.rolling(60).std()).to_numpy()[cand]
tvs = pd.Series(tv)
F["tvr"] = (tvs.rolling(15).sum() / (tvs.rolling(120).sum() / 8)).to_numpy()[cand]
F["sprr"] = (pd.Series(spr) / pd.Series(spr).rolling(60).median()).to_numpy()[cand]
p60h = hs.shift(5).rolling(60).max().to_numpy()[cand]; p60l = ls.shift(5).rolling(60).min().to_numpy()[cand]
h5 = hs.rolling(5).max().to_numpy()[cand]; l5 = ls.rolling(5).min().to_numpy()[cand]
F["sweep"] = np.where((h5 > p60h) & (c[cand] < p60h), -1, np.where((l5 < p60l) & (c[cand] > p60l), 1, 0))
F["since_hi60"] = (60 - 1 - hs.rolling(60).apply(np.argmax, raw=True).to_numpy()[cand])
F["since_lo60"] = (60 - 1 - ls.rolling(60).apply(np.argmin, raw=True).to_numpy()[cand])
S = S_PCT * c[cand]
for st in (5.0, 10.0):
    F[f"d{int(st)}"] = (c[cand] - np.round(c[cand] / st) * st) / S
F["tod"] = tod[cand]; F["wd"] = td[cand].dayofweek
FEATS = list(F.columns)

# outcomes / meta
yr = td[cand].year.to_numpy()
tr4 = np.sign(c[cand] - c[cand - 240])
cost = (spr[cand + 1] + 0.07 + 0.05) / S                              # round trip in units of S
part = (xpx - ent) / S                                                # signed move at time-out (long), in S
D = pd.DataFrame({"y": yr, "lab": lab, "mv": mv, "tr4": tr4, "cost": cost, "part": part})
print("rows", len(D), "DIR rows", int(np.isin(lab, (1, -1)).sum()), flush=True)

rows = []
for Y in range(2020, 2026):
    trn = (D.y < Y).to_numpy() & (D.y >= 2019).to_numpy(); tst = (D.y == Y).to_numpy()
    dtr = trn & np.isin(lab, (1, -1)); dts = tst & np.isin(lab, (1, -1))
    Xtr, Xts = F[dtr].to_numpy(), F[tst].to_numpy()
    ytr = (lab[dtr] == 1).astype(int)
    p = np.mean([LGBMClassifier(**PARAMS, random_state=s).fit(Xtr, ytr).predict_proba(Xts)[:, 1] for s in (0, 1, 2)], axis=0)
    P = pd.Series(p, index=np.flatnonzero(tst))
    pd_ = P.reindex(np.flatnonzero(dts)).to_numpy(); yd = (lab[dts] == 1).astype(int)
    auc = roc_auc_score(yd, pd_)
    sh = [roc_auc_score(RNG.permutation(yd), pd_) for _ in range(200)]
    t4 = tr4[dts]; within = [roc_auc_score(yd[t4 == s_], pd_[t4 == s_]) for s_ in (1, -1) if (t4 == s_).sum() > 500]
    # economics: top 10 % of ALL test rows by |p - 0.5|
    allp = P.to_numpy(); ii = np.flatnonzero(tst)
    top = ii[np.abs(allp - 0.5) >= np.quantile(np.abs(allp - 0.5), 0.9)]
    side = np.where(P.reindex(top).to_numpy() > 0.5, 1, -1)
    lb = lab[top]
    res = np.where(lb == 2, -1.0, np.where(lb == 0, side * D.part.to_numpy()[top], np.where(lb == side, 1.0, -1.0)))
    netR = res - D.cost.to_numpy()[top]
    # MOVE (stage 1)
    mtr = trn; ymv = mv[mtr]
    pm = LGBMClassifier(**PARAMS, random_state=0).fit(F[mtr].to_numpy(), ymv).predict_proba(Xts)[:, 1]
    rows.append({"year": Y, "test rows": int(tst.sum()), "DIR rows": int(dts.sum()), "up share": yd.mean(), "DIR AUC": auc,
                 "shuffle q95": np.quantile(sh, 0.95), "within-trend AUC": np.mean(within) if within else np.nan,
                 "pred·trend4h corr": np.corrcoef(pd_ - 0.5, t4)[0, 1], "top10% hit": (res > 0).mean(),
                 "top10% net R": netR.mean(), "top10% cost R": D.cost.to_numpy()[top].mean(), "MOVE AUC": roc_auc_score(mv[tst], pm)})
    print(rows[-1], flush=True)

R = pd.DataFrame(rows)
V = R[R.year.between(2020, 2024)]
c1 = int(((V["DIR AUC"] >= 0.52) & (V["DIR AUC"] > V["shuffle q95"])).sum())
c2 = int((V["within-trend AUC"] >= 0.515).sum())
c3 = int((V["top10% net R"] > 0).sum())
go = c1 >= 4 and c2 >= 4 and c3 >= 4
imp = pd.Series(LGBMClassifier(**PARAMS, random_state=0).fit(F[np.isin(lab, (1, -1)) & (D.y.between(2019, 2024)).to_numpy()].to_numpy(),
                (lab[np.isin(lab, (1, -1)) & (D.y.between(2019, 2024)).to_numpy()] == 1).astype(int)).feature_importances_, index=FEATS)
md = ["# MICRO Step 0 — direction information in micro-only features\n",
      "Pre-registration: docs/MICRO.md (before the run). S = 0.4 % of price, horizon 4 h / 16:55 NY, walk-forward by year.\n",
      R.round(4).to_markdown(index=False),
      f"\nVerdict years 2020–2024: AUC ≥ 0.52 & > shuffle q95 in {c1}/5; within-trend AUC ≥ 0.515 in {c2}/5; top-10 % net R > 0 in {c3}/5.\n",
      f"**Step 0 verdict: {'GO → MICRO-1' if go else 'STOP'}**\n",
      "\n### Feature importance (splits, model on 2019–2024)\n", imp.sort_values(ascending=False).head(15).to_frame("splits").to_markdown()]
(config.REPORTS / "micro_step0.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))
