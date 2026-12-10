"""E0 part 1 (plan §9a, §9b, §10): eligibility, cost, random entry, primary-config rule.
Writes gold_ai/reports/e0_part1.txt.  Run: python -m gold_ai.experiments.e0_tables"""
from __future__ import annotations

import io
from contextlib import redirect_stdout

import pandas as pd

from ..labeling.sampler import HORIZONS
from ..registry import log_run
from ..settings import REPORTS
from .common import decisions, labels, manifest

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)


def eligibility(g: pd.DataFrame) -> None:
    print("\n### a. Decisions, eligibility and cost by year x H")
    rows = []
    for H in HORIZONS:
        e = g[g[f"elig_{H}"]]
        t = pd.DataFrame({
            "decisions": g.groupby("year").size(),
            "elig_%": (g.groupby("year")[f"elig_{H}"].mean() * 100).round(1),
            "cost_ok_%": (e.groupby("year")[f"cost_r_{H}"].apply(lambda s: (s <= 0.10).mean()) * 100).round(1),
            "med_cost_r": e.groupby("year")[f"cost_r_{H}"].median().round(3),
        })
        t["H"] = H
        rows.append(t.reset_index())
    t = pd.concat(rows)
    for col in ("cost_ok_%", "med_cost_r"):
        print(f"\n{col}:")
        print(t.pivot(index="year", columns="H", values=col))
    print("\ndecisions per year:", g.groupby("year").size().to_dict())


def random_entry(g: pd.DataFrame) -> None:
    print("\n### b. Random entry = every eligible decision, both sides (mean R per trade)")
    rows = []
    for H in HORIZONS:
        lab = labels(H, g, cols=["g", "side", "m", "r_net", "r_gross"])
        for (m, yr), x in lab.groupby(["m", "year"]):
            rows.append({"H": H, "m": m, "year": yr, "n": len(x), "net": x.r_net.mean(), "gross": x.r_gross.mean(),
                         "cost_r": x.cost_r.mean()})
        for (m, per, sd), x in lab[lab.period.isin(["DEV", "VAL"])].groupby(["m", "period", "side"]):
            rows.append({"H": H, "m": m, "year": f"{per}{'+' if sd > 0 else '-'}", "n": len(x),
                         "net": x.r_net.mean(), "gross": x.r_gross.mean(), "cost_r": x.cost_r.mean()})
    t = pd.DataFrame(rows)
    t["cfg"] = "H" + t.H.astype(str) + "_m" + t.m.astype(str)
    for col in ("net", "gross"):
        print(f"\nmean r_{col}:")
        print(t.pivot(index="year", columns="cfg", values=col).round(3).to_string())
    print("\nmean cost_r (per H, m-independent):")
    print(t[t.m == 1.5].pivot(index="year", columns="H", values="cost_r").round(3).to_string())
    print("\nsanity: gross + net difference vs cost_r (DEV/VAL, pooled sides)")
    s = t[t.year.astype(str).str.match(r"^\d{4}$")].copy()
    s["net_minus_gross"] = s.net - s.gross
    print(s.groupby("cfg")[["net_minus_gross", "cost_r"]].mean().round(3).T.to_string())


def primary_rule(g: pd.DataFrame) -> None:
    print("\n### §10 Primary configuration rule (VAL, cost only)")
    v = g[g.period == "VAL"]
    chosen = None
    for H in HORIZONS:
        e = v[v[f"elig_{H}"]]
        ok = (e[f"cost_r_{H}"] <= 0.10).mean()
        med = e[f"cost_r_{H}"].median()
        passed = ok >= 0.80 and med <= 0.08
        print(f"H={H:>3}: cost_ok={ok * 100:.1f}%  median cost_r={med:.3f}  -> {'PASS' if passed else 'fail'}")
        if passed and chosen is None:
            chosen = H
    chosen = chosen or 120
    print(f"PRIMARY CONFIG: H={chosen}, m=1.5")
    return chosen


def main() -> None:
    log_run("E0_PART1", "started", dataset_commit=manifest()["commit"])
    g = decisions()
    g = g[g.period.isin(["DEV", "VAL"])]
    buf = io.StringIO()
    with redirect_stdout(buf):
        print(f"dataset labels_v1 commit {manifest()['commit']}; periods DEV+VAL only")
        eligibility(g)
        random_entry(g)
        chosen = primary_rule(g)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "e0_part1.txt").write_text(buf.getvalue(), encoding="utf-8")
    log_run("E0_PART1", "ok", primary_H=chosen)
    print(buf.getvalue())


if __name__ == "__main__":
    main()
