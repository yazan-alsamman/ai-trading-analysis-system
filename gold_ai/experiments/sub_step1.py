"""SUBENGINE_PLAN step 1: cluster families into sub-engines on DEV (2021-01-01 .. 2025-06-30) only.
Distance = 1 - max(daily-R correlation, shared-entry share of the smaller family); average linkage cut at 0.4;
groups with < 200 DEV entries merge into the most correlated group."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .unified_stage0 import DEST
from .unified_stage2 import opportunity

PLAN = DEST.parents[1] / "plans" / "SUBENGINE_PLAN.md"
DEV = ("2021-01-01", "2025-06-30")
SUB = DEST / "sub"


def main() -> None:
    sha = verify(PLAN)
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet", columns=["pos", "side", "family", "r_e0", "t"])
    T["cid"] = opportunity(b, T)["cid"].to_numpy()
    D = T[(T["t"] >= DEV[0]) & (T["t"] <= DEV[1])].copy()
    days = pd.bdate_range(*DEV)
    fams = sorted(D["family"].unique())
    one = D.sort_values("pos", kind="stable").drop_duplicates(["family", "cid"])
    daily = pd.DataFrame({f: g.groupby("t")["r_e0"].sum() for f, g in one.groupby("family")}).reindex(days, fill_value=0.0)[fams].fillna(0.0)
    corr = daily.corr().fillna(0.0).to_numpy()
    # shared entries
    E = D.drop_duplicates(["family", "pos", "side"])
    n = E.groupby("family").size().reindex(fams).to_numpy()
    idx = {f: i for i, f in enumerate(fams)}
    shared = np.zeros((len(fams), len(fams)))
    for _, g in E.groupby(["pos", "side"])["family"]:
        if len(g) > 1:
            ii = [idx[f] for f in g]
            for a in ii:
                for c in ii:
                    if a != c:
                        shared[a, c] += 1
    ov = shared / np.minimum.outer(n, n)
    sim_ = np.maximum(corr, ov); np.fill_diagonal(sim_, 1.0)
    dist = np.clip(1 - sim_, 0, None); dist = (dist + dist.T) / 2; np.fill_diagonal(dist, 0.0)
    lab = fcluster(linkage(squareform(dist, checks=False), "average"), t=0.4, criterion="distance")
    grp = pd.Series(lab, index=fams)

    def entries(g):  # unique DEV entries per group
        return E[E["family"].isin(grp[grp == g].index)].drop_duplicates(["pos", "side"]).shape[0]

    def gdaily(g):
        return daily[grp[grp == g].index].sum(1)

    while True:
        sizes = {g: entries(g) for g in grp.unique()}
        small = [g for g, s in sizes.items() if s < 200]
        if not small or len(sizes) == 1:
            break
        g = min(small, key=sizes.get)
        others = [x for x in sizes if x != g]
        tgt = max(others, key=lambda x: np.corrcoef(gdaily(g), gdaily(x))[0, 1] if gdaily(x).std() > 0 and gdaily(g).std() > 0 else -1)
        grp[grp == g] = tgt
    # stable engine names: E01.. by DEV entries
    sizes = {g: entries(g) for g in grp.unique()}
    order = sorted(sizes, key=sizes.get, reverse=True)
    name = {g: f"E{i + 1:02d}" for i, g in enumerate(order)}
    out = pd.DataFrame({"family": fams, "engine": [name[g] for g in grp]})
    SUB.mkdir(parents=True, exist_ok=True)
    out.to_csv(SUB / "engines.csv", index=False); out.to_csv(REPORTS / "sub_step1_engines.csv", index=False)
    pd.set_option("display.width", 220); pd.set_option("display.max_colwidth", 160)
    rows = []
    for g in order:
        d = gdaily(g); mem = list(grp[grp == g].index)
        rows.append({"engine": name[g], "families": len(mem), "DEV_entries": sizes[g], "per_day": round(sizes[g] / len(days), 2),
                     "raw_DEV_sharpe(sum of families)": round(d.mean() / d.std() * np.sqrt(252), 3) if d.std() > 0 else np.nan,
                     "members": ", ".join(mem)})
    R = pd.DataFrame(rows); print(R.to_string(index=False))
    eng_daily = pd.DataFrame({name[g]: gdaily(g) for g in order})
    print("max |corr| between engines (DEV daily):", round(float((eng_daily.corr().abs() - np.eye(len(order))).max().max()), 3))
    R.to_csv(REPORTS / "sub_step1_summary.csv", index=False)
    log_run("SUB_STEP1", "finished", plan=sha[:12], engines=len(order))


if __name__ == "__main__":
    main()
