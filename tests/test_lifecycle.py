"""A flight from the schedule to the gate, driven by what Flightradar24 reports."""

from __future__ import annotations

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.in_flight.const import DOMAIN

from .common import advance, call, make_flight, setup_entry, state, ts

ANNA = "person.anna"


@pytest.fixture(autouse=True)
def _time(freezer: FrozenDateTimeFactory) -> None:
    from .common import START

    freezer.move_to(START)


def sensor(who: str, key: str) -> str:
    return f"sensor.{who}_current_flight_{key}"


async def test_whole_flight(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    events = {
        name: async_capture_events(hass, f"in_flight_{name}")
        for name in ("left_gate", "took_off", "landed", "arrived_gate")
    }

    await call(hass, "add_flight", person=ANNA, flight="qr168", date="2026-12-10")
    assert fr24.added == ["QR168"]  # the day has started: tracked at once
    assert state(hass, sensor("anna", "flight_number")) == "QR168"
    assert state(hass, sensor("anna", "status")) == "scheduled"
    assert state(hass, sensor("anna", "origin")) == "DOH"
    assert hass.states.get(sensor("anna", "origin")).attributes == {
        "name": "DOH Airport",
        "city": "DOH City",
        "country": "Originland",
        "country_code": "OR",
        "latitude": 25.0,
        "longitude": 51.0,
        "time_zone": "AST",
        "friendly_name": "Anna current flight Origin",
    }
    assert state(hass, sensor("anna", "destination")) == "ARN"
    assert state(hass, sensor("anna", "departure")) == "2026-12-10T13:00:00+00:00"
    assert state(hass, sensor("anna", "arrival")) == "2026-12-10T20:00:00+00:00"
    assert state(hass, sensor("anna", "delay")) == "0"
    assert state(hass, sensor("anna", "progress")) == "0"
    # Before take-off the traveler passes the departure terminal and gate.
    assert state(hass, sensor("anna", "terminal")) == "1"
    assert state(hass, sensor("anna", "gate")) == "A5"
    assert state(hass, sensor("anna", "baggage_belt")) == "unknown"
    assert state(hass, "device_tracker.anna_current_flight") == "unknown"
    assert state(hass, sensor("erik", "flight_number")) == "unknown"
    assert state(hass, sensor("erik", "status")) == "unknown"

    # The estimate moves, then the plane leaves the gate.
    await advance(hass, freezer, hours=5)
    await fr24.update("QR168", time_real_departure=ts(5, 10), time_estimated_arrival=ts(12, 12))
    await fr24.fire("left_gate")
    assert state(hass, sensor("anna", "status")) == "left_gate"
    tracker = hass.states.get("device_tracker.anna_current_flight")
    assert tracker.state == "not_home"
    assert tracker.attributes["latitude"] == 25.2 and tracker.attributes["altitude"] is None
    assert tracker.attributes["flight"] == "QR168" and tracker.attributes["from"] == "DOH"
    assert tracker.attributes["to"] == "ARN" and tracker.attributes["ground_speed"] is None
    assert state(hass, sensor("anna", "delay")) == "12"

    await advance(hass, freezer, minutes=15)
    await fr24.update("QR168", altitude=34000, ground_speed=480, latitude=40.0, longitude=20.0)
    await fr24.fire("took_off")
    assert state(hass, sensor("anna", "status")) == "in_air"
    tracker = hass.states.get("device_tracker.anna_current_flight")
    assert (tracker.attributes["latitude"], tracker.attributes["longitude"]) == (40.0, 20.0)
    assert tracker.attributes["altitude"] == 34000 and tracker.attributes["ground_speed"] == 480
    assert state(hass, sensor("anna", "terminal")) == "5"  # the arrival terminal now
    assert 0 < int(state(hass, sensor("anna", "progress"))) < 10

    await advance(hass, freezer, hours=3.5)
    assert 40 < int(state(hass, sensor("anna", "progress"))) < 60
    await fr24.update("QR168", altitude="N/A", ground_speed="N/A")
    assert hass.states.get("device_tracker.anna_current_flight").attributes["altitude"] is None
    assert state(hass, "device_tracker.anna_current_flight") == "not_home"

    await advance(hass, freezer, hours=3.5)
    await fr24.update("QR168", time_real_arrival=ts(12, 20), altitude=0, airport_destination_gate="B4")
    await fr24.fire("landed")
    assert state(hass, sensor("anna", "status")) == "landed"
    assert state(hass, sensor("anna", "progress")) == "100"
    assert state(hass, sensor("anna", "gate")) == "B4"
    assert state(hass, "device_tracker.anna_current_flight") == "not_home"  # still taxiing

    await fr24.update("QR168", airport_destination_baggage=7)
    await fr24.fire("arrived_gate")
    assert state(hass, sensor("anna", "status")) == "arrived"
    assert state(hass, sensor("anna", "baggage_belt")) == "7"
    assert state(hass, "device_tracker.anna_current_flight") == "unknown"
    for name in events:
        assert len(events[name]) == 1, name
    assert events["landed"][0].data["person"] == ANNA
    assert events["landed"][0].data["flight"] == "QR168"
    assert events["landed"][0].data["origin"] == "DOH" and events["landed"][0].data["destination"] == "ARN"

    # Flightradar24 forgets the flight; In Flight keeps what it needs for 45 minutes after landing.
    fr24.tracked.clear()
    fr24.publish()
    await advance(hass, freezer, minutes=10)
    assert state(hass, sensor("anna", "origin")) == "DOH"
    assert state(hass, sensor("anna", "baggage_belt")) == "7"
    await advance(hass, freezer, minutes=45)
    assert state(hass, sensor("anna", "flight_number")) == "unknown"
    assert state(hass, sensor("anna", "origin")) == "unknown"
    assert hass.states.get(sensor("anna", "origin")).attributes.get("name") is None
    assert entry.runtime_data.current_leg(ANNA) is None


async def test_one_device_per_person(hass: HomeAssistant) -> None:
    await setup_entry(hass)
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    for slug in ("anna", "erik"):
        device = devices.async_get_device(identifiers={(DOMAIN, slug)})
        assert device is not None and device.name == f"{slug.title()} current flight"
        assert device.entry_type == dr.DeviceEntryType.SERVICE
        mine = er.async_entries_for_device(entities, device.id)
        assert len(mine) == 12  # the tracker and eleven sensors
        assert entities.async_get(f"device_tracker.{slug}_current_flight").unique_id == f"{slug}_tracker"
        assert entities.async_get(sensor(slug, "status")).unique_id == f"{slug}_status"


async def test_yesterdays_flight_with_the_same_number_is_ignored(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    _, fr24 = await setup_entry(hass)
    yesterday = make_flight(departure=ts(-19), time_real_departure=ts(-19), altitude=33000, latitude=1.0, longitude=2.0)
    today = make_flight(departure=ts(5))
    fr24.offer(yesterday, today)
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    assert state(hass, sensor("anna", "status")) == "scheduled"
    assert state(hass, "device_tracker.anna_current_flight") == "unknown"
    # An event about yesterday's flight is not for today's booking.
    events = async_capture_events(hass, "in_flight_took_off")
    await fr24.fire("took_off", time_scheduled_departure=ts(-19))
    assert events == []
    assert state(hass, sensor("anna", "status")) == "scheduled"


async def test_shared_flight_events_once_per_person(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    await call(hass, "add_flight", person="person.anna", flight="QR168", date="2026-12-10")
    await call(hass, "add_flight", person="person.erik", flight="QR168", date="2026-12-10")
    assert fr24.added == ["QR168"]  # one tracking for both
    events = async_capture_events(hass, "in_flight_left_gate")
    await fr24.update("QR168", time_real_departure=ts(5, 5))
    await fr24.fire("left_gate")
    await fr24.fire("left_gate")  # a repeat changes nothing
    assert sorted(e.data["person"] for e in events) == ["person.anna", "person.erik"]
    assert {e.data["person_name"] for e in events} == {"Anna", "Erik"}
    for who in ("anna", "erik"):
        assert state(hass, sensor(who, "status")) == "left_gate"


async def test_event_without_a_timetable_goes_to_the_current_flight(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    events = async_capture_events(hass, "in_flight_took_off")
    hass.bus.async_fire("flightradar24_tracked_took_off", {"flight_number": "QR168"})
    await hass.async_block_till_done()
    assert len(events) == 1
    # Another flight's event changes nothing.
    hass.bus.async_fire("flightradar24_tracked_took_off", {"flight_number": "QR999"})
    await hass.async_block_till_done()
    assert len(events) == 1


async def test_connection_picks_the_right_leg(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    _, fr24 = await setup_entry(hass)
    first = make_flight("QR1", departure=ts(2), hours=3, origin="AAA", destination="BBB")
    second = make_flight("QR2", departure=ts(8), hours=3, origin="BBB", destination="CCC")
    later = make_flight("QR3", departure=ts(60), hours=3, origin="CCC", destination="DDD")
    fr24.offer(first, second, later)
    for number, day in (("QR2", "2026-12-10"), ("QR3", "2026-12-12"), ("QR1", "2026-12-10")):
        await call(hass, "add_flight", person=ANNA, flight=number, date=day)
    assert fr24.added == ["QR2", "QR1"]  # QR3 is days away
    assert state(hass, sensor("anna", "flight_number")) == "QR1"
    assert state(hass, sensor("anna", "origin")) == "AAA" and state(hass, sensor("anna", "destination")) == "BBB"

    await advance(hass, freezer, hours=2)
    await fr24.update("QR1", time_real_departure=ts(2, 5))
    await fr24.fire("took_off", "QR1")
    await advance(hass, freezer, hours=3, minutes=5)
    await fr24.update("QR1", time_real_arrival=ts(5, 5))
    await fr24.fire("landed", "QR1")
    await fr24.fire("arrived_gate", "QR1")
    assert state(hass, sensor("anna", "flight_number")) == "QR1"  # 45 minutes for the bags
    await advance(hass, freezer, minutes=50)
    assert state(hass, sensor("anna", "flight_number")) == "QR2"
    assert state(hass, sensor("anna", "origin")) == "BBB" and state(hass, sensor("anna", "destination")) == "CCC"
    assert state(hass, sensor("anna", "status")) == "scheduled"
    assert fr24.removed[-1] == "QR1"  # nobody needs QR1 any more


async def test_long_flight_is_not_removed_while_in_the_air(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("QF9", departure=ts(1), hours=17, origin="PER", destination="LHR"))
    await call(hass, "add_flight", person=ANNA, flight="QF9", date="2026-12-10")
    await fr24.update("QF9", time_real_departure=ts(1, 10), altitude=36000)
    await fr24.fire("took_off", "QF9")
    # Flown 20 hours: past anything a short flight would take, and past the old 18 hour limit.
    for _ in range(20):
        await advance(hass, freezer, hours=1)
    assert state(hass, sensor("anna", "status")) == "in_air"
    assert state(hass, sensor("anna", "flight_number")) == "QF9"
    assert fr24.removed == []
    assert "QF9" in {f["flight_number"] for f in fr24.tracked}

    # The person clears it in the air: still not removed, until it has landed.
    await call(hass, "clear_current_flight", person=ANNA)
    await advance(hass, freezer, minutes=2)
    assert fr24.removed == []
    await fr24.update("QF9", time_real_arrival=ts(20, 10), altitude=0)
    await advance(hass, freezer, minutes=2)
    assert fr24.removed == ["QF9"]


async def test_delay_and_back_on_time(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    delayed = async_capture_events(hass, "in_flight_delayed")
    back = async_capture_events(hass, "in_flight_back_on_time")
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await fr24.update("QR168", time_estimated_arrival=ts(12, 5))  # 5 minutes: not announced
    assert delayed == []
    await fr24.update("QR168", time_estimated_arrival=ts(12, 25))
    assert len(delayed) == 1 and delayed[0].data["delay"] == 25 and delayed[0].data["previous_delay"] == 0
    await fr24.update("QR168", time_estimated_arrival=ts(12, 30))  # moved 5 minutes more: not announced
    assert len(delayed) == 1
    await fr24.update("QR168", time_estimated_arrival=ts(12, 50))
    assert len(delayed) == 2 and delayed[1].data["previous_delay"] == 25
    await fr24.update("QR168", time_estimated_arrival=ts(12, 2))
    assert len(back) == 1 and back[0].data["delay"] == 2 and back[0].data["person"] == ANNA
    await fr24.update("QR168", time_estimated_arrival=ts(11, 40))  # early: nothing to announce
    assert len(back) == 1 and len(delayed) == 2
    assert back[0].data["estimated_arrival"] == "2026-12-10T20:02:00+00:00"


async def test_cancelled_flight(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await fr24.update("QR168", status="Canceled")
    assert state(hass, sensor("anna", "status")) == "cancelled"
    assert state(hass, "device_tracker.anna_current_flight") == "unknown"
    await advance(hass, freezer, hours=6)
    assert state(hass, sensor("anna", "flight_number")) == "unknown"


async def test_position_ends_after_landing(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await fr24.update("QR168", time_real_arrival=ts(5, 1), altitude=0)
    await fr24.fire("landed")
    assert state(hass, "device_tracker.anna_current_flight") == "not_home"
    await advance(hass, freezer, hours=5, minutes=35)
    assert state(hass, "device_tracker.anna_current_flight") == "unknown"
    assert state(hass, sensor("anna", "status")) == "landed"


async def test_events_with_nothing_to_do(hass: HomeAssistant) -> None:
    """Events for a flight nobody follows, or for a leg that was cleared, do nothing."""
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    events = async_capture_events(hass, "in_flight_left_gate")
    await fr24.fire("left_gate")
    assert events == []
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await call(hass, "clear_current_flight", person=ANNA)
    await fr24.fire("left_gate")
    assert events == []
