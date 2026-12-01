"""Engine phase E0: event counts per family / type / year on development data (2016 → 2026-01-09).
NO outcomes are computed or looked at here (design rule). Output: reports/engine_e0.md, data/engine/events_dev.parquet
"""
import time

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.data import load_bars
from tsr.engine.events import FAMILIES, Ctx, all_events

t0 = time.time()
bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal_mod.load())
ev = all_events(ctx)
ev["ts"] = bars.index[ev.i.to_numpy()]
ev["year"] = ev.ts.dt.year
out = config.DATA / "engine"
out.mkdir(exist_ok=True)
ev.to_parquet(out / "events_dev.parquet")
days = pd.Series(ctx.day).groupby(bars.index.year).nunique()

by_type = ev.groupby(["family", "type"]).agg(events=("i", "size"), long_share=("side", lambda s: (s > 0).mean()),
                                            median_strength=("strength", "median"))
by_type["per_day"] = by_type.events / days.sum()
fam_year = ev.pivot_table(index="family", columns="year", values="i", aggfunc="size").fillna(0)
fam_year_pd = (fam_year / days.reindex(fam_year.columns).to_numpy()).round(2)

# decision points (before cool-downs, which belong to E1): distinct minutes and proposed (minute, side) rows
rows = ev.drop_duplicates(["i", "side"])
minutes = ev.i.nunique()
fams = sorted(FAMILIES)
pm = ev.drop_duplicates(["i", "family"]).assign(v=1).pivot_table(index="i", columns="family", values="v", fill_value=0)
pm = pm.astype(bool)
co =pd.DataFrame({a: [(pm[a] & pm[b]).sum() / pm[a].sum() for b in fams] for a in fams}, index=fams).T.round(2)
conflict = ev.groupby("i").side.nunique().gt(1).mean()

md = ["# Engine E0 — event counts (gold, dev data 2016 → 2026-01-09, no outcomes)\n",
      f"Bars: {len(bars):,}; trading days: {days.sum():,}; events: {len(ev):,}; runtime {time.time() - t0:.0f}s.  ",
      f"Distinct event minutes: {minutes:,} ({minutes / days.sum():.1f}/day); proposed (minute, side) rows: {len(rows):,} "
      f"({len(rows) / days.sum():.1f}/day); minutes where families disagree on direction: {conflict:.1%}.\n",
      "Causality: tests/test_engine_events.py — every family unchanged when the future is removed or altered, at 5 cut points.\n",
      "## Per family and type\n", by_type.round(3).to_markdown(),
      "\n## Events per trading day, by family and year\n", fam_year_pd.to_markdown(),
      "\n## Co-occurrence: share of a family's event minutes (row) where another family (column) also fires\n",
      co.to_markdown()]
(config.REPORTS / "engine_e0.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
