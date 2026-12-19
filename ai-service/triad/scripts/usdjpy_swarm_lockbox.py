"""USDJPY SWARM one-shot 2026 LOCKBOX test (docs/TRIAD_P4.md, Part 2). Phase M spec unchanged, dates moved to TEST 2026-01 → 11.
Writes data/processed/usdjpy_lb_USDJPY_*.parquet, reports/usdjpy_lb_USDJPY.json and reports/usdjpy_swarm_lockbox.md."""
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
SYM = "USDJPY"
src = open("scripts/intra_f_mm.py", encoding="utf-8").read().split('if __name__ == "__main__":')[0]
REPL = [('bars = load_bars(sym)', 'bars = load_bars(sym, allow_lockbox=True)'),
        ('SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TEST = pd.period_range("2025-04", "2025-12", freq="M")',
         'SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TEST = pd.period_range("2026-01", "2026-11", freq="M")'),
        ('(idx < pd.Timestamp("2026-01-01", tz="UTC"))', '(idx < pd.Timestamp("2026-12-01", tz="UTC"))'),
        ('intra_f_mm_{sym}', 'usdjpy_lb_{sym}')]
for a, b in REPL:
    assert a in src, a
    src = src.replace(a, b)
ns = {"__name__": "usdjpy_lb"}
exec(src, ns)
ns["build"](SYM); ns["run"](SYM)

# ---------------- verdicts + TRIAD comparison
from tsr import config  # noqa: E402

res = json.load(open(config.REPORTS / f"usdjpy_lb_{SYM}.json"))
B = pd.read_parquet(config.DATA / "processed" / f"usdjpy_lb_{SYM}_books.parquet")
B = B[(B.book == "TOP-7") & (B.entry_time >= pd.Timestamp("2026-01-01", tz="UTC"))]


def tday(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


acc = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
ns2 = {}
exec(acc, ns2)
T = ns2["T"]; W = {"v1.2": 1.0, "INTRA-5": 0.5, "INTRA-F": 0.25}
T["u"] = T.r * T.w * T.book.map(W)
tri = T.groupby(tday(T.t_in)).u.sum()
jp = B.groupby(tday(B.entry_time)).r.sum()
END = ns2["END"]
alld = tri.index.union(jp[jp.index < END.tz_localize(None)].index)
t_, j_ = tri.reindex(alld, fill_value=0.0), jp.reindex(alld, fill_value=0.0)
k = 0.25 * t_.std() / j_.std() if j_.std() > 0 else 0.0


def rdd(s):
    eq = s.cumsum(); dd = (eq - eq.cummax()).min()
    return float(eq.iloc[-1] / abs(dd)) if dd < 0 else float("nan")


top = res["TOP-7"]
corr = float(t_.corr(j_))
prob = bool(top["R"] > 0 and top["R"] > top["P-SIDE q95"] and corr <= 0.20 and rdd(t_ + k * j_) > rdd(t_))
md = ["# USDJPY SWARM — one-shot 2026 lockbox test\n",
      "Registration: docs/TRIAD_P4.md Part 2 (before the run). Phase M spec unchanged; TEST 2026-01 → 2026-11. The USDJPY lockbox is now USED.\n",
      pd.DataFrame({bk: res[bk] for bk in ("TOP-7", "SEPARATE")}).to_markdown(),
      f"\nRAW trigger side R: {res['RAW trigger side R']:.3f}; median stop {res['median stop']:.4f}\n",
      f"\n**Strict verdict (Phase M rule, TOP-7): {'PASS' if top['PASS'] else 'FAIL'}**\n",
      f"Daily corr with TRIAD 2026 (to 2026-11-05): {corr:.3f}; TRIAD ret/DD {rdd(t_):.2f} → with USDJPY at ¼ vol (k = {k:.2f}) "
      f"{rdd(t_ + k * j_):.2f}\n",
      f"**Probation verdict: {'PASS' if prob else 'FAIL'}**\n",
      "\n### TOP-7 by month (R)\n", B.groupby(B.entry_time.dt.strftime("%Y-%m")).r.agg(["size", "mean", "sum"]).round(3).to_markdown()]
(config.REPORTS / "usdjpy_swarm_lockbox.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))
