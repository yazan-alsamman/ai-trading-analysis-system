"""Step E6 tool (tools/trader_synth/e6.py) on hand-made inputs; no private data, no network."""

import pytest

from tests.trader.test_e6_figures import table
from tests.trader.test_narrative import ALL_RULES
from tools.trader_synth import e6


def test_offline_aggregates_count_groups_rules_and_reasons():
    agg = e6.offline_aggregates(table())
    assert set(agg["groups"]) == {"with_prices_en", "with_prices_ar", "without_prices_en",
                                  "without_prices_ar"}  # fmt: skip
    g = agg["groups"]["with_prices_en"]
    assert (g["histories"], g["passed"], g["pass_rate"]) == (6, 5, 0.8333)
    assert g["rules"]["A3.band"] == 6 and g["words"]["max"] == 125
    assert agg["reasons"] == {"missing_band": 4}
    assert set(agg["rules_not_reached"]) == ALL_RULES - {"A2.strength_axis", "A3.withheld",
                                                         "A3.band", "A3.closing"}  # fmt: skip
    assert "t0" not in str(agg)


def test_the_equality_check_needs_the_e8a2_mapper(tmp_path):
    # two file names: rewriting one file with a same-size text in the same second can leave a stale
    # .pyc that Python still accepts (mtime in whole seconds + size), as seen on the Linux CI runner
    wrong = tmp_path / "report_v3_wrong.py"
    wrong.write_text('ENGINE_VERSION = "trader-eval/0.6.2"\n', encoding="utf-8")
    with pytest.raises(AssertionError):
        e6.load_old(str(wrong))
    right = tmp_path / "report_v3_right.py"
    right.write_text('ENGINE_VERSION = "trader-eval/0.6.3"\n', encoding="utf-8")
    assert e6.load_old(str(right)).ENGINE_VERSION == "trader-eval/0.6.3"


def test_the_offline_sample_is_fixed():
    assert (e6.SAMPLE_SEED, e6.N_SAMPLE, e6.LANGS) == (60006, 200, ("en", "ar"))
