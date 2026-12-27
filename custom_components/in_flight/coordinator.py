"""Keeps the flights of the chosen people, follows Flightradar24 and fires the events."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import const, fr24
from .const import CONF_PERSONS, DOMAIN
from .models import Leg, leg_key

_LOGGER = logging.getLogger(__name__)

type InFlightConfigEntry = ConfigEntry[InFlightCoordinator]


def persons_of(entry: ConfigEntry) -> list[str]:
    """The people that are followed: the options win over the first choice."""
    return list(entry.options.get(CONF_PERSONS, entry.data.get(CONF_PERSONS, [])))


def now_ts() -> float:
    return dt_util.utcnow().timestamp()


def error(key: str, **placeholders: str) -> ServiceValidationError:
    """An error for the person who called an action. The texts are in the translations."""
    return ServiceValidationError(translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders)


class InFlightCoordinator(DataUpdateCoordinator[None]):
    """The one place that changes flights. Every change is saved before it returns."""

    config_entry: InFlightConfigEntry

    def __init__(self, hass: HomeAssistant, entry: InFlightConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=const.SYNC_INTERVAL)
        self.persons = persons_of(entry)
        self.legs: dict[str, Leg] = {}
        self.ours: dict[str, int] = {}  # numbers that this integration added to Flightradar24, and when
        self._store: Store[dict[str, Any]] = Store(hass, const.STORAGE_VERSION, const.STORAGE_KEY)
        self._attempts: dict[str, float] = {}
        self._live: list[dict[str, Any]] = []
        self._warned = False

    # ---- storage

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.legs = {leg.key: leg for leg in (Leg.from_dict(item) for item in data.get("legs", []))}
        self.ours = {str(number): int(added) for number, added in data.get("ours", {}).items()}

    async def async_save(self) -> None:
        """Written at once, never delayed, so that a reload right after a change loses nothing."""
        await self._store.async_save({"legs": [leg.to_dict() for leg in self.legs.values()], "ours": self.ours})

    async def async_remove_storage(self) -> None:
        await self._store.async_remove()

    # ---- listening

    @callback
    def async_start(self) -> None:
        """Follow Flightradar24's sensor and events until the entry is unloaded."""
        entry = self.config_entry
        entry.async_on_unload(
            async_track_state_change_event(self.hass, [const.FR24_TRACKED], self._async_tracked_changed)
        )
        for event_type in const.FR24_EVENTS:
            entry.async_on_unload(self.hass.bus.async_listen(event_type, self._async_fr24_event))
        self._read_live()

    async def _async_update_data(self) -> None:
        """Once a minute: bring the legs up to date, and add or remove flights at Flightradar24."""
        await self.async_refresh_legs()
        await self.async_sync()

    async def _async_tracked_changed(self, event: Event[Any]) -> None:
        await self.async_refresh_legs()

    # ---- Flightradar24

    @property
    def fr24_ready(self) -> bool:
        state = self.hass.states.get(const.FR24_TRACKED)
        return state is not None and state.state != STATE_UNAVAILABLE

    def _read_live(self) -> list[dict[str, Any]]:
        self._live = fr24.flights_in(self.hass.states.get(const.FR24_TRACKED))
        return self._live

    def live_flight(self, leg: Leg) -> dict[str, Any] | None:
        """What Flightradar24 reports now about this leg's flight."""
        return fr24.find_flight(self._live, leg.flight, leg.reference())

    async def _fr24_set(self, entity_id: str, number: str) -> bool:
        try:
            await self.hass.services.async_call(
                "text", "set_value", {"entity_id": entity_id, "value": number}, blocking=True
            )
        except Exception as err:  # the other integration may fail in any way; a failed attempt is retried later
            _LOGGER.warning("Could not ask Flightradar24 about %s (%s): %s", number, entity_id, err)
            return False
        return True

    def _is_airborne(self, number: str, now: float) -> bool:
        """A flight in the air is never removed, however long it takes."""
        for flight in fr24.with_number(self._live, number):
            if fr24.as_epoch(flight.get("time_real_departure")) and not fr24.as_epoch(flight.get("time_real_arrival")):
                return True
            if (altitude := fr24.as_number(flight.get("altitude"))) and altitude > 0:
                return True
        return any(
            leg.flight == number and leg.airborne and leg.landed_at is None and not leg.is_finished(now)
            for leg in self.legs.values()
        )

    def _unfinished_legs(self, now: float) -> list[Leg]:
        """Legs of the followed people that are not finished, also the cleared ones: they must see the landing."""
        return [leg for leg in self.legs.values() if leg.person in self.persons and not leg.is_finished(now)]

    def _active_legs(self, now: float) -> list[Leg]:
        return [leg for leg in self._unfinished_legs(now) if not leg.cleared]

    async def async_sync(self) -> None:
        """Add flights to Flightradar24 shortly before they are needed, and remove ours when nobody needs them."""
        if not self.fr24_ready:
            if not self._warned:
                _LOGGER.warning("Flightradar24 is not available. In Flight waits until it is")
                self._warned = True
            return
        self._warned = False
        self._read_live()
        now = now_ts()
        tracked = fr24.tracked_numbers(self._live)
        needed = {leg.flight for leg in self._active_legs(now) if now >= leg.track_from()}
        changed = self._prune(now)
        for number in sorted(needed - tracked):
            if now - self._attempts.get(number, float("-inf")) < const.ADD_RETRY.total_seconds():
                continue
            self._attempts[number] = now
            if await self._fr24_set(const.FR24_ADD, number):
                self.ours.setdefault(number, int(now))
                changed = True
        for number in list(self.ours):
            if number in needed or number not in self.ours:
                continue  # an action can have removed it while this waited for Flightradar24
            if number in tracked:
                # A flight in the air stays for as long as somebody still follows it, however long it takes. When
                # the last person has removed or cleared it, nobody needs it any more.
                wanted = any(leg.flight == number for leg in self._active_legs(now))
                if (wanted and self._is_airborne(number, now)) or not await self._fr24_set(const.FR24_REMOVE, number):
                    continue
            elif now - self.ours[number] < const.ADD_RETRY.total_seconds():
                continue  # added a moment ago and not shown yet
            self.ours.pop(number, None)
            changed = True
        if changed:
            await self.async_save()

    def _prune(self, now: float) -> bool:
        old = [key for key, leg in self.legs.items() if now - leg.end() > const.PRUNE_AFTER]
        for key in old:
            del self.legs[key]
        return bool(old)

    # ---- merging Flightradar24 data into the legs

    def _event_data(self, leg: Leg, **extra: Any) -> dict[str, Any]:
        origin, destination = leg.places["origin"], leg.places["destination"]

        def iso(value: float | None) -> str | None:
            return dt_util.utc_from_timestamp(value).isoformat() if value is not None else None

        state = self.hass.states.get(leg.person)
        return {
            "person": leg.person,
            "person_name": state.name if state else leg.person,
            "flight": leg.flight,
            "date": leg.date,
            "origin": origin.get("code"),
            "destination": destination.get("code"),
            "origin_name": origin.get("name"),
            "destination_name": destination.get("name"),
            "origin_city": origin.get("city"),
            "destination_city": destination.get("city"),
            "scheduled_departure": iso(leg.times.get("dep_scheduled")),
            "scheduled_arrival": iso(leg.times.get("arr_scheduled")),
            "estimated_arrival": iso(leg.best("arr")),
            **extra,
        }

    def _delay_event(self, leg: Leg) -> tuple[str, dict[str, Any]] | None:
        """A delayed or back-on-time event when the arrival estimate moved by the threshold or more."""
        scheduled, estimate = leg.times.get("arr_scheduled"), leg.best("arr")
        if scheduled is None or estimate is None or leg.landed_at is not None or leg.cancelled_at is not None:
            return None
        announced = leg.announced_arrival if leg.announced_arrival is not None else scheduled
        if abs(estimate - announced) < const.DELAY_THRESHOLD:
            return None
        leg.announced_arrival = estimate
        extra = {"delay": round((estimate - scheduled) / 60), "previous_delay": round((announced - scheduled) / 60)}
        if estimate - scheduled >= const.DELAY_THRESHOLD:
            return const.EVENT_DELAYED, self._event_data(leg, **extra)
        if announced - scheduled >= const.DELAY_THRESHOLD:
            return const.EVENT_BACK_ON_TIME, self._event_data(leg, **extra)
        return None

    async def async_refresh_legs(self) -> None:
        """Take over the current Flightradar24 data, then tell the entities."""
        self._read_live()
        now = now_ts()
        changed = False
        fired: list[tuple[str, dict[str, Any]]] = []
        for leg in self._unfinished_legs(now):
            flight = self.live_flight(leg)
            if flight is None:
                continue
            changed |= leg.update_from(flight, now)
            if not leg.cleared and (event := self._delay_event(leg)):
                fired.append(event)
                changed = True
        if changed:
            await self.async_save()
        for event_type, data in fired:
            self.hass.bus.async_fire(event_type, data)
        self.async_update_listeners()

    async def _async_fr24_event(self, event: Event[Any]) -> None:
        """A Flightradar24 event: handle it once for every person who is on that flight."""
        kind = const.FR24_EVENTS[event.event_type]
        data = dict(event.data)
        number = fr24.normalize_number(data.get("flight_number"))
        departure = fr24.departure_of(data)
        now = now_ts()
        fired: list[tuple[str, dict[str, Any]]] = []
        changed = False
        for leg in self._unfinished_legs(now):
            if leg.flight != number or kind in leg.seen:
                continue
            if departure is None:
                if not leg.is_current(now):
                    continue
            elif abs(departure - leg.reference()) > const.SAME_FLIGHT:
                continue
            leg.update_from(data, now)
            leg.seen.append(kind)
            if kind == "took_off":
                leg.airborne = True
            else:
                leg.airborne = False
                if kind in ("landed", "arrived_gate") and leg.landed_at is None:
                    leg.landed_at = leg.times.get("arr_real") or int(now)
            changed = True
            if leg.cleared:
                continue  # it stays up to date, but the person stopped following it
            fired.append((const.EVENT_OF[kind], self._event_data(leg)))
            if delay := self._delay_event(leg):
                fired.append(delay)
        if not changed:
            return
        await self.async_save()
        for event_type, payload in fired:
            self.hass.bus.async_fire(event_type, payload)
        self.async_update_listeners()

    # ---- what the entities show

    def current_leg(self, person: str, now: float | None = None) -> Leg | None:
        """The earliest unfinished flight of the person that is due or under way."""
        now = now_ts() if now is None else now
        mine = [leg for leg in self.legs.values() if leg.person == person and leg.is_current(now)]
        return min(mine, key=lambda leg: leg.reference(), default=None)

    def person_name(self, person: str) -> str:
        state = self.hass.states.get(person)
        return state.name if state else person.split(".", 1)[1].replace("_", " ").title()

    # ---- actions

    def check_person(self, person: str) -> str:
        if person not in self.persons:
            raise error("not_a_traveler", person=person)
        return person

    async def _async_changed(self) -> None:
        """After every change: save, then add or remove flights at Flightradar24, then update the entities."""
        await self.async_save()
        await self.async_sync()
        await self.async_refresh_legs()

    async def _async_find_at_fr24(self, number: str) -> tuple[list[dict[str, Any]], bool]:
        """Make Flightradar24 show the flight, and return everything it reports with this number."""
        if not self.fr24_ready:
            raise error("flightradar24_not_ready")
        added = False
        if number not in fr24.tracked_numbers(self._read_live()):
            if not await self._fr24_set(const.FR24_ADD, number):
                raise error("flightradar24_refused", flight=number)
            self._attempts[number] = now_ts()
            self.ours.setdefault(number, int(now_ts()))
            added = True
            await self.async_save()
        waited = 0.0
        while not (found := fr24.with_number(self._read_live(), number)) and waited < const.FETCH_TIMEOUT:
            await asyncio.sleep(const.FETCH_POLL)
            waited += const.FETCH_POLL
        if not found and added:
            await self._async_release(number)
        return found, added

    async def _async_release(self, number: str) -> None:
        """Stop tracking a flight that this integration added and that turned out useless."""
        if number in self.ours and not self._is_airborne(number, now_ts()):
            await self._fr24_set(const.FR24_REMOVE, number)
            self.ours.pop(number, None)  # the sync of every minute can have removed it already
            await self.async_save()

    @staticmethod
    def _between(flights: list[dict[str, Any]], earliest: float, latest: float) -> list[tuple[int, dict[str, Any]]]:
        """The flights that leave within the time span, each with its departure time."""
        return [(d, f) for f in flights if (d := fr24.departure_of(f)) is not None and earliest <= d <= latest]

    def _leg_for(self, person: str, number: str, departure: int) -> Leg:
        date = dt_util.as_local(dt_util.utc_from_timestamp(departure)).date().isoformat()
        key = leg_key(person, number, date)
        leg = self.legs.get(key)
        if leg is None:
            leg = self.legs[key] = Leg(person=person, flight=number, date=date, added_at=int(now_ts()))
        return leg

    def _summary(self, leg: Leg) -> dict[str, Any]:
        return {
            "person": leg.person,
            "flight": leg.flight,
            "date": leg.date,
            "origin": leg.places["origin"].get("code"),
            "destination": leg.places["destination"].get("code"),
            "status": leg.status,
        }

    async def async_add_flight(self, person: str, number: str, day: dt.date | None) -> dict[str, Any]:
        """Add a flight for a person. Without a date it is the next one that Flightradar24 knows within 36 hours."""
        self.check_person(person)
        now = now_ts()
        if day is not None:
            if day < dt_util.as_local(dt_util.utcnow()).date() - dt.timedelta(days=1):
                raise error("date_in_past", date=day.isoformat())
            leg = self.legs.get(leg_key(person, number, day.isoformat()))
            if leg is None:
                leg = self.legs[leg_key(person, number, day.isoformat())] = Leg(
                    person=person, flight=number, date=day.isoformat(), added_at=int(now)
                )
        else:
            found, _ = await self._async_find_at_fr24(number)
            if not found:
                raise error("flight_not_found", flight=number)
            now = now_ts()
            ahead = self._between(found, now - const.LOOKUP_BEHIND_NEXT, now + const.LOOKUP_AHEAD)
            if not ahead:
                await self.async_sync()  # stop tracking what was added for the look-up
                raise error("flight_too_far", flight=number)
            departure, flight = min(ahead, key=lambda candidate: candidate[0])
            leg = self._leg_for(person, number, departure)
            leg.update_from(flight, now)
        leg.cleared = False
        leg.followed = False  # an explicit add puts it back on the timetable
        await self._async_changed()
        return self._summary(leg)

    async def async_remove_flight(self, person: str, number: str, day: dt.date | None) -> dict[str, Any]:
        self.check_person(person)
        matches = [
            leg
            for leg in self.legs.values()
            if leg.person == person and leg.flight == number and (day is None or leg.date == day.isoformat())
        ]
        if not matches:
            raise error("leg_not_found", flight=number, person=person)
        if len(matches) > 1:
            raise error("several_dates", flight=number, dates=", ".join(sorted(leg.date for leg in matches)))
        leg = matches[0]
        del self.legs[leg.key]
        await self._async_changed()
        return {**self._summary(leg), "removed": True}

    async def async_set_current_flight(self, person: str, number: str) -> dict[str, Any]:
        """Follow this flight from now on. It replaces the person's current flight."""
        self.check_person(person)
        found, _ = await self._async_find_at_fr24(number)
        if not found:
            raise error("flight_not_found", flight=number)
        now = now_ts()
        near = self._between(found, now - const.LOOKUP_BEHIND_CURRENT, now + const.LOOKUP_AHEAD)
        if not near:
            await self.async_sync()
            raise error("flight_too_far", flight=number)
        departure, flight = min(near, key=lambda candidate: abs(candidate[0] - now))
        leg = self._leg_for(person, number, departure)
        old = self.current_leg(person, now)
        if old is not None and old is not leg:
            old.cleared = True
        leg.cleared = False
        leg.followed = True
        leg.update_from(flight, now)
        await self._async_changed()
        return self._summary(leg)

    async def async_clear_current_flight(self, person: str) -> dict[str, Any]:
        """Stop following the current flight. Other people on it keep it. The record stays."""
        self.check_person(person)
        leg = self.current_leg(person)
        if leg is None:
            return {"person": person, "cleared": None}
        leg.cleared = True
        await self._async_changed()
        return {"person": person, "cleared": leg.flight, "date": leg.date}
