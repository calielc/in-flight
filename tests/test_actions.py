"""The four actions."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.in_flight import const
from custom_components.in_flight.const import DOMAIN

from .common import START, advance, call, make_flight, setup_entry, state, ts

ANNA = "person.anna"
ERIK = "person.erik"


@pytest.fixture(autouse=True)
def _time(freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(START)


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """A flight that Flightradar24 does not show is not waited for."""
    monkeypatch.setattr(const, "FETCH_TIMEOUT", 0.0)


async def fails(hass: HomeAssistant, service: str, key: str, **data: Any) -> ServiceValidationError:
    with pytest.raises(ServiceValidationError) as raised:
        await call(hass, service, **data)
    assert raised.value.translation_key == key
    assert raised.value.translation_domain == DOMAIN
    return raised.value


async def test_add_flight_checks_the_input(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    err = await fails(hass, "add_flight", "not_a_traveler", person="person.bob", flight="QR168", date="2026-12-11")
    assert err.translation_placeholders == {"person": "person.bob"}
    await fails(hass, "add_flight", "invalid_flight", person=ANNA, flight="hello", date="2026-12-11")
    await fails(hass, "add_flight", "date_in_past", person=ANNA, flight="QR168", date="2026-12-01")
    # Without a date the flight must be found at Flightradar24.
    await fails(hass, "add_flight", "flight_not_found", person=ANNA, flight="QR168")
    assert fr24.added == ["QR168"] and fr24.removed == ["QR168"]  # what was added for the look-up is gone again
    fr24.offer(make_flight(departure=ts(60)))
    await fails(hass, "add_flight", "flight_too_far", person=ANNA, flight="QR168")
    assert fr24.added == ["QR168", "QR168"] and fr24.removed == ["QR168", "QR168"]
    fr24.refuse = True
    await fails(hass, "add_flight", "flightradar24_refused", person=ANNA, flight="QR168")
    fr24.uninstall()
    await hass.async_block_till_done()
    await fails(hass, "add_flight", "flightradar24_not_ready", person=ANNA, flight="QR168")
    assert state(hass, "sensor.anna_current_flight_flight_number") == "unavailable"  # Flightradar24 is gone


async def test_add_flight_with_a_date_needs_no_flightradar24(hass: HomeAssistant) -> None:
    entry, _fr24 = await setup_entry(hass, installed=False)
    result = await call(hass, "add_flight", person=ANNA, flight="QR 168", date="2026-12-20")
    assert result["flight"] == "QR168" and result["date"] == "2026-12-20" and result["status"] == "scheduled"
    assert list(entry.runtime_data.legs) == ["person.anna|QR168|2026-12-20"]


async def test_add_flight_without_a_date_uses_the_next_one(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(-20)), make_flight(departure=ts(20)), make_flight(departure=ts(44)))
    result = await call(hass, "add_flight", person=ANNA, flight="QR168")
    assert result["date"] == "2026-12-11"  # the one at 04:00 UTC, not yesterday's and not the one in two days
    assert result["origin"] == "DOH" and result["destination"] == "ARN"
    leg = entry.runtime_data.legs["person.anna|QR168|2026-12-11"]
    assert leg.scheduled == ts(20)
    # It leaves in 20 hours: tracking was only for the look-up, and starts again three hours before.
    assert fr24.added == ["QR168"] and fr24.removed == ["QR168"]
    assert state(hass, "sensor.anna_current_flight_flight_number") == "QR168"
    await advance(hass, freezer, hours=16)
    assert fr24.added == ["QR168"]
    await advance(hass, freezer, hours=1, minutes=5)
    assert fr24.added == ["QR168", "QR168"]


async def test_add_flight_waits_for_flightradar24(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    fr24.hold = True

    async def sleep(_: float) -> None:
        fr24.release()

    monkeypatch.setattr(const, "FETCH_TIMEOUT", 5.0)
    monkeypatch.setattr("custom_components.in_flight.coordinator.asyncio.sleep", sleep)
    result = await call(hass, "add_flight", person=ANNA, flight="QR168")
    assert result["date"] == "2026-12-10"


async def test_add_flight_again_does_not_add_twice(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await call(hass, "add_flight", person=ERIK, flight="QR168", date="2026-12-10")
    assert len(entry.runtime_data.legs) == 2
    assert fr24.added == ["QR168"]


async def test_remove_flight(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await fails(hass, "remove_flight", "not_a_traveler", person="person.bob", flight="QR168")
    await fails(hass, "remove_flight", "leg_not_found", person=ERIK, flight="QR168")
    await fails(hass, "remove_flight", "leg_not_found", person=ANNA, flight="QR168", date="2026-12-11")
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-12")
    err = await fails(hass, "remove_flight", "several_dates", person=ANNA, flight="QR168")
    assert err.translation_placeholders == {"flight": "QR168", "dates": "2026-12-10, 2026-12-12"}
    result = await call(hass, "remove_flight", person=ANNA, flight="qr168", date="2026-12-10")
    assert result["removed"] is True
    assert state(hass, "sensor.anna_current_flight_flight_number") == "unknown"
    assert fr24.removed == ["QR168"]  # the other date still waits, so nothing is tracked now
    result = await call(hass, "remove_flight", person=ANNA, flight="QR168")  # the only one left
    assert result["date"] == "2026-12-12" and not entry.runtime_data.legs
    assert fr24.removed == ["QR168"]  # nobody needs it any more


async def test_set_current_flight_replaces_the_current_one(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    first = make_flight("QR1", departure=ts(2), hours=3, origin="AAA", destination="BBB")
    second = make_flight("QR2", departure=ts(30), hours=3, origin="BBB", destination="CCC")
    fr24.offer(first, second)
    await call(hass, "add_flight", person=ANNA, flight="QR1", date="2026-12-10")
    assert state(hass, "sensor.anna_current_flight_flight_number") == "QR1"

    await fails(hass, "set_current_flight", "not_a_traveler", person="person.bob", flight="QR2")
    await fails(hass, "set_current_flight", "invalid_flight", person=ANNA, flight="x")
    await fails(hass, "set_current_flight", "flight_not_found", person=ANNA, flight="QR9")
    result = await call(hass, "set_current_flight", person=ANNA, flight="qr2")
    assert result["flight"] == "QR2" and result["date"] == "2026-12-11" and result["status"] == "scheduled"
    # QR2 leaves in 30 hours: it is followed anyway, and the old flight is cleared for Anna.
    assert state(hass, "sensor.anna_current_flight_flight_number") == "QR2"
    assert entry.runtime_data.legs["person.anna|QR1|2026-12-10"].cleared
    assert fr24.added == ["QR1", "QR9", "QR2"]  # QR9 was asked for and is not known
    # Setting the same flight again changes nothing.
    await call(hass, "set_current_flight", person=ANNA, flight="QR2")
    assert fr24.added == ["QR1", "QR9", "QR2"]
    assert not entry.runtime_data.legs["person.anna|QR2|2026-12-11"].cleared


async def test_set_current_flight_for_a_flight_in_the_air(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(-4), time_real_departure=ts(-4), altitude=35000, latitude=45.0, longitude=10.0))
    result = await call(hass, "set_current_flight", person=ANNA, flight="QR168")
    assert result["status"] == "in_air"
    assert state(hass, "device_tracker.anna_current_flight") == "not_home"
    assert hass.states.get("device_tracker.anna_current_flight").attributes["latitude"] == 45.0
    # Erik joins the same flight: one tracking for both.
    await call(hass, "set_current_flight", person=ERIK, flight="QR168")
    assert fr24.added == ["QR168"]
    assert state(hass, "sensor.erik_current_flight_status") == "in_air"


async def test_set_current_flight_too_far(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(-40)))
    await fails(hass, "set_current_flight", "flight_too_far", person=ANNA, flight="QR168")
    assert fr24.removed == ["QR168"]


async def test_clear_current_flight(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(2)))
    await fails(hass, "clear_current_flight", "not_a_traveler", person="person.bob")
    assert await call(hass, "clear_current_flight", person=ANNA) == {"person": ANNA, "cleared": None}
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await call(hass, "add_flight", person=ERIK, flight="QR168", date="2026-12-10")
    result = await call(hass, "clear_current_flight", person=ANNA)
    assert result["cleared"] == "QR168"
    assert state(hass, "sensor.anna_current_flight_flight_number") == "unknown"
    assert state(hass, "sensor.erik_current_flight_flight_number") == "QR168"  # Erik keeps it
    assert fr24.removed == []  # Erik still needs it
    # It stays cleared, and the record stays so that nothing adds it again.
    assert entry.runtime_data.legs["person.anna|QR168|2026-12-10"].cleared
    await advance(hass, freezer, minutes=30)
    assert state(hass, "sensor.anna_current_flight_flight_number") == "unknown"
    result = await call(hass, "clear_current_flight", person=ERIK)
    assert result["cleared"] == "QR168" and fr24.removed == ["QR168"]
    # Adding it again on purpose follows it again.
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    assert state(hass, "sensor.anna_current_flight_flight_number") == "QR168"


async def test_actions_need_a_loaded_entry(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await fails(hass, "add_flight", "not_loaded", person=ANNA, flight="QR168", date="2026-12-11")


async def test_a_flight_joined_after_take_off_is_in_the_air_without_an_altitude(hass: HomeAssistant) -> None:
    """Flightradar24 may send no altitude, and the take-off event is missed when the flight is set later."""
    _, fr24 = await setup_entry(hass)
    far = make_flight(departure=ts(-1), time_real_departure=ts(-1), latitude=45.0, longitude=10.0)
    fr24.offer(far)
    assert (await call(hass, "set_current_flight", person=ANNA, flight="QR168"))["status"] == "in_air"
    assert state(hass, "sensor.anna_current_flight_status") == "in_air"
    assert 0 < int(state(hass, "sensor.anna_current_flight_progress")) < 99


async def test_a_flight_just_after_the_gate_is_not_in_the_air_yet(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    # 5 minutes after the real departure, still on the ground: the position is the airport's.
    fr24.offer(make_flight(departure=ts(minutes=-5), time_real_departure=ts(minutes=-5), latitude=25.0, longitude=51.0))
    assert (await call(hass, "set_current_flight", person=ANNA, flight="QR168"))["status"] == "left_gate"


async def test_a_flight_long_after_the_gate_is_in_the_air_even_without_a_position(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(
        make_flight(
            departure=ts(minutes=-50),
            time_real_departure=ts(minutes=-50),
            latitude="N/A",
            longitude="N/A",
        )
    )
    assert (await call(hass, "set_current_flight", person=ANNA, flight="QR168"))["status"] == "in_air"


async def test_a_flight_in_the_air_leaves_flightradar24_when_nobody_follows_it_any_more(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(-1), time_real_departure=ts(-1), altitude=35000, latitude=45.0, longitude=10.0))
    await call(hass, "set_current_flight", person=ANNA, flight="QR168")
    await call(hass, "set_current_flight", person=ERIK, flight="QR168")
    # Anna removes it: Erik still follows, so it stays.
    await call(hass, "remove_flight", person=ANNA, flight="QR168")
    assert fr24.removed == []
    # Erik clears it: nobody needs it, so it goes although it is in the air.
    await call(hass, "clear_current_flight", person=ERIK)
    assert fr24.removed == ["QR168"]
    assert state(hass, "sensor.erik_current_flight_flight_number") == "unknown"
