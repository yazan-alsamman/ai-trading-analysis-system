"""Read-only MetaTrader 5 market & trade-lifecycle watcher + Mock reader for offline testing.

IMPORTANT: This module NEVER calls ``order_send`` or modifies MT5 state. All trade execution
belongs exclusively to the compiled MQL5 EAs (``GOLD_APEX_v5_06_LIVE_EA.ex5``, etc.).
"""

from __future__ import annotations

import json
import logging
import math
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from app.apex_core.config import PILLAR_BY_MAGIC, SYMBOL_SPECS, canonical_symbol
from app.apex_core.features import (
    DEFAULT_MT5_SERVER_TZ,
    CrossAssetSnapshot,
    CrossDailyStats,
    M1Bar,
    build_cross_snapshot_from_prices,
    compute_asset_daily_stats,
    mt5_server_to_utc,
    utc_to_mt5_server,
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
    accum_net_pnl: float = 0.0
    accum_weighted_px_r: float = 0.0
    accum_closed_vol: float = 0.0
    accum_commission_swap: float = 0.0
    accum_deal_ids: list[int] = field(default_factory=list)


class Mt5ReaderProtocol(Protocol):
    def connect(self) -> bool: ...
    def shutdown(self) -> None: ...
    def fetch_closed_m1(self, canonical_sym: str, count: int) -> list[M1Bar]: ...
    def fetch_closed_h1(
        self, canonical_sym: str, count: int
    ) -> list[tuple[int, float, float, float]]: ...
    def fetch_closed_h4(
        self, canonical_sym: str, count: int
    ) -> list[tuple[int, float, float, float]]: ...
    def fetch_closed_d1(
        self, canonical_sym: str, count: int
    ) -> list[tuple[float, float, float, float]]: ...
    def fetch_cross_snapshot(self, gold_m1: list[M1Bar]) -> CrossAssetSnapshot: ...
    def fetch_quote(self, canonical_sym: str) -> tuple[float, float, float]: ...
    def fetch_open_positions(self) -> list[LivePosition]: ...
    def fetch_recent_out_deals(self, since_utc_s: int) -> list[ClosedDeal]: ...
    def fetch_position_out_deals(self, position_id: int) -> list[ClosedDeal]: ...


class PositionLifecycleWatcher:
    """Diffs MT5 open positions & closed deals to emit clean open-trade lifecycle events:

    - ``trade_opened`` (including ``be_pyramid_added`` when same pillar already has an open trade)
    - ``trade_updated`` with ``update_kind='tp1_partial_closed'`` (volume dropped + SL moved to BE)
    - ``trade_updated`` with ``update_kind='sl_trailed'`` (SL improved ``>= 0.40R``)
    - ``trade_closed`` (full volume-weighted exit R & net PnL across ALL partial + final OUT deals,
      including commission & swap, persisted atomically to disk across restarts)
    """

    def __init__(
        self,
        trail_step_r: float = 0.40,
        state_path: Path | None = None,
    ) -> None:
        self.trail_step_r = trail_step_r
        self.state_path = state_path
        self.tracked: dict[int, TrackedPositionState] = {}
        self.seen_deals: set[int] = set()
        if self.state_path is not None:
            self._load_state()

    def _load_state(self) -> None:
        if self.state_path is None or not self.state_path.exists():
            return
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            self.seen_deals = {int(x) for x in raw.get("seen_deals", [])}
            self.tracked = {}
            for k, v in (raw.get("tracked") or {}).items():
                self.tracked[int(k)] = TrackedPositionState(**v)
        except Exception:  # noqa: BLE001 - corrupt state should never crash live sidecar
            logger.exception(
                "Failed loading watcher state from %s; starting fresh", self.state_path
            )

    def _save_state(self) -> None:
        if self.state_path is None:
            return
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            # Keep seen_deals bounded to most recent 5,000 tickets
            recent_seen = sorted(self.seen_deals)[-5000:]
            payload = {
                "tracked": {str(k): asdict(v) for k, v in self.tracked.items()},
                "seen_deals": recent_seen,
            }
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.state_path)
        except Exception:  # noqa: BLE001
            logger.exception("Failed persisting watcher state to %s", self.state_path)

    def _accumulate_deal(self, st: TrackedPositionState, d: ClosedDeal) -> None:
        if d.deal_ticket in st.accum_deal_ids:
            return
        st.accum_deal_ids.append(d.deal_ticket)
        self.seen_deals.add(d.deal_ticket)
        sign = 1.0 if st.direction == "buy" else -1.0
        st.accum_net_pnl += float(d.profit + d.commission + d.swap)
        st.accum_commission_swap += float(d.commission + d.swap)
        st.accum_closed_vol += float(d.volume)
        if st.init_sl_dist > 1e-6:
            st.accum_weighted_px_r += float(d.volume) * (
                ((d.price - st.entry_price) * sign) / st.init_sl_dist
            )

    def _compute_realized_r(self, st: TrackedPositionState, last_exit_px: float) -> float:
        spec = SYMBOL_SPECS.get(st.symbol, SYMBOL_SPECS["XAUUSD"])
        init_risk_usd = st.init_volume * spec.contract_size * st.init_sl_dist
        # Prefer exact broker net PnL (profit + commission + swap) / initial $ risk whenever present
        if init_risk_usd > 1e-6 and (abs(st.accum_net_pnl) > 1e-6 or st.accum_deal_ids):
            has_money = abs(st.accum_net_pnl) > 1e-6 or abs(st.accum_commission_swap) > 1e-6
            if has_money:
                return st.accum_net_pnl / init_risk_usd
        # Fallback to exact volume-weighted price R across all partial + final exit legs
        if st.accum_closed_vol > 1e-6 and st.init_volume > 1e-6:
            denom_vol = max(st.init_volume, st.accum_closed_vol)
            return st.accum_weighted_px_r / denom_vol
        sign = 1.0 if st.direction == "buy" else -1.0
        return (
            ((last_exit_px - st.entry_price) * sign) / st.init_sl_dist
            if st.init_sl_dist > 1e-6
            else 0.0
        )

    def poll(
        self,
        open_positions: list[LivePosition],
        recent_out_deals: list[ClosedDeal],
        now_utc_s: int,
        *,
        position_deals_fetcher: Callable[[int], list[ClosedDeal]] | None = None,
    ) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        state_dirty = False
        live_by_ticket = {p.ticket: p for p in open_positions}
        open_count_by_pillar: dict[str, int] = {}
        for p in open_positions:
            open_count_by_pillar[p.pillar] = open_count_by_pillar.get(p.pillar, 0) + 1

        deals_by_pos: dict[int, list[ClosedDeal]] = {}
        for d in recent_out_deals:
            deals_by_pos.setdefault(d.position_id, []).append(d)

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
                state_dirty = True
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

            # Record any partial-close OUT deals while the position is still open
            for pd_deal in deals_by_pos.get(tk, []):
                if pd_deal.deal_ticket not in prev.accum_deal_ids:
                    self._accumulate_deal(prev, pd_deal)
                    state_dirty = True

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
                state_dirty = True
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
                    state_dirty = True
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
            if abs(prev.last_volume - pos.volume) > 1e-9:
                prev.last_volume = pos.volume
                state_dirty = True

        # 2) Closed positions (position disappeared from live_by_ticket)
        for tk in list(self.tracked.keys()):
            if tk in live_by_ticket:
                continue
            prev = self.tracked.pop(tk)
            state_dirty = True
            # Prefer complete per-position history lookup (catches earlier partial closes too!)
            pos_deals = list(deals_by_pos.get(tk, []))
            if position_deals_fetcher is not None:
                fetched = position_deals_fetcher(tk)
                if fetched:
                    known = {d.deal_ticket for d in pos_deals}
                    for fd in fetched:
                        if fd.deal_ticket not in known:
                            pos_deals.append(fd)
                            known.add(fd.deal_ticket)
            pos_deals.sort(key=lambda d: (d.utc_s, d.deal_ticket))
            for d in pos_deals:
                self._accumulate_deal(prev, d)

            net_pnl = prev.accum_net_pnl
            exit_px = pos_deals[-1].price if pos_deals else prev.entry_price
            reason = pos_deals[-1].reason if pos_deals else "closed"
            realized_r = self._compute_realized_r(prev, exit_px)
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
                        "out_deals_count": len(prev.accum_deal_ids),
                    },
                }
            )

        if state_dirty:
            self._save_state()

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

    def __init__(
        self,
        terminal_path: str | None = None,
        server_tz: str | None = None,
        mt5_module: Any | None = None,
    ) -> None:
        self.terminal_path = terminal_path
        self.server_tz = server_tz or os.environ.get("MT5_SERVER_TZ", DEFAULT_MT5_SERVER_TZ).strip()
        self._mt5: Any = mt5_module
        self._sym_map: dict[str, str] = {}
        self._daily_cache_day: int = -1
        self._daily_stats: dict[str, CrossDailyStats] = {}

    def connect(self) -> bool:
        if self._mt5 is None:
            import MetaTrader5 as mt5  # type: ignore[import-not-found]

            self._mt5 = mt5
        mt5 = self._mt5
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

    def _to_utc(self, srv_s: int) -> int:
        return mt5_server_to_utc(int(srv_s), self.server_tz)

    def _to_srv(self, utc_s: int) -> int:
        return utc_to_mt5_server(int(utc_s), self.server_tz)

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
                utc_s=self._to_utc(int(r["time"])),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                tick_volume=float(r["tick_volume"]),
                spread_pts=float(r["spread"]),
            )
            for r in rates
        ]

    def fetch_closed_h1(
        self, canonical_sym: str, count: int = 600
    ) -> list[tuple[int, float, float, float]]:
        mt5 = self._mt5
        sym = self._broker_sym(canonical_sym)
        rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_H1, 1, count)
        if rates is None or len(rates) == 0:
            return []
        return [
            (self._to_utc(int(r["time"])), float(r["high"]), float(r["low"]), float(r["close"]))
            for r in rates
        ]

    def fetch_closed_h4(
        self, canonical_sym: str, count: int = 360
    ) -> list[tuple[int, float, float, float]]:
        mt5 = self._mt5
        sym = self._broker_sym(canonical_sym)
        rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_H4, 1, count)
        if rates is None or len(rates) == 0:
            return []
        return [
            (self._to_utc(int(r["time"])), float(r["high"]), float(r["low"]), float(r["close"]))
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
                    open_utc_s=self._to_utc(int(p.time)),
                    comment=str(p.comment or ""),
                )
            )
        return out

    def _parse_out_deals(self, raw: Any) -> list[ClosedDeal]:
        out: list[ClosedDeal] = []
        for d in raw or []:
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
                    utc_s=self._to_utc(int(d.time)),
                    reason=reason_map.get(int(d.reason), "ea_exit"),
                )
            )
        return out

    def fetch_recent_out_deals(self, since_utc_s: int) -> list[ClosedDeal]:
        """Query MT5 history using broker server wall-clock range (handles EET/EEST +2/+3h!)."""
        mt5 = self._mt5
        now_utc_s = int(datetime.now(UTC).timestamp())
        # Pad +4h on upper bound so broker server clock ahead of UTC never misses fresh exits
        start_srv = datetime.fromtimestamp(self._to_srv(since_utc_s), tz=UTC)
        end_srv = datetime.fromtimestamp(self._to_srv(now_utc_s + 4 * 3600), tz=UTC)
        raw = mt5.history_deals_get(start_srv, end_srv) or []
        return self._parse_out_deals(raw)

    def fetch_position_out_deals(self, position_id: int) -> list[ClosedDeal]:
        """Fetch ALL exit deals for a specific MT5 position_id (catches earlier partials too!)."""
        mt5 = self._mt5
        raw = mt5.history_deals_get(position=int(position_id)) or []
        return self._parse_out_deals(raw)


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

    def fetch_closed_h1(
        self, canonical_sym: str, count: int = 600
    ) -> list[tuple[int, float, float, float]]:
        out: list[tuple[int, float, float, float]] = []
        start_ts = self.start_utc_s - count * 3600
        p = self.base_price - 50.0
        for i in range(count):
            c = p + 0.08 * math.sin(i / 6.0) + 0.04
            out.append((start_ts + i * 3600, max(p, c) + 4.0, min(p, c) - 3.5, c))
            p = c
        return out

    def fetch_closed_h4(
        self, canonical_sym: str, count: int = 360
    ) -> list[tuple[int, float, float, float]]:
        out: list[tuple[int, float, float, float]] = []
        start_ts = self.start_utc_s - count * 14400
        p = self.base_price - 90.0
        for i in range(count):
            c = p + 0.25 + 0.4 * math.sin(i / 8.0)
            out.append((start_ts + i * 14400, max(p, c) + 9.0, min(p, c) - 8.0, c))
            p = c
        return out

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

    def fetch_position_out_deals(self, position_id: int) -> list[ClosedDeal]:
        return []
