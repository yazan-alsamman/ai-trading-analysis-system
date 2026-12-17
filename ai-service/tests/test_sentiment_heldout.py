import json
from dataclasses import replace

import numpy as np
import pytest
from sklearn.metrics import f1_score

from app.research.sentiment import heldout as ho
from app.research.sentiment.data import ChecksumError, load_config


def test_macro_f1_matches_sklearn_including_absent_classes():
    rng = np.random.default_rng(0)
    y, p = rng.integers(0, 3, 500), rng.integers(0, 3, 500)
    p[p == 2] = 1  # class 2 never predicted
    want = f1_score(y, p, labels=[0, 1, 2], average="macro", zero_division=0)
    assert ho.macro_f1(y, p) == pytest.approx(want)
    both = ho.macro_f1(np.stack([y, y]), np.stack([p, y]))
    assert both == pytest.approx([want, 1.0])


def test_bootstrap_is_reproducible_and_brackets_the_point():
    rng = np.random.default_rng(1)
    y = rng.integers(0, 3, 400)
    good = [np.where(rng.random(400) < 0.8, y, rng.integers(0, 3, 400)) for _ in range(5)]
    weak = [np.where(rng.random(400) < 0.6, y, rng.integers(0, 3, 400))]
    a, b = ho.bootstrap(y, good, weak), ho.bootstrap(y, good, weak)
    assert a == b and a["resamples"] == 10_000 and a["seed"] == 20261119
    assert a["ci95"][0] < a["difference"] < a["ci95"][1] and a["ci95"][0] > 0


def test_trial_hashes_must_match(tmp_path):
    cfg = replace(load_config(), root=tmp_path)
    folder = tmp_path / "finetune" / "F2" / "lr-5e-05-seed-20261118"
    folder.mkdir(parents=True)
    (folder / "result.json").write_text("{}")
    digest = ho.sha(folder / "result.json")
    summary = {"files": {"F2/lr-5e-05-seed-20261118": {"result.json": digest}}}
    assert ho.verify_trials(cfg, summary) == 1
    (folder / "result.json").write_text("{ }")
    with pytest.raises(ChecksumError, match="differs"):
        ho.verify_trials(cfg, summary)
    summary["files"]["F2/lr-5e-05-seed-20261119"] = {"result.json": digest}
    with pytest.raises(ChecksumError, match="missing"):
        ho.verify_trials(cfg, summary)


def test_refuses_a_second_read(tmp_path):
    pytest.importorskip("torch")  # ho.run imports torch before the check; CI has no torch
    cfg = replace(load_config(), root=tmp_path)
    (tmp_path / "heldout").mkdir()
    (tmp_path / "heldout" / "s1_result.json").write_text(json.dumps({}))
    with pytest.raises(RuntimeError, match="read once"):
        ho.run(cfg)


def test_committed_summary_lists_every_final_trial():
    summary = json.loads(ho.SUMMARY.read_text())
    finals = ho.final_trials(summary)
    assert summary["chosen"] == "F2" and sum(map(len, finals.values())) == 15
