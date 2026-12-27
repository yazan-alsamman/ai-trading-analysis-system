"""Trial 2: volatility-timed straddle / fade. Rule and pass/fail: research/trials/T2_PREREG.md (frozen).

Usage: python research/trials/run_t2.py
Writes research/trials/out/t2_*.parquet|csv and t2_result.txt; appends the trial registry.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
sys.path.insert(0, "research")
from engine.config import PERIODS, Costs  # noqa: E402
from engine.data import load_market  # noqa: E402

_spec = importlib.util.spec_from_file_location("geom_label", "research/design/geometry/label.py")
G = importlib.util.module_from_spec(_spec)
sys.modules["geom_label"] = G
_spec.loader.exec_module(G)

OUT = "research/trials/out"
CHECKS = {"10:00": (600, 180), "13:00": (780, 180), "16:00": (960, 405)}     # minute of day, window W
RECENT_A, RECENT_B = PERIODS["RECENT"]
OLD_A, OLD_B = pd.Timestamp("2018-07-01"), PERIODS["DEV"][1]
N_PLACEBO = 1000
lines: list[str] = []


def say(s=""):
    print(s, flush=True)
    lines.append(str(s))


def check_prereg():
    h = hashlib.sha256(open("research/trials/T2_PREREG.md", "rb").read()).hexdigest()
    frozen = open("research/trials/T2_PREREG.sha256").read().split()[0]
    assert h == frozen, "T2_PREREG.md changed after it was frozen"
    return h


# ------------------------------------------------------------------ regime labels (causal)
def regimes() -> pd.DataFrame:
    rows = []
    for chk in CHECKS:
        o = pd.read_parquet(f"research/regime/out/pred_{chk.replace(':', '')}_y_big_gold+drv+news_lr.parquet")
        p = o["p"].sort_index()
        q33 = p.rolling(250, min_periods=120).quantile(0.33).shift(1)
        q67 = p.rolling(250, min_periods=120).quantile(0.67).shift(1)
        reg = np.where(q67.isna(), "NA", np.where(p >= q67, "BIG", np.where(p <= q33, "QUIET", "MID")))
        rows.append(pd.DataFrame({"day": p.index, "check": chk, "p": p.to_numpy(), "regime": reg}))
    r = pd.concat(rows, ignore_index=True)
    return r[r["regime"] != "NA"].reset_index(drop=True)


# ------------------------------------------------------------------ labels for every day x check x leg
def legs(df: pd.DataFrame, R: pd.DataFrame) -> pd.DataFrame:
    t = df.index
    tm = t.to_numpy()
    rows = []
    for chk, (mins, W) in CHECKS.items():
        sub = R[R["check"] == chk]
        tgt = (sub["day"] + pd.Timedelta(minutes=mins)).to_numpy()
        pos = np.searchsorted(tm, tgt, side="left") - 1                   # last bar before T
        ok = (pos >= 0) & (tgt - tm[np.maximum(pos, 0)] <= np.timedelta64(5, "m")) & \
             (t[np.maximum(pos, 0)].normalize() == sub["day"].to_numpy())
        s = sub[ok].copy()
        s["pos"] = pos[ok]
        s["W"] = W
        rows.append(s)
    D = pd.concat(rows, ignore_index=True)
    D["P"] = df["close"].to_numpy()[D["pos"]]
    D["u"] = G.vu_at(df, D["pos"].to_numpy())
    D = D[np.isfinite(D["u"]) & (D["u"] > 0)].reset_index(drop=True)
    D["slot"] = np.arange(len(D))
    L = []
    for strat, kind, tp_mult in (("STRADDLE", "stop", 2.0), ("FADE", "limit", 1.0)):
        for side in (1, -1):
            sgn = side if kind == "stop" else -side          # stop: buy above; limit: buy below
            L.append(pd.DataFrame({
                "slot": D["slot"], "strat": strat, "pos": D["pos"], "side": side, "entry_kind": kind,
                "entry_price": D["P"] + sgn * D["u"], "expiry": D["W"], "max_bars": D["W"],
                "sl_dist": D["u"], "tp_dist": tp_mult * D["u"]}))
    return D, pd.concat(L, ignore_index=True)


def oco(lab: pd.DataFrame) -> pd.DataFrame:
    """One outcome per slot x strategy: first fill wins; both on one bar -> the worse r."""
    f = lab[lab["fill_pos"] >= 0].copy()
    f["exit_pos"] = f["fill_pos"] + f["bars"].astype(int) - 1
    f = f.sort_values(["slot", "strat", "fill_pos", "r"])
    first = f.groupby(["slot", "strat"], as_index=False).first()
    return first[["slot", "strat", "side", "fill_pos", "exit_pos", "r", "exit_reason"]]


def label_all(df, D, L, costs, mkt):
    lab = G.label_events(mkt, L, costs, anchor="fill")
    lab["slot"] = L["slot"].to_numpy()
    lab["strat"] = L["strat"].to_numpy()
    return oco(lab)


# ------------------------------------------------------------------ book with sequencing
class Book:
    """Arrays for fast sequencing. outc: (slot, strat) -> (fill, exit, r)."""

    def __init__(self, D: pd.DataFrame, outc: dict):
        self.D = D
        self.order = D.sort_values(["day", "pos"]).index.to_numpy()
        self.day = pd.factorize(D["day"])[0]
        self.pos = D["pos"].to_numpy()
        self.W = D["W"].to_numpy()
        n = len(D)
        self.ex = np.full((3, n), -1, np.int64)
        self.r = np.full((3, n), np.nan)
        self.filled = np.zeros((3, n), bool)
        slot_to_i = pd.Series(D.index.to_numpy(), index=D["slot"].to_numpy())
        for (slot, st), (f, e, r) in outc.items():
            k = 1 if st == "STRADDLE" else 2
            i = slot_to_i[slot]
            self.ex[k, i], self.r[k, i], self.filled[k, i] = e, r, True

    def run(self, assign: np.ndarray) -> np.ndarray:
        """Returns the slot indices traded and their strategy code (same-day sequencing applied)."""
        out_i, out_k = [], []
        last_end, last_day = -1, -1
        for i in self.order:
            k = assign[i]
            if self.day[i] != last_day:
                last_end, last_day = -1, self.day[i]
            if k == 0 or last_end >= self.pos[i] + 1:
                continue
            if not self.filled[k, i]:
                last_end = self.pos[i] + self.W[i]        # pending orders until expiry
                continue
            last_end = self.ex[k, i]
            out_i.append(i)
            out_k.append(k)
        return np.array(out_i, int), np.array(out_k, int)


def run_book(B: "Book", assign: np.ndarray) -> pd.DataFrame:
    i, k = B.run(assign)
    return pd.DataFrame({"i": i, "day": B.D["day"].to_numpy()[i], "check": B.D["check"].to_numpy()[i],
                         "strat": np.where(k == 1, "STRADDLE", "FADE"), "r": B.r[k, i]})


def stats(tr: pd.DataFrame) -> dict:
    if len(tr) == 0:
        return {"n": 0}
    r = tr["r"].to_numpy()
    daily = tr.groupby("day")["r"].sum()
    top = daily.sort_values(ascending=False)
    k = int(np.ceil(0.1 * len(daily)))
    months = daily.groupby(pd.DatetimeIndex(daily.index).to_period("M")).sum()
    gp, gl = r[r > 0].sum(), -r[r < 0].sum()
    return {"n": len(r), "days": len(daily), "per_day": len(r) / max(len(daily), 1), "exp_r": r.mean(),
            "win%": (r > 0).mean() * 100, "pf": gp / gl if gl > 0 else np.inf,
            "t_day": daily.mean() / (daily.std(ddof=1) / np.sqrt(len(daily))) if len(daily) > 2 else np.nan,
            "pos_days%": (daily > 0).mean() * 100, "R_wo_top10%": top.iloc[k:].sum(), "total_R": r.sum(),
            "pos_months%": (months > 0).mean() * 100, "months": len(months)}


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    h = check_prereg()
    say(f"=== Trial 2 run {pd.Timestamp.now()}  prereg sha256 {h[:16]} (matches frozen)")
    R = regimes()
    costs = Costs()
    df = load_market(costs, start=pd.Timestamp("2017-10-01"), end=RECENT_B)
    assert df.index.max() <= RECENT_B
    D, L = legs(df, R)
    say(f"slots (day x checkpoint) {len(D):,}; regimes: {D['regime'].value_counts().to_dict()}  ({time.time()-t0:.0f}s)")
    mkt = G.Market.from_frame(df, costs, news_close_min=15)
    O = label_all(df, D, L, costs, mkt)
    df2 = df.copy()
    df2["spread_px"] = df2["spread_px"] * 2
    c2 = Costs(commission_lot_rt=14.0)
    mkt2 = G.Market.from_frame(df2, c2, news_close_min=15)
    O2 = label_all(df2, D, L, c2, mkt2)
    say(f"labelled ({time.time()-t0:.0f}s): fills straddle {(O['strat']=='STRADDLE').sum():,}, fade {(O['strat']=='FADE').sum():,}")
    outc = {(s, st): (f, e, r) for s, st, f, e, r in O[["slot", "strat", "fill_pos", "exit_pos", "r"]].itertuples(index=False)}
    outc2 = {(s, st): (f, e, r) for s, st, f, e, r in O2[["slot", "strat", "fill_pos", "exit_pos", "r"]].itertuples(index=False)}

    assign = np.where(D["regime"] == "BIG", 1, np.where(D["regime"] == "QUIET", 2, 0))
    B, B2 = Book(D, outc), Book(D, outc2)
    book = run_book(B, assign)
    book2 = run_book(B2, assign)
    book.to_parquet(f"{OUT}/t2_book.parquet")
    D.to_parquet(f"{OUT}/t2_slots.parquet")
    O.to_parquet(f"{OUT}/t2_outcomes.parquet")

    per = {"RECENT": (RECENT_A, RECENT_B), "OLD-OOS": (OLD_A, OLD_B)}

    def sel(tr, p):
        a, b = per[p]
        return tr[(tr["day"] >= a) & (tr["day"] <= b)]

    table = {}
    for p in per:
        table[(p, "BOOK")] = stats(sel(book, p))
        for st in ("STRADDLE", "FADE"):
            table[(p, st)] = stats(sel(book[book["strat"] == st], p))
        table[(p, "BOOK cost x2")] = stats(sel(book2, p))
    # unconditional reference: each structure on every eligible slot (no switch)
    for st, code in (("STRADDLE", 1), ("FADE", 2)):
        allb = run_book(B, np.full(len(D), code))
        for p in per:
            table[(p, f"{st} every day")] = stats(sel(allb, p))
    T = pd.DataFrame(table).T
    say("\n" + T.round(3).to_string())
    T.to_csv(f"{OUT}/t2_table.csv")

    # ---------------- placebo: random days, same counts per month x checkpoint x structure
    rng = np.random.default_rng(20261206)
    D["month"] = pd.DatetimeIndex(D["day"]).to_period("M")
    groups = D.groupby(["month", "check"]).indices
    plc = {p: [] for p in per}
    for _ in range(N_PLACEBO):
        a = np.zeros(len(D), int)
        for _, idx in groups.items():
            n1 = int((assign[idx] == 1).sum())
            n2 = int((assign[idx] == 2).sum())
            pick = rng.permutation(idx)
            a[pick[:n1]] = 1
            a[pick[n1:n1 + n2]] = 2
        ii, kk = B.run(a)
        days = B.D["day"].to_numpy()[ii]
        rr = B.r[kk, ii]
        for p in per:
            m = (days >= per[p][0]) & (days <= per[p][1])
            plc[p].append(rr[m].mean() if m.any() else np.nan)
    say("\nplacebo (random days, same counts per month x checkpoint x structure), mean R per trade:")
    for p in per:
        x = np.array(plc[p])
        say(f"  {p:8s} p50 {np.nanmedian(x):+.4f}  p95 {np.nanquantile(x, 0.95):+.4f}  "
            f"actual {table[(p, 'BOOK')].get('exp_r', np.nan):+.4f}  rank {np.mean(x < table[(p, 'BOOK')].get('exp_r', np.nan)):.3f}")
    np.save(f"{OUT}/t2_placebo_recent.npy", np.array(plc["RECENT"]))

    # ---------------- verdict (PRIMARY = RECENT)
    s, s2 = table[("RECENT", "BOOK")], table[("RECENT", "BOOK cost x2")]
    p95 = np.nanquantile(np.array(plc["RECENT"]), 0.95)
    crit = {
        "1 exp>=0.10 & PF>=1.3 & n>=200": s["exp_r"] >= 0.10 and s["pf"] >= 1.3 and s["n"] >= 200,
        "2 day t>=2": s["t_day"] >= 2.0,
        "3 beats placebo p95": s["exp_r"] > p95,
        "4 cost x2 exp>0": s2["exp_r"] > 0,
        "5 stability": s["pos_days%"] >= 55 and s["R_wo_top10%"] > 0 and s["pos_months%"] >= 70,
    }
    say("\n=== VERDICT (RECENT, pre-registered)")
    for k, v in crit.items():
        say(f"  {'PASS' if v else 'FAIL'}  {k}")
    verdict = "PASS" if all(crit.values()) else "FAIL"
    o = table[("OLD-OOS", "BOOK")]
    say(f"  => {verdict}   (OLD-OOS book exp {o.get('exp_r', np.nan):+.3f}, n {o.get('n', 0)})")

    reg = "research/design/controls/out/trials.csv"
    row = pd.DataFrame([{"trial": 2, "date": str(pd.Timestamp.now()), "generator": "vol-switch straddle/fade",
                         "geometry": "1.0u entry, SL 1u, TP 2u/1u", "features": "y_big LR forecast",
                         "model": "lr monthly WF", "coverage": round(s["per_day"], 2), "delta": s["exp_r"],
                         "verdict": verdict}])
    row.to_csv(reg, mode="a", header=not os.path.exists(reg), index=False)
    say(f"\ntotal {time.time()-t0:.0f}s")
    open(f"{OUT}/t2_result.txt", "w", encoding="utf-8").write("\n".join(lines))


if __name__ == "__main__":
    main()
