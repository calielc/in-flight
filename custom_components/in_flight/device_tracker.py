"""The device tracker of a person: the plane's position while they are on a flight."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import fr24
from .const import POSITION_AFTER_LANDING
from .coordinator import InFlightConfigEntry, InFlightCoordinator
from .entity import InFlightEntity
from .models import Leg

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: InFlightConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(InFlightTracker(coordinator, person) for person in coordinator.persons)


class InFlightTracker(InFlightEntity, TrackerEntity):
    """Has a position only from leaving the gate until reaching the gate, so a person falls back to their phone."""

    _attr_name = None  # the device's name
    _attr_translation_key = "traveler"

    def __init__(self, coordinator: InFlightCoordinator, person: str) -> None:
        super().__init__(coordinator, person, "tracker")

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    def _flight(self, leg: Leg) -> dict[str, Any] | None:
        return self.coordinator.live_flight(leg)

    def _position(self) -> tuple[float, float] | None:
        leg = self.leg
        if leg is None:
            return None
        status = leg.status
        if status == "landed" and leg.landed_at is not None:
            if dt_util.utcnow().timestamp() - leg.landed_at > POSITION_AFTER_LANDING:
                return None
        elif status not in ("left_gate", "in_air"):
            return None
        flight = self._flight(leg) or {}
        latitude, longitude = fr24.as_number(flight.get("latitude")), fr24.as_number(flight.get("longitude"))
        return (latitude, longitude) if latitude is not None and longitude is not None else None

    @property
    def latitude(self) -> float | None:
        position = self._position()
        return position[0] if position else None

    @property
    def longitude(self) -> float | None:
        position = self._position()
        return position[1] if position else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        leg = self.leg
        if leg is None:
            return {}
        flight = self._flight(leg) or {}
        return {
            "flight": leg.flight,
            "from": leg.places["origin"].get("code"),
            "to": leg.places["destination"].get("code"),
            "altitude": fr24.as_number(flight.get("altitude")),
            "ground_speed": fr24.as_number(flight.get("ground_speed")),
        }
