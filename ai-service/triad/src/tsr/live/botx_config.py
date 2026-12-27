"""BOTX monthly re-tuning (procedure validated in reports/botx_adaptive.md, 2026-11-27).

On the first run of each month: run the 18 configs (target {0.4, 0.6, 1.0} × stop, E2 lot {1, 2}, 60-min threshold {0.2, 0.3, 0.5}
× H1 ATR) as one-setup-at-a-time books over the previous 6 COMPLETE months (STANDARD costs), pick the best average R per setup
among configs with ≥ 4 setups/day, and switch BOTX ON only if that average is > 0. Writes data/live/botx_config.json.
Data: the last ~7 months of FxPro GOLD M1 from the MT5 terminal (read-only); falls back to the local files.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..costs import CostModel
from ..levels import build_levels, day_end_utc, htf_atr

PATH = config.DATA / "live" / "botx_config.json"
DEFAULT = {"month": None, "target": 1.0, "e2": 2.0, "thr": 0.3, "avg6": None, "on": True, "source": "default"}
STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
GRID = [(t, e, h) for t in (0.4, 0.6, 1.0) for e in (1.0, 2.0) for h in (0.2, 0.3, 0.5)]


def load() -> dict:
    if PATH.exists():
        return {**DEFAULT, **json.loads(PATH.read_text(encoding="utf-8"))}
    return dict(DEFAULT)


def _bars(month: pd.Period) -> pd.DataFrame:
    start = (month - 7).start_time.strftime("%Y-%m-%d")
    end = (month.start_time + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        from .. import mt5feed
        m = mt5feed.connect()
        try:
            df = mt5feed.fetch_m1(m, "GOLD", start, end)
        finally:
            m.shutdown()
        if len(df) > 50_000:
            return df[~df.index.duplicated()].sort_index()
    except Exception:  # noqa: BLE001  (no terminal → local files)
        pass
    from ..data import load_bars
    b1 = load_bars("XAUUSD", start=start, allow_lockbox=True)
    extra = config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet"
    if extra.exists():
        b2 = pd.read_parquet(extra)
        b1 = pd.concat([b1, b2[b2.index > b1.index[-1]][b1.columns.intersection(b2.columns)]])
    return b1[~b1.index.duplicated()].sort_index()


def select(month: pd.Period | None = None) -> dict:
    sys.path.insert(0, str(config.ROOT / "scripts"))
    from bot_sim import cands_thr                             # the research simulator (scripts/bot_sim.py)
    month = month or pd.Timestamp.now(tz="UTC").tz_convert(None).to_period("M")
    bars = _bars(month)
    lo, hi = (month - 6).start_time.tz_localize("UTC"), month.start_time.tz_localize("UTC")
    idx = bars.index
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    mins = lv["mins"].to_numpy()
    end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
    ok = (mins >= 30) & (mins < 22 * 60 - 10) & (idx >= lo) & (idx < hi)
    arr = (bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy(), STD.effective_spread(bars["spread"]))
    days = len(pd.bdate_range(lo.tz_convert(None), hi.tz_convert(None) - pd.Timedelta(days=1)))
    rows = []
    for t, e, h in GRID:
        C = cands_thr(*arr, A, end_i, ok, STD.slip_market, t, e, h)
        take, busy = [], -1
        for i, r, j in C:
            if i > busy:
                take.append(r)
                busy = j
        r = np.array(take)
        rows.append({"target": t, "e2": e, "thr": h, "n": len(r), "per_day": len(r) / max(days, 1),
                     "avg": float(r.mean()) if len(r) else float("nan")})
    T = pd.DataFrame(rows)
    elig = T[T.per_day >= 4]
    best = (elig if len(elig) else T).sort_values("avg", ascending=False).iloc[0]
    cfg = {"month": str(month), "target": float(best.target), "e2": float(best.e2), "thr": float(best.thr),
           "avg6": float(best.avg), "on": bool(best.avg > 0), "source": f"{str(month - 6)}..{str(month - 1)}",
           "table": T.round(4).to_dict(orient="records")}
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return cfg


def ensure_current() -> tuple[dict, bool]:
    """Re-select if the saved config is not for the current month. Returns (config, changed)."""
    cfg = load()
    now = str(pd.Timestamp.now(tz="UTC").tz_convert(None).to_period("M"))
    if cfg.get("month") == now:
        return cfg, False
    return select(), True


if __name__ == "__main__":
    c = select(pd.Period(sys.argv[1], "M") if len(sys.argv) > 1 else None)
    print({k: v for k, v in c.items() if k != "table"})
    print(pd.DataFrame(c["table"]).sort_values("avg", ascending=False).head(6).to_string(index=False))
