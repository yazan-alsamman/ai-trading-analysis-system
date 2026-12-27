"""Independent check of the pullback baskets (plan PULLBACK_PLAN.md section 7).
Plain-Python re-walk over raw M1 bars of 500 random main-config baskets: entry-1 condition, fills, entry-2 trigger,
shared stop, own targets, forced exit, costs -> basket R must equal the numba result. Prints 3 baskets bar by bar.
Run after pullback.py: python -m gold_ai.experiments.pullback_check -> reports/pullback_check.txt"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import PKG, REPORTS, costs
from .cand_lab import entries_ok, load

TM = 0.3


def rewalk(b, ok, m1, s, stop, lvl2, comm, trace=None):
    o, h, l, c, spr = b["o"], b["h"], b["l"], b["c"], b["spr"]
    t, flat = b["t"], b["flat"]
    bid_or_ask = (lambda x, i: x) if s > 0 else (lambda x, i: x + spr[i])
    j1 = m1 + 1
    f1 = o[j1] + (spr[j1] if s > 0 else 0)
    R1 = s * (f1 - stop)
    pos = {1: dict(f=f1, tgt=f1 + s * TM * R1, j=j1, x=None)}
    end = flat[j1]
    pend = None
    trig = False
    i = j1
    while True:
        if i > j1 and t[i] >= end:
            for p in pos.values():
                if p["x"] is None:
                    p["x"] = bid_or_ask(o[i], i)
                    if trace is not None: trace.append((i, "forced exit", p["x"]))
            break
        if pend == i:
            f2 = o[i] + (spr[i] if s > 0 else 0)
            pos[2] = dict(f=f2, tgt=np.nan, j=i, x=None)
            pos[2]["tgt"] = f2 + s * TM * (s * (f2 - stop))
            if trace is not None: trace.append((i, "entry 2 fill", f2))
        for k_, p in pos.items():
            if p["x"] is not None:
                continue
            O, H, Lo = bid_or_ask(o[i], i), bid_or_ask(h[i], i), bid_or_ask(l[i], i)
            hit = None
            if s > 0:
                if i > p["j"] and O <= stop: hit = O
                elif Lo <= stop: hit = stop
                elif i > p["j"] and O >= p["tgt"]: hit = O
                elif H >= p["tgt"]: hit = p["tgt"]
            else:
                if i > p["j"] and O >= stop: hit = O
                elif H >= stop: hit = stop
                elif i > p["j"] and O <= p["tgt"]: hit = O
                elif Lo <= p["tgt"]: hit = p["tgt"]
            if hit is not None:
                p["x"] = hit
                if trace is not None: trace.append((i, f"entry {k_} exit", hit))
        if pos[1]["x"] is None and not trig and s * (c[i] - lvl2) <= 0 and ok[i]:
            trig, pend = True, i + 1
            if trace is not None: trace.append((i, "entry 2 trigger (close)", c[i]))
        if all(p["x"] is not None for p in pos.values()) and pend != i + 1:
            break
        i += 1
    pnl = sum((1 if k_ == 1 else 2) * (s * (p["x"] - p["f"]) - comm) for k_, p in pos.items())
    return pnl / R1, len(pos)


def main() -> None:
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    bb = load()
    ok = entries_ok(bb, np.arange(len(bb)))
    arr = {"o": bb["open"].to_numpy(), "h": bb["high"].to_numpy(), "l": bb["low"].to_numpy(),
           "c": bb["close"].to_numpy(), "spr": bb["spread_px"].to_numpy(), "t": bb.index.as_unit("ns").asi8,
           "flat": bb["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()}
    d = pd.read_parquet(PKG / "datasets" / "pullback" / "trend.parquet")
    a = bb["atr"].to_numpy()
    lines = []
    # entry-1 geometry: close between the 52% and 82% levels, stop = S -/+ 0.1 ATR, leg >= 2 ATR
    l1 = d["E"] - d["side"] * 0.52 * d["side"] * (d["E"] - d["S"])
    geo = ((d["side"] * (arr["c"][d["m"]] - l1) <= 1e-9) & (d["side"] * (arr["c"][d["m"]] - d["lvl2"]) > 0)
           & np.isclose(d["stop"], d["S"] - d["side"] * 0.1 * a[d["m"]]) & (d["leg_atr"] >= 2.0 - 1e-9))
    lines.append(f"entry-1 geometry ok on {int(geo.sum())} of {len(d)} baskets")
    pick = d.sample(500, random_state=5)
    bad = 0
    for _, r in pick.iterrows():
        R, ne = rewalk(arr, ok, int(r.m), int(r.side), r.stop, r.lvl2, comm)
        if not (np.isclose(R, r.R, atol=1e-9) and ne == r["ne"]):
            bad += 1
    lines.append(f"independent re-walk: {500 - bad} of 500 baskets identical (R and number of entries)")
    for _, r in pd.concat([d[d["ne"] == 2].sample(2, random_state=1), d[d["ne"] == 1].sample(1, random_state=1)]).iterrows():
        tr = []
        R, ne = rewalk(arr, ok, int(r.m), int(r.side), r.stop, r.lvl2, comm, trace=tr)
        m = int(r.m)
        lines.append(f"\nbasket at {bb.index[m]} side {int(r.side)}: S {r.S:.2f} E {r.E:.2f} leg {r.leg_atr:.2f} ATR, "
                     f"entry-1 close {arr['c'][m]:.2f} (52% level {r.E - r.side * 0.52 * abs(r.E - r.S):.2f}), "
                     f"82% level {r.lvl2:.2f}, stop {r.stop:.2f}; fill-1 {arr['o'][m + 1] + (arr['spr'][m + 1] if r.side > 0 else 0):.2f} "
                     f"(open {arr['o'][m + 1]:.2f}, spread {arr['spr'][m + 1]:.2f}) -> basket R {R:.3f} (stored {r.R:.3f})")
        for i, what, px in tr:
            lines.append(f"   {bb.index[i]}  {what:24s} {px:.2f}   bar O {arr['o'][i]:.2f} H {arr['h'][i]:.2f} "
                         f"L {arr['l'][i]:.2f} C {arr['c'][i]:.2f} spr {arr['spr'][i]:.2f}")
    txt = "\n".join(lines)
    (REPORTS / "pullback_check.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
