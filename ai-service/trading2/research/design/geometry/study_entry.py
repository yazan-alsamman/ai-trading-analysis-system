"""Study 7: entry type. Generic candidates (every 15 min, DEV, both sides), SL = 1 VU, TP = 0.75 SL from the
actual fill, h = 120. Market at next open vs limit / stop orders 0.2 VU away (expiry 10 M1 bars).
Reports fill rate, gross (zero-cost) and today's-cost win / exp among filled orders, and the market-order
outcome on the SAME candidates that a limit/stop order filled (selection effect).
Output: out/entry.csv"""
import numpy as np
import pandas as pd
from common import OUT, candidates, dev_frame
from engine.config import Costs
from label import Market, label_events

c = candidates()
c = c[c.entry_ok].iloc[::3].dropna(subset=["atr_m5_14", "seas_h1_20"]).reset_index(drop=True)
vu = np.sqrt(c.atr_m5_14 * c.seas_h1_20).to_numpy()
pos = np.r_[c.pos, c.pos]; side = np.r_[np.ones(len(c), int), -np.ones(len(c), int)]
VU = np.r_[vu, vu]; close = np.r_[c.close, c.close]; spr = np.r_[c.spread_px, c.spread_px]
ref = close + np.where(side > 0, spr, 0.0)                      # expected market fill
rows = []
res = {}
for model in ("zero", "profile"):
    costs = Costs(spread_model=model)
    mkt = Market.from_frame(dev_frame(model), costs)
    floor_ok = VU >= (spr + 0.07) / 0.08 - 0.07
    for kind, off, exp_ in (("market", 0.0, 1), ("limit", -0.2, 10), ("stop", 0.2, 10)):
        ev = pd.DataFrame({"pos": pos, "side": side, "entry_kind": kind, "entry_price": ref + side * off * VU,
                           "expiry": exp_, "sl_dist": VU, "tp_dist": 0.75 * VU, "max_bars": 120})
        lab = label_events(mkt, ev, costs, anchor="fill")
        filled = (lab.exit_reason != "no_fill").to_numpy()
        res[(model, kind)] = (lab, filled)
    mk_lab, mk_f = res[(model, "market")]
    for kind in ("market", "limit", "stop"):
        lab, f = res[(model, kind)]
        both = f & mk_f
        for name, m in (("all", np.ones(len(f), bool)), ("floor_ok", floor_ok)):
            ff = f & m
            rows.append({"cost": model, "entry": kind, "subset": name, "fill_rate": ff.sum() / m.sum(),
                         "win": (lab.r[ff] > 0).mean(), "exp": lab.r[ff].mean(),
                         "market_win_same_cands": (mk_lab.r[both & m] > 0).mean(),
                         "market_exp_same_cands": mk_lab.r[both & m].mean()})
out = pd.DataFrame(rows)
out.to_csv(OUT / "entry.csv", index=False)
print(out.round(3).to_string(index=False))
