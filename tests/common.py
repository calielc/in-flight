"""Helpers for the tests: a fake Flightradar24 integration and a way to move time."""

from __future__ import annotations

import asyncio
import datetime as dt
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.in_flight.const import CONF_PERSONS, DOMAIN, FR24_ADD, FR24_REMOVE, FR24_TRACKED

START = dt.datetime(2026, 12, 10, 8, 0, tzinfo=dt.UTC)  # all tests start here
HOUR = 3600


def ts(hours: float = 0, minutes: float = 0) -> int:
    """An epoch time, counted from START."""
    return int(START.timestamp() + hours * HOUR + minutes * 60)


def make_flight(
    number: str = "QR168",
    departure: int | None = None,
    hours: float = 7,
    origin: str = "DOH",
    destination: str = "ARN",
    **extra: Any,
) -> dict[str, Any]:
    """A flight as the Flightradar24 integration reports it, before it has left."""
    departure = ts(5) if departure is None else departure
    return {
        "id": f"id-{number}-{departure}",
        "flight_number": number,
        "callsign": f"{number}X",
        "airport_origin_name": f"{origin} Airport",
        "airport_origin_city": f"{origin} City",
        "airport_origin_country_name": "Originland",
        "airport_origin_country_code": "OR",
        "airport_origin_code_iata": origin,
        "airport_origin_code_icao": f"X{origin}",
        "airport_origin_latitude": 25.0,
        "airport_origin_longitude": 51.0,
        "airport_origin_timezone_abbr": "AST",
        "airport_origin_terminal": "1",
        "airport_origin_gate": "A5",
        "airport_origin_baggage": None,
        "airport_destination_name": f"{destination} Airport",
        "airport_destination_city": f"{destination} City",
        "airport_destination_country_name": "Destinationland",
        "airport_destination_country_code": "DE",
        "airport_destination_code_iata": destination,
        "airport_destination_code_icao": f"Y{destination}",
        "airport_destination_latitude": 59.6,
        "airport_destination_longitude": 17.9,
        "airport_destination_timezone_abbr": "CET",
        "airport_destination_terminal": "5",
        "airport_destination_gate": None,
        "airport_destination_baggage": None,
        "time_scheduled_departure": departure,
        "time_estimated_departure": None,
        "time_real_departure": None,
        "time_scheduled_arrival": departure + int(hours * HOUR),
        "time_estimated_arrival": None,
        "time_real_arrival": None,
        "latitude": 25.2,
        "longitude": 51.6,
        "altitude": "N/A",
        "ground_speed": "N/A",
        "heading": "N/A",
        "tracked_type": "schedule",
        **extra,
    }


class FakeFlightradar24:
    """Stands in for the Flightradar24 integration: the add and remove text entities and the sensor."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.catalog: dict[str, list[dict[str, Any]]] = {}  # what it can find, by flight number
        self.tracked: list[dict[str, Any]] = []
        self.added: list[str] = []
        self.removed: list[str] = []
        self.refuse = False
        self.attempts: list[str] = []  # every add or remove that was asked for, also the refused ones
        self.hold = False  # when set, a flight shows up only after release()
        self.held: list[dict[str, Any]] = []
        self.gate: asyncio.Barrier | None = None  # when set, adds and removes wait for each other

    def install(self) -> None:
        self.hass.states.async_set(FR24_ADD, "")
        self.hass.states.async_set(FR24_REMOVE, "")
        self.hass.services.async_register("text", "set_value", self._set_value)
        self.publish()

    def uninstall(self) -> None:
        self.hass.states.async_remove(FR24_TRACKED)

    def offer(self, *flights: dict[str, Any]) -> None:
        for flight in flights:
            self.catalog.setdefault(flight["flight_number"], []).append(flight)

    async def _set_value(self, call: ServiceCall) -> None:
        number = call.data["value"]
        self.attempts.append(number)
        if self.gate:
            await self.gate.wait()
        if self.refuse:
            raise ValueError("no")
        if call.data["entity_id"] == FR24_ADD:
            self.added.append(number)
            for flight in self.catalog.get(number, []):
                if flight not in self.tracked and flight not in self.held:
                    (self.held if self.hold else self.tracked).append(flight)
        else:
            self.removed.append(number)
            self.tracked = [f for f in self.tracked if f["flight_number"] != number]
        self.publish()

    def release(self) -> None:
        """Show the flights that were held back."""
        self.tracked += self.held
        self.held = []
        self.publish()

    def publish(self) -> None:
        self.hass.states.async_set(FR24_TRACKED, str(len(self.tracked)), {"flights": [dict(f) for f in self.tracked]})

    async def update(self, number: str, **fields: Any) -> None:
        """Change what Flightradar24 reports about a tracked flight."""
        for flight in self.tracked:
            if flight["flight_number"] == number:
                flight.update(fields)
        self.publish()
        await self.hass.async_block_till_done()

    async def fire(self, kind: str, number: str = "QR168", **data: Any) -> None:
        """One of the events that Flightradar24 fires: left_gate, took_off, landed, arrived_gate."""
        flight = next((f for f in self.tracked if f["flight_number"] == number), make_flight(number))
        payload = {k: v for k, v in flight.items() if k.startswith(("time_", "airport_"))} | {
            "flight_number": number,
            "callsign": flight.get("callsign"),
        }
        self.hass.bus.async_fire(f"flightradar24_tracked_{kind}", payload | data)
        await self.hass.async_block_till_done()


def set_people(hass: HomeAssistant, *names: str) -> None:
    for name in names:
        hass.states.async_set(f"person.{name}", "home", {"friendly_name": name.title()})


async def setup_entry(
    hass: HomeAssistant,
    persons: tuple[str, ...] = ("anna", "erik"),
    installed: bool = True,
    time_zone: str = "UTC",
) -> tuple[MockConfigEntry, FakeFlightradar24]:
    """Set up In Flight for the people, with a fake Flightradar24 (unless it should be missing)."""
    await hass.config.async_set_time_zone(time_zone)
    set_people(hass, *persons)
    fake = FakeFlightradar24(hass)
    if installed:
        fake.install()
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_PERSONS: [f"person.{p}" for p in persons]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, fake


async def call(hass: HomeAssistant, service: str, **data: Any) -> dict[str, Any]:
    result = await hass.services.async_call(DOMAIN, service, data, blocking=True, return_response=True)
    await hass.async_block_till_done()
    return result


async def advance(hass: HomeAssistant, freezer: Any, **delta: float) -> None:
    """Move time forward and let the minute timer run."""
    freezer.tick(dt.timedelta(**delta))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


def state(hass: HomeAssistant, entity_id: str) -> str:
    found = hass.states.get(entity_id)
    assert found is not None, entity_id
    return found.state
