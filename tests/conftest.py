"""Fixtures for Luxtronik EEV tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.luxtronik_eev.web import flatten_content

CAPTURE = json.loads(
    (Path(__file__).parent / "fixtures_web_hybrox5.json").read_text(encoding="utf-8")
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    return


@pytest.fixture
def web_values():
    """The Information page of a Hybrox 5: EEV heating 18.9 %, cooling 100 %."""
    return flatten_content(CAPTURE["content"])
