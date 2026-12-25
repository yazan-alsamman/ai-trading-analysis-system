"""Step E8a, part B: the freeze in docs/trader/freeze_E8.md. Five manifests, in order: the
original one (the final test ran on it), then the E8a2, E6 narrative, E6b time-limit and E12
price-source ones (all after the test). Each stays recorded; the served files match the last
one."""

import hashlib
import re
from pathlib import Path

from app.trader.engine.config import file_hash

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "trader" / "freeze_E8.md"
ROW = re.compile(r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \|$")
MANIFEST_SHA256 = "c032904abece2e94ca3dfc5a4e6890333514bbaadc680da863ca078eb488f990"
AFTER = re.compile(r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \| (changed|unchanged|new) \|$")
E8A2_MANIFEST_SHA256 = "47c3b23ecedbfc7a2b8c48302f021ca170ef250c6cf42bb72ecf256a3e44da95"
E8A2_CHANGED = {
    "app/trader/engine/report_v3.py",
    "app/trader/analysis/schema/report_v3.schema.json",
}
E8A2_NEW = {"app/trader/price_guard.py"}
E6_ROW = re.compile(
    r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \| (changed|unchanged|new) in E6 \|$"
)
E6_MANIFEST_SHA256 = "807313155311c9e55bbdb07b552e431cd56e6b33a05a0d0ba2916df28b9715ec"
E6_CHANGED = E8A2_CHANGED
E6_NEW = {
    "app/trader/config/narrative_v1.toml",
    "app/trader/narrative/__init__.py",
    "app/trader/narrative/payload.py",
    "app/trader/narrative/template.py",
    "app/trader/narrative/check.py",
    "app/trader/narrative/llm.py",
    "app/trader/api.py",
}
E6B_ROW = re.compile(
    r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \| (changed|unchanged) in E6b \|$"
)
E6B_MANIFEST_SHA256 = "64cb18513cdf710beea32d2cd15679944cf343e7478cbc2526372bb9061b228a"
E6B_CHANGED = {"app/trader/config/narrative_v1.toml", "app/trader/narrative/__init__.py"}
E12_ROW = re.compile(
    r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \| (changed|unchanged|new) in E12 \|$"
)
E12_MANIFEST_SHA256 = "584fc3b698190d16616c8e9c91cf0ee1d4132907070dd949e18ac650a314bb5c"
E12_CHANGED = {"app/trader/api.py"}
E12_NEW = {"app/trader/market/backend_candles.py"}


def rows() -> list[tuple[str, str]]:
    text = DOC.read_text(encoding="utf-8")
    return [m.groups() for line in text.splitlines() if (m := ROW.match(line))]


def after_rows() -> list[tuple[str, str, str]]:
    text = DOC.read_text(encoding="utf-8")
    return [m.groups() for line in text.splitlines() if (m := AFTER.match(line))]


def test_the_freeze_lists_the_served_artifacts():
    paths = [p for p, _ in rows()]
    assert len(paths) == 19 == len(set(paths))
    for needed in ("app/trader/config/score_v3.toml", "app/trader/config/price_export.toml",
                   "app/trader/models/classifier_runtime.json",
                   "app/trader/models/layer_b_logistic.json", "app/trader/weak_points.py",
                   "app/trader/style_change.py", "app/trader/final_score.py",
                   "app/trader/analysis/schema/report_v3.schema.json"):  # fmt: skip
        assert needed in paths


def e6_rows() -> list[tuple[str, str, str]]:
    text = DOC.read_text(encoding="utf-8")
    return [m.groups() for line in text.splitlines() if (m := E6_ROW.match(line))]


def e6b_rows() -> list[tuple[str, str, str]]:
    text = DOC.read_text(encoding="utf-8")
    return [m.groups() for line in text.splitlines() if (m := E6B_ROW.match(line))]


def e12_rows() -> list[tuple[str, str, str]]:
    text = DOC.read_text(encoding="utf-8")
    return [m.groups() for line in text.splitlines() if (m := E12_ROW.match(line))]


def test_only_the_after_the_test_files_differ_from_the_original_freeze():
    changed = {p for p, sha in rows() if file_hash((ROOT / p).read_bytes()) != sha}
    assert changed == E8A2_CHANGED | E6_CHANGED


def test_the_e8a2_manifest_stays_recorded():
    after = after_rows()
    assert len(after) == 20 == len({p for p, _, _ in after})
    assert [p for p, _, _ in after[:19]] == [p for p, _ in rows()]
    assert {p for p, _, c in after if c == "changed"} == E8A2_CHANGED
    assert {p for p, _, c in after if c == "new"} == E8A2_NEW
    original = dict(rows())
    for path, sha, status in after:
        assert (sha == original.get(path)) is (status == "unchanged"), path
        if path not in E6_CHANGED:  # changed again in E6
            assert file_hash((ROOT / path).read_bytes()) == sha, path
    text = "".join(f"{sha}  {p}\n" for p, sha, _ in after)
    assert hashlib.sha256(text.encode()).hexdigest() == E8A2_MANIFEST_SHA256
    assert f"`{E8A2_MANIFEST_SHA256}`" in DOC.read_text(encoding="utf-8")


def test_the_narrative_manifest_stays_recorded():
    rows_e6, e8a2 = e6_rows(), {p: sha for p, sha, _ in after_rows()}
    assert len(rows_e6) == 27 == len({p for p, _, _ in rows_e6})
    assert [p for p, _, _ in rows_e6[:20]] == list(e8a2)
    assert {p for p, _, c in rows_e6 if c == "changed"} == E6_CHANGED
    assert {p for p, _, c in rows_e6 if c == "new"} == E6_NEW
    for path, sha, status in rows_e6:
        assert (sha == e8a2.get(path)) is (status == "unchanged"), path
        if path not in E6B_CHANGED | E12_CHANGED:  # changed again in E6b or E12
            assert file_hash((ROOT / path).read_bytes()) == sha, path
    text = "".join(f"{sha}  {p}\n" for p, sha, _ in rows_e6)
    assert hashlib.sha256(text.encode()).hexdigest() == E6_MANIFEST_SHA256
    assert f"`{E6_MANIFEST_SHA256}`" in DOC.read_text(encoding="utf-8")


def test_the_time_limit_manifest_stays_recorded():
    rows_b, e6 = e6b_rows(), {p: sha for p, sha, _ in e6_rows()}
    assert [p for p, _, _ in rows_b] == list(e6)
    assert {p for p, _, c in rows_b if c == "changed"} == E6B_CHANGED
    for path, sha, status in rows_b:
        if path not in E12_CHANGED:  # changed again in E12
            assert file_hash((ROOT / path).read_bytes()) == sha, path
        assert (sha == e6[path]) is (status == "unchanged"), path
    text = "".join(f"{sha}  {p}\n" for p, sha, _ in rows_b)
    assert hashlib.sha256(text.encode()).hexdigest() == E6B_MANIFEST_SHA256
    doc = DOC.read_text(encoding="utf-8")
    order = [MANIFEST_SHA256, E8A2_MANIFEST_SHA256, E6_MANIFEST_SHA256, E6B_MANIFEST_SHA256,
             E12_MANIFEST_SHA256]  # fmt: skip
    positions = [doc.index(f"`{h}`") for h in order]
    assert positions == sorted(positions)
    assert (
        doc.index("## After the test (narrative")
        < doc.index("### After the test: the narrative")
        < doc.index("### After the test: the price sources")
    )


def test_every_served_file_matches_the_price_source_manifest():
    rows_c, e6b = e12_rows(), {p: sha for p, sha, _ in e6b_rows()}
    assert len(rows_c) == 28 == len({p for p, _, _ in rows_c})
    assert [p for p, _, _ in rows_c[:27]] == list(e6b)
    assert {p for p, _, c in rows_c if c == "changed"} == E12_CHANGED
    assert {p for p, _, c in rows_c if c == "new"} == E12_NEW
    for path, sha, status in rows_c:
        assert file_hash((ROOT / path).read_bytes()) == sha, path
        assert (sha == e6b.get(path)) is (status == "unchanged"), path
    text = "".join(f"{sha}  {p}\n" for p, sha, _ in rows_c)
    assert hashlib.sha256(text.encode()).hexdigest() == E12_MANIFEST_SHA256


def test_the_manifest_hash():
    text = "".join(f"{sha}  {p}\n" for p, sha in rows())
    assert hashlib.sha256(text.encode()).hexdigest() == MANIFEST_SHA256
    assert f"`{MANIFEST_SHA256}`" in DOC.read_text(encoding="utf-8")


def test_known_hashes_agree_with_the_runtime_constants():
    from app.trader.classifier import FLOOR, RUNTIME_MANIFEST_SHA256
    from app.trader.engine.report_v3 import ENGINE_VERSION
    from app.trader.final_score import LAYER_B_RUNTIME_SHA256

    found = {p: sha for p, sha, _ in e12_rows()}
    assert found["app/trader/models/classifier_runtime.json"] == RUNTIME_MANIFEST_SHA256
    assert found["app/trader/models/layer_b_runtime.json"] == LAYER_B_RUNTIME_SHA256
    assert found["app/trader/config/score_v3.toml"] == (
        "20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e"
    )
    assert FLOOR == 0.005 and ENGINE_VERSION == "trader-eval/0.7"
