import json

import numpy as np
import pandas as pd
import pytest

from app.research import news_final as nf
from app.research import news_impact as ni
from app.research import news_shadow as ns
from tests.test_news_final import _minutes, _train


def _setup():
    """Calendar, bars and training rows with 12 NFP clusters after SHADOW_FROM."""
    from app.research import news_e7

    rows = [["2014-01-01 00:00", "USD", n, 3, np.nan, np.nan] for n in ni.LEAD_PRIORITY]
    hist = pd.date_range("2025-01-10 13:30", periods=12, freq="28D", tz="UTC")
    rows += [[t, "USD", "Nonfarm Payrolls", 3, 100 + i, 90.0] for i, t in enumerate(hist)]
    t26 = pd.date_range("2026-11-13 13:30", periods=12, freq="3D", tz="UTC")
    rows += [[t, "USD", "Nonfarm Payrolls", 3, 120 + 3 * i, 100.0] for i, t in enumerate(t26)]
    cal = pd.DataFrame(
        rows, columns=["ts_utc", "currency", "event", "importance", "actual", "forecast"]
    )
    cal["ts_utc"] = pd.to_datetime(cal.ts_utc, utc=True, format="mixed")
    mins = pd.concat([_minutes(t - pd.Timedelta(hours=2), 240) for t in t26]).sort_index()
    mins["received_at"] = mins.index + pd.Timedelta(seconds=65)
    gvz = pd.Series(15.0, index=pd.bdate_range("2025-06-01", "2026-12-31"))
    table = news_e7.daily_table(gvz, gvz * 0.2 + np.arange(len(gvz)) * 1e-3)
    return cal, mins, table, t26


def _rows(cal, mins, table):
    train = _train()
    d = (mins.index.max() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    test = nf.test_frame(mins, cal, train, table, None, d, spread_rule=True).assign(m3=0.0)
    return ns.rows_for(
        train.assign(m3=0.0), test, ni.clusters(cal), mins, ns.live_mask(mins), mins.index.max()
    )


def test_live_mask_needs_a_spread_and_a_prompt_arrival():
    m = _minutes("2026-11-20 13:00", 5)
    m["received_at"] = m.index + pd.Timedelta(seconds=70)
    m.loc[m.index[1], "spread"] = np.nan  # backfilled history bar
    m.loc[m.index[3], "received_at"] = m.index[3] + pd.Timedelta(minutes=10)  # late
    assert ns.live_mask(m).tolist() == [True, False, True, False, True]


def test_rows_score_live_clusters_and_skip_backfill_without_prices():
    cal, mins, table, t26 = _setup()
    mins.loc[t26[0] + pd.Timedelta(minutes=10), "spread"] = np.nan  # one backfilled bar
    rows = _rows(cal, mins, table)
    assert len(rows) == len(t26) and rows.t0.min() >= ns.SHADOW_FROM
    first = rows.set_index("t0").loc[t26[0]]
    assert first.status == "skipped" and first.reason.startswith("backfill")
    scored = rows[rows.status.eq("scored")]
    assert len(scored) > 0
    for m in ("C_QL", "BC"):
        assert scored[f"{m}_q20"].le(scored[f"{m}_q80"]).all()
        assert scored[f"{m}_width_usd"].gt(0).all()
    assert not {"open", "high", "low", "close", "P"} & set(rows.columns)  # no prices logged


def test_append_only_and_restart_rule(tmp_path):
    t = pd.date_range("2026-11-12 13:30", periods=4, freq="1D", tz="UTC")
    new = pd.DataFrame({"t0": t, "status": ["scored", "skipped", "scored", "scored"]})
    rows, runs = tmp_path / "rows.csv", tmp_path / "runs.csv"
    assert ns.append(new.iloc[:2], {"research_tree": "a"}, rows, runs) == 2
    assert ns.append(new, {"research_tree": "a"}, rows, runs) == 2  # only the later clusters
    assert len(pd.read_csv(rows)) == 4 and pd.read_csv(runs).new_rows.tolist() == [2, 2]
    with pytest.raises(RuntimeError, match="restart rule"):
        ns.append(new, {"research_tree": "b"}, rows, runs)


def test_check_models_refuses_a_changed_fit(tmp_path):
    train = _train()
    p2 = nf.part2_rows(train)
    fps = {}
    for m in ns.MODELS:
        rows = p2 if m in nf.P2_MODELS else train
        fps[m] = nf.fingerprint(nf.fit_predict(m, rows, rows, sorted(train.lead.unique())))
    rec = {"models": {m: {"fingerprint_sha256": v} for m, v in fps.items()}}
    path = tmp_path / "freeze.json"
    path.write_text(json.dumps(rec))
    assert ns.check_models(train, path) == fps
    rec["models"]["BC"]["fingerprint_sha256"] = "0" * 64
    path.write_text(json.dumps(rec))
    with pytest.raises(RuntimeError, match="BC"):
        ns.check_models(train, path)


def test_clopper_pearson_and_check_verdict(tmp_path):
    lo, hi = ns.clopper_pearson(18, 30)
    assert lo == pytest.approx(0.406, abs=1e-3) and hi == pytest.approx(0.773, abs=1e-3)
    assert ns.clopper_pearson(0, 10)[0] == 0.0 and ns.clopper_pearson(10, 10)[1] == 1.0
    rng = np.random.default_rng(1)
    n = 32
    rows = pd.DataFrame(
        {
            "t0": pd.date_range("2026-11-12 13:30", periods=n, freq="1D", tz="UTC"),
            "status": "scored",
            "reason": "",
            "C_QL_covered": rng.random(n) < 0.6,
            "C_QL_loss": rng.normal(0.11, 0.02, n),
            "BC_loss": rng.normal(0.15, 0.02, n),
            "E1_QL_loss": rng.normal(0.13, 0.02, n),
            "E1_QL_covered": True,
        }
    )
    path = tmp_path / "rows.csv"
    rows.to_csv(path, index=False)
    res = ns.check(path, tmp_path / "check.md")
    assert res["ready"] and res["verdict"] == "pass"
    assert res["c_minus_bc"]["mean"] < 0
    assert "Verdict: pass" in (tmp_path / "check.md").read_text(encoding="utf-8")
    rows.iloc[:10].to_csv(path, index=False)
    res = ns.check(path, tmp_path / "check.md")
    assert not res["ready"] and "verdict" not in res
