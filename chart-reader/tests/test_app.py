import numpy as np
import pytest
from fastapi.testclient import TestClient

import app as service
import detector


def test_sides_nearest_first_at_most_three():
    below, above = service.sides([1, 2, 3, 4, 6, 7, 8, 9, float("nan"), -1], 5)
    assert below == [4, 3, 2]
    assert above == [6, 7, 8]


def test_letterbox_static_square():
    img = np.zeros((636, 1408, 3), np.uint8)
    out, r = detector.letterbox(img, (960, 960), auto=False)
    assert out.shape == (960, 960, 3)
    assert r == pytest.approx(960 / 1408)
    # 636 * r = 433.6 -> 434 rows, padding 526 split 263 / 263
    assert (out[262, 480] == 114).all() and (out[263, 480] == 0).all()
    assert (out[263 + 434, 480] == 114).all()


def test_letterbox_dynamic_pads_to_stride():
    out, _ = detector.letterbox(np.zeros((636, 1408, 3), np.uint8), (960, 960), auto=True)
    assert out.shape[1] == 960 and out.shape[0] % 32 == 0


def test_wrong_model_refused(tmp_path):
    bad = tmp_path / "best.onnx"
    bad.write_bytes(b"not the model")
    with pytest.raises(ValueError, match="not the frozen v4 model"):
        detector.Detector(bad)


def test_no_model_503(tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    with TestClient(service.app) as client:
        health = client.get("/health").json()
        assert health["model_loaded"] is False
        assert client.post("/read", content=b"x").status_code == 503
