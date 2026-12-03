import lzma
from datetime import UTC, datetime

import pytest

from chartvision import dukascopy as dk


def bi5(records):
    return lzma.compress(b"".join(dk.REC.pack(*r) for r in records))


def test_decode_scales_and_drops_closed_bars():
    raw = bi5([(0, 2000_000, 2001_500, 1999_000, 2002_000, 3.0), (3600, 1, 1, 1, 1, 0.0)])
    rows = dk.decode(raw, datetime(2015, 3, 1, tzinfo=UTC), 1e3)
    assert rows == [(datetime(2015, 3, 1, tzinfo=UTC), 2000.0, 2002.0, 1999.0, 2001.5)]
    assert dk.decode(b"", datetime(2015, 3, 1, tzinfo=UTC), 1e3) == []


def test_resample_4h():
    t = [datetime(2015, 3, 2, h, tzinfo=UTC) for h in range(8)]
    rows = [(ts, 10 + i, 12 + i, 9 + i, 11 + i) for i, ts in enumerate(t)]
    out = dk.resample(rows, 4)
    assert out == [(t[0], 10, 15, 9, 14), (t[4], 14, 19, 13, 18)]


def test_resample_15m():
    t = [datetime(2015, 3, 2, 0, m, tzinfo=UTC) for m in range(30)]
    rows = [(ts, 1.0, 1.0 + m, 0.5, 1.0) for m, ts in enumerate(t)]
    out = dk.resample(rows, None, 15)
    assert [r[0].minute for r in out] == [0, 15] and out[1][2] == 30.0


def test_refuses_years_in_the_lockbox(tmp_path):
    with pytest.raises(SystemExit):
        dk.run(tmp_path, ["XAUUSD"], range(2025, 2027), 1, 1)


def test_write_drops_lockbox_rows(tmp_path):
    rows = [(datetime(2026, 1, 9, 21, tzinfo=UTC), 1, 1, 1, 1), (dk.LOCKBOX_UTC, 1, 1, 1, 1)]
    dk.write(tmp_path / "x.csv", rows)
    assert len((tmp_path / "x.csv").read_text().splitlines()) == 2


def test_blocks_are_consecutive_weekdays():
    import numpy as np

    days = dk.weeks(range(2015, 2016), 2, np.random.default_rng(1), length=6)
    assert len(days) == 60 and all(d.weekday() < 5 for d in days)
    assert (days[29] - days[0]).days == 5 * 7 + 4  # six weeks, Monday to Friday


def test_fetch_sends_a_browser_user_agent(monkeypatch):
    seen = {}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"x"

    def fake(req, timeout):
        seen["ua"] = req.get_header("User-agent")
        return R()

    monkeypatch.setattr(dk.urllib.request, "urlopen", fake)
    assert dk.fetch("https://example.invalid/x") == b"x"
    assert seen["ua"].startswith("Mozilla")


def test_fetch_failure_is_recorded_not_raised(monkeypatch):
    def boom(req, timeout):
        raise OSError("down")

    monkeypatch.setattr(dk.urllib.request, "urlopen", boom)
    monkeypatch.setattr(dk.time, "sleep", lambda s: None)
    dk.FAILED.clear()
    assert dk.fetch("https://example.invalid/y") == b""
    assert len(dk.FAILED) == 1
