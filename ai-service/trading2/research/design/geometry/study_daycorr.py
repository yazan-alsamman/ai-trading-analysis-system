"""Study 8: how correlated are same-day labels? Generic candidates (every M5 close, DEV), recommended
geometry (SL 1 VU, TP 0.75 SL, h 120, today's cost, floor-ok). Design effect = variance of the daily mean win
divided by the binomial variance p(1-p)/n_day; effective trades per day = n_day / design effect.
Also time-out R distribution. Output: out/daycorr.txt"""
import numpy as np
import pandas as pd
from common import OUT, candidates, dev_frame
from engine.config import Costs
from label import Market, label_events

c = candidates()
c = c[c.entry_ok].dropna(subset=["atr_m5_14", "seas_h1_20"]).reset_index(drop=True)
vu = np.sqrt(c.atr_m5_14 * c.seas_h1_20).to_numpy()
costs = Costs(spread_model="profile")
df = dev_frame("profile")
sp = df["spread_px"].to_numpy()
mkt = Market.from_frame(df, costs)
ok = vu >= (sp[c.pos.to_numpy() + 1] + 0.07) / 0.08 - 0.07
c, vu = c[ok].reset_index(drop=True), vu[ok]
lines = []
for side in (1, -1):
    ev = pd.DataFrame({"pos": c.pos, "side": side, "sl_dist": vu, "tp_dist": 0.75 * vu, "max_bars": 120})
    lab = label_events(mkt, ev, costs, anchor="fill")
    lab["day"] = c.time.dt.normalize()
    lab = lab[lab.exit_reason != "no_fill"]
    if side == 1:
        L = lab
    to = lab[lab.exit_reason.isin(["max_bars", "forced"])]
    lines.append(f"side {side}: n={len(lab)} win={lab.win.mean():.3f} timeouts={len(to)/len(lab):.3f} "
                 f"timeout R mean={to.r.mean():.3f} median={to.r.median():.3f} p10={to.r.quantile(.1):.3f} p90={to.r.quantile(.9):.3f} "
                 f"amb={lab.amb.mean():.4f} gap_sl={np.mean(lab.exit_reason=='sl_gap'):.4f}")
    g = lab.groupby("day").win.agg(["mean", "size"])
    g = g[g["size"] >= 10]
    p = lab.win.mean()
    deff = g["mean"].var() / (p * (1 - p) / g["size"].mean())
    lines.append(f"  days={len(g)} candidates/day={g['size'].mean():.1f} design effect={deff:.1f} "
                 f"effective independent trades/day={g['size'].mean() / deff:.2f}")
    # correlation of labels 5, 15, 30, 60, 120 minutes apart (same side)
    w = lab.set_index("pos").win
    for lag in (5, 15, 30, 60, 120, 240):
        a = w.reindex(w.index + lag)
        m = ~np.isnan(a.to_numpy())
        lines.append(f"  corr(win_t, win_t+{lag}min) = {np.corrcoef(w.to_numpy()[m], a.to_numpy()[m])[0, 1]:.3f}")
txt = "\n".join(lines)
(OUT / "daycorr.txt").write_text(txt)
print(txt)
