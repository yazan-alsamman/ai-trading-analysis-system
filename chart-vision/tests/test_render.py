from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from chartvision import data
from chartvision.dataset import build
from chartvision.render import CLASSES, render


def frame(start: str, n: int, freq: str = "1h", seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 1800 + np.cumsum(rng.normal(0, 2, n))
    open_ = np.r_[close[0], close[:-1]]
    return pd.DataFrame(
        {
            "ts_utc": pd.date_range(start, periods=n, freq=freq, tz="UTC"),
            "open": open_,
            "high": np.maximum(open_, close) + rng.uniform(0.1, 3, n),
            "low": np.minimum(open_, close) - rng.uniform(0.1, 3, n),
            "close": close,
        }
    )


def test_refuses_lockbox_bars():
    df = frame("2026-01-09 20:00", 5)
    with pytest.raises(data.LockboxError):
        data.from_frame(df, "XAUUSD", "1h")


def test_accepts_bars_before_lockbox():
    df = frame("2026-01-09 17:00", 5)  # last bar opens 21:00 UTC
    assert len(data.from_frame(df, "XAUUSD", "1h")) == 5


def test_split_of():
    assert data.split_of(datetime(2015, 6, 1, tzinfo=UTC)) == "train"
    assert data.split_of(datetime(2023, 6, 1, tzinfo=UTC)) == "val"
    assert data.split_of(datetime(2025, 6, 1, tzinfo=UTC)) == "test"
    assert data.split_of(datetime(2026, 2, 1, tzinfo=UTC)) is None


@pytest.mark.parametrize("seed", range(12))
def test_boxes_are_valid_and_in_the_image(seed):
    c = data.from_frame(frame("2019-01-01", 400, seed=seed), "XAUUSD", "1h")
    w = c.window(300, 60 + seed * 13)
    r = render(w, np.random.default_rng(seed))
    W, H = r.meta["size"]
    classes = set()
    for b in r.boxes:
        cls, cx, cy, bw, bh = (float(v) for v in b.yolo(W, H).split())
        classes.add(int(cls))
        assert 0 <= cx <= 1 and 0 <= cy <= 1 and 0 < bw <= 1 and 0 < bh <= 1
    assert {0, 1, 4, 5} <= classes


def test_level_boxes_sit_on_the_level_price():
    c = data.from_frame(frame("2019-01-01", 300), "XAUUSD", "1h")
    r = render(c.window(300, 150), np.random.default_rng(5))
    m = r.meta
    ppp = (m["plot"]["bottom"] - m["plot"]["top"]) / (m["price_top"] - m["price_bottom"])
    levels = m["levels"]["support"] + m["levels"]["resistance"]
    centres = sorted((b.y0 + b.y1) / 2 for b in r.boxes if b.cls in (2, 3))
    want = sorted(m["plot"]["top"] + (m["price_top"] - p) * ppp for p in levels)
    assert centres == pytest.approx(want)


def test_same_seed_same_dataset(tmp_path):
    c = data.from_frame(frame("2020-01-01", 3000), "XAUUSD", "1h")
    a = build([c], tmp_path / "a", {"train": 3}, seed=9)
    b = build([c], tmp_path / "b", {"train": 3}, seed=9)
    assert a == b == {"train": 3}
    for name in ("train_000000.txt", "train_000002.txt"):
        assert (tmp_path / "a/labels/train" / name).read_text() == (
            tmp_path / "b/labels/train" / name
        ).read_text()
    assert len(CLASSES) == 6


def test_no_test_split_unless_asked(tmp_path):
    c = data.from_frame(frame("2024-02-01", 3000), "XAUUSD", "1h")
    build([c], tmp_path, {"train": 0, "val": 0, "test": 0}, seed=1)
    assert not (tmp_path / "images" / "test").exists()


def test_window_over_a_hole_is_not_clean():
    df = pd.concat([frame("2019-01-01", 100), frame("2019-03-01", 100)], ignore_index=True)
    c = data.from_frame(df, "XAUUSD", "1h")
    assert not data.clean(c.window(150, 100), 2.0)
    assert data.clean(c.window(100, 90), 2.0)


def test_cli_reads_a_csv_dir(tmp_path):
    from chartvision.dataset import main

    (tmp_path / "in").mkdir()
    frame("2015-01-01", 3000).to_csv(tmp_path / "in" / "XAUUSD_1h.csv", index=False)
    assert (
        main(["--csv-dir", str(tmp_path / "in"), "--out", str(tmp_path / "ds"), "--train", "2"])
        == 0
    )
    assert len(list((tmp_path / "ds/images/train").glob("*.jpg"))) == 2


@pytest.mark.parametrize("seed", range(8))
def test_app_window_keeps_boxes_on_the_chart(seed):
    c = data.from_frame(frame("2019-01-01", 400, seed=seed), "XAUUSD", "1h")
    r = render(c.window(300, 80 + seed * 15), np.random.default_rng(seed), app=True)
    m = r.meta
    W, H = m["size"]
    assert m["app"] and r.image.size[0] <= W
    ppp = (m["plot"]["bottom"] - m["plot"]["top"]) / (m["price_top"] - m["price_bottom"])
    levels = m["levels"]["support"] + m["levels"]["resistance"]
    centres = sorted((b.y0 + b.y1) / 2 for b in r.boxes if b.cls in (2, 3))
    assert centres == pytest.approx(
        sorted(m["plot"]["top"] + (m["price_top"] - p) * ppp for p in levels)
    )
    pane = next(b for b in r.boxes if b.cls == 5)
    assert (pane.x0, pane.y0) == (m["plot"]["left"], m["plot"]["top"])
    for b in r.boxes:
        _cls, cx, cy, bw, bh = (float(v) for v in b.yolo(W, H).split())
        assert 0 <= cx <= 1 and 0 <= cy <= 1 and 0 < bw <= 1 and 0 < bh <= 1


def test_app_share_zero_keeps_old_images(tmp_path):
    c = data.from_frame(frame("2020-01-01", 3000), "XAUUSD", "1h")
    build([c], tmp_path / "a", {"train": 3}, seed=9)
    build([c], tmp_path / "b", {"train": 3}, seed=9, app=0.0)
    build([c], tmp_path / "c", {"train": 3}, seed=9, app=1.0)
    name = "images/train/train_000001.jpg"
    assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert (tmp_path / "a" / name).read_bytes() != (tmp_path / "c" / name).read_bytes()
