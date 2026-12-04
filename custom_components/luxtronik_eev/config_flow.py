"""Config flow for Luxtronik EEV."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_ENTITY_PREFIX,
    CONF_UPDATE_INTERVAL,
    DEFAULT_PASSWORD,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    EEV_KEYS,
    LUXTRONIK_CONF_PREFIX,
    LUXTRONIK_DOMAIN,
    UPDATE_INTERVAL_CHOICES,
)
from .web import LuxWebAuthError, LuxWebError, async_read_web_values


class LuxtronikEevConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the controller and check that its web interface shows an EEV."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LuxtronikEevOptionsFlow:
        return LuxtronikEevOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()
            try:
                values = await async_read_web_values(
                    async_get_clientsession(self.hass),
                    host,
                    user_input[CONF_PASSWORD],
                )
            except LuxWebAuthError:
                errors["base"] = "invalid_auth"
            except LuxWebError:
                errors["base"] = "cannot_connect"
            else:
                prefix = user_input[CONF_ENTITY_PREFIX].strip()
                if values.eev(0) is None:
                    errors["base"] = "no_eev"
                elif not self._free_old_entity_ids(prefix):
                    errors["base"] = "old_provider_running"
                else:
                    return self.async_create_entry(
                        title=f"Luxtronik EEV @ {host}",
                        data={
                            CONF_HOST: host,
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                            CONF_ENTITY_PREFIX: prefix,
                        },
                    )

        defaults = user_input or self._defaults_from_luxtronik()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
                    vol.Required(
                        CONF_PASSWORD,
                        default=defaults.get(CONF_PASSWORD, DEFAULT_PASSWORD),
                    ): str,
                    vol.Required(
                        CONF_ENTITY_PREFIX,
                        default=defaults.get(CONF_ENTITY_PREFIX, "luxtronik"),
                    ): str,
                }
            ),
            errors=errors,
        )

    def _free_old_entity_ids(self, prefix: str) -> bool:
        """Release the EEV entity ids a patched main integration left behind.

        A patched luxtronik2 once created sensor.<prefix>_eev_heating/_cooling.
        The official one does not, so after reinstalling it those registry
        entries are orphans holding the ids; this integration would otherwise
        get "_2" ids and existing automations would miss it. History and
        statistics are keyed by entity id, so they carry over.

        Returns False while the patched integration still provides them (a
        live, not restored, state): taking the id then would break it.
        """
        registry = er.async_get(self.hass)
        orphans = []
        for key in EEV_KEYS:
            entity_id = f"sensor.{prefix}_{key}"
            old = registry.async_get(entity_id)
            if old is None or old.platform != LUXTRONIK_DOMAIN:
                continue
            state = self.hass.states.get(entity_id)
            if state is not None and not state.attributes.get("restored"):
                return False
            orphans.append(entity_id)
        for entity_id in orphans:
            registry.async_remove(entity_id)
        return True

    def _defaults_from_luxtronik(self) -> dict[str, str]:
        """Prefill host and prefix from the main Luxtronik integration."""
        for entry in self.hass.config_entries.async_entries(LUXTRONIK_DOMAIN):
            host = entry.data.get(CONF_HOST)
            if host:
                return {
                    CONF_HOST: host,
                    CONF_ENTITY_PREFIX: entry.data.get(
                        LUXTRONIK_CONF_PREFIX, "luxtronik"
                    ),
                }
        return {}


class LuxtronikEevOptionsFlow(OptionsFlowWithReload):
    """Choose how often the web interface is read; the entry reloads on save."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_UPDATE_INTERVAL: int(user_input[CONF_UPDATE_INTERVAL])}
            )
        current = self.config_entry.options.get(
            CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_UPDATE_INTERVAL, default=str(current)
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[str(s) for s in UPDATE_INTERVAL_CHOICES],
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key=CONF_UPDATE_INTERVAL,
                        )
                    )
                }
            ),
        )
