"""Trade management on zones v2 (owner choice 2026-12-11). Same entries, stops and targets; only the exit changes.

  base:   stop, target or day end (as built).
  half:   at +1R close half and move the stop of the rest to the entry price; the rest runs to target/stop/day end.
  be:     at +1R move the stop to the entry price (no partial close).
  t1:     fixed target at +1R (instead of the next level).
Conservative minute rules: when the original stop and +1R are both reached in the same minute, the stop comes first;
after +1R, a breakeven stop reached in the same minute counts as hit. Commission charged once per trade.
Selection reuses the monthly-model predictions (trained on `base` outcomes) and the H1 trend filter.
Run: python -m gold_ai.experiments.zones_manage -> gold_ai/reports/zones_v2_manage.txt
"""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..settings import REPORTS, costs
from .zones_build import DATASETS, KEY, PURPOSE
from .zones_detail import stats
from .zones_model import take
from .zones_trend import slope_at

MODES = {"base": 0, "half": 1, "be": 2, "t1": 3}


@numba.njit(cache=True)
def manage(o, h, l, spr, t, flat, j, side, stop, tgt, risk, fill, mode):
    """Returns exit index, realized move in price units (side-adjusted, average over the position), partial flag."""
    if mode == 3:
        tgt = fill + side * risk
    one_r = fill + side * risk
    cur_stop = stop
    part = False
    p1 = 0.0
    n = len(o)
    for i in range(j, n):
        if side > 0:
            op, hi, lo = o[i], h[i], l[i]            # buy exits at bid
        else:
            op, hi, lo = o[i] + spr[i], h[i] + spr[i], l[i] + spr[i]   # sell exits at ask
        if i > j and t[i] >= flat:
            x = op
            return i, (0.5 * side * (p1 - fill) + 0.5 * side * (x - fill)) if part else side * (x - fill), part
        adverse = lo if side > 0 else hi
        favor = hi if side > 0 else lo
        # stop (open gap first, then intrabar)
        if i > j and side * (op - cur_stop) <= 0:
            x = op
            return i, (0.5 * side * (p1 - fill) + 0.5 * side * (x - fill)) if part else side * (x - fill), part
        if side * (adverse - cur_stop) <= 0:
            x = cur_stop
            return i, (0.5 * side * (p1 - fill) + 0.5 * side * (x - fill)) if part else side * (x - fill), part
        # target
        if side * (favor - tgt) >= 0 or (i > j and side * (op - tgt) >= 0):
            x = op if (i > j and side * (op - tgt) >= 0) else tgt
            return i, (0.5 * side * (p1 - fill) + 0.5 * side * (x - fill)) if part else side * (x - fill), part
        # +1R management
        if (mode == 1 or mode == 2) and not part and cur_stop != fill and side * (favor - one_r) >= 0:
            cur_stop = fill
            if mode == 1:
                part = True
                p1 = one_r
            if side * (adverse - cur_stop) <= 0:
                x = cur_stop
                return i, (0.5 * side * (p1 - fill) + 0.5 * side * (x - fill)) if part else side * (x - fill), part
    return -1, np.nan, part


def main() -> None:
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    tr = pd.read_parquet(DATASETS / "zones_v2" / "preds.parquet")
    b = prepare_bars(load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE + " (trade management)"))
    o, hh, ll = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    spr = b["spread_px"].to_numpy(np.float64)
    tns = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    h1 = b["close"].resample("1h").last().dropna()
    tr["slope_h1"] = slope_at(h1, h1.index + pd.Timedelta(hours=1), 50, 6, tr["t_dec"])
    for name, mode in MODES.items():
        xi = np.empty(len(tr), np.int64)
        r = np.empty(len(tr))
        part = np.zeros(len(tr), bool)
        for q, row in enumerate(tr.itertuples()):
            x, mv, p = manage(o, hh, ll, spr, tns, flat[row.j], row.j, row.side, row.stop, row.tgt, row.risk, row.fill, mode)
            xi[q], r[q], part[q] = x, (mv - comm) / row.risk, p
        tr[f"xi_{name}"], tr[f"r_{name}"], tr[f"part_{name}"] = xi, r, part
    chk = (tr["r_base"] - tr["r"]).abs().max()
    tr["tday"] = pd.to_datetime(tr["tday"])
    tr.to_parquet(DATASETS / "zones_v2" / "manage.parquet")
    allday = pd.DatetimeIndex(sorted(tr["tday"].unique()))
    sel = {"W6 thr0.1": (tr.pred_w6 > 0.1).to_numpy(),
           "W6 thr0.1 + H1 trend": ((tr.pred_w6 > 0.1) & (tr.side * tr.slope_h1 > 0)).to_numpy(),
           "no model + H1 trend": (tr.side * tr.slope_h1 > 0).to_numpy()}
    periods = {"2018-2023": ("2018-01", "2023-12"), "2024-2026/11": ("2024-01", "2026-11"), "last12m": ("2025-11", "2026-11")}
    rows = []
    for sn, pick in sel.items():
        for name in MODES:
            k_all = tr.assign(r=tr[f"r_{name}"], xi=tr[f"xi_{name}"])
            k_all = k_all[take(k_all, pick)]
            for pn, (a, z) in periods.items():
                k = k_all[(k_all.month >= pd.Period(a)) & (k_all.month <= pd.Period(z))]
                days = allday[(allday >= pd.Period(a).start_time) & (allday <= pd.Period(z).end_time)]
                st = stats(k, days)
                st["pos_months"] = (k.groupby("month")["r"].sum() > 0).mean()
                d = k.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
                st["sharpe"] = d.mean() / d.std() * np.sqrt(252)
                rows.append({"selection": sn, "mode": name, "period": pn, **st})
    R = pd.DataFrame(rows)
    cols = ["selection", "mode", "period", "trades", "R_trade", "win_rate", "total_R", "sharpe", "pos_days", "pos_months",
            "top10_share", "R_without_top10", "max_losing_streak_days", "max_dd"]
    txt = f"base re-simulation vs built r: max |diff| = {chk:.2e}\n\n" + R[cols].round(3).to_string()
    (REPORTS / "zones_v2_manage.txt").write_text(txt, encoding="utf-8")
    R.to_csv(REPORTS / "zones_v2_manage.csv", index=False)
    print(txt)


if __name__ == "__main__":
    main()
