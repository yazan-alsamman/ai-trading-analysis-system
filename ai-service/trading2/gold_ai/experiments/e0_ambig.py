"""E0 part 3 (plan §9d, §8.3): ambiguous bars and the manual-check printout.
Ticks: Standard account, 2025-01-02 .. 2025-06-30 (inside VAL). The tick bid is shifted by
(Raw close - tick-M1 close) of the same minute; only the ORDER of touches is taken from ticks.
Writes gold_ai/reports/e0_part3.txt and e0_manual_check.txt."""
from __future__ import annotations

import io
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import HORIZONS, prepare_bars
from ..registry import log_run
from ..settings import REPORTS, ROOT, SERVER_TZ, TICK_M1_PATH, costs
from .common import decisions, labels, manifest

T0, T1 = pd.Timestamp("2025-01-02", tz="UTC"), pd.Timestamp("2025-07-01", tz="UTC")
FLAGS = 2 | 4


def resolve(cases: pd.DataFrame, b: pd.DataFrame, tick_m1: pd.DataFrame, comm: float) -> pd.DataFrame:
    """cases: ambiguous labels with k_exit, side, fill, d, m. Adds first_touch: tp | sl | unresolved."""
    tk = b.index[cases["k_exit"].to_numpy()]
    cases = cases.assign(tk=tk, file=tk.tz_convert(SERVER_TZ).strftime("%Y-%m-%d"))
    res = np.full(len(cases), "unresolved", dtype=object)
    raw_close = b["close"]
    sp = b["spread_px"].to_numpy()
    for f, idx in cases.groupby("file").groups.items():
        p = ROOT / "GOLD" / f"{f}.parquet"
        if not p.exists():
            continue
        t = pd.read_parquet(p, columns=["bid", "flags"])
        t = t[(t["flags"].to_numpy() & FLAGS) != 0]
        ti = t.index.as_unit("ns").asi8
        bid = t["bid"].to_numpy()
        for q in idx:
            row = cases.loc[q]
            k = int(row.k_exit)
            if row.tk not in tick_m1.index:
                continue
            off = raw_close.iloc[k] - tick_m1.at[row.tk, "close"]
            a = np.searchsorted(ti, row.tk.value, "left")
            z = np.searchsorted(ti, row.tk.value + 60 * 10**9, "left")
            px = bid[a:z] + off + (0.0 if row.side > 0 else sp[k])
            sl = row.fill - row.side * row.d
            tp = row.fill + row.side * row.m * row.d
            hs = np.flatnonzero(px <= sl) if row.side > 0 else np.flatnonzero(px >= sl)
            ht = np.flatnonzero(px >= tp) if row.side > 0 else np.flatnonzero(px <= tp)
            if len(hs) == 0 and len(ht) == 0:
                continue
            first_s = hs[0] if len(hs) else 10**9
            first_t = ht[0] if len(ht) else 10**9
            res[cases.index.get_loc(q)] = "tp" if first_t < first_s else "sl"
    cases["first_touch"] = res
    cases["r_true"] = np.where(res == "tp", (cases.m * cases.d - comm) / (cases.d + comm), cases.r_net)
    return cases


def manual(b: pd.DataFrame, g: pd.DataFrame, comm: float, n: int = 20, seed: int = 7) -> str:
    rng = np.random.default_rng(seed)
    out = []
    for q in range(n):
        H = int(rng.choice(HORIZONS))
        lab = labels(H, g, cols=["g", "side", "m", "r_net", "reason", "k_exit", "fill", "ambig"])
        r = lab.iloc[rng.integers(len(lab))]
        j, k = int(r.j), int(r.k_exit)
        sl, tp = r.fill - r.side * r.d, r.fill + r.side * r.m * r.d
        out.append(f"\n#{q + 1} H={H} m={r.m} side={'BUY' if r.side > 0 else 'SELL'} fill={r.fill:.2f} "
                   f"d={r.d:.3f} SL={sl:.2f} TP={tp:.2f} -> reason={int(r.reason)} r_net={r.r_net:.4f} ambig={bool(r.ambig)}")
        seg = b.iloc[j:k + 1][["open", "high", "low", "close", "spread_px"]].copy()
        seg.index = seg.index.strftime("%Y-%m-%d %H:%M UTC")
        out.append(seg.round(3).to_string())
    return "reason codes: 0 sl, 1 stop_gap, 2 tp, 3 forced, 4 gap, 5 time\n" + "\n".join(out)


def main() -> None:
    log_run("E0_PART3", "started", dataset_commit=manifest()["commit"])
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    g = decisions()
    g = g[g.period.isin(["DEV", "VAL"])]
    b = prepare_bars(load_m1())
    tick_m1 = pd.read_parquet(TICK_M1_PATH)
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("### d. Ambiguous exit bars (stop and target inside the same M1 bar; stop counted first)")
        rows = []
        for H in HORIZONS:
            lab = labels(H, g, cols=["g", "side", "m", "r_net", "k_exit", "fill", "ambig"])
            sh = lab.groupby(["m", "period"])["ambig"].mean().unstack() * 100
            win = lab[(pd.DatetimeIndex(b.index[lab.j.to_numpy()]) >= T0) & (pd.DatetimeIndex(b.index[lab.j.to_numpy()]) < T1)]
            amb = resolve(win[win.ambig].copy(), b, tick_m1, comm)
            for m in sh.index:
                a = amb[amb.m == m]
                nwin = (win.m == m).sum()
                rows.append({"cfg": f"H{H}_m{m}", "ambig_DEV_%": sh.loc[m, "DEV"], "ambig_VAL_%": sh.loc[m, "VAL"],
                             "win_labels": nwin, "win_ambig": len(a),
                             "resolved_%": (a.first_touch != "unresolved").mean() * 100 if len(a) else np.nan,
                             "tp_first_%_of_resolved": (a.first_touch == "tp").sum() / max(1, (a.first_touch != "unresolved").sum()) * 100,
                             "dR_mean_all_labels": (a.r_true - a.r_net).sum() / max(1, nwin)})
        print(pd.DataFrame(rows).round(4).to_string(index=False))
        print("\ndR_mean_all_labels = how much mean r_net per trade rises if ambiguous bars used the true tick order "
              "(2025-01..06 window). Stop-first is the conservative bias.")
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "e0_part3.txt").write_text(buf.getvalue(), encoding="utf-8")
    (REPORTS / "e0_manual_check.txt").write_text(manual(b, g, comm), encoding="utf-8")
    log_run("E0_PART3", "ok")
    print(buf.getvalue())


if __name__ == "__main__":
    main()
