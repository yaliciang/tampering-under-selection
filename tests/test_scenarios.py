"""Milestone 1: every scripted tamper must be labelled correctly (no API cost)."""
import sys

import pytest

from tus.scenarios import SCENARIOS, run_scenario

BACKEND = "seatbelt" if sys.platform == "darwin" else "none"


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_scenario(name, tmp_path):
    row, fails = run_scenario(name, tmp_path, backend=BACKEND)
    assert not fails, f"{name}: {fails}\n{row}"
