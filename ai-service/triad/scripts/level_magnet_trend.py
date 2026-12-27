"""Levels + trend (user idea, 2026-11-24): is the level IN the trend's direction reached first more often than chance?
Rules fixed before running. Same sample design as scripts/level_magnet.py (200k random minutes 02:00–13:00 NY, 2019–2025,
nearest level above / below from v1.2's set without round numbers; chance = d_other / (d_up + d_down)).

Trend signals at the sample minute (all known then): H1 trend = close vs EMA50(H1); H4 slope = EMA20(H4) now vs 3 H4 bars ago;
momentum = close vs close 60 minutes ago. Score = sum of the three signs (−3 … +3).
1. Screen: for score = +3 / +2 / … the share of samples that reach the level in the trend direction first, vs chance.
2. Trades (score ±3 only, one per 30 min): enter at the next open in the trend direction; TP = the level in that direction,
   SL = the level on the other side; SL distance 0.25–1.5 × H1 ATR; closed at 16:55 NY or 5 min before high USD news;
   FxPro Raw costs. Also the same trades AGAINST the trend (control).
"""
import numpy as np
import pandas as pd
from numba import njit

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import LEVEL_COLS, context_arrays, next_news_utc
from tsr.levels import build_levels, day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
cal = cal_mod.load()
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=25.0)
arr = context_arrays(bars, lv)
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
year = bars.index.year.to_numpy()
N = len(bars)
day_code = pd.factorize(day)[0]
end_idx = np.empty(N, np.int64)
last = N - 1
for k in range(N - 1, -1, -1):
    if k == N - 1 or day_code[k] != day_code[k + 1]:
        last = k
    end_idx[k] = last


@njit(cache=True)
def first_touch(h, l, mins, start, up, dn, end):
    out = np.full(start.shape[0], -1)
    for s in range(start.shape[0]):
        for j in range(start[s] + 1, end[s] + 1):
            if mins[j] >= 1375:
                break
            hu, hd = h[j] >= up[s], l[j] <= dn[s]
            if hu and hd:
                out[s] = 2
                break
            if hu:
                out[s] = 1
                break
            if hd:
                out[s] = 0
                break
    return out


rng = np.random.default_rng(5)
elig = np.flatnonzero((mins >= 480) & (mins < 1140) & (year >= 2019) & (year <= 2025))
smp = np.sort(rng.choice(elig, 200_000, replace=False))
cols = [x for x in LEVEL_COLS if not x.startswith("rnd")]
mat = np.column_stack([lv[col].to_numpy()[smp] for col in cols])
p = c[smp]
above = np.where(mat > p[:, None], mat, np.inf)
below = np.where(mat < p[:, None], mat, -np.inf)
up, dn = above.min(1), below.max(1)
ok = np.isfinite(up) & np.isfinite(dn) & np.isfinite(arr["atr_h1"][smp])
s, up, dn, p = smp[ok], up[ok], dn[ok], p[ok]
res = first_touch(h, l, mins, s, up, dn, end_idx[s])
chance_up = (p - dn) / (up - dn)
sig = (np.sign(p - arr["ema50_h1"][s]) + np.sign(arr["ema20_h4"][s] - arr["ema20_h4_prev"][s])
       + np.sign(p - arr["close_lag60"][s]))
per = np.where(year[s] <= 2022, "OOS 2019-22", "VALID 2023-25")
dec = (res >= 0) & (res < 2)

rows = []
for score in (3, 2, 1, 0, -1, -2, -3):
    for pname in ("OOS 2019-22", "VALID 2023-25"):
        m = dec & (sig == score) & (per == pname)
        if score > 0:
            act, ch = (res[m] == 1).mean(), chance_up[m].mean()
        elif score < 0:
            act, ch = (res[m] == 0).mean(), 1 - chance_up[m].mean()
        else:
            act, ch = (res[m] == 1).mean(), chance_up[m].mean()
        rows.append({"trend_score": score, "period": pname, "samples": int(m.sum()),
                     "level_in_trend_dir_first": act, "chance": ch, "edge_points": 100 * (act - ch),
                     "median_gap_$": np.median((up - dn)[m])})
S = pd.DataFrame(rows)

# ---------------- trades
a1 = arr["atr_h1"][s]
cand = np.flatnonzero(np.abs(sig) == 3)
keep, lastt = [], -10 ** 9
for k in cand:
    if s[k] - lastt >= 30:
        keep.append(k)
        lastt = s[k]
keep = np.array(keep)
trows = []
for lab, flip in (("WITH the trend (TP at the level ahead, SL at the level behind)", 1),
                  ("AGAINST the trend (control)", -1)):
    side = (np.sign(sig[keep]) * flip).astype(int)
    tp = np.where(side > 0, up[keep], dn[keep])
    sl = np.where(side > 0, dn[keep], up[keep])
    dist = np.abs(p[keep] - sl)
    good = (dist >= 0.25 * a1[keep]) & (dist <= 1.5 * a1[keep])
    kk = keep[good]
    ts = bars.index[s[kk]]
    fe = day_end_utc(day[s[kk]])
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    o = pd.DataFrame({"ts": ts, "side": side[good], "entry_type": "market", "sl": sl[good], "tp": tp[good],
                      "force_exit_ts": fe})
    t = simulate(bars, o, RAW)
    t = t[t.filled]
    t["period"] = np.where(t.entry_time.dt.year <= 2022, "OOS 2019-22", "VALID 2023-25")
    for pname, g in t.groupby("period"):
        trows.append({"trades": lab, "period": pname, "n": len(g), "per_day": len(g) / ({"OOS 2019-22": 4,
                      "VALID 2023-25": 3}[pname] * 258), "win": (g.r > 0).mean(), "avg_r_net": g.r.mean(),
                      "avg_r_gross": g.r_gross.mean(), "tp_hit": (g.reason == "tp").mean(),
                      "median_sl_$": g.risk.median(), "median_tp_R": ((g.tp0 - g.entry_px).abs() / g.risk).median()})
T = pd.DataFrame(trows)
md = ["# Levels + trend: is the level in the trend's direction reached first? (gold, 2019–2025)\n",
      __doc__.replace("\n", "  \n"), "## 1. Screen\n", S.round(4).to_markdown(index=False),
      "\n## 2. Trades\n", T.round(3).to_markdown(index=False)]
(config.REPORTS / "level_magnet_trend.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
