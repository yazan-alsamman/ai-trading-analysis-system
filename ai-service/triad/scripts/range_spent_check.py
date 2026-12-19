"""RANGE-SPENT quick check (reports/range_spent_check.md). Design and GO criterion FIXED before running (2026-11-28).

Idea: when, by mid-morning NY, the day has already used up its forecast range, the rest of the day is more likely to give the
move back. INTRA-5 sits in stacked with-trend trades on those days, so fading them could hedge it.

Data:
- `factory_common.load()`, M1 bars to 2026-11-26.
- Forecast: data/processed/quiet_fade_forecast.parquet (walk-forward ridge at 01:59 NY). E = exp(pred) × daily ATR = the
  expected rest-of-day range in $.

Checkpoints: the bars closing at 10:00 NY and at 11:00 NY (two looks, both reported). At checkpoint k:
- spent = (high − low from 02:00 to k) ÷ E;
- the day move = close(k) − open(02:00); the fade side = −sign(day move);
- buckets of spent: < 0.6, 0.6–0.8, 0.8–1.0, 1.0–1.2, ≥ 1.2.

Measured by bucket:
- days;
- INTRA-5 C+D TP2 day R (NY date; 0 if no trade);
- rest-of-day fade move = fade side × (close 16:54 − close k) ÷ E;
- share of days where the day move is fully given back by 16:54;
- RULE trade (model-free, honest):
  - only if the day extreme in the move's direction since 02:00 was set ≥ 30 min before k (a failure to extend);
  - entry: market at the next M1 open;
  - stop: 0.25 × E;
  - no target;
  - exit: 16:55 NY, or 5 min before the next USD high-impact release;
  - FxPro Raw, R = net ÷ the stop fixed at entry.

"Spent" = spent ≥ 1.0. Windows: 2024-01 → end, 2025-01 → end, 2017–2023.

GO if, at at least ONE checkpoint, all three hold (2024 → end):
  (a) INTRA-5 mean day R on spent days < on the other days;
  (b) RULE R per trade on spent days > 0 AND > the RULE R per trade on the other days;
  (c) daily correlation of the RULE book (spent days only, 0 on all other trading days) with INTRA-5 ≤ 0.
2025 → end and 2017–23 are reported, not gated. Otherwise STOP.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
h, l, c, o = (bars[k].to_numpy() for k in ("high", "low", "close", "open"))
F = pd.read_parquet(P / "quiet_fade_forecast.parquet")
F = F[F.pred.notna()].copy()
F["E"] = np.exp(F.pred) * F.atr_d1
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
F["i5R"] = F.date.map(I5).fillna(0.0)
cal = cal_mod.load_all()
BINS = [-np.inf, 0.6, 0.8, 1.0, 1.2, np.inf]
LAB = ["<0.6", "0.6-0.8", "0.8-1.0", "1.0-1.2", ">=1.2"]


def at_checkpoint(hours_after):
    rows = []
    for r in F.itertuples():
        a = r.i + 1; x = r.x
        k = idx.searchsorted(idx[r.i] + pd.Timedelta(hours=hours_after), side="left")   # bar opening at 09:59 / 10:59 NY
        if not (a < k < x) or idx[k] != idx[r.i] + pd.Timedelta(hours=hours_after):
            continue
        hh, ll = h[a:k + 1], l[a:k + 1]
        mv = c[k] - o[a]
        if mv == 0:
            continue
        side = -int(np.sign(mv))
        ext_pos = a + (int(np.argmax(hh)) if mv > 0 else int(np.argmin(ll)))
        rows.append({"day": r.day, "date": r.date, "k": k, "x": x, "E": r.E, "i5R": r.i5R, "side": side,
                     "spent": (hh.max() - ll.min()) / r.E, "fade_E": side * (c[x] - c[k]) / r.E,
                     "gave_back": side * (c[x] - o[a]) >= 0, "fail_ext": k - ext_pos >= 30})
    T = pd.DataFrame(rows)
    T["bucket"] = pd.cut(T.spent, BINS, labels=LAB)
    S = T[T.fail_ext].copy()
    ts = idx[S.k.to_numpy()]
    fe = day_end_utc(pd.DatetimeIndex(S.day.to_numpy()))
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, pd.DataFrame({"ts": ts, "side": S.side.to_numpy(), "entry_type": "market",
                                     "sl_dist": 0.25 * S.E.to_numpy(), "force_exit_ts": fe}), GOLD_FXPRO_RAW)
    S["r"] = t.r.to_numpy(); S["filled"] = t.filled.to_numpy()
    T = T.merge(S[S.filled][["day", "r"]], on="day", how="left")
    return T


md = [__doc__.replace("\n", "  \n")]
go_any = False
for name_cp, hrs in (("10:00 NY", 8), ("11:00 NY", 9)):
    T = at_checkpoint(hrs)
    md.append(f"\n# Checkpoint {name_cp}\n")
    for per, lo, hi in (("2024-01 → end", "2024-01-01", "2026-12-31"), ("2025-01 → end", "2025-01-01", "2026-12-31"),
                        ("2017-23", "2017-01-01", "2023-12-31")):
        m = (T.date >= pd.Timestamp(lo).date()) & (T.date <= pd.Timestamp(hi).date())
        g = T[m].groupby("bucket", observed=False)
        tab = pd.DataFrame({"days": g.size(), "INTRA-5 day R": g.i5R.mean(), "rest-of-day fade (E)": g.fade_E.mean(),
                            "gave back all": g.gave_back.mean(), "RULE trades": g.r.count(), "RULE R": g.r.mean(),
                            "RULE t": g.r.apply(lambda s: s.mean() / (s.std() / np.sqrt(s.count())) if s.count() > 2 else np.nan)})
        sp = T[m & (T.spent >= 1.0)]; ot = T[m & (T.spent < 1.0)]
        dd_ = pd.Index(sorted(F[(F.date >= pd.Timestamp(lo).date()) & (F.date <= pd.Timestamp(hi).date())].date))
        book = sp.dropna(subset=["r"]).set_index("date").r.reindex(dd_, fill_value=0.0)
        corr = book.corr(F.set_index("date").i5R.reindex(dd_))
        a_ = sp.i5R.mean() < ot.i5R.mean()
        b_ = sp.r.mean() > 0 and sp.r.mean() > ot.r.mean()
        c_ = corr <= 0
        line = (f"spent days {len(sp)} | INTRA-5 day R spent {sp.i5R.mean():+.3f} vs other {ot.i5R.mean():+.3f} | "
                f"RULE R spent {sp.r.mean():+.3f} (n {sp.r.count()}, t {sp.r.mean() / (sp.r.std() / np.sqrt(sp.r.count())):.2f}) "
                f"vs other {ot.r.mean():+.3f} | RULE total spent {sp.r.sum():+.1f}R | corr with INTRA-5 {corr:+.3f}")
        md += [f"\n## {per}\n", tab.round(3).to_markdown(), "\n" + line]
        if per.startswith("2024"):
            ok = a_ and b_ and c_
            go_any |= ok
            md.append(f"\nGate (a) {'YES' if a_ else 'NO'} · (b) {'YES' if b_ else 'NO'} · (c) {'YES' if c_ else 'NO'} → "
                      f"{'GO' if ok else 'no'} at {name_cp}")
md.append(f"\n# Verdict: **{'GO' if go_any else 'STOP'}**")
(config.REPORTS / "range_spent_check.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
