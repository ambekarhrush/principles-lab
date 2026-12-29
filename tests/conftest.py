"""A check around every test."""

import sys

import pytest


@pytest.fixture(autouse=True)
def no_script_runs_out():
    """The agent keeps an answer when a later request fails, so a request that a test did not
    expect would pass unnoticed."""
    yield
    # pytest loads the file by its own name, and the tests that import from it as part of `tests`.
    loaded = [sys.modules.get(name) for name in ("test_desk_agent", "tests.test_desk_agent")]
    unexpected = [asked for m in loaded if m for asked in m.Model.ran_out]
    for m in filter(None, loaded):
        m.Model.ran_out.clear()
    assert not unexpected, "the agent asked the model more often than the test expects"
