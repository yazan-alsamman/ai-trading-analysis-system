"""The committed feature dictionary and the embargo it implies."""

from datetime import timedelta

from ml import ROOT
from ml.features import spec
from tests.ml_support import CONFIG

DOC = ROOT / "docs" / "features.md"


def test_the_committed_dictionary_is_the_generated_one():
    assert DOC.read_text(encoding="utf-8").replace("\r\n", "\n").strip() == (
        spec.render_dictionary(CONFIG).strip()
    ), "run: python -m ml.features.spec > docs/features.md"


def test_the_dictionary_holds_no_data_and_every_feature_is_described():
    text = DOC.read_text(encoding="utf-8")
    for d in spec.feature_defs(CONFIG):
        assert f"`{d.name}`" in text and d.definition
    assert "TRADER_ANALYSIS" not in text


def test_the_embargo_is_the_longest_label_window_plus_the_longest_look_back():
    need = spec.required_embargo_hours(CONFIG)
    assert CONFIG.raw["embargo"]["longest_feature_lookback_hours"] == need  # not stale, not more
    span = max(CONFIG.window_span(h) for h in CONFIG.horizons.values())
    assert span == timedelta(hours=9)  # 8 h barrier + the daily break
    assert CONFIG.embargo == span + timedelta(hours=need)
    assert spec.longest_lookback_minutes(CONFIG) == 3 * CONFIG.context["ema_period"] * 240
