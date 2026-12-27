"""Live signal engine: the same event / feature / model code as the research pipeline, run on a rolling bar buffer.

Books (docs/SYSTEM_SPEC*.md):
  V12       v1.2 — level breaks scored by the live model; top 5% → 1R, top 2% → 2R; stop 1.5 × H1 ATR, no TP;
            close 5 min before the next USD high-impact release or at 16:55 NY; ≤ 3 open; several breaks in the same
            bar give several positions (as in the validated book).
  COMPRESS  trial layer at 0.5R — NR7 / narrow week / ATR5÷ATR20 ≤ 0.75 breakout, first per day; stop 1 × H1 ATR,
            TP 1.5R, max 48 h, no news exit; ≤ 3 open.
  REV2      observation only — bottom 2% of model scores, the opposite trade, stop and target 1.5 × H1 ATR (1:1),
            same news / 16:55 exit; never traded.
`evaluate(bars, after)` returns signals formed at the close of bars with timestamp > `after`.
"""
from __future__ import annotations

import pickle
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .. import config
from ..daily import DECISION_MINS, build_daily
from ..engine.events import Ctx, compress
from ..features import context_arrays, event_features, next_news_utc
from ..levels import build_levels, day_end_utc
from ..pipeline import GROUP_CODE
from ..setups import level_events
from . import why as why_mod

MODEL_PATH = config.ROOT / "models" / "live_gold.pkl"


@dataclass
class Signal:
    book: str                 # V12 | COMPRESS | REV2
    ts: pd.Timestamp          # close of the signal bar = bar open + 1 min (UTC)
    bar_ts: pd.Timestamp      # signal bar (UTC, bar open time)
    side: int
    ref_price: float          # close of the signal bar
    sl_dist: float
    tp_dist: float | None
    weight: float             # risk multiplier in R units of that book
    force_exit: pd.Timestamp
    info: dict = field(default_factory=dict)
    why: dict | None = None   # SHAP explanation for the backend (tsr/live/why.py); never used for trading


class SignalEngine:
    def __init__(self, cal: pd.DataFrame, model_path=MODEL_PATH, round_step: float = 25.0):
        with open(model_path, "rb") as f:
            self.art = pickle.load(f)
        self.cal = cal
        self.round_step = round_step
        self.near: list = []      # after evaluate(): (decision time, candidate_scored data) per break minute without V12

    # ------------------------------------------------------------------ helpers
    def _news_exit(self, sig_close: pd.DatetimeIndex, day: np.ndarray) -> pd.DatetimeIndex:
        fe = day_end_utc(day)
        nxt = next_news_utc(self.cal, sig_close) - pd.Timedelta(minutes=5)
        return fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)

    # ------------------------------------------------------------------ main
    def evaluate(self, bars: pd.DataFrame, after: pd.Timestamp) -> tuple[list[Signal], dict | None]:
        lv = build_levels(bars, round_step=self.round_step)
        arr = context_arrays(bars, lv)
        idx = bars.index
        new_i0 = int(idx.searchsorted(after, side="right"))
        sigs: list[Signal] = []
        self.near = []

        # ---- v1.2 and REV2 (shared candidate breaks)
        ev = level_events(bars, lv)
        ev = ev[ev.kind.str.startswith("break")].sort_values("i").reset_index(drop=True)
        ev["breaks_before"] = ev.groupby("day").cumcount()
        ev = ev[ev.i >= new_i0].reset_index(drop=True)
        if len(ev):
            v = self.art["v12"]
            i = ev.i.to_numpy()
            side = np.where(ev.kind == "break_up", 1, -1)
            X = event_features(arr, i, side, ev.level.to_numpy(), ev.group.map(GROUP_CODE).to_numpy(),
                               ev.breaks_before.to_numpy())[v["features"]]
            p = v["model"].predict_proba(X)[:, 1]
            try:
                shap_c = why_mod.contributions(v["model"], X)
            except Exception:  # noqa: BLE001 — explanations are optional
                shap_c = None
            conf = v["calibration"].predict(p)
            cs = v.get("conf_size")             # confidence sizing — observation only (S-KELLY-CAP2)
            conf_w = (np.clip(np.clip(cs["iso_er"].predict(p), 0, None) / cs["norm"] * cs["scale"], cs["lo"], cs["hi"])
                      if cs else np.full(len(p), np.nan))
            atr = arr["atr_h1"][i]
            close_ts = idx[i] + pd.Timedelta(minutes=1)
            fe = self._news_exit(close_ts, lv["day"].to_numpy()[i])
            order = np.argsort(-p, kind="stable")
            rev_seen = set()              # REV2: one observation per (bar, side), as in its research test
            for k in order:
                if not np.isfinite(atr[k]):
                    continue
                base = dict(bar_ts=idx[i[k]], ts=close_ts[k], ref_price=float(arr["close"][i[k]]),
                            force_exit=fe[k])
                info = {"level": float(ev.level[k]), "level_name": ev.level_col[k], "group": ev.group[k],
                        "score": float(p[k]), "confidence": float(conf[k]), "conf_size": float(conf_w[k])}
                if p[k] >= v["thr5"] or p[k] <= v["thr_bottom2"]:
                    base["why"] = (why_mod.why_levels(v["model"], X, int(k), float(p[k]), v["thr5"], contrib=shap_c)
                                   if shap_c is not None else None)
                if p[k] >= v["thr5"]:
                    sigs.append(Signal("V12", side=int(side[k]), sl_dist=v["stop_atr"] * atr[k], tp_dist=None,
                                       weight=2.0 if p[k] >= v["thr2"] else 1.0, info=info, **base))
                elif p[k] <= v["thr_bottom2"] and (i[k], -int(side[k])) not in rev_seen:
                    rev_seen.add((i[k], -int(side[k])))
                    if base.get("why") and "error" not in base["why"]:
                        base["why"]["note"] = "REV2 trades AGAINST this break: the factors explain the break's low score"
                    sigs.append(Signal("REV2", side=-int(side[k]), sl_dist=1.5 * atr[k], tp_dist=1.5 * atr[k],
                                       weight=0.5, info=info, **base))
            if shap_c is not None:
                try:                      # near misses for the backend; never used for trading
                    for i_ in np.unique(i):
                        ks = np.flatnonzero(i == i_)
                        k = int(ks[np.argmax(p[ks])])
                        if p[k] >= v["thr5"] or not np.isfinite(atr[k]):
                            continue
                        w = why_mod.why_levels(v["model"], X, k, float(p[k]), v["thr5"], contrib=shap_c)
                        self.near.append((close_ts[k], why_mod.near_miss(
                            "LEVELS", int(side[k]), float(p[k]), v["thr5"], float(arr["close"][i_]), w,
                            {"level": float(ev.level[k]), "level_name": ev.level_col[k], "group": ev.group[k]})))
                except Exception:  # noqa: BLE001
                    self.near = []

        # ---- COMPRESS (first qualifying breakout of the trading day)
        ctx = Ctx(bars, self.cal, self.round_step)
        ce = compress(ctx)
        if len(ce):
            ce = ce.assign(day=ctx.day[ce.i.to_numpy()]).sort_values("i").drop_duplicates("day")
            ce = ce[ce.i >= new_i0]
            for r in ce.itertuples():
                a = ctx.atr_h1[r.i]
                if not np.isfinite(a):
                    continue
                ts_close = idx[r.i] + pd.Timedelta(minutes=1)
                sigs.append(Signal("COMPRESS", ts=ts_close, bar_ts=idx[r.i], side=int(r.side),
                                   ref_price=float(ctx.c[r.i]), sl_dist=1.0 * a, tp_dist=1.5 * a, weight=0.5,
                                   force_exit=ts_close + pd.Timedelta(hours=48),
                                   info={"setup": r.type, "level": float(r.ref)}))

        # ---- daily brief at the close of the 01:59 NY bar
        brief = None
        mins = lv["mins"].to_numpy()
        dec = np.flatnonzero((mins == DECISION_MINS) & (np.arange(len(idx)) >= new_i0))
        if len(dec):
            brief = self._brief(bars, lv, arr, int(dec[-1]))
        sigs.sort(key=lambda s: (s.bar_ts, {"V12": 0, "COMPRESS": 1, "REV2": 2}[s.book]))
        return sigs, brief

    def _brief(self, bars, lv, arr, i_dec: int) -> dict | None:
        vol = self.art["vol"]
        D = build_daily(bars, lv, arr, self.cal, require_exit=False)
        row = D[D.i == i_dec]
        if row.empty:
            return None
        Xv = row[vol["features"]].astype(float).fillna(vol["median"])
        pred = float(vol["ridge"].predict((Xv - vol["mean"]) / vol["std"])[0])
        b = int(np.searchsorted(vol["cuts"], pred))
        atr_d1 = float(row.atr_d1.iloc[0])
        day = pd.Timestamp(row.day.iloc[0])
        t_dec = bars.index[i_dec] + pd.Timedelta(minutes=1)
        t_end = day_end_utc(pd.DatetimeIndex([day]))[0]
        ev = self.cal[(self.cal.currency == "USD") & (self.cal.importance >= 3)]
        ets = ev.ts.dt.tz_convert("UTC")
        today = ev[(ets >= t_dec) & (ets <= t_end)].assign(ts_utc=ets)
        return {"day": day, "ts": t_dec, "bucket": b, "label": vol["labels"][b],
                "typical_range": vol["typical_range_atr"][b] * atr_d1, "atr_d1": atr_d1,
                "pred_range": float(np.exp(pred) * atr_d1),
                "events": [(r.ts_utc, r.event) for r in today.sort_values("ts_utc").itertuples()]}
