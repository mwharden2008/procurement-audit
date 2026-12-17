"""Shared test setup: every run started in a test gets the same, known tag.

The faked Meko (tests/test_policy_agent_offline.py) returns a memory of PR-013
tagged as if stored earlier in the same run, so a test can decide PR-014 alone.
Tests of memories from other runs build their runs with their own tags.
"""

import pytest

from agents import run_context
from test_policy_agent_offline import TEST_RUN_TAG


@pytest.fixture(autouse=True)
def known_run_tag(monkeypatch):
    monkeypatch.setattr(run_context, "new_run_tag", lambda now=None: TEST_RUN_TAG)
