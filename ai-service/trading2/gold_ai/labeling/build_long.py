"""Long intraday labels (plan: gold_ai/plans/EL_PLAN.md section 2).

Same decision grid and simulator as labels_v1. Stop d_L = sigma15 * sqrt(8) (= d_120), targets m in {2, 3, none},
no time limit: exit at stop, target, forced flat (16:45 NY, Fri 16:30) or a data gap > 30 min.
Eligible: d_L finite > 0 and >= 60 minutes left to forced flat.
Output: gold_ai/datasets/labels_long_v1/{labels.parquet, manual_check.txt, describe.txt, manifest.json}
Run: python -m gold_ai.labeling.build_long
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..registry import git_commit, log_run, sha256_file, verify
from ..settings import M1_PATH, NEWS_PATH, PKG, costs
from .barriers import arrays, label
from .sampler import ONE_MIN, prepare_bars

VERSION = "labels_long_v1"
OUT = PKG / "datasets" / VERSION
V1 = PKG / "datasets" / "labels_v1"
PLAN = PKG / "plans" / "EL_PLAN.md"
NO_TP = 1e9           # target never reached
NO_H = 10**6          # no time barrier (minutes)
MULTS_L = (2.0, 3.0, np.inf)
MIN_LEFT = 60         # minutes to forced flat required at entry


def parity(arr, g, comm) -> float:
    """New path with H=120, m=1.5 must reproduce labels_v1/labels_H120 exactly."""
    old = pd.read_parquet(V1 / "labels_H120.parquet", columns=["g", "side", "m", "r_net", "r_gross", "reason"])
    old = old[old.m == 1.5].reset_index(drop=True)
    gi = g.set_index("g")
    js, d = gi.loc[old.g, "j"].to_numpy(), gi.loc[old.g, "d_120"].to_numpy(np.float64)
    rn, why, *_ = label(arr, js, old.side.to_numpy(), d, 1.5, 120, comm)
    rg, *_ = label(arr, js, old.side.to_numpy(), d, 1.5, 120, comm, gross=True)
    diff = max(np.max(np.abs(rn - old.r_net.to_numpy())), np.max(np.abs(rg - old.r_gross.to_numpy())))
    if diff > 1e-5 or (why != old.reason.to_numpy()).any():
        raise RuntimeError(f"parity failed: max diff {diff}")
    return float(diff)


def manual(b, lab, n=20, seed=11) -> str:
    rng = np.random.default_rng(seed)
    out = ["reason codes: 0 sl, 1 stop_gap, 2 tp, 3 forced, 4 gap. Times UTC. Prices: bid bars (BUY exits at bid,"
           " SELL exits at bid + spread)."]
    for q, idx in enumerate(rng.choice(len(lab), n, replace=False)):
        r = lab.iloc[idx]
        j, k, s = int(r.j), int(r.k_exit), int(r.side)
        sl = r.fill - s * r.d
        tp = r.fill + s * r.m * r.d if np.isfinite(r.m) else np.nan
        seg = b.iloc[j:k + 1][["open", "high", "low", "close", "spread_px"]].copy()
        exs = seg[["high", "low"]].add(seg["spread_px"] if s < 0 else 0, axis=0)
        before = exs.iloc[:-1]
        out.append(f"\n#{q + 1} {'BUY' if s > 0 else 'SELL'} m={r.m} entry={b.index[j]:%Y-%m-%d %H:%M} fill={r.fill:.2f} "
                   f"d={r.d:.2f} SL={sl:.2f} TP={tp:.2f} -> exit {b.index[k]:%Y-%m-%d %H:%M} reason={int(r.reason)} "
                   f"held={k - j + 1}m r_net={r.r_net:.4f} r_gross={r.r_gross:.4f}")
        out.append(f"   bars before exit bar: exit-side low min={before['low'].min() if len(before) else np.nan:.2f} "
                   f"high max={before['high'].max() if len(before) else np.nan:.2f} (must not cross SL/TP)")
        show = seg if len(seg) <= 12 else pd.concat([seg.iloc[:5], seg.iloc[-5:]])
        show.index = show.index.strftime("%m-%d %H:%M")
        out.append(show.round(2).to_string())
    return "\n".join(out)


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("BUILD_" + VERSION, "started", plan=plan_sha[:12], commit=git_commit())
    OUT.mkdir(parents=True, exist_ok=True)
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    b = prepare_bars(load_m1())                      # guarded: DEV + VAL only
    g = pd.read_parquet(V1 / "decisions.parquet")
    arr = arrays(b)
    diff = parity(arr, g, comm)
    print(f"parity H120 m1.5 vs labels_v1: max diff {diff:.1e}, reasons identical ({time.time() - t0:.0f}s)", flush=True)

    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    j = g["j"].to_numpy()
    d = g["d_120"].to_numpy(np.float64)
    elig = np.isfinite(d) & (d > 0) & (t[j] + MIN_LEFT * ONE_MIN <= flat[j])
    e = g[elig]
    n, k = len(e), len(MULTS_L)
    js = np.tile(e["j"].to_numpy(), 2 * k)
    gid = np.tile(e["g"].to_numpy(), 2 * k)
    dd = np.tile(e["d_120"].to_numpy(np.float64), 2 * k)
    side = np.repeat(np.tile([1, -1], k), n)
    m = np.repeat(np.repeat(np.array(MULTS_L), 2), n)
    mk = np.where(np.isfinite(m), m, NO_TP)
    rn, why, kx, mfe, mae, amb, fill = label(arr, js, side, dd, mk, NO_H, comm)
    rg, whyg, kg, _, _, _, _ = label(arr, js, side, dd, mk, NO_H, comm, gross=True)
    lab = pd.DataFrame({
        "g": gid, "side": side.astype(np.int8), "m": m.astype(np.float32),
        "r_net": rn.astype(np.float32), "r_gross": rg.astype(np.float32), "reason": why, "reason_gross": whyg,
        "k_exit": kx, "k_exit_gross": kg, "held": (kx - js + 1).astype(np.int32),
        "mfe_r": mfe.astype(np.float32), "mae_r": mae.astype(np.float32), "fill": fill})
    if (why == 5).any() or (why == 6).any():
        raise RuntimeError("time/end exit found in long labels")
    lab.to_parquet(OUT / "labels.parquet")
    print(f"labels: {n:,} decisions -> {len(lab):,} rows ({time.time() - t0:.0f}s)", flush=True)

    x = lab.join(g.set_index("g")[["j", "tday", "t_dec"]], on="g")
    x["d"] = np.tile(e["d_120"].to_numpy(np.float64), 2 * k)
    x["year"] = pd.DatetimeIndex(x["t_dec"]).year
    (OUT / "manual_check.txt").write_text(manual(b, x), encoding="utf-8")
    desc = []
    with pd.option_context("display.width", 200):
        desc.append("exit reason share by m (0 sl, 1 stop_gap, 2 tp, 3 forced, 4 gap):")
        desc.append(pd.crosstab(x["m"], x["reason"], normalize="index").round(3).to_string())
        desc.append("\nheld minutes, median by m and year:")
        desc.append(x.pivot_table(index="year", columns="m", values="held", aggfunc="median").to_string())
        desc.append("\nrandom-entry mean R by year (all decisions, both sides):")
        desc.append(x.pivot_table(index="year", columns=["m", "side"], values=["r_gross", "r_net"],
                                  aggfunc="mean").round(4).to_string())
    (OUT / "describe.txt").write_text("\n".join(desc), encoding="utf-8")
    manifest = {
        "version": VERSION, "built_utc": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "commit": git_commit(), "plan_sha256": plan_sha, "labels_v1_commit": json.loads(
            (V1 / "manifest.json").read_text(encoding="utf-8"))["commit"],
        "sources": {"m1": sha256_file(M1_PATH), "news": sha256_file(NEWS_PATH)},
        "decisions_eligible": int(n), "rows": int(len(lab)), "mults": ["2", "3", "inf"],
        "stop": "d_120 = sigma15*sqrt(8)", "min_minutes_to_flat": MIN_LEFT, "parity_max_diff": diff,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log_run("BUILD_" + VERSION, "ok", rows=len(lab), seconds=round(time.time() - t0))
    print("\n".join(desc))


if __name__ == "__main__":
    main()
