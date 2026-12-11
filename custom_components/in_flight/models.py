"""One person on one flight, as it is kept in storage."""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    CURRENT_BEFORE_DEPARTURE,
    GIVE_UP_AFTER_ARRIVAL,
    HOUR,
    KEEP_AFTER_LANDING,
    TRACK_BEFORE_DEPARTURE,
)
from .fr24 import as_epoch, as_number, clean, departure_of, is_cancelled

# Name in storage -> name in the Flightradar24 flight.
TIME_FIELDS = {
    "dep_scheduled": "time_scheduled_departure",
    "dep_estimated": "time_estimated_departure",
    "dep_real": "time_real_departure",
    "arr_scheduled": "time_scheduled_arrival",
    "arr_estimated": "time_estimated_arrival",
    "arr_real": "time_real_arrival",
}
# Name in storage -> name after "airport_origin_" or "airport_destination_".
PLACE_FIELDS = {
    "code": "code_iata",
    "name": "name",
    "city": "city",
    "country": "country_name",
    "country_code": "country_code",
    "latitude": "latitude",
    "longitude": "longitude",
    "time_zone": "timezone_abbr",
    "terminal": "terminal",
    "gate": "gate",
    "baggage": "baggage",
}
NUMBER_PLACE_FIELDS = {"latitude", "longitude"}


AIRBORNE_KM = 20  # this far from the departure airport, a plane that has left is in the air
AIRBORNE_AFTER = 45 * 60  # this long after the real departure, it is in the air even without a position


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """The distance over the earth between two positions."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def leg_key(person: str, flight: str, date: str) -> str:
    return f"{person}|{flight}|{date}"


@dataclass
class Leg:
    """A person on a flight. Several people on one flight have one Leg each.

    Everything that Flightradar24 forgets after arrival (airports, times, gate, belt) is kept here.
    """

    person: str  # entity id of the person
    flight: str  # flight number, e.g. QR168
    date: str  # local date of the scheduled departure, YYYY-MM-DD
    added_at: int
    scheduled: int | None = None  # scheduled departure, once Flightradar24 has shown the flight
    cleared: bool = False  # the person stopped following it; the record stays so that nothing adds it again
    followed: bool = False  # set_current_flight: it is the current flight from now on
    airborne: bool = False
    landed_at: int | None = None
    cancelled_at: int | None = None
    announced_arrival: int | None = None  # the arrival estimate that the last delay event was about
    seen: list[str] = field(default_factory=list)  # Flightradar24 events that were handled
    times: dict[str, int] = field(default_factory=dict)
    places: dict[str, dict[str, Any]] = field(default_factory=lambda: {"origin": {}, "destination": {}})

    @property
    def key(self) -> str:
        return leg_key(self.person, self.flight, self.date)

    # ---- storage

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Leg:
        known = {f.name for f in fields(cls)}
        leg = cls(**{key: value for key, value in data.items() if key in known})
        for end in ("origin", "destination"):
            leg.places.setdefault(end, {})
        return leg

    # ---- times

    def day_start(self) -> float:
        return dt_util.start_of_local_day(dt.date.fromisoformat(self.date)).timestamp()

    def reference(self) -> float:
        """The scheduled departure. Until it is known, noon of the date, so that +-12 h covers the day."""
        return float(self.scheduled) if self.scheduled is not None else self.day_start() + 12 * HOUR

    def best(self, kind: str) -> int | None:
        """The best known "dep" or "arr" time: real, then estimated, then scheduled."""
        for name in ("real", "estimated", "scheduled"):
            if (value := self.times.get(f"{kind}_{name}")) is not None:
                return value
        return None

    def delay_minutes(self) -> int | None:
        for kind in ("arr", "dep"):
            scheduled, best = self.times.get(f"{kind}_scheduled"), self.best(kind)
            if scheduled is not None and best is not None:
                return round((best - scheduled) / 60)
        return None

    def window_start(self) -> float:
        return float("-inf") if self.followed else self.reference() - CURRENT_BEFORE_DEPARTURE

    def track_from(self) -> float:
        """From when Flightradar24 should track the flight."""
        if self.followed:
            return float("-inf")
        start = float(self.scheduled) if self.scheduled is not None else self.day_start()
        return start - TRACK_BEFORE_DEPARTURE

    def end(self) -> float:
        """After this the flight is finished: shortly after landing, however long it was in the air."""
        if self.landed_at is not None:
            return self.landed_at + KEEP_AFTER_LANDING
        if self.cancelled_at is not None:
            return max(self.times.get("dep_scheduled") or 0, self.cancelled_at) + KEEP_AFTER_LANDING
        if (arrival := self.best("arr")) is not None:
            return arrival + GIVE_UP_AFTER_ARRIVAL
        return self.reference() + 36 * HOUR

    def is_current(self, now: float) -> bool:
        return not self.cleared and self.window_start() <= now <= self.end()

    def is_finished(self, now: float) -> bool:
        return now > self.end()

    # ---- state

    @property
    def status(self) -> str:
        if self.cancelled_at is not None:
            return "cancelled"
        if "arrived_gate" in self.seen:
            return "arrived"
        if self.landed_at is not None or "landed" in self.seen:
            return "landed"
        if "took_off" in self.seen or self.airborne:
            return "in_air"
        if "left_gate" in self.seen or self.times.get("dep_real") is not None:
            return "left_gate"
        return "scheduled"

    def progress(self, now: float) -> int | None:
        match self.status:
            case "scheduled" | "left_gate":
                return 0
            case "landed" | "arrived":
                return 100
            case "in_air":
                departure, arrival = self.best("dep"), self.best("arr")
                if departure is None or arrival is None or arrival <= departure:
                    return None
                return round(min(max((now - departure) / (arrival - departure), 0), 0.99) * 100)
        return None

    def next_end(self) -> str:
        """The airport the person passes next: the one they leave before take-off, the one they reach after."""
        return "origin" if self.status in ("scheduled", "left_gate", "cancelled") else "destination"

    # ---- merging what Flightradar24 reports

    def _looks_airborne(self, data: dict[str, Any], now: float) -> bool:
        """Flightradar24 does not always send the altitude, and a flight added after take-off misses the event."""
        if (altitude := as_number(data.get("altitude"))) and altitude > 0:
            return True
        departed = self.times.get("dep_real")
        if departed is None:
            return False
        if now - departed > AIRBORNE_AFTER:
            return True
        latitude, longitude = as_number(data.get("latitude")), as_number(data.get("longitude"))
        origin = self.places.get("origin", {})
        if None in (latitude, longitude, origin.get("latitude"), origin.get("longitude")):
            return False
        return distance_km(latitude, longitude, origin["latitude"], origin["longitude"]) > AIRBORNE_KM

    def update_from(self, data: dict[str, Any], now: float) -> bool:
        """Take over what a Flightradar24 flight (or event) reports. True when something changed."""
        before = self.to_dict()
        for name, source in TIME_FIELDS.items():
            if (value := as_epoch(data.get(source))) is not None:
                self.times[name] = value
        if self.scheduled is None:
            self.scheduled = self.times.get("dep_scheduled") or departure_of(data)
        for end in ("origin", "destination"):
            place = self.places.setdefault(end, {})
            for name, source in PLACE_FIELDS.items():
                value = clean(data.get(f"airport_{end}_{source}"))
                if value is None:
                    continue
                if name in NUMBER_PLACE_FIELDS:
                    value = as_number(value)
                    if value is None:
                        continue
                else:
                    value = str(value)
                place[name] = value
        if (arrived := self.times.get("arr_real")) is not None:
            self.landed_at = self.landed_at or arrived
            self.airborne = False
        elif self.landed_at is None and self._looks_airborne(data, now):
            self.airborne = True
        if self.cancelled_at is None and is_cancelled(data):
            self.cancelled_at = int(now)
        return self.to_dict() != before
