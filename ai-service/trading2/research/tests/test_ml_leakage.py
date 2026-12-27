"""Look-ahead test for ML features: features at decision time t must not change
when every bar after t is removed. Run: python -m pytest research/tests -q"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research"))
from engine.config import Costs  # noqa: E402
from engine.data import load_bars, news_events  # noqa: E402
from ml.dataset import features, m15  # noqa: E402

DATA_OK = (ROOT / "data/processed/gold_m1.parquet").exists()


@pytest.fixture(scope="module")
def m1():
    os.chdir(ROOT)
    return load_bars(Costs(), start=pd.Timestamp("2023-01-02"), end=pd.Timestamp("2023-05-31 23:59"))


@pytest.mark.skipif(not DATA_OK, reason="needs data/processed/gold_m1.parquet")
@pytest.mark.parametrize("cut", ["2023-03-15 10:37", "2023-04-03 01:07", "2023-05-19 16:44"])
def test_features_do_not_see_the_future(m1, cut):
    ev = news_events()
    cut = pd.Timestamp(cut)
    full_b = m15(m1)
    full = features(full_b, ev)
    tr_b = m15(m1[m1.index <= cut])
    trunc = features(tr_b, ev)
    keep = tr_b.index[tr_b["t"] <= cut]                 # complete bars only
    a, b = full.loc[keep], trunc.loc[keep]
    assert len(keep) > 1000
    pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-9, atol=1e-12)
