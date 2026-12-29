"""Read-only MetaTrader 5 market & trade-lifecycle watcher + Mock reader for offline testing.

IMPORTANT: This module NEVER calls ``order_send`` or modifies MT5 state. All trade execution
belongs exclusively to the compiled MQL5 EAs (``GOLD_APEX_v5_06_LIVE_EA.ex5``, etc.).
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from app.apex_core.config import PILLAR_BY_MAGIC, SYMBOL_SPECS, canonical_symbol
from app.apex_core.features import (
    CrossAssetSnapshot,
    CrossDailyStats,
    M1Bar,
    build_cross_snapshot_from_prices,
    compute_asset_daily_stats,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LivePosition:
    ticket: int
    symbol: str
    magic: int
    pillar: str
    direction: str  # "buy" | "sell"
    volume: float
    entry_price: float
    current_price: float
    sl: float
    tp: float
    profit: float
    open_utc_s: int
    comment: str = ""


@dataclass(frozen=True)
class ClosedDeal:
    deal_ticket: int
    position_id: int
    symbol: str
    magic: int
    pillar: str
    direction: str
    volume: float
    price: float
    profit: float
    commission: float
    swap: float
    utc_s: int
    reason: str


@dataclass
class TrackedPositionState:
    ticket: int
    symbol: str
    magic: int
    pillar: str
    direction: str
    init_volume: float
    last_volume: float
    entry_price: float
    init_sl: float
    last_sl: float
    init_sl_dist: float
    partial_emitted: bool = False
    be_emitted: bool = False


class Mt5ReaderProtocol(Protocol):
    def connect(self) -> bool: ...
    def shutdown(self) -> None: ...
    def fetch_closed_m1(self, canonical_sym: str, count: int) -> list[M1Bar]: ...
    def fetch_closed_d1(
        self, canonical_sym: str, count: int
    ) -> list[tuple[float, float, float, float]]: ...
    def fetch_cross_snapshot(self, gold_m1: list[M1Bar]) -> CrossAssetSnapshot: ...
    def fetch_quote(self, canonical_sym: str) -> tuple[float, float, float]: ...
    def fetch_open_positions(self) -> list[LivePosition]: ...
    def fetch_recent_out_deals(self, since_utc_s: int) -> list[ClosedDeal]: ...


class PositionLifecycleWatcher:
    """Diffs MT5 open positions & closed deals to emit clean open-trade lifecycle events:

    - ``trade_opened`` (including ``be_pyramid_added`` when same pillar already has an open trade)
    - ``trade_updated`` with ``update_kind='tp1_partial_closed'`` (volume dropped + SL moved to BE)
    - ``trade_updated`` with ``update_kind='sl_trailed'`` (SL improved ``>= 0.40R``)
    - ``trade_closed`` (full exit with realized net PnL and realized R)
    """

    def __init__(self, trail_step_r: float = 0.40) -> None:
        self.trail_step_r = trail_step_r
        self.tracked: dict[int, TrackedPositionState] = {}
        self.seen_deals: set[int] = set()

    def poll(
        self,
        open_positions: list[LivePosition],
        recent_out_deals: list[ClosedDeal],
        now_utc_s: int,
    ) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        live_by_ticket = {p.ticket: p for p in open_positions}
        open_count_by_pillar: dict[str, int] = {}
        for p in open_positions:
            open_count_by_pillar[p.pillar] = open_count_by_pillar.get(p.pillar, 0) + 1

        # 1) New & updated open positions
        for tk, pos in live_by_ticket.items():
            prev = self.tracked.get(tk)
            if prev is None:
                sl_dist = (
                    abs(pos.entry_price - pos.sl)
                    if pos.sl > 0
                    else max(pos.entry_price * 0.008, 1.0)
                )
                st = TrackedPositionState(
                    ticket=tk,
                    symbol=pos.symbol,
                    magic=pos.magic,
                    pillar=pos.pillar,
                    direction=pos.direction,
                    init_volume=pos.volume,
                    last_volume=pos.volume,
                    entry_price=pos.entry_price,
                    init_sl=pos.sl,
                    last_sl=pos.sl,
                    init_sl_dist=sl_dist,
                )
                self.tracked[tk] = st
                is_pyramid = open_count_by_pillar.get(pos.pillar, 0) > 1
                events.append(
                    {
                        "event_type": "trade_updated" if is_pyramid else "trade_opened",
                        "symbol": pos.symbol,
                        "pillar": pos.pillar,
                        "setup_id": f"mt5_{tk}",
                        "ts_utc": pos.open_utc_s or now_utc_s,
                        "data": {
                            "ticket": tk,
                            "magic": pos.magic,
                            "direction": pos.direction,
                            "volume": pos.volume,
                            "entry_price": pos.entry_price,
                            "sl": pos.sl,
                            "tp": pos.tp,
                            "sl_dist": round(sl_dist, 2),
                            "update_kind": "be_pyramid_added" if is_pyramid else "opened",
                            "comment": pos.comment,
                        },
                    }
                )
                continue

            # Check partial close (volume reduction) + breakeven
            vol_dropped = pos.volume < prev.last_volume - 1e-6
            sl_at_be = (pos.direction == "buy" and pos.sl >= prev.entry_price - 0.01) or (
                pos.direction == "sell" and 0.0 < pos.sl <= prev.entry_price + 0.01
            )
            if vol_dropped and not prev.partial_emitted:
                prev.partial_emitted = True
                prev.be_emitted = sl_at_be or prev.be_emitted
                closed_pct = round(
                    ((prev.init_volume - pos.volume) / max(prev.init_volume, 1e-6)) * 100.0, 1
                )
                prev.last_volume = pos.volume
                prev.last_sl = pos.sl
                events.append(
                    {
                        "event_type": "trade_updated",
                        "symbol": pos.symbol,
                        "pillar": pos.pillar,
                        "setup_id": f"mt5_{tk}",
                        "ts_utc": now_utc_s,
                        "data": {
                            "ticket": tk,
                            "update_kind": "tp1_partial_closed",
                            "closed_pct": closed_pct,
                            "remaining_volume": pos.volume,
                            "new_sl": pos.sl,
                            "be_protected": sl_at_be,
                            "current_price": pos.current_price,
                        },
                    }
                )
                continue

            # Check significant trailing stop improvement (>= 0.40R to prevent alert spam)
            if pos.sl > 0.0 and prev.last_sl > 0.0 and prev.init_sl_dist > 1e-6:
                gain = (
                    (pos.sl - prev.last_sl) if pos.direction == "buy" else (prev.last_sl - pos.sl)
                )
                gain_r = gain / prev.init_sl_dist
                if gain_r >= self.trail_step_r:
                    prev.last_sl = pos.sl
                    locked_r = (
                        (pos.sl - prev.entry_price)
                        if pos.direction == "buy"
                        else (prev.entry_price - pos.sl)
                    ) / prev.init_sl_dist
                    events.append(
                        {
                            "event_type": "trade_updated",
                            "symbol": pos.symbol,
                            "pillar": pos.pillar,
                            "setup_id": f"mt5_{tk}",
                            "ts_utc": now_utc_s,
                            "data": {
                                "ticket": tk,
                                "update_kind": "sl_trailed",
                                "new_sl": pos.sl,
                                "trail_step_r": round(gain_r, 2),
                                "locked_r": round(locked_r, 2),
                                "current_price": pos.current_price,
                            },
                        }
                    )
            prev.last_volume = pos.volume

        # 2) Closed positions (position disappeared from live_by_ticket)
        deals_by_pos: dict[int, list[ClosedDeal]] = {}
        for d in recent_out_deals:
            if d.deal_ticket not in self.seen_deals:
                deals_by_pos.setdefault(d.position_id, []).append(d)

        for tk in list(self.tracked.keys()):
            if tk in live_by_ticket:
                continue
            prev = self.tracked.pop(tk)
            pos_deals = deals_by_pos.get(tk, [])
            for d in pos_deals:
                self.seen_deals.add(d.deal_ticket)
            net_pnl = sum(d.profit + d.commission + d.swap for d in pos_deals)
            exit_px = pos_deals[-1].price if pos_deals else prev.entry_price
            reason = pos_deals[-1].reason if pos_deals else "closed"
            sign = 1.0 if prev.direction == "buy" else -1.0
            realized_r = (
                ((exit_px - prev.entry_price) * sign) / prev.init_sl_dist
                if prev.init_sl_dist > 1e-6
                else 0.0
            )
            events.append(
                {
                    "event_type": "trade_closed",
                    "symbol": prev.symbol,
                    "pillar": prev.pillar,
                    "setup_id": f"mt5_{tk}",
                    "ts_utc": pos_deals[-1].utc_s if pos_deals else now_utc_s,
                    "data": {
                        "ticket": tk,
                        "magic": prev.magic,
                        "direction": prev.direction,
                        "entry_price": prev.entry_price,
                        "exit_price": exit_px,
                        "sl_dist": round(prev.init_sl_dist, 2),
                        "realized_r": round(realized_r, 3),
                        "net_pnl_usd": round(net_pnl, 2),
                        "exit_reason": reason,
                    },
                }
            )

        return events


class LiveMt5Reader:
    """Read-only MetaTrader5 Python package reader for Windows VPS production."""

    _CROSS_ALIASES = {
        "XAGUSD": ("SILVER", "XAGUSD"),
        "EURUSD": ("EURUSD",),
        "USDJPY": ("USDJPY",),
        "USDCAD": ("USDCAD",),
        "USDCHF": ("USDCHF",),
        "AUDUSD": ("AUDUSD",),
        "GBPUSD": ("GBPUSD",),
    }

    def __init__(self, terminal_path: str | None = None) -> None:
        self.terminal_path = terminal_path
        self._mt5: Any = None
        self._sym_map: dict[str, str] = {}
        self._daily_cache_day: int = -1
        self._daily_stats: dict[str, CrossDailyStats] = {}

    def connect(self) -> bool:
        import MetaTrader5 as mt5  # type: ignore[import-not-found]

        self._mt5 = mt5
        ok = mt5.initialize(path=self.terminal_path) if self.terminal_path else mt5.initialize()
        if not ok:
            logger.error("MT5 initialize failed: %s", mt5.last_error())
            return False
        for canon, spec in SYMBOL_SPECS.items():
            self._resolve(canon, spec.mt5_aliases)
        for canon, aliases in self._CROSS_ALIASES.items():
            self._resolve(canon, aliases)
        return "XAUUSD" in self._sym_map

    def shutdown(self) -> None:
        if self._mt5 is not None:
            self._mt5.shutdown()

    def _resolve(self, canon: str, aliases: tuple[str, ...]) -> str | None:
        mt5 = self._mt5
        for cand in aliases:
            if mt5.symbol_select(cand, True):
                self._sym_map[canon] = cand
                return cand
        return None

    def _broker_sym(self, canon: str) -> str:
        c = canonical_symbol(canon)
        return self._sym_map.get(c, c)

    def fetch_closed_m1(self, canonical_sym: str, count: int = 300) -> list[M1Bar]:
        mt5 = self._mt5
        sym = self._broker_sym(canonical_sym)
        rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M1, 1, count)
        if rates is None or len(rates) == 0:
            return []
        return [
            M1Bar(
                utc_s=int(r["time"]),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                tick_volume=float(r["tick_volume"]),
                spread_pts=float(r["spread"]),
            )
            for r in rates
        ]

    def fetch_closed_d1(
        self, canonical_sym: str, count: int = 120
    ) -> list[tuple[float, float, float, float]]:
        mt5 = self._mt5
        sym = self._broker_sym(canonical_sym)
        rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_D1, 1, count)
        if rates is None or len(rates) == 0:
            return []
        return [
            (float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])) for r in rates
        ]

    def _refresh_cross_daily(self, today_key: int) -> None:
        if self._daily_cache_day == today_key and self._daily_stats:
            return
        stats: dict[str, CrossDailyStats] = {}
        for sym in ("XAUUSD", "XAGUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF", "AUDUSD", "GBPUSD"):
            d1 = self.fetch_closed_d1(sym, 120)
            st = compute_asset_daily_stats([(x[1], x[2], x[3]) for x in d1])
            if st is not None:
                stats[sym] = st
        self._daily_stats = stats
        self._daily_cache_day = today_key

    def fetch_cross_snapshot(self, gold_m1: list[M1Bar]) -> CrossAssetSnapshot:
        if len(gold_m1) < 61:
            return CrossAssetSnapshot()
        dt = datetime.fromtimestamp(gold_m1[-1].utc_s, tz=UTC)
        self._refresh_cross_daily(dt.year * 10000 + dt.month * 100 + dt.day)
        m1_px: dict[str, tuple[float, float, float]] = {}
        for sym in ("XAGUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF", "AUDUSD", "GBPUSD"):
            bars = self.fetch_closed_m1(sym, 65)
            if len(bars) >= 61:
                m1_px[sym] = (bars[-1].close, bars[-16].close, bars[-61].close)
        return build_cross_snapshot_from_prices(
            gold_px=(gold_m1[-1].close, gold_m1[-16].close, gold_m1[-61].close),
            daily_stats=self._daily_stats,
            m1_prices=m1_px,
        )

    def fetch_quote(self, canonical_sym: str) -> tuple[float, float, float]:
        mt5 = self._mt5
        sym = self._broker_sym(canonical_sym)
        tick = mt5.symbol_info_tick(sym)
        spec = SYMBOL_SPECS.get(canonical_symbol(canonical_sym), SYMBOL_SPECS["XAUUSD"])
        if tick is None:
            return 0.0, 0.0, 0.0
        sp_pts = (float(tick.ask) - float(tick.bid)) / spec.point if spec.point > 0 else 0.0
        return float(tick.bid), float(tick.ask), round(sp_pts, 1)

    def fetch_open_positions(self) -> list[LivePosition]:
        mt5 = self._mt5
        raw = mt5.positions_get() or []
        out: list[LivePosition] = []
        for p in raw:
            spec = PILLAR_BY_MAGIC.get(int(p.magic))
            if spec is None:
                continue
            out.append(
                LivePosition(
                    ticket=int(p.ticket),
                    symbol=canonical_symbol(str(p.symbol)),
                    magic=int(p.magic),
                    pillar=spec.pillar_id,
                    direction="buy" if int(p.type) == 0 else "sell",
                    volume=float(p.volume),
                    entry_price=float(p.price_open),
                    current_price=float(p.price_current),
                    sl=float(p.sl),
                    tp=float(p.tp),
                    profit=float(p.profit),
                    open_utc_s=int(p.time),
                    comment=str(p.comment or ""),
                )
            )
        return out

    def fetch_recent_out_deals(self, since_utc_s: int) -> list[ClosedDeal]:
        mt5 = self._mt5
        now = datetime.now(UTC)
        start = datetime.fromtimestamp(since_utc_s, tz=UTC)
        raw = mt5.history_deals_get(start, now) or []
        out: list[ClosedDeal] = []
        for d in raw:
            if int(d.entry) not in (1, 2, 3):  # OUT / INOUT / OUT_BY
                continue
            spec = PILLAR_BY_MAGIC.get(int(d.magic))
            if spec is None:
                continue
            reason_map = {3: "sl", 4: "tp", 5: "stop_out"}
            out.append(
                ClosedDeal(
                    deal_ticket=int(d.ticket),
                    position_id=int(d.position_id),
                    symbol=canonical_symbol(str(d.symbol)),
                    magic=int(d.magic),
                    pillar=spec.pillar_id,
                    direction="buy" if int(d.type) == 1 else "sell",
                    volume=float(d.volume),
                    price=float(d.price),
                    profit=float(d.profit),
                    commission=float(d.commission),
                    swap=float(d.swap),
                    utc_s=int(d.time),
                    reason=reason_map.get(int(d.reason), "ea_exit"),
                )
            )
        return out


class MockMt5Reader:
    """Deterministic synthetic MT5 reader for offline & CI end-to-end verification."""

    def __init__(self, base_price: float = 3600.0, start_utc_s: int = 1775044800) -> None:
        self.base_price = base_price
        self.start_utc_s = start_utc_s
        self._step_idx = 0
        self._bars: list[M1Bar] = []
        self._build_seed_bars()

    def _build_seed_bars(self) -> None:
        # 2,000 smooth synthetic M1 bars (~33 hours -> completes 24+ H1 bars & 8+ H4 bars)
        px = self.base_price - 25.0
        for i in range(2000):
            ts = self.start_utc_s + i * 60
            drift = 0.015 + 0.35 * math.sin(i / 40.0)
            o = px
            c = px + drift
            h = max(o, c) + 0.85
            low = min(o, c) - 0.75
            self._bars.append(
                M1Bar(
                    utc_s=ts,
                    open=o,
                    high=h,
                    low=low,
                    close=c,
                    tick_volume=120.0 + (i % 45),
                    spread_pts=22.0,
                )
            )
            px = c

    def connect(self) -> bool:
        return True

    def shutdown(self) -> None:
        return None

    def fetch_closed_m1(self, canonical_sym: str, count: int = 300) -> list[M1Bar]:
        return self._bars[-count:]

    def fetch_closed_d1(
        self, canonical_sym: str, count: int = 120
    ) -> list[tuple[float, float, float, float]]:
        out = []
        p = self.base_price - 120.0
        for i in range(max(count, 40)):
            o = p
            c = p + 3.0 + (i % 5) - 2.0
            out.append((o, max(o, c) + 24.0, min(o, c) - 21.0, c))
            p = c
        return out[-count:]

    def fetch_cross_snapshot(self, gold_m1: list[M1Bar]) -> CrossAssetSnapshot:
        return CrossAssetSnapshot(
            ok_core=True,
            gold_int_r1d=0.85,
            gold_int_r5d=1.20,
            iscore=0.725,
            gsr_r1d=0.30,
            xag15=0.22,
            xag60=0.45,
            usd60=-0.35,
            usd6_15=-0.18,
            aud60=0.20,
            gbp60=0.15,
            ejpy60=0.10,
            gjpy60=0.12,
            gsr60=0.18,
            rates60=-0.30,
            rates_br60=-0.66,
            safehaven60=0.15,
        )

    def fetch_quote(self, canonical_sym: str) -> tuple[float, float, float]:
        last = self._bars[-1].close
        return round(last, 2), round(last + 0.22, 2), 22.0

    def fetch_open_positions(self) -> list[LivePosition]:
        return []

    def fetch_recent_out_deals(self, since_utc_s: int) -> list[ClosedDeal]:
        return []
