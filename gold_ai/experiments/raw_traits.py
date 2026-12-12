"""Descriptive: traits of the RAW candidates (before any model / filter) of every engine in BOOK5 and TRIAD."""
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
WIN = {"2019-23": ("2019-01-01", "2023-12-31"), "2024-26": ("2024-01-01", "2026-11-05")}


def raw_sets(b) -> dict[str, pd.DataFrame]:
    """Each: pos (bar position of the entry minute), side, r."""
    idx = b.index
    def at(times):
        tt = pd.DatetimeIndex(pd.to_datetime(times, utc=True))
        tt = tt.tz_convert(idx.tz) if idx.tz is not None else tt.tz_convert(None)
        p = idx.get_indexer(tt, method="pad")
        return p
    S = {}
    c = pd.read_parquet(OUT / "cands.parquet", columns=["m", "side"]); P = pd.read_parquet(OUT / "preds_notarget.parquet", columns=["r"])
    S["MODEL pools"] = pd.DataFrame({"pos": c["m"].to_numpy() + 1, "side": c["side"].to_numpy(), "r": P["r"].to_numpy()})
    cs = costs(); r5 = r50_trades(b, cs["commission_lot_rt"] / cs["contract_oz"])["partial"]
    S["$50"] = pd.DataFrame({"pos": r5["m"].to_numpy() + 1, "side": r5["side"].to_numpy(), "r": r5["r"].to_numpy()})
    z = pd.read_parquet(DATASETS / "zones_v2" / "trades.parquet", columns=["j", "side", "r"])
    S["ZONES"] = pd.DataFrame({"pos": z["j"].to_numpy(), "side": z["side"].to_numpy(), "r": z["r"].to_numpy()})
    k = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "exit", "r"]); k = k[k["exit"] == POOL_EXIT]
    S["COMP"] = pd.DataFrame({"pos": k["m"].to_numpy() + 1, "side": k["side"].to_numpy(), "r": k["r"].to_numpy()})
    lv = pd.read_parquet(DATASETS / "raw_cands" / "levels.parquet", columns=["entry_time", "side", "r", "filled"])
    lv = lv[lv["filled"].astype(bool)]
    S["LEVELS (ours + TRIAD)"] = pd.DataFrame({"pos": at(lv["entry_time"]), "side": lv["side"].to_numpy(), "r": lv["r"].to_numpy()})
    i5 = pd.read_parquet(TS + "intra5_rows.parquet", columns=["entry_time", "side", "r"])
    S["T_TREND"] = pd.DataFrame({"pos": at(i5["entry_time"]), "side": i5["side"].to_numpy(), "r": i5["r"].to_numpy()})
    sw = pd.read_parquet(TS + "filter1_swarm_BASE.parquet", columns=["entry_time", "side", "r"])
    S["T_SWARM (2025+)"] = pd.DataFrame({"pos": at(sw["entry_time"]), "side": sw["side"].to_numpy(), "r": sw["r"].to_numpy()})
    return {n: d[(d["pos"] >= 0) & d["r"].notna()].reset_index(drop=True) for n, d in S.items()}


def main() -> None:
    b = load()
    tday = pd.to_datetime(b["tday"].to_numpy())
    tr4 = trend_sign(b, "4h")
    ny = b["ny_mod"].to_numpy() // 60
    close = b["close"].to_numpy()
    dclose = pd.Series(close, index=tday).groupby(level=0).last()
    dret = dclose.pct_change()
    mret = dclose.groupby(dclose.index.to_period("M")).last().pct_change()
    datr = pd.Series(b["atr"].to_numpy(), index=tday).groupby(level=0).median()
    vol_rel = (datr / datr.rolling(250, min_periods=60).median().shift(1))
    alld = pd.DatetimeIndex(dclose.index)
    S = raw_sets(b)
    rows, daily = [], {}
    for name, d in S.items():
        d = d.assign(t=tday[d["pos"]], tr=tr4[d["pos"]], h=ny[d["pos"]])
        d["with"] = d["tr"] == d["side"]
        d["sess"] = np.select([(d["h"] >= 18) | (d["h"] < 2), d["h"] < 8], ["Asia", "London"], "NY")
        d["vol"] = pd.cut(vol_rel.reindex(d["t"]).to_numpy(), [0, 0.85, 1.15, 99], labels=["low", "mid", "high"])
        d["mup"] = mret.reindex(d["t"].dt.to_period("M")).to_numpy() > 0
        daily[name] = d.groupby("t")["r"].sum()
        for w, (a, z) in WIN.items():
            q = d[(d["t"] >= a) & (d["t"] <= z)]
            if len(q) < 200:
                continue
            days = alld[(alld >= a) & (alld <= z)]
            dd = q.groupby("t")["r"].sum().reindex(days, fill_value=0.0)
            if name.startswith("T_SWARM"):
                days = days[days >= "2025-01-01"]; dd = dd.reindex(days)
            buy, sell = q[q["side"] > 0], q[q["side"] < 0]
            g = lambda m: q.loc[m, "r"].mean()
            rows.append({
                "engine": name, "window": w, "trades": len(q), "per_day": len(q) / len(days),
                "days_with_trades%": 100 * (q.groupby("t").size().reindex(days).notna().mean()),
                "R/trade": q["r"].mean(), "win%": 100 * (q["r"] > 0).mean(),
                "avg_win": q.loc[q["r"] > 0, "r"].mean(), "avg_loss": q.loc[q["r"] <= 0, "r"].mean(),
                "buy_share%": 100 * len(buy) / len(q), "R_buy": buy["r"].mean(), "R_sell": sell["r"].mean(),
                "with_H4_trend%": 100 * q["with"].mean(), "R_with_trend": g(q["with"]), "R_against_trend": g(~q["with"] & (q["tr"] != 0)),
                "corr_daily_R_vs_gold_day_ret": dd.corr(dret.reindex(days)),
                "R_buy_rising_months": g((q["side"] > 0) & q["mup"]), "R_buy_falling_months": g((q["side"] > 0) & ~q["mup"]),
                "R_sell_rising_months": g((q["side"] < 0) & q["mup"]), "R_sell_falling_months": g((q["side"] < 0) & ~q["mup"]),
                "Asia%": 100 * (q["sess"] == "Asia").mean(), "R_Asia": g(q["sess"] == "Asia"),
                "London%": 100 * (q["sess"] == "London").mean(), "R_London": g(q["sess"] == "London"),
                "NY%": 100 * (q["sess"] == "NY").mean(), "R_NY": g(q["sess"] == "NY"),
                "R_low_vol": g(q["vol"] == "low"), "R_mid_vol": g(q["vol"] == "mid"), "R_high_vol": g(q["vol"] == "high"),
                "top10_days%_of_total": 100 * dd.nlargest(10).sum() / dd.sum() if dd.sum() > 0 else np.nan,
                "daily_Sharpe_raw": dd.mean() / dd.std() * np.sqrt(252),
                "R_by_year": q.groupby(q["t"].dt.year)["r"].mean().round(3).to_dict(),
            })
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "raw_traits.csv", index=False)
    D = pd.DataFrame(daily).reindex(alld[(alld >= "2025-01-01") & (alld <= "2026-11-05")]).fillna(0.0)
    C = D.corr().round(2); C.to_csv(REPORTS / "raw_traits_corr.csv")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 60)
    print(R.drop(columns=["R_by_year"]).set_index(["engine", "window"]).T.round(3).to_string())
    for _, x in R.iterrows():
        print(x["engine"], x["window"], x["R_by_year"])
    print("raw daily correlation 2025-01..2026-11\n", C.to_string())


if __name__ == "__main__":
    main()
