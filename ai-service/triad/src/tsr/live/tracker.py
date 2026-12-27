"""Virtual position tracking for the live service (signals only — nothing is sent to the broker).

Fill and exit rules follow the backtest simulator (tsr/backtest.py):
- a signal formed at the close of bar k fills at the OPEN of bar k+1 (buys at ask = bid + spread);
- forced exits (news / 16:55 NY / 48 h) close at the open of the first bar at or after the exit time;
- inside a bar, if both stop and target are touched, the STOP is assumed first; on the fill bar only the stop counts;
- longs exit on the bid, shorts on the ask. Results in R are before commission (shown separately in messages).
State is saved to data/live/state.json; closed trades are appended to data/live/trades_<BOOK>.csv.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from .engine import Signal

LIVE_DIR = config.DATA / "live"
MAX_OPEN = {"V12": 3, "COMPRESS": 3, "REV2": 99, "ADD": 99, "BOTX": 1}
ADD_PAUSE_MIN, ADD_DEPTH_ATR, ADD_STOP_ATR, ADD_MAX = 30, 1.0, 1.5, 2   # docs/SYSTEM_SPEC.md (ADD observation)
BOTX_TARGET = 1.0                      # reports/bot_mgmt.md (target 1 × stop, E2 ×2)
COMPRESS_KILL_DD = -16.0


@dataclass
class Position:
    pid: int
    book: str
    side: int
    signal_ts: str
    sl_dist: float
    tp_dist: float | None
    weight: float
    force_exit: str
    info: dict
    ref_price: float
    entry: float | None = None
    entry_ts: str | None = None
    sl: float | None = None
    tp: float | None = None
    exit: float | None = None
    exit_ts: str | None = None
    reason: str | None = None
    r: float | None = None
    extra: dict = field(default_factory=dict)


class Tracker:
    def __init__(self, state_dir: Path = LIVE_DIR, fresh: bool = False):
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "state.json"
        self.open: list[Position] = []
        self.next_id = 1
        self.compress_suspended = False
        self.last_bar = None
        if self.path.exists() and not fresh:
            s = json.loads(self.path.read_text(encoding="utf-8"))
            self.open = [Position(**p) for p in s["open"]]
            self.next_id = s["next_id"]
            self.compress_suspended = s.get("compress_suspended", False)
            self.last_bar = s.get("last_bar")

    # ------------------------------------------------------------------ persistence
    def save(self):
        s = {"open": [asdict(p) for p in self.open], "next_id": self.next_id,
             "compress_suspended": self.compress_suspended, "last_bar": self.last_bar}
        self.path.write_text(json.dumps(s, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    def _log(self, p: Position):
        f = self.dir / f"trades_{p.book}.csv"
        row = pd.DataFrame([{k: v for k, v in asdict(p).items() if k not in ("info", "extra")} |
                            {"info": json.dumps(p.info, ensure_ascii=False, default=str)}])
        row.to_csv(f, mode="a", header=not f.exists(), index=False, encoding="utf-8")

    def history(self, book: str) -> pd.DataFrame:
        f = self.dir / f"trades_{book}.csv"
        return pd.read_csv(f) if f.exists() else pd.DataFrame(columns=["r", "weight"])

    # ------------------------------------------------------------------ signals
    def accept(self, sig: Signal) -> tuple[Position | None, str | None]:
        """Register a signal as a pending virtual position. Returns (position, skip_reason)."""
        book_open = [p for p in self.open if p.book == sig.book]
        if sig.book == "COMPRESS" and self.compress_suspended:
            return None, "COMPRESS موقوفة (قاعدة الإيقاف)"
        if len(book_open) >= MAX_OPEN[sig.book]:
            return None, f"في {MAX_OPEN[sig.book]} صفقات مفتوحة بهالدفتر"
        if sig.book == "REV2" and any(p.book == "V12" and p.side != sig.side for p in self.open):
            return None, "عكس صفقة v1.2 مفتوحة"
        p = Position(pid=self.next_id, book=sig.book, side=sig.side, signal_ts=str(sig.ts), sl_dist=float(sig.sl_dist),
                     tp_dist=None if sig.tp_dist is None else float(sig.tp_dist), weight=float(sig.weight),
                     force_exit=str(sig.force_exit), info=sig.info, ref_price=float(sig.ref_price))
        self.next_id += 1
        self.open.append(p)
        return p, None

    # ------------------------------------------------------------------ bars
    def on_bar(self, ts: pd.Timestamp, o: float, h: float, l: float, c: float, spread: float) -> list[Position]:
        """Process one closed bar (bid OHLC). Returns positions filled ('filled' in extra) or closed on this bar."""
        events = []
        still = []
        for p in self.open:
            just_filled = False
            if p.entry is None:
                if pd.Timestamp(p.signal_ts) > ts:          # signal is newer than this bar
                    still.append(p)
                    continue
                p.entry = o + (spread if p.side > 0 else 0.0)
                p.entry_ts = str(ts)
                if p.book == "BOTX":                                 # stop from the 45-min extreme, clipped to 0.3–1.5 H1 ATR
                    a_ = p.info["atr_h1"]
                    d = min(max(p.side * (p.entry - p.info["stop_raw"]), 0.3 * a_), 1.5 * a_)
                    p.sl_dist, p.tp_dist = float(d), float(p.info.get("target", BOTX_TARGET) * d)
                    p.extra["e2p"] = float(p.entry - p.side * 0.15 * d)
                p.sl = p.entry - p.side * p.sl_dist
                p.tp = None if p.tp_dist is None else p.entry + p.side * p.tp_dist
                p.extra["filled"] = True
                if p.book == "V12":                                  # ADD observation: start tracking the best price
                    p.extra["add"] = {"best": h if p.side > 0 else l, "t_best": str(ts), "worst": l if p.side > 0 else h, "n": 0}
                just_filled = True
                events.append(p)
            fe = pd.Timestamp(p.force_exit)
            closed = False
            if p.book == "BOTX" and not just_filled and p.extra.get("e2") is None and ts < fe:   # E2: limit 15% deeper, 2× lot
                e2p = p.extra["e2p"]
                if (p.side > 0 and l + spread <= e2p) or (p.side < 0 and h >= e2p):
                    p.extra["e2"] = float(min(e2p, o + spread) if p.side > 0 else max(e2p, o))
            if not just_filled and ts >= fe:
                px = o if p.side > 0 else o + spread
                closed = self._close(p, px, ts, "time")
            if not closed:
                adverse = l if p.side > 0 else h + spread
                fav = h if p.side > 0 else l + spread
                if p.side * (adverse - p.sl) <= 0:
                    closed = self._close(p, p.sl, ts, "sl")
                elif p.tp is not None and not just_filled and p.side * (fav - p.tp) >= 0:
                    closed = self._close(p, p.tp, ts, "tp")
            if closed:
                events.append(p)
            else:
                still.append(p)
        self.open = still
        self.last_bar = str(ts)
        return events

    def scan_adds(self, ts: pd.Timestamp, h: float, l: float, c: float, atr_h1: float) -> list[dict]:
        """ADD observation (reports/v12_adds_deep_2026.md): inside each OPEN v1.2 position (not on its fill bar), after a pause of
        ≥ 30 min without a new best AND a pullback > 1 × H1 ATR from that best, the first close beyond the best → one add
        (≤ 2 per parent). Call after on_bar() for the same bar. Returns add requests (side, parent id, depth in ATR)."""
        out = []
        for p in self.open:
            st = p.extra.get("add")
            if p.book != "V12" or p.entry is None or st is None or str(ts) == p.entry_ts:
                continue
            s = p.side
            paused = (ts - pd.Timestamp(st["t_best"])) >= pd.Timedelta(minutes=ADD_PAUSE_MIN)
            if st["n"] < ADD_MAX and paused and s * (c - st["best"]) > 0:
                depth = s * (st["best"] - st["worst"]) / atr_h1 if atr_h1 and atr_h1 == atr_h1 else 0.0
                if depth > ADD_DEPTH_ATR:
                    out.append({"side": s, "parent": p.pid, "depth": float(depth)})
                st["n"] += 1                                   # research counts every resumption, taken or filtered
            if s * (h if s > 0 else l) > s * st["best"]:
                st["best"], st["t_best"], st["worst"] = (h if s > 0 else l), str(ts), (l if s > 0 else h)
            elif s * (l if s > 0 else h) < s * st["worst"]:
                st["worst"] = l if s > 0 else h
        return out

    def _close(self, p: Position, px: float, ts, reason: str) -> bool:
        p.exit, p.exit_ts, p.reason = float(px), str(ts), reason
        p.r = float(p.side * (p.exit - p.entry) / p.sl_dist)
        if p.book == "BOTX" and p.extra.get("e2") is not None:          # setup R over the total risk of E1 + 2× E2
            e2 = p.extra["e2"]
            k2 = float(p.info.get("e2m", 2.0))
            pnl = p.side * (p.exit - p.entry) + k2 * p.side * (p.exit - e2)
            p.r = float(pnl / (p.sl_dist + k2 * p.side * (e2 - p.sl)))
        p.extra["closed"] = True
        self._log(p)
        return True

    # ------------------------------------------------------------------ BOTX on / off switch
    def botx_status(self) -> tuple[bool, float]:
        """Monthly re-tuning (tsr/live/botx_config.py): ON if the chosen config's 6-month avg R > 0. Fallback (no config file):
        the last 3 complete months of the seed + live paper trades."""
        from .botx_config import PATH, load
        if PATH.exists():
            cfg = load()
            return bool(cfg["on"]), float(cfg["avg6"] or 0.0)
        seed = pd.read_csv(LIVE_DIR / "botx_seed_monthly.csv") if (LIVE_DIR / "botx_seed_monthly.csv").exists() else             pd.DataFrame(columns=["month", "n", "sum_R"])
        h = self.history("BOTX")
        if len(h):
            m = pd.to_datetime(h.exit_ts, utc=True).dt.tz_convert(None).dt.to_period("M").astype(str)
            live = h.assign(month=m).groupby("month").r.agg(["size", "sum"]).reset_index().rename(columns={"size": "n", "sum": "sum_R"})
            seed = pd.concat([seed[~seed.month.isin(live.month)], live]).sort_values("month")
        now = pd.Timestamp.now(tz="UTC").tz_convert(None).to_period("M")
        done = seed[seed.month < str(now)].tail(3)
        avg = float(done.sum_R.sum() / max(done.n.sum(), 1)) if len(done) else 0.0
        return avg > 0, avg

    # ------------------------------------------------------------------ COMPRESS kill / keep rule
    def compress_check(self) -> str | None:
        h = self.history("COMPRESS")
        if h.empty:
            return None
        r = h.r.to_numpy(dtype=float)
        eq = np.cumsum(r)
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        n = len(r)
        if dd <= COMPRESS_KILL_DD and not self.compress_suspended:
            self.compress_suspended = True
            return f"⛔ COMPRESS (تجريبي): التراجع وصل {dd:.1f}R ← توقّفت الطبقة حسب قاعدة الإيقاف."
        if n in (50, 100):
            avg = r.mean()
            if n == 50 and avg < -0.10:
                self.compress_suspended = True
                return f"⛔ COMPRESS: مراجعة 50 صفقة، المتوسط {avg:+.2f}R < −0.10 ← توقّفت الطبقة."
            return f"📋 COMPRESS: وصلنا {n} صفقة — المتوسط {avg:+.2f}R، التراجع {dd:.1f}R. " + \
                ("وقت القرار النهائي (ترقية أو إزالة)." if n == 100 else "مستمرة.")
        return None
