"""Steps E4b and E4c (preregistrations E4b-final-v1 and E4c-corrections-v1): the probability
floor, Layer B with its intercept offset, the final score with its grade and bootstrap band (the
short-history rule), and report schema v3.

No score, type or band of a demo fixture or the real trader is printed or asserted (that is
step E8); the demo fixtures are used for the schema, determinism and timing only.
"""

import hashlib
import inspect
import json
import os
import random
import shutil
import time
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

from app.trader import classifier as rt
from app.trader import final_score as fs
from app.trader.analysis import Sources, validate_report
from app.trader.engine import bootstrap as B
from app.trader.engine import evaluate
from app.trader.engine.config import default_engine_config
from app.trader.engine.report_v3 import VALIDATION_STATUS, analyse_v3_report
from app.trader.news import load_calendar
from tests.trader import synthetic as S
from tests.trader.timing import assert_within

ROOT = Path(__file__).resolve().parents[2]
SCORE_V3_SHA256 = "20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e"
PREREG_E4B_SHA256 = "45cebe46df6842c740f4de25ee40c20fb159682e10128fa1359384ff0302876c"
E4A_RUNTIME_SHA256 = "48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b"
PREREG_E4C_SHA256 = "e81b3080827a45a6233b8853064b69e49868334303e101cfec9e23dfd413713b"
UNCORRECTED_LAYER_B_SHA256 = "922e0ed10c33d23bed412ae15e0a4086bf1b42768080ab1fd2285110e1c929e6"


def made_up_trades(n: int, seed: int = 3) -> list:
    """``n`` GOLD trades on weekdays from 2026-03-02, a few a day, with random results."""
    rng = random.Random(seed)
    trades, day, k = [], 0, 0
    while len(trades) < n:
        if (S.START + timedelta(days=day)).weekday() < 5:
            for j in range(rng.randint(1, 5)):
                if len(trades) == n:
                    break
                start = day * 1440 + 60 * j + rng.randint(0, 40)
                side = rng.choice(["buy", "sell"])
                sl_gap = rng.choice([5.0, 10.0, 15.0])
                entry = 3700.0
                sl = entry - sl_gap if side == "buy" else entry + sl_gap
                tp = entry + 2 * sl_gap if side == "buy" else entry - 2 * sl_gap
                trades.append(S.T(open=start, close=start + rng.randint(5, 50),
                                  pnl=rng.uniform(-sl_gap, 2 * sl_gap), side=side,
                                  lots=rng.choice([0.01, 0.02, 0.05]), entry=entry, sl=sl,
                                  tp=tp))  # fmt: skip
                k += 1
        day += 1
    return trades


@pytest.fixture(scope="module")
def sources():
    return Sources(None, load_calendar(), "none")


def config():
    from app.trader import api

    return api.config()


# --- A1: the floor -------------------------------------------------------------------------------


def test_the_floor_removes_zeros_and_keeps_rows_summing_to_one():
    p = np.array([[0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0], [0.3, 0.2, 0.1, 0.1, 0.1, 0.1, 0.05,
                                                            0.05]])  # fmt: skip
    q = fs.floor_probabilities(p)
    assert np.allclose(q.sum(axis=1), 1.0)
    assert (q > 0).all() and q[0].min() == pytest.approx(0.005 / 1.035)
    assert np.allclose(q[1], p[1])  # nothing below the floor: unchanged
    assert fs.FLOOR == rt.FLOOR == 0.005


def test_the_classifier_output_is_floored():
    out = rt.TraderClassifier.load().classify({"no_sl_rate": 1.0, "style": "scalper"}, trades=40)
    values = np.array(list(out["probabilities"].values()))
    assert abs(values.sum() - 1.0) < 1e-12 and values.min() > 0.004


# --- A6: final score and grade --------------------------------------------------------------------


@pytest.mark.parametrize(
    "a, b, final, letter",
    [(100, 100, 100, "A"), (80, 80, 80, "A"), (79.98, 80, 79.99, "B"), (65, 65, 65, "B"),
     (64.98, 65, 64.99, "C"), (50, 50, 50, "C"), (49.98, 50, 49.99, "D"), (35, 35, 35, "D"),
     (34.98, 35, 34.99, "E"), (0, 0, 0, "E")],
)  # fmt: skip
def test_the_final_score_formula_and_grades(a, b, final, letter):
    assert fs.combine(a, b) == pytest.approx(final)
    assert fs.grade(fs.combine(a, b)) == letter
    assert fs.combine(None, 50) is None and fs.grade(None) is None


# --- Layer B -------------------------------------------------------------------------------------


def test_layer_b_inputs_exclude_detectors_layer_a_and_classifier_outputs():
    spec = json.loads((rt.MODELS_DIR / "layer_b_logistic.json").read_text(encoding="utf-8"))
    assert spec["inputs"] == rt.input_columns() and len(spec["coef"]) == 94
    for name in spec["inputs"]:
        assert not name.startswith(("d_", "rule_", "cap_", "p_", "prob")), name
        assert name.split("__")[0].split("=")[0] in (*rt.NUMERIC, *rt.CATEGORICAL), name
    for word in ("edge_pvalue", "skill_vs_random", "score", "conservative", "martingale_flag"):
        assert not any(n == word or n.startswith(word + "_") for n in spec["inputs"]), word


def test_layer_b_hashes_are_verified_at_load(tmp_path):
    folder = tmp_path / "models"
    shutil.copytree(rt.MODELS_DIR, folder)
    model = fs.LayerB.load(folder)
    assert 0 < model.p_good({"win_rate": 0.5}) < 1
    target = folder / "layer_b_logistic.json"
    original = target.read_bytes()
    target.write_bytes(original[:-1] + b" \n")
    with pytest.raises(rt.ModelIntegrityError):
        fs.LayerB.load(folder)
    target.write_bytes(original)
    (folder / "layer_b_runtime.json").write_text("{}", encoding="utf-8")
    with pytest.raises(rt.ModelIntegrityError):
        fs.LayerB.load(folder)


def test_layer_b_numpy_equals_scikit_learn_and_preprocessing_stays_in_the_fold():
    pytest.importorskip("sklearn")
    from tools.trader_synth import layer_b as L

    prereg = L.load_prereg()
    rng = np.random.default_rng(0)
    x = rng.normal(size=(300, 94))
    x[rng.random(x.shape) < 0.1] = np.nan
    x[:, 42:] = np.nan_to_num(x[:, 42:]) > 0  # indicators and one-hot are 0/1
    y = (np.nan_to_num(x[:, 0]) + rng.normal(size=300) > 0).astype(int)
    train = np.arange(200)
    fitted = L.fit_logistic(x, y, train, 0.1, prereg)
    assert (fitted["audit"]["prep_rows"] == train).all()
    held = x[200:]
    shifted = held.copy()
    shifted[:, 0] += 1e6  # the held-out rows cannot move the fitted preprocessing
    assert np.allclose(L.fit_logistic(np.vstack([x[:200], shifted]), y, train, 0.1,
                                      prereg)["prep"].mean, fitted["prep"].mean)  # fmt: skip
    from app.trader.inference import Logistic

    model = Logistic(L.export_logistic(fitted))
    assert np.max(np.abs(model.predict_proba(x) - L.predict_logistic(fitted, x))) < 1e-9


def test_the_layer_b_tool_never_opens_the_test_split():
    from tools.trader_synth import layer_b as L

    source = inspect.getsource(L)
    assert "read_parquet" not in source  # every table goes through C.read_table
    with pytest.raises(PermissionError):
        L.C.read_table(Path("."), "test", "traders")


def test_the_registered_files_are_unchanged():
    from app.trader.engine.config import DEFAULT_PATH, file_hash

    assert file_hash(DEFAULT_PATH.read_bytes()) == SCORE_V3_SHA256
    raw = (ROOT / "tools/trader_synth/config/preregistration_E4b.toml").read_bytes()
    assert hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() == PREREG_E4B_SHA256
    assert rt.RUNTIME_MANIFEST_SHA256 == E4A_RUNTIME_SHA256
    assert rt.sha256_file(rt.MODELS_DIR / "manifest.json") == rt.MANIFEST_SHA256
    runtime = json.loads((rt.MODELS_DIR / "layer_b_runtime.json").read_text(encoding="utf-8"))
    assert runtime["preregistration_sha256"] == PREREG_E4B_SHA256
    raw = (ROOT / "tools/trader_synth/config/preregistration_E4c.toml").read_bytes()
    assert hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() == PREREG_E4C_SHA256
    assert runtime["correction"]["preregistration_sha256"] == PREREG_E4C_SHA256
    assert runtime["correction"]["uncorrected_model_sha256"] == UNCORRECTED_LAYER_B_SHA256


# --- E4c A1: the intercept offset ----------------------------------------------------------------


def served_spec() -> dict:
    return json.loads((rt.MODELS_DIR / "layer_b_logistic.json").read_text(encoding="utf-8"))


def test_only_the_offset_was_added_to_layer_b():
    """Coefficients, intercept and preprocessing are byte for byte the registered layer-b-v1;
    the served file adds the offset and its fit record, nothing else."""
    spec = served_spec()
    offset = spec.pop("intercept_offset")
    assert set(spec.pop("intercept_offset_fit")) >= {"preregistration", "rows", "label"}
    body = json.dumps(spec, sort_keys=True, separators=(",", ":")) + "\n"
    assert hashlib.sha256(body.encode("utf-8")).hexdigest() == UNCORRECTED_LAYER_B_SHA256
    assert 0 < offset < 2  # a single upward shift (the model under-predicted after the break)


def test_the_offset_is_read_from_the_served_json():
    from app.trader.inference import Logistic

    spec = served_spec()
    model = fs.LayerB.load().model
    assert model.offset == spec["intercept_offset"]
    plain = Logistic({k: v for k, v in spec.items() if k != "intercept_offset"})
    assert plain.offset == 0.0
    x = np.zeros((3, len(spec["coef"])))
    shifted = np.log(model.predict_proba(x) / (1 - model.predict_proba(x)))
    base = np.log(plain.predict_proba(x) / (1 - plain.predict_proba(x)))
    assert np.allclose(shifted - base, spec["intercept_offset"], atol=1e-9)


def test_the_offset_fit_is_maximum_likelihood():
    from tools.trader_synth.e4c import fit_offset

    rng = np.random.default_rng(5)
    d = rng.normal(size=2000)
    y = (rng.random(2000) < 1 / (1 + np.exp(-(d + 0.7)))).astype(float)
    offset, _ = fit_offset(d, y)
    p = 1 / (1 + np.exp(-(d + offset)))
    assert abs((y - p).sum()) < 1e-8 and abs(offset - 0.7) < 0.15  # score equation is zero


def test_the_e4c_tool_never_opens_the_test_split():
    from tools.trader_synth import e4c

    source = inspect.getsource(e4c)
    assert '"test"' not in source and "'test'" not in source
    assert 'LB.load(private, "validation")' in source
    assert "read_table" not in source
    e4c.load_prereg()  # hash-checked


# --- A7: the bootstrap ---------------------------------------------------------------------------


def history_of(trades):
    from app.trader.engine.convert import from_report
    from app.trader.ledger import build_ledger
    from app.trader.rules.context import build_context

    parsed = S.report(trades)
    ledger = build_ledger(parsed, S.CONFIG, None)
    return from_report(parsed, ledger, build_context(parsed, ledger, S.CONFIG))


def test_resamples_keep_the_day_slots_and_move_days_by_whole_weeks():
    h = history_of(made_up_trades(120))
    days, blocks = B.day_slots(h)
    for moved, origin, _ in B.resample_histories(h, 5, seed=11):
        moved_days = sorted({t.open_time.date() for t in moved.trades})
        assert set(moved_days) <= set(days)
        by_id = {t.trade_id: t for t in h.trades}
        for t in moved.trades:
            src = by_id[origin[t.trade_id]]
            shift = t.open_time - src.open_time
            assert shift.days % 7 == 0 and shift.seconds == 0
            assert t.open_time.weekday() == src.open_time.weekday()
            assert t.close_time - t.open_time == src.close_time - src.open_time
        assert moved.starting_balance == h.starting_balance


def test_the_bootstrap_is_deterministic_with_a_fixed_seed():
    h = history_of(made_up_trades(80))
    cfg = default_engine_config()
    ev = evaluate(h, None, load_calendar(), cfg)
    layer_b = fs.LayerB.load()
    a = B.resample_scores(ev, cfg, fs.scorer(cfg, layer_b), 40, 7)
    b = B.resample_scores(ev, cfg, fs.scorer(cfg, layer_b), 40, 7)
    c = B.resample_scores(ev, cfg, fs.scorer(cfg, layer_b), 40, 8)
    assert a == b and a != c and len(a) == 40
    band = fs.score_band(ev, cfg, layer_b, 40, 7)
    assert band.low <= band.high and band.used == 40


def test_skill_vs_random_fast_keeps_the_definition():
    """Same definition as the engine's: on a history where every copy ties or loses, both say
    1.0; with balanced moves both are near the middle."""
    h = history_of(made_up_trades(200))
    cfg = default_engine_config()
    rng = np.random.default_rng(1)
    fast = B.skill_vs_random_fast(h.trades, h, cfg.features, rng).value
    ev = evaluate(h, None, load_calendar(), cfg)
    assert abs(fast - ev.features["skill_vs_random"].value) < 0.06


# --- schema v3 through the engine ----------------------------------------------------------------


def test_below_ten_trades_there_is_no_score(sources):
    report = analyse_v3_report(S.report(made_up_trades(9)), sources, config())
    assert validate_report(report, "3") == []
    scores = report["scores"]
    assert (
        scores["final_score"]["status"] == "not_scored" and scores["final_score"]["value"] is None
    )
    assert scores["final_score"]["band"] is None and scores["final_score"]["grade"] is None
    assert scores["outcome_score"]["value"] is None and scores["confidence"] is None
    assert report["trader_type"]["status"] == "insufficient_history"
    assert report["trader_type"]["probabilities"] is None


def test_every_detector_carries_its_validation_status_from_the_model_card(sources):
    card = (ROOT / "docs/trader/model_card_detectors.md").read_text(encoding="utf-8")
    for name, (status, _) in VALIDATION_STATUS.items():
        row = next(line for line in card.splitlines() if line.startswith(f"| {name} |"))
        assert status in row.replace("*", ""), name
    report = analyse_v3_report(S.report(made_up_trades(40)), sources, config())
    assert validate_report(report, "3") == []
    assert {k: v["validation_status"] for k, v in report["detectors"].items()} == {
        k: v[0] for k, v in VALIDATION_STATUS.items()}  # fmt: skip


def test_an_878_trade_history_with_its_bootstrap_fits_the_time(sources):
    """Timing only (no score shown): an 878-trade made-up report, parsed, through schema v3,
    without candles (the route's default source), plus its 500-resample bootstrap. Since step
    E8a2 the report withholds the outcome without prices and skips the band, so the bootstrap is
    timed on its own and added."""
    from app.trader.engine.report import analyse_v2_report
    from app.trader.engine.report_v3 import models

    parsed = S.report(made_up_trades(878))
    started = time.perf_counter()
    report = analyse_v3_report(parsed, sources, config())
    captured: dict = {}
    analyse_v2_report(parsed, sources, config(), capture=captured)
    band = fs.score_band(captured["evaluation"], captured["config"], models()[1], 500,
                         fs.BOOTSTRAP_SEED)  # fmt: skip
    elapsed = time.perf_counter() - started
    assert report["features"]["input"]["closed_trades"] == 878
    assert report["scores"]["final_score"]["status"] == "withheld"
    assert report["scores"]["final_score"]["band"] is None and band.resamples == 500
    print(f"\n878 trades, schema v3 and 500 resamples, no candles: {elapsed:.2f} s")
    limit = config().upload["time_budget_seconds"] / 2
    assert_within(elapsed, limit, "an 878-trade report with its bootstrap")


@pytest.mark.skipif(not os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"), reason="private data")
def test_an_878_trade_synthetic_history_with_prices_fits_the_time():
    """Timing only: a synthetic training trader's trades repeated in later weeks to 878 trades,
    with the FxPro prices; evaluate plus 500 resamples."""
    from dataclasses import replace

    from app.trader.engine import normalise
    from tools.trader_synth import calibrate_detectors as cd
    from tools.trader_synth import classifier as C
    from tools.trader_synth.generator import history_from_trades

    private = Path(os.environ["TRADER_ANALYSIS_PRIVATE_DIR"])
    C.init_worker(str(private), "train")
    _, jobs = C.jobs_for(C.dataset_dir(private), "train")
    _, balance, rows, _ = max(jobs, key=lambda j: (len(j[2]), j[0]))
    h = history_from_trades(rows, balance, cd.CTX["prices"], cd.CTX["gcfg"])
    shift = timedelta(weeks=(h.trades[-1].close_time - h.trades[0].open_time).days // 7 + 1)
    trades = [replace(t, trade_id=f"{t.trade_id}-{r}", open_time=t.open_time + shift * r,
                      close_time=t.close_time + shift * r, open_utc=t.open_utc + shift * r,
                      close_utc=t.close_utc + shift * r)
              for r in range(3) for t in h.trades][:878]  # fmt: skip
    big = normalise(trades, currency=h.currency, contract_size=h.contract_size,
                    starting_balance=h.starting_balance)  # fmt: skip
    cfg = cd.CTX["v3"]
    started = time.perf_counter()
    ev = evaluate(big, cd.CTX["prices"], cd.CTX["calendar"], cfg)
    priced = time.perf_counter()
    band = fs.score_band(ev, cfg, fs.LayerB.load())
    done = time.perf_counter()
    assert band.used == 500
    print(f"\n878 synthetic trades with prices: evaluate {priced - started:.2f} s, "
          f"500 resamples {done - priced:.2f} s")  # fmt: skip
    assert_within(done - priced, 20.0, "500 resamples of 878 synthetic trades with prices")


def days_history(days: int, per_day: int = 4):
    """``days`` consecutive weekdays from S.START with ``per_day`` trades each."""
    trades, d = [], 0
    while len({x.open // 1440 for x in trades}) < days:
        if (S.START + timedelta(days=d)).weekday() < 5:
            trades += [S.T(open=d * 1440 + 60 * j, close=d * 1440 + 60 * j + 20,
                           pnl=(-1) ** (j + d) * (2.0 + j)) for j in range(per_day)]  # fmt: skip
        d += 1
    return history_of(trades)


def test_the_band_rule_for_short_histories():
    """E4c A2: under 3 trading days no band; one trading day on some weekday -> days pooled; two
    or more on every weekday present -> weekday-matched days."""
    cfg = default_engine_config()
    layer_b = fs.LayerB.load()
    h2 = days_history(2, per_day=6)
    none = fs.score_band(evaluate(h2, None, load_calendar(), cfg), cfg, layer_b, 30, 7)
    assert (none.low, none.high, none.method) == (None, None, None)
    assert none.reason == B.TOO_FEW_DAYS == "too_few_trading_days"
    h5 = days_history(5)  # Monday to Friday once each
    days, _ = B.day_slots(h5)
    assert B.method_for(days) == "pooled"
    band = fs.score_band(evaluate(h5, None, load_calendar(), cfg), cfg, layer_b, 60, 7)
    assert band.method == "pooled" and band.reason is None and band.high - band.low > 1.0
    draws = B.draw_days(days, 200, 3, "pooled")
    weekdays = {days[j].weekday() != days[k].weekday() for row in draws for k, j in enumerate(row)}
    assert True in weekdays  # a slot can be filled by a day of another weekday
    h10 = days_history(10)  # every weekday twice
    assert B.method_for(B.day_slots(h10)[0]) == "weekday"


def test_the_pooled_bootstrap_is_deterministic_with_a_fixed_seed():
    h = days_history(6)
    cfg = default_engine_config()
    ev = evaluate(h, None, load_calendar(), cfg)
    fn = fs.scorer(cfg, fs.LayerB.load())
    a = B.resample_scores(ev, cfg, fn, 40, 7, "pooled")
    b = B.resample_scores(ev, cfg, fn, 40, 7, "pooled")
    c = B.resample_scores(ev, cfg, fn, 40, 8, "pooled")
    assert a == b and a != c
    assert (B.draw_days(B.day_slots(h)[0], 50, 7, "pooled")
            == B.draw_days(B.day_slots(h)[0], 50, 7, "pooled")).all()  # fmt: skip
