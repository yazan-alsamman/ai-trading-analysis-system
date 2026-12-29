"""Private-string scan (tools/trader_synth/private_scan.py). The private value hashes live in the
private folder, outside git. These tests need neither: they plant dummy values and their hashes
at run time, so the check is shown to fail on a planted copy with or without the private folder."""

import json
import re

import pytest

from tests.trader.test_e9_overview import needs_hashes, private_hits
from tools.trader_synth import private_scan as S
from tools.trader_synth import q2

DUMMY_ACCOUNT = "314159265"
DUMMY_NAME = "zorbaquill"
EXTRA = {"dummy account": S.sha256(DUMMY_ACCOUNT), "dummy name": S.sha256(DUMMY_NAME)}


def test_no_hash_is_kept_in_the_code():
    src = open(S.__file__, encoding="utf-8").read()
    assert not re.search(r"[0-9a-f]{64}", src)


@pytest.mark.parametrize("text, kind", [
    (f"login {DUMMY_ACCOUNT} on the demo", "dummy account"),
    (f"acct{DUMMY_ACCOUNT}x", "dummy account"),
    (f"report_{DUMMY_ACCOUNT}.html", "dummy account"),
    (f"owner {DUMMY_NAME.upper()} wrote", "dummy name"),
    (f"some/dir/{DUMMY_NAME}-files/x.txt", "dummy name"),
    (f"history_{DUMMY_NAME}_2026.xlsx", "dummy name"),
])  # fmt: skip
def test_a_planted_value_is_found(text, kind):
    assert kind in S.find(text, extra=EXTRA)
    assert kind not in S.find(text)  # only because of the planted hash
    assert kind in private_hits(text, extra=EXTRA)


def test_clean_text_passes():
    text = "seed 20261225, 1,809 traders, log loss 0.751539, sha 4734c2c9df2dd032"
    assert S.find(text, extra=EXTRA) == []
    assert private_hits(text, extra=EXTRA) == []


def test_shapes_still_apply():
    fake = "C:" + "/".join(["", "Users", "someone", "x"])  # a dummy path, built at run time
    assert "absolute Windows user path" in S.find(fake, structural=True)
    assert private_hits(fake.replace("/", "\\"))
    assert "demo persona file prefix" in private_hits("demo_revenge_x.html")


def test_without_the_private_folder_the_hash_part_is_skipped(monkeypatch, tmp_path):
    monkeypatch.delenv(S.PRIVATE_ENV, raising=False)
    assert S.hashes() == {} and "not set" in S.skip_reason()
    monkeypatch.setenv(S.PRIVATE_ENV, str(tmp_path))
    assert S.hashes() == {} and "missing" in S.skip_reason()
    assert "dummy name" in S.find(DUMMY_NAME, extra=EXTRA)  # planted values still work


def test_a_hashes_file_in_the_private_folder_is_read(monkeypatch, tmp_path):
    (tmp_path / S.HASHES_FILE).write_text(json.dumps({"hashes": EXTRA}), encoding="utf-8")
    monkeypatch.setenv(S.PRIVATE_ENV, str(tmp_path))
    assert S.skip_reason() is None
    assert S.find(f"x {DUMMY_ACCOUNT} {DUMMY_NAME}") == ["dummy account", "dummy name"]
    (tmp_path / S.HASHES_FILE).write_text(json.dumps({"hashes": {"bad": "123"}}), encoding="utf-8")
    with pytest.raises(ValueError):
        S.hashes()


def test_the_q2_aggregate_check_fails_on_a_planted_value(monkeypatch, tmp_path):
    (tmp_path / S.HASHES_FILE).write_text(json.dumps({"hashes": EXTRA}), encoding="utf-8")
    monkeypatch.setenv(S.PRIVATE_ENV, str(tmp_path))
    with pytest.raises(ValueError):
        q2.check_aggregates({"note": f"account {DUMMY_ACCOUNT}"})
    q2.check_aggregates({"note": "account hidden", "n": 1809})


@needs_hashes
def test_the_private_table_has_every_kind():
    assert set(S.hashes()) >= {"account number", "user name", "real trader file name"}
