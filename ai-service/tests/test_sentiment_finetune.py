from dataclasses import replace

import numpy as np
import pytest

from app.research.sentiment import finetune as ft
from app.research.sentiment.data import ChecksumError, load_config


def test_registered_settings():
    assert ft.SEEDS == (20261118, 20261119, 20261120, 20261121, 20261122)
    assert ft.RATES == (2e-5, 3e-5, 5e-5)
    assert (ft.BATCH, ft.EPOCHS, ft.MAX_LEN, ft.WARMUP) == (32, 5, 64, 0.1)
    assert {c: (v.model, v.stage1_fpb) for c, v in ft.CANDIDATES.items()} == {
        "F1": ("finbert", False),
        "F2": ("finbert", True),
        "D1": ("deberta", False),
    }


def test_config_pins_finbert_and_leaves_deberta_to_pin():
    cks = ft.checkpoints(load_config())
    assert cks["finbert"].revision == "0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031"
    assert (
        cks["finbert"].sha256 == "e5897858ff819aad7629b96ce521ae5477952d03634ef5dd30ed2d76357a9f00"
    )
    assert cks["deberta"].repo == "microsoft/deberta-v3-base"


def test_unpinned_checkpoint_refuses_to_train(tmp_path):
    cfg = replace(load_config(), root=tmp_path)
    with pytest.raises(ChecksumError, match="not pinned"):
        ft.snapshot(cfg, ft.Checkpoint("deberta", "x/y", "", "w.bin", ""))


def test_changed_weights_refuse_to_train(tmp_path):
    cfg = replace(load_config(), root=tmp_path)
    (tmp_path / "model-cache" / "rev").mkdir(parents=True)
    (tmp_path / "model-cache" / "rev" / "w.bin").write_bytes(b"other")
    with pytest.raises(ChecksumError, match="SHA-256"):
        ft.snapshot(cfg, ft.Checkpoint("deberta", "x/y", "rev", "w.bin", "0" * 64))


def test_write_pin_updates_only_its_block(tmp_path):
    path = tmp_path / "s.toml"
    path.write_text(
        '[a]\nx = 1\n\n[models.deberta]\nrepo = "r"\nweights = "w"\nsha256 = "old"\n\n[b]\ny = 2\n'
    )
    ft.write_pin(path, "deberta", "abc", "def")
    import tomllib

    data = tomllib.loads(path.read_text())
    assert data["models"]["deberta"] == {
        "repo": "r",
        "weights": "w",
        "revision": "abc",
        "sha256": "def",
    }
    assert data["a"] == {"x": 1} and data["b"] == {"y": 2}


def test_finbert_head_is_reordered_to_project_labels():
    released = {0: "positive", 1: "negative", 2: "neutral"}
    assert ft.head_order(released) == [1, 2, 0]  # negative, neutral, positive
    with pytest.raises(ValueError):
        ft.head_order({0: "LABEL_0", 1: "LABEL_1", 2: "LABEL_2"})


def test_class_weights_match_gate_formula():
    w = ft.class_weights([0, 0, 1, 2, 2, 2])
    assert np.allclose(w, [1.0, 2.0, 2 / 3])
    with pytest.raises(ValueError):
        ft.class_weights([0, 0, 2])


def test_early_stop_after_first_epoch_without_gain():
    assert not ft.stop_early([0.5])
    assert not ft.stop_early([0.5, 0.6])
    assert ft.stop_early([0.5, 0.6, 0.6])
    assert ft.stop_early([0.5, 0.4])


def test_rate_choice_breaks_ties_to_smaller_rate():
    grid = [
        {"rate": 2e-5, "macro_f1": 0.8},
        {"rate": 3e-5, "macro_f1": 0.8},
        {"rate": 5e-5, "macro_f1": 0.7},
    ]
    assert ft.choose_rate(grid) == 2e-5


def _final(rate, scores):
    return [{"rate": rate, "seed": s, "macro_f1": x} for s, x in zip(ft.SEEDS, scores, strict=True)]


def test_chosen_model_is_best_mean_over_five_seeds():
    out = ft.summarise(
        {
            "F1": _final(2e-5, [0.88, 0.88, 0.88, 0.88, 0.88]),
            "F2": _final(3e-5, [0.90, 0.86, 0.87, 0.88, 0.87]),
            "D1": _final(2e-5, [0.89, 0.89, 0.88, 0.89, 0.90]),
        }
    )
    assert out["chosen"] == "D1"
    assert out["s3_validation_f2_minus_f1"] == pytest.approx(-0.004)


def test_summary_needs_all_registered_seeds():
    with pytest.raises(ValueError):
        ft.summarise({"F1": _final(2e-5, [0.9] * 5)[:4]})


def test_init_missing_and_check_finite():
    torch = pytest.importorskip("torch")

    class Out:
        def __init__(self, logits):
            self.logits = logits

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.body = torch.nn.Linear(4, 4)
            self.classifier = torch.nn.Linear(4, 3)

        def forward(self, input_ids, attention_mask=None):
            return Out(self.classifier(self.body(input_ids.float())))

    net = Net()
    with torch.no_grad():
        net.classifier.weight.fill_(float("nan"))
        net.classifier.bias.fill_(float("inf"))
    inputs = {"input_ids": torch.ones(2, 4, dtype=torch.long)}
    with pytest.raises(FloatingPointError, match="non-finite weights"):
        ft.check_finite(net, inputs, "D1")
    done = ft.init_missing(net, ["classifier.weight", "classifier.bias", "absent"], 0.02)
    assert done == ["classifier.weight", "classifier.bias"]
    assert torch.all(net.classifier.bias == 0)
    assert net.classifier.weight.abs().max() < 0.2
    ft.check_finite(net, inputs, "D1")
