"""Model 2 → RULES: trade the expansion conditions the model taught us, with explicit rules only (no model). 2026-11-25.

RULE (read from the explanation of 2016–2022 only, fixed before this test):
  decision every 30 min (M30 close) between 06:30 and 11:00 New York, not on Monday, AND
  (a high-impact USD release is due within the next 120 minutes OR M1 ATR / H1 ATR > 0.19).
  Only the FIRST qualifying decision of each day is traded (one setup per day).
STRUCTURES (A = H1 ATR at the decision; both: one order cancels the other, live 120 min, no TP, closed at 16:55 NY):
  A  buy stop at close + 1 A / sell stop at close − 1 A, SL = the decision close (risk 1 A)
  B  same entries, SL 1.5 A from entry
NEWS HANDLING (two variants each): "exit5" = closed 5 min before the next high USD release (house rule);
  "hold" = kept through the release (stop slippage unchanged — optimistic on news spikes).
CONTROL: the same structures on the first decision of EVERY day 06:30–11:00 (no rule) — the rule must beat it.
GATES (fixed before running, 4 trials): judged on VALID 2023–25 — ≥ 100 trades, avg net R ≥ +0.05, t ≥ 1.5, and avg R > 0
  on OOS 2019–22 (the years the rule was read from, so that part is in-sample). Only variants that PASS get the one-shot 2026
  test (`--final`; gold lockbox is already spent).
"""
import sys

import numpy as np
import pandas as pd

from tsr import config, m2r
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.features import next_news_utc
from tsr.levels import day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
FINAL = "--final" in sys.argv
D = m2r.load(allow_lockbox=FINAL)
bars, lv, arr, idx = D.bars, D.lv, D.arr, D.idx
mins, day = arr["mins"], lv["day"].to_numpy()
c, A = arr["close"], arr["atr_h1"]

dec = np.flatnonzero((mins >= 749) & (mins <= 1019) & ((mins + 1) % 30 == 0) & np.isfinite(A) & np.isfinite(arr["atr_m1"]))
if not FINAL:
    dec = dec[D.year[dec] <= 2025]
bt = (idx[dec] + pd.Timedelta(minutes=1)).tz_localize(None).to_numpy("datetime64[ns]")
j = np.searchsorted(D.news, bt)
min_to_news = np.where(j < len(D.news), (D.news[np.clip(j, 0, len(D.news) - 1)] - bt) / np.timedelta64(1, "m"), 1e9)
rule = (arr["dow"][dec] != 0) & ((min_to_news <= 120) | (arr["atr_m1"][dec] / A[dec] > 0.19))


def first_per_day(sel):
    d = dec[sel]
    return d[~pd.Series(day[d]).duplicated().to_numpy()]


def trades(d, sl_mode, news):
    a = A[d]
    ts = idx[d]
    fe = day_end_utc(pd.DatetimeIndex(day[d]))
    if news == "exit5":
        nx = next_news_utc(D.cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
        fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
    legs = []
    for sd in (1, -1):
        e = c[d] + sd * a
        legs.append(pd.DataFrame({"ts": ts, "side": sd, "entry_type": "stop", "entry_price": e, "expiry_bars": 120,
                                  "sl": c[d] if sl_mode == "A" else e - sd * 1.5 * a, "force_exit_ts": fe,
                                  "k": np.arange(len(d))}))
    r = m2r.first_fill(simulate(bars, pd.concat(legs, ignore_index=True), RAW), len(d))
    return pd.DataFrame({"year": D.year[d], "r": r}).dropna()


def stats(t):
    out = []
    for pn, m in (("learn 2016-18", t.year < 2019), ("OOS 2019-22", (t.year >= 2019) & (t.year <= 2022)),
                  ("VALID 2023-25", (t.year >= 2023) & (t.year <= 2025)), ("2026", t.year == 2026)):
        r = t.r[m]
        if len(r):
            out.append({"period": pn, "trades": len(r), "per_week": len(r) / ((3 if pn[0] in "lV" else 4 if pn[0] == "O" else 0.9) * 52),
                        "win": (r > 0).mean(), "avg_R": r.mean(), "total_R": r.sum(),
                        "t": r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 2 else np.nan})
    return pd.DataFrame(out)


rows, md = [], [__doc__.replace("\n", "  \n")]
for sl_mode in ("A", "B"):
    for news in ("exit5", "hold"):
        for label, sel in (("RULE", rule), ("CONTROL", np.ones(len(dec), bool))):
            S = stats(trades(first_per_day(sel), sl_mode, news))
            S.insert(0, "variant", f"{sl_mode}-{news} {label}")
            rows.append(S)
T = pd.concat(rows, ignore_index=True)
verdict = []
for v in T.variant.unique():
    if "CONTROL" in v:
        continue
    o = T[(T.variant == v) & (T.period == "OOS 2019-22")].iloc[0]
    q = T[(T.variant == v) & (T.period == "VALID 2023-25")].iloc[0]
    ok = q.trades >= 100 and q.avg_R >= 0.05 and q.t >= 1.5 and o.avg_R > 0
    verdict.append(f"- {v}: {'PASS' if ok else 'FAIL'} (VALID {q.trades:.0f} trades, avg {q.avg_R:+.3f}R, t {q.t:.2f}; OOS avg {o.avg_R:+.3f}R)")
md += ["## Results (net R, Raw costs)\n", T.round(3).to_markdown(index=False), "\n## Verdict\n", "\n".join(verdict)]
name = "model_expansion_rules_2026.md" if FINAL else "model_expansion_rules.md"
(config.REPORTS / name).write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
