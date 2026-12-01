"""INTRA-F Phase D (docs/INTRA_F.md): cost, delay and seed stress tests on 2025. One run. Writes reports/intra_f_d.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import STD, load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW, CostModel  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

P = config.DATA / "processed"
SEP = pd.read_parquet(P / "intra_f_sep_book.parquet")
WIN = {"MAIN": pd.period_range("2025-07", "2025-12", freq="M"), "ROBUST": pd.period_range("2025-04", "2025-06", freq="M")}
SEP = SEP[SEP.m.isin(WIN["MAIN"].append(WIN["ROBUST"]))].reset_index(drop=True)
D = load(); bars = D["bars"]; idx = bars.index
i = SEP.i.to_numpy(); s = SEP.side.to_numpy()
cal = cal_mod.load_all()
fe = day_end_utc(D["day"][i])
nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
RAW2 = CostModel(spread_mult=2.0)


def sim(cost, delay=0):
    t = simulate(bars, pd.DataFrame({"ts": idx[i + delay], "side": s, "entry_type": "market", "sl_dist": 15.0,
                                     "force_exit_ts": fe}), cost)
    return pd.Series(np.where(t.filled, t.r, np.nan), index=SEP.index)


def summ(name, r, book=SEP):
    out = {"test": name}
    for wn, months in WIN.items():
        m = book.m.isin(months).to_numpy() & np.isfinite(r.to_numpy())
        x = r[m]
        out[f"{wn} R"] = x.mean(); out[f"{wn} t"] = x.mean() / (x.std() / np.sqrt(len(x))); out[f"{wn} n"] = len(x)
    return out


rows = []
base = sim(GOLD_FXPRO_RAW); rows.append(summ("research (Raw, entry +0)", base))
assert np.allclose(base.to_numpy(), SEP.r.to_numpy(), atol=1e-9, equal_nan=True), "re-simulation does not reproduce the book"
std = sim(STD); rows.append(summ("COST: STANDARD", std))
rows.append(summ("COST: Raw, spread ×2", sim(RAW2)))
d1 = sim(GOLD_FXPRO_RAW, 1); rows.append(summ("DELAY: +1 bar", d1))
rows.append(summ("DELAY: +2 bars", sim(GOLD_FXPRO_RAW, 2)))
print("cost/delay done", flush=True)

# SEEDS 3/4/5: re-run the SEPARATE selection with other seeds (same code as scripts/intra_f_b.py)
src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0]
src = src.replace("for seed in (0, 1, 2):", "for seed in (3, 4, 5):")
ns = {}
exec(src, ns)
parts = []
for f in ns["FIVE"]:
    X, feats = ns["rows"]([f]); p = ns["score"](X, feats)
    parts.append(ns["select"](X, p, 5))
    print(f, "seeds 3-5", flush=True)
SEP2 = ns["one_side"](pd.concat(parts, ignore_index=True))
SEP2 = SEP2[SEP2.m.isin(WIN["MAIN"].append(WIN["ROBUST"]))]
rows.append(summ("SEEDS 3/4/5", SEP2.r.reset_index(drop=True), SEP2.reset_index(drop=True)))
k1 = set(zip(SEP.i, SEP.side)); k2 = set(zip(SEP2.i, SEP2.side))
overlap = len(k1 & k2) / max(len(k1), 1)
T = pd.DataFrame(rows)
g = T.set_index("test")
PASS = {
    "COST (STANDARD)": g.loc["COST: STANDARD", "MAIN R"] >= 0.10 and g.loc["COST: STANDARD", "ROBUST R"] > 0,
    "DELAY (+1 bar)": g.loc["DELAY: +1 bar", "MAIN R"] >= 0.10 and g.loc["DELAY: +1 bar", "ROBUST R"] > 0,
    "SEEDS (3/4/5)": g.loc["SEEDS 3/4/5", "MAIN R"] >= 0.15 and g.loc["SEEDS 3/4/5", "ROBUST R"] > 0,
}
verdict = "ALL PASS → 2026 test allowed" if all(PASS.values()) else "FAIL: " + ", ".join(k for k, v in PASS.items() if not v)
md = ["# INTRA-F Phase D — stress tests on 2025 ($15 stop, no target, no cap)\n", "Pre-registration: docs/INTRA_F.md (Phase D). One run.\n",
      T.round(3).to_markdown(index=False), f"\nSeeds 3/4/5 share the same (minute, side) with the 0/1/2 book for {overlap:.0%} of picks.\n",
      "\n".join(f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in PASS.items()), f"\n# Verdict: **{verdict}**"]
(config.REPORTS / "intra_f_d.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
