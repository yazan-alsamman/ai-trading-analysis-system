import json
from dataclasses import replace

import pandas as pd

from app.research.sentiment.baselines import load_development
from app.research.sentiment.data import load_config


def test_development_read_excludes_holdout_and_classifier_duplicates(tmp_path):
    cfg = replace(load_config(), processed=tmp_path)
    manifest = {
        "files": {name: {"sha256": file.sha256} for name, file in cfg.files.items()},
        "split": {
            "train_last": "2012-12-31",
            "val_last": "2015-12-31",
            "counts": {"train": 1, "validation": 1},
        },
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    rows = pd.DataFrame(
        {
            "row_id": [1, 2, 3, 4, 5],
            "headline": ["train", "validation", "holdout", "duplicate", "wrong split"],
            "label": ["positive", "negative", "hidden", "hidden", "hidden"],
            "split": ["train", "validation", "test", "validation", "validation"],
            "date": pd.to_datetime(
                ["2012-12-31", "2015-12-31", "2016-01-01", "2015-01-02", "2016-01-01"]
            ),
            "in_classifier_set": [True, True, True, False, True],
        }
    )
    rows.to_parquet(tmp_path / "gold_headlines.parquet", index=False)

    train, validation = load_development(cfg)
    assert train["row_id"].tolist() == [1]
    assert validation["row_id"].tolist() == [2]
