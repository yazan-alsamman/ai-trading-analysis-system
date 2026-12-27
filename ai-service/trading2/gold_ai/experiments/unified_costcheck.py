"""Foundation check 1 (cost part): TRIAD and BOOK5 families are costed with different models.
Ours (gold_ai/config/costs.yaml): ask leg pays bar spread + 0.02, commission 0.07/oz round trip, no slippage.
TRIAD (tsr.costs GOLD_FXPRO_RAW): ask leg pays max(spread + 0.05, 0.08), commission 0.07, slippage 0.02 per market fill
(0.05 on stop fills). Here: the per-trade difference in R units, per family. Approximation: spread at the entry bar for
both legs, exits as market fills (stop fills would add 0.03 more on the TRIAD side)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import PKG, REPORTS
from .cand_lab import load
from .unified_universe import universe

DS = PKG / "datasets"; TS = "D:/trading_senior/data/processed/"


def risk_by_source(b) -> pd.DataFrame:
    """(pos, side, risk) per source trade, risk in price units."""
    atr = b["atr"].to_numpy(); idx = b.index
    ex = lambda t: idx.get_indexer(pd.DatetimeIndex(pd.to_datetime(t, utc=True)))
    out = []
    c = pd.read_parquet(DS / "model_pools" / "cands.parquet", columns=["m", "side", "risk"])
    out.append(pd.DataFrame({"pos": c["m"] + 1, "side": c["side"], "risk": c["risk"], "src": "MODEL"}))
    z = pd.read_parquet(DS / "zones_v2" / "trades.parquet", columns=["j", "side", "risk"])
    out.append(pd.DataFrame({"pos": z["j"], "side": z["side"], "risk": z["risk"], "src": "ZONES"}))
    k = pd.read_parquet(DS / "cand_lab" / "n_composite_macd.parquet", columns=["m", "side"]).drop_duplicates()
    out.append(pd.DataFrame({"pos": k["m"] + 1, "side": k["side"], "risk": 2.0 * atr[k["m"]], "src": "COMP"}))
    r5 = pd.read_parquet(DS / "cand_lab" / "r50_retouch_S2T2.parquet", columns=["m", "side"]).drop_duplicates()
    out.append(pd.DataFrame({"pos": r5["m"] + 1, "side": r5["side"], "risk": 1.25 * atr[r5["m"]], "src": "$50"}))
    lv = pd.read_parquet(DS / "raw_cands" / "levels.parquet", columns=["entry_time", "side", "risk", "filled"])
    lv = lv[lv["filled"].astype(bool)]
    out.append(pd.DataFrame({"pos": ex(lv["entry_time"]), "side": lv["side"], "risk": lv["risk"], "src": "LEVELS"}))
    i5 = pd.read_parquet(TS + "intra5_rows.parquet", columns=["entry_time", "side", "risk"])
    out.append(pd.DataFrame({"pos": ex(i5["entry_time"]), "side": i5["side"], "risk": i5["risk"], "src": "T_TREND"}))
    sw = pd.read_parquet(TS + "intra_f_h_rows.parquet", columns=["entry_time", "side"])
    out.append(pd.DataFrame({"pos": ex(sw["entry_time"]), "side": sw["side"], "risk": 15.0, "src": "T_SWARM"}))
    R = pd.concat(out, ignore_index=True)
    return R[R["pos"] >= 0].drop_duplicates(["pos", "side", "src"])


def main() -> None:
    b = load()
    raw = b["spread"].to_numpy() * 0.01 if b["spread"].max() > 5 else b["spread"].to_numpy()   # points -> price if needed
    spx = b["spread_px"].to_numpy()
    raw = spx - 0.02                                                                               # ours = raw (zero-filled) + 0.02
    ours = spx + 0.07
    triad = np.maximum(raw + 0.05, 0.08) + 0.07 + 0.04
    # Parity: TRIAD's r_gross already includes spread and slippage (they are in entry_px/exit_px); r_gross - r = commission.
    lv = pd.read_parquet(DS / "raw_cands" / "levels.parquet", columns=["entry_time", "side", "risk", "r", "r_gross", "filled", "entry_px"])
    lv = lv[lv["filled"].astype(bool)]
    p = b.index.get_indexer(pd.DatetimeIndex(pd.to_datetime(lv["entry_time"], utc=True))); k = p >= 0; lv, p = lv[k], p[k]
    buy = lv["side"].to_numpy() > 0
    got = lv["entry_px"].to_numpy() - b["open"].to_numpy()[p]
    par = {"commission_x_risk_median": float(np.median((lv["r_gross"] - lv["r"]) * lv["risk"])),
           "buy_entry_minus_expected_median": float(np.median(got[buy] - (np.maximum(raw[p][buy] + 0.05, 0.08) + 0.02))),
           "sell_entry_minus_open_median": float(np.median(got[~buy]))}
    print("parity (LEVELS rows vs TRIAD cost formula):", {k_: round(v, 4) for k_, v in par.items()}, flush=True)
    R = risk_by_source(b)
    R["t"] = pd.to_datetime(b["tday"].to_numpy()[R["pos"]])
    R["diff_R"] = (triad[R["pos"]] - ours[R["pos"]]) / R["risk"]
    R["ours_cost_R"] = ours[R["pos"]] / R["risk"]
    R["period"] = np.where(R["t"] < "2024-01-01", "2016-23", "2024-26")
    S = R.groupby(["src", "period"]).agg(trades=("risk", "size"), risk_median=("risk", "median"), ours_cost_R=("ours_cost_R", "median"),
                                          triad_minus_ours_R=("diff_R", "median")).round(4)
    pd.set_option("display.width", 200)
    print(S.to_string())
    S.to_csv(REPORTS / "unified_costcheck.csv")
    (REPORTS / "unified_costcheck_log.txt").write_text(str(par) + "\n\n" + S.to_string(), encoding="utf-8")


if __name__ == "__main__":
    main()
