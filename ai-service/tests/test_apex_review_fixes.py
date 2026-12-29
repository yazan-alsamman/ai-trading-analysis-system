"""Regression test suite for all PR #168 / Phase-0 review findings on GOLD APEX v5.06.

Covers:
1. MT5 broker server timezone conversion (Europe/Athens EET +2h winter & EEST +3h summer DST)
2. Broker-clock ``history_deals_get`` range + position lookup (catches fresh +2R exits, never 0R)
3. Continuous daily ``DATR`` / ``d_ema20`` / ``ret_5d`` refresh across 90 trading days (VG28 live)
4. Cold restart H4 EMA20/EMA50 stability using 60-day H4 + H1 warmup vs continuous streaming
5. Partial close (30% @ +1.2R) + BE stop-out + commissions + disk state persistence across restart
6. Live ``ca_gsr_1d`` cross-asset Gold/Silver 1d ratio feature calculation
7. EA execution gates enforced in Python mirror (spread cap, rel-spread, 5m news, max_day, cooldown)
8. Honest pure-rule scoring (``score_kind='rule'``, ``percentile_score=None`` — no fake 0.80/0.85)
9. Honest challenger packager (refuses silent v5.06 cloning) + real ``/v1/apex/models/reload`` swap
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from apex_vps.mt5_reader import (
    ClosedDeal,
    LiveMt5Reader,
    LivePosition,
    PositionLifecycleWatcher,
)
from app.apex_core.features import (
    IncrementalAssetState,
    M1Bar,
    build_cross_snapshot_from_prices,
    compute_asset_daily_stats,
    mt5_server_to_utc,
    utc_to_mt5_server,
    utc_to_ny_clock,
)
from app.apex_core.models_loader import get_model_bundle
from app.apex_core.pillars import GoldApexV506Engine
from app.apex_core.retraining import package_challenger_bundle
from app.apex_core.shap_explainer import explain_rule_evidence
from app.main import app


class _FakeAthensMt5:
    """Simulated FxPro MT5 module storing ALL timestamps on Europe/Athens server wall clock."""

    TIMEFRAME_M1 = 1
    TIMEFRAME_H1 = 16385
    TIMEFRAME_H4 = 16388
    TIMEFRAME_D1 = 16408

    def __init__(self, *, server_tz: str, m1_utc_s: int, deal_utc_s: int) -> None:
        self.server_tz = server_tz
        self.m1_utc_s = m1_utc_s
        self.deal_utc_s = deal_utc_s
        self.last_history_window: tuple[int, int] | None = None

    def initialize(self, path: str | None = None) -> bool:
        return True

    def shutdown(self) -> None:
        return None

    def last_error(self) -> tuple[int, str]:
        return (0, "ok")

    def symbol_select(self, sym: str, enable: bool) -> bool:
        return sym in ("GOLD", "SILVER", "EURUSD", "USDJPY", "USDCAD", "USDCHF", "AUDUSD", "GBPUSD")

    def copy_rates_from_pos(self, sym: str, tf: int, start_pos: int, count: int) -> list[dict]:
        step = 60 if tf == self.TIMEFRAME_M1 else (3600 if tf == self.TIMEFRAME_H1 else 14400)
        bars = []
        for i in range(count):
            utc_ts = self.m1_utc_s - (count - 1 - i) * step
            srv_ts = utc_to_mt5_server(utc_ts, self.server_tz)
            bars.append(
                {
                    "time": srv_ts,
                    "open": 3600.0 + i * 0.1,
                    "high": 3602.0 + i * 0.1,
                    "low": 3599.0 + i * 0.1,
                    "close": 3601.0 + i * 0.1,
                    "tick_volume": 150.0,
                    "spread": 20.0,
                }
            )
        return bars

    def positions_get(self) -> list[Any]:
        srv_open = utc_to_mt5_server(self.m1_utc_s, self.server_tz)
        return [
            SimpleNamespace(
                ticket=77001,
                symbol="GOLD",
                magic=5103,
                type=0,  # BUY
                volume=0.10,
                price_open=3600.0,
                price_current=3610.0,
                sl=3590.0,
                tp=3620.0,
                profit=100.0,
                time=srv_open,
                comment="P03",
            )
        ]

    def history_deals_get(
        self,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        *,
        position: int | None = None,
    ) -> list[Any]:
        srv_exit = utc_to_mt5_server(self.deal_utc_s, self.server_tz)
        deal = SimpleNamespace(
            ticket=88001,
            position_id=77001,
            symbol="GOLD",
            magic=5103,
            entry=1,  # DEAL_ENTRY_OUT
            type=1,  # SELL closes BUY
            volume=0.10,
            price=3620.0,
            profit=200.0,
            commission=-1.0,
            swap=0.0,
            time=srv_exit,
            reason=4,  # TP
        )
        if position is not None:
            return [deal] if int(position) == 77001 else []
        assert date_from is not None and date_to is not None
        lo = int(date_from.timestamp())
        hi = int(date_to.timestamp())
        self.last_history_window = (lo, hi)
        return [deal] if lo <= srv_exit <= hi else []


@pytest.mark.parametrize(
    ("label", "utc_dt", "expected_offset_h"),
    [
        ("winter_eet", datetime(2026, 1, 15, 13, 30, tzinfo=UTC), 2),
        ("summer_eest", datetime(2026, 7, 15, 13, 30, tzinfo=UTC), 3),
    ],
)
def test_athens_dst_conversion_and_mt5_exit_deal_recovery(
    label: str, utc_dt: datetime, expected_offset_h: int
) -> None:
    utc_s = int(utc_dt.timestamp())
    srv_s = utc_to_mt5_server(utc_s, "Europe/Athens")
    assert srv_s - utc_s == expected_offset_h * 3600, f"Bad offset for {label}"
    assert mt5_server_to_utc(srv_s, "Europe/Athens") == utc_s

    # LiveMt5Reader with Athens server clock MUST return true UTC bars, positions, AND find +2R deal
    now_utc = int(datetime.now(UTC).timestamp())
    fake_mt5 = _FakeAthensMt5(
        server_tz="Europe/Athens",
        m1_utc_s=utc_s,
        deal_utc_s=now_utc - 120,
    )
    reader = LiveMt5Reader(server_tz="Europe/Athens", mt5_module=fake_mt5)
    assert reader.connect() is True

    m1 = reader.fetch_closed_m1("XAUUSD", 5)
    assert m1[-1].utc_s == utc_s

    pos = reader.fetch_open_positions()
    assert len(pos) == 1
    assert pos[0].open_utc_s == utc_s

    # Without server-TZ shift this failed because deal time was +2/+3h ahead of UTC now()!
    deals = reader.fetch_recent_out_deals(since_utc_s=now_utc - 600)
    assert len(deals) == 1
    assert deals[0].utc_s == now_utc - 120
    assert deals[0].profit + deals[0].commission == pytest.approx(199.0)

    # Direct ticket lookup also works across any clock offset
    by_pos = reader.fetch_position_out_deals(77001)
    assert len(by_pos) == 1 and by_pos[0].deal_ticket == 88001


def test_datr_updates_continuously_over_90_days_without_restart() -> None:
    """Bug #3: DATR must NOT freeze at bootstrap value across months of continuous operation."""
    st = IncrementalAssetState("XAUUSD")
    # Bootstrap with low-volatility ~$35 daily ranges
    d1_low = [(3000.0, 3018.0, 2983.0, 3001.0) for _ in range(40)]
    st.bootstrap_d1(d1_low)
    assert 30.0 <= st.datr <= 40.0

    # Stream 90 consecutive NY days where daily range widens from $35 to $85 (2 bars/day)
    base_ts = int(datetime(2026, 2, 2, 23, 0, tzinfo=UTC).timestamp())
    for day_idx in range(90):
        day_start = base_ts + day_idx * 86400
        # 2 closed M1 bars inside each NY day spanning $85 range
        st.update(
            M1Bar(
                utc_s=day_start + 3600,
                open=3500.0,
                high=3545.0,
                low=3495.0,
                close=3540.0,
                tick_volume=100.0,
                spread_pts=20.0,
            )
        )
        st.update(
            M1Bar(
                utc_s=day_start + 7200,
                open=3540.0,
                high=3542.0,
                low=3460.0,
                close=3505.0,
                tick_volume=100.0,
                spread_pts=20.0,
            )
        )

    # After 90 days of $85 true range, EMA14 DATR MUST converge close to $85 (NOT stuck at $35)
    assert st.datr > 78.0, f"DATR stayed stale at {st.datr}"
    assert st.pass_vg28(3505.0) is True


def test_h4_ema50_trend_stability_across_cold_restart() -> None:
    """Bug #4: Cold restart with 60-day H4 + H1 warmup matches continuous state H4 EMA20/EMA50."""
    # Generate 240 H4 bars (40 calendar days = 960 hours) with a realistic trend reversal
    start_ts = int(datetime(2026, 1, 5, 0, 0, tzinfo=UTC).timestamp())
    h4_bars: list[tuple[int, float, float, float]] = []
    h1_bars: list[tuple[int, float, float, float]] = []
    px = 3300.0
    for h_idx in range(960):
        ts = start_ts + h_idx * 3600
        # Uptrend first 700h, then sharp pullback for last 260h -> 30h M1 alone would flip EMA50!
        drift = 0.65 if h_idx < 700 else -1.10
        nxt = px + drift + 1.2 * math.sin(h_idx / 5.0)
        hi = max(px, nxt) + 2.5
        lo = min(px, nxt) - 2.5
        h1_bars.append((ts, hi, lo, nxt))
        px = nxt

    for i in range(0, len(h1_bars), 4):
        chunk = h1_bars[i : i + 4]
        h4_bars.append(
            (
                chunk[0][0],
                max(x[1] for x in chunk),
                min(x[2] for x in chunk),
                chunk[-1][3],
            )
        )

    # Continuous state processes all 240 H4 bars + 960 H1 bars
    st_cont = IncrementalAssetState("XAUUSD")
    st_cont.bootstrap_h4(h4_bars)
    st_cont.bootstrap_h1(h1_bars)

    # Cold-restart state bootstraps from the last 200 H4 bars + 400 H1 bars strictly before M1 tail
    st_restart = IncrementalAssetState("XAUUSD")
    st_restart.bootstrap_h4(h4_bars[-200:])
    st_restart.bootstrap_h1(h1_bars[-400:])

    # H4 EMA20, EMA50, and P08 trend sign MUST agree tightly across restart
    assert st_restart.h4_cnt == 200
    assert abs(st_restart.h4_ema20 - st_cont.h4_ema20) < 0.05
    assert abs(st_restart.h4_ema50 - st_cont.h4_ema50) < 0.25
    tr_cont = 1 if st_cont.h4_ema50 > st_cont.h4_50ring[0] else -1
    tr_rest = 1 if st_restart.h4_ema50 > st_restart.h4_50ring[0] else -1
    assert tr_rest == tr_cont


def test_partial_close_be_commission_and_disk_persistence_across_restart(tmp_path: Path) -> None:
    """Bug #5: 30% partial @ +1.2R then 70% BE stop-out MUST record ~+0.36R across restart."""
    state_file = tmp_path / "watcher_state.json"

    # Session 1: open 1.00 lot (risk = 1.00 * 100 * $20 = $2,000), take 30% partial at +1.2R
    w1 = PositionLifecycleWatcher(trail_step_r=0.40, state_path=state_file)
    p_open = LivePosition(
        ticket=55501,
        symbol="XAUUSD",
        magic=5117,
        pillar="P17_Turtle20d",
        direction="buy",
        volume=1.00,
        entry_price=3600.0,
        current_price=3601.0,
        sl=3580.0,  # $20 SL -> $2,000 initial risk
        tp=0.0,
        profit=100.0,
        open_utc_s=1775000000,
    )
    evs_open = w1.poll([p_open], [], 1775000005)
    assert len(evs_open) == 1 and evs_open[0]["event_type"] == "trade_opened"

    deal_tp1 = ClosedDeal(
        deal_ticket=60001,
        position_id=55501,
        symbol="XAUUSD",
        magic=5117,
        pillar="P17_Turtle20d",
        direction="buy",
        volume=0.30,
        price=3624.0,  # +1.2R
        profit=720.0,
        commission=-3.0,
        swap=0.0,
        utc_s=1775000600,
        reason="ea_exit",
    )
    p_after_tp1 = LivePosition(
        **{**p_open.__dict__, "volume": 0.70, "sl": 3600.0, "current_price": 3624.0}
    )
    evs_tp1 = w1.poll([p_after_tp1], [deal_tp1], 1775000605)
    assert len(evs_tp1) == 1 and evs_tp1[0]["data"]["update_kind"] == "tp1_partial_closed"
    assert state_file.exists()

    # Session 2: SIMULATE PROCESS CRASH & RESTART — load state strictly from disk JSON!
    w2 = PositionLifecycleWatcher(trail_step_r=0.40, state_path=state_file)
    assert 55501 in w2.tracked
    assert w2.tracked[55501].init_volume == pytest.approx(1.00)
    assert w2.tracked[55501].accum_net_pnl == pytest.approx(717.0)

    # Remaining 0.70 lot stops out at exact breakeven (3600.0, $0 profit, -$4 commission)
    deal_be = ClosedDeal(
        deal_ticket=60002,
        position_id=55501,
        symbol="XAUUSD",
        magic=5117,
        pillar="P17_Turtle20d",
        direction="buy",
        volume=0.70,
        price=3600.0,
        profit=0.0,
        commission=-4.0,
        swap=0.0,
        utc_s=1775001800,
        reason="sl",
    )
    evs_close = w2.poll([], [deal_be], 1775001805)
    assert len(evs_close) == 1 and evs_close[0]["event_type"] == "trade_closed"
    # Net PnL = ($720 - $3) + ($0 - $4) = +$713 / $2,000 = +0.3565R (NEVER 0.0R!)
    assert evs_close[0]["data"]["realized_r"] == pytest.approx(0.356, abs=0.002)
    assert evs_close[0]["data"]["net_pnl_usd"] == pytest.approx(713.0, abs=0.01)
    assert evs_close[0]["data"]["out_deals_count"] == 2


def test_dead_feature_ca_gsr_1d_is_populated_live() -> None:
    """Dead feature check: ``ca_gsr_1d`` must be finite and reflect 1d Gold/Silver ratio return."""

    def _d1(base: float, last: float, prev: float) -> list[tuple[float, float, float]]:
        bars = [(base * 1.01, base * 0.99, base) for _ in range(30)]
        bars[-2] = (prev * 1.01, prev * 0.99, prev)
        bars[-1] = (last * 1.01, last * 0.99, last)
        return bars

    daily = {
        "XAUUSD": compute_asset_daily_stats(_d1(3500.0, 3570.0, 3500.0)),  # +2.0%
        "XAGUSD": compute_asset_daily_stats(_d1(40.0, 40.0, 40.0)),  # +0.0% -> GSR rose +2%
        "EURUSD": compute_asset_daily_stats(_d1(1.10, 1.10, 1.10)),
        "USDJPY": compute_asset_daily_stats(_d1(150.0, 150.0, 150.0)),
        "USDCAD": compute_asset_daily_stats(_d1(1.36, 1.36, 1.36)),
        "USDCHF": compute_asset_daily_stats(_d1(0.88, 0.88, 0.88)),
    }
    clean_daily = {k: v for k, v in daily.items() if v is not None}
    sn = build_cross_snapshot_from_prices(
        gold_px=(3570.0, 3565.0, 3550.0),
        daily_stats=clean_daily,
        m1_prices={},
    )
    assert math.isfinite(sn.gsr_r1d)
    assert sn.gsr_r1d > 0.5  # Gold outperformed Silver by +2% (~1 sigma of GSR dvol)


def test_ea_execution_gates_and_honest_pure_rule_scoring() -> None:
    """Bug #8 + Pure-Rule: spread cap, rel-spread, 5m news, max_day, cooldown & score=None."""
    eng = GoldApexV506Engine()
    eng.state.datr = 45.0
    eng.state.daily_valid = True
    # Seed 20d spread baseline at 20pt -> 1.75x limit = 35pt
    for _ in range(10):
        eng.state.exec_sp_ring.append(20.0)
    eng.state.exec_sp_20d_mean = 20.0

    ts = int(datetime(2026, 5, 12, 14, 0, tzinfo=UTC).timestamp())
    clk = utc_to_ny_clock(ts)

    # 1. Hard panic spread (> 75pt) MUST block
    eng._current_bar_spread_pts = 80.0
    ok, _ = eng._passes_ea_execution_gates("P06_Ext10d_Trail", 1, clk)
    assert ok is False

    # 2. Dynamic relative spread (> 1.75 * 20pt = 35pt, even though < 75pt) MUST block
    eng._current_bar_spread_pts = 40.0
    ok, _ = eng._passes_ea_execution_gates("P06_Ext10d_Trail", 1, clk)
    assert ok is False

    # 3. Normal spread (22pt) passes
    eng._current_bar_spread_pts = 22.0
    ok, _ = eng._passes_ea_execution_gates("P17_Turtle20d", 1, clk)
    assert ok is True

    # 4. 5m pre-news blackout blocks news_sensitive P17_Turtle20d, NOT non-news P06_Ext10d_Trail
    eng.set_news_events([ts + 180])  # CPI in 3 minutes
    assert eng._passes_ea_execution_gates("P17_Turtle20d", 1, clk)[0] is False
    assert eng._passes_ea_execution_gates("P06_Ext10d_Trail", 1, clk)[0] is True
    eng.set_news_events([])

    # 5. Pure-rule pillar emits score_kind='rule' and percentile_score=None (NO fake 0.85!)
    shap_rule = explain_rule_evidence(
        pillar_id="P17_Turtle20d",
        checks=[
            {
                "key": "d20_break",
                "passed": True,
                "value": 3650.0,
                "label_en": "20d",
                "label_ar": "20 يوم",
            }
        ],
    )
    assert shap_rule.score_kind == "rule"
    assert shap_rule.percentile_score is None

    from app.apex_core.features import CrossAssetSnapshot

    sig = eng._build_signal(
        pillar_id="P17_Turtle20d",
        side=1,
        clk=clk,
        entry_px=3650.0,
        sl_dist=25.0,
        tp_dist=0.0,
        partial_tp1_dist=30.0,
        pct_score=None,
        threshold=0.0,
        conv_mult=1.0,
        shap=shap_rule,
        cross=CrossAssetSnapshot(),
        score_kind="rule",
    )
    assert sig is not None
    assert sig.score_kind == "rule"
    assert sig.percentile_score is None

    # 6. Cooldown (15m for P17_Turtle20d) blocks an immediate follow-up entry
    clk_5m = utc_to_ny_clock(ts + 300)
    assert eng._passes_ea_execution_gates("P17_Turtle20d", 1, clk_5m)[0] is False
    clk_20m = utc_to_ny_clock(ts + 1200)
    assert eng._passes_ea_execution_gates("P17_Turtle20d", 1, clk_20m)[0] is True

    # 7. Per-pillar max_day (P01_GlobalMacro max_day=1) blocks 2nd trade on same day
    eng.pillar_day_counts["P01_GlobalMacro"] = 1
    assert eng._passes_ea_execution_gates("P01_GlobalMacro", 1, clk_20m)[0] is False


def test_retraining_refuses_silent_clone_and_reload_endpoint_swaps_bundle(tmp_path: Path) -> None:
    """Retraining honesty: refuses silent v5.06 clone; /v1/apex/models/reload genuinely swaps."""
    with pytest.raises(ValueError, match="cloning active v5.06"):
        package_challenger_bundle(
            version_id="v5.07.0-fake",
            train_cutoff_utc="2026-12-31T23:59:59Z",
            out_root=tmp_path,
        )

    # Package an explicit bundle into tmp_path and hot-reload it via FastAPI endpoint
    pkg = package_challenger_bundle(
        version_id="v5.07.0-reload-test",
        train_cutoff_utc="2026-12-31T23:59:59Z",
        out_root=tmp_path,
        allow_clone_current=True,
    )
    client = TestClient(app)
    try:
        r_swap = client.post(
            "/v1/apex/models/reload",
            json={"models_dir": pkg["models_dir_path"]},
        )
        assert r_swap.status_code == 200, r_swap.text
        assert r_swap.json()["version"] == "v5.07.0-reload-test"
        assert get_model_bundle().version == "v5.07.0-reload-test"

        # Rollback to default champion bundle
        r_rb = client.post("/v1/apex/models/reload", json={"models_dir": None})
        assert r_rb.status_code == 200
        assert r_rb.json()["version"] == "5.06.0"
        assert get_model_bundle().version == "5.06.0"
    finally:
        get_model_bundle(force_reload=True, models_dir=None)
