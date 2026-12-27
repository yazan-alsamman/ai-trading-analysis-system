"""Step E4b, part 0: the trader models are served in pure numpy.

- the numpy inference equals the libraries (LightGBM, scikit-learn) within 1e-9, with identical
  unclear and out-of-distribution decisions: on made-up inputs always, and on every training and
  validation trader when the private folder is configured;
- the run-time path (app/trader and the route) imports neither lightgbm nor scikit-learn;
- the team's core dependencies and Dockerfile are as they were before step E4a;
- the E4a files are unchanged, and the export tool never opens the test split.
"""

import inspect
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

from app.trader import classifier as rt

ROOT = Path(__file__).resolve().parents[2]
BEFORE_E4A = "ce6a40f~1"  # the commit before step E4a's first commit
TOLERANCE = 1e-9


def library():
    pytest.importorskip("lightgbm")
    pytest.importorskip("sklearn")
    from tools.trader_synth import export_runtime as X

    return X, X.load_library()


def made_up_inputs(n: int = 3000, seed: int = 5) -> np.ndarray:
    """Rows that reach every kind of split: medians, wide noise, NaN, exact zeros and extremes."""
    rng = np.random.default_rng(seed)
    medians = np.asarray(json.loads((rt.MODELS_DIR / "preprocessing.json").read_text())["medians"])
    k = len(rt.NUMERIC)
    num = medians * np.exp(rng.normal(0, 1.0, (n, k))) + rng.normal(0, 0.5, (n, k))
    num[rng.random((n, k)) < 0.15] = np.nan
    num[rng.random((n, k)) < 0.05] = 0.0
    num[rng.random((n, k)) < 0.01] = 1e6
    x = np.zeros((n, len(rt.input_columns())))
    x[:, :k] = num
    x[:, k : 2 * k] = np.isnan(num)
    col = 2 * k
    for values in rt.CATEGORICAL.values():
        pick = rng.integers(0, len(values) + 1, n)  # len(values) = missing
        for j in range(len(values)):
            x[:, col + j] = pick == j
        x[:, col + len(values)] = pick == len(values)
        col += len(values) + 1
    return x


def test_numpy_equals_the_libraries_on_made_up_inputs():
    X, lib = library()
    out = X.compare(made_up_inputs(), lib)
    assert max(out["max_abs_diff"].values()) <= TOLERANCE, out
    assert out["decisions_identical"] and out["ood_flags_identical"]
    assert out["unclear"] > 0  # the rule is exercised


def test_the_recorded_proof_passed():
    runtime = json.loads((rt.MODELS_DIR / "classifier_runtime.json").read_text(encoding="utf-8"))
    proof = runtime["equivalence"]
    assert proof["passed"] and proof["tolerance"] == TOLERANCE
    for split in ("train", "validation"):
        assert max(proof[split]["max_abs_diff"].values()) <= TOLERANCE
        assert proof[split]["decisions_identical"] and proof[split]["ood_flags_identical"]
    assert proof["train"]["rows"] == 8517 and proof["validation"]["rows"] == 1818


@pytest.mark.skipif(not os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"), reason="private data")
def test_numpy_equals_the_libraries_on_every_validation_trader():
    X, _ = library()
    proof = X.cmd_prove(Path(os.environ["TRADER_ANALYSIS_PRIVATE_DIR"]))
    assert proof["passed"], proof


BLOCKER = """
import sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in ('lightgbm', 'sklearn', 'joblib', 'tools'):
            raise ImportError('blocked at run time: ' + name)
sys.meta_path.insert(0, Block())
"""


def test_the_run_time_path_imports_neither_lightgbm_nor_scikit_learn():
    code = (
        BLOCKER
        + """
import gzip, json
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.trader import api
from app.trader.analysis import Sources
from app.trader.classifier import TraderClassifier
from app.trader.news import load_calendar
model = TraderClassifier.load()
model.classify({"no_sl_rate": 0.1, "style": "intraday"}, trades=40)
app = FastAPI(); app.include_router(api.router)
app.dependency_overrides[api.get_sources] = lambda: Sources(None, load_calendar(), "none")
data = open("tests/trader/fixtures/mt5_reports/scenario_fxpro_demo.html", "rb").read()
r = TestClient(app).post(api.ROUTE, files={"file": ("r.html", data, "text/html")})
assert r.status_code == 200, r.status_code
loaded = sorted(m for m in sys.modules if m.split('.')[0] in ('lightgbm', 'sklearn', 'joblib'))
print(json.dumps(loaded))
"""
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    assert json.loads(out.stdout.strip().splitlines()[-1]) == []


def git(*args) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    except OSError:
        return None
    return out.stdout if out.returncode == 0 else None


def test_core_dependencies_and_dockerfile_are_as_before_e4a():
    before = git("show", f"{BEFORE_E4A}:ai-service/pyproject.toml")
    if before is None:
        pytest.skip("git history not available")
    now = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert now["project"]["dependencies"] == tomllib.loads(before)["project"]["dependencies"]
    dockerfile = git("show", f"{BEFORE_E4A}:ai-service/Dockerfile")
    assert dockerfile is not None
    assert (ROOT / "Dockerfile").read_text(encoding="utf-8").replace("\r\n", "\n") == dockerfile
    assert "lightgbm>=4.5" in now["project"]["optional-dependencies"]["trader-train"]


def test_the_e4a_files_are_unchanged():
    manifest = json.loads((rt.MODELS_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert rt.sha256_file(rt.MODELS_DIR / "manifest.json") == rt.MANIFEST_SHA256
    for name, digest in manifest["files"].items():
        assert rt.sha256_file(rt.MODELS_DIR / name) == digest, name


def test_the_export_tool_never_opens_the_test_split():
    from tools.trader_synth import export_runtime as X

    source = inspect.getsource(X)
    # its only data access is load_split, which reads through read_table (it refuses "test")
    assert "read_parquet" not in source and "import pandas" not in source
    assert "load_split(private, split)" in source
    assert X.SPLITS == ("train", "validation")
