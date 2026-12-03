import io
import zipfile
from datetime import UTC, datetime

from chartvision import binance


def kzip(lines):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("x.csv", "\n".join(lines) + "\n")
    return buf.getvalue()


def test_parse_ms_and_us_and_header():
    raw = kzip(
        [
            "open_time,open,high,low,close,volume",
            "1577836800000,1.5,2.0,1.0,1.8,10,0,0,0,0,0,0",
            "1735689600000000,3.0,3.5,2.5,3.2,10,0,0,0,0,0,0",
        ]
    )
    rows = binance.parse(raw)
    assert rows[0] == (datetime(2020, 1, 1, tzinfo=UTC), 1.5, 2.0, 1.0, 1.8)
    assert rows[1][0] == datetime(2025, 1, 1, tzinfo=UTC)
    assert binance.parse(b"") == []


def test_run_writes_csvs_and_skips_404(tmp_path, monkeypatch):
    month = kzip(["1577836800000,1,2,0.5,1.5,1,0,0,0,0,0,0"])
    monkeypatch.setattr(binance, "fetch", lambda url: month if "2020-01" in url else b"")
    counts = binance.run(tmp_path, ["PAXGUSDT"], range(2020, 2021))
    assert counts["PAXGUSDT"]["1h"] == 1
    assert (tmp_path / "PAXGUSDT_D1.csv").read_text().splitlines()[1].startswith("2020-01-01")
