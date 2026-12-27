"""Descriptive v2: raw-candidate traits per FAMILY, with an equal-horizon measure so sessions/holding time don't bias it.
H-measure: net move over the next H minutes (capped at the trading day's last bar), side-signed, in ATR_H1 units, minus entry spread+commission."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import PKG, REPORTS, costs
from .book_nt_r50 import r50_trades
from .cand_families2 import trend_sign
from .cand_lab import load
from .cand_pool import LAB, POOL_EXIT
from .mp_data import OUT

DATASETS = PKG / "datasets"
TS = "D:/trading_senior/data/processed/"
WIN = {"19-23": ("2019-01-01", "2023-12-31"), "24-26": ("2024-01-01", "2026-11-05")}
H = (60, 240)


def at(idx, times):
    tt = pd.DatetimeIndex(pd.to_datetime(times, utc=True))
    tt = tt.tz_convert(idx.tz) if idx.tz is not None else tt.tz_convert(None)
    return idx.get_indexer(tt, method="pad")


def units(b) -> list[tuple[str, str, pd.DataFrame]]:
    """(engine, family, DataFrame(pos, side, r, held_h))"""
    U = []
    c = pd.read_parquet(OUT / "cands.parquet", columns=["m", "side", "family"])
    P = pd.read_parquet(OUT / "preds_notarget.parquet", columns=["r", "xi"])
    c = c.assign(pos=c["m"] + 1, r=P["r"].to_numpy(), held_h=(P["xi"].to_numpy() - c["m"].to_numpy()) / 60)
    for f, d in c.groupby("family"):
        U.append(("MODEL", f, d))
    cs = costs(); r5 = r50_trades(b, cs["commission_lot_rt"] / cs["contract_oz"])["partial"]
    U.append(("$50", "r50_retouch", r5.assign(pos=r5["m"] + 1, held_h=np.nan)))
    z = pd.read_parquet(DATASETS / "zones_v2" / "trades.parquet", columns=["j", "xi", "side", "r", "kind"])
    z = z.assign(pos=z["j"], held_h=(z["xi"] - z["j"]) / 60)
    for f, d in z.groupby("kind"):
        U.append(("ZONES", f"zone_{f}", d))
    k = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "exit", "r"]); k = k[k["exit"] == POOL_EXIT]
    U.append(("COMP", "composite_macd", k.assign(pos=k["m"] + 1, held_h=np.nan)))
    lv = pd.read_parquet(DATASETS / "raw_cands" / "levels.parquet", columns=["entry_time", "side", "r", "filled", "group", "bars_held"])
    lv = lv[lv["filled"].astype(bool)]
    lv = lv.assign(pos=at(b.index, lv["entry_time"]), held_h=lv["bars_held"] / 60)
    for f, d in lv.groupby("group"):
        U.append(("LEVELS", f"break_{f}", d))
    i5 = pd.read_parquet(TS + "intra5_rows.parquet", columns=["entry_time", "side", "r", "entry_idx", "exit_idx"])
    U.append(("T_TREND", "all", i5.assign(pos=at(b.index, i5["entry_time"]), held_h=(i5["exit_idx"] - i5["entry_idx"]) / 60)))
    sw = pd.read_parquet(TS + "filter1_swarm_BASE.parquet", columns=["entry_time", "side", "r"])
    U.append(("T_SWARM", "all (2025+)", sw.assign(pos=at(b.index, sw["entry_time"]), held_h=np.nan)))
    return [(e, f, d[(d["pos"] >= 0) & d["r"].notna()][["pos", "side", "r", "held_h"]].reset_index(drop=True)) for e, f, d in U]


def main() -> None:
    b = load()
    n = len(b)
    tdv = b["tday"].to_numpy()
    tday = pd.to_datetime(tdv)
    last = pd.Series(np.arange(n)).groupby(tdv).transform("max").to_numpy()
    o, c_ = b["open"].to_numpy(), b["close"].to_numpy()
    spr, atr = b["spread_px"].to_numpy(), b["atr"].to_numpy()
    cs = costs(); comm = cs["commission_lot_rt"] / cs["contract_oz"]
    tr4 = trend_sign(b, "4h"); ny = b["ny_mod"].to_numpy() // 60
    datr = pd.Series(atr, index=tday).groupby(level=0).median()
    vol_rel = datr / datr.rolling(250, min_periods=60).median().shift(1)
    alld = pd.DatetimeIndex(sorted(set(tday)))
    rows = []
    for eng, fam, d in units(b):
        p = d["pos"].to_numpy(); s = d["side"].to_numpy()
        q = d.assign(t=tday[p], with_=tr4[p] == s, tr=tr4[p], h=ny[p])
        cost = (spr[p] + comm) / atr[p]
        for hh in H:
            e = np.minimum(p + hh - 1, last[p])
            q[f"m{hh}"] = s * (c_[e] - o[p]) / atr[p] - cost
        q["sess"] = np.select([(q["h"] >= 18) | (q["h"] < 2), q["h"] < 8], ["Asia", "London"], "NY")
        q["vol"] = pd.cut(vol_rel.reindex(q["t"]).to_numpy(), [0, 0.85, 1.15, 99], labels=["low", "mid", "high"])
        row = {"engine": eng, "family": fam}
        for w, (a, z) in WIN.items():
            x = q[(q["t"] >= a) & (q["t"] <= z)]
            if len(x) < 100:
                continue
            nd = ((alld >= max(pd.Timestamp(a), x["t"].min())) & (alld <= z)).sum()
            g = lambda msk, col="m240": x.loc[msk, col].mean()
            row |= {f"per_day_{w}": len(x) / nd, f"R_own_exit_{w}": x["r"].mean(),
                    f"m60_{w}": x["m60"].mean(), f"m240_{w}": x["m240"].mean(),
                    f"buy_{w}": g(x["side"] > 0), f"sell_{w}": g(x["side"] < 0), f"buy_share_{w}": (x["side"] > 0).mean(),
                    f"with_trend_share_{w}": x["with_"].mean(), f"with_trend_{w}": g(x["with_"]), f"against_trend_{w}": g(~x["with_"] & (x["tr"] != 0)),
                    f"Asia_{w}": g(x["sess"] == "Asia"), f"London_{w}": g(x["sess"] == "London"), f"NY_{w}": g(x["sess"] == "NY"),
                    f"Asia60_{w}": g(x["sess"] == "Asia", "m60"), f"London60_{w}": g(x["sess"] == "London", "m60"), f"NY60_{w}": g(x["sess"] == "NY", "m60"),
                    f"lowvol_{w}": g(x["vol"] == "low"), f"highvol_{w}": g(x["vol"] == "high"),
                    f"held_h_Asia_{w}": x.loc[x["sess"] == "Asia", "held_h"].median(), f"held_h_NY_{w}": x.loc[x["sess"] == "NY", "held_h"].median()}
        rows.append(row)
        print(eng, fam, {k: round(v, 3) for k, v in row.items() if isinstance(v, float) and k.endswith("24-26") and k.startswith(("m240", "with_trend_2", "against", "Asia_", "NY_"))}, flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "raw_traits_family.csv", index=False)


if __name__ == "__main__":
    main()
