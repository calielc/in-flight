"""Reading what the Flightradar24 integration reports. Only plain values, nothing from its code."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import State

from .const import SAME_FLIGHT


def as_number(value: Any) -> float | None:
    """Flightradar24 sends the text "N/A" for values it does not have."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


def as_epoch(value: Any) -> int | None:
    """An epoch time in seconds, or None for a missing or "N/A" value."""
    number = as_number(value)
    if number is None and isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    if number is None or number <= 0:
        return None
    return int(number)


def clean(value: Any) -> Any:
    """None for the values that mean "not known"."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip() in ("", "N/A"):
        return None
    return value


def normalize_number(value: Any) -> str:
    """ "qr 168" -> "QR168"."""
    return str(value or "").strip().upper().replace(" ", "")


def flights_in(state: State | None) -> list[dict[str, Any]]:
    """The flights in the attribute of the "additional tracked" sensor."""
    if state is None or state.state == STATE_UNAVAILABLE:
        return []
    flights = state.attributes.get("flights")
    return [dict(item) for item in flights if isinstance(item, Mapping)] if isinstance(flights, list) else []


def tracked_numbers(flights: Iterable[Mapping[str, Any]]) -> set[str]:
    """Flight numbers and callsigns that Flightradar24 tracks now."""
    found: set[str] = set()
    for flight in flights:
        found |= {normalize_number(flight.get("flight_number")), normalize_number(flight.get("callsign"))}
    found.discard("")
    return found


def departure_of(flight: Mapping[str, Any]) -> int | None:
    """The best timetable time of a flight's departure, for matching it to a booking."""
    for key in ("time_scheduled_departure", "time_estimated_departure", "time_real_departure"):
        if (value := as_epoch(flight.get(key))) is not None:
            return value
    return None


def find_flight(
    flights: Iterable[Mapping[str, Any]], number: str, reference: float, tolerance: float = SAME_FLIGHT
) -> dict[str, Any] | None:
    """The flight with this number that leaves closest to the reference time, if within the tolerance.

    The same number flies every day, so the number alone is not enough.
    """
    best: tuple[float, dict[str, Any]] | None = None
    for flight in flights:
        if normalize_number(flight.get("flight_number")) != number:
            continue
        departure = departure_of(flight)
        if departure is None:
            continue
        gap = abs(departure - reference)
        if gap <= tolerance and (best is None or gap < best[0]):
            best = (gap, dict(flight))
    return best[1] if best else None


def with_number(flights: Iterable[Mapping[str, Any]], number: str) -> list[dict[str, Any]]:
    """Every flight that Flightradar24 reports with this number."""
    return [dict(f) for f in flights if normalize_number(f.get("flight_number")) == number]


def is_cancelled(flight: Mapping[str, Any]) -> bool:
    """Best effort: Flightradar24 may carry a status text."""
    for key in ("status", "status_text", "flight_status"):
        value = flight.get(key)
        if isinstance(value, Mapping):
            value = value.get("text")
        if isinstance(value, str) and "cancel" in value.lower():
            return True
    return False
