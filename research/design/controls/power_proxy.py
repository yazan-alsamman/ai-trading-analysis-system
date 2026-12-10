"""Variance / power proxy on DEV (2016-2023). HOLDOUT is never loaded.

Proxy trade: every eligible M5 close is a decision bar, random side (seed 1),
market entry on the next M1 bar, SL = 1 x ATR(M15,14), TP = 1 x SL, max 180 M1 bars,
costs = recorded Raw spread + 2 pts safety + $7/lot RT commission, first touch on M1
with bid/ask, stop wins when both levels are inside one bar.

Outputs research/design/controls/out/power_proxy.json and power_proxy.txt

Usage: python research/design/controls/power_proxy.py  (about 3-6 min, < 3 GB RAM)
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "research"))
sys.path.insert(0, HERE)
os.chdir(ROOT)
from engine.config import PERIODS, Costs  # noqa: E402
from engine.data import Arrays, atr, higher_tf, load_market  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402

import stats as S  # noqa: E402
from matched_random import eligible_mask  # noqa: E402
from proxy_labeler import label_market  # noqa: E402

OUT = os.path.join(HERE, "out")
PER_DAY = 5.5
N_SAMPLES = 100            # repeated 5.5/day samples per scenario
N_BOOT = 400
SEED = 20261206
WINDOWS = {                # trading days available for each use (HOLDOUT is a calendar estimate)
    "DEV_OOS_2018_2023": None, "DEV_full": None, "VAL_2024_2025H1": 375, "HOLDOUT_est": 345,
}


def atr_on_m1(bars: pd.DataFrame, rule: str = "15min", n: int = 14) -> np.ndarray:
    """ATR(rule, n) known at each M1 position: value of the last COMPLETED HTF bar."""
    h = higher_tf(bars, rule)
    a = atr(h, n).to_numpy()
    out = np.full(len(bars), np.nan)
    out[h["pos"].to_numpy()] = a
    return pd.Series(out).ffill().to_numpy()


def crosscheck(arr: Arrays, ev: pd.DataFrame, lab: pd.DataFrame, k: int = 300) -> dict:
    """Label a random subset with the engine simulator one event at a time."""
    rng = np.random.default_rng(5)
    idx = rng.choice(np.flatnonzero(lab["filled"].to_numpy()), k, replace=False)
    diffs = []
    for i in idx:
        s = pd.DataFrame([{"bar": int(ev["pos"].iat[i]), "side": int(ev["side"].iat[i]), "kind": "market",
                           "price": np.nan, "sl": lab["sl"].iat[i], "tp": lab["tp"].iat[i], "expiry": 1,
                           "atr": np.nan, "tag": "x", "grade": 1.0}])
        tr = simulate(arr, s, Manage(max_bars=180), Costs())
        diffs.append(abs(tr["r"].iat[0] - lab["r"].iat[i]) if len(tr) else np.inf)
    diffs = np.array(diffs)
    return {"n": k, "max_abs_diff_r": float(diffs.max()), "share_exact": float(np.mean(diffs < 1e-9))}


def sample_days(df: pd.DataFrame, rng: np.random.Generator, mode: str) -> np.ndarray:
    """Row indices of one 5.5/day selection. dispersed: uniform within the day.
    clustered: consecutive M5 decisions after a random anchor (max intra-day correlation).
    peak: uniform inside 15:00-18:59 server time only."""
    out = []
    for _, g in df.groupby("day", sort=False).indices.items():
        k = 5 + int(rng.random() < 0.5)
        if mode == "peak":
            g = g[df["hour"].to_numpy()[g] // 1 >= 15]
            g = g[df["hour"].to_numpy()[g] <= 18]
        if len(g) < k:
            continue
        if mode == "clustered":
            a = rng.integers(0, len(g) - k + 1)
            out.append(g[a:a + k])
        else:
            out.append(rng.choice(g, k, replace=False))
    return np.concatenate(out)


def se_set(sub: pd.DataFrame, days: pd.DatetimeIndex, value: str, seed: int) -> dict:
    t = S.day_table(sub, days, value)
    b = S.boot_mean(t, n_boot=N_BOOT, mean_block=5, seed=seed)
    b1 = S.boot_mean(t, n_boot=N_BOOT, mean_block=1, seed=seed)
    x = sub[value].to_numpy()
    iid = x.std(ddof=1) / np.sqrt(len(x))
    return {"mean": b["mean"], "se_iid": iid, "se_day": b1["se"], "se_block5": b["se"], "n": len(x)}


def main() -> None:
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    end = PERIODS["DEV"][1]
    bars = load_market(Costs(), end=end)
    assert bars.index.max() < pd.Timestamp("2025-07-01")
    arr = Arrays.from_frame(bars)
    atr15 = atr_on_m1(bars)
    elig = eligible_mask(bars, atr_at=atr15)
    h5 = higher_tf(bars, "5min")
    pos = h5["pos"].to_numpy()
    pos = pos[elig[pos]]
    rng = np.random.default_rng(1)
    side = np.where(rng.random(len(pos)) < 0.5, 1, -1)
    print(f"loaded {len(bars):,} bars, {len(pos):,} M5 decisions  ({time.time() - t0:.0f}s)", flush=True)

    lab = label_market(arr, pos, side, atr15[pos], 1.0, 1.0, 180, comm=Costs().comm_px)
    ev = pd.DataFrame({"pos": pos, "side": side})
    cc = crosscheck(arr, ev, lab)
    print("cross-check vs engine.sim:", cc, f"({time.time() - t0:.0f}s)", flush=True)

    df = pd.concat([ev, lab], axis=1)
    df = df[df["filled"]].copy()
    tt = bars.index[df["pos"].to_numpy()]
    df["t"] = tt
    df["day"] = tt.normalize()
    df["hour"] = tt.hour
    df["year"] = tt.year
    df["win"] = (df["r"] > 0).astype(float)
    df["cost_r"] = (bars["spread_px"].to_numpy()[df["pos"].to_numpy() + 1] + Costs().comm_px) / (
        atr15[df["pos"].to_numpy()] + Costs().comm_px)
    df = df[df["day"] >= "2016-02-15"].reset_index(drop=True)   # ATR warm-up

    res = {"crosscheck_vs_engine": cc}
    res["all_entries"] = {
        "n": len(df), "days": int(df["day"].nunique()), "mean_r": df["r"].mean(), "sd_r": df["r"].std(),
        "win_rate": df["win"].mean(), "tp_share": float((df["exit_reason"] == "tp").mean()),
        "time_exit_share": float((df["exit_reason"] == "time").mean()), "mean_cost_r": df["cost_r"].mean(),
        "mean_r_gross_approx": float(df["r"].mean() + df["cost_r"].mean()),
    }
    res["by_year"] = df.groupby("year").agg(n=("r", "size"), mean_r=("r", "mean"), sd_r=("r", "std"),
                                            win=("win", "mean"), cost_r=("cost_r", "mean")).round(4).reset_index().to_dict("records")

    # intra-day correlation (one-way ANOVA estimator) on all entries
    g = df.groupby("day")["r"]
    m_i = g.size().to_numpy(float)
    N, D = m_i.sum(), len(m_i)
    msb = np.sum(m_i * (g.mean().to_numpy() - df["r"].mean()) ** 2) / (D - 1)
    msw = np.sum((g.count() - 1) * g.var().fillna(0)) / (N - D)
    m0 = (N - np.sum(m_i ** 2) / N) / (D - 1)
    res["icc_all_entries"] = float((msb - msw) / (msb + (m0 - 1) * msw))
    daym = g.mean()
    res["day_mean_autocorr"] = {f"lag{k}": float(daym.autocorr(k)) for k in (1, 2, 5)}

    # repeated 5.5/day samples on the DEV-OOS window (2018-2023)
    oos = df[df["day"] >= "2018-01-01"].reset_index(drop=True)
    days_oos = pd.DatetimeIndex(np.sort(oos["day"].unique()))
    days_all = pd.DatetimeIndex(np.sort(df["day"].unique()))
    WINDOWS["DEV_OOS_2018_2023"] = len(days_oos)
    WINDOWS["DEV_full"] = len(days_all)
    res["windows_days"] = WINDOWS
    rng = np.random.default_rng(SEED)
    scen = {}
    for mode in ("dispersed", "clustered", "peak"):
        rows = {"r": [], "win": []}
        pair = {"corr_daymean": [], "se_delta_r": [], "se_delta_win": []}
        for s in range(N_SAMPLES if mode == "dispersed" else N_SAMPLES // 2):
            ia = sample_days(oos, rng, mode)
            ib = sample_days(oos, rng, mode)
            A, B = oos.iloc[ia], oos.iloc[ib]
            for v in ("r", "win"):
                rows[v].append(se_set(A, days_oos, v, seed=s))
            ta, tb = S.day_table(A, days_oos, "r"), S.day_table(B, days_oos, "r")
            ma = ta[:, 0] / np.maximum(ta[:, 1], 1)
            mb = tb[:, 0] / np.maximum(tb[:, 1], 1)
            keep = (ta[:, 1] > 0) & (tb[:, 1] > 0)
            pair["corr_daymean"].append(np.corrcoef(ma[keep], mb[keep])[0, 1])
            pair["se_delta_r"].append(S.boot_diff(ta, [tb], n_boot=N_BOOT, seed=s)["se"])
            wa, wb = S.day_table(A, days_oos, "win"), S.day_table(B, days_oos, "win")
            pair["se_delta_win"].append(S.boot_diff(wa, [wb], n_boot=N_BOOT, seed=s)["se"])
        sc = {}
        for v in ("r", "win"):
            d = pd.DataFrame(rows[v]).mean()
            sc[v] = d.to_dict()
            sc[v]["design_effect_day"] = float((d["se_day"] / d["se_iid"]) ** 2)
            sc[v]["design_effect_block5"] = float((d["se_block5"] / d["se_iid"]) ** 2)
        sc["pair"] = {k: float(np.mean(x)) for k, x in pair.items()}
        scen[mode] = sc
        print(mode, "done", f"({time.time() - t0:.0f}s)", flush=True)
    res["scenarios_5p5_per_day_DEV_OOS"] = scen

    # power: per-day variance of the estimators, scaled to every window
    Doos = len(days_oos)
    power = {}
    for mode, sc in scen.items():
        v_delta_r = sc["pair"]["se_delta_r"] ** 2 * Doos
        v_delta_w = sc["pair"]["se_delta_win"] ** 2 * Doos
        v_mean_r = sc["r"]["se_block5"] ** 2 * Doos
        p = {
            "days_for_delta_0.05R_arms": S.n_days_needed(v_delta_r, 0.05),
            "days_for_delta_3pp_win_arms": S.n_days_needed(v_delta_w, 0.03),
            "days_for_mean_0.05R_vs_0": S.n_days_needed(v_mean_r, 0.05),
            "days_for_mean_0.10R_vs_0": S.n_days_needed(v_mean_r, 0.10),
        }
        for w, nd in WINDOWS.items():
            p[f"mde_delta_r_{w}"] = S.mde(v_delta_r, nd)
            p[f"mde_delta_win_{w}"] = S.mde(v_delta_w, nd)
            p[f"mde_mean_r_vs0_{w}"] = S.mde(v_mean_r, nd)
            p[f"se_delta_r_{w}"] = float(np.sqrt(v_delta_r / nd))
        power[mode] = p
    res["power"] = power

    # trial budget on the DEV-OOS window (dispersed and clustered)
    budget = {}
    for mode in ("dispersed", "clustered"):
        se = scen[mode]["pair"]["se_delta_r"]
        budget[mode] = {
            "se_delta_r": se,
            "max_configs_sesoi_0.05": S.max_configs(se, 0.05),
            "max_configs_sesoi_0.10": S.max_configs(se, 0.10),
            "expected_max_null_delta": {k: S.expected_max_null(se, k) for k in (1, 5, 10, 20, 50, 100, 200)},
        }
    res["trial_budget"] = budget
    res["runtime_s"] = time.time() - t0

    with open(os.path.join(OUT, "power_proxy.json"), "w") as f:
        json.dump(res, f, indent=2, default=float)
    lines = [json.dumps({k: res[k] for k in ("crosscheck_vs_engine", "all_entries", "icc_all_entries",
                                             "day_mean_autocorr", "windows_days")}, indent=1, default=float)]
    lines.append(pd.DataFrame(res["by_year"]).to_string())
    for mode, sc in scen.items():
        lines.append(f"\n== {mode}: r " + json.dumps(sc["r"], default=float))
        lines.append(f"   win " + json.dumps(sc["win"], default=float))
        lines.append(f"   pair " + json.dumps(sc["pair"], default=float))
    lines.append("\n== power\n" + pd.DataFrame(power).round(4).to_string())
    lines.append("\n== trial budget\n" + json.dumps(budget, indent=1, default=float))
    txt = "\n".join(lines)
    with open(os.path.join(OUT, "power_proxy.txt"), "w") as f:
        f.write(txt)
    print(txt)
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
