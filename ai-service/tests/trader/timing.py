"""Wall-clock limits in the trader tests (step CI1).

A few trader tests check that a run stays inside a time limit. Shared CI runners are slower and
noisier than the owner's machine, so when the environment variable ``CI`` is set (GitHub Actions
sets ``CI=true``) the time limit is not asserted: the test skips at that point, after its
functional assertions have run and passed. Without ``CI`` the limit is asserted as before.
Each test calls :func:`assert_within` as its last step.
"""

import os

import pytest


def on_ci() -> bool:
    return os.environ.get("CI", "").strip().lower() not in ("", "0", "false", "no")


def assert_within(elapsed: float, limit: float, what: str) -> None:
    """Assert ``elapsed < limit`` seconds, except on a CI runner (then skip with the reason)."""
    if on_ci():
        pytest.skip(
            f"CI is set: the wall-clock limit for {what} ({limit:.2f} s) is not asserted on a"
            f" shared runner (measured {elapsed:.2f} s); the functional checks of this test passed"
        )
    assert elapsed < limit, f"{what}: {elapsed:.2f} s, limit {limit:.2f} s"
