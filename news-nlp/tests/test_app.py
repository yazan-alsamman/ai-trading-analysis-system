"""news-nlp without real weights: a tiny ONNX graph stands in for FinBERT."""

import json
from pathlib import Path

import numpy as np
import onnx
import pytest
from fastapi.testclient import TestClient
from onnx import TensorProto, helper
from tokenizers import Tokenizer, models, pre_tokenizers

import app as nlp


def tiny_model(folder: Path, id2label: dict[str, str]) -> None:
    """logits[b] = sum over tokens of W[token] (bag of words), W chosen per token id."""
    vocab = {"[PAD]": 0, "[UNK]": 1, "up": 2, "down": 3, "flat": 4}
    tok = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    tok.save(str(folder / "tokenizer.json"))
    # columns in the model's own label order (id2label), deliberately not LABELS order
    order = [id2label[str(i)] for i in range(3)]
    per_word = {"up": "positive", "down": "negative", "flat": "neutral"}
    w = np.zeros((5, 3), dtype=np.float32)
    for word, label in per_word.items():
        w[vocab[word], order.index(label)] = 4.0
    graph = helper.make_graph(
        [
            helper.make_node("Gather", ["W", "input_ids"], ["emb"], axis=0),
            helper.make_node("Cast", ["attention_mask"], ["maskf"], to=TensorProto.FLOAT),
            helper.make_node("Unsqueeze", ["maskf", "axis2"], ["mask3"]),
            helper.make_node("Mul", ["emb", "mask3"], ["masked"]),
            helper.make_node("ReduceSum", ["masked", "axis1"], ["logits"], keepdims=0),
        ],
        "tiny",
        [
            helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["b", "s"]),
            helper.make_tensor_value_info("attention_mask", TensorProto.INT64, ["b", "s"]),
        ],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, ["b", 3])],
        [
            helper.make_tensor("W", TensorProto.FLOAT, w.shape, w.flatten()),
            helper.make_tensor("axis1", TensorProto.INT64, [1], [1]),
            helper.make_tensor("axis2", TensorProto.INT64, [1], [2]),
        ],
    )
    m = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 8
    onnx.save(m, str(folder / "model.onnx"))
    (folder / "config.json").write_text(json.dumps({"id2label": id2label, "pad_token_id": 0}))
    (folder / "model_info.json").write_text(json.dumps({"model": "test-model"}))


@pytest.fixture
def client(tmp_path, monkeypatch):
    tiny_model(tmp_path, {"0": "positive", "1": "negative", "2": "neutral"})
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    with TestClient(nlp.app) as c:
        yield c


def test_classify_maps_labels_by_config(client):
    r = client.post("/classify", json={"texts": ["gold up up", "gold down", "flat", "up down"]})
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "test-model"
    labels = [x["label"] for x in body["results"]]
    assert labels[:3] == ["positive", "negative", "neutral"]
    for x in body["results"]:
        assert set(x["probabilities"]) == {"negative", "neutral", "positive"}
        assert abs(sum(x["probabilities"].values()) - 1) < 1e-5
        p = x["probabilities"]
        assert x["score"] == pytest.approx(p["positive"] - p["negative"], abs=1e-5)
    # padding does not change a row: "gold down" alone equals its row in the batch
    alone = client.post("/classify", json={"texts": ["gold down"]}).json()["results"][0]
    assert alone["probabilities"] == pytest.approx(body["results"][1]["probabilities"], abs=1e-5)


def test_rejects_empty_and_too_many(client):
    assert client.post("/classify", json={"texts": []}).status_code == 422
    assert client.post("/classify", json={"texts": ["  "]}).status_code == 422
    assert client.post("/classify", json={"texts": ["x"] * 65}).status_code == 422


def test_without_model_health_ok_and_classify_503(tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_DIR", str(tmp_path / "missing"))
    with TestClient(nlp.app) as c:
        h = c.get("/health").json()
        assert h["status"] == "ok" and h["model_loaded"] is False and h["error"]
        assert c.post("/classify", json={"texts": ["gold up"]}).status_code == 503
