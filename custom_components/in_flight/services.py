"""The actions of In Flight."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, FLIGHT_RE
from .coordinator import InFlightCoordinator, error
from .fr24 import normalize_number

ADD_FLIGHT = "add_flight"
REMOVE_FLIGHT = "remove_flight"
SET_CURRENT_FLIGHT = "set_current_flight"
CLEAR_CURRENT_FLIGHT = "clear_current_flight"


def _flight(value: Any) -> str:
    number = normalize_number(value)
    if not FLIGHT_RE.match(number):
        raise error("invalid_flight", flight=str(value))
    return number


_PERSON = {vol.Required("person"): cv.entity_id}
_FLIGHT = {vol.Required("flight"): _flight}
_DATE = {vol.Optional("date"): cv.date}


def _coordinator(hass: HomeAssistant) -> InFlightCoordinator:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise error("not_loaded")
    return entries[0].runtime_data


def async_setup_services(hass: HomeAssistant) -> None:
    async def add_flight(call: ServiceCall) -> dict[str, Any]:
        return await _coordinator(hass).async_add_flight(
            call.data["person"], call.data["flight"], call.data.get("date")
        )

    async def remove_flight(call: ServiceCall) -> dict[str, Any]:
        return await _coordinator(hass).async_remove_flight(
            call.data["person"], call.data["flight"], call.data.get("date")
        )

    async def set_current_flight(call: ServiceCall) -> dict[str, Any]:
        return await _coordinator(hass).async_set_current_flight(call.data["person"], call.data["flight"])

    async def clear_current_flight(call: ServiceCall) -> dict[str, Any]:
        return await _coordinator(hass).async_clear_current_flight(call.data["person"])

    for name, handler, schema in (
        (ADD_FLIGHT, add_flight, {**_PERSON, **_FLIGHT, **_DATE}),
        (REMOVE_FLIGHT, remove_flight, {**_PERSON, **_FLIGHT, **_DATE}),
        (SET_CURRENT_FLIGHT, set_current_flight, {**_PERSON, **_FLIGHT}),
        (CLEAR_CURRENT_FLIGHT, clear_current_flight, _PERSON),
    ):
        hass.services.async_register(
            DOMAIN, name, handler, schema=vol.Schema(schema), supports_response=SupportsResponse.OPTIONAL
        )
