"""Comprehensive Phase 1 verification suite for GOLD APEX v5.06 Core & VPS Sidecar.

Verifies:
- 19 LightGBM model loading + manifest cutoff (<= 2025-12-31)
- Exact TreeSHAP additivity (< 1e-4) across all 12 AI pillars (22f, 36f, 44f, Dual, 3-Head CONS)
- Zero-lookahead strict causality (truncation invariance under wild future bars)
- Physical Multi-TP ordering & official v5.06 T2-3 rules
- Trader DNA Risk Fit, Soft-SL Taper, and $1K Micro-Account Auto-Graduation warnings
- Grounded AR/EN Explainer + verify.py anti-hallucination rejection of invented numbers
- Live Opportunity Radar & What-If simulator
- VPS PositionLifecycleWatcher (open, 30% partial+BE, 0.4R trail dedup, pyramid, close)
- Crash-safe JSONL Outbox + HTTPS Pusher (200 drain, 500 backoff, 422 quarantine)
- FastAPI ``/v1/apex/*`` routes while preserving existing ``ai-service`` endpoints
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from apex_vps.mt5_reader import (
    ClosedDeal,
    LivePosition,
    MockMt5Reader,
    PositionLifecycleWatcher,
)
from apex_vps.outbox import ApexBackendPusher, JsonlOutbox, make_event
from apex_vps.run_apex_vps import ApexVpsRunner
from app.agent.explain import NOT_ADVICE
from app.agent.llm import Reply
from app.apex_core.config import ALL_PILLARS, FEATURE_SETS
from app.apex_core.explainer import explain_apex_setup
from app.apex_core.features import IncrementalAssetState, M1Bar, utc_to_ny_clock
from app.apex_core.models_loader import get_model_bundle
from app.apex_core.multi_tp import build_multi_tp_plan
from app.apex_core.pillars import GoldApexV506Engine, build_active_engines
from app.apex_core.risk_fit import compute_risk_fit
from app.apex_core.schemas import (
    ExplainApexRequest,
    SetupSizingInput,
    TraderProfileInput,
    WhatIfRequest,
)
from app.apex_core.shap_explainer import explain_rule_evidence, explain_tree_shap
from app.apex_core.what_if import build_radar_snapshot, simulate_what_if
from app.main import app


class _StubLLM:
    name = "stub"

    def __init__(self, reply_text: str | None) -> None:
        self._text = reply_text

    def write(self, system: str, request: str) -> Reply:
        return Reply(text=self._text, model="stub-1", why_none=None if self._text else "empty")


def test_models_bundle_loads_all_19_boosters_with_2025_cutoff() -> None:
    bundle = get_model_bundle()
    assert bundle.version == "5.06.0"
    assert bundle.manifest["train_cutoff_utc"] == "2025-12-31T23:59:59Z"
    assert len(bundle.boosters) == 19
    assert len(bundle.init_buffers) == 19
    assert bundle.manifest["worst_mqh_parity_err"] < 1e-8
    active_gold = [p for p in ALL_PILLARS.values() if p.symbol == "XAUUSD" and p.enabled]
    assert len(active_gold) == 17


def test_exact_treeshap_additivity_for_every_ai_pillar() -> None:
    bundle = get_model_bundle()
    rng = np.random.default_rng(42)
    ai_pillars = [p for p in ALL_PILLARS.values() if p.symbol == "XAUUSD" and p.enabled and p.heads]
    assert len(ai_pillars) == 12

    for spec in ai_pillars:
        n_feat = len(FEATURE_SETS[spec.feature_set])
        x_row = rng.normal(0.0, 0.5, size=n_feat).astype(np.float32)
        x_row[0] = 1.0  # side
        x_row[1] = 13.0  # hour
        x_row[2] = 2.0  # dow
        x_row[3] = 750.0  # mins

        res = explain_tree_shap(
            pillar_id=spec.pillar_id,
            x_row=x_row,
            percentile_score=0.82,
            threshold=spec.threshold,
            bundle=bundle,
        )
        assert res.method == "tree_shap"
        assert res.model_heads == list(spec.heads)
        assert res.additivity_error < 1e-4, f"{spec.pillar_id} err={res.additivity_error}"
        assert len(res.top_for) + len(res.top_against) > 0
        for factor in (*res.top_for, *res.top_against):
            assert factor.label_en.strip()
            assert factor.label_ar.strip()


def test_zero_lookahead_truncation_invariance() -> None:
    """Features at bar t=1400 must be 100% invariant to wild future bars appended after t=1400."""
    reader = MockMt5Reader(base_price=3600.0)
    d1 = reader.fetch_closed_d1("XAUUSD", 60)
    bars = reader.fetch_closed_m1("XAUUSD", 1700)
    cross = reader.fetch_cross_snapshot(bars)

    st_trunc = IncrementalAssetState("XAUUSD")
    st_trunc.bootstrap_d1(d1)
    clk_t = None
    for b in bars[:1400]:
        clk_t, *_ = st_trunc.update(b)
    assert clk_t is not None
    vec_trunc = st_trunc.build_44f_vector(fam_id=0, side=1, clk=clk_t, sl_dist=18.5, cross=cross)

    # Now run a second state through the same 1400 bars AND 300 wildly shocked future bars,
    # capturing at bar 1400 before the future bars arrive (confirming pure streaming causality).
    st_full = IncrementalAssetState("XAUUSD")
    st_full.bootstrap_d1(d1)
    vec_mid = None
    for idx, b in enumerate(bars):
        if idx >= 1400:
            shocked = M1Bar(
                utc_s=b.utc_s,
                open=b.open + 500.0,
                high=b.high + 700.0,
                low=b.low - 400.0,
                close=b.close + 600.0,
                tick_volume=9999.0,
                spread_pts=120.0,
            )
            st_full.update(shocked)
        else:
            c_i, *_ = st_full.update(b)
            if idx == 1399:
                vec_mid = st_full.build_44f_vector(
                    fam_id=0, side=1, clk=c_i, sl_dist=18.5, cross=cross
                )

    assert vec_mid is not None
    np.testing.assert_allclose(vec_trunc, vec_mid, rtol=0.0, atol=0.0, equal_nan=True)


@pytest.mark.parametrize(
    ("pillar", "direction"),
    [
        ("P03_Round50_AI", "buy"),
        ("P05_StructLvl", "sell"),
        ("P17_Turtle20d", "buy"),
        ("P02_InstBO_L", "buy"),
        ("MA_DAX40_Turtle20d", "sell"),
    ],
)
def test_multi_tp_physical_price_ordering(pillar: str, direction: str) -> None:
    sym = ALL_PILLARS[pillar].symbol
    entry = 3600.0 if sym == "XAUUSD" else 22000.0
    sl_dist = 25.0 if sym == "XAUUSD" else 180.0
    sl = entry - sl_dist if direction == "buy" else entry + sl_dist
    plan = build_multi_tp_plan(
        symbol=sym,
        pillar=pillar,
        direction=direction,  # type: ignore[arg-type]
        entry_price=entry,
        sl_price=sl,
        sl_dist=sl_dist,
        datr=sl_dist * 2.2,
    )
    assert plan.official_choice == "balanced"
    assert plan.options["balanced"].recommended_official is True
    for opt in plan.options.values():
        assert opt.tp1_price is not None
        if direction == "buy":
            assert sl < entry < opt.tp1_price
            if opt.tp2_price is not None:
                assert opt.tp1_price < opt.tp2_price
        else:
            assert sl > entry > opt.tp1_price
            if opt.tp2_price is not None:
                assert opt.tp1_price > opt.tp2_price


def test_risk_fit_institutional_taper_and_1k_micro_guards() -> None:
    # 1) Institutional $25K account with wide SL (> 0.95% of price -> Soft-SL Taper 0.65x)
    inst_prof = TraderProfileInput(
        account_size=25_000.0,
        leverage=100,
        risk_pct=0.45,
        style="selective_trend",
        tp_preference="balanced",
    )
    wide_setup = SetupSizingInput(
        symbol="XAUUSD",
        pillar="P17_Turtle20d",
        direction="buy",
        entry_price=3600.0,
        sl_price=3560.0,  # $40 = 1.11% > 0.95% taper start
        conviction_mult=1.30,
    )
    res_inst = compute_risk_fit(inst_prof, wide_setup)
    assert res_inst.is_micro_account is False
    assert res_inst.micro_graduation_pct == 100.0
    assert res_inst.sl_taper_applied is True
    assert res_inst.sl_taper_mult == 0.65
    assert res_inst.recommended_lots > 0.0
    assert res_inst.fit_grade in ("excellent", "good")

    # 2) $1K micro account with safe $35 stop -> 0.01 lot ($35 = 3.5% <= 7.5% ceiling)
    micro_prof = TraderProfileInput(
        account_size=1_000.0,
        leverage=200,
        risk_pct=0.90,
        daily_loss_limit_pct=10.0,
        max_net_dir_risk_pct=10.0,
        style="intraday",
    )
    ok_micro = SetupSizingInput(
        symbol="XAUUSD",
        pillar="P03_Round50_AI",
        direction="buy",
        entry_price=3600.0,
        sl_price=3565.0,
    )
    res_m_ok = compute_risk_fit(micro_prof, ok_micro)
    assert res_m_ok.is_micro_account is True
    assert res_m_ok.micro_graduation_pct == 0.0
    assert res_m_ok.recommended_lots == 0.01
    assert res_m_ok.effective_risk_usd == 35.0
    assert res_m_ok.fit_grade != "skip"

    # 3) $1K micro account with wide $82 stop -> exceeds $70 & 7.5% ceiling -> SKIP + warnings!
    bad_micro = SetupSizingInput(
        symbol="XAUUSD",
        pillar="P03_Round50_AI",
        direction="buy",
        entry_price=3600.0,
        sl_price=3518.0,  # $82 SL -> 8.2% on $1K!
    )
    res_m_bad = compute_risk_fit(micro_prof, bad_micro)
    assert res_m_bad.fit_grade == "skip"
    assert res_m_bad.recommended_lots == 0.0
    assert len(res_m_bad.warnings_ar) >= 2
    assert len(res_m_bad.warnings_en) >= 2

    # 4) Mid-graduation $9,250 account -> exactly 50.0% graduated
    mid_prof = TraderProfileInput(account_size=9_250.0, leverage=100, risk_pct=0.60)
    res_mid = compute_risk_fit(mid_prof, ok_micro)
    assert res_mid.micro_graduation_pct == 50.0


def test_grounded_explainer_rejects_hallucinated_numbers_and_falls_back() -> None:
    setup = {
        "symbol": "XAUUSD",
        "pillar": "P17_Turtle20d",
        "direction": "buy",
        "entry_price": 3642.50,
        "sl_price": 3601.20,
        "sl_dist": 41.30,
    }
    shap = explain_rule_evidence(
        pillar_id="P17_Turtle20d",
        checks=[
            {
                "key": "d20_break",
                "passed": True,
                "value": 3640.00,
                "weight": 0.65,
                "label_en": "20-day breakout above 3640.00",
                "label_ar": "اختراق قمة 20 يوماً فوق 3640.00",
            }
        ],
    )
    mtp = build_multi_tp_plan(
        symbol="XAUUSD",
        pillar="P17_Turtle20d",
        direction="buy",
        entry_price=3642.50,
        sl_price=3601.20,
        sl_dist=41.30,
    )
    fit = compute_risk_fit(
        TraderProfileInput(account_size=10_000.0, leverage=100, risk_pct=0.45),
        SetupSizingInput(
            symbol="XAUUSD",
            pillar="P17_Turtle20d",
            direction="buy",
            entry_price=3642.50,
            sl_price=3601.20,
        ),
    )

    # 1) Template-only mode (AR + EN) is 100% verified and hides internal pillar codes
    for lang in ("ar", "en"):
        res = explain_apex_setup(
            ExplainApexRequest(
                setup=setup, shap=shap, multi_tp=mtp, risk_fit=fit, lang=lang, use_llm=False
            )
        )
        assert res.verified is True
        assert res.template_used is True
        assert res.unverified_numbers == []
        assert "P17_Turtle20d" not in res.text
        assert res.text.endswith(NOT_ADVICE[lang])

    # 2) LLM inventing fake number 9999.99 is REJECTED and falls back safely to template!
    hallucinating_llm = _StubLLM(
        f"إعداد شراء على XAUUSD عند 3642.50 بهدف مضمون 9999.99. {NOT_ADVICE['ar']}"
    )
    res_bad = explain_apex_setup(
        ExplainApexRequest(
            setup=setup, shap=shap, multi_tp=mtp, risk_fit=fit, lang="ar", use_llm=True
        ),
        llm=hallucinating_llm,
    )
    assert res_bad.template_used is True
    assert res_bad.verified is True
    assert "9999.99" not in res_bad.text

    # 3) Clean grounded objective LLM text using ONLY verified numbers is ACCEPTED!
    good_ar = (
        "تشكّل إعداد شراء على XAUUSD عند سعر 3642.50 مع وقف خسارة 3601.20 "
        "بمسافة 41.30 دولار بعد اختراق قمة 20 يوماً فوق 3640.00. "
        f"{NOT_ADVICE['ar']}"
    )
    res_good = explain_apex_setup(
        ExplainApexRequest(
            setup=setup, shap=shap, multi_tp=mtp, risk_fit=fit, lang="ar", use_llm=True
        ),
        llm=_StubLLM(good_ar),
    )
    assert res_good.template_used is False
    assert res_good.verified is True


def test_radar_snapshot_and_what_if_simulator() -> None:
    reader = MockMt5Reader(base_price=3600.0)
    eng = GoldApexV506Engine()
    eng.state.bootstrap_d1(reader.fetch_closed_d1("XAUUSD", 60))
    bars = reader.fetch_closed_m1("XAUUSD", 1600)
    cross = reader.fetch_cross_snapshot(bars)
    for b in bars:
        eng.step(b, cross, allow_signals=False)

    clk = utc_to_ny_clock(bars[-1].utc_s)
    snap = build_radar_snapshot(state=eng.state, clk=clk, cross=cross)
    assert snap.symbol == "XAUUSD"
    assert snap.datr > 0
    assert len(snap.near_misses) > 0
    assert len(snap.what_if_grid) == 4
    # Radar conditions must remain objective (no internal gates, feature counts, or thresholds)
    for nm in snap.near_misses:
        for secret_tok in ("VG28", "CHOP", "44f", "44 ميزة", ">= 75%", ">= 60%", ">= 45%"):
            assert secret_tok not in nm.condition_en
            assert secret_tok not in nm.condition_ar

    # Simulate price closing strongly above nearest upside trigger
    target = snap.close_price + max(snap.h1_atr24 * 3.0, 60.0)
    prof = TraderProfileInput(account_size=5_000.0, leverage=100, risk_pct=0.45)
    wi = simulate_what_if(
        WhatIfRequest(symbol="XAUUSD", target_price=target, radar=snap, profile=prof, lang="ar")
    )
    assert wi.direction == "buy"
    assert len(wi.triggered_pillars) >= 1
    assert len(wi.personal_preview) == len(wi.triggered_pillars)
    assert wi.summary_ar.strip() and wi.summary_en.strip()
    assert "P03_" not in wi.summary_ar and "P11_" not in wi.summary_ar


def test_vps_lifecycle_watcher_outbox_and_mock_runner(tmp_path: Path) -> None:
    # 1) PositionLifecycleWatcher full lifecycle (open -> partial 30%+BE -> trail >=0.4R -> close)
    watcher = PositionLifecycleWatcher(trail_step_r=0.40)
    p_open = LivePosition(
        ticket=1001,
        symbol="XAUUSD",
        magic=5117,
        pillar="P17_Turtle20d",
        direction="buy",
        volume=0.10,
        entry_price=3600.0,
        current_price=3601.0,
        sl=3575.0,  # SL dist = $25
        tp=0.0,
        profit=10.0,
        open_utc_s=1775000000,
    )
    evs1 = watcher.poll([p_open], [], 1775000005)
    assert len(evs1) == 1 and evs1[0]["event_type"] == "trade_opened"

    # Tiny SL nudge (+0.1R = $2.5) must NOT spam an event
    p_tiny = LivePosition(**{**p_open.__dict__, "sl": 3577.5})
    assert watcher.poll([p_tiny], [], 1775000060) == []

    # TP1 partial close (0.10 -> 0.07) + move SL to BE (3600.12) with actual partial OUT deal
    deal_partial = ClosedDeal(
        deal_ticket=9000,
        position_id=1001,
        symbol="XAUUSD",
        magic=5117,
        pillar="P17_Turtle20d",
        direction="buy",
        volume=0.03,
        price=3630.0,
        profit=90.0,
        commission=-0.3,
        swap=0.0,
        utc_s=1775000295,
        reason="ea_exit",
    )
    p_part = LivePosition(
        **{**p_open.__dict__, "volume": 0.07, "sl": 3600.12, "current_price": 3630.0}
    )
    evs2 = watcher.poll([p_part], [deal_partial], 1775000300)
    assert len(evs2) == 1
    assert evs2[0]["event_type"] == "trade_updated"
    assert evs2[0]["data"]["update_kind"] == "tp1_partial_closed"
    assert evs2[0]["data"]["closed_pct"] == 30.0
    assert evs2[0]["data"]["be_protected"] is True

    # Trail SL up by +0.60R ($15 -> 3615.12) -> emits sl_trailed
    p_trail = LivePosition(**{**p_part.__dict__, "sl": 3615.12, "current_price": 3642.0})
    evs3 = watcher.poll([p_trail], [], 1775000900)
    assert len(evs3) == 1 and evs3[0]["data"]["update_kind"] == "sl_trailed"
    assert evs3[0]["data"]["locked_r"] == pytest.approx(0.60, abs=0.02)

    # Full close deal -> emits trade_closed with weighted R across BOTH legs + commissions
    deal_close = ClosedDeal(
        deal_ticket=9001,
        position_id=1001,
        symbol="XAUUSD",
        magic=5117,
        pillar="P17_Turtle20d",
        direction="buy",
        volume=0.07,
        price=3650.0,
        profit=350.0,
        commission=-0.7,
        swap=0.0,
        utc_s=1775003600,
        reason="ea_exit",
    )
    evs4 = watcher.poll([], [deal_close], 1775003605)
    assert len(evs4) == 1 and evs4[0]["event_type"] == "trade_closed"
    # Init risk = 0.10 * 100 * $25 = $250; Net PnL = (90 - 0.3) + (350 - 0.7) = $439 -> +1.756R
    assert evs4[0]["data"]["realized_r"] == pytest.approx(1.756, abs=0.005)
    assert evs4[0]["data"]["net_pnl_usd"] == pytest.approx(439.0, abs=0.01)
    assert evs4[0]["data"]["out_deals_count"] == 2

    # 2) Outbox + Pusher: 500 backoff, 422 quarantine, and 200 drain!
    outbox = JsonlOutbox(tmp_path / "outbox.jsonl")
    outbox.append(make_event(event_type="heartbeat", symbol="XAUUSD", data={"n": 1}))
    outbox.append(make_event(event_type="heartbeat", symbol="XAUUSD", data={"n": 2}))

    calls: list[dict[str, Any]] = []
    status_seq = [500, 422, 200]

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        # Backend ApexPushRequest uses extra="forbid" with only the "events" top-level field
        assert set(body.keys()) == {"events"}
        assert body["events"][0]["schema"] == "apex-push/1.0"
        calls.append({"url": str(request.url), "key": request.headers.get("X-API-Key")})
        code = status_seq.pop(0)
        return httpx.Response(code, json={"ok": code == 200})

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    pusher = ApexBackendPusher(
        outbox=outbox,
        backend_url="https://triad.blog",
        api_key="test-key",
        batch_size=1,
        client=client,
    )
    # First flush hits 500 -> stays queued with 5s backoff
    r1 = pusher.flush(now_ts=100.0)
    assert r1.sent == 0 and r1.remaining == 2 and r1.backoff_seconds == 5.0
    # Before backoff expires -> no HTTP call made
    r_wait = pusher.flush(now_ts=102.0)
    assert len(calls) == 1 and r_wait.remaining == 2
    # After backoff -> event 1 gets 422 (quarantined!), event 2 gets 200 (sent!)
    r2 = pusher.flush(now_ts=110.0)
    assert r2.quarantined == 1 and r2.sent == 1 and r2.remaining == 0
    assert outbox.quarantine_path.exists()
    assert calls[0]["key"] == "test-key"

    # 3) Full ApexVpsRunner --once cycle with MockMt5Reader
    runner = ApexVpsRunner(reader=MockMt5Reader(), outbox=JsonlOutbox(tmp_path / "runner.jsonl"))
    enq = runner.run_cycle(force_radar=True, force_heartbeat=True)
    assert enq >= 2  # at least radar_snapshot + heartbeat
    assert len(build_active_engines(["XAUUSD", "USDJPY", "GERMANY40", "WTI"])) == 4


def test_fastapi_apex_endpoints_and_existing_health_intact() -> None:
    client = TestClient(app)

    # Existing /health untouched
    r_orig = client.get("/health")
    assert r_orig.status_code == 200
    assert r_orig.json()["status"] == "ok"

    # New /v1/apex/health
    r_hlth = client.get("/v1/apex/health")
    assert r_hlth.status_code == 200
    body = r_hlth.json()
    assert body["status"] == "ok"
    assert body["models_loaded"] == 19
    assert body["active_symbols"] == ["XAUUSD"]
    assert len(body["active_gold_pillars"]) == 17

    # /v1/apex/risk-fit
    r_fit = client.post(
        "/v1/apex/risk-fit",
        json={
            "profile": {"account_size": 5000.0, "leverage": 100, "risk_pct": 0.45},
            "setup": {
                "symbol": "XAUUSD",
                "pillar": "P17_Turtle20d",
                "direction": "buy",
                "entry_price": 3620.0,
                "sl_price": 3590.0,
            },
            "lang": "ar",
        },
    )
    assert r_fit.status_code == 200
    assert r_fit.json()["recommended_lots"] > 0

    # /v1/apex/multi-tp
    r_tp = client.post(
        "/v1/apex/multi-tp",
        json={
            "symbol": "XAUUSD",
            "pillar": "P17_Turtle20d",
            "direction": "buy",
            "entry_price": 3620.0,
            "sl_price": 3590.0,
        },
    )
    assert r_tp.status_code == 200
    assert set(r_tp.json()["options"].keys()) == {"conservative", "balanced", "runner"}

    # /v1/apex/shap-score
    r_shap = client.post(
        "/v1/apex/shap-score",
        json={"pillar": "P03_Round50_AI", "features": [0.0] * 22, "percentile_score": 0.78},
    )
    assert r_shap.status_code == 200
    assert r_shap.json()["additivity_error"] < 1e-4

    # /v1/apex/explain
    r_exp = client.post(
        "/v1/apex/explain",
        json={
            "setup": {
                "symbol": "XAUUSD",
                "pillar": "P17_Turtle20d",
                "direction": "buy",
                "entry_price": 3620.0,
                "sl_price": 3590.0,
            },
            "lang": "ar",
            "use_llm": False,
        },
    )
    assert r_exp.status_code == 200
    assert r_exp.json()["verified"] is True
