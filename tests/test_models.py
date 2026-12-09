"""The plain parts: Flightradar24 values and the stored leg."""

from __future__ import annotations

import datetime as dt

from homeassistant.core import State
from homeassistant.util import dt as dt_util

from custom_components.in_flight import fr24
from custom_components.in_flight.models import Leg

from .common import make_flight, ts

NOW = float(ts())


def test_as_number_and_epoch() -> None:
    assert fr24.as_number(30000) == 30000
    assert fr24.as_number(1.5) == 1.5
    assert fr24.as_number("N/A") is None
    assert fr24.as_number(None) is None
    assert fr24.as_number(True) is None
    assert fr24.as_epoch(1700000000) == 1700000000
    assert fr24.as_epoch("1700000000") == 1700000000
    assert fr24.as_epoch("N/A") is None
    assert fr24.as_epoch(0) is None
    assert fr24.as_epoch(None) is None
    assert fr24.clean("N/A") is None
    assert fr24.clean(" ") is None
    assert fr24.clean(False) is None
    assert fr24.clean(4) == 4
    assert fr24.normalize_number(" qr 168 ") == "QR168"
    assert fr24.normalize_number(None) == ""


def test_flights_in_state() -> None:
    assert fr24.flights_in(None) == []
    assert fr24.flights_in(State("sensor.x", "unavailable", {"flights": [{"a": 1}]})) == []
    assert fr24.flights_in(State("sensor.x", "0", {"flights": "oops"})) == []
    assert fr24.flights_in(State("sensor.x", "1", {"flights": [{"flight_number": "QR1"}, "junk"]})) == [
        {"flight_number": "QR1"}
    ]
    assert fr24.tracked_numbers([{"flight_number": "qr1", "callsign": "QTR1"}, {}]) == {"QR1", "QTR1"}


def test_find_flight_uses_the_time() -> None:
    yesterday = make_flight("QR1", departure=ts(-19))
    today = make_flight("QR1", departure=ts(5))
    other = make_flight("QR2", departure=ts(5))
    no_time = {"flight_number": "QR1"}
    flights = [yesterday, no_time, today, other]
    assert fr24.find_flight(flights, "QR1", ts(5))["time_scheduled_departure"] == ts(5)
    assert fr24.find_flight(flights, "QR1", ts(-19))["time_scheduled_departure"] == ts(-19)
    assert fr24.find_flight(flights, "QR1", ts(40)) is None
    assert fr24.find_flight(flights, "QR3", ts(5)) is None
    assert len(fr24.with_number(flights, "QR1")) == 3


def test_departure_of_falls_back() -> None:
    assert fr24.departure_of({"time_estimated_departure": 5}) == 5
    assert fr24.departure_of({"time_real_departure": 6}) == 6
    assert fr24.departure_of({"time_scheduled_departure": "N/A"}) is None


def test_cancelled_text() -> None:
    assert fr24.is_cancelled({"status": "Canceled"})
    assert fr24.is_cancelled({"status": {"text": "Flight cancelled"}})
    assert not fr24.is_cancelled({"status": "Scheduled"})
    assert not fr24.is_cancelled({})


def _leg(**kwargs: object) -> Leg:
    return Leg(person="person.anna", flight="QR168", date="2026-12-10", added_at=0, **kwargs)  # type: ignore[arg-type]


def test_leg_reference_and_windows() -> None:
    leg = _leg()
    # Without a known departure the reference is noon of the date: +-12 h covers the day.
    assert leg.reference() == dt.datetime(2026, 12, 10, 12, tzinfo=dt_util.get_default_time_zone()).timestamp()
    assert leg.track_from() == leg.day_start() - 3 * 3600
    leg.scheduled = ts(5)
    assert leg.reference() == ts(5)
    assert leg.track_from() == ts(2)
    assert leg.window_start() == ts(-19)
    leg.followed = True
    assert leg.window_start() == float("-inf") and leg.track_from() == float("-inf")


def test_leg_end_and_status() -> None:
    leg = _leg(scheduled=ts(5))
    assert leg.end() == ts(5) + 36 * 3600
    leg.times = {"arr_scheduled": ts(12)}
    assert leg.end() == ts(12) + 6 * 3600
    assert leg.status == "scheduled" and leg.progress(NOW) == 0
    leg.times["dep_real"] = ts(5)
    assert leg.status == "left_gate"
    leg.airborne = True
    assert leg.status == "in_air"
    leg.times["dep_scheduled"] = ts(5)
    assert leg.progress(ts(8.5)) == 50
    assert leg.progress(ts(100)) == 99
    assert leg.progress(ts(0)) == 0
    leg.times.pop("arr_scheduled")
    assert leg.progress(ts(8)) is None
    leg.landed_at = ts(12)
    assert leg.status == "landed" and leg.end() == ts(12, 45) and leg.progress(NOW) == 100
    leg.seen.append("arrived_gate")
    assert leg.status == "arrived"
    cancelled = _leg(cancelled_at=ts(1), times={"dep_scheduled": ts(5)})
    assert cancelled.status == "cancelled" and cancelled.end() == ts(5, 45)
    assert cancelled.progress(NOW) is None and cancelled.next_end() == "origin"
    assert cancelled.is_finished(ts(6)) and not cancelled.is_finished(ts(5))


def test_delay_minutes() -> None:
    leg = _leg(times={"dep_scheduled": ts(5), "dep_estimated": ts(5, 20)})
    assert leg.delay_minutes() == 20
    leg.times |= {"arr_scheduled": ts(12), "arr_estimated": ts(12, 5)}
    assert leg.delay_minutes() == 5
    assert _leg().delay_minutes() is None


def test_update_from_and_storage_round_trip() -> None:
    leg = _leg()
    flight = make_flight(altitude=30000, airport_destination_gate=4, airport_origin_latitude="N/A")
    assert leg.update_from(flight, NOW)
    assert not leg.update_from(flight, NOW)  # nothing new
    assert leg.scheduled == ts(5) and leg.airborne
    assert leg.places["destination"]["gate"] == "4"
    assert leg.places["origin"]["code"] == "DOH" and "latitude" not in leg.places["origin"]
    assert leg.places["destination"]["latitude"] == 59.6
    leg.update_from({"time_real_arrival": ts(12)}, NOW)
    assert leg.landed_at == ts(12) and not leg.airborne
    leg.update_from({"altitude": 100}, NOW)
    assert not leg.airborne  # landed
    again = Leg.from_dict({**leg.to_dict(), "unknown_field": 1})
    assert again == leg and again.key == "person.anna|QR168|2026-12-10"
    assert Leg.from_dict(
        {"person": "p.a", "flight": "X1", "date": "2026-01-01", "added_at": 1, "places": {}}
    ).places == {
        "origin": {},
        "destination": {},
    }


def test_update_from_sees_cancellation() -> None:
    leg = _leg()
    leg.update_from({"status": "Canceled"}, NOW)
    assert leg.cancelled_at == int(NOW)
