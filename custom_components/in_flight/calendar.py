"""The calendar of In Flight: the one place where flights are added, edited and seen.

A flight is an event. Its title is the flight number, its day is the day of the departure and its description says
who is on it. Adding, editing and deleting an event does what the actions add_flight and remove_flight do.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEntityFeature,
    CalendarEvent,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import PRUNE_AFTER
from .coordinator import InFlightConfigEntry, InFlightCoordinator, error, now_ts
from .models import Leg
from .parsing import day_of, find_flight_number, names_in, pick_people

PARALLEL_UPDATES = 0

# The keys that Home Assistant uses for the event of a calendar.
EVENT_START = "dtstart"
EVENT_SUMMARY = "summary"
EVENT_DESCRIPTION = "description"
EVENT_RRULE = "rrule"

STATUS_TEXT = {
    "scheduled": "Scheduled",
    "left_gate": "Left the gate",
    "in_air": "In the air",
    "landed": "Landed",
    "arrived": "At the gate",
    "cancelled": "Cancelled",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: InFlightConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([InFlightCalendar(entry.runtime_data)])


def _airport(place: dict[str, Any]) -> str | None:
    """ "Schiphol Airport, Amsterdam (AMS)", or what is known of it."""
    text = ", ".join(part for part in (place.get("name"), place.get("city")) if part)
    code = place.get("code")
    return f"{text} ({code})" if text and code else text or code


def _flight_number(title: str | None) -> str:
    if (number := find_flight_number(title)) is None:
        raise error("no_flight_number", title=title or "")
    return number


def _clock(timestamp: int) -> str:
    """ "2026-12-10 13:00 CET": the time zone of Home Assistant, with its abbreviation."""
    return dt_util.as_local(dt_util.utc_from_timestamp(timestamp)).strftime("%Y-%m-%d %H:%M %Z")


class InFlightCalendar(CoordinatorEntity[InFlightCoordinator], CalendarEntity):
    """All flights of all followed people. One event for each flight, with everyone who is on it."""

    _attr_has_entity_name = True
    _attr_translation_key = "flights"
    _attr_unique_id = "calendar"
    _attr_supported_features = (
        CalendarEntityFeature.CREATE_EVENT | CalendarEntityFeature.DELETE_EVENT | CalendarEntityFeature.UPDATE_EVENT
    )

    @property
    def suggested_object_id(self) -> str | None:
        """The entity id is calendar.in_flight, in every language."""
        return "in_flight"

    @property
    def available(self) -> bool:
        return self.coordinator.fr24_ready

    # ---- what the calendar shows

    def _flights(self) -> dict[str, list[Leg]]:
        """The legs of each flight that is shown, by event id. A flight is shown until a week after it ended."""
        now = now_ts()
        shown: dict[str, list[Leg]] = {}
        for leg in self.coordinator.legs.values():
            if leg.person in self.coordinator.persons and not leg.cleared and now - leg.end() <= PRUNE_AFTER:
                shown.setdefault(f"{leg.flight}_{leg.date}", []).append(leg)
        return shown

    def _event(self, uid: str, legs: list[Leg]) -> CalendarEvent:
        # The legs hold the same flight. The one that knows most speaks for all of them.
        leg = max(legs, key=lambda item: len(item.times) + len(item.places["origin"]) + len(item.places["destination"]))
        origin, destination = leg.places["origin"].get("code"), leg.places["destination"].get("code")
        start: dt.date | dt.datetime
        end: dt.date | dt.datetime
        departure, arrival = leg.best("dep"), leg.best("arr")
        if (
            leg.times.get("dep_scheduled") is not None
            and leg.times.get("arr_scheduled") is not None
            and departure is not None
            and arrival is not None
            and arrival > departure
        ):
            start, end = dt_util.utc_from_timestamp(departure), dt_util.utc_from_timestamp(arrival)
        else:
            start = dt.date.fromisoformat(leg.date)
            end = start + dt.timedelta(days=1)
        summary = f"{leg.flight} {origin} → {destination}" if origin and destination else leg.flight
        return CalendarEvent(start=start, end=end, summary=summary, description=self._description(legs, leg), uid=uid)

    def _description(self, legs: list[Leg], leg: Leg) -> str:
        """Plain text. The first line is the people, because it is the line that is read back when it is edited."""
        who = {item.person for item in legs}
        lines = [f"People: {', '.join(self.coordinator.person_name(p) for p in self.coordinator.persons if p in who)}"]
        for end, label in (("origin", "From"), ("destination", "To")):
            if text := _airport(leg.places[end]):
                lines.append(f"{label}: {text}")
        lines.append(f"Status: {STATUS_TEXT[leg.status]}")
        for kind, noun in (("dep", "departure"), ("arr", "arrival")):
            for name, label in (("scheduled", "Scheduled"), ("estimated", "Estimated"), ("real", "Actual")):
                if (value := leg.times.get(f"{kind}_{name}")) is not None:
                    lines.append(f"{label} {noun}: {_clock(value)}")
        for end, noun in (("origin", "Departure"), ("destination", "Arrival")):
            for name, label in (("terminal", "terminal"), ("gate", "gate")):
                if (value := leg.places[end].get(name)) is not None:
                    lines.append(f"{noun} {label}: {value}")
        if (belt := leg.places["destination"].get("baggage")) is not None:
            lines.append(f"Baggage belt: {belt}")
        return "\n".join(lines)

    def _events(self) -> list[CalendarEvent]:
        events = [self._event(uid, legs) for uid, legs in self._flights().items()]
        return sorted(events, key=lambda event: (event.start_datetime_local, event.uid or ""))

    @property
    def event(self) -> CalendarEvent | None:
        """The flight that is under way, or else the next one."""
        now = dt_util.now()
        return next((event for event in self._events() if event.end_datetime_local > now), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: dt.datetime, end_date: dt.datetime
    ) -> list[CalendarEvent]:
        return [
            event
            for event in self._events()
            if event.start_datetime_local < end_date and event.end_datetime_local > start_date
        ]

    # ---- reading what the person typed

    def _people(self, description: str | None) -> list[str]:
        travelers = {person: self.coordinator.person_name(person) for person in self.coordinator.persons}
        return pick_people(names_in(description), travelers)

    def _legs_of(self, uid: str) -> list[Leg]:
        if (legs := self._flights().get(uid)) is None:
            raise error("event_not_found", uid=uid)
        return legs

    # ---- changing the flights

    async def _async_apply(self, wanted: set[tuple[str, str, str]], current: set[tuple[str, str, str]]) -> None:
        """Make the flights what they should be. Each item is a person, a flight number and a date."""
        for person, number, date in sorted(wanted - current):
            await self.coordinator.async_add_flight(person, number, dt.date.fromisoformat(date))
        for person, number, date in sorted(current - wanted):
            await self.coordinator.async_remove_flight(person, number, dt.date.fromisoformat(date))

    @staticmethod
    def _check(event: dict[str, Any]) -> None:
        if event.get(EVENT_RRULE):
            raise error("repeat_not_supported")

    async def async_create_event(self, **kwargs: Any) -> None:
        """The title is the flight number, the day is the day of the departure, the description is who."""
        self._check(kwargs)
        number = _flight_number(kwargs.get(EVENT_SUMMARY))
        date = day_of(kwargs[EVENT_START]).isoformat()
        people = self._people(kwargs.get(EVENT_DESCRIPTION))
        await self._async_apply({(person, number, date) for person in people}, set())

    async def async_delete_event(
        self, uid: str, recurrence_id: str | None = None, recurrence_range: str | None = None
    ) -> None:
        """The flight is forgotten for everyone who is on it."""
        await self._async_apply(set(), {(leg.person, leg.flight, leg.date) for leg in self._legs_of(uid)})

    async def async_update_event(
        self, uid: str, event: dict[str, Any], recurrence_id: str | None = None, recurrence_range: str | None = None
    ) -> None:
        """Move the flight, or change who is on it: whatever is different from what is stored."""
        self._check(event)
        legs = self._legs_of(uid)
        number = _flight_number(event.get(EVENT_SUMMARY))
        people = self._people(event.get(EVENT_DESCRIPTION))
        # When the times arrive, the event starts on another moment. Editing it sends that moment back, and it is not
        # a wish to move the flight. Only a day that is neither the stored day nor the day shown now is a move.
        day = day_of(event[EVENT_START])
        shown = day_of(self._event(uid, legs).start)
        date = legs[0].date if day in (dt.date.fromisoformat(legs[0].date), shown) else day.isoformat()
        await self._async_apply(
            {(person, number, date) for person in people},
            {(leg.person, leg.flight, leg.date) for leg in legs},
        )
