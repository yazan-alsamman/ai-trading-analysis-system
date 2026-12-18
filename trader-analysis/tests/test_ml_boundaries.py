"""Structure rules for ml/: app/ never imports it; one reader of the dataset; no team code."""

import ast
from pathlib import Path

from ml import ROOT

APP = ROOT / "app"
ML = ROOT / "ml"


def imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found |= {f"{node.module}.{a.name}" for a in node.names}
    return found


def test_app_never_imports_ml():
    for path in APP.rglob("*.py"):
        bad = [m for m in imports(path) if m == "ml" or m.startswith("ml.")]
        assert not bad, f"{path.relative_to(ROOT)} imports {bad}"


def test_ml_imports_no_team_code():
    for path in ML.rglob("*.py"):
        for module in imports(path):
            assert not module.startswith(("ai_service", "ai-service", "mobile", "backend"))
        assert "ai-service" not in path.read_text(encoding="utf-8").replace(
            "ai-service/app/data/mt5.py", ""
        )


def test_only_the_access_layer_reads_the_dataset():
    for path in ML.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        reads = any(
            w in text for w in ("read_table(", "ParquetFile(", "ParquetDataset(", "read_parquet(")
        )
        assert reads == (path.name == "access.py"), path.relative_to(ROOT)


def test_only_data_verification_uses_the_raw_loader():
    # holidays.py: a data-verification step too (bar presence only), its raw read is lazy in main()
    allowed = {"build.py", "verify.py", "bars.py", "timecheck.py", "holidays.py"}
    for path in ML.rglob("*.py"):
        if path.name in allowed:
            continue
        assert "ml.data.bars" not in imports(path) and "ml.data.build" not in imports(path), (
            path.name
        )


def test_model_modules_go_through_the_lockbox():
    assert "lockbox.guard(" in (ML / "data" / "access.py").read_text(encoding="utf-8")
