"""Reading the title and the description of a calendar event."""

from __future__ import annotations

import datetime as dt

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.in_flight.parsing import day_of, find_flight_number, fold, names_in, pick_people

TRAVELERS = {"person.anna": "Anna", "person.erik": "Erik", "person.zoe": "Zoë"}


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("KL705", "KL705"),
        ("kl705", "KL705"),
        ("KL 705", "KL705"),
        (" kl   705 ", "KL705"),
        ("KL705 Amsterdam \N{EN DASH} Lisbon", "KL705"),
        ("Flight to Lisbon: KL705, with a view", "KL705"),
        ("Lisbon trip LH 400", "LH400"),
        ("QR168A", "QR168A"),
        ("U2 1234", "U21234"),
        ("KL705 LH400", "KL705"),
        ("KL705 AMS → LIS", "KL705"),
        ("Trip 2026", None),
        ("2026", None),
        ("Amsterdam \N{EN DASH} Lisbon", None),
        ("KL", None),
        ("", None),
        (None, None),
    ],
)
def test_find_flight_number(title: str | None, expected: str | None) -> None:
    assert find_flight_number(title) == expected


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Anna", ["Anna"]),
        ("Anna, Erik", ["Anna", "Erik"]),
        ("Anna & Erik", ["Anna", "Erik"]),
        ("Anna+Erik", ["Anna", "Erik"]),
        ("Anna/Erik", ["Anna", "Erik"]),
        ("Anna and Erik", ["Anna", "Erik"]),
        ("Anna AND Erik", ["Anna", "Erik"]),
        ("Anna en Erik", ["Anna", "Erik"]),
        ("Anna\nErik", ["Anna", "Erik"]),
        ("Anna\r\nErik", ["Anna", "Erik"]),
        ("People: Anna, Erik\r\nFrom: Schiphol", ["Anna", "Erik"]),
        ("Anna; Erik.", ["Anna", "Erik"]),
        ("  Anna ,, Erik ,  ", ["Anna", "Erik"]),
        ("Mary Jane", ["Mary Jane"]),
        ("People: Anna, Erik", ["Anna", "Erik"]),
        ("people:Anna", ["Anna"]),
        ("People: Anna\nFrom: Schiphol Airport, Amsterdam (AMS)\nStatus: Scheduled", ["Anna"]),
        ("Note\nPeople: Erik\nTo: Lisbon, Portugal", ["Erik"]),
        ("", []),
        (None, []),
        ("People:", []),
    ],
)
def test_names_in(description: str | None, expected: list[str]) -> None:
    assert names_in(description) == expected


def test_fold_ignores_case_accents_and_spaces() -> None:
    assert fold("Zoë") == fold("zoe") == fold("ZOE") == "zoe"
    assert fold("  Mary_Jane  ") == fold("mary jane") == "mary jane"
    assert fold("Renée") == "renee"


def test_pick_people_by_name_or_id() -> None:
    assert pick_people(["Anna"], TRAVELERS) == ["person.anna"]
    assert pick_people(["anna", "ERIK"], TRAVELERS) == ["person.anna", "person.erik"]
    assert pick_people(["zoe"], TRAVELERS) == ["person.zoe"]
    assert pick_people(["Zoë"], TRAVELERS) == ["person.zoe"]
    assert pick_people(["person.erik"], TRAVELERS) == ["person.erik"]
    assert pick_people(["Anna", "anna", "person.anna"], TRAVELERS) == ["person.anna"]


@pytest.mark.parametrize("word", ["both", "ALL", "Everyone"])
def test_pick_people_everyone(word: str) -> None:
    assert pick_people([word], TRAVELERS) == ["person.anna", "person.erik", "person.zoe"]
    assert pick_people(["Zoë", word], TRAVELERS) == ["person.zoe", "person.anna", "person.erik"]


def test_pick_people_refuses_to_guess() -> None:
    for names, key in (([], "no_person"), (["Bob"], "unknown_person"), (["Anna", "Bob"], "unknown_person")):
        with pytest.raises(ServiceValidationError) as raised:
            pick_people(names, TRAVELERS)
        assert raised.value.translation_key == key
        assert raised.value.translation_placeholders["people"] == "Anna, Erik, Zoë"
    with pytest.raises(ServiceValidationError) as raised:
        pick_people(["Bob"], TRAVELERS)
    assert raised.value.translation_placeholders["name"] == "Bob"


def test_pick_people_two_people_with_the_same_name() -> None:
    twins = {"person.alex": "Alex", "person.alex_work": "Alex"}
    with pytest.raises(ServiceValidationError) as raised:
        pick_people(["alex"], twins)
    assert raised.value.translation_key == "ambiguous_person"
    assert pick_people(["person.alex_work"], twins) == ["person.alex_work"]


def test_day_of_uses_the_time_zone(hass) -> None:
    dt_util.set_default_time_zone(dt_util.get_time_zone("Europe/Amsterdam"))
    try:
        assert day_of(dt.date(2026, 12, 11)) == dt.date(2026, 12, 11)
        # 23:30 UTC is already the next day in Amsterdam.
        assert day_of(dt.datetime(2026, 12, 10, 23, 30, tzinfo=dt.UTC)) == dt.date(2026, 12, 11)
        assert day_of(dt.datetime(2026, 12, 10, 22, 30, tzinfo=dt.UTC)) == dt.date(2026, 12, 10)
    finally:
        dt_util.set_default_time_zone(dt.UTC)
