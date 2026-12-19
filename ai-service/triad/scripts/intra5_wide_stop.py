"""TREND wider-stop test (docs/INTRA5_WIDE_STOP.md). Research only; live stack untouched.
Caches labels data/processed/intra5_ws_{tag}_{k}.npy and scores intra5_ws_s{k}_s{seed}.npy; writes reports/intra5_wide_stop.md.
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
X = R[intra5.FEAT]
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
KS = {"S15": 1.5, "S20": 2.0}

_ctx = {}


def orders(k, tp):
    if "bars" not in _ctx:
        D = load(); bars = D["bars"]; idx = bars.index
        cal = cal_mod.load_all()
        si = R.i.to_numpy(); ts = idx[si]
        fe = day_end_utc(D["day"][si])
        nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
        _ctx.update(bars=bars, ts=ts, fe=fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt))
    return pd.DataFrame({"ts": _ctx["ts"], "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": k * R.risk.to_numpy(),
                         "tp_r": tp, "time_stop_bars": 0, "force_exit_ts": _ctx["fe"]})


def label(tag, k, tp):
    f = P / f"intra5_ws_{tag}_{k}.npy"
    if f.exists():
        return np.load(f)
    t0 = time.time()
    o = orders(k, tp)
    t = simulate(_ctx["bars"], o, COST)
    assert (t.entry_idx.to_numpy() == R.entry_idx.to_numpy()).all()
    r = t.r.to_numpy(); np.save(f, r); print(f"label {tag} k={k} {time.time() - t0:.0f}s mean {np.nanmean(r):+.4f}", flush=True)
    return r


def scores(name, y, seed):
    f = P / f"intra5_ws_{name}_s{seed}.npy"
    if f.exists():
        return np.load(f)
    p = np.full(len(R), np.nan); yc = pd.Series(y).clip(-1.2, 4.0).to_numpy()
    for M in months:
        tr = ((R.m >= M - 12) & (R.m < M)).to_numpy() & np.isfinite(yc); te = (R.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        p[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], yc[tr]).predict(X[te])
    np.save(f, p); print(name, "seed", seed, flush=True)
    return p


# sanity: the 1.0 sim must reproduce the stored labels
r_nt1 = label("nt", 1.0, np.nan); r_tp1 = label("tp2", 1.0, 2.0)
chk = (f"Label parity k=1.0: no-target max|diff| vs stored r {np.nanmax(np.abs(r_nt1 - R.r.to_numpy())):.2e}; "
       f"TP2 vs intra5_dev_tp2_r {np.nanmax(np.abs(r_tp1 - np.load(P / 'intra5_dev_tp2_r.npy'))):.2e}")
print(chk, flush=True)

OUT = {"REF": (np.load(P / "intra5_scores_regens.npy"), r_tp1, r_nt1, 1.0)}
for name, k in KS.items():
    nt, tp = label("nt", k, np.nan), label("tp2", k, 2.0)
    OUT[name] = (np.nanmean(np.vstack([scores(name, nt, s) for s in range(3)]), axis=0), tp, nt, k)


def book(p, r2, rnt):
    sel = np.zeros(len(R), bool)
    for j, M in enumerate(months):
        if j < 3:
            continue
        prev = R.m.isin(months[j - 3:j]).to_numpy() & np.isfinite(p)
        sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[j - 3:j]).fillna(0).sum())))
    sel &= (R.m >= pd.Period("2017-04", "M")).to_numpy()
    B = R[sel].assign(score=p[sel], r2=r2[sel], rnt=rnt[sel])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


ALLD = pd.Index(sorted(R.d.unique()))


def metrics(B, lo, hi):
    lo_, hi_ = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
    days = ALLD[(ALLD >= lo_) & (ALLD <= hi_)]
    g = B[(B.d >= lo_) & (B.d <= hi_)]
    day = g.r2.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"trades": len(g), "/day": len(g) / len(days), "R/trade": g.r2.mean(), "noTP R": g.rnt.mean(), "totR": day.sum(),
            "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd),
            "worst day": day.min()}


WIN = {"2017-23": ("2017-04-01", "2023-12-31"), "2024->end": ("2024-01-01", "2026-12-31"),
       "2025->end": ("2025-01-01", "2026-12-31")}
books = {k: book(v[0], v[1], v[2]) for k, v in OUT.items()}
T = pd.DataFrame([{"variant": k, "window": w, **metrics(B, *WIN[w])} for k, B in books.items() for w in WIN])
Yr = pd.DataFrame([{"variant": k, "year": y, **metrics(B, f"{y}-01-01", f"{y}-12-31")} for k, B in books.items()
                   for y in range(2017, 2027)])
# cost per trade in R (FxPro Raw cost / stop distance), selected trades
cost = []
for k, B in books.items():
    cost.append(f"- {k}: stop {OUT[k][3]} × ATR, picks shared with REF {len(set(B.index) & set(books['REF'].index)) / len(B):.0%}")
base = T[T.variant == "REF"].set_index("window")
verdict = []
for k in KS:
    s = T[T.variant == k].set_index("window")
    ok = all(s.loc[w, "ret/DD"] > base.loc[w, "ret/DD"] and s.loc[w, "Sharpe"] > base.loc[w, "Sharpe"] for w in ("2017-23", "2024->end"))
    verdict.append(f"- {k}: {'PASS' if ok else 'FAIL'}")
fmt = {"/day": "{:.2f}", "R/trade": "{:+.3f}", "noTP R": "{:+.3f}", "totR": "{:+.0f}", "Sharpe": "{:.2f}", "maxDD": "{:.0f}",
       "ret/DD": "{:.2f}", "worst day": "{:.0f}"}


def md(df):
    d = df.copy()
    for c, f in fmt.items():
        d[c] = d[c].map(f.format)
    return d.to_markdown(index=False)


out = ["# TREND: wider stop on the same candidates (docs/INTRA5_WIDE_STOP.md)", "",
       "TP2 net R in units of each variant's own stop (same $ risk), 5/day, one side per minute, no cap, 3-seed mean. Registered: "
       "replace REF only if ret/DD AND Sharpe beat it in BOTH 2017-23 and 2024->end.", "", chk, "", md(T), "", "## Verdict", "",
       *verdict, "", *cost, "", "## Sharpe by year", "",
       Yr.pivot(index="year", columns="variant", values="Sharpe").round(2).to_markdown(), "", "## Total R by year", "",
       Yr.pivot(index="year", columns="variant", values="totR").round(0).to_markdown(), ""]
(config.ROOT / "reports" / "intra5_wide_stop.md").write_text("\n".join(out), encoding="utf-8")
print(md(T)); print("\n".join(verdict + cost))
