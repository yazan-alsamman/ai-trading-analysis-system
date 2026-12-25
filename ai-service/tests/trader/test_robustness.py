"""Step E4d (preregistration E4d-robustness-v1): the human layer h and the robustness tool.

- the human layer's own random stream: with h on, every trade opened before h's first
  intervention is identical to the clean twin's, and with every probability at zero the
  whole history is identical to h off;
- h off is generator v1.3 (the private check re-simulates stored E3a3 validation traders);
- sizes stay within the broker specification;
- the robustness set lies in the validation window (no bar on or after 2024-07-01), its seeds
  are disjoint from every stored dataset's, and the tool never opens the test split;
- the frozen artifacts keep their registered hashes and the evaluation loads only the served
  run-time models (the run-time import and dependency checks are in test_runtime_inference.py).
"""

import copy
import hashlib
import inspect
import json
import os
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from app.trader import classifier as served_classifier
from app.trader import final_score
from app.trader.engine.config import CONFIG_DIR, file_hash
from tests.trader.test_generator_v12 import v12_world
from tools.trader_synth import generator as g
from tools.trader_synth import human as H
from tools.trader_synth import robustness as R

G13, _ = g.load_toml(g.GENERATOR_V13_PATH)
PRE4D = R.load_prereg()
PRIVATE = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
needs_private = pytest.mark.skipif(
    not PRIVATE or not Path(PRIVATE).is_dir(), reason="needs TRADER_ANALYSIS_PRIVATE_DIR"
)


@pytest.fixture(scope="module")
def world():
    prereg, market = v12_world()
    prereg["counts"]["archetypes"] = list(PRE4D["set"]["archetypes"])
    return prereg, market


def specs(world, n=8):
    prereg, _ = world
    plan = g.plan_split(prereg, "train")
    by = {}
    for s in plan:
        if s.kind == "pure":
            by.setdefault(s.first, s)
    return list(by.values())[:n]


def run(world, spec, severity, cfg=None):
    prereg, market = world
    human = None if severity == "clean" else {"cfg": cfg or PRE4D["human"], "severity": severity}
    return g.simulate(spec, G13, prereg, market, human=human)


def strip(history):
    return [{k: v for k, v in t.items() if k != "h"} for t in history]


def zeroed(cfg):
    out = copy.deepcopy(cfg)
    for table in out.values():
        if isinstance(table, dict):
            for key, value in table.items():
                if isinstance(value, list) and len(value) == 3 and key != "burst_trades":
                    table[key] = [0.0, 0.0, 0.0]
    return out


# --- the pre-registration and the stream ---


def test_the_preregistration_is_hash_checked_and_h_has_its_own_label():
    raw = R.PREREG_E4D_PATH.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == R.PREREG_E4D_SHA256
    assert H.H_LABEL == int.from_bytes(hashlib.sha256(b"h").digest()[:4], "big")
    a = H.h_rng(74401, 3).random(5)
    assert np.array_equal(a, H.h_rng(74401, 3).random(5))
    base = g.rng_for(g.Spec("validation", 3, "x", "pure", "gambler", None, 20, 2023,
                            ("up", "high"), 74401)).random(5)  # fmt: skip
    assert not np.allclose(a, base)


def test_with_every_probability_at_zero_h_changes_nothing(world):
    cfg = zeroed(PRE4D["human"])
    for spec in specs(world):
        clean = run(world, spec, "clean")
        quiet = run(world, spec, "heavy", cfg)
        assert strip(quiet.history) == clean.history and quiet.label == clean.label
        assert all(t["h"] == "" for t in quiet.history)
        assert quiet.human["events"] == 0 and clean.human is None


@pytest.mark.parametrize("severity", ["light", "medium", "heavy"])
def test_trades_before_the_first_intervention_match_the_clean_twin(world, severity):
    touched = 0
    for spec in specs(world):
        clean = run(world, spec, "clean")
        h = run(world, spec, severity)
        first = h.human["first_intervention"]
        if first is None:
            assert strip(h.history) == clean.history
            continue
        touched += 1
        before = [t for t in clean.history if t["open_minute"] < first]
        assert strip([t for t in h.history if t["open_minute"] < first]) == before
    assert touched > 0


def test_h_off_is_the_plain_v13_call(world):
    prereg, market = world
    for spec in specs(world, 3):
        a = g.simulate(spec, G13, prereg, market)
        b = g.simulate(spec, G13, prereg, market, human=None)
        assert a.history == b.history and a.human is None and "h" not in a.history[0]


def test_sizes_stay_within_the_broker_specification(world):
    costs = G13["costs"]
    for spec in specs(world):
        for t in run(world, spec, "heavy").history:
            lots = t["volume"]
            assert costs["min_lot"] <= lots <= costs["max_lot"]
            assert abs(round(lots / costs["lot_step"]) * costs["lot_step"] - lots) < 1e-9


def test_drift_switches_once_and_names_another_archetype(world):
    prereg, _ = world
    found = 0
    for spec in g.plan_split(prereg, "train"):
        if spec.kind != "pure":
            continue
        r = run(world, spec, "heavy")
        s = r.human
        if s["drift"]:
            found += 1
            assert s["second"] != spec.first and s["second"] in prereg["counts"]["archetypes"]
            assert s["switch_reason"] in ("drawdown", "point") and s["drift_drawn"]
        else:
            assert s["second"] is None
    assert found > 0


def test_the_per_trader_draws_do_not_depend_on_severity():
    kw = dict(cfg=PRE4D["human"], seed=74401, index=7, first="revenge",
              archetypes=PRE4D["set"]["archetypes"], gcfg=G13)  # fmt: skip
    light, heavy = H.Human(severity="light", **kw), H.Human(severity="heavy", **kw)
    assert light.drift_u == heavy.drift_u and light.second == heavy.second
    assert light.second_params == heavy.second_params
    assert light.drift_point == heavy.drift_point


# --- the set ---


def test_the_set_is_as_preregistered_and_its_seeds_are_new():
    plan = R.plan(PRE4D)
    assert len(plan) == 480 and len({s.trader_id for s in plan}) == 480
    for s in plan:
        assert s.split == "validation" and s.kind == "pure" and s.seed == 74401
        assert s.first == PRE4D["set"]["archetypes"][s.index // 60]
        assert s.target == R.TARGETS[(s.index % 60) % 4] and s.year == 2023
    assert 74401 not in R.STORED_SEEDS
    for name in ("preregistration_E3.toml", "preregistration_E3a2.toml",
                 "preregistration_E3a3.toml"):  # fmt: skip
        stored, _ = g.load_toml(R.CONFIG / name)
        assert {v["seed"] for v in stored["splits"].values()} <= set(R.STORED_SEEDS)


def test_the_validation_window_ends_before_2024_07_01():
    e3a3, _ = g.load_toml(g.PREREG_E3A3_PATH)
    assert date.fromisoformat(e3a3["splits"]["validation"]["end"]) < date(2024, 7, 1)
    assert date.fromisoformat(e3a3["splits"]["validation"]["start"]) >= date(2023, 1, 1)


def test_the_robustness_tool_never_opens_the_test_split():
    for module in (R, H):
        source = inspect.getsource(module)
        assert '"test"' not in source and "'test'" not in source
    assert R.SPLIT == "validation"
    assert 'if n in ("train", SPLIT)' in inspect.getsource(R.init_worker)


def test_the_evaluation_loads_only_the_served_run_time_models():
    source = inspect.getsource(R)
    for banned in ("lightgbm", "sklearn", "joblib", "layer_b.py", '.txt"', "fit("):
        assert banned not in source, banned
    assert "TraderClassifier.load()" in source and "LayerB.load()" in source


def test_the_frozen_artifacts_keep_their_hashes():
    models = Path(final_score.__file__).parent / "models"
    assert file_hash((models / "layer_b_runtime.json").read_bytes()) == (
        final_score.LAYER_B_RUNTIME_SHA256
    )
    manifests = {p.name: file_hash(p.read_bytes()) for p in models.glob("*.json")}
    assert served_classifier.RUNTIME_MANIFEST_SHA256 in manifests.values()
    assert (
        file_hash((CONFIG_DIR / "score_v3.toml").read_bytes())
        == "20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e"
    )


# --- private checks ---


@needs_private
def test_h_off_reproduces_the_stored_v13_validation_traders():
    out = R.cmd_check_v13(Path(PRIVATE), traders=4)
    assert out["identical"] and out["traders"] == 4


@needs_private
def test_the_generated_set_never_reaches_2024_07_01():
    import pandas as pd

    folder = Path(PRIVATE) / "synthetic" / R.dataset_id(PRE4D, PRE4D["set"]["per_cell"])
    if not (folder / "variants.parquet").is_file():
        pytest.skip("the robustness set has not been generated")
    v = pd.read_parquet(folder / "variants.parquet")
    end = R.window_end_minute()
    # the window's end is exclusive; an exit is stamped at the end of its bar (bar start + 1), so
    # a close on the last bar (2024-06-30 23:59) carries the stamp 2024-07-01 00:00 at most
    assert (v.future_end <= pd.Timestamp(R.WINDOW_END)).all()
    assert (v.last_close_minute <= end).all()
    trades = pd.read_parquet(folder / "trades.parquet", columns=["open_minute", "close_minute"])
    assert (trades.open_minute < end).all() and (trades.close_minute <= end).all()
    assert len(v) == 480 * 4 and set(v.severity) == set(R.SEVERITIES)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    repo = json.loads((R.REPO_DATASETS / manifest["dataset_id"] / "manifest.json").read_text(
        encoding="utf-8"))  # fmt: skip
    assert repo == manifest and {s["seed"] for s in repo["seeds"]} == {74401}
