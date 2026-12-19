"""QUIET-FADE step 1: quick check before building (reports/quiet_fade_check.md). Criterion FIXED before running (2026-11-27).

Walk-forward forecast, same method as scripts/vol_forecast.py (ridge, alpha 10, standardised daily features from
tsr.daily.build_daily at 01:59 NY; target = log(rest-of-day range 02:00–16:54 NY ÷ daily ATR)); each test year Y = 2017 … 2026
is predicted by a model trained on years < Y (from 2016). Data: factory_common.load() (M1 to 2026-11-26).

Quintile of a day = rank of its forecast among the previous 250 days' OUT-OF-SAMPLE forecasts (no full-sample qcut);
needs ≥ 120 prior forecasts. Q1 = quietest.

Compared by quintile (day key = NY calendar date of the 01:59 decision bar):
  - INTRA-5 C+D TP2 day R (data/processed/intra5_daily_R.parquet, intra5_cd_tp2_R; 0 on days with no trade), 2024 → end
    (and 2017-04 → 2023 for reference);
  - realised trend ratio |close(16:54) − open(02:00)| ÷ range(02:00–16:54);
  - TWAP crosses 02:00–16:54 (TWAP = the trading day's running mean close from 18:00 NY);
  - model-free mean reversion: the INTRA-REV trigger-side rows (data/processed/intra_rev_rows.parquet, with_trigger == 1;
    FAILBRK / STRETCH / EXTREJ, stop 0.75 H1 ATR, TP 1R, 90-min time stop, news / 16:55 exit, FxPro Raw, honest R),
    entries 02:00 NY or later only: R per trade and R per day.

GO criterion (2024 → end; quiet = Q1+Q2, i.e. the quietest 40%):
  (a) INTRA-5 mean day R on quiet days < its mean day R on Q3–Q5 days, AND
  (b) model-free reversion R per trade on quiet days > on Q3–Q5 days.
Otherwise STOP and report why.
Writes data/processed/quiet_fade_forecast.parquet (day, pred, pred_q, atr_d1, i, x).
"""
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.daily import build_daily  # noqa: E402
from tsr.features import context_arrays  # noqa: E402

P = config.DATA / "processed"
D0 = load(); bars = D0["bars"]; lv = None
from tsr.levels import build_levels  # noqa: E402

lv = build_levels(bars, 25.0)
arr = context_arrays(bars, lv)
cal = cal_mod.load_all()
Dd = build_daily(bars, lv, arr, cal)
h, l, c, o = (bars[k].to_numpy() for k in ("high", "low", "close", "open"))
Dd["rng_rest"] = [(h[i + 1:x + 1].max() - l[i + 1:x + 1].min()) for i, x in zip(Dd.i, Dd.x)]
Dd["y"] = np.log(Dd.rng_rest / Dd.atr_d1)
Dd["year"] = Dd.ts.dt.year
FEATS = [k for k in Dd.columns if k not in ("day", "i", "x", "ts", "move_atr", "dir_up", "trend_day", "atr_d1", "atr_h1",
                                            "year", "rng_rest", "y")]
X = Dd[FEATS].astype(float)
y = Dd.y.to_numpy()
pred = np.full(len(Dd), np.nan)
for Y in range(2017, 2027):
    tr, te = (Dd.year < Y).to_numpy(), (Dd.year == Y).to_numpy()
    if te.sum() == 0:
        continue
    med = X[tr].median(); mu = X[tr].fillna(med).mean(); sd = X[tr].fillna(med).std().replace(0, 1)
    pred[te] = Ridge(alpha=10).fit((X[tr].fillna(med) - mu) / sd, y[tr]).predict((X[te].fillna(med) - mu) / sd)
Dd["pred"] = pred
# trailing quintile from previous 250 OOS forecasts
pq = np.full(len(Dd), np.nan)
pv = Dd.pred.to_numpy()
for k in range(len(Dd)):
    if not np.isfinite(pv[k]):
        continue
    prev = pv[max(0, k - 250):k]; prev = prev[np.isfinite(prev)]
    if len(prev) >= 120:
        pq[k] = 1 + min(int(np.searchsorted(np.sort(prev), pv[k], side="right") / len(prev) * 5), 4)
Dd["pred_q"] = pq
Dd["date"] = Dd.ts.dt.tz_convert("America/New_York").dt.date
# realised day stats (02:00 → 16:54 NY)
tday = lv["day"].to_numpy()
cs = pd.Series(c)
twap = (cs.groupby(tday).cumsum() / (cs.groupby(tday).cumcount() + 1)).to_numpy()
sg = np.sign(c - twap)
tr_, cr_ = [], []
for i, x in zip(Dd.i, Dd.x):
    a = i + 1
    tr_.append(abs(c[x] - o[a]) / max(h[a:x + 1].max() - l[a:x + 1].min(), 1e-9))
    s = sg[a:x + 1]; s = s[s != 0]
    cr_.append(int((s[1:] != s[:-1]).sum()))
Dd["trend_ratio"] = tr_; Dd["twap_cross"] = cr_
Dd["realised_rng_atr"] = np.exp(Dd.y)
Dd[["day", "date", "i", "x", "ts", "pred", "pred_q", "atr_d1", "atr_h1", "y", "trend_ratio", "twap_cross"]].to_parquet(
    P / "quiet_fade_forecast.parquet")

I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
Dd["i5R"] = Dd.date.map(I5).fillna(0.0)
RV = pd.read_parquet(P / "intra_rev_rows.parquet")
RV = RV[(RV.with_trigger == 1) & (RV.mins >= 8 * 60)].copy()
RV["day"] = tday[RV.i.to_numpy()]
qmap = Dd.set_index("day").pred_q
RV["pred_q"] = pd.Series(RV.day.to_numpy()).map(qmap).to_numpy()
rvday = RV.groupby("day").r.sum()
Dd["mr_dayR"] = Dd.day.map(rvday).fillna(0.0)


def table(lo, hi):
    m = (Dd.date >= pd.Timestamp(lo).date()) & (Dd.date <= pd.Timestamp(hi).date()) & Dd.pred_q.notna()
    g = Dd[m].groupby("pred_q")
    T = pd.DataFrame({"days": g.size(), "realised range/ATR (med)": g.realised_rng_atr.median(),
                      "INTRA-5 day R (mean)": g.i5R.mean(), "INTRA-5 share of losing days": g.i5R.apply(lambda s: (s < 0).mean()),
                      "trend ratio (mean)": g.trend_ratio.mean(), "TWAP crosses (median)": g.twap_cross.median(),
                      "MR day R (mean)": g.mr_dayR.mean()})
    rv = RV[(RV.entry_time >= pd.Timestamp(lo, tz="UTC")) & (RV.entry_time <= pd.Timestamp(hi, tz="UTC") + pd.Timedelta(days=1))
            & RV.pred_q.notna()]
    gg = rv.groupby("pred_q").r
    T["MR trades"] = gg.size(); T["MR R/trade"] = gg.mean()
    T["MR t"] = gg.mean() / (gg.std() / np.sqrt(gg.size()))
    for fam, nm in ((0, "FAILBRK"), (1, "STRETCH"), (2, "EXTREJ")):
        T[f"MR {nm} R/trade"] = rv[rv.family == fam].groupby("pred_q").r.mean()
    T.index = [f"Q{int(q)}" + (" (quietest)" if q == 1 else " (most active)" if q == 5 else "") for q in T.index]
    quiet = Dd[m & (Dd.pred_q <= 2)]; rest = Dd[m & (Dd.pred_q >= 3)]
    rq, rr = rv[rv.pred_q <= 2].r, rv[rv.pred_q >= 3].r
    S = {"INTRA-5 day R quiet40": quiet.i5R.mean(), "INTRA-5 day R rest": rest.i5R.mean(),
         "MR R/trade quiet40": rq.mean(), "MR R/trade rest": rr.mean(),
         "MR t quiet40": rq.mean() / (rq.std() / np.sqrt(len(rq))),
         "trend ratio quiet40": quiet.trend_ratio.mean(), "trend ratio rest": rest.trend_ratio.mean()}
    return T, S


md = [__doc__.replace("\n", "  \n")]
verdict = None
for name, lo, hi in (("2024-01 → end", "2024-01-01", "2026-12-31"), ("2025-01 → end", "2025-01-01", "2026-12-31"),
                     ("2017-04 → 2023 (reference)", "2017-04-01", "2023-12-31")):
    T, S = table(lo, hi)
    md += [f"\n## {name}\n", T.round(3).to_markdown(), "\n" + " | ".join(f"{k} {v:+.3f}" for k, v in S.items())]
    if name.startswith("2024"):
        a = S["INTRA-5 day R quiet40"] < S["INTRA-5 day R rest"]
        b = S["MR R/trade quiet40"] > S["MR R/trade rest"]
        verdict = (a, b)
oos = Dd[Dd.year >= 2017]
md += [f"\nForecast quality (walk-forward 2017 → end): corr {np.corrcoef(oos.pred, oos.y)[0, 1]:.3f}, "
       f"rank corr {oos.pred.corr(oos.y, method='spearman'):.3f}; days {len(oos)}"]
a, b = verdict
md += [f"\n## Verdict\n(a) INTRA-5 worse on quiet days: {'YES' if a else 'NO'}; (b) reversion better on quiet days: "
       f"{'YES' if b else 'NO'} → **{'GO' if a and b else 'STOP'}**"]
(config.REPORTS / "quiet_fade_check.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[1:]))
