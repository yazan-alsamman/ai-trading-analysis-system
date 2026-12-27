"""Shape of REF trades agreed by the 18 v2b model engines (within 15 bars) on DEV 2021-01 .. 2025-06:
trades per day, distinct entry moments per day (trades within 30 bars of each other = one moment), hours,
buys vs sells by year, with/against H4 trend, which REF engines. Full REF shown for comparison."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import load
from .sub_agree_checks import picks, split
from .sub_overlap import DEV
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates
from .sub_test import V2B_DROP
from .trend_filter import trades as ref_trades


def moments(pos: np.ndarray, gap: int = 30) -> int:
    p = np.sort(pos); return int(1 + (np.diff(p) > gap).sum()) if len(p) else 0


def profile(R: pd.DataFrame, b, name: str) -> None:
    days = pd.bdate_range(*DEV); n = R.groupby("t").size().reindex(days, fill_value=0)
    m = R.groupby("t")["pos"].apply(lambda s: moments(s.to_numpy())).reindex(days, fill_value=0)
    big = R.groupby("t")["pos"].apply(lambda s: np.bincount(np.cumsum(np.r_[0, np.diff(np.sort(s.to_numpy())) > 30])).max())
    print(f"\n######## {name}")
    print(f"trades/day mean {n.mean():.1f} median {n.median():.0f} max {n.max()} | days with 0 trades {100 * (n == 0).mean():.0f}%")
    print(f"distinct moments/day (30 min apart) mean {m.mean():.1f} median {m.median():.0f} | "
          f"share of a day's trades in its biggest moment: {100 * big.sum() / n[n > 0].sum():.0f}%")
    h = pd.Series(b.index[R["pos"].to_numpy()].hour, index=R.index)
    ses = pd.cut(h, [-1, 6, 12, 16, 20, 24], labels=["Asia 0-7", "London 7-13", "NY open 13-17", "NY late 17-21", "21-24"])
    print("by session (UTC):"); print(R.groupby(ses, observed=True)["r"].agg(share=lambda x: round(100 * len(x) / len(R), 1), R="mean").round(3).to_string())
    y = R.groupby([R["t"].dt.year, "side"])["r"].agg(["size", "mean"]).unstack()
    out = pd.DataFrame({"buys%": 100 * y[("size", 1)] / (y[("size", 1)] + y[("size", -1)]), "R_buy": y[("mean", 1)], "R_sell": y[("mean", -1)]})
    print("by year:"); print(out.round(3).to_string())
    print("with/against H4 trend:", R.groupby("against")["r"].agg(["size", "mean"]).round(3).to_dict("index"))
    print("by REF engine (share %):", (100 * R["src"].value_counts(normalize=True)).round(1).to_dict())


def main() -> None:
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    G = pd.read_csv(REPORTS / "sub_step4_gate.csv").set_index("engine")
    eng = [e for e in G.index[G["PASS"]] if e not in V2B_DROP and CH.loc[e, "option"] != "no_model"]
    X = pd.concat([picks(C, P, e, CH.loc[e, "combo"], float(CH.loc[e, "option"][1:])) for e in eng])
    R = pd.concat([d.assign(src=n) for n, d in ref_trades(b).items()], ignore_index=True)
    R = R[(R["t"] >= DEV[0]) & (R["t"] <= DEV[1])].reset_index(drop=True)
    gold = b["close"].resample("YE").last(); print("gold yearly change %:", (100 * gold.pct_change()).loc["2021":"2025"].round(0).to_dict())
    profile(R, b, "FULL REF")
    profile(R[split(R, X, 15)].reset_index(drop=True), b, "REF AGREED ONLY (w=15)")


if __name__ == "__main__":
    main()
