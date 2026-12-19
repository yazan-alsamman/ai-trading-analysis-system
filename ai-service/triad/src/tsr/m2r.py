"""Shared runner for the models → rules programme: walk-forward model, explanation on learning years, markdown report."""
from __future__ import annotations

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from . import config
from .explain import dependence, distill_tree, error_profile, shap_summary
from .pipeline import PARAMS


def period_of(year: np.ndarray) -> np.ndarray:
    return np.where(year < 2019, "learn 2016-18", np.where(year <= 2022, "OOS 2019-22", "VALID 2023-25"))


def run(name: str, doc: str, X: pd.DataFrame, y: np.ndarray, value: np.ndarray, year: np.ndarray, slug: str,
        days_per_period=None, extra: pd.DataFrame | None = None) -> pd.DataFrame:
    """value = net R of the statistics trade (NaN where no trade). Writes reports/model_<slug>.md and data parquet."""
    days_per_period = days_per_period or {"OOS 2019-22": 4 * 258, "VALID 2023-25": 3 * 258}
    per = period_of(year)
    p = np.full(len(X), np.nan)
    for Y in range(2019, 2026):
        tr, te = year < Y, year == Y
        if te.sum() and tr.sum():
            p[te] = LGBMClassifier(**PARAMS, random_state=0).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    ref = np.sort(p[per == "OOS 2019-22"])
    pct = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
    has = np.isfinite(value)
    rows = []
    for pn in ("OOS 2019-22", "VALID 2023-25"):
        m = per == pn
        row = {"period": pn, "rows": int(m.sum()), "per_day": m.sum() / days_per_period[pn], "base_rate": y[m].mean(),
               "ALL trade avg R": np.nanmean(value[m & has])}
        for q in (5, 10, 20):
            mm = m & (pct <= q)
            row[f"top{q}%: rate"] = y[mm].mean()
            row[f"top{q}%: lift"] = y[mm].mean() / max(y[m].mean(), 1e-9)
            row[f"top{q}%: trade avg R"] = np.nanmean(value[mm & has])
        rows.append(row)
    B = pd.DataFrame(rows)
    learn = year <= 2022
    mdl = LGBMClassifier(**PARAMS, random_state=0).fit(X[learn], y[learn])
    SH = shap_summary(mdl, X[learn])
    top = list(SH.feature.head(10))
    v = np.where(has, value, 0.0)
    tree_txt, _ = distill_tree(X.loc[learn, top], y[learn], depth=3, value=v[learn])
    oos = per == "OOS 2019-22"
    EP = error_profile(X[oos].reset_index(drop=True), y[oos], p[oos], 0.10, top)
    md = [f"# {name}\n", doc.replace("\n", "  \n"), "## 1. Walk-forward: does the model find it?\n", B.round(3).to_markdown(index=False),
          "\n## 2. What the model learned (learning years 2016–2022)\n### Most important inputs\n", SH.round(4).to_markdown(index=False),
          "\n### Rate by input (model-free quintiles)\n"]
    for f in top[:5]:
        md += [f"**{f}**\n", dependence(X[learn], y[learn], f).round(3).to_markdown(), ""]
    md += ["### Distilled tree (depth 3), best leaf first (avg R = the statistics trade)\n", tree_txt,
           "\n### Error profile (OOS top-10% scores: hits vs misses, medians)\n", EP.round(3).to_markdown()]
    (config.REPORTS / f"model_{slug}.md").write_text("\n".join(md), encoding="utf-8")
    out = config.DATA / "models_to_rules"
    out.mkdir(exist_ok=True)
    df = pd.concat([X.reset_index(drop=True), pd.DataFrame({"y": y, "value": value, "p": p, "pct": pct, "period": per})], axis=1)
    if extra is not None:
        df = pd.concat([df, extra.reset_index(drop=True)], axis=1)
    df.to_parquet(out / f"{slug}.parquet")
    print("\n".join(md[2:4]))
    return B


# ---------------------------------------------------------------- shared data for the model scripts
def load(allow_lockbox: bool = False):
    """bars, levels, context arrays, calendar and sorted high-impact USD release times (UTC, ns)."""
    from types import SimpleNamespace

    from . import calendar as cal_mod
    from .data import load_bars
    from .features import context_arrays
    from .levels import build_levels
    cal = cal_mod.load_all() if allow_lockbox else cal_mod.load()
    bars = load_bars("XAUUSD", allow_lockbox=allow_lockbox)
    lv = build_levels(bars, 25.0)
    arr = context_arrays(bars, lv)
    ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").dt.tz_localize(None)
    news = np.sort(ev.unique().astype("datetime64[ns]"))
    return SimpleNamespace(bars=bars, lv=lv, arr=arr, cal=cal, news=news, idx=bars.index, year=bars.index.year.to_numpy())


def ny_time_utc(days, hour: int, minute: int = 0) -> pd.DatetimeIndex:
    """UTC timestamp of hh:mm New York on each trading day (day = NY date the session ends)."""
    return (pd.DatetimeIndex(days) + pd.Timedelta(hours=hour, minutes=minute)).tz_localize("America/New_York").tz_convert("UTC")


def news_window(news: np.ndarray, t0: pd.DatetimeIndex, t1: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """(count of releases in [t0, t1), minutes from t0 to the first release at/after t0 capped at 1440)."""
    a = t0.tz_localize(None).to_numpy("datetime64[ns]")
    b = t1.tz_localize(None).to_numpy("datetime64[ns]")
    j = np.searchsorted(news, a)
    n = np.searchsorted(news, b) - j
    mt = np.clip((news[np.clip(j, 0, len(news) - 1)] - a) / np.timedelta64(1, "m"), 0, 1440)
    mt = np.where(j < len(news), mt, 1440)
    return n, mt


def first_fill(sim: pd.DataFrame, n: int) -> np.ndarray:
    """OCO: the leg that filled first per key k (ties → worse R). Returns net R per k (NaN = nothing filled)."""
    s = sim[sim.filled].sort_values(["k", "entry_idx", "r"]).drop_duplicates("k")
    out = np.full(n, np.nan)
    out[s.k.to_numpy()] = s.r.to_numpy()
    return out
