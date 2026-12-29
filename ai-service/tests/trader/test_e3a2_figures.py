"""The checks and figures of step E3a2: the row functions on hand-made tables, and the committed
figures and notebook 01b (run top to bottom, every required figure produced, aggregates only)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests.trader.conftest import no_private_dir_name
from tools.trader_synth import e3a2_figures as e32
from tools.trader_synth import reporting

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "tools" / "trader_synth" / "notebooks" / "01b_generator_v1_2_check.ipynb"
REQUIRED = list(e32.PREREG["figures"]["required"])


def traders_table(n_per=40, seed=5, leak: str | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for split in ("train", "validation", "test"):
        for ai, a in enumerate(e32.ARCHETYPES):
            for k in range(n_per):
                long_share = float(rng.uniform(0, 1))
                rows.append({
                    "trader_id": f"{split}-{a}-{k}", "split": split, "kind": "pure", "first": a,
                    "start_year": int(rng.integers(2016, 2026)),
                    "account_size": float(rng.uniform(200, 50_000)),
                    "target": [20, 50, 100, 300][k % 4],
                    "trend": ["up", "down", "range"][k % 3],
                    "volatility": ["high", "low"][k % 2],
                    "sizing": (e32.MODES[ai % 3] if leak == "sizing"
                               else e32.MODES[int(rng.integers(0, 3))]),
                    "primary_session": e32.SESSIONS[int(rng.integers(0, len(e32.SESSIONS)))],
                    "narrow_window": bool(rng.random() < 0.15),
                    "actual": 20, "history_days": 30.0,
                    "long_share": long_share,
                    "pnl_long": 10.0, "pnl_short": -30.0,
                    "net_pnl": -20.0, "cost_spread": 6.0, "cost_commission": 3.0,
                    "cost_swap": 1.0,
                    "good": int(k % 2 == 0), "good_reference_spread": int(k % 4 == 0),
                    "good_zero_swap": 1,
                    "blown_in_history": False, "blown_in_future": False,
                })  # fmt: skip
    return pd.DataFrame(rows)


def test_nuisance_matrix_has_no_archetype_column():
    cols = e32.nuisance_matrix(traders_table(4), secondary=True).columns
    assert not any(a in c for a in e32.ARCHETYPES for c in cols)
    assert {"log_account", "session_narrow", "log_actual", "log_days"} <= set(cols)
    assert any(c.startswith("sizing_") for c in cols)


def test_the_shortcut_check_finds_no_signal_in_random_nuisance_variables():
    r = e32.shortcut_check(traders_table())
    assert r["macro_f1"] < r["threshold"]


def test_the_shortcut_check_finds_a_planted_sizing_leak():
    t = traders_table(leak="sizing")
    assert e32.shortcut_check(t)["macro_f1"] > 0.2
    by = {r["variables"]: r["macro_f1"] for r in e32.shortcut_by_variable(t)}
    assert by["sizing mode"] == max(by.values())


def test_cost_rows_are_shares_of_gross():
    row = {r["archetype"]: r for r in e32.cost_rows(traders_table(4))}["all"]
    # gross = net + costs = -20 + 10 = -10 per trader; base = 10 per trader
    assert row["spread_share"] == pytest.approx(0.6)
    assert row["commission_share"] == pytest.approx(0.3)
    assert row["swap_share"] == pytest.approx(0.1)
    assert row["net_over_gross"] == pytest.approx(-2.0)


def test_direction_rows_bucket_traders_by_long_share():
    rows = {r["archetype"]: r for r in e32.direction_rows(traders_table(30))}
    a = rows["all"]
    assert a["traders_long"] + a["traders_balanced"] + a["traders_short"] == a["traders"]
    assert a["pnl_long_share"] == pytest.approx(0.25)


def test_regime_balance_shares_add_up():
    t = traders_table(6)
    cands = pd.DataFrame({
        "split": t.split, "kind": t.kind, "regime": t.trend + "/" + t.volatility,
        "selected": np.arange(len(t)) % 2 == 0,
    })  # fmt: skip
    rows = pd.DataFrame(e32.regime_balance_rows(cands))
    sums = rows[rows.kind == "pure"].groupby(["split", "stage"]).share.sum()  # no blends here
    assert np.allclose(sums, 1.0, atol=1e-3)  # each share is rounded to 4 decimals


def test_p_good_rows_carry_both_sensitivities():
    rows = e32.p_good_rows(traders_table(8))
    r = next(x for x in rows if x["split"] == "train" and x["group"] == "all")
    assert r["p_good"] == pytest.approx(0.5)
    assert r["p_good_reference_spread"] == pytest.approx(0.25)
    assert r["p_good_zero_swap"] == pytest.approx(1.0)


# --- committed figures and notebook --------------------------------------------------------------


def test_the_committed_e3a2_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E3a2"
    assert len(REQUIRED) == 18
    for name in REQUIRED:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("entry_price", "exit_price", "open_minute", "close_minute"):
            assert column not in header, (name, column)
    assert not (folder / "feature_coverage_real.png").exists()  # the private version stays private
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()


def test_notebook_01b_ran_top_to_bottom_without_error():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    for cell in code:
        assert all(o["output_type"] != "error" for o in cell["outputs"])
    texts = [o.get("text", "") for c in code for o in c["outputs"]]
    printed = "".join("".join(t) if isinstance(t, list) else t for t in texts)
    assert "MISSING" not in printed and "Traceback" not in printed
    assert printed.count("produced  E3a2/") == len(REQUIRED)
    text = NOTEBOOK.read_text(encoding="utf-8")
    assert no_private_dir_name(text) and "\\\\Users\\\\" not in text  # no local paths
