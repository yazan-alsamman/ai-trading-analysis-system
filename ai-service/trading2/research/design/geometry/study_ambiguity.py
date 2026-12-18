"""Study 5: bias of the conservative "stop wins when SL and TP are inside the same M1 bar" rule.

Uses the Standard-account TICK files in GOLD/ for 2025-01..2025-06 only. NOTE: this is VAL-period
data from a different account (Standard: ~18-19 pts wider spread, no commission confirmed);
it is used ONLY to calibrate the intrabar ordering rule, never for any strategy decision.
Files dated >= 2025-07-01 (HOLDOUT) are never opened.

Method: build M1 bid AND ask OHLC from quote ticks for sampled contiguous weeks, label every M5 close
(trading hours, both sides) with label_grid exactly as on the Raw M1 data (commission 0.07 kept),
then, for every trade closed by a same-bar SL/TP tie, replay the ticks of that minute to see which
barrier was really touched first.
Output: out/ambiguity_ticks.csv
"""
import glob
import os

import numpy as np
import pandas as pd

from common import OUT, ROOT, TRADE_HOURS
from engine.config import SERVER_TZ, Costs
from label import Market, _fill, htf_atr_at, label_grid, m5_close_positions

M = [0.5, 0.75, 1.0, 1.5, 2.0]
Q = [0.5, 0.75, 1.0, 1.5, 2.0]
H = [120]
LAST_ALLOWED = "2025-06-30"


def load_ticks(files):
    parts = []
    for f in files:
        d = pd.read_parquet(f, columns=["bid", "ask", "flags"])
        d = d[(d["flags"].to_numpy() & 6) != 0][["bid", "ask"]]
        parts.append(d)
    t = pd.concat(parts)
    t.index = t.index.tz_convert(SERVER_TZ).tz_localize(None)
    return t.sort_index(kind="stable")


def main():
    files = sorted(glob.glob(str(ROOT / "GOLD" / "*.parquet")))
    files = [f for f in files if os.path.basename(f)[:10] <= LAST_ALLOWED]
    days = pd.DatetimeIndex([os.path.basename(f)[:10] for f in files])
    week = days.to_period("W")
    weeks = week.unique()[::3]                                  # every 3rd week: contiguous blocks
    use = [f for f, w in zip(files, week) if w in set(weeks)]
    print(f"{len(use)} tick files, {len(weeks)} weeks", flush=True)
    rows = []
    for w in weeks:
        fs = [f for f, ww in zip(files, week) if ww == w]
        tk = load_ticks(fs)
        b = tk["bid"].resample("1min").ohlc().dropna()
        a = tk["ask"].resample("1min").ohlc().reindex(b.index)
        df = b.copy()
        df["spread_px"] = (a["close"] - b["close"]).clip(lower=0.01)
        df["mod"] = df.index.hour * 60 + df.index.minute
        df["dow"] = df.index.dayofweek
        costs = Costs()
        mkt = Market.from_arrays(df.index.to_numpy(), df.open, df.high, df.low, df.close, df.spread_px,
                                 df["mod"].to_numpy(), df["dow"].to_numpy(), max_spread=1.0,
                                 ask=(a.open, a.high, a.low, a.close))
        pos = m5_close_positions(df)
        pos = pos[(pos + 1 < len(df)) & np.isin(df.index[pos].hour, TRADE_HOURS)]
        atr = htf_atr_at(df, "15min", 14, pos)
        ok = np.isfinite(atr)
        pos, atr = pos[ok], atr[ok]
        P = np.r_[pos, pos]
        S = np.r_[np.ones(len(pos), int), -np.ones(len(pos), int)]
        A = np.r_[atr, atr]
        g = label_grid(mkt, P, S, A, costs, M, Q, H)
        j, fill, _ = _fill(mkt, P, S, np.zeros(len(P), int), np.full(len(P), np.nan), np.ones(len(P), int), 0.0)
        tt = tk.index.to_numpy()
        bid, ask = tk["bid"].to_numpy(), tk["ask"].to_numpy()
        amb = g[g.amb].copy()
        res = []
        for r in amb.itertuples(index=False):
            i = r.cand
            s = S[i]
            d = r.m * A[i]
            sl, tp = fill[i] - s * d, fill[i] + s * r.q * d
            k = j[i] + r.bars - 1
            t0 = mkt.time[k]
            lo, hi = np.searchsorted(tt, t0), np.searchsorted(tt, t0 + np.timedelta64(1, "m"))
            if k == j[i]:
                lo = lo                                         # market fill at the first tick of the bar
            px_ex = bid[lo:hi] if s > 0 else ask[lo:hi]
            sl_t = np.flatnonzero(s * (px_ex - sl) <= 0)
            tp_t = np.flatnonzero(s * (px_ex - tp) >= 0)
            if len(tp_t) and (not len(sl_t) or tp_t[0] < sl_t[0]):
                res.append("tp_first")
            elif len(sl_t) and len(tp_t) and tt[lo + tp_t[0]] == tt[lo + sl_t[0]]:
                res.append("same_ms")
            else:
                res.append("sl_first")
        amb["truth"] = res
        tot = g.groupby(["m", "q"]).agg(n=("r", "size"), n_amb=("amb", "sum"), wins=("r", lambda x: (x > 0).sum()),
                                         sum_r=("r", "sum"))
        tpf = amb.groupby(["m", "q"])["truth"].apply(lambda x: (x == "tp_first").sum()).rename("amb_tp_first")
        same = amb.groupby(["m", "q"])["truth"].apply(lambda x: (x == "same_ms").sum()).rename("amb_same_ms")
        # R if a tp_first trade had been counted as a TP: (q*d - comm)/(d + comm), per trade
        amb_tp = amb[amb.truth == "tp_first"]
        gain = (amb_tp.q * amb_tp.m * A[amb_tp.cand] - 0.07) / (amb_tp.m * A[amb_tp.cand] + 0.07) - amb_tp.r
        gr = gain.groupby([amb_tp.m, amb_tp.q]).sum().rename("sum_r_gain")
        t = tot.join(tpf).join(same).join(gr).fillna(0)
        t["week"] = str(w)
        rows.append(t.reset_index())
        print(w, len(pos), "cands", int(t.n_amb.sum()), "amb", flush=True)
        del tk
    out = pd.concat(rows)
    s = out.groupby(["m", "q"])[["n", "n_amb", "wins", "sum_r", "amb_tp_first", "amb_same_ms", "sum_r_gain"]].sum()
    s["amb_rate"] = s.n_amb / s.n
    s["tp_first_of_amb"] = s.amb_tp_first / s.n_amb
    s["win_m1"] = s.wins / s.n
    s["win_bias_pts"] = 100 * s.amb_tp_first / s.n
    s["exp_m1"] = s.sum_r / s.n
    s["exp_bias_r"] = s.sum_r_gain / s.n
    s.to_csv(OUT / "ambiguity_ticks.csv")
    pd.set_option("display.width", 250)
    print(s[["n", "amb_rate", "tp_first_of_amb", "win_m1", "win_bias_pts", "exp_m1", "exp_bias_r"]].round(4).to_string())


if __name__ == "__main__":
    main()
