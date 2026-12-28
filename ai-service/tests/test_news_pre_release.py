import json
import math
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.news import pre_release as pr
from app.research import news_final as nf
from app.research import news_impact as ni

from .test_news_final import _train

T0 = datetime(2026, 12, 4, 13, 30, tzinfo=UTC)


def _params(train, coverage):
    return {
        "version": "news-b2-v1",
        "b2": nf.b2_params(train),
        "coverage": coverage,
    }


def _cov(nfp=0.58, cpi=0.40):
    return {
        "by_lead": {
            "Nonfarm Payrolls": {
                "coverage": nfp,
                "clusters": 9,
                "inside_45_65": 0.45 <= nfp <= 0.65,
            },
            "CPI m/m": {"coverage": cpi, "clusters": 9, "inside_45_65": 0.45 <= cpi <= 0.65},
        }
    }


def _req(now, events, n=70):
    bars = [
        {"ts": (T0 - timedelta(minutes=n - i)).isoformat(), "close": 4000 + math.sin(i / 5)}
        for i in range(n)
    ]
    return pr.PreReleaseRequest(now=now, events=events, bars=bars)


NFP = {
    "title": "Non-Farm Employment Change",
    "currency": "USD",
    "impact": "High",
    "scheduled_at": T0,
}
UR = {"title": "Unemployment Rate", "currency": "USD", "impact": "High", "scheduled_at": T0}


def test_lead_priority_matches_the_research():
    assert pr.LEAD_PRIORITY == ni.LEAD_PRIORITY
    assert set(pr.FF_TO_MT5.values()) <= set(ni.LEAD_PRIORITY)


def test_b2_params_reproduce_news_models_b2():
    train = _train()
    p = nf.b2_params(train)
    assert set(p["lead_median"]) == set(train.lead.unique())
    q = nf.b2_apply(p, train.lead, train.log_rv_hour)
    assert q.shape == (len(train), 3) and (np.diff(q, axis=1) >= 0).all()


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv("NEWS_B2_ENABLED", raising=False)
    r = pr.pre_release(_req(T0, [NFP]), _params(_train(), _cov()))
    assert r.status == "disabled" and r.clusters == []


def test_not_ready_without_the_2026_coverage(monkeypatch):
    monkeypatch.setenv("NEWS_B2_ENABLED", "true")
    r = pr.pre_release(_req(T0, [NFP]), _params(_train(), None))
    assert r.status == "not_ready" and r.clusters == []


def test_range_in_dollars_matches_b2_apply(monkeypatch):
    monkeypatch.setenv("NEWS_B2_ENABLED", "true")
    train = _train()
    params = _params(train, _cov())
    req = _req(T0, [NFP, UR])
    r = pr.pre_release(req, params)
    (c,) = r.clusters
    assert c.status == "ok" and c.lead == "Nonfarm Payrolls"
    hour = [b.close for b in req.bars if T0 - timedelta(minutes=60) <= b.ts < T0]
    closes = np.array(hour)
    rv = math.log(float((np.diff(np.log(closes)) ** 2).sum()))
    q = nf.b2_apply(params["b2"], ["Nonfarm Payrolls"], [rv])[0]
    assert c.reference_price == pytest.approx(hour[-1])
    assert c.range_usd_q20 == pytest.approx(round(hour[-1] * math.exp(q[0]), 2))
    assert c.range_usd_q20 <= c.range_usd_q50 <= c.range_usd_q80


def test_provisional_before_t0_and_hidden_coverage(monkeypatch):
    monkeypatch.setenv("NEWS_B2_ENABLED", "true")
    params = _params(_train(), _cov())
    early = pr.pre_release(_req(T0 - timedelta(minutes=20), [NFP]), params)
    assert early.clusters[0].status == "provisional"
    cpi = dict(NFP, title="CPI m/m")
    hidden = pr.pre_release(_req(T0, [cpi]), params)
    assert hidden.clusters[0].status == "hidden_coverage"
    assert hidden.clusters[0].range_usd_q50 is None
    other = dict(NFP, title="Some other release")
    assert pr.pre_release(_req(T0, [other]), params).clusters[0].status == "no_lead"
    low = dict(NFP, impact="Medium")
    assert pr.pre_release(_req(T0, [low]), params).clusters == []


def test_cluster_stays_for_the_hour_after_release_with_final_numbers(monkeypatch):
    monkeypatch.setenv("NEWS_B2_ENABLED", "true")
    params = _params(_train(), _cov())
    at_t0 = pr.pre_release(_req(T0, [NFP]), params)
    (c0,) = at_t0.clusters
    assert c0.status == "ok" and c0.released
    later = pr.pre_release(_req(T0 + timedelta(minutes=59), [NFP], n=130), params)
    (c1,) = later.clusters
    assert c1.status == "ok" and c1.released
    assert (c1.range_usd_q20, c1.range_usd_q50, c1.range_usd_q80) == (
        c0.range_usd_q20,
        c0.range_usd_q50,
        c0.range_usd_q80,
    )
    assert pr.pre_release(_req(T0 + timedelta(minutes=60), [NFP]), params).clusters == []
    early = pr.pre_release(_req(T0 - timedelta(minutes=20), [NFP]), params)
    assert not early.clusters[0].released
    assert later.label_ar and at_t0.label


def test_endpoint_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("NEWS_B2_ENABLED", raising=False)
    body = json.loads(_req(T0, [NFP]).model_dump_json())
    r = TestClient(app).post("/v1/news/pre-release", json=body)
    assert r.status_code == 200 and r.json()["status"] == "disabled"


def test_write_b2_params_checks_the_freeze_and_adds_coverage(tmp_path):
    train = _train()
    fp = nf.fingerprint(nf.fit_predict("B2", train, train, sorted(train.lead.unique())))
    freeze = tmp_path / "freeze.json"
    freeze.write_text(json.dumps({"models": {"B2": {"fingerprint_sha256": "0" * 64}}}))
    with pytest.raises(RuntimeError, match="freeze fingerprint"):
        nf.write_b2_params(train, freeze, out=tmp_path / "p.json")
    freeze.write_text(json.dumps({"models": {"B2": {"fingerprint_sha256": fp}}}))
    p = nf.write_b2_params(train, freeze, out=tmp_path / "p.json")
    assert p["coverage"] is None and (tmp_path / "p.json").exists()
    result = tmp_path / "r.json"
    by_lead = {"Nonfarm Payrolls": {"mean": 0.6, "size": 9}, "CPI m/m": {"mean": 0.3, "size": 8}}
    result.write_text(
        json.dumps(
            {
                "b2_display": {
                    "frozen_fingerprint": fp,
                    "coverage": {"overall": 0.5, "by_lead": by_lead},
                }
            }
        )
    )
    p = nf.write_b2_params(train, freeze, result, out=tmp_path / "p.json")
    assert p["coverage"]["by_lead"]["Nonfarm Payrolls"]["inside_45_65"] is True
    assert p["coverage"]["by_lead"]["CPI m/m"]["inside_45_65"] is False


def test_report_renders_the_four_verdicts(tmp_path):
    f = {"difference": -0.002, "ci95": [-0.004, -0.0005], "p_one_sided": 0.01, "p_holm": 0.02}
    f |= {"verdict": "passes"}
    res = {
        "registration": "docs/news/PREREG_E7_FINAL.md",
        "freeze_commit": "9fb3ebb" + "0" * 33,
        "code_commit": "abcdef0" + "0" * 33,
        "D": "2026-11-10",
        "bid_bar_check": {"source": "fxpro_ctrader"},
        "clusters": {"usable_y60": 170, "part2": 150, "sparse_days": 0},
        "part1": {"mean_loss": {"E7_QL": 0.13, "B2": 0.132}, "F1": f, "F2": f},
        "part2": {"mean_loss": {"C_QL": 0.1}, "F3": f, "F4": f, "band_dollars_display": {}},
        "b2_display": {
            "coverage": {"overall": 0.58, "by_lead": {"CPI m/m": {"mean": 0.6, "size": 9}}},
            "leads_outside_45_65": [],
        },
        "serving": "nothing is served without a separate decision from Fadi",
    }
    src = tmp_path / "r.json"
    src.write_text(json.dumps(res))
    text = nf.report(src, tmp_path / "r.md")
    for k in ("F1", "F2", "F3", "F4"):
        assert f"| {k} |" in text
    assert "9fb3ebb" in text and "0.580" in text


def test_dry_run_read_report_and_b2_params_on_synthetic_bars(tmp_path, monkeypatch):
    """The single read end to end on made-up bars: read -> report -> b2-params -> live answer.
    Preflight (git and freeze checks) is covered in test_news_final; here it is stubbed."""
    import pandas as pd

    from app.research import news_e7

    from .test_news_final import _minutes

    rows = [["2014-01-01 00:00", "USD", n, 3, np.nan, np.nan] for n in ni.LEAD_PRIORITY]
    hist = pd.date_range("2025-01-10 13:30", periods=12, freq="28D", tz="UTC")
    rows += [[t, "USD", "Nonfarm Payrolls", 3, 100 + i, 90.0] for i, t in enumerate(hist)]
    t26 = pd.date_range("2026-01-16 13:30", periods=16, freq="14D", tz="UTC")
    rows += [[t, "USD", "Nonfarm Payrolls", 3, 120 + 3 * i, 100.0] for i, t in enumerate(t26)]
    cal = pd.DataFrame(
        rows, columns=["ts_utc", "currency", "event", "importance", "actual", "forecast"]
    )
    cal["ts_utc"] = pd.to_datetime(cal.ts_utc, utc=True, format="mixed")
    mins = pd.concat([_minutes(t - pd.Timedelta(hours=2), 240) for t in t26]).sort_index()
    gvz = pd.Series(15.0, index=pd.bdate_range("2025-06-01", "2026-11-10"))
    table = news_e7.daily_table(gvz, gvz * 0.2 + np.arange(len(gvz)) * 1e-3)
    train = _train().drop(columns="m3")  # u = None: no M3 in train or test
    fp = nf.fingerprint(nf.fit_predict("B2", train, train, sorted(train.lead.unique())))
    freeze = tmp_path / "freeze.json"
    freeze.write_text(json.dumps({"D": "2026-11-10", "models": {"B2": {"fingerprint_sha256": fp}}}))
    monkeypatch.setattr(nf, "training", lambda *a, **k: train)
    monkeypatch.setattr(nf, "preflight", lambda *a, **k: json.loads(freeze.read_text()))
    result = tmp_path / "final_result.json"
    src = {"file": "bars.csv", "sha256": "ab" * 32, "rows": len(mins)}
    res = nf.read(None, cal, table, None, mins, "2026-11-10", None, freeze, result, src)
    assert res["clusters"]["usable_y60"] == 16
    assert json.loads(result.read_text())["bars_source"] == src
    for part, keys in (("part1", ("F1", "F2")), ("part2", ("F3", "F4"))):
        for k in keys:
            assert res[part][k]["verdict"] in (
                "passes",
                "inconclusive (non-pass, MDE above effect)",
            )
    text = nf.report(result, tmp_path / "final_result.md")
    assert "| F4 |" in text
    assert "ab" * 32 in text
    params = nf.write_b2_params(train, freeze, result, out=tmp_path / "p.json")
    assert "Nonfarm Payrolls" in params["coverage"]["by_lead"]
    monkeypatch.setenv("NEWS_B2_ENABLED", "true")
    nfp = params["coverage"]["by_lead"]["Nonfarm Payrolls"]
    answer = pr.pre_release(_req(T0, [NFP]), params)
    assert answer.clusters[0].status == ("ok" if nfp["inside_45_65"] else "hidden_coverage")
