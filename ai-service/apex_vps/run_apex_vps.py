"""Main Windows VPS runner for ``apex-live-service`` (GOLD APEX v5.06 + Multi-Asset ready).

Responsibilities:
1. Bootstraps incremental state from MT5 D1 + closed M1 history (zero lookahead).
2. On every new closed M1 bar: runs active engines -> emits ``signal_detected`` with exact
   TreeSHAP + Multi-TP plans into the crash-safe JSONL Outbox.
3. Every 3 seconds: polls read-only MT5 positions & deals -> emits ``trade_opened``,
   ``trade_updated`` (``tp1_partial_closed``, ``sl_trailed``, ``be_pyramid_added``), and
   ``trade_closed``.
4. Every 5 minutes: publishes ``radar_snapshot`` (live context + Near-Misses + What-If grid).
5. Every 60 seconds: publishes ``heartbeat`` + flushes Outbox to ``POST /api/v1/apex/events``.
"""

from __future__ import annotations

import argparse
import logging
import os
import time
from pathlib import Path
from typing import Literal

from apex_vps.decision_tailer import EaDecisionTailer, build_signal_event_from_ea_decision
from apex_vps.mt5_reader import (
    LiveMt5Reader,
    MockMt5Reader,
    Mt5ReaderProtocol,
    PositionLifecycleWatcher,
)
from apex_vps.outbox import ApexBackendPusher, JsonlOutbox, make_event
from app.apex_core.config import active_symbols
from app.apex_core.features import utc_to_ny_clock
from app.apex_core.pillars import GoldApexV506Engine, build_active_engines
from app.apex_core.what_if import build_radar_snapshot

SignalSource = Literal["ea_decision_log", "mirror"]

logger = logging.getLogger("apex_vps")


class ApexVpsRunner:
    """Orchestrates read-only MT5 polling, APEX evaluation, Radar snapshots, and Outbox pushing."""

    def __init__(
        self,
        *,
        reader: Mt5ReaderProtocol,
        outbox: JsonlOutbox,
        pusher: ApexBackendPusher | None = None,
        symbols: list[str] | None = None,
        radar_interval_s: int = 300,
        heartbeat_interval_s: int = 60,
        decision_log_path: Path | None = None,
        signal_source: SignalSource | None = None,
    ) -> None:
        self.reader = reader
        self.outbox = outbox
        self.pusher = pusher
        self.symbols = symbols or active_symbols()
        self.engines = build_active_engines(self.symbols)
        watcher_state = outbox.path.with_name(f"{outbox.path.stem}_watcher_state.json")
        self.watcher = PositionLifecycleWatcher(state_path=watcher_state)
        self.radar_interval_s = radar_interval_s
        self.heartbeat_interval_s = heartbeat_interval_s

        # Phase-1 Single Source of Truth: when an EA decision JSONL log is configured (or
        # signal_source='ea_decision_log'), Python NEVER publishes signals directly; it ONLY
        # forwards verbatim ACCEPTED decisions emitted by TRIAD_v2_LIVE_EA.mq5!
        self.signal_source: SignalSource = signal_source or (
            "ea_decision_log" if decision_log_path is not None else "mirror"
        )
        tailer_state = outbox.path.with_name(f"{outbox.path.stem}_decision_tailer.json")
        self.decision_tailer: EaDecisionTailer | None = (
            EaDecisionTailer(decision_log_path, state_path=tailer_state, start_at_end_if_new=True)
            if decision_log_path is not None
            else None
        )
        self._last_bar_ts: dict[str, int] = {}
        self._last_radar_ts: float = 0.0
        self._last_hb_ts: float = 0.0
        self._bootstrapped = False

    def bootstrap(self) -> None:
        if not self.reader.connect():
            raise RuntimeError("Failed to connect MT5 reader.")
        for sym, eng in self.engines.items():
            d1 = self.reader.fetch_closed_d1(sym, 120)
            eng.state.bootstrap_d1(d1)
            m1 = self.reader.fetch_closed_m1(sym, 2880)
            first_m1_utc = m1[0].utc_s if m1 else int(time.time())
            # Warm up ~60 trading days of H4 (360 bars) and ~25 days of H1 (600 bars)
            # strictly prior to the M1 replay start so H4 EMA20/EMA50 never flip on restarts!
            h4 = [b for b in self.reader.fetch_closed_h4(sym, 360) if b[0] < first_m1_utc]
            h1 = [b for b in self.reader.fetch_closed_h1(sym, 600) if b[0] < first_m1_utc]
            eng.state.bootstrap_h4(h4)
            eng.state.bootstrap_h1(h1)
            cross = self.reader.fetch_cross_snapshot(m1) if sym == "XAUUSD" else None
            for b in m1:
                if isinstance(eng, GoldApexV506Engine):
                    assert cross is not None
                    eng.step(b, cross, allow_signals=False)
                else:
                    eng.step(b, allow_signals=False)
                self._last_bar_ts[sym] = b.utc_s
        self._bootstrapped = True
        logger.info("Bootstrapped APEX VPS runner for symbols=%s", self.symbols)

    def run_cycle(self, *, force_radar: bool = False, force_heartbeat: bool = False) -> int:
        """Run one non-blocking poll cycle; returns count of newly enqueued events."""
        if not self._bootstrapped:
            self.bootstrap()

        enqueued = 0
        now_wall = time.time()
        now_mono = time.monotonic()
        now_utc = int(now_wall)

        # 1) Check for new closed M1 bars per active symbol
        # In Phase-1 'ea_decision_log' mode, Python updates feature/radar state ONLY
        # (allow_signals=False) so ZERO signals are published without a matching EA decision!
        allow_mirror_signals = self.signal_source == "mirror"
        latest_cross = None
        for sym, eng in self.engines.items():
            m1 = self.reader.fetch_closed_m1(sym, 120)
            if not m1:
                continue
            last_seen = self._last_bar_ts.get(sym, 0)
            new_bars = [b for b in m1 if b.utc_s > last_seen]
            cross = self.reader.fetch_cross_snapshot(m1) if sym == "XAUUSD" else None
            if sym == "XAUUSD":
                latest_cross = cross
            for bar in new_bars:
                sigs = (
                    eng.step(bar, cross, allow_signals=allow_mirror_signals)
                    if isinstance(eng, GoldApexV506Engine) and cross is not None
                    else eng.step(bar, allow_signals=allow_mirror_signals)
                )
                self._last_bar_ts[sym] = bar.utc_s
                if allow_mirror_signals:
                    for sig in sigs:
                        self.outbox.append(
                            make_event(
                                event_type="signal_detected",
                                symbol=sig.symbol,
                                pillar=sig.pillar,
                                setup_id=sig.setup_id,
                                ts_utc=sig.utc_s,
                                data=sig.to_event_data(),
                            )
                        )
                        enqueued += 1

        # 1b) Phase-1 Authoritative EA Decision Log forwarding (single source of truth)
        if self.signal_source == "ea_decision_log" and self.decision_tailer is not None:
            for rec in self.decision_tailer.poll():
                if rec.decision != "ACCEPTED":
                    continue
                eng_for_sym = self.engines.get(rec.symbol)
                state_for_sym = eng_for_sym.state if eng_for_sym is not None else None
                bundle_for_sym = (
                    eng_for_sym.bundle if isinstance(eng_for_sym, GoldApexV506Engine) else None
                )
                ev_data = build_signal_event_from_ea_decision(
                    rec,
                    state=state_for_sym,
                    cross=latest_cross if rec.symbol == "XAUUSD" else None,
                    bundle=bundle_for_sym,
                )
                self.outbox.append(
                    make_event(
                        event_type="signal_detected",
                        symbol=rec.symbol,
                        pillar=rec.pillar,
                        setup_id=ev_data["setup_id"],
                        ts_utc=rec.utc_s or now_utc,
                        data=ev_data,
                    )
                )
                enqueued += 1

        # 2) Poll open MT5 positions & closed deals -> open-trade lifecycle updates
        open_pos = self.reader.fetch_open_positions()
        out_deals = self.reader.fetch_recent_out_deals(now_utc - 3600)
        for ev in self.watcher.poll(
            open_pos,
            out_deals,
            now_utc,
            position_deals_fetcher=self.reader.fetch_position_out_deals,
        ):
            self.outbox.append(
                make_event(
                    event_type=ev["event_type"],
                    symbol=ev["symbol"],
                    pillar=ev["pillar"],
                    setup_id=ev["setup_id"],
                    ts_utc=ev["ts_utc"],
                    data=ev["data"],
                )
            )
            enqueued += 1

        # 3) Periodic Radar Snapshot (Near-Misses + What-If grid for Chat & UI)
        if force_radar or (now_mono - self._last_radar_ts) >= self.radar_interval_s:
            for sym, eng in self.engines.items():
                if not eng.state.m1_hist:
                    continue
                bid, ask, _ = self.reader.fetch_quote(sym)
                m1_tail = list(eng.state.m1_hist)
                cross = self.reader.fetch_cross_snapshot(m1_tail) if sym == "XAUUSD" else None
                clk = utc_to_ny_clock(m1_tail[-1].utc_s)
                snap = build_radar_snapshot(
                    state=eng.state,
                    clk=clk,
                    cross=cross,
                    bid=bid if bid > 0 else None,
                    ask=ask if ask > 0 else None,
                )
                self.outbox.append(
                    make_event(
                        event_type="radar_snapshot",
                        symbol=sym,
                        ts_utc=clk.utc_s,
                        data=snap.model_dump(mode="json"),
                    )
                )
                enqueued += 1
            self._last_radar_ts = now_mono

        # 4) Periodic Heartbeat
        if force_heartbeat or (now_mono - self._last_hb_ts) >= self.heartbeat_interval_s:
            hb_data: dict[str, object] = {
                "engine_name": "TRIAD v2 (GOLD APEX v5.06 Core)",
                "signal_source": self.signal_source,
                "active_symbols": self.symbols,
                "open_positions_count": len(open_pos),
                "pending_outbox": len(self.outbox.pending_events()),
            }
            if self.decision_tailer is not None:
                hb_data["ea_accepted_count"] = self.decision_tailer.accepted_count
                hb_data["ea_rejected_counts"] = dict(self.decision_tailer.rejected_counts)
            self.outbox.append(
                make_event(
                    event_type="heartbeat",
                    symbol=self.symbols[0],
                    ts_utc=now_utc,
                    data=hb_data,
                )
            )
            enqueued += 1
            self._last_hb_ts = now_mono

        # 5) Flush Outbox to Backend if configured
        if self.pusher is not None:
            self.pusher.flush()

        return enqueued

    def run_forever(self, poll_interval_s: float = 3.0) -> None:
        self.bootstrap()
        try:
            while True:
                try:
                    self.run_cycle()
                except Exception:
                    logger.exception("Unhandled error in APEX VPS poll cycle (continuing)")
                time.sleep(poll_interval_s)
        finally:
            if self.pusher is not None:
                self.pusher.close()
            self.reader.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description="GOLD APEX v5.06 Windows VPS Live Sidecar")
    parser.add_argument("--mock-mt5", action="store_true", help="Use deterministic Mock MT5 reader")
    parser.add_argument("--once", action="store_true", help="Run a single cycle and exit")
    parser.add_argument(
        "--outbox",
        default=os.environ.get("APEX_OUTBOX_PATH", "./apex_outbox.jsonl"),
        help="Path to crash-safe JSONL outbox",
    )
    parser.add_argument(
        "--decision-log",
        default=os.environ.get("APEX_DECISION_LOG_PATH", ""),
        help="Phase-1 EA single-source JSONL decision log (triad_v2_decisions.jsonl)",
    )
    parser.add_argument(
        "--signal-source",
        choices=("ea_decision_log", "mirror"),
        default=os.environ.get("APEX_SIGNAL_SOURCE", "").strip() or None,
        help="Signal source: 'ea_decision_log' (Phase-1 production) or 'mirror' (offline/mock)",
    )
    parser.add_argument("--poll-seconds", type=float, default=3.0)
    args = parser.parse_args()

    logging.basicConfig(
        level=os.environ.get("APEX_LOG_LEVEL", "INFO"),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    reader: Mt5ReaderProtocol = (
        MockMt5Reader()
        if args.mock_mt5
        else LiveMt5Reader(
            terminal_path=os.environ.get("MT5_TERMINAL_PATH") or None,
            server_tz=os.environ.get("MT5_SERVER_TZ") or "Europe/Athens",
        )
    )
    outbox = JsonlOutbox(Path(args.outbox))
    backend_url = os.environ.get("APEX_BACKEND_URL", "").strip()
    api_key = os.environ.get("APEX_API_KEY", "").strip()
    pusher = (
        ApexBackendPusher(outbox=outbox, backend_url=backend_url, api_key=api_key)
        if backend_url and api_key
        else None
    )
    dec_path = Path(args.decision_log) if str(args.decision_log).strip() else None

    runner = ApexVpsRunner(
        reader=reader,
        outbox=outbox,
        pusher=pusher,
        decision_log_path=dec_path,
        signal_source=args.signal_source,
    )
    if args.once:
        n = runner.run_cycle(force_radar=True, force_heartbeat=True)
        logger.info(
            "Completed single cycle: enqueued=%d, pending_outbox=%d",
            n,
            len(outbox.pending_events()),
        )
        runner.reader.shutdown()
        if pusher:
            pusher.close()
    else:
        runner.run_forever(poll_interval_s=args.poll_seconds)


if __name__ == "__main__":
    main()
