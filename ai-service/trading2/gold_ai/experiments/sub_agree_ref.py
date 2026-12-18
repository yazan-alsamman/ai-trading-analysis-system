"""REF trades on DEV split by whether the v2b book also picked them (exact bar+side, or same side within 15 bars).
'model only' = agreement counted only with v2b engines that use a model (no-model copies of REF engines agree trivially)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import load
from .sub_overlap import DEV, book_trades, near
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates
from .sub_test import V2B_DROP
from .trend_filter import trades as ref_trades


def main() -> None:
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    V = book_trades(b, C); V = V[~V["engine"].isin(V2B_DROP)]
    CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    Vm = V[V["engine"].map(CH["option"]) != "no_model"]
    R = pd.concat([d.assign(src=n) for n, d in ref_trades(b).items()], ignore_index=True)
    R = R[(R["t"] >= DEV[0]) & (R["t"] <= DEV[1])].reset_index(drop=True)
    rows = []
    for vname, X in (("all v2b", V), ("model only", Vm)):
        key = pd.MultiIndex.from_arrays([X["pos"], X["side"]])
        R["ex"] = pd.MultiIndex.from_arrays([R["pos"], R["side"]]).isin(key)
        R["nr"] = near(R["pos"].to_numpy(), R["side"].to_numpy(), X["pos"].to_numpy(), X["side"].to_numpy(), 15)
        for src in ["ALL"] + sorted(R["src"].unique()):
            g = R if src == "ALL" else R[R["src"] == src]
            rows.append({"agree_with": vname, "ref_engine": src, "trades": len(g), "agreed_%": 100 * g["nr"].mean(),
                         "R_agreed": g.loc[g["nr"], "r"].mean(), "R_not": g.loc[~g["nr"], "r"].mean(),
                         "R_exact": g.loc[g["ex"], "r"].mean()})
        if vname == "model only":
            y = R.groupby([R["t"].dt.year, "nr"])["r"].mean().unstack()
            y.columns = ["R_not", "R_agreed"]; print("by year (model only, within 15 bars):"); print(y.round(3).to_string())
    O = pd.DataFrame(rows); pd.set_option("display.width", 220); print(O.round(3).to_string(index=False))
    O.to_csv(REPORTS / "sub_agree_ref_dev.csv", index=False)


if __name__ == "__main__":
    main()
