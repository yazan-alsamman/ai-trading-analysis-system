"""Owner question (2026-12-12): are the three new pools better than every earlier family set, under the SAME exits
(1.25 ATR banded stop + partial at the dynamic target, or 1.5R) on the SAME days? Analysis only (no model).
Earlier sets: the nine families (research/trials/out/t10_rows.parquet, family direction, filled), the LEVELS book
(t12_engine_trades src P1, used only up to 2025-06-30) and its sister book P2, zones v2 raw, round $50, random."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS, costs
from .cand_lab import entries_ok, load
from .cand_pool import X6, load_dip, load_named, load_pool, LAB
from .exit_lab import context, sim_dyn, stops_targets

ROOT = LAB.parents[2] / "research" / "trials" / "out"
EXITS = [("atr125", "partial"), ("atr125", "fix15"), ("atr125", "level"), ("atr125", "none")]
WINDOWS = {"2024-01..2025-06": ("2024-01-01", "2025-06-30"), "2024-01..2026-11": ("2024-01-01", "2026-11-05")}


def sets(b: pd.DataFrame) -> dict[str, pd.DataFrame]:
    idx = b.index

    def at(times, side, shift):
        k = idx.get_indexer(pd.DatetimeIndex(times).tz_convert("UTC")) + shift
        d = pd.DataFrame({"m": k, "side": np.asarray(side, int)})
        return d[d["m"] >= 0].drop_duplicates(["m", "side"])
    t10 = pd.read_parquet(ROOT / "t10_rows.parquet", columns=["family", "side", "with_trigger", "filled", "sig_time"])
    t10 = t10[(t10["with_trigger"] == 1) & t10["filled"]]
    bk = pd.read_parquet(ROOT / "t12_engine_trades.parquet")
    out = {"random": pd.read_parquet(LAB / "random.parquet", columns=["m", "side"]).drop_duplicates(),
           "nine families (all)": at(t10["sig_time"], t10["side"], 0)}
    for f, g in t10.groupby("family"):
        out[f"  nine: {f}"] = at(g["sig_time"], g["side"], 0)
    for src, g in bk.groupby("src"):
        out[f"book {src}{' (LEVELS)' if src == 'P1' else ''}"] = at(g["entry_time"], g["side"], -1)
    out["zones v2 raw"] = pd.read_parquet(LAB / "zones_v2.parquet", columns=["m", "side"]).drop_duplicates()
    out["round $50 retouch"] = pd.read_parquet(LAB / "r50_retouch_S2T2.parquet", columns=["m", "side"]).drop_duplicates()
    p, d, x = load_pool(), load_dip(), load_named(X6)
    out["NEW: POOL16"], out["NEW: DIP8"], out["NEW: X6"] = (q[["m", "side"]] for q in (p, d, x))
    out["NEW: all three"] = pd.concat([p, d, x])[["m", "side"]].drop_duplicates()
    return out


def main() -> None:
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    ctx = context(b)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    spr = b["spread_px"].to_numpy(np.float64)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    tday = pd.to_datetime(b["tday"].to_numpy())
    rows = []
    for name, cand in sets(b).items():
        cand = cand.sort_values("m").reset_index(drop=True)
        cand = cand[entries_ok(b, cand["m"].to_numpy())].reset_index(drop=True)
        risks, tg = stops_targets(b, cand, ctx, comm)
        js = (cand["m"].to_numpy() + 1).astype(np.int64)
        sd = cand["side"].to_numpy().astype(np.int64)
        for st, tt in EXITS:
            r, w, mfe, _ = sim_dyn(o, h, l, spr, t, flat, js, sd, risks[st].astype(np.float64),
                                tg[st][tt].astype(np.float64), 1 if tt == "partial" else 0, comm)
            q = pd.DataFrame({"tday": tday[js], "r": r}).dropna()
            for wn, (a, z) in WINDOWS.items():
                if "LEVELS" in name and wn != "2024-01..2025-06":
                    continue
                qq = q[(q["tday"] >= a) & (q["tday"] <= z)]
                days = pd.DatetimeIndex(sorted(set(tday[(tday >= a) & (tday <= z)])))
                dd = qq.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
                traded = dd[qq.groupby("tday").size().reindex(days, fill_value=0) > 0]
                rows.append({"set": name, "exit": f"{st}|{tt}", "window": wn, "per_day": len(qq) / len(days),
                             "R/trade": qq["r"].mean(), "days+%": 100 * (traded > 0).mean(),
                             "dSharpe": dd.mean() / dd.std() * np.sqrt(252) if dd.std() > 0 else np.nan})
        print(name, "done", flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "exit_compare.csv", index=False)


if __name__ == "__main__":
    main()
