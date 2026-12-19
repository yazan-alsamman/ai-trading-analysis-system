"""SWARM 14/day inside the TRIAD v2 book (user question 2026-12-02). Research only; live untouched. POST-HOC: SWARM's
7/day was fixed in the INTRA-F design (2025) and 2026 has been seen; this is a decision aid, not a clean test.

Book = LEVELS (v1.2: walk-forward 2025 + 2026 lockbox trades, weight 1/2) + TREND (INTRA-5 C+D TP2 book) + SWARM (arm F,
F15 exits, rebuilt live pool, parity with the stored book checked). Risk units = v1.2 R: LEVELS 1 (x w), TREND 0.5, SWARM 0.25
(= 0.25 / 0.125 / 0.0625 %). Fixed fractional, no compounding. TRIAD v2 side cap: at most 30 open positions per side over
all three brains; at the same bar LEVELS > TREND > SWARM; a trade blocked by the cap is not taken.
Variants: S7 (live v2) | S14 same size | S14 half size (same SWARM risk budget/day as S7).
Windows: 2025-04..12 and 2026-01..11-05 (SWARM scoring starts 2025-01; 3 months needed for the threshold).
Rule written before running (decision aid): an S14 variant is "better" only if daily Sharpe AND ret/DD beat S7 in BOTH windows.
Writes reports/triad_swarm14.md.
"""
import heapq
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
import triad_oracle_rank as OR  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import apply_v12, build_trades, walk_forward  # noqa: E402

P = config.DATA / "processed"
W25, W26 = ("2025-04-01", "2026-01-01"), ("2026-01-01", "2026-11-06")
CAP = 30


def levels():
    f = P / "triad_swarm14_levels.parquet"
    if f.exists():
        return pd.read_parquet(f)
    bars = load_bars("XAUUSD")
    t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
    p, _ = walk_forward(t, X)
    d = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], bars, COST)
    d = d[(d.entry_time >= "2025-01-01") & (d.entry_time < "2026-01-01")][["entry_idx", "exit_idx", "side", "r", "w", "entry_time"]]
    lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])[["entry_idx", "exit_idx", "side", "r", "w", "entry_time"]]
    V = pd.concat([d, lb], ignore_index=True)
    V["entry_time"] = pd.to_datetime(V.entry_time, utc=True)
    V = pd.DataFrame({"brain": "LEVELS", "e": V.entry_idx, "x": V.exit_idx, "side": V.side, "r": V.r, "u": 1.0 * V.w, "t": V.entry_time})
    V.to_parquet(f)
    return V


def trend():
    b = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
    return pd.DataFrame({"brain": "TREND", "e": b.entry_idx, "x": b.exit_idx_tp2, "side": b.side, "r": b.r_tp2, "u": 0.5, "t": b.entry_time})


def swarm(per_day, unit):
    pl = pd.read_parquet(P / "oracle_rank_swarm_LIVE.parquet").reset_index(drop=True)
    B = OR.book(pl.drop(columns="score"), pl.score.to_numpy(), per_day, pd.Period("2025-04", "M"))
    R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["i", "side"]); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
    xmap = pd.Series(L2.x_F15.to_numpy(), index=pd.MultiIndex.from_arrays([R0.i, R0.side]))
    x = xmap.reindex(list(zip(B.i, B.side))).to_numpy()
    return pd.DataFrame({"brain": "SWARM", "e": B.entry_idx, "x": x, "side": B.side, "r": B.r, "u": unit, "t": B.entry_time})


PRI = {"LEVELS": 0, "TREND": 1, "SWARM": 2}


def capped(T, cap):
    T = T.assign(pri=T.brain.map(PRI)).sort_values(["e", "pri"]).reset_index(drop=True)
    keep, open_ = np.zeros(len(T), bool), {1: [], -1: []}
    for k, (e, x, s) in enumerate(zip(T.e.to_numpy(), T.x.to_numpy(), T.side.to_numpy())):
        h = open_[int(s)]
        while h and h[0] <= e:
            heapq.heappop(h)
        if cap is None or len(h) < cap:
            heapq.heappush(h, x); keep[k] = True
    return T.assign(kept=keep)


def max_same_side(T):
    out = 0
    for s in (1, -1):
        g = T[T.side == s]
        ev = np.r_[g.e.to_numpy(), g.x.to_numpy() - 0.5]; w = np.r_[np.ones(len(g)), -np.ones(len(g))]
        if len(g):
            out = max(out, int(np.cumsum(w[np.argsort(ev, kind="stable")]).max()))
    return out


def stats(T, lo, hi, days):
    g = T[T.kept & (T.t >= lo) & (T.t < hi)]
    pnl = g.r * g.u
    day = pnl.groupby(g.t.dt.tz_convert("America/New_York").dt.date).sum().reindex(days, fill_value=0.0)
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    blocked = T[~T.kept & (T.t >= lo) & (T.t < hi)]
    by = {f"{b} R": float((g.r * g.u)[g.brain == b].sum()) for b in PRI}
    return {"trades": len(g), "totR": day.sum(), "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd,
            "ret/DD": day.sum() / abs(dd), "worst day": day.min(), **by,
            "blocked LEVELS": int((blocked.brain == "LEVELS").sum()), "blocked TREND": int((blocked.brain == "TREND").sum()),
            "blocked SWARM": int((blocked.brain == "SWARM").sum()), "max same-side open": max_same_side(g)}


def main():
    L, Tr = levels(), trend()
    s7 = swarm(7, 0.25)
    ref = pd.read_parquet(P / "intra_fx_step3_books.parquet"); ref = ref[ref.book.str.startswith("ARM F")]
    j = len(set(ref.entry_idx) & set(s7.e[s7.t >= "2026-01-01"])) / len(ref)
    print(f"parity: rebuilt S7 2026 picks {int((s7.t >= '2026-01-01').sum())} vs stored {len(ref)}, overlap {j:.1%}", flush=True)
    VAR = {"S7 (live v2)": s7, "S14 same size": swarm(14, 0.25), "S14 half size": swarm(14, 0.125)}
    rows = []
    for w, (lo, hi) in (("2025-04..12", W25), ("2026", W26)):
        lo_, hi_ = pd.Timestamp(lo, tz="UTC"), pd.Timestamp(hi, tz="UTC")
        allt = pd.concat([L, Tr, s7]); allt = allt[(allt.t >= lo_) & (allt.t < hi_)]
        days = pd.Index(sorted(allt.t.dt.tz_convert("America/New_York").dt.date.unique()))
        for nm, S in VAR.items():
            for cap in (CAP, None):
                T = pd.concat([L, Tr, S], ignore_index=True).dropna(subset=["e", "x", "r"])
                T["e"] = T.e.astype(int); T["x"] = T.x.astype(int)
                T = T[(T.t >= lo_ - pd.Timedelta(days=5)) & (T.t < hi_)]
                rows.append({"window": w, "variant": nm, "cap": cap or "none", **stats(capped(T, cap), lo_, hi_, days)})
    R = pd.DataFrame(rows)
    verdict = []
    C = R[R.cap == CAP].set_index(["variant", "window"])
    for v in ("S14 same size", "S14 half size"):
        ok = all(C.loc[(v, w), "Sharpe"] > C.loc[("S7 (live v2)", w), "Sharpe"] and C.loc[(v, w), "ret/DD"] > C.loc[("S7 (live v2)", w), "ret/DD"]
                 for w in ("2025-04..12", "2026"))
        verdict.append(f"- {v} (cap 30): {'BETTER' if ok else 'NOT better'} than S7 on Sharpe AND ret/DD in both windows")
    md = [__doc__, f"Parity: rebuilt S7 vs stored arm F 2026 book overlap {j:.1%}.",
          "## Results (R in v1.2 units: 1 R = 0.25 % of the account)", R.round(2).to_markdown(index=False),
          "## Verdict", "\n".join(verdict)]
    (config.REPORTS / "triad_swarm14.md").write_text("\n\n".join(md), encoding="utf-8")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 30)
    print(R.round(2).to_string(index=False)); print("\n".join(verdict))


if __name__ == "__main__":
    main()
