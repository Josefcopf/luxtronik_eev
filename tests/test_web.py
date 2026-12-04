"""Tests for reading the controller's web interface (port 8214).

The messages are a Hybrox 5 (LP5V, V3.92.3) session captured in the browser,
trimmed to three sections; its web UI showed EEV heating 18.9 % and EEV
cooling 100.0 % at that moment.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from aiohttp import WSMsgType
import pytest

from custom_components.luxtronik_eev.web import (
    LuxWebError,
    async_read_web_values,
    first_page_id,
    flatten_content,
    parse_number,
)

_CAPTURE = json.loads(
    (Path(__file__).parent / "fixtures_web_hybrox5.json").read_text(encoding="utf-8")
)


def test_first_page_is_information():
    assert first_page_id(_CAPTURE["navigation"]) == "0xb03198"


def test_first_page_id_without_menu():
    with pytest.raises(LuxWebError):
        first_page_id({"type": "Navigation", "items": []})


def test_eev_rows_in_order():
    values = flatten_content(_CAPTURE["content"])
    assert values.eev(0) == 18.9
    assert values.eev(1) == 100.0
    assert values.eev(2) is None


def test_rows_keep_their_section():
    values = flatten_content(_CAPTURE["content"])
    assert ("Teploty", "TFL1", "30.2°C") in values.rows


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("18.9 %", 18.9),
        ("100.0 %", 100.0),
        ("-3,5°C", -3.5),
        ("Vypnuto", None),
        ("", None),
    ],
)
def test_parse_number(text, number):
    assert parse_number(text) == number


class _FakeWs:
    """Replays the controller's side of the session."""

    def __init__(self):
        self.sent: list[str] = []
        self._queue: list[str] = []

    async def send_str(self, data):
        self.sent.append(data)
        if data.startswith("LOGIN;"):
            self._queue.append(json.dumps(_CAPTURE["navigation"]))
        elif data.startswith("GET;"):
            # Noise first: a values frame and a non-JSON frame are skipped.
            self._queue += ['{"type":"values","items":[]}', "pong"]
            self._queue.append(json.dumps(_CAPTURE["content"]))

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._queue:
            raise StopAsyncIteration
        message = MagicMock()
        message.type = WSMsgType.TEXT
        message.data = self._queue.pop(0)
        return message

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


async def test_read_logs_in_and_fetches_information():
    ws = _FakeWs()
    session = MagicMock()
    session.ws_connect = MagicMock(return_value=ws)

    values = await async_read_web_values(session, "192.0.2.1")

    url = session.ws_connect.call_args.args[0]
    assert url == "ws://192.0.2.1:8214/"
    assert session.ws_connect.call_args.kwargs["protocols"] == ("Lux_WS",)
    assert ws.sent == ["LOGIN;999999", "GET;0xb03198"]
    assert values.eev(0) == 18.9


async def test_a_closed_connection_is_an_error():
    ws = _FakeWs()
    ws.send_str = lambda data: _noop()  # the controller never answers
    session = MagicMock()
    session.ws_connect = MagicMock(return_value=ws)
    with pytest.raises(LuxWebError):
        await async_read_web_values(session, "192.0.2.1")


async def _noop():
    return None


async def test_connection_errors_are_wrapped():
    session = MagicMock()
    session.ws_connect = MagicMock(side_effect=OSError("refused"))
    with pytest.raises(LuxWebError):
        await async_read_web_values(session, "192.0.2.1")
