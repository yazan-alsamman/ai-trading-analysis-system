"""Study 1b: blended scalers (ratio stats only; same metrics as study_atr.py). Output: out/atr_blend.csv"""
import numpy as np
import pandas as pd
from common import OUT, candidates

c = candidates()
c = c[c.entry_ok].dropna(subset=["atr_m5_14", "atr_m15_14", "seas_h1_20", "atr_d20", "fwd_rng60"]).copy()
# hour-of-day seasonal factor on the daily ATR: seas / mean(seas over the 24 h) is not causal-cheap,
# so use seas directly; blends are geometric means
c["blend_m5_seas"] = np.sqrt(c.atr_m5_14 * c.seas_h1_20)
c["blend_m15_seas"] = np.sqrt(c.atr_m15_14 * c.seas_h1_20)
c["blend3"] = np.cbrt(c.atr_m5_14 * c.atr_m15_14 * c.seas_h1_20)
c["blend_m15_seas_w"] = c.atr_m15_14 ** 0.3 * c.seas_h1_20 ** 0.7
c["blend_m5_seas_w"] = c.atr_m5_14 ** 0.4 * c.seas_h1_20 ** 0.6
rows = []
for s in ["atr_m5_14", "atr_m15_14", "seas_h1_20", "blend_m5_seas", "blend_m15_seas", "blend3",
          "blend_m15_seas_w", "blend_m5_seas_w"]:
    ratio = c.fwd_rng60 / c[s]
    ym, hm = ratio.groupby(c.year).median(), ratio.groupby(c.hour).median()
    rows.append({"scaler": s, "sd_log": np.log(ratio).std(), "year_spread": ym.max() / ym.min(),
                 "hour_spread": hm.max() / hm.min(), "hour_cv": hm.std() / hm.mean(),
                 "sd_log_15_18": np.log(ratio[(c.hour >= 15) & (c.hour < 18)]).std()})
r = pd.DataFrame(rows).sort_values("sd_log")
r.to_csv(OUT / "atr_blend.csv", index=False)
print(r.round(3).to_string(index=False))
