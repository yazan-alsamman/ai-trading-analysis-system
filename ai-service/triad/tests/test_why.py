"""SHAP 'why' objects (src/tsr/live/why.py): exact additivity, ordering, size, and never raising."""
import json

import numpy as np
import pandas as pd
import pytest

lgb = pytest.importorskip("lightgbm")
from tsr.live import why as W  # noqa: E402


def _data(n=600, seed=0):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"side": rng.choice([1, -1], n), "trend_h1": rng.normal(size=n), "mom_60": rng.normal(size=n),
                      "spread_rel": rng.lognormal(size=n), "lgroup": rng.integers(-1, 5, n)})
    y = 0.5 * X.trend_h1 * X.side - 0.2 * X.spread_rel + rng.normal(scale=0.3, size=n)
    return X, y


def test_trend_why_is_exact_and_sorted():
    X, y = _data()
    models = [lgb.LGBMRegressor(n_estimators=30, num_leaves=7, random_state=s, verbose=-1).fit(X, y) for s in (0, 1, 2)]
    row = X.iloc[[5]]
    score = float(np.mean([m.predict(row) for m in models]))
    w = W.why_trend(models, row, score, threshold=0.1, month="2026-12")
    assert "error" not in w
    assert w["raw_score"] == pytest.approx(score, abs=1e-4)                     # base + Σ shap = the brain's score
    assert w["base_value"] + w["sum_for"] + w["sum_against"] == pytest.approx(score, abs=1e-3)
    shaps = [abs(f["shap"]) for f in w["factors"]]
    assert shaps == sorted(shaps, reverse=True) and len(w["factors"]) == X.shape[1]
    assert {f["feature"] for f in w["factors"]} == set(X.columns)
    assert all("meaning" in f for f in w["factors"] if f["top"])
    side = next(f for f in w["factors"] if f["feature"] == "side")
    assert side["value_text"] in ("buy", "sell")
    json.dumps(w)                                                             # serialisable for the push outbox


def test_levels_why_log_odds_matches_probability():
    X, y = _data(seed=1)
    m = lgb.LGBMClassifier(n_estimators=30, num_leaves=7, verbose=-1).fit(X, (y > 0).astype(int))
    p = m.predict_proba(X)[:, 1]
    C = W.contributions(m, X)
    w = W.why_levels(m, X, 7, float(p[7]), thr5=0.6, contrib=C)
    assert w["output"] == "log_odds" and w["prob"] == pytest.approx(p[7], abs=1e-4)


def test_why_never_raises():
    X, _ = _data()
    w = W.why_trend([object()], X.iloc[[0]], 0.0, 0.0)
    assert w["schema"] == W.SCHEMA and "error" in w


def test_every_live_feature_has_a_meaning():
    from tsr import intra5, intraf
    lv = ["group", "side", "hour", "dow", "mins", "vol_regime", "m1_vs_h1_atr", "h1_vs_d1_atr", "day_range_rel", "day_move",
          "prev_day_ret", "trend_h1", "trend_h4", "slope_h4", "break_strength", "break_body", "tickvol_rel", "spread_rel",
          "breaks_before", "mom_15", "mom_60", "mom_240", "pos_in_prev_day", "room"]
    missing = [f for f in set(intra5.FEAT) | set(intraf.FEAT) | set(lv) if f not in W.FEATURES or f not in W.FEATURES_AR]
    assert not missing, missing


def test_near_miss_event_shape_and_id():
    from tsr.live import push
    X, y = _data(seed=2)
    models = [lgb.LGBMRegressor(n_estimators=20, num_leaves=7, random_state=s, verbose=-1).fit(X, y) for s in (0, 1, 2)]
    full = W.build(X.iloc[3], W.contributions(models, X.iloc[[3]])[0], brain="TREND", output="expected_net_R",
                   score=0.05, threshold=0.4, top_k=2)
    d = W.near_miss("TREND", -1, 0.05, 0.4, 2650.4, full, {"ctype": 0})
    assert d["side"] == "sell" and d["gap"] == pytest.approx(-0.35) and d["reason"] == "below threshold"
    assert all(f["top"] for f in d["why"]["factors"]) and len(d["why"]["factors"]) == 2 < len(full["factors"])
    ev = push.candidate_event("TREND", pd.Timestamp("2026-12-01 14:03", tz="UTC"), d)
    assert ev["type"] == "candidate_scored" and ev["event_id"] == "triad-trend-cand-202612011403"
    assert ev["setup_id"] is None and ev["ts"] == "2026-12-01T14:03:00Z"
    json.dumps(ev)
