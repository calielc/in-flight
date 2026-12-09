"""In Flight: follows people while they are on a flight, using the Flightradar24 integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import InFlightConfigEntry, InFlightCoordinator
from .entity import slug_of
from .services import async_setup_services

PLATFORMS = [Platform.CALENDAR, Platform.DEVICE_TRACKER, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: InFlightConfigEntry) -> bool:
    coordinator = InFlightCoordinator(hass, entry)
    await coordinator.async_load()
    entry.runtime_data = coordinator
    _remove_stale_devices(hass, entry, coordinator)
    coordinator.async_start()
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _remove_stale_devices(hass: HomeAssistant, entry: InFlightConfigEntry, coordinator: InFlightCoordinator) -> None:
    """A person who is not followed any more loses the device and its entities."""
    wanted = {slug_of(person) for person in coordinator.persons}
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not any(domain == DOMAIN and slug in wanted for domain, slug in device.identifiers):
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: InFlightConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: InFlightConfigEntry) -> None:
    """Stop tracking what this integration added at Flightradar24 (flights in the air stay), then forget it all."""
    coordinator = InFlightCoordinator(hass, entry)
    await coordinator.async_load()
    for leg in coordinator.legs.values():
        leg.cleared = True
    await coordinator.async_sync()
    await coordinator.async_remove_storage()
