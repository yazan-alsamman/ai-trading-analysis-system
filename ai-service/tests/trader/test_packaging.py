"""The installed package carries every data file of app/trader (steps E11 and CI1).

The Docker image installs ai-service with ``pip install .``, a regular install: a data file that
``[tool.setuptools.package-data]`` does not list is left out, and the evaluate route then fails
(no calendar, no configs, no model files).

Two checks:

* always (no setuptools needed): every non-.py file under app/trader is matched by one of the
  ``app.trader`` package-data patterns of pyproject.toml, read with tomllib and matched the way
  setuptools globs them (one path part per pattern part, ``*`` never matches a leading dot);
* when setuptools can build wheels in this interpreter: a wheel is built offline from a copy of
  the source in ``tmp_path`` (the repository is not written to) and holds every such file.

Each check is also run on a copy with one planted unmatched file, which it must report.
"""

import importlib.util
import shutil
import subprocess
import sys
import tomllib
import zipfile
from fnmatch import fnmatchcase
from importlib.metadata import version
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]  # ai-service
PACKAGE = "app.trader"
PLANTED = "app/trader/models/extra/planted.bin"  # a nested folder: no pattern reaches it


def can_build_wheels() -> bool:
    """setuptools, plus the wheel package unless setuptools builds wheels itself (70.1+)."""
    if importlib.util.find_spec("setuptools") is None:
        return False
    if importlib.util.find_spec("wheel") is not None:
        return True
    major, minor = (int(x) for x in version("setuptools").split(".")[:2])
    return (major, minor) >= (70, 1)


needs_wheels = pytest.mark.skipif(
    not can_build_wheels(),
    reason="building the wheel offline needs setuptools (and the wheel package before setuptools"
    " 70.1) in this interpreter; the pattern check above runs without it",
)


def data_files(root: Path = ROOT) -> list[str]:
    """Every non-.py file under app/trader, relative to ``root``, in posix form."""
    return sorted(
        p.relative_to(root).as_posix()
        for p in (root / "app" / "trader").rglob("*")
        if p.is_file() and p.suffix not in (".py", ".pyc") and "__pycache__" not in p.parts
    )


def package_patterns(root: Path = ROOT) -> dict[str, list[str]]:
    """The package-data patterns of app.trader and its subpackages, keyed by package folder."""
    with (root / "pyproject.toml").open("rb") as f:
        table = tomllib.load(f)["tool"]["setuptools"]["package-data"]
    assert not {"", "*"} & set(table), "a pattern for every package: extend this check first"
    return {
        key.replace(".", "/"): list(patterns)
        for key, patterns in table.items()
        if key == PACKAGE or key.startswith(PACKAGE + ".")
    }


def glob_part(name: str, pattern: str) -> bool:
    """One path part against one pattern part, as glob does it: a leading dot is never wild."""
    if name.startswith(".") and not pattern.startswith("."):
        return False
    return fnmatchcase(name, pattern)


def matched(path: str, folder: str, pattern: str) -> bool:
    if not path.startswith(folder + "/"):
        return False
    parts, wanted = path[len(folder) + 1 :].split("/"), pattern.split("/")
    assert "**" not in wanted, "recursive patterns: extend this check first"
    return len(parts) == len(wanted) and all(map(glob_part, parts, wanted))


def unmatched(root: Path = ROOT) -> list[str]:
    patterns = package_patterns(root)
    return [
        path
        for path in data_files(root)
        if not any(
            matched(path, folder, pattern)
            for folder, listed in patterns.items()
            for pattern in listed
        )
    ]


def source_copy(tmp_path: Path, planted: bool) -> Path:
    src = tmp_path / ("planted" if planted else "src")
    src.mkdir()
    shutil.copy2(ROOT / "pyproject.toml", src / "pyproject.toml")
    shutil.copytree(ROOT / "app", src / "app", ignore=shutil.ignore_patterns("__pycache__"))
    if planted:
        (src / PLANTED).parent.mkdir(parents=True)
        (src / PLANTED).write_bytes(b"not listed in package-data")
    return src


def wheel_missing(src: Path, dist: Path) -> list[str]:
    done = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation",
         "--no-index", "-q", "-w", str(dist)],
        cwd=src, capture_output=True, text=True, timeout=600,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    (wheel,) = dist.glob("*.whl")
    names = set(zipfile.ZipFile(wheel).namelist())
    expected = data_files(src)
    assert len(expected) >= 28
    return [name for name in expected if name not in names]


# --- without setuptools --------------------------------------------------------------------------


def test_the_package_data_patterns_match_every_trader_data_file():
    assert len(data_files()) >= 28
    assert unmatched() == []


def test_the_pattern_check_reports_a_planted_unmatched_file(tmp_path):
    assert unmatched(source_copy(tmp_path, planted=True)) == [PLANTED]


def test_the_glob_rules_of_the_pattern_check():
    assert matched("app/trader/config/a.toml", "app/trader", "config/*")
    assert not matched("app/trader/config/sub/a.toml", "app/trader", "config/*")
    assert not matched("app/trader/models/.gitattributes", "app/trader", "models/*")
    assert matched("app/trader/models/.gitattributes", "app/trader", "models/.gitattributes")
    assert not matched("app/traderx/config/a.toml", "app/trader", "config/*")


# --- with setuptools: the wheel itself -----------------------------------------------------------


@needs_wheels
def test_the_wheel_holds_every_trader_data_file(tmp_path):
    assert wheel_missing(source_copy(tmp_path, planted=False), tmp_path / "dist") == []


@needs_wheels
def test_the_wheel_check_reports_a_planted_unmatched_file(tmp_path):
    src = source_copy(tmp_path, planted=True)
    assert wheel_missing(src, tmp_path / "dist-planted") == [PLANTED]
