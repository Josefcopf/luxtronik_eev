"""Constants for Luxtronik EEV."""

from __future__ import annotations

import logging
from typing import Final

DOMAIN: Final = "luxtronik_eev"
LOGGER = logging.getLogger(__package__)

CONF_ENTITY_PREFIX: Final = "entity_prefix"

# The main Luxtronik integration (BenPru/luxtronik), read only to prefill
# the setup form with its host and entity prefix.
LUXTRONIK_DOMAIN: Final = "luxtronik2"
LUXTRONIK_CONF_PREFIX: Final = "ha_sensor_prefix"

WEB_PORT: Final = 8214
WEB_SUBPROTOCOL: Final = "Lux_WS"
DEFAULT_PASSWORD: Final = "999999"
WEB_TIMEOUT: Final = 10.0
CONF_UPDATE_INTERVAL: Final = "update_interval"
# Seconds; the same choices as the main Luxtronik integration offers, so both
# can poll at the same pace.
UPDATE_INTERVAL_CHOICES: Final = (10, 30, 60, 300)
DEFAULT_UPDATE_INTERVAL: Final = 60

# Order of the "EEV" rows on the controller's Information page.
EEV_KEYS: Final = ("eev_heating", "eev_cooling")
