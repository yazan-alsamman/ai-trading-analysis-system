"""Paper 1: the L1 holdout read's guards and period filter, and the DSR bookkeeping report.
Nothing here reads the research store."""

import numpy as np
import pandas as pd
import pytest

from app.research import l1_holdout as lh
from app.research import paper_dsr


def test_refused_until_approved(tmp_path) -> None:
    pre = tmp_path / "PREREG.md"
    pre.write_text("**Status: DRAFT**")
    with pytest.raises(PermissionError, match="not approved"):
        lh.preconditions(pre, tmp_path / "report.md")
    pre.write_text("**Status: APPROVED 2026-12-05**")
    lh.preconditions(pre, tmp_path / "report.md")


def test_draft_registration_is_refused_although_its_prose_quotes_approved(tmp_path) -> None:
    pre = tmp_path / "PREREG.md"
    pre.write_text(
        "**Status: DRAFT 2026-12-04, awaiting approval.**\n"
        "The code refuses to run until this file says\n`Status: APPROVED` and refuses twice.\n"
    )
    with pytest.raises(PermissionError, match="not approved"):
        lh.preconditions(pre, tmp_path / "report.md")
    with pytest.raises(PermissionError, match="not approved"):
        lh.preconditions(lh.PREREG, tmp_path / "report.md")  # the real file, still DRAFT


def test_refused_a_second_time(tmp_path) -> None:
    pre = tmp_path / "PREREG.md"
    pre.write_text("Status: APPROVED")
    rep = tmp_path / "report.md"
    rep.write_text("read")
    with pytest.raises(PermissionError, match="read once"):
        lh.preconditions(pre, rep)


def test_only_holdout_decisions_are_kept() -> None:
    t = pd.to_datetime(
        ["2024-06-30 23:45", "2024-07-01 00:00", "2026-01-09 21:00", "2026-01-10 00:00"], utc=True
    )
    df = pd.DataFrame({"decision_utc": t, "net_r": [9.0, 1.0, 2.0, 9.0]})
    out = lh.in_holdout(df)
    assert out["net_r"].tolist() == [1.0, 2.0]


def test_four_week_blocks_group_consecutive_weeks() -> None:
    t = pd.Series(pd.date_range("2025-01-06", periods=8, freq="7D", tz="UTC"))
    assert len(set(lh.four_weeks(t))) in (2, 3)


def test_reading_rule() -> None:
    assert lh.reading(0.36) == "consistent with H1 not supported"
    assert lh.reading(0.01) == "not consistent"


def test_paper_dsr_table() -> None:
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"net_r": rng.normal(-0.05, 1.0, 400), "accepted": rng.random(400) < 0.3})
    rows = paper_dsr.table(df)
    assert len(rows) == 2 + 4
    assert "| 26 |" in rows[2] and "| 10 |" in rows[3]
