"""Luxtronik EEV: expansion valve openings from the controller's web interface.

Runs next to the main Luxtronik integration (BenPru/luxtronik), which talks
to the controller over port 8889 only; this one reads port 8214.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .web import LuxtronikEevCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]

type LuxtronikEevConfigEntry = ConfigEntry[LuxtronikEevCoordinator]


async def async_setup_entry(
    hass: HomeAssistant, entry: LuxtronikEevConfigEntry
) -> bool:
    """Set up from a config entry."""
    coordinator = LuxtronikEevCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: LuxtronikEevConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
