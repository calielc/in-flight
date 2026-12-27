"""Adding flights to Flightradar24 and removing them, saving, and what happens without Flightradar24."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.in_flight.const import CONF_PERSONS, DOMAIN, FR24_TRACKED, STORAGE_KEY

from .common import START, FakeFlightradar24, advance, call, make_flight, setup_entry, state, ts

ANNA = "person.anna"


@pytest.fixture(autouse=True)
def _time(freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(START)


async def test_flight_is_added_three_hours_before_departure(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(30)))  # 14:00 UTC the next day
    await call(hass, "set_current_flight", person=ANNA, flight="QR168")  # learn the time, as set_current does
    fr24.added.clear()
    fr24.removed.clear()
    await call(hass, "clear_current_flight", person=ANNA)
    assert fr24.removed == ["QR168"]
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-11")
    # The leg knows its departure now, so it waits for the last three hours.
    await advance(hass, freezer, hours=26)
    assert fr24.added == []
    await advance(hass, freezer, hours=1, minutes=5)
    assert fr24.added == ["QR168"]
    assert entry.runtime_data.ours.keys() == {"QR168"}


async def test_adding_is_retried_only_every_ten_minutes(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.refuse = True
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    assert fr24.attempts == ["QR168"]
    for _ in range(25):
        await advance(hass, freezer, minutes=1)
    assert len(fr24.attempts) == 3  # now, after 10 minutes and after 20 minutes
    fr24.refuse = False
    fr24.offer(make_flight(departure=ts(5)))
    await advance(hass, freezer, minutes=10)
    assert fr24.added == ["QR168"]
    assert state(hass, "sensor.anna_current_flight_flight_number") == "QR168"


async def test_only_flights_that_we_added_are_removed(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    _, fr24 = await setup_entry(hass)
    flight = make_flight(departure=ts(1), time_real_arrival=ts(1, 20))
    fr24.tracked.append(flight)  # tracked by someone else
    fr24.publish()
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    assert fr24.attempts == []  # nothing to add
    await call(hass, "clear_current_flight", person=ANNA)
    await advance(hass, freezer, hours=3)
    assert fr24.removed == []
    assert any(f["flight_number"] == "QR168" for f in fr24.tracked)


async def test_forgets_an_added_flight_that_flightradar24_dropped(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(1)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    assert "QR168" in entry.runtime_data.ours
    fr24.tracked.clear()  # Flightradar24 dropped it by itself
    fr24.publish()
    await hass.async_block_till_done()
    await call(hass, "clear_current_flight", person=ANNA)
    assert "QR168" in entry.runtime_data.ours  # added a moment ago: give it time to show up
    await advance(hass, freezer, minutes=15)
    assert entry.runtime_data.ours == {}
    assert fr24.removed == []  # there was nothing left to remove


async def _overlap(fr24: FakeFlightradar24, *jobs: Coroutine[Any, Any, None]) -> None:
    """Run the jobs so that all of them wait for Flightradar24 at the same moment."""
    fr24.gate = asyncio.Barrier(len(jobs))
    await asyncio.gather(*jobs)


async def test_two_syncs_can_remove_the_same_flight(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    coordinator = entry.runtime_data
    fr24.tracked.append(make_flight())
    fr24.publish()
    coordinator.ours["QR168"] = ts()
    await _overlap(fr24, coordinator.async_sync(), coordinator.async_sync())
    assert coordinator.ours == {}
    assert fr24.tracked == []


async def test_a_sync_skips_a_flight_that_another_sync_forgot(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    coordinator = entry.runtime_data
    fr24.tracked.append(make_flight())
    fr24.publish()
    # Flightradar24 dropped KL705 by itself, so it is forgotten without asking for anything.
    coordinator.ours.update({"QR168": ts(), "KL705": ts(-1)})
    await _overlap(fr24, coordinator.async_sync(), coordinator.async_sync())
    assert coordinator.ours == {}


async def test_a_look_up_can_release_a_flight_that_a_sync_removes(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    coordinator = entry.runtime_data
    fr24.tracked.append(make_flight())
    fr24.publish()
    coordinator.ours["QR168"] = ts()
    # The one that asks last is done first, so the sync forgets the flight while the look-up still waits.
    await _overlap(fr24, coordinator._async_release("QR168"), coordinator.async_sync())
    assert coordinator.ours == {}


async def test_every_change_is_saved_at_once(hass: HomeAssistant, hass_storage: dict) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(5)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    saved = hass_storage[STORAGE_KEY]["data"]
    assert [leg["flight"] for leg in saved["legs"]] == ["QR168"]
    assert saved["legs"][0]["places"]["origin"]["code"] == "DOH"
    assert saved["ours"].keys() == {"QR168"}
    await call(hass, "clear_current_flight", person=ANNA)
    assert hass_storage[STORAGE_KEY]["data"]["legs"][0]["cleared"] is True


async def test_a_reload_right_after_a_change_loses_nothing(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(1)))
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    await call(hass, "add_flight", person="person.erik", flight="QR168", date="2026-12-10")
    await call(hass, "clear_current_flight", person="person.erik")
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    legs = entry.runtime_data.legs
    assert sorted(legs) == ["person.anna|QR168|2026-12-10", "person.erik|QR168|2026-12-10"]
    assert legs["person.erik|QR168|2026-12-10"].cleared and not legs["person.anna|QR168|2026-12-10"].cleared
    assert entry.runtime_data.ours.keys() == {"QR168"}
    assert state(hass, "sensor.anna_current_flight_status") == "scheduled"
    assert state(hass, "sensor.anna_current_flight_origin") == "DOH"
    assert state(hass, "sensor.erik_current_flight_status") == "unknown"
    assert fr24.added == ["QR168"]  # still the one tracking, nothing asked twice


async def test_without_flightradar24_the_entities_are_unavailable(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, freezer: FrozenDateTimeFactory
) -> None:
    caplog.set_level(logging.WARNING)
    _, fr24 = await setup_entry(hass, installed=False)
    assert state(hass, "sensor.anna_current_flight_status") == "unavailable"
    assert state(hass, "device_tracker.anna_current_flight") == "unavailable"
    assert caplog.text.count("Flightradar24 is not available") == 1
    await advance(hass, freezer, minutes=3)
    assert caplog.text.count("Flightradar24 is not available") == 1  # said once
    fr24.install()
    await hass.async_block_till_done()
    assert state(hass, "sensor.anna_current_flight_status") == "unknown"
    hass.states.async_set(FR24_TRACKED, "unavailable")
    await hass.async_block_till_done()
    assert state(hass, "sensor.anna_current_flight_status") == "unavailable"


async def test_removing_the_entry_stops_tracking_what_we_added(hass: HomeAssistant, hass_storage: dict) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("QR1", departure=ts(5)), make_flight("QF9", departure=ts(1), hours=17))
    await call(hass, "add_flight", person=ANNA, flight="QR1", date="2026-12-10")
    await call(hass, "add_flight", person=ANNA, flight="QF9", date="2026-12-10")
    await fr24.update("QF9", time_real_departure=ts(1, 10), altitude=36000)
    await fr24.fire("took_off", "QF9")
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert sorted(fr24.removed) == ["QF9", "QR1"]  # also the one in the air: nobody follows it any more
    assert STORAGE_KEY not in hass_storage


async def test_old_flights_are_forgotten(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    entry, _fr24 = await setup_entry(hass)
    await call(hass, "add_flight", person=ANNA, flight="QR168", date="2026-12-10")
    assert entry.runtime_data.legs
    await advance(hass, freezer, days=9)
    assert not entry.runtime_data.legs


async def test_people_who_are_no_longer_followed_lose_their_device(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight(departure=ts(1)))
    await call(hass, "add_flight", person="person.erik", flight="QR168", date="2026-12-10")
    assert fr24.added == ["QR168"]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {CONF_PERSONS: [ANNA]})
    await hass.async_block_till_done()
    assert entry.runtime_data.persons == [ANNA]
    assert state(hass, "sensor.anna_current_flight_status") == "unknown"
    assert hass.states.get("sensor.erik_current_flight_status") is None
    assert dr.async_get(hass).async_get_device(identifiers={(DOMAIN, "erik")}) is None
    assert dr.async_get(hass).async_get_device(identifiers={(DOMAIN, "anna")}) is not None
    # Erik's flight is no longer needed at Flightradar24.
    await advance(hass, freezer, minutes=1)
    assert fr24.removed == ["QR168"]
