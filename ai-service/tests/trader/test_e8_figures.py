"""Step E8a figures: every figure draws on a made-up labelled table and plots aggregates only."""

import numpy as np
import pandas as pd
import pytest

from tools.trader_synth import e8_figures as F
from tools.trader_synth import reporting
from tools.trader_synth.classifier import CLASSES


def table(seed: int, n: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    first = rng.choice(CLASSES, n)
    blend = rng.random(n) < 0.3
    second = np.where(blend, [CLASSES[(CLASSES.index(f) + 1) % 8] for f in first], None)
    probs = rng.dirichlet(np.ones(8), n)
    probs[np.arange(n), [CLASSES.index(f) for f in first]] += 1.0
    probs /= probs.sum(axis=1, keepdims=True)
    trades = rng.choice([5, 20, 50, 150, 400], n)
    final = rng.uniform(10, 90, n)
    df = pd.DataFrame({
        "trader_id": [f"t{seed}_{i}" for i in range(n)], "kind": np.where(blend, "blend", "pure"),
        "first": first, "second": second, "weight": np.where(blend, rng.uniform(0.5, 0.7, n), 1.0),
        "good": rng.random(n) < 0.4, "regime": rng.choice(["calm", "trend"], n),
        "sizing": rng.choice(["fixed", "risk"], n), "start_year": rng.choice([2023, 2024], n),
        "account_size": rng.choice([500, 2000, 10000, 50000], n), "trades": trades,
        "p_good": rng.uniform(0.05, 0.95, n), "np_p_good": rng.uniform(0.05, 0.95, n),
        "score_a": rng.uniform(0, 100, n), "final": final,
        "grade": pd.cut(final, [0, 35, 50, 65, 80, 101], labels=["E", "D", "C", "B", "A"])
        .astype(str),
        "band_low": np.where(trades > 20, final - 5, np.nan),
        "band_high": np.where(trades > 20, final + 5, np.nan),
        "style_status": rng.choice(["detected", "not_detected", "not_assessed"], n),
        "wp_items": rng.integers(0, 6, n), "wp_money": rng.integers(0, 3, n),
        "wp_model": rng.integers(0, 3, n),
        "segments_status": rng.choice(["tested", "not_tested"], n),
        **{k: rng.integers(0, 9, n) for k in ("eligible", "below_rest", "raw_significant",
                                              "bh_significant", "kept", "kept_large")},
    })  # fmt: skip
    df["score_b"] = 100 * df.p_good
    for prefix in ("", "np_"):
        for k, c in enumerate(CLASSES):
            df[f"{prefix}prob_{c}"] = probs[:, k]
        df[f"{prefix}ood"] = rng.random(n) < 0.02
    for d in F.DETECTORS:
        df[f"truth_{d}"] = rng.random(n) < 0.2
        df[f"flag_{d}"] = df[f"truth_{d}"] ^ (rng.random(n) < 0.05)
    return df


@pytest.fixture(scope="module")
def data():
    reporting.apply_style()
    return {"validation": table(1), "test": table(2)}


@pytest.mark.parametrize("name", sorted(F.FIGURES))
def test_every_figure_draws_aggregates_only(data, name):
    fig, rows, caption = F.FIGURES[name](data)
    assert rows and len(caption) == 2 and all(c.strip() for c in caption)
    assert not any("trader_id" in r for r in rows)
    assert {r.get("split") for r in rows if "split" in r} <= {"validation", "test"}
    from matplotlib import pyplot as plt

    plt.close(fig)
