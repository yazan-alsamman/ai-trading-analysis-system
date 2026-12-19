"""Model 3 → RULE: Asia range break after a quiet day. Explicit rule only, no model. Fixed 2026-11-25 BEFORE looking at 2023+.

HOW THE RULE WAS CHOSEN (learning years 2016–2022 only; ~36 looks: 9 conditions × 4 trade structures, counted as exploration):
  the model said breaks are more likely after a narrow Asia range, a quiet previous day and a calm vol regime. On the trade,
  only "quiet previous day" kept a positive average in BOTH 2016–18 (+0.030R) and 2019–22 (+0.026R); narrow ranges raised the
  break rate but lowered the trade result (small risk → costs and false first breaks).
RULE: at 02:00 New York, if |previous day close − open| ≤ 0.30 × D1 ATR:
  buy stop at Asia high + 0.1 × H1 ATR and sell stop at Asia low − 0.1 × H1 ATR (first fill cancels the other, live until 12:00 NY);
  SL = the other side of the Asia range; no TP; held through news; closed at 16:55 NY. Raw costs. One setup per day at most.
CONTROL: the same trade on every day (no condition).
GATE (1 trial): VALID 2023–25 ≥ 100 trades, avg net R ≥ +0.05, t ≥ 1.5. Only then the one-shot 2026 test (`--final`).
"""
import sys

import numpy as np
import pandas as pd

from tsr import config, m2r
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.levels import day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
FINAL = "--final" in sys.argv
D = m2r.load(allow_lockbox=FINAL)
bars, lv, arr, idx = D.bars, D.lv, D.arr, D.idx
mins, day = arr["mins"], lv["day"].to_numpy()
A = arr["atr_h1"]

dec = np.flatnonzero((mins == 479) & np.isfinite(A))
dec = dec[dec + 1 < len(bars)]
dec = dec[(day[dec + 1] == day[dec]) & (mins[dec + 1] >= 480)]
ash, asl = lv.ash.to_numpy()[dec + 1], lv.asl.to_numpy()[dec + 1]
ok = np.isfinite(ash) & np.isfinite(arr["atr_d1"][dec]) & np.isfinite(arr["prev_day_ret"][dec])
dec, ash, asl = dec[ok], ash[ok], asl[ok]
days = pd.DatetimeIndex(day[dec])
e12 = idx.searchsorted(m2r.ny_time_utc(days, 12), side="left") - 1
keep = e12 > dec
dec, ash, asl, days, e12 = dec[keep], ash[keep], asl[keep], days[keep], e12[keep]
a = A[dec]
rule = np.abs(arr["prev_day_ret"][dec]) / arr["atr_d1"][dec] <= 0.30

fe = day_end_utc(days)
legs = [pd.DataFrame({"ts": idx[dec], "side": 1, "entry_type": "stop", "entry_price": ash + 0.1 * a, "expiry_bars": e12 - dec,
                      "sl": asl, "force_exit_ts": fe, "k": np.arange(len(dec))}),
        pd.DataFrame({"ts": idx[dec], "side": -1, "entry_type": "stop", "entry_price": asl - 0.1 * a, "expiry_bars": e12 - dec,
                      "sl": ash, "force_exit_ts": fe, "k": np.arange(len(dec))})]
r = m2r.first_fill(simulate(bars, pd.concat(legs, ignore_index=True), RAW), len(dec))
yr = D.year[dec]

rows = []
for label, sel in (("RULE", rule), ("CONTROL (every day)", np.ones(len(dec), bool))):
    for pn, m, yrs in (("learn 2016-18", yr < 2019, 3), ("OOS 2019-22", (yr >= 2019) & (yr <= 2022), 4),
                       ("VALID 2023-25", (yr >= 2023) & (yr <= 2025), 3), ("2026", yr == 2026, 0.9)):
        x = r[sel & m & np.isfinite(r)]
        if len(x) > 2:
            rows.append({"variant": label, "period": pn, "days": int((sel & m).sum()), "trades": len(x),
                         "per_week": len(x) / (yrs * 52), "win": (x > 0).mean(), "avg_R": x.mean(), "total_R": x.sum(),
                         "t": x.mean() / (x.std(ddof=1) / np.sqrt(len(x))),
                         "max_DD_R": float((np.cumsum(x) - np.maximum.accumulate(np.cumsum(x))).min())})
T = pd.DataFrame(rows)
q = T[(T.variant == "RULE") & (T.period == "VALID 2023-25")].iloc[0]
ok = q.trades >= 100 and q.avg_R >= 0.05 and q.t >= 1.5
md = [__doc__.replace("\n", "  \n"), "## Results (net R, Raw costs)\n", T.round(3).to_markdown(index=False),
      f"\n## Verdict (VALID gate)\n**{'PASS' if ok else 'FAIL'}** — {q.trades:.0f} trades, avg {q.avg_R:+.3f}R, t {q.t:.2f}"]
(config.REPORTS / ("model_asia_rule_2026.md" if FINAL else "model_asia_rule.md")).write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
