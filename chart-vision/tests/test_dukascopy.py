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


def test_weeks_are_weekdays():
    import numpy as np

    days = dk.weeks(range(2015, 2016), 3, np.random.default_rng(1))
    assert len(days) == 15 and all(d.weekday() < 5 for d in days)
