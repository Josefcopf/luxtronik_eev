"""EEV opening sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    ENTITY_ID_FORMAT,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import CONF_HOST, PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LuxtronikEevConfigEntry
from .const import CONF_ENTITY_PREFIX, DOMAIN, EEV_KEYS
from .web import LuxtronikEevCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuxtronikEevConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create one sensor per EEV row the controller shows."""
    coordinator = entry.runtime_data
    async_add_entities(
        LuxtronikEevSensor(coordinator, entry, key, index)
        for index, key in enumerate(EEV_KEYS)
        if coordinator.data.eev(index) is not None
    )


class LuxtronikEevSensor(CoordinatorEntity[LuxtronikEevCoordinator], SensorEntity):
    """Opening of one electronic expansion valve, in percent."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(
        self,
        coordinator: LuxtronikEevCoordinator,
        entry: LuxtronikEevConfigEntry,
        key: str,
        index: int,
    ) -> None:
        super().__init__(coordinator)
        self._index = index
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        # The same entity ids the patched main integration used, so existing
        # automations, statistics and dashboards keep working.
        self.entity_id = ENTITY_ID_FORMAT.format(
            f"{entry.data[CONF_ENTITY_PREFIX]}_{key}"
        )
        host = entry.data[CONF_HOST]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, host)},
            name="Luxtronik EEV",
            manufacturer="Alpha Innotec / Luxtronik",
            model="Webové rozhraní (port 8214)",
            configuration_url=f"http://{host}",
        )
        self._attr_native_value = coordinator.data.eev(index)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._attr_native_value = self.coordinator.data.eev(self._index)
        super()._handle_coordinator_update()
