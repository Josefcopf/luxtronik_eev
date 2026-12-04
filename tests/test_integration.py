"""Tests for the Luxtronik EEV integration, run in a real Home Assistant."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.luxtronik_eev.const import CONF_ENTITY_PREFIX, DOMAIN
from custom_components.luxtronik_eev.web import (
    LuxWebAuthError,
    LuxWebError,
    LuxWebValues,
)

READ = "custom_components.luxtronik_eev.web.async_read_web_values"
READ_FLOW = "custom_components.luxtronik_eev.config_flow.async_read_web_values"
PREFIX = "luxtronik_331012_0432"


async def test_form_is_prefilled_from_luxtronik(hass: HomeAssistant):
    MockConfigEntry(
        domain="luxtronik2",
        data={CONF_HOST: "192.168.68.53", "port": 8889, "ha_sensor_prefix": PREFIX},
    ).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    assert defaults == {
        CONF_HOST: "192.168.68.53",
        CONF_PASSWORD: "999999",
        CONF_ENTITY_PREFIX: PREFIX,
    }


async def test_flow_creates_entry(hass: HomeAssistant, web_values):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with (
        patch(READ_FLOW, AsyncMock(return_value=web_values)),
        patch(READ, AsyncMock(return_value=web_values)),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: " 192.168.68.53 ",
                CONF_PASSWORD: "999999",
                CONF_ENTITY_PREFIX: PREFIX,
            },
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_HOST: "192.168.68.53",
        CONF_PASSWORD: "999999",
        CONF_ENTITY_PREFIX: PREFIX,
    }


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (LuxWebError("refused"), "cannot_connect"),
        (LuxWebAuthError("empty menu"), "invalid_auth"),
    ],
)
async def test_flow_errors(hass: HomeAssistant, side_effect, error):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(READ_FLOW, AsyncMock(side_effect=side_effect)):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.0.2.1", CONF_PASSWORD: "x", CONF_ENTITY_PREFIX: PREFIX},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_flow_rejects_a_page_without_eev(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(READ_FLOW, AsyncMock(return_value=LuxWebValues())):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.0.2.1",
                CONF_PASSWORD: "999999",
                CONF_ENTITY_PREFIX: PREFIX,
            },
        )
    assert result["errors"] == {"base": "no_eev"}


def _entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id="192.168.68.53",
        data={
            CONF_HOST: "192.168.68.53",
            CONF_PASSWORD: "999999",
            CONF_ENTITY_PREFIX: PREFIX,
        },
    )


async def test_sensors_keep_the_old_entity_ids(hass: HomeAssistant, web_values):
    """Automations built on the patched main integration keep working."""
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(READ, AsyncMock(return_value=web_values)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    heating = hass.states.get(f"sensor.{PREFIX}_eev_heating")
    cooling = hass.states.get(f"sensor.{PREFIX}_eev_cooling")
    assert heating.state == "18.9"
    assert cooling.state == "100.0"
    assert heating.attributes["unit_of_measurement"] == "%"
    assert heating.attributes["state_class"] == "measurement"
    ent = er.async_get(hass).async_get(f"sensor.{PREFIX}_eev_heating")
    assert ent.unique_id == "192.168.68.53_eev_heating"
    assert ent.platform == DOMAIN


async def test_unreachable_controller_retries_setup(hass: HomeAssistant):
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(READ, AsyncMock(side_effect=LuxWebError("refused"))):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_RETRY


async def test_values_follow_updates_and_outages(hass: HomeAssistant, web_values):
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(READ, AsyncMock(return_value=web_values)):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    coordinator = entry.runtime_data

    newer = LuxWebValues(
        rows=[
            ("Výstupy", "EEV topení", "43.7 %"),
            ("Výstupy", "EEV chlazení", "100.0 %"),
        ]
    )
    with patch(READ, AsyncMock(return_value=newer)):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert hass.states.get(f"sensor.{PREFIX}_eev_heating").state == "43.7"

    with patch(READ, AsyncMock(side_effect=LuxWebError("timeout"))):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert hass.states.get(f"sensor.{PREFIX}_eev_heating").state == "unavailable"


async def test_unload(hass: HomeAssistant, web_values):
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(READ, AsyncMock(return_value=web_values)):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.NOT_LOADED


def _old_entity(hass: HomeAssistant, key: str) -> str:
    """Register an EEV sensor the way the patched luxtronik2 did."""
    entity_id = f"sensor.{PREFIX}_{key}"
    er.async_get(hass).async_get_or_create(
        "sensor", "luxtronik2", entity_id, suggested_object_id=f"{PREFIX}_{key}"
    )
    return entity_id


async def test_flow_takes_over_orphaned_entity_ids(hass: HomeAssistant, web_values):
    """After reinstalling the official luxtronik2 the old ids are orphans."""
    old = [_old_entity(hass, key) for key in ("eev_heating", "eev_cooling")]
    for entity_id in old:
        hass.states.async_set(entity_id, "unavailable", {"restored": True})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with (
        patch(READ_FLOW, AsyncMock(return_value=web_values)),
        patch(READ, AsyncMock(return_value=web_values)),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.68.53",
                CONF_PASSWORD: "999999",
                CONF_ENTITY_PREFIX: PREFIX,
            },
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    registry = er.async_get(hass)
    for entity_id in old:
        entry = registry.async_get(entity_id)
        assert entry.platform == DOMAIN, entity_id
    assert hass.states.get(f"sensor.{PREFIX}_eev_heating").state == "18.9"
    assert registry.async_get(f"sensor.{PREFIX}_eev_heating_2") is None


async def test_flow_refuses_while_the_patched_version_still_runs(
    hass: HomeAssistant, web_values
):
    entity_id = _old_entity(hass, "eev_heating")
    hass.states.async_set(entity_id, "43.7", {"unit_of_measurement": "%"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(READ_FLOW, AsyncMock(return_value=web_values)):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.68.53",
                CONF_PASSWORD: "999999",
                CONF_ENTITY_PREFIX: PREFIX,
            },
        )
    assert result["errors"] == {"base": "old_provider_running"}
    assert er.async_get(hass).async_get(entity_id).platform == "luxtronik2"


async def _setup(hass: HomeAssistant, web_values, options=None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192.168.68.53",
        data={
            CONF_HOST: "192.168.68.53",
            CONF_PASSWORD: "999999",
            CONF_ENTITY_PREFIX: PREFIX,
        },
        options=options or {},
    )
    entry.add_to_hass(hass)
    with patch(READ, AsyncMock(return_value=web_values)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_default_interval_is_one_minute(hass: HomeAssistant, web_values):
    entry = await _setup(hass, web_values)
    assert entry.runtime_data.update_interval.total_seconds() == 60


async def test_stored_interval_is_used(hass: HomeAssistant, web_values):
    entry = await _setup(hass, web_values, {"update_interval": 30})
    assert entry.runtime_data.update_interval.total_seconds() == 30


async def test_options_flow_changes_interval_and_reloads(
    hass: HomeAssistant, web_values
):
    entry = await _setup(hass, web_values)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    assert defaults == {"update_interval": "60"}
    with patch(READ, AsyncMock(return_value=web_values)):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"update_interval": "10"}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"update_interval": 10}
    assert entry.runtime_data.update_interval.total_seconds() == 10
    assert hass.states.get(f"sensor.{PREFIX}_eev_heating").state == "18.9"
