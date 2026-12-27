"""Export the reference (BOOK5 + TRIAD, weekend-dated TRIAD trades moved to Monday) as a trade list for the MT5 replay EA
(mql5/Experts/RefReplay.mq5). One row per position leg:
  id, grp, leg, engine, side, entry_srv, exit_srv, sl_usd, tp_usd, trail, weight, r_py, sunday
- entry_srv: server time of the entry bar (EA opens at the first tick at or after it).
- sl_usd / tp_usd: distance from the fill in $ (tp 0 = none).
- exit_srv: close time. Time exits: the source exit bar; SL/TP exits: the bar after it (safety, SL/TP close it first).
- trail = 1: the second half of a $50 trade; once its sibling hits TP, SL moves to max(entry + costs, best - sl_usd).
- weight: book weight of 1R of this trade on its day (monthly equal risk, as ref_book with weekend trades on Monday).
TRIAD exits: entry bar + (exit_idx - entry_idx), because TRIAD's own bar file ends 2026-01-09 (same minutes as ours before).
Parity: our simulator with the exported SL/TP/exit (each engine under its own cost) is compared with the source R."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from ..settings import costs
from .book_triad import TS
from .cand_lab import entries_ok, load
from .cand_pool import LAB, POOL_EXIT
from .exit_lab import context, sim_dyn, stops_targets
from .mp_data import OUT
from .raw_traits2 import at
from .ref_full_detail import eff_weights
from .sub_agree_checks import ref_book
from .sub_step1 import REPORTS
from .trend_filter import trades
from .unified_stage0 import TRIAD_COST, our_cost, sim

WIN = ("2025-07-01", "2026-11-05")
DEST = REPORTS.parent.parent / "mql5" / "Files"


def sources(b) -> dict[str, pd.DataFrame]:
    """Per engine: pos, side, r (source), sl, tp ($, nan = none), xs (source exit bar in b), leg info."""
    idx = b.index; atr = b["atr"].to_numpy(); n = len(b)
    flat = idx.searchsorted(pd.DatetimeIndex(b["flat_utc"]), side="left")
    bar = lambda t: at(idx, t)
    S = {}
    c = pd.read_parquet(OUT / "cands.parquet", columns=["m", "side", "risk"]); P = pd.read_parquet(OUT / "preds_notarget.parquet", columns=["r", "xi"])
    S["MODEL"] = pd.DataFrame({"pos": c["m"].to_numpy() + 1, "side": c["side"].to_numpy(), "r": P["r"].to_numpy(), "sl": c["risk"].to_numpy(),
                               "tp": np.nan, "xs": P["xi"].to_numpy()})
    cs = costs(); comm = cs["commission_lot_rt"] / cs["contract_oz"]
    r5 = pd.read_parquet(LAB / "r50_retouch_S2T2.parquet", columns=["m", "side"]).drop_duplicates()
    r5 = r5[entries_ok(b, r5["m"].to_numpy())].sort_values("m").reset_index(drop=True)
    risks, tg = stops_targets(b, r5, context(b), comm); td = tg["atr125"]["partial"].astype(np.float64)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    rr, why, _, xi = sim_dyn(o, h, l, b["spread_px"].to_numpy(np.float64), idx.as_unit("ns").asi8,
                             b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), (r5["m"].to_numpy() + 1).astype(np.int64),
                             r5["side"].to_numpy().astype(np.int64), risks["atr125"].astype(np.float64), td, 1, comm)
    S["$50"] = pd.DataFrame({"pos": r5["m"].to_numpy() + 1, "side": r5["side"].to_numpy(), "r": rr, "sl": risks["atr125"],
                             "tp": td, "xs": xi, "partial": True})
    z = pd.read_csv(REPORTS / "zones_v2_forward_trades.csv")
    S["ZONES"] = pd.DataFrame({"pos": bar(z["t_dec"]) + 1, "side": z["side"].to_numpy(), "r": z["r"].to_numpy(),
                               "sl": (z["fill"] - z["stop"]).abs().to_numpy(), "tp": (z["tgt"] - z["fill"]).abs().to_numpy(),
                               "xs": bar(z["exit_time"])})
    lv = pd.read_parquet("gold_ai/datasets/raw_cands/levels.parquet", columns=["entry_time", "side", "risk", "exit_time", "filled"])
    lv = lv[lv["filled"].astype(bool)].drop_duplicates(["entry_time", "side"])
    p1 = pd.read_parquet("research/trials/out/t12_engine_trades.parquet"); p1 = p1[p1["src"] == "P1"]
    p1 = p1.merge(lv[["entry_time", "side", "risk"]], on=["entry_time", "side"], how="left")
    S["LEVELS"] = pd.DataFrame({"pos": bar(p1["entry_time"]), "side": p1["side"].to_numpy(), "r": p1["r"].to_numpy(), "sl": p1["risk"].to_numpy(),
                                "tp": np.nan, "xs": bar(p1["exit_time"])})
    k = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "exit", "r"]); k = k[k["exit"] == POOL_EXIT]
    sl = 2.0 * atr[k["m"].to_numpy()]
    S["COMP"] = pd.DataFrame({"pos": k["m"].to_numpy() + 1, "side": k["side"].to_numpy(), "r": k["r"].to_numpy(), "sl": sl, "tp": 2.0 * sl,
                              "xs": flat[k["m"].to_numpy() + 1]})                       # S2_T2_HEOD: 2 ATR stop, 2R target, end of day
    tl = pd.read_parquet(TS + "newinfo1_levels_BASE.parquet").merge(lv[["entry_time", "side", "risk", "exit_time"]], left_on=["t", "side"],
                                                                    right_on=["entry_time", "side"], how="left")
    S["T_LEVELS"] = pd.DataFrame({"pos": bar(tl["t"]), "side": tl["side"].to_numpy(), "r": (tl["r"] * tl["u"]).to_numpy(), "u": tl["u"].to_numpy(),
                                  "sl": tl["risk"].to_numpy(), "tp": np.nan, "xs": np.where(tl["exit_time"].notna(), bar(tl["exit_time"].fillna(tl["t"])), -1)})
    i5 = pd.read_parquet(TS + "intra5_cd_tp2_book.parquet")
    rk = pd.read_parquet(TS + "intra5_rows.parquet", columns=["i", "side", "risk"]).drop_duplicates(["i", "side"])
    i5 = i5.merge(rk, on=["i", "side"], how="left")
    S["T_TREND"] = pd.DataFrame({"pos": bar(i5["entry_time"]), "side": i5["side"].to_numpy(), "r": i5["r_tp2"].to_numpy(), "sl": i5["risk"].to_numpy(),
                                 "tp": 2.0 * i5["risk"].to_numpy(),
                                 "xs": bar(i5["entry_time"]) + (i5["exit_idx_tp2"] - i5["entry_idx"]).to_numpy()})
    sw = pd.read_parquet(TS + "regime_gate_swarm_books.parquet")
    sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6) & (sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))]
    af = pd.read_parquet(TS + "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
    hr = pd.read_parquet(TS + "intra_f_h_rows.parquet", columns=["i", "side", "r", "entry_idx", "exit_idx"]).drop_duplicates(["i", "side"])
    af = af.merge(hr.rename(columns={"r": "r_h", "entry_idx": "e_h"}), on=["i", "side"], how="left")
    xs_af = np.where(af["exit_idx"].notna(), bar(af["entry_time"]) + (af["exit_idx"] - af["e_h"]).fillna(0).to_numpy(), -1).astype(np.int64)
    S["T_SWARM"] = pd.concat([pd.DataFrame({"pos": bar(sw["entry_time"]), "side": sw["side"].to_numpy(), "r": sw["r"].to_numpy(), "sl": 15.0,
                                            "tp": np.nan, "xs": bar(sw["entry_time"]) + (sw["exit_idx"] - sw["entry_idx"]).to_numpy()}),
                              pd.DataFrame({"pos": bar(af["entry_time"]), "side": af["side"].to_numpy(), "r": af["r"].to_numpy(), "sl": 15.0,
                                            "tp": np.nan, "xs": xs_af})], ignore_index=True)
    for e, d in S.items():
        d["xs"] = np.where((d["xs"] < d["pos"]) | (d["xs"] < 0), flat[np.clip(d["pos"], 0, n - 1)], d["xs"])   # no source exit -> end of day
        d["xs"] = np.clip(d["xs"], 0, n - 2).astype(np.int64)
    return S


def main() -> None:
    b = load(); idx = b.index; n = len(b); T = trades(b)
    for d in T.values():                                                        # weekend-dated TRIAD trades -> Monday (as ref_full_detail sunday)
        wk = d["t"].dt.dayofweek; d["sunday"] = (wk >= 5).to_numpy()
        d["t"] = d["t"] + pd.to_timedelta(np.where(wk >= 5, 7 - wk, 0), unit="D")
    E = eff_weights(T, ref_book(T)); S = sources(b)
    srv = pd.DatetimeIndex(b["srv"]).strftime("%Y.%m.%d %H:%M").to_numpy()
    o, h, l, c = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close")); raw = b["spread"].to_numpy(np.float64) * costs()["point"]
    out, par = [], []
    for e, d in T.items():
        d = d[(d["t"] >= WIN[0]) & (d["t"] <= WIN[1])].copy(); d["w"] = E.stack().reindex(pd.MultiIndex.from_arrays([d["t"], np.full(len(d), e)])).to_numpy()
        src = S[e].copy(); src["rk"] = src["r"].round(6)
        d["rk"] = d["r"].round(6); key = ["pos", "side", "rk"]
        m = d.merge(src.drop_duplicates(key), on=key, how="left", suffixes=("", "_s"))
        miss = m["sl"].isna() | ~(m["sl"] > 0)
        if miss.any():                                                          # match without R (e.g. T_LEVELS units), then nearest R
            alt = d[miss.to_numpy()].merge(src.drop_duplicates(["pos", "side"]), on=["pos", "side"], how="left", suffixes=("", "_s"))
            m.loc[miss.to_numpy(), ["sl", "tp", "xs"] + (["u"] if "u" in src else [])] = alt[["sl", "tp", "xs"] + (["u"] if "u" in src else [])].to_numpy()
        ok = (m["sl"] > 0) & m["xs"].notna()
        cost = our_cost() if e in ("MODEL", "$50", "ZONES", "COMP") else TRIAD_COST
        mm = m[ok].reset_index(drop=True); pos = mm["pos"].to_numpy(np.int64); xs = mm["xs"].to_numpy(np.int64)
        tp_r = (mm["tp"] / mm["sl"]).to_numpy(np.float64)
        if e == "$50":
            r_sim = mm["r_s"].to_numpy() if "r_s" in mm else mm["r"].to_numpy()
        else:
            run = lambda f: sim(o, h, l, c, raw, pos, mm["side"].to_numpy(np.int64), mm["sl"].to_numpy(np.float64), tp_r, f,
                                cost["spread_add"], cost["min_spread"], cost["slip_mkt"], cost["slip_stop"], cost["comm"])[0]
            rA, rB = run(xs), run(np.minimum(xs + 1, n - 1))     # A: time exit at the open of the source exit bar; B: SL/TP inside it
        r_ref = mm["r"].to_numpy() / (mm["u"].to_numpy() if "u" in mm and mm["u"].notna().any() else 1.0)
        if e == "$50":
            close_at = np.minimum(xs + 1, n - 1)
        else:
            useA = np.nan_to_num(np.abs(rA - r_ref), nan=9) <= np.nan_to_num(np.abs(rB - r_ref), nan=9)
            r_sim = np.where(useA, rA, rB); close_at = np.where(useA, xs, np.minimum(xs + 1, n - 1))
        dif = np.abs(r_sim - r_ref)
        par.append({"engine": e, "trades": len(d), "exported": int(ok.sum()), "R ref": r_ref.mean(), "R replay": np.nanmean(r_sim),
                    "|diff| median": np.nanmedian(dif), "|diff|<0.05 %": 100 * np.nanmean(dif < 0.05)})
        wgt = mm["w"].to_numpy() * (mm["u"].to_numpy() if "u" in mm and mm["u"].notna().any() else 1.0)
        exit_srv = srv[close_at]
        base = dict(engine=e, side=mm["side"].to_numpy(), entry_srv=srv[pos], exit_srv=exit_srv, sl_usd=mm["sl"].round(3).to_numpy(),
                    r_py=mm["r"].round(4).to_numpy(), sunday=mm["sunday"].astype(int).to_numpy())
        if e == "$50":
            gid = np.arange(len(mm))
            out.append(pd.DataFrame({**base, "grp": gid, "leg": 1, "tp_usd": mm["tp"].round(3).to_numpy(), "trail": 0, "weight": (0.5 * wgt).round(4)}))
            out.append(pd.DataFrame({**base, "grp": gid, "leg": 2, "tp_usd": 0.0, "trail": 1, "weight": (0.5 * wgt).round(4)}))
        else:
            out.append(pd.DataFrame({**base, "grp": np.arange(len(mm)), "leg": 1, "tp_usd": np.nan_to_num(mm["tp"].to_numpy()).round(3), "trail": 0,
                                     "weight": wgt.round(4)}))
    O = pd.concat(out, ignore_index=True)
    O["grp"] = O["engine"] + "_" + O["grp"].astype(str)
    O = O.sort_values(["entry_srv", "engine", "grp", "leg"], kind="stable").reset_index(drop=True); O.insert(0, "id", np.arange(1, len(O) + 1))
    O = O[["id", "grp", "leg", "engine", "side", "entry_srv", "exit_srv", "sl_usd", "tp_usd", "trail", "weight", "r_py", "sunday"]]
    DEST.mkdir(parents=True, exist_ok=True); f = DEST / "ref_trades.csv"; O.to_csv(f, index=False, sep=";")
    PAR = pd.DataFrame(par); pd.set_option("display.width", 200); print(PAR.round(3).to_string(index=False))
    print(f"\n{len(O)} rows ({O['grp'].nunique()} trades) -> {f}"); print(O.head(5).to_string(index=False))
    PAR.to_csv(REPORTS / "ref_mt5_export_parity.csv", index=False)
    if len(sys.argv) > 1 and sys.argv[1] == "strict":
        assert (PAR["|diff|<0.05 %"] > 90).all()


if __name__ == "__main__":
    main()
