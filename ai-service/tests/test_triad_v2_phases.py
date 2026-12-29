"""Verification suite for TRIAD v2 Phases 1, 2, and 3.

Covers:
1. Phase 1 Single Source of Truth: ``EaDecisionTailer`` + ``ApexVpsRunner`` in
   ``ea_decision_log`` mode guarantees ZERO published signals without a matching EA
   ``ACCEPTED`` decision, preserves EA entry/SL/score/ticket verbatim, attaches TreeSHAP +
   Multi-TP, handles crash restart & log rotation without duplication, and reports rejected
   EA gate telemetry in heartbeats.
2. Phase 2 & Phase 3 Archive & Family Metadata Integrity: verifies 5-family 17-pillar mapping,
   causal family risk-parity weights, and presence of all TRIAD v2 MQL5/docs/CSV artifacts.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from apex_vps.decision_tailer import (
    EaDecisionTailer,
    build_signal_event_from_ea_decision,
    parse_decision_line,
)
from apex_vps.mt5_reader import MockMt5Reader
from apex_vps.outbox import JsonlOutbox
from apex_vps.run_apex_vps import ApexVpsRunner
from app.apex_core.config import (
    ALL_PILLARS,
    ENGINE_DISPLAY_NAME,
    FAMILY_EQ_WEIGHTS_2026,
    PILLAR_FAMILY_MAP,
)
from app.apex_core.features import IncrementalAssetState


def _write_jsonl(path: Path, records: list[dict], *, append: bool = True) -> None:
    mode = "a" if append else "w"
    with path.open(mode, encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")


def test_phase1_zero_signals_without_ea_decision_and_verbatim_forwarding(tmp_path: Path) -> None:
    """Phase 1 gate: 0 signals without ACCEPTED EA decision; ACCEPTED forwards verbatim."""
    dec_log = tmp_path / "triad_v2_decisions.jsonl"
    outbox = JsonlOutbox(tmp_path / "outbox.jsonl")
    runner = ApexVpsRunner(
        reader=MockMt5Reader(base_price=3620.0),
        outbox=outbox,
        decision_log_path=dec_log,
        signal_source="ea_decision_log",
    )

    # 1) Only REJECTED decisions exist -> MUST emit ZERO signal_detected events!
    _write_jsonl(
        dec_log,
        [
            {
                "decision_id": "ea_1775000001_2_REJECTED_0",
                "engine_version": "TRIAD-v2/5.06.0",
                "decision": "REJECTED",
                "reason": "hard_spread_cap",
                "symbol": "GOLD",
                "pillar": "P03_Round50_AI",
                "family": "F2_MAGNET",
                "magic": 5103,
                "direction": "buy",
                "utc_s": 1775160000,
                "entry_price": 3625.0,
                "sl_price": 3605.0,
                "sl_dist": 20.0,
                "tp_price": None,
                "partial_tp1_price": None,
                "lots": 0.0,
                "conv_mult": 1.0,
                "score_kind": "ai_percentile",
                "percentile_score": 0.84,
                "threshold": 0.60,
                "spread_pts": 88.0,
                "sl_taper_applied": False,
                "ticket": 0,
                "fam_id": 0,
            }
        ],
    )
    runner.run_cycle(force_radar=False, force_heartbeat=True)
    pending1 = outbox.pending_events()
    sig_events_1 = [e for e in pending1 if e["type"] == "signal_detected"]
    assert sig_events_1 == [], "Must publish ZERO signals when EA only logged REJECTED!"
    hb = [e for e in pending1 if e["type"] == "heartbeat"][-1]
    assert hb["data"]["engine_name"] == ENGINE_DISPLAY_NAME
    assert hb["data"]["signal_source"] == "ea_decision_log"
    assert hb["data"]["ea_accepted_count"] == 0
    assert hb["data"]["ea_rejected_counts"]["hard_spread_cap"] == 1

    # 2) Append one AI ACCEPTED + one Pure-Rule ACCEPTED -> forwarded verbatim with SHAP & Multi-TP
    _write_jsonl(
        dec_log,
        [
            {
                "decision_id": "ea_1775160120_2_ACCEPTED_90001",
                "engine_version": "TRIAD-v2/5.06.0",
                "decision": "ACCEPTED",
                "reason": "ok",
                "symbol": "GOLD",
                "pillar": "P03_Round50_AI",
                "family": "F2_MAGNET",
                "magic": 5103,
                "direction": "buy",
                "utc_s": 1775160120,
                "entry_price": 3650.25,
                "sl_price": 3628.25,
                "sl_dist": 22.0,
                "tp_price": None,
                "partial_tp1_price": None,
                "lots": 0.20,
                "conv_mult": 1.30,
                "score_kind": "ai_percentile",
                "percentile_score": 0.89,
                "threshold": 0.60,
                "spread_pts": 21.0,
                "sl_taper_applied": False,
                "ticket": 90001,
                "fam_id": 0,
            },
            {
                "decision_id": "ea_1775160240_16_ACCEPTED_90002",
                "engine_version": "TRIAD-v2/5.06.0",
                "decision": "ACCEPTED",
                "reason": "ok",
                "symbol": "GOLD",
                "pillar": "P17_Turtle20d",
                "family": "F1_BREAKOUT",
                "magic": 5117,
                "direction": "sell",
                "utc_s": 1775160240,
                "entry_price": 3610.50,
                "sl_price": 3635.50,
                "sl_dist": 25.0,
                "tp_price": None,
                "partial_tp1_price": 3580.50,
                "lots": 0.15,
                "conv_mult": 1.0,
                "score_kind": "rule",
                "percentile_score": None,
                "threshold": 0.0,
                "spread_pts": 19.0,
                "sl_taper_applied": False,
                "ticket": 90002,
                "fam_id": 0,
            },
        ],
    )
    runner.run_cycle(force_radar=False, force_heartbeat=False)
    sig_events_2 = [e for e in outbox.pending_events() if e["type"] == "signal_detected"]
    assert len(sig_events_2) == 2

    ev_ai, ev_rule = sig_events_2
    assert ev_ai["symbol"] == "XAUUSD"
    assert ev_ai["pillar"] == "P03_Round50_AI"
    assert ev_ai["data"]["entry_price"] == pytest.approx(3650.25)
    assert ev_ai["data"]["sl_price"] == pytest.approx(3628.25)
    assert ev_ai["data"]["percentile_score"] == pytest.approx(0.89)
    assert ev_ai["data"]["score_kind"] == "ai_percentile"
    assert ev_ai["data"]["context"]["ea_ticket"] == 90001
    assert ev_ai["data"]["context"]["signal_source"] == "ea_decision_log"
    assert ev_ai["data"]["shap"]["method"] == "tree_shap"
    assert "balanced" in ev_ai["data"]["multi_tp"]["options"]

    assert ev_rule["pillar"] == "P17_Turtle20d"
    assert ev_rule["data"]["direction"] == "sell"
    assert ev_rule["data"]["percentile_score"] is None
    assert ev_rule["data"]["score_kind"] == "rule"
    assert ev_rule["data"]["shap"]["method"] == "rule_evidence"
    assert ev_rule["data"]["context"]["ea_ticket"] == 90002


def test_phase1_decision_tailer_restart_dedup_and_log_rotation(tmp_path: Path) -> None:
    """EaDecisionTailer persists byte offset across restarts and recovers from file rotation."""
    dec_log = tmp_path / "triad_v2_decisions.jsonl"
    state_file = tmp_path / "tailer_state.json"

    rec1 = {
        "decision_id": "d_001",
        "decision": "ACCEPTED",
        "symbol": "GOLD",
        "pillar": "P06_Ext10d_Trail",
        "direction": "buy",
        "utc_s": 1775160000,
        "entry_price": 3600.0,
        "sl_price": 3580.0,
        "sl_dist": 20.0,
        "score_kind": "rule",
        "percentile_score": None,
        "ticket": 101,
    }
    _write_jsonl(dec_log, [rec1])

    t1 = EaDecisionTailer(dec_log, state_path=state_file)
    got1 = t1.poll()
    assert len(got1) == 1 and got1[0].decision_id == "d_001"

    # Restart tailer from persisted state -> zero duplicates
    t2 = EaDecisionTailer(dec_log, state_path=state_file)
    assert t2.poll() == []

    # Simulate file rotation/truncation with a brand-new shorter decision
    rec2 = {**rec1, "decision_id": "d_002", "ticket": 102}
    _write_jsonl(dec_log, [rec2], append=False)
    got2 = t2.poll()
    assert len(got2) == 1 and got2[0].decision_id == "d_002"


def test_phase2_phase3_family_mapping_and_graduation_archive_integrity() -> None:
    """Verify 5-family 17-pillar mapping and full TRIAD v2 senior project archive."""
    active_gold = {p.pillar_id for p in ALL_PILLARS.values() if p.symbol == "XAUUSD" and p.enabled}
    assert set(PILLAR_FAMILY_MAP.keys()) == active_gold
    assert len(active_gold) == 17
    assert set(PILLAR_FAMILY_MAP.values()) == set(FAMILY_EQ_WEIGHTS_2026.keys())
    assert len(FAMILY_EQ_WEIGHTS_2026) == 5

    triad_v2_dir = Path(__file__).resolve().parents[1] / "triad_v2"
    required_files = [
        "README.md",
        "docs/BUILDING_PATH.md",
        "docs/PHASE2_PROOF_OF_EDGE_PLAN.md",
        "docs/PHASE2_PROOF_OF_EDGE_RESULT.md",
        "docs/PHASE3_FAMILY_SIMPLIFICATION_PLAN.md",
        "docs/PHASE3_FAMILY_SIMPLIFICATION_RESULT.md",
        "mql5/TRIAD_v2_LIVE_EA.mq5",
        "mql5/GOLD_APEX_v5_06_LIVE_EA.mq5",
        "mql5/GOLD_APEX_v5_06_1K_EA.mq5",
        "mql5/apex_v5_models.mqh",
        "mql5/apex_v501_extra_models.mqh",
        "reports/phase2_portfolio_summary.csv",
        "reports/phase2_per_pillar_costs.csv",
        "reports/phase2_no_top10_days.csv",
        "reports/phase2_random_baseline.csv",
        "reports/phase2_ai_ablation.csv",
        "reports/phase2_head_to_head_triad_book.csv",
        "reports/phase3_loo_dev.csv",
        "reports/phase3_family_candidates_dev_and_2026.csv",
        "reports/phase3_round50_ny_open.csv",
    ]
    for rel in required_files:
        p = triad_v2_dir / rel
        assert p.exists(), f"Missing TRIAD v2 graduation artifact: {rel}"

    ea_src = (triad_v2_dir / "mql5/TRIAD_v2_LIVE_EA.mq5").read_text(encoding="utf-8")
    for marker in (
        "WriteDecisionJson",
        "triad_v2_decisions.jsonl",
        "InpUseFamilyEqWeights",
        "InpMaxOpenPerFamily",
    ):
        assert marker in ea_src


def _accepted(i: int, **over: object) -> dict:
    return {
        "decision_id": f"n_{i}",
        "decision": "ACCEPTED",
        "symbol": "GOLD",
        "pillar": "P03_Round50_AI",
        "direction": "buy",
        "utc_s": 1775160000 + i * 60,
        "entry_price": 3650.0,
        "sl_price": 3630.0,
        "sl_dist": 20.0,
        "score_kind": "ai_percentile",
        "percentile_score": 0.9,
        "threshold": 0.45,
        "ticket": 500 + i,
        **over,
    }


def test_first_start_skips_old_decisions_and_forwards_new_ones(tmp_path: Path) -> None:
    """The first ever start must not replay the EA's history as fresh signals."""
    log = tmp_path / "dec.jsonl"
    state = tmp_path / "state.json"
    _write_jsonl(log, [_accepted(i) for i in range(3)])
    t = EaDecisionTailer(log, state_path=state, start_at_end_if_new=True)
    assert t.poll() == []
    _write_jsonl(log, [_accepted(3)])
    assert [r.decision_id for r in t.poll()] == ["n_3"]
    # A later restart continues from the cursor: what was written while down is not lost
    _write_jsonl(log, [_accepted(4)])
    t2 = EaDecisionTailer(log, state_path=state, start_at_end_if_new=True)
    assert [r.decision_id for r in t2.poll()] == ["n_4"]


def test_first_start_before_the_log_exists_keeps_the_first_decision(tmp_path: Path) -> None:
    log = tmp_path / "dec.jsonl"
    state = tmp_path / "state.json"
    EaDecisionTailer(log, state_path=state, start_at_end_if_new=True)
    _write_jsonl(log, [_accepted(0)])
    t = EaDecisionTailer(log, state_path=state, start_at_end_if_new=True)
    assert [r.decision_id for r in t.poll()] == ["n_0"]


def test_appending_to_a_short_log_is_not_a_rotation(tmp_path: Path) -> None:
    """A log under 256 bytes that grows must not be read again from the start."""
    log = tmp_path / "dec.jsonl"
    log.write_text('{"decision": "x"}\n', encoding="utf-8")
    t = EaDecisionTailer(log, state_path=tmp_path / "s.json", start_at_end_if_new=True)
    size = log.stat().st_size
    _write_jsonl(log, [_accepted(0)])
    assert [r.decision_id for r in t.poll()] == ["n_0"]
    assert t.offset == log.stat().st_size > size
    assert t.head_len == 256


def test_p03_explanation_uses_target_distance_not_price(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ``tp1_r`` input behind the P03 explanation equals the one the engine scores with."""
    runner = ApexVpsRunner(
        reader=MockMt5Reader(base_price=3620.0),
        outbox=JsonlOutbox(tmp_path / "o.jsonl"),
        signal_source="mirror",
    )
    runner.bootstrap()
    eng = runner.engines["XAUUSD"]
    st = eng.state
    seen: list[float] = []
    orig = type(st).build_22f_vector

    def spy(self: object, **kw: object) -> object:
        seen.append(float(kw["tp1_dist"]))  # type: ignore[arg-type]
        return orig(self, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(type(st), "build_22f_vector", spy)
    c = st.m1_hist[-1].close
    # partial_tp1_price is a PRICE; it must never reach the feature as a distance
    rec = parse_decision_line(json.dumps(_accepted(0, partial_tp1_price=c + 24.0, entry_price=c)))
    assert rec is not None
    build_signal_event_from_ea_decision(rec, state=st, bundle=eng.bundle)
    assert len(seen) == 1
    assert 20.0 <= seen[0] <= 60.0


def test_round50_tp1_dist_levels() -> None:
    st = IncrementalAssetState(symbol="XAUUSD")
    st.ny_d_h, st.ny_d_l = 4410.0, 4380.0
    st.pdh, st.pdl, st.has_pd = 4435.0, 4350.0, True
    # Buy from 4405, stop 10: day high (5 away) is too close, prior-day high is 30 away
    assert st.round50_tp1_dist(side=1, close=4405.0, sl_dist=10.0, rem_room=50.0) == 30.0
    # Capped by the remaining day room, never below the stop
    assert st.round50_tp1_dist(side=1, close=4405.0, sl_dist=10.0, rem_room=18.0) == 18.0
    assert st.round50_tp1_dist(side=1, close=4405.0, sl_dist=10.0, rem_room=0.0) == 10.0
    # Sell: day low is 25 away
    assert st.round50_tp1_dist(side=-1, close=4405.0, sl_dist=10.0, rem_room=50.0) == 25.0
