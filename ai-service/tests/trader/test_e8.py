"""Step E8a: the one test-split path, and the verification on a hand-made history."""

import json
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from tools.trader_synth import classifier as C
from tools.trader_synth import e8


def test_the_normal_loader_still_refuses_the_test_split(tmp_path):
    with pytest.raises(C.TestSplitRefused):
        C.read_table(tmp_path, "test", "traders")
    with pytest.raises(C.TestSplitRefused):
        C.init_worker(str(tmp_path), "test")


def test_the_explicit_path_needs_the_preregistration_id(tmp_path):
    with pytest.raises(e8.TestSplitClosed):
        e8.open_test_split(tmp_path, "please")
    assert not (tmp_path / "results").exists()


# After step E8a2 (the missing-price guard, after the test) two frozen files changed, so the
# explicit path refuses to open the test split again; the logging is checked with the freeze
# check replaced.
E8A2_CHANGED = [
    "app/trader/engine/report_v3.py",
    "app/trader/analysis/schema/report_v3.schema.json",
]


def test_after_e8a2_the_explicit_path_refuses_and_logs_nothing(tmp_path):
    with pytest.raises(SystemExit, match="frozen files changed after the freeze"):
        e8.open_test_split(tmp_path, e8.PREREG_ID)
    assert not (tmp_path / "results").exists()


def test_the_explicit_path_reads_the_test_tables_and_logs_the_opening(tmp_path, monkeypatch):
    monkeypatch.setattr(e8, "check_freeze", lambda: None)
    folder = C.dataset_dir(tmp_path)
    folder.mkdir(parents=True)
    pd.DataFrame({"trader_id": ["t1"], "account_size": [1000.0]}).to_parquet(
        folder / "test_traders.parquet"
    )
    pd.DataFrame({"trader_id": ["t1"], "volume": [0.01]}).to_parquet(folder / "test_trades.parquet")
    traders, trades = e8.open_test_split(tmp_path, e8.PREREG_ID)
    assert list(traders.trader_id) == ["t1"] and len(trades) == 1
    log = (tmp_path / "results" / "E8a" / "openings.jsonl").read_text(encoding="utf-8")
    record = json.loads(log.splitlines()[-1])
    assert record["preregistration_sha256"] == e8.PREREG_E8A_SHA256
    assert record["freeze_manifest_sha256"] == e8.FREEZE_MANIFEST_SHA256
    assert record["opened_utc"] and record["commit"]


def test_the_tool_checks_the_freeze_and_the_preregistration():
    with pytest.raises(SystemExit) as refused:
        e8.check_freeze()
    assert str(refused.value) == f"frozen files changed after the freeze: {E8A2_CHANGED}"
    assert e8.load_prereg()["preregistration"]["id"] == e8.PREREG_ID


# --- verification -------------------------------------------------------------------------------


def position(ticket, open_, close, net, side="buy", volume=0.01, sl=1.0, status="unchanged"):
    return SimpleNamespace(ticket=ticket, open_time=open_, close_time=close, profit=net - 0.5,
                           swap=0.25, commission=0.25, fee=0.0, side=side, volume=volume,
                           initial_sl=sl, sl_status=status, is_gold=True)  # fmt: skip


def d(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute)


# Mon 7 Dec .. Mon 14 Dec 2026
POSITIONS = [
    position(1, d(7, 10), d(7, 10, 5), -20.0),  # Monday, loss
    position(2, d(7, 10, 10), d(7, 11), 5.0),  # Monday, 5 minutes after the loss
    position(3, d(8, 9), d(8, 9, 30), -10.0, side="sell", sl=None, status="none"),
    position(4, d(11, 20), d(14, 9), 30.0, volume=0.05),  # Friday, held over the weekend
    position(5, d(14, 10), d(14, 10, 1), -7.0),  # Monday
]
PARSED = SimpleNamespace(positions=POSITIONS)
IDS = [str(p.ticket) for p in POSITIONS]


def report(items, detectors=None):
    det = {name: {"flag": False, "trade_ids": []} for name in e8.DETECTORS}
    det.update(detectors or {})
    return {"weak_points": {"starting_balance": 1000.0, "items": items}, "detectors": det}


def money_item(ids, net, segment, trades=None, detectors=()):
    return {"kind": "segment", "title": "t", "detectors": list(detectors),
            "evidence": {"trade_ids": ids, "trades": len(ids) if trades is None else trades,
                         "net_pnl": net, "net_pnl_share_of_start": net / 1000.0,
                         "segments": [{"segment": segment, "trades": len(ids)}]}}  # fmt: skip


def test_net_is_read_from_the_rows():
    trades = e8.independent_trades(PARSED)
    assert trades["1"]["net"] == pytest.approx(-20.0)
    assert trades["3"]["stop_at_entry"] is False and trades["1"]["stop_at_entry"] is True


def test_a_correct_weak_point_passes_every_check():
    out = e8.verify(report([money_item(["1", "2", "5"], -22.0, "weekday:mon")]), PARSED, IDS, 12)
    w = out["weak_points"][0]
    assert w["ids_exist_unique"] and w["count_matches"] and w["net_matches"] and w["share_matches"]
    assert w["membership"] == [{"segment": "weekday:mon", "recomputed": True,
                                "rule": "equal", "equal": True}]  # fmt: skip
    assert out["passed"] == out["checks"] == 5


def test_a_wrong_sum_a_wrong_count_and_wrong_members_fail():
    out = e8.verify(report([money_item(["1", "2"], -10.0, "weekday:mon", trades=3)]), PARSED,
                    IDS, 12)  # fmt: skip
    w = out["weak_points"][0]
    assert not w["net_matches"] and w["net_difference"] == pytest.approx(-5.0)
    assert not w["count_matches"] and w["membership"][0]["equal"] is False
    assert out["passed"] < out["checks"]


def test_unknown_ids_fail_and_segments_needing_prices_are_not_recomputed():
    out = e8.verify(report([money_item(["1", "99"], -20.0, "trend:counter")]), PARSED, IDS, 12)
    w = out["weak_points"][0]
    assert w["ids_exist_unique"] is False
    assert w["membership"][0]["recomputed"] is False and w["membership"][0]["equal"] is None


@pytest.mark.parametrize(
    "segment, members",
    [
        ("after_loss_15m", {"2"}),
        ("weekend_hold", {"4"}),
        ("direction:short", {"3"}),
        ("volume:above_median", {"4"}),
        ("hold:scalper", {"1", "5"}),
        ("hold:swing", {"4"}),
        ("no_initial_stop", {"3"}),
    ],
)
def test_segment_membership_by_separate_code(segment, members):
    assert e8.segment_members(e8.independent_trades(PARSED), IDS, segment, 12) == members


def test_a_merged_item_needs_its_segment_to_be_a_subset():
    item = money_item(["1", "2", "3", "5"], -32.0, "weekday:mon", detectors=["revenge"])
    out = e8.verify(report([item]), PARSED, IDS, 12)
    assert out["weak_points"][0]["membership"][0] == {"segment": "weekday:mon",
                                                      "recomputed": True, "rule": "subset",
                                                      "equal": True}  # fmt: skip


def test_fired_detectors_are_checked_and_no_stop_is_recomputed():
    out = e8.verify(report([], {"no_stop": {"flag": True, "trade_ids": ["3"]},
                                "revenge": {"flag": True, "trade_ids": ["1", "2"]}}),
                    PARSED, IDS, 12)  # fmt: skip
    rows = {r["detector"]: r for r in out["detectors"]}
    assert rows["no_stop"]["ids_recomputed_equal"] is True
    assert rows["revenge"]["independent_net"] == pytest.approx(-15.0)
    assert out["passed"] == out["checks"] == 3


def test_the_revenge_expectations():
    base = {"trades": 40, "top_type": "revenge", "unclear": False, "final": 30.0, "band": None,
            "detectors_fired": ["martingale"]}  # fmt: skip
    assert e8.revenge_expectations(base) == {"R1": True, "R1_unclear_flag": False, "R2": True,
                                             "R3": True, "no_band_by_design": True}  # fmt: skip
    few = base | {"trades": 6, "detectors_fired": []}
    out = e8.revenge_expectations(few)
    assert out["R1"] == out["R3"] == "not assessable" and out["R2"] is False


def test_wilson_and_equal_width_calibration():
    import numpy as np

    w = e8.wilson(0, 50)
    assert w["rate"] == 0 and w["low"] == 0 and 0.05 < w["high"] < 0.08
    rows = e8.calibration_equal_width(np.array([0.05, 0.15, 0.95]), np.array([0, 1, 1]))
    assert [r["bin"] for r in rows] == [0, 1, 9]
