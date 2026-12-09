"""Shared base of the entities: one device per person."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import InFlightCoordinator
from .models import Leg


def slug_of(person: str) -> str:
    """ "person.anna" -> "anna"."""
    return person.split(".", 1)[1]


class InFlightEntity(CoordinatorEntity[InFlightCoordinator]):
    """An entity of the device "<Name> flight"."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: InFlightCoordinator, person: str, key: str) -> None:
        super().__init__(coordinator)
        self.person = person
        slug = slug_of(person)
        # Unique ids use the person and the kind of entity, never the entity id of this entity.
        self._attr_unique_id = f"{slug}_{key}"
        state = coordinator.hass.states.get(person)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, slug)},
            entry_type=DeviceEntryType.SERVICE,
            translation_key="traveler",
            translation_placeholders={"name": state.name if state else slug.replace("_", " ").title()},
        )

    @property
    def available(self) -> bool:
        return self.coordinator.fr24_ready

    @property
    def leg(self) -> Leg | None:
        """The person's current flight."""
        return self.coordinator.current_leg(self.person)
