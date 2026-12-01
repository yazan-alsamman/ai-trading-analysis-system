"""Account guards for v1.2, taken from the GoldLive EA idea (user 2026-11-26). Fixed BEFORE running.

Trades: v1.2 walk-forward 2019 → 2026-01-09 (default seed) + the official 2026 lockbox trades; weights kept (top 2% = 2R).
Guards (applied at each new signal, in time order; a skipped trade frees nothing else — the ≤ 3-position book is kept):
  DAY-2R / DAY-3R   no new trades for the rest of the NY trading day once that day's CLOSED trades lost ≥ 2R / 3R
  OPEN-3R / OPEN-4R no new trade if the open trades' risk (sum of weights) + the new one would exceed 3R / 4R
GATE (per guard): return ÷ max DD (in R, not compounded) higher than v1.2 in BOTH OOS 2019–22 and VALID 2023–25, not lower in
  2026, and total R cut by no more than 15% in each period.
DD-STOP (report only — a stop is a policy, not an edge): with compounding at 1% / 2% / 3% risk from $10,000 on 2019-01 → 2026-11,
  when would a 15% / 20% / 25% drawdown-from-peak stop have fired, and what did the system do afterwards.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.pipeline import apply_v12, build_trades, walk_forward

bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
p, _ = walk_forward(t, X)
d = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], bars, COST)
d = d.assign(exit_time=bars.index[np.minimum(d.exit_idx.to_numpy(), len(bars) - 1)])[["entry_time", "exit_time", "risk", "r", "w"]]
lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])
lbars = load_bars("XAUUSD", allow_lockbox=True)
lb["exit_time"] = lbars.index[np.minimum(lb.exit_idx.to_numpy(), len(lbars) - 1)]
T = pd.concat([d, lb[["entry_time", "exit_time", "risk", "r", "w"]]], ignore_index=True)
T["entry_time"], T["exit_time"] = pd.to_datetime(T.entry_time, utc=True), pd.to_datetime(T.exit_time, utc=True)
T = T.sort_values("entry_time").reset_index(drop=True)
T["pnl"] = T.w * T.r
ny = T.entry_time.dt.tz_convert("America/New_York")
T["tday"] = (ny + pd.Timedelta(hours=6)).dt.date
ent = T.entry_time.dt.tz_convert(None).to_numpy("datetime64[ns]")
ext = T.exit_time.dt.tz_convert(None).to_numpy("datetime64[ns]")


def apply_guard(kind, lim):
    take = np.ones(len(T), bool)
    for k in range(len(T)):
        prev = np.flatnonzero(take[:k])
        if kind == "DAY":
            same = prev[(T.tday.to_numpy()[prev] == T.tday.iat[k]) & (ext[prev] <= ent[k])]
            if T.pnl.to_numpy()[same].sum() <= -lim:
                take[k] = False
        elif kind == "OPEN":
            open_ = prev[ext[prev] > ent[k]]
            if T.w.to_numpy()[open_].sum() + T.w.iat[k] > lim:
                take[k] = False
    return take


PER = {"OOS 2019-22": (2019, 2022), "VALID 2023-25": (2023, 2025), "2026": (2026, 2026)}


def stats(take):
    out = {}
    for pn, (a, b) in PER.items():
        m = take & T.entry_time.dt.year.between(a, b).to_numpy()
        s = T[m].set_index("exit_time").pnl.sort_index()
        eq = s.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(eq) else 0.0
        out.update({f"{pn} trades": int(m.sum()), f"{pn} total R": s.sum(), f"{pn} maxDD R": dd,
                    f"{pn} ret/DD": s.sum() / abs(dd) if dd < 0 else np.nan})
    return out


rows = [{"guard": "v1.2 (none)", **stats(np.ones(len(T), bool))}]
for kind, lim in (("DAY", 2), ("DAY", 3), ("OPEN", 3), ("OPEN", 4)):
    rows.append({"guard": f"{kind}-{lim}R", **stats(apply_guard(kind, lim))})
R = pd.DataFrame(rows).set_index("guard")
b = R.loc["v1.2 (none)"]
ver = []
for g_, r in R.iloc[1:].iterrows():
    ok = all(r[f"{q} ret/DD"] > b[f"{q} ret/DD"] and r[f"{q} total R"] >= 0.85 * b[f"{q} total R"] for q in ("OOS 2019-22", "VALID 2023-25")) \
        and r["2026 ret/DD"] >= b["2026 ret/DD"]
    ver.append(f"- {g_}: **{'PASS' if ok else 'FAIL'}**")


def dd_stop(pct, stop):
    eq, peak, start = 10_000.0, 10_000.0, 10_000.0
    pnl = np.zeros(len(T))
    order = np.argsort(ent, kind="stable")
    fired = None
    for k in order:
        realized = start + pnl[ext <= ent[k]].sum()
        if fired is None:
            peak_k = start + np.maximum.accumulate(np.r_[0, np.cumsum(pnl[np.argsort(ext)][np.sort(ext) <= ent[k]])]).max()
            if realized <= peak_k * (1 - stop / 100):
                fired = (T.entry_time.iat[k], realized)
        lots = max(np.floor(pct / 100 * realized * T.w.iat[k] / (T.risk.iat[k] * 100) / 0.01) * 0.01, 0.01)
        pnl[k] = lots * T.risk.iat[k] * 100 * T.r.iat[k]
    final = start + pnl.sum()
    return fired, final


drows = []
for pct in (1, 2, 3):
    for stop in (15, 20, 25):
        fired, final = dd_stop(pct, stop)
        drows.append({"risk": f"{pct}%", "DD stop": f"{stop}%", "fired on": "never" if fired is None else f"{fired[0]:%Y-%m-%d}",
                      "equity when it fired $": np.nan if fired is None else fired[1],
                      "equity at the end WITHOUT the stop $": final})
DR = pd.DataFrame(drows)
md = [__doc__.replace("\n", "  \n"), f"Trades: {len(T)} (2019-01 → 2026-11-05).\n", "## Guards (R units, not compounded)\n",
      R.round(2).to_markdown(), "\n" + "\n".join(ver), "\n## Drawdown stop — when it would have fired (compound, $10,000 from 2019-01)\n",
      DR.round(0).to_markdown(index=False)]
(config.REPORTS / "v12_guards.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
