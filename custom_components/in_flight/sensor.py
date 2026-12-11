"""Sensors with the status and the times of a person's current flight."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import STATUSES
from .coordinator import InFlightConfigEntry, InFlightCoordinator
from .entity import InFlightEntity
from .models import Leg

PARALLEL_UPDATES = 0


def _place(end: str, field: str) -> Callable[[Leg], str | None]:
    return lambda leg: leg.places[end].get(field)


def _next_place(field: str) -> Callable[[Leg], str | None]:
    """The terminal, gate or belt of the airport the person passes next."""
    return lambda leg: leg.places[leg.next_end()].get(field)


def _time(kind: str) -> Callable[[Leg], datetime | None]:
    def value(leg: Leg) -> datetime | None:
        best = leg.best(kind)
        return dt_util.utc_from_timestamp(best) if best is not None else None

    return value


@dataclass(frozen=True, kw_only=True)
class InFlightSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Leg], Any]
    attributes_fn: Callable[[Leg], dict[str, Any]] | None = None


def _airport_attributes(end: str) -> Callable[[Leg], dict[str, Any]]:
    """What is known about the airport. Kept with the flight, because Flightradar24 forgets it after arrival."""
    keys = ("name", "city", "country", "country_code", "latitude", "longitude", "time_zone")
    return lambda leg: {key: leg.places[end].get(key) for key in keys if leg.places[end].get(key) is not None}


SENSORS: tuple[InFlightSensorDescription, ...] = (
    InFlightSensorDescription(key="flight_number", translation_key="flight_number", value_fn=lambda leg: leg.flight),
    InFlightSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUSES,
        value_fn=lambda leg: leg.status,
    ),
    InFlightSensorDescription(
        key="origin",
        translation_key="origin",
        value_fn=_place("origin", "code"),
        attributes_fn=_airport_attributes("origin"),
    ),
    InFlightSensorDescription(
        key="destination",
        translation_key="destination",
        value_fn=_place("destination", "code"),
        attributes_fn=_airport_attributes("destination"),
    ),
    InFlightSensorDescription(
        key="departure", translation_key="departure", device_class=SensorDeviceClass.TIMESTAMP, value_fn=_time("dep")
    ),
    InFlightSensorDescription(
        key="arrival", translation_key="arrival", device_class=SensorDeviceClass.TIMESTAMP, value_fn=_time("arr")
    ),
    InFlightSensorDescription(
        key="delay",
        translation_key="delay",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda leg: leg.delay_minutes(),
    ),
    InFlightSensorDescription(
        key="progress",
        translation_key="progress",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda leg: leg.progress(dt_util.utcnow().timestamp()),
    ),
    InFlightSensorDescription(key="terminal", translation_key="terminal", value_fn=_next_place("terminal")),
    InFlightSensorDescription(key="gate", translation_key="gate", value_fn=_next_place("gate")),
    InFlightSensorDescription(key="baggage_belt", translation_key="baggage_belt", value_fn=_next_place("baggage")),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: InFlightConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        InFlightSensor(coordinator, person, description) for person in coordinator.persons for description in SENSORS
    )


class InFlightSensor(InFlightEntity, SensorEntity):
    """One value of the person's current flight. Unknown when they have none."""

    entity_description: InFlightSensorDescription

    def __init__(self, coordinator: InFlightCoordinator, person: str, description: InFlightSensorDescription) -> None:
        super().__init__(coordinator, person, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        leg = self.leg
        return self.entity_description.value_fn(leg) if leg else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        leg, attributes = self.leg, self.entity_description.attributes_fn
        return attributes(leg) if leg and attributes else None
