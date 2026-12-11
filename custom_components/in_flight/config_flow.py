"""Config flow: choose which people are followed. Options: change them."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import CONF_PERSONS, DOMAIN, FR24_DOMAIN


def _schema(default: list[str] | None = None) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_PERSONS, default=default or []): EntitySelector(
                EntitySelectorConfig(domain="person", multiple=True)
            )
        }
    )


class InFlightConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up In Flight once."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> InFlightOptionsFlow:
        return InFlightOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self.hass.config_entries.async_entries(FR24_DOMAIN):
            return self.async_abort(reason="flightradar24_missing")
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_PERSONS]:
                return self.async_create_entry(title="In Flight", data={CONF_PERSONS: user_input[CONF_PERSONS]})
            errors["base"] = "no_persons"
        return self.async_show_form(step_id="user", data_schema=_schema(), errors=errors)


class InFlightOptionsFlow(OptionsFlowWithReload):
    """Change the followed people. The integration reloads by itself."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_PERSONS]:
                return self.async_create_entry(data={CONF_PERSONS: user_input[CONF_PERSONS]})
            errors["base"] = "no_persons"
        current = self.config_entry.options.get(CONF_PERSONS, self.config_entry.data[CONF_PERSONS])
        return self.async_show_form(step_id="init", data_schema=_schema(list(current)), errors=errors)
