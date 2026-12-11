"""The calendar: adding, editing, deleting and seeing flights."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.calendar import CalendarEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator, WebSocketGenerator

from custom_components.in_flight import const
from custom_components.in_flight.const import DOMAIN

from .common import START, advance, call, make_flight, setup_entry, state, ts

CAL = "calendar.in_flight"
ANNA = "person.anna"
ERIK = "person.erik"


@pytest.fixture(autouse=True)
def _time(freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(START)


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(const, "FETCH_TIMEOUT", 0.0)


@pytest.fixture
async def hass_access_token(hass: HomeAssistant, hass_admin_user: Any, hass_admin_credential: Any) -> str:
    """A token that does not run out while a test moves the clock."""
    await hass.auth.async_link_user(hass_admin_user, hass_admin_credential)
    refresh_token = await hass.auth.async_create_refresh_token(
        hass_admin_user,
        "https://example.com/app",
        credential=hass_admin_credential,
        access_token_expiration=dt.timedelta(days=365),
    )
    return hass.auth.async_create_access_token(refresh_token)


async def create(
    hass: HomeAssistant, summary: str, description: str | None, day: str = "2026-12-10", **extra: Any
) -> None:
    """What the action calendar.create_event does."""
    next_day = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
    data = {"entity_id": CAL, "summary": summary, "start_date": day, "end_date": next_day, **extra}
    if description is not None:
        data["description"] = description
    await hass.services.async_call("calendar", "create_event", data, blocking=True)
    await hass.async_block_till_done()


async def fails(
    hass: HomeAssistant, key: str, summary: str, description: str | None, **extra: Any
) -> ServiceValidationError:
    with pytest.raises(ServiceValidationError) as raised:
        await create(hass, summary, description, **extra)
    assert raised.value.translation_key == key
    assert raised.value.translation_domain == DOMAIN
    return raised.value


async def events(
    client: ClientSessionGenerator, start: str = "2026-12-01", end: str = "2026-12-31"
) -> list[dict[str, Any]]:
    """What the calendar panel reads."""
    http = await client()
    response = await http.get(f"/api/calendars/{CAL}?start={start}T00:00:00Z&end={end}T00:00:00Z")
    assert response.status == 200
    return await response.json()


async def summaries(client: ClientSessionGenerator, start: str, end: str) -> list[str]:
    return [event["summary"] for event in await events(client, start, end)]


def lines(event: dict[str, Any]) -> list[str]:
    return event["description"].split("\n")


async def ws_call(client: Any, message_type: str, **data: Any) -> dict[str, Any]:
    """A message of the calendar panel."""
    await client.send_json_auto_id({"type": message_type, "entity_id": CAL, **data})
    return await client.receive_json()


async def update(
    client: Any, uid: str, summary: str, description: str | None, start: str, end: str, **extra: Any
) -> dict[str, Any]:
    event = {"dtstart": start, "dtend": end, "summary": summary, **extra}
    if description is not None:
        event["description"] = description
    return await ws_call(client, "calendar/event/update", uid=uid, event=event)


def keys(entry: MockConfigEntry) -> set[str]:
    return set(entry.runtime_data.legs)


# ---- the entity


async def test_the_entity(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass)
    entities = er.async_get(hass)
    found = entities.async_get(CAL)
    assert found is not None
    assert found.unique_id == "calendar"
    assert found.config_entry_id == entry.entry_id
    assert found.device_id is None
    assert found.translation_key == "flights"
    assert hass.states.get(CAL).attributes["friendly_name"] == "Flights"
    assert state(hass, CAL) == "off"
    assert hass.states.get(CAL).attributes["supported_features"] == (
        CalendarEntityFeature.CREATE_EVENT | CalendarEntityFeature.DELETE_EVENT | CalendarEntityFeature.UPDATE_EVENT
    )
    # The people keep their devices. The calendar is not one of them.
    for slug in ("anna", "erik"):
        device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, slug)})
        assert CAL not in {item.entity_id for item in er.async_entries_for_device(entities, device.id)}


async def test_unavailable_without_flightradar24(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass, installed=False)
    assert state(hass, CAL) == "unavailable"
    assert state(hass, "sensor.anna_current_flight_status") == "unavailable"  # like the other entities
    assert keys(entry) == set()
    fr24.install()
    await hass.async_block_till_done()
    assert state(hass, CAL) == "off"
    fr24.uninstall()
    await hass.async_block_till_done()
    assert state(hass, CAL) == "unavailable"


async def test_the_calendar_needs_a_loaded_entry(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, CAL) == "unavailable"


# ---- adding flights


async def test_create_an_all_day_flight(hass: HomeAssistant, hass_client: ClientSessionGenerator) -> None:
    entry, fr24 = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    assert keys(entry) == {"person.anna|KL705|2026-12-11"}
    [event] = await events(hass_client)
    assert event["summary"] == "KL705"
    assert event["uid"] == "KL705_2026-12-11"
    assert event["start"] == {"date": "2026-12-11"}
    assert event["end"] == {"date": "2026-12-12"}
    assert lines(event) == ["People: Anna", "Status: Scheduled"]
    assert fr24.added == []  # tomorrow: not tracked yet


async def test_create_with_a_time_uses_the_day_in_the_time_zone(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass, time_zone="Europe/Berlin")
    # 00:30 in Berlin is 23:30 UTC on the day before.
    for summary, start, end in (
        ("KL705", "2026-12-11 00:30:00", "2026-12-11 03:30:00"),
        ("KL707", "2026-12-12 23:30:00", "2026-12-13 01:30:00"),
    ):
        await hass.services.async_call(
            "calendar",
            "create_event",
            {
                "entity_id": CAL,
                "summary": summary,
                "description": "Anna",
                "start_date_time": start,
                "end_date_time": end,
            },
            blocking=True,
        )
    assert keys(entry) == {"person.anna|KL705|2026-12-11", "person.anna|KL707|2026-12-12"}


async def test_create_with_the_in_option(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass)
    await hass.services.async_call(
        "calendar",
        "create_event",
        {"entity_id": CAL, "summary": "KL705", "description": "Erik", "in": {"days": 3}},
        blocking=True,
    )
    assert keys(entry) == {"person.erik|KL705|2026-12-13"}


@pytest.mark.parametrize(
    ("summary", "number"),
    [
        ("KL705", "KL705"),
        ("kl 705", "KL705"),
        ("KL705 Amsterdam \N{EN DASH} Lisbon", "KL705"),
        ("Holiday: kl 705, the early one", "KL705"),
    ],
)
async def test_create_reads_the_flight_number_from_the_title(hass: HomeAssistant, summary: str, number: str) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, summary, "Anna", "2026-12-11")
    assert keys(entry) == {f"person.anna|{number}|2026-12-11"}


@pytest.mark.parametrize(
    "description",
    [
        "Anna, Erik",
        "Anna & Erik",
        "Anna + Erik",
        "Anna/Erik",
        "Anna and Erik",
        "Anna en Erik",
        "both",
        "all",
        "everyone",
        "People: Anna, Erik",
        "People: both\nSomething else",
        "erik\nanna",
    ],
)
async def test_create_for_two_people(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, description: str
) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", description, "2026-12-11")
    assert keys(entry) == {"person.anna|KL705|2026-12-11", "person.erik|KL705|2026-12-11"}
    found = await events(hass_client)
    assert len(found) == 1  # one flight, one event
    assert lines(found[0])[0] == "People: Anna, Erik"


async def test_names_ignore_case_and_accents(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass, persons=("anna", "zoe"))
    hass.states.async_set("person.zoe", "home", {"friendly_name": "Zoë"})
    await create(hass, "KL705", "ZOE", "2026-12-11")
    await create(hass, "KL706", "zoë", "2026-12-11")
    await create(hass, "KL707", "Zoë and anna", "2026-12-11")
    assert keys(entry) == {
        "person.zoe|KL705|2026-12-11",
        "person.zoe|KL706|2026-12-11",
        "person.zoe|KL707|2026-12-11",
        "person.anna|KL707|2026-12-11",
    }


async def test_create_checks_the_input(hass: HomeAssistant) -> None:
    entry, fr24 = await setup_entry(hass)
    err = await fails(hass, "no_flight_number", "Holiday", "Anna")
    assert err.translation_placeholders == {"title": "Holiday"}
    await fails(hass, "no_flight_number", "Trip 2026", "Anna")
    err = await fails(hass, "no_person", "KL705", "")
    assert err.translation_placeholders == {"people": "Anna, Erik"}
    await fails(hass, "no_person", "KL705", None)
    await fails(hass, "no_person", "KL705", "People:")
    err = await fails(hass, "unknown_person", "KL705", "Anna, Bob")
    assert err.translation_placeholders == {"name": "Bob", "people": "Anna, Erik"}
    await fails(hass, "unknown_person", "KL705", "Anna\nsome note")
    await fails(hass, "date_in_past", "KL705", "Anna", day="2026-12-01")
    assert keys(entry) == set()  # nothing was added, also not for Anna in "Anna, Bob"
    assert fr24.attempts == []


async def test_a_repeating_flight_is_refused(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass)
    entity = hass.data["calendar"].get_entity(CAL)
    with pytest.raises(ServiceValidationError) as raised:
        await entity.async_create_event(
            summary="KL705",
            description="Anna",
            dtstart=dt.date(2026, 12, 11),
            dtend=dt.date(2026, 12, 12),
            rrule="FREQ=WEEKLY",
        )
    assert raised.value.translation_key == "repeat_not_supported"
    assert keys(entry) == set()


async def test_two_people_with_the_same_name_are_not_guessed(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass, persons=("alex", "alex_work"))
    hass.states.async_set("person.alex_work", "home", {"friendly_name": "Alex"})
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex"})
    await fails(hass, "ambiguous_person", "KL705", "Alex")
    await create(hass, "KL705", "person.alex_work", "2026-12-11")
    assert keys(entry) == {"person.alex_work|KL705|2026-12-11"}


async def test_create_adds_the_flight_to_flightradar24_when_the_day_has_come(hass: HomeAssistant) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(5), hours=3, origin="AMS", destination="LIS"))
    await create(hass, "KL705", "both", "2026-12-10")
    assert fr24.added == ["KL705"]  # once, for both people
    assert state(hass, "sensor.anna_current_flight_flight_number") == "KL705"
    assert state(hass, "sensor.erik_current_flight_flight_number") == "KL705"


async def test_create_works_through_the_websocket(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    entry, _ = await setup_entry(hass)
    client = await hass_ws_client(hass)
    event = {"dtstart": "2026-12-11", "dtend": "2026-12-12", "summary": "KL705", "description": "Anna"}
    assert (await ws_call(client, "calendar/event/create", event=event))["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-11"}
    reply = await ws_call(client, "calendar/event/create", event=event | {"description": "Bob"})
    assert not reply["success"]
    assert reply["error"]["code"] == "failed"
    assert keys(entry) == {"person.anna|KL705|2026-12-11"}


# ---- seeing flights


async def test_a_flight_with_times_is_a_timed_event(hass: HomeAssistant, hass_client: ClientSessionGenerator) -> None:
    _, fr24 = await setup_entry(hass, time_zone="Europe/Berlin")
    fr24.offer(make_flight("KL705", departure=ts(5), hours=3, origin="AMS", destination="LIS"))
    await create(hass, "KL705", "both", "2026-12-10")
    [event] = await events(hass_client)
    assert event["summary"] == "KL705 AMS → LIS"
    assert event["uid"] == "KL705_2026-12-10"
    # 13:00 UTC to 16:00 UTC, shown in Berlin time.
    assert event["start"] == {"dateTime": "2026-12-10T14:00:00+01:00"}
    assert event["end"] == {"dateTime": "2026-12-10T17:00:00+01:00"}
    assert lines(event) == [
        "People: Anna, Erik",
        "From: AMS Airport, AMS City (AMS)",
        "To: LIS Airport, LIS City (LIS)",
        "Status: Scheduled",
        "Scheduled departure: 2026-12-10 14:00 CET",
        "Scheduled arrival: 2026-12-10 17:00 CET",
        "Departure terminal: 1",
        "Departure gate: A5",
        "Arrival terminal: 5",
    ]


async def test_the_description_follows_the_flight(hass: HomeAssistant, hass_client: ClientSessionGenerator) -> None:
    _, fr24 = await setup_entry(hass, time_zone="Europe/Berlin")
    fr24.offer(make_flight("KL705", departure=ts(5), hours=3, origin="AMS", destination="LIS"))
    await create(hass, "KL705", "Anna", "2026-12-10")
    await fr24.update(
        "KL705",
        time_real_departure=ts(5, 10),
        time_estimated_arrival=ts(8, 20),
        altitude=30000,
        airport_destination_gate="B4",
        airport_destination_baggage=7,
    )
    [event] = await events(hass_client)
    assert lines(event) == [
        "People: Anna",
        "From: AMS Airport, AMS City (AMS)",
        "To: LIS Airport, LIS City (LIS)",
        "Status: In the air",
        "Scheduled departure: 2026-12-10 14:00 CET",
        "Actual departure: 2026-12-10 14:10 CET",
        "Scheduled arrival: 2026-12-10 17:00 CET",
        "Estimated arrival: 2026-12-10 17:20 CET",
        "Departure terminal: 1",
        "Departure gate: A5",
        "Arrival terminal: 5",
        "Arrival gate: B4",
        "Baggage belt: 7",
    ]
    # The event follows the best known times.
    assert event["start"] == {"dateTime": "2026-12-10T14:10:00+01:00"}
    assert event["end"] == {"dateTime": "2026-12-10T17:20:00+01:00"}


async def test_summary_and_description_with_only_some_airports(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    leg = entry.runtime_data.legs["person.anna|KL705|2026-12-11"]
    leg.places["origin"] = {"code": "AMS"}
    [event] = await events(hass_client)
    assert event["summary"] == "KL705"  # one airport is not a route
    assert lines(event) == ["People: Anna", "From: AMS", "Status: Scheduled"]
    leg.places["origin"] = {"city": "Amsterdam"}
    [event] = await events(hass_client)
    assert lines(event) == ["People: Anna", "From: Amsterdam", "Status: Scheduled"]


async def test_times_that_do_not_make_a_trip_stay_all_day(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    leg = entry.runtime_data.legs["person.anna|KL705|2026-12-11"]
    leg.times = {"dep_scheduled": ts(30)}
    [event] = await events(hass_client)
    assert event["start"] == {"date": "2026-12-11"}  # no arrival yet
    leg.times = {"dep_scheduled": ts(30), "arr_scheduled": ts(29)}
    [event] = await events(hass_client)
    assert event["start"] == {"date": "2026-12-11"}  # it arrives before it leaves: not believable


async def test_the_most_complete_leg_speaks_for_the_flight(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    entry.runtime_data.legs["person.anna|KL705|2026-12-11"].update_from(
        make_flight("KL705", departure=ts(30), origin="AMS", destination="LIS"), ts()
    )
    await create(hass, "KL705", "Erik", "2026-12-11")  # Erik's leg knows nothing yet
    [event] = await events(hass_client)
    assert event["summary"] == "KL705 AMS → LIS"
    assert lines(event)[0] == "People: Anna, Erik"


async def test_events_in_a_range(hass: HomeAssistant, hass_client: ClientSessionGenerator) -> None:
    await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    await create(hass, "KL706", "Erik", "2026-12-14")
    await create(hass, "KL707", "both", "2026-12-20")
    assert await summaries(hass_client, "2026-12-01", "2026-12-31") == ["KL705", "KL706", "KL707"]
    assert await summaries(hass_client, "2026-12-12", "2026-12-15") == ["KL706"]
    # An event that starts when the range ends is not in it.
    assert await summaries(hass_client, "2026-12-11", "2026-12-14") == ["KL705"]
    assert await summaries(hass_client, "2026-12-12", "2026-12-14") == []
    assert await summaries(hass_client, "2026-12-14", "2026-12-21") == ["KL706", "KL707"]
    assert await summaries(hass_client, "2026-12-21", "2026-12-25") == []
    # The same through the action that automations use.
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": CAL, "start_date_time": "2026-12-10 00:00:00", "duration": {"days": 5}},
        blocking=True,
        return_response=True,
    )
    assert [event["summary"] for event in result[CAL]["events"]] == ["KL705", "KL706"]


async def test_cleared_flights_and_people_that_are_not_followed_are_not_shown(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(5)))
    await create(hass, "KL705", "both", "2026-12-10")
    await call(hass, "clear_current_flight", person=ANNA)
    [event] = await events(hass_client)
    assert lines(event)[0] == "People: Erik"
    await call(hass, "clear_current_flight", person=ERIK)
    assert await events(hass_client) == []
    # A person who is not followed any more.
    await create(hass, "KL708", "Anna", "2026-12-12")
    assert len(await events(hass_client)) == 1
    entry.runtime_data.persons = [ERIK]
    assert await events(hass_client) == []


async def test_a_cleared_flight_comes_back_when_it_is_added_again(hass: HomeAssistant) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    entry.runtime_data.legs["person.anna|KL705|2026-12-11"].cleared = True
    await create(hass, "KL705", "Anna", "2026-12-11")
    assert not entry.runtime_data.legs["person.anna|KL705|2026-12-11"].cleared


async def test_flights_stay_for_a_week_after_they_ended(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, freezer: FrozenDateTimeFactory
) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(5), hours=3))
    await create(hass, "KL705", "Anna", "2026-12-10")
    await fr24.update("KL705", time_real_arrival=ts(8, 5), altitude=0)
    await fr24.fire("landed")
    await fr24.fire("arrived_gate")
    fr24.tracked.clear()
    fr24.publish()
    # It ended 45 minutes after landing, at 16:50 UTC. A week after that is 17 December, 16:50 UTC.
    await advance(hass, freezer, days=6, hours=8)  # 16 December, 16:00 UTC
    assert len(await events(hass_client, "2026-12-01", "2027-01-31")) == 1
    assert keys(entry) == {"person.anna|KL705|2026-12-10"}
    await advance(hass, freezer, days=1)  # 17 December, 16:00 UTC: still inside
    assert len(await events(hass_client, "2026-12-01", "2027-01-31")) == 1
    await advance(hass, freezer, hours=1)  # 17:00 UTC: a week and ten minutes
    assert await events(hass_client, "2026-12-01", "2027-01-31") == []
    assert state(hass, CAL) == "off"
    assert keys(entry) == set()  # the sync forgot it as well


async def test_a_flight_without_times_goes_too(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, freezer: FrozenDateTimeFactory
) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-10")
    # It ends 36 hours after noon of its day: 12 December, 00:00. A week later is 19 December, 00:00.
    await advance(hass, freezer, days=8, hours=15)  # 18 December, 23:00
    assert len(await events(hass_client, "2026-12-01", "2027-01-31")) == 1
    await advance(hass, freezer, hours=2)  # 19 December, 01:00
    assert await events(hass_client, "2026-12-01", "2027-01-31") == []
    assert keys(entry) == set()


# ---- the state


async def test_state_is_on_while_a_flight_is_under_way(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    _, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(5), hours=3, origin="AMS", destination="LIS"))
    assert state(hass, CAL) == "off"
    await create(hass, "KL705", "Anna", "2026-12-10")
    attributes = hass.states.get(CAL).attributes
    assert state(hass, CAL) == "off"  # it leaves in 5 hours
    assert attributes["message"] == "KL705 AMS → LIS"
    assert attributes["all_day"] is False
    assert attributes["start_time"] == "2026-12-10 13:00:00"
    assert attributes["end_time"] == "2026-12-10 16:00:00"
    assert attributes["description"].startswith("People: Anna\n")
    await advance(hass, freezer, hours=5, minutes=1)
    assert state(hass, CAL) == "on"
    await advance(hass, freezer, hours=3)
    assert state(hass, CAL) == "off"
    # The flight has ended, so it is not the current one any more.
    assert "message" not in hass.states.get(CAL).attributes


async def test_state_shows_the_next_flight(hass: HomeAssistant) -> None:
    await setup_entry(hass)
    await create(hass, "KL707", "Anna", "2026-12-14")
    await create(hass, "KL705", "Anna", "2026-12-11")
    attributes = hass.states.get(CAL).attributes
    assert attributes["message"] == "KL705"
    assert attributes["all_day"] is True
    assert state(hass, CAL) == "off"


async def test_state_is_on_all_day_while_the_times_are_not_known(hass: HomeAssistant) -> None:
    await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-10")
    assert state(hass, CAL) == "on"


# ---- deleting


async def test_delete_forgets_the_flight_for_everyone(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(2)), make_flight("KL706", departure=ts(3)))
    await create(hass, "KL705", "both", "2026-12-10")
    await create(hass, "KL706", "Anna", "2026-12-10")
    assert fr24.added == ["KL705", "KL706"]
    client = await hass_ws_client(hass)
    assert (await ws_call(client, "calendar/event/delete", uid="KL705_2026-12-10"))["success"]
    await hass.async_block_till_done()
    assert keys(entry) == {"person.anna|KL706|2026-12-10"}
    assert fr24.removed == ["KL705"]  # nobody needs it any more
    assert state(hass, "sensor.erik_current_flight_flight_number") == "unknown"
    assert state(hass, "sensor.anna_current_flight_flight_number") == "KL706"
    # The same event again: it is gone.
    reply = await ws_call(client, "calendar/event/delete", uid="KL705_2026-12-10")
    assert not reply["success"]
    assert "KL705_2026-12-10" in reply["error"]["message"]


async def test_delete_keeps_the_flight_of_another_date(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    await create(hass, "KL705", "Anna", "2026-12-12")
    client = await hass_ws_client(hass)
    assert (await ws_call(client, "calendar/event/delete", uid="KL705_2026-12-11"))["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-12"}


# ---- editing


async def test_update_moves_the_flight(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, hass_client: ClientSessionGenerator
) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "both", "2026-12-11")
    client = await hass_ws_client(hass)
    reply = await update(client, "KL705_2026-12-11", "KL705", "Anna, Erik", "2026-12-13", "2026-12-14")
    assert reply["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-13", "person.erik|KL705|2026-12-13"}
    [event] = await events(hass_client)
    assert event["uid"] == "KL705_2026-12-13"
    assert event["start"] == {"date": "2026-12-13"}
    # The old id is gone.
    reply = await update(client, "KL705_2026-12-11", "KL705", "Anna", "2026-12-13", "2026-12-14")
    assert not reply["success"]
    # A move into the past is refused and changes nothing.
    reply = await update(client, "KL705_2026-12-13", "KL705", "Anna, Erik", "2026-12-01", "2026-12-02")
    assert not reply["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-13", "person.erik|KL705|2026-12-13"}


async def test_update_adds_and_removes_people(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(2)))
    await create(hass, "KL705", "Anna", "2026-12-10")
    client = await hass_ws_client(hass)
    uid = "KL705_2026-12-10"
    assert (await update(client, uid, "KL705", "People: Anna, Erik", "2026-12-10", "2026-12-11"))["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-10", "person.erik|KL705|2026-12-10"}
    assert fr24.added == ["KL705"]
    assert state(hass, "sensor.erik_current_flight_flight_number") == "KL705"
    # Anna gets off. Erik keeps the flight, so Flightradar24 keeps it too.
    assert (await update(client, uid, "KL705", "Erik", "2026-12-10", "2026-12-11"))["success"]
    assert keys(entry) == {"person.erik|KL705|2026-12-10"}
    assert fr24.removed == []
    assert state(hass, "sensor.anna_current_flight_flight_number") == "unknown"
    # Nothing changes when nothing is different.
    assert (await update(client, uid, "KL705", "Erik", "2026-12-10", "2026-12-11"))["success"]
    assert keys(entry) == {"person.erik|KL705|2026-12-10"}
    # Nobody on the flight is not possible: delete the event for that.
    for description in ("", None, "People:"):
        assert not (await update(client, uid, "KL705", description, "2026-12-10", "2026-12-11"))["success"]
    reply = await update(client, uid, "KL705", "Erik, Bob", "2026-12-10", "2026-12-11")
    assert not reply["success"]
    assert "Bob" in reply["error"]["message"]
    assert keys(entry) == {"person.erik|KL705|2026-12-10"}


async def test_update_changes_the_flight_number(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(2)), make_flight("KL709", departure=ts(3)))
    await create(hass, "KL705", "Anna", "2026-12-10")
    client = await hass_ws_client(hass)
    assert (await update(client, "KL705_2026-12-10", "KL 709", "Anna", "2026-12-10", "2026-12-11"))["success"]
    assert keys(entry) == {"person.anna|KL709|2026-12-10"}
    assert fr24.removed == ["KL705"]
    assert fr24.added == ["KL705", "KL709"]
    reply = await update(client, "KL709_2026-12-10", "Holiday", "Anna", "2026-12-10", "2026-12-11")
    assert not reply["success"]
    assert keys(entry) == {"person.anna|KL709|2026-12-10"}


async def test_update_refuses_a_repeat(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    entry, _ = await setup_entry(hass)
    await create(hass, "KL705", "Anna", "2026-12-11")
    client = await hass_ws_client(hass)
    reply = await update(
        client, "KL705_2026-12-11", "KL705", "Anna, Erik", "2026-12-11", "2026-12-12", rrule="FREQ=DAILY"
    )
    assert not reply["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-11"}


async def test_the_id_stays_when_the_event_gets_its_times(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    hass_client: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An all-day event becomes a timed one. An edit with the new start is still about the same flight."""
    entry, fr24 = await setup_entry(hass, time_zone="Europe/Berlin")
    client = await hass_ws_client(hass)  # before the first request: the web server freezes its routes then
    await create(hass, "KL705", "Anna", "2026-12-11")
    [before] = await events(hass_client)
    assert before["start"] == {"date": "2026-12-11"}
    # The times arrive: the flight leaves at 00:40 CET on the 11th, which is 23:40 UTC on the 10th.
    fr24.offer(make_flight("KL705", departure=ts(15, 40), hours=3, origin="AMS", destination="LIS"))
    await advance(hass, freezer, hours=13)  # three hours before departure is 20:40 UTC: it is tracked now
    [after] = await events(hass_client)
    assert after["uid"] == before["uid"] == "KL705_2026-12-11"
    assert after["start"] == {"dateTime": "2026-12-11T00:40:00+01:00"}
    uid = before["uid"]
    # The dialog sends the timed start back. It is the day that is shown, so it is not a move.
    reply = await update(
        client, uid, after["summary"], after["description"], "2026-12-11T00:40:00+01:00", "2026-12-11T03:40:00+01:00"
    )
    assert reply["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-11"}
    # The dialog was opened before the times arrived and sends the old all-day start. That is the stored day.
    assert (await update(client, uid, "KL705", "People: Anna, Erik", "2026-12-11", "2026-12-12"))["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-11", "person.erik|KL705|2026-12-11"}
    # Only another day is a move.
    reply = await update(
        client, uid, "KL705", "People: Anna, Erik", "2026-12-14T09:00:00+01:00", "2026-12-14T12:00:00+01:00"
    )
    assert reply["success"]
    assert keys(entry) == {"person.anna|KL705|2026-12-14", "person.erik|KL705|2026-12-14"}


# ---- the lifetime


async def test_flights_survive_a_reload(hass: HomeAssistant, hass_client: ClientSessionGenerator) -> None:
    entry, fr24 = await setup_entry(hass)
    fr24.offer(make_flight("KL705", departure=ts(30), hours=3, origin="AMS", destination="LIS"))
    await create(hass, "KL705", "both", "2026-12-11")
    await create(hass, "KL706", "Erik", "2026-12-15")
    before = await events(hass_client)
    assert len(before) == 2
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert await events(hass_client) == before
    assert state(hass, CAL) == "off"
    assert er.async_get(hass).async_get(CAL).unique_id == "calendar"


async def test_a_calendar_without_flights(hass: HomeAssistant, hass_client: ClientSessionGenerator) -> None:
    await setup_entry(hass)
    assert await events(hass_client) == []
    assert "message" not in hass.states.get(CAL).attributes
