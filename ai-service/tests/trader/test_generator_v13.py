"""Generator v1.3 and the E3a3 dataset (step E3a3): skill is never below 0 (clipped at 0, not
redrawn), the novice's skill is exactly 0 (also its share in a blend), v1.2 is unchanged, the
counts and registration as pre-registered, quota selection blind to labels and features, and no
user name in the README."""

import json
import math
import os
import re
from dataclasses import replace
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from app.trader.engine.config import file_hash
from tests.trader.test_generator_v12 import v12_world
from tools.trader_synth import generator as g
from tools.trader_synth import quota

ROOT = Path(__file__).resolve().parents[2]
G13, G13_SHA = g.load_toml(g.GENERATOR_V13_PATH)
G12, G12_SHA = g.load_toml(g.GENERATOR_V12_PATH)
PRE3, PRE3_SHA = g.load_toml(g.PREREG_E3A3_PATH)
ARCHETYPES = PRE3["counts"]["archetypes"]


def draws(cfg, kind, first, second=None, weight=None, n=4000, seed=5):
    spec = g.Spec("train", 0, "x", kind, first, second, 20, 2020, ("up", "high"), seed)
    out = []
    for k in range(n):
        s = replace(spec, index=k)
        out.append(g.draw_shared_v12(cfg, s, weight, g.rng_for(s)))
    return out


# --- the skill rule ---


@pytest.mark.parametrize("seed", [1, 2, 3, 73301, 99991])
def test_skill_is_never_below_zero_for_any_archetype_or_blend(seed):
    """Property test: 1,500 draws per archetype and per blend pair, for several seeds."""
    for a in ARCHETYPES:
        assert min(d["skill"] for d in draws(G13, "pure", a, n=1500, seed=seed)) >= 0.0
    rng = np.random.default_rng(seed)
    for a, b in combinations(ARCHETYPES, 2):
        w = float(rng.uniform(0.3, 0.7))
        assert min(d["skill"] for d in draws(G13, "blend", a, b, w, n=200, seed=seed)) >= 0.0


def test_a_draw_below_zero_is_clipped_to_exactly_zero_not_redrawn():
    """Clipping: the share at exactly 0 equals P(centre + 0.3 u < 0), the uniform draw u is the
    v1.2 one (no redraw), and the mean stays near the centre (gambler about 0.21, martingale about
    0.13; a redraw would give 0.25 and 0.20)."""
    for a, at_zero, mean in (("gambler", 1 / 6, 0.2083), ("martingale", 1 / 3, 0.1333)):
        d13, d12 = draws(G13, "pure", a), draws(G12, "pure", a)
        s13 = np.array([d["skill"] for d in d13])
        assert [d["skill_u"] for d in d13] == [d["skill_u"] for d in d12]  # same draw, no redraw
        expected = np.maximum(0.0, np.array([d["skill"] for d in d12]))
        assert np.array_equal(s13, expected)
        assert np.mean(s13 == 0.0) == pytest.approx(at_zero, abs=0.02)
        assert s13.mean() == pytest.approx(mean, abs=0.01)


def test_novice_skill_is_exactly_zero_and_its_blend_share_contributes_zero():
    assert G13["skill"]["centre"]["novice"] == 0.0
    assert G13["skill"]["half_width_by_archetype"]["novice"] == 0.0
    assert all(d["skill"] == 0.0 for d in draws(G13, "pure", "novice"))
    for other in ("conservative", "disciplined", "overtrader"):
        w = 0.4  # the other archetype's weight; the novice's is 0.6
        for d in draws(G13, "blend", other, "novice", weight=w, n=1000):  # novice is last
            c, h = G13["skill"]["centre"][other], G13["skill"]["half_width"]
            assert d["skill"] == pytest.approx(max(0.0, w * (c + h * d["skill_u"])), abs=1e-12)


def test_novice_never_peeks(world):
    prereg, market = world
    spec = next(s for s in g.plan_split(prereg, "train") if s.first == "novice")
    t = g.Trader(spec, G13, market, g.rng_for(spec))
    assert t.shared["skill"] == 0.0
    sides = [t._side_v12(100, int(market.prices.t[100]), 30.0, None) for _ in range(4000)]
    assert np.mean(np.array(sides) == 1) == pytest.approx(0.5, abs=0.03)


def test_every_other_value_is_as_v12():
    a, b = dict(G13), dict(G12)
    sa, sb = dict(a.pop("skill")), dict(b.pop("skill"))
    a.pop("generator"), b.pop("generator")
    a["simulation"], b["simulation"] = dict(a["simulation"]), dict(b["simulation"])
    assert a["simulation"].pop("peek") != b["simulation"].pop("peek")  # reworded: no wrong side
    assert a == b  # costs, simulation, sizing, archetypes, labels, ...
    assert sa.pop("clip") == [0.0, 1.0] and sb.pop("clip") == [-1.0, 1.0]
    ca, cb = sa.pop("centre"), sb.pop("centre")
    assert {k: v for k, v in ca.items() if k != "novice"} == {
        k: v for k, v in cb.items() if k != "novice"
    }
    assert set(sa.pop("half_width_by_archetype").values()) == {0.0, 0.3}
    assert sa == sb  # half-width, edge targets, pilot record


# --- determinism, counts and registration ---


@pytest.fixture(scope="module")
def world():
    return v12_world()


def test_v13_simulation_is_deterministic(world):
    prereg, market = world
    for spec in g.plan_split(prereg, "train")[::9][:6]:
        a = g.simulate(spec, G13, prereg, market)
        b = g.simulate(spec, G13, prereg, market)
        assert a.history == b.history and a.label == b.label and a.shared == b.shared
        assert a.shared["skill"] >= 0.0


@pytest.mark.parametrize(("split", "pure", "pairs"), [("train", 700, 108), ("validation", 150, 23),
                                                      ("test", 150, 23)])  # fmt: skip
def test_e3a3_counts_and_candidates_as_preregistered(split, pure, pairs):
    plan = g.plan_split(PRE3, split)
    assert len(plan) == PRE3["counts"]["totals"][split] == 8 * pure + 28 * pairs
    cands = g.plan_candidates(PRE3, split)
    for a in ARCHETYPES:
        assert sum(s.kind == "pure" and s.first == a for s in cands) == math.ceil(1.6 * pure)
    assert PRE3["splits"][split]["seed"] not in (73201, 73202, 73203)


def test_v13_is_registered_and_hashed():
    assert PRE3["preregistration"]["generator_sha256"] == G13_SHA
    assert G13["generator"]["derived_from_sha256"] == G12_SHA
    registry = (ROOT / "docs" / "trader" / "registry.md").read_text(encoding="utf-8")
    assert G13_SHA in registry and PRE3_SHA in registry
    assert file_hash(g.PREREG_E3A3_PATH.read_bytes()) == PRE3_SHA
    assert len(PRE3["figures"]["required"]) == 20


def test_quota_selection_never_receives_a_label_or_a_feature():
    assert set(PRE3["selection"]["reads"]) == quota.FIELDS
    view = quota.view(1, "gambler", 20, "up/high", 2020)
    with pytest.raises(ValueError, match="good"):
        quota.select([dict(view, good=1)], {"gambler": 1})
    with pytest.raises(ValueError, match="f_skill_vs_random"):
        quota.select([dict(view, f_skill_vs_random=0.5)], {"gambler": 1})
    src = (ROOT / "tools" / "trader_synth" / "build_dataset.py").read_text(encoding="utf-8")
    assert 'quota.select([c["view"] for c in cands], need)' in src


def test_readme_holds_no_user_name_in_a_path():
    text = (ROOT / "docs" / "trader" / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"[A-Za-z]:\\Users\\", text)
    assert "C:\\path\\to\\<private-dir>" in text


# --- the dataset ---


def _manifest():
    found = sorted((ROOT / "docs" / "trader" / "datasets").glob("e3a3-*/manifest.json"))
    return json.loads(found[-1].read_text(encoding="utf-8")) if found else None


def test_committed_e3a3_manifest_matches_the_preregistration():
    m = _manifest()
    assert m is not None, "the E3a3 manifest is committed"
    assert m["generator_sha256"] == G13_SHA and m["preregistration_sha256"] == PRE3_SHA
    for split in ("train", "validation", "test"):
        assert m["counts"][split]["traders"] == PRE3["counts"]["totals"][split]
        assert m["candidates"][split]["kept"] == PRE3["counts"]["totals"][split]


@pytest.mark.skipif(not os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"), reason="private data")
def test_private_e3a3_files_match_the_manifest():
    import hashlib

    m = _manifest()
    folder = Path(os.environ["TRADER_ANALYSIS_PRIVATE_DIR"]) / "synthetic" / m["dataset_id"]
    for name, sha in m["files"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha
