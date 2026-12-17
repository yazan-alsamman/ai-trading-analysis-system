import json

import numpy as np
import pandas as pd
import pytest

from app.research import news_final as nf
from app.research import news_impact as ni
from app.research import news_models as nm


def _minutes(start, n, spread=0.3, source="fxpro_ctrader"):
    idx = pd.date_range(start, periods=n, freq="1min", tz="UTC")
    c = 2000.0 + np.sin(np.arange(n) / 30)
    return pd.DataFrame(
        {
            "open": c,
            "high": c + 0.5,
            "low": c - 0.5,
            "close": c,
            "spread": spread,
            "source": source,
        },
        index=pd.DatetimeIndex(idx, name="ts_utc"),
    )


def _train(n=240, seed=0):
    """A synthetic usable training frame with every column the six models read."""
    rng = np.random.default_rng(seed)
    t0 = pd.date_range("2012-01-03 13:30", periods=n, freq="7D", tz="UTC")
    f = pd.DataFrame({"t0": t0, "lead": rng.choice(["Nonfarm Payrolls", "CPI m/m", "GDP q/q"], n)})
    for c in nm.NUMERIC + nm.E7_COLS + nm.Z_COLS + nm.C_COLS + ["m3"]:
        f[c] = rng.normal(size=n)
    for c in (
        "no_history",
        "z_missing",
        "c_available",
        "gvz_missing",
        "ust2y_missing",
        "lead_absz_missing",
    ):
        f[c] = 0.0
    f["c_available"] = 1.0
    f["y60"] = -6 + 0.3 * f.log_rv_hour + rng.normal(scale=0.3, size=n)
    f["y_e4"] = f.y60 + 0.5 * f.c_log_range5 + rng.normal(scale=0.2, size=n)
    return f


def test_refit_is_deterministic_and_covers_six_models():
    t = _train()
    a, b = nf.refit(t), nf.refit(t)
    assert set(a) == {*nf.P1_MODELS, *nf.P2_MODELS}
    assert all(a[k]["fingerprint_sha256"] == b[k]["fingerprint_sha256"] for k in a)
    assert "alpha" in a["E7_QL"] and "conformal_shift" in a["C_QL"]


def test_bc_uses_the_five_minute_range_and_sorts():
    t = _train()
    q = nf.bc(t, t)
    assert (np.diff(q, axis=1) >= 0).all()
    hi = t.assign(c_log_range5=t.c_log_range5 + 5.0)
    assert (nf.bc(t, hi)[:, 1] > q[:, 1]).all()  # positive slope on the range
    miss = t.assign(c_log_range5=np.nan)
    assert np.isfinite(nf.bc(t, miss)).all()  # missing range takes the train median


def test_bid_bar_check_refuses_after_d_and_two_sources():
    ok = _minutes("2026-11-10 22:00", 60)
    out = nf.bid_bar_check(ok, "2026-11-10")
    assert out["source"] == "fxpro_ctrader" and not out["spread_rule_applied"]
    late = _minutes("2026-11-11 01:30", 60)  # runs past D + 1 day + 2 h
    with pytest.raises(ValueError, match="after D"):
        nf.bid_bar_check(late, "2026-11-10")
    two = pd.concat([ok, _minutes("2026-11-10 23:00", 5, source="binance")]).sort_index()
    with pytest.raises(ValueError, match="one source"):
        nf.bid_bar_check(two, "2026-11-10")


def test_bid_bar_check_reports_backfill_and_spread_rule():
    m = _minutes("2026-03-02 00:00", 100)
    m.loc[m.index[:95], "spread"] = np.nan  # 95% without a spread: backfilled trend bars
    m["received_at"] = m.index + pd.Timedelta(days=30)
    m.loc[m.index[95:], "received_at"] = m.index[95:] + pd.Timedelta(seconds=61)
    out = nf.bid_bar_check(m, "2026-11-10")
    assert out["spread_rule_applied"]
    assert out["capture"]["backfilled_share_by_spread"] == pytest.approx(0.95)
    assert out["capture"]["received_within_5_min_share"] == pytest.approx(0.05)


def test_preflight_refuses_before_reading(tmp_path, monkeypatch):
    t = _train()
    fz, res = tmp_path / "final_freeze.json", tmp_path / "final_result.json"
    res.write_text("{}")
    with pytest.raises(RuntimeError, match="read once"):
        nf.preflight(fz, res, t, "2026-11-10")
    res.unlink()
    with pytest.raises(RuntimeError, match="committed"):
        nf.preflight(fz, res, t, "2026-11-10")
    rec = {"D": "2026-11-10", "code_commit": "abc", "models": nf.refit(t)}
    fz.write_text(json.dumps(rec))
    monkeypatch.setattr(nf, "committed", lambda p: True)
    monkeypatch.setattr(nf, "code_identity", lambda c: None)
    assert nf.preflight(fz, res, t, "2026-11-10")["D"] == "2026-11-10"
    with pytest.raises(ValueError, match="differs"):
        nf.preflight(fz, res, t, "2026-12-01")
    rec["models"]["B2"]["fingerprint_sha256"] = "0" * 64
    fz.write_text(json.dumps(rec))
    with pytest.raises(RuntimeError, match="B2 does not reproduce"):
        nf.preflight(fz, res, t, "2026-11-10")


def test_code_identity_refuses_dirty_worktree_and_changed_research_code(monkeypatch):
    answers = {"status": "", "cat-file": "commit", "diff": ""}
    monkeypatch.setattr(nf, "git", lambda *a: answers[a[0]])
    nf.code_identity("7776c20")
    answers["status"] = " M ai-service/app/research/news_final.py"
    with pytest.raises(RuntimeError, match="not clean"):
        nf.code_identity("7776c20")
    answers["status"] = ""
    answers["cat-file"] = ""
    with pytest.raises(RuntimeError, match="not in this repository"):
        nf.code_identity("7776c20")
    answers["cat-file"] = "commit"
    answers["diff"] = "ai-service/app/research/news_final.py"
    with pytest.raises(RuntimeError, match="differs from the frozen"):
        nf.code_identity("7776c20")


def test_code_identity_pathspec_reaches_the_research_code():
    if nf.git("cat-file", "-t", "7d976b4") != "commit":
        pytest.skip("shallow clone: 7d976b4 is not here")
    changed = nf.git("diff", "--name-only", "7d976b4~1", "7d976b4", "--", nf.RESEARCH_CODE)
    assert "ai-service/app/research/news_final.py" in changed.splitlines()


def test_freeze_refuses_lockbox_and_a_second_write(tmp_path):
    late = pd.DataFrame({"t0": pd.to_datetime(["2026-01-12 13:30"], utc=True)})
    with pytest.raises(ValueError, match="before 2026-01-10"):
        nf.training(late, None, None, None)
    out = tmp_path / "f.json"
    out.write_text("{}")
    with pytest.raises(RuntimeError, match="written once"):
        nf.freeze(late, None, None, None, "2026-11-10", out, out=out)


def test_counts_2026_read_calendar_and_stamps_only():
    rows = [
        [t, "USD", n, 3, np.nan, np.nan]
        for t, n in [("2014-01-01 00:00", x) for x in ni.LEAD_PRIORITY]
    ]
    rows += [
        ["2026-03-06 13:30", "USD", "Nonfarm Payrolls", 3, 1.0, 1.0],
        ["2026-03-06 14:00", "USD", "CPI m/m", 3, 0.1, 0.2],  # overlap with NFP
        ["2026-03-10 12:30", "USD", "CPI m/m", 3, 0.3, 0.2],
    ]
    cal = pd.DataFrame(
        rows, columns=["ts_utc", "currency", "event", "importance", "actual", "forecast"]
    )
    cal["ts_utc"] = pd.to_datetime(cal.ts_utc, utc=True)
    out = nf.counts_2026(cal, "2026-11-10")
    assert out == {"clusters": 3, "overlap_60": 1, "z_valid_no_overlap": 0}  # < 8 surprises
    stamps = pd.DataFrame(
        index=pd.date_range(
            "2026-03-06 12:00", "2026-03-06 16:00", freq="1min", tz="UTC", name="ts_utc"
        )
    )
    out = nf.counts_2026(cal, "2026-11-10", stamps)
    assert out["usable_y60"] == 1  # 03-06 13:30 has bars and no overlap; 03-10 has no bars


def test_test_frame_and_scoring_end_to_end_on_synthetic_bars():
    from app.research import news_e7

    rows = [["2014-01-01 00:00", "USD", n, 3, np.nan, np.nan] for n in ni.LEAD_PRIORITY]
    hist = pd.date_range("2025-01-10 13:30", periods=12, freq="28D", tz="UTC")
    rows += [[t, "USD", "Nonfarm Payrolls", 3, 100 + i, 90.0] for i, t in enumerate(hist)]
    t26 = pd.date_range("2026-01-16 13:30", periods=10, freq="14D", tz="UTC")
    rows += [[t, "USD", "Nonfarm Payrolls", 3, 120 + 3 * i, 100.0] for i, t in enumerate(t26)]
    cal = pd.DataFrame(
        rows, columns=["ts_utc", "currency", "event", "importance", "actual", "forecast"]
    )
    cal["ts_utc"] = pd.to_datetime(cal.ts_utc, utc=True, format="mixed")
    mins = pd.concat([_minutes(t - pd.Timedelta(hours=2), 240) for t in t26]).sort_index()
    gvz = pd.Series(15.0, index=pd.bdate_range("2025-06-01", "2026-11-10"))
    table = news_e7.daily_table(gvz, gvz * 0.2 + np.arange(len(gvz)) * 1e-3)
    train = _train()
    test = nf.test_frame(mins, cal, train, table, None, "2026-11-10", spread_rule=True)
    assert len(test) == 10 and test.ok.all() and (test.spread_p == train.spread_p.median()).all()
    assert test.past_median_y60.notna().all()  # training outcomes carry the lead's history
    assert test.t0.min() >= nf.TEST_FROM
    r1, _, cov1 = nf.score(train, test.assign(m3=0.0), "y60", nf.P1_MODELS)
    assert len(r1) == 10 and set(cov1) == set(nf.P1_MODELS)
    te2 = nf.part2_rows(test.assign(m3=0.0))
    assert len(te2) > 0  # z valid after 8 earlier surprises
    r2, q2, _ = nf.score(nf.part2_rows(train), te2, "y_e4", nf.P2_MODELS)
    band = nf.dollar_band(te2, q2["C_QL"], mins)
    assert band["Nonfarm Payrolls"]["median_width_usd"] > 0


def test_committed_sees_a_committed_file_from_ai_service():
    """The read runs git in ai-service/; a committed file must count as committed (2026-12-11)."""
    assert nf.committed(nf.ROOT / "pyproject.toml")
    assert not nf.committed(nf.ROOT / "no-such-file.json")
