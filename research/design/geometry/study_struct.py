"""Study 6: structural vs volatility vs hybrid stops, with a permutation control.

Setups (M5 closes, trading hours, DEV, market entry at the next M1 open):
  generic : every M5 close, both sides. Structural stop = beyond the last-30-min extreme.
  brk     : first M5 close beyond the previous 12 M5 bars' high (long) / low (short).
            Structural stop = other side of that 1-hour range.
  sweep   : M5 bar trades beyond the previous 12 M5 bars' low (high) and closes back inside -> long (short).
            Structural stop = beyond the sweep bar's extreme.
All structural stops get a buffer of 0.1 x ATR(M15,14).
Stop rules (TP = 1 x SL from the fill, max 120 min):
  struct   : the structural distance
  shuffled : the same setup's structural distances (in ATR units) randomly permuted across its candidates
             -> same size distribution, no anchoring to structure (the control)
  vol1/vol1.5 : 1.0 / 1.5 x ATR(M15,14)
  hybrid   : structural distance clipped to [0.75, 2.0] x ATR(M15,14)
Costs: zero (gross) and profile (today's); only candidates with SL above the 8% floor are reported for
'profile' separately (floor_ok).
Output: out/struct.csv
"""
import numpy as np
import pandas as pd

from common import OUT, TRADE_HOURS, candidates, dev_frame
from engine.config import Costs
from label import Market, htf_atr_at, label_events

BUF = 0.1


def setups(df: pd.DataFrame) -> pd.DataFrame:
    p = pd.Series(np.arange(len(df)), index=df.index)
    r = df.resample("5min", label="left", closed="left")
    m5 = pd.DataFrame({"high": r["high"].max(), "low": r["low"].min(), "close": r["close"].last(),
                       "pos": p.resample("5min", label="left", closed="left").last()}).dropna()
    m5["pos"] = m5["pos"].astype(int)
    ph = m5["high"].rolling(12).max().shift(1)
    pl = m5["low"].rolling(12).min().shift(1)
    c = m5["close"]
    out = []
    bl = (c > ph) & (c.shift(1) <= ph.shift(1))
    bs = (c < pl) & (c.shift(1) >= pl.shift(1))
    out.append(pd.DataFrame({"pos": m5.pos[bl], "side": 1, "level": pl[bl], "setup": "brk"}))
    out.append(pd.DataFrame({"pos": m5.pos[bs], "side": -1, "level": ph[bs], "setup": "brk"}))
    sl_ = (m5["low"] < pl) & (c > pl)
    ss_ = (m5["high"] > ph) & (c < ph)
    out.append(pd.DataFrame({"pos": m5.pos[sl_], "side": 1, "level": m5["low"][sl_], "setup": "sweep"}))
    out.append(pd.DataFrame({"pos": m5.pos[ss_], "side": -1, "level": m5["high"][ss_], "setup": "sweep"}))
    s = pd.concat(out, ignore_index=True)
    t = df.index[s["pos"].to_numpy()]
    s = s[np.isin(t.hour, TRADE_HOURS)].reset_index(drop=True)
    return s


def main():
    rng = np.random.default_rng(7)
    dfz = dev_frame("zero")
    dfp = dev_frame("profile")
    mk = {"zero": Market.from_frame(dfz, Costs(spread_model="zero")),
          "profile": Market.from_frame(dfp, Costs(spread_model="profile"))}
    sp = dfp["spread_px"].to_numpy()
    s = setups(dfp)
    s["atr"] = htf_atr_at(dfp, "15min", 14, s["pos"].to_numpy())
    del dfz
    g = candidates()
    g = g[g.entry_ok].iloc[::3]                               # every 15 min is enough for the control
    gen = pd.concat([pd.DataFrame({"pos": g.pos, "side": 1, "level": g.lo30, "setup": "generic", "atr": g.atr_m15_14}),
                     pd.DataFrame({"pos": g.pos, "side": -1, "level": g.hi30, "setup": "generic", "atr": g.atr_m15_14})])
    s = pd.concat([s, gen], ignore_index=True).dropna(subset=["atr"])
    close = dfp["close"].to_numpy()
    pos = s["pos"].to_numpy()
    side = s["side"].to_numpy()
    est_fill = close[pos] + np.where(side > 0, sp[pos + 1], 0.0)
    s["d_struct"] = side * (est_fill - s["level"].to_numpy()) + BUF * s["atr"]
    s = s[s["d_struct"] > 0].reset_index(drop=True)
    s["k_struct"] = s["d_struct"] / s["atr"]
    s["cost"] = sp[s["pos"].to_numpy() + 1] + 0.07
    s["k_shuf"] = s.groupby("setup")["k_struct"].transform(lambda x: rng.permutation(x.to_numpy()))
    rules = {"struct": s["k_struct"], "shuffled": s["k_shuf"], "vol1": pd.Series(1.0, index=s.index),
             "vol1.5": pd.Series(1.5, index=s.index), "hybrid": s["k_struct"].clip(0.75, 2.0)}
    rows = []
    for rule, k in rules.items():
        d = (k * s["atr"]).to_numpy()
        ev = pd.DataFrame({"pos": s.pos, "side": s.side, "sl_dist": d, "tp_dist": d, "max_bars": 120})
        res = {}
        for model in ("zero", "profile"):
            lab = label_events(mk[model], ev, Costs(spread_model=model), anchor="fill")
            res[model] = lab
        floor_ok = d >= s["cost"].to_numpy() / 0.08 - 0.07
        for setup in s["setup"].unique():
            m = (s["setup"] == setup).to_numpy() & (res["zero"]["exit_reason"] != "no_fill").to_numpy()
            mf = m & floor_ok
            rz, rp = res["zero"]["r"].to_numpy(), res["profile"]["r"].to_numpy()
            rows.append({"setup": setup, "rule": rule, "n": m.sum(), "k_med": np.median(k[m]),
                         "k_iqr": np.subtract(*np.percentile(k[m], [75, 25])),
                         "gross_win": np.mean(rz[m] > 0), "gross_exp": rz[m].mean(),
                         "win": np.mean(rp[m] > 0), "exp": rp[m].mean(),
                         "cost_share_med": np.median(s["cost"].to_numpy()[m] / (d[m] + 0.07)),
                         "floor_ok_share": mf.sum() / m.sum(),
                         "win_floor": np.mean(rp[mf] > 0) if mf.any() else np.nan,
                         "exp_floor": rp[mf].mean() if mf.any() else np.nan,
                         "to_share": np.isin(res["zero"]["exit_reason"].to_numpy()[m], ["max_bars", "forced"]).mean()})
        print(rule, "done", flush=True)
    out = pd.DataFrame(rows).sort_values(["setup", "rule"])
    out.to_csv(OUT / "struct.csv", index=False)
    pd.set_option("display.width", 250)
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
