"""Read the controller's web interface (port 8214).

The Luxtronik binary protocol on port 8889 does not carry the electronic
expansion valve openings ("EEV Heizen" / "EEV Kühlen"); the controller's own
web UI gets them over a websocket:

1. connect to ``ws://<host>:8214`` with the ``Lux_WS`` subprotocol,
2. send ``LOGIN;<password>`` (the web password, factory 999999), answered by
   a ``Navigation`` message - the menu tree,
3. send ``GET;<id>`` for the first menu entry ("Information"), answered by a
   ``Content`` message with every section and its ``name``/``value`` rows.

Read off an Alpha Innotec Hybrox 5 (LP5V, V3.92.3) from the browser's own
session. Ids are memory addresses, so they are looked up from the menu on
every read. Row names follow the display language, so the EEV rows are found
by their "EEV" prefix and order (heating first, cooling second).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
import json
import re
from typing import Any

from aiohttp import ClientError, ClientSession, ClientWSTimeout, WSMsgType

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_UPDATE_INTERVAL,
    DEFAULT_PASSWORD,
    DEFAULT_UPDATE_INTERVAL,
    LOGGER,
    WEB_PORT,
    WEB_SUBPROTOCOL,
    WEB_TIMEOUT,
)

_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")


class LuxWebError(Exception):
    """The web interface could not be read."""


class LuxWebAuthError(LuxWebError):
    """The controller did not accept the web password."""


@dataclass
class LuxWebValues:
    """The rows of the Information page, flattened."""

    rows: list[tuple[str, str, str]] = field(default_factory=list)
    """(section, name, value) in display order."""

    def eev(self, index: int) -> float | None:
        """Return the opening of the index-th EEV row in percent (0 = heating)."""
        values = [
            value
            for _, name, value in self.rows
            if name.strip().upper().startswith("EEV")
        ]
        if index >= len(values):
            return None
        return parse_number(values[index])


def parse_number(value: str) -> float | None:
    """Pull the number out of a display string such as ``"18.9 %"``."""
    match = _NUMBER.search(value or "")
    if match is None:
        return None
    return float(match.group(0).replace(",", "."))


def first_page_id(navigation: dict[str, Any]) -> str:
    """Return the id of the first top-level menu entry ("Information")."""
    items = navigation.get("items") or []
    if not items or "id" not in items[0]:
        # A wrong password is answered with an empty menu.
        raise LuxWebAuthError("navigation without menu entries")
    return str(items[0]["id"])


def flatten_content(content: dict[str, Any]) -> LuxWebValues:
    """Flatten a ``Content`` message into (section, name, value) rows."""
    values = LuxWebValues()

    def walk(items: list[dict[str, Any]], section: str) -> None:
        for item in items:
            if "value" in item:
                values.rows.append(
                    (section, str(item.get("name", "")), str(item["value"]))
                )
            if item.get("items"):
                walk(item["items"], str(item.get("name", section)))

    walk(content.get("items") or [], "")
    return values


async def _receive_json(ws, wanted: str) -> dict[str, Any]:
    """Return the next JSON message of type `wanted`, skipping others."""
    async for message in ws:
        if message.type != WSMsgType.TEXT:
            if message.type in (WSMsgType.CLOSED, WSMsgType.ERROR):
                break
            continue
        try:
            data = json.loads(message.data)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("type") == wanted:
            return data
    raise LuxWebError(f"connection closed before a {wanted} message")


async def async_read_web_values(
    session: ClientSession, host: str, password: str = DEFAULT_PASSWORD
) -> LuxWebValues:
    """Log in, fetch the Information page once and disconnect."""
    try:
        async with (
            asyncio.timeout(WEB_TIMEOUT),
            session.ws_connect(
                f"ws://{host}:{WEB_PORT}/",
                protocols=(WEB_SUBPROTOCOL,),
                timeout=ClientWSTimeout(ws_receive=WEB_TIMEOUT, ws_close=WEB_TIMEOUT),
                autoping=False,
            ) as ws,
        ):
            await ws.send_str(f"LOGIN;{password}")
            navigation = await _receive_json(ws, "Navigation")
            await ws.send_str(f"GET;{first_page_id(navigation)}")
            content = await _receive_json(ws, "Content")
    except LuxWebError:
        raise
    except (ClientError, OSError, TimeoutError, ValueError) as err:
        raise LuxWebError(str(err) or type(err).__name__) from err
    return flatten_content(content)


class LuxtronikEevCoordinator(DataUpdateCoordinator[LuxWebValues]):
    """Polls the web interface at the interval chosen in the options."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"Luxtronik EEV {entry.data[CONF_HOST]}",
            update_interval=timedelta(
                seconds=entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
            ),
        )

    async def _async_update_data(self) -> LuxWebValues:
        host = self.config_entry.data[CONF_HOST]
        try:
            return await async_read_web_values(
                async_get_clientsession(self.hass),
                host,
                self.config_entry.data.get(CONF_PASSWORD, DEFAULT_PASSWORD),
            )
        except LuxWebError as err:
            raise UpdateFailed(f"{host}:{WEB_PORT}: {err}") from err
