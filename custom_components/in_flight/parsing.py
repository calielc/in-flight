"""Reading what a person types in the calendar: the flight number in the title and the people in the description."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata

from homeassistant.util import dt as dt_util

from .const import FLIGHT_RE
from .coordinator import error

# These words in the description mean every followed person.
EVERYONE = {"both", "all", "everyone"}

_PEOPLE_LINE = re.compile(r"^\s*people\s*:(.*)$", re.IGNORECASE | re.MULTILINE)
_SEPARATORS = re.compile(r"[,&+/;\r\n]|\s+(?:and|en)\s+", re.IGNORECASE)
_EDGE = " \t.,;:()[]\"'"


def fold(text: str) -> str:
    """Compare names without case, accents, underscores and extra spaces: "Zoë" and "zoe" are the same."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(plain.replace("_", " ").casefold().split())


def _is_flight_number(text: str) -> bool:
    # The airline code has a letter. That keeps a year such as 2026 from being a flight number.
    return bool(FLIGHT_RE.match(text)) and any(char.isalpha() for char in text[:2])


def find_flight_number(title: str | None) -> str | None:
    """The first word of the title that is a flight number, written with or without a space: "kl 705" is KL705."""
    words = [word.strip(_EDGE).upper() for word in (title or "").split()]
    words = [word for word in words if word]
    for index, word in enumerate(words):
        if _is_flight_number(word):
            return word
        if index + 1 < len(words) and _is_flight_number(joined := word + words[index + 1]):
            return joined
    return None


def names_in(description: str | None) -> list[str]:
    """The names in the description. A line "People: ..." wins over everything else in the text."""
    text = description or ""
    if line := _PEOPLE_LINE.search(text):
        text = line.group(1)
    return [name for part in _SEPARATORS.split(text) if (name := part.strip(_EDGE))]


def pick_people(names: list[str], travelers: dict[str, str]) -> list[str]:
    """The entity ids of the people that the names stand for. travelers maps an entity id to its display name.

    A name can be the display name or the id of a person ("Zoë", "zoe", "person.zoe"), or one of the words that
    stand for everyone. A name that fits no one, or more than one person, is an error. Nobody is guessed.
    """
    people = ", ".join(travelers.values())
    aliases: dict[str, set[str]] = {}
    for entity_id, display in travelers.items():
        for alias in (display, entity_id.split(".", 1)[1], entity_id):
            aliases.setdefault(fold(alias), set()).add(entity_id)
    chosen: list[str] = []
    for name in names:
        key = fold(name)
        if key in EVERYONE:
            found = list(travelers)
        elif not (found := sorted(aliases.get(key, ()))):
            raise error("unknown_person", name=name, people=people)
        elif len(found) > 1:
            raise error("ambiguous_person", name=name, people=people)
        chosen += [person for person in found if person not in chosen]
    if not chosen:
        raise error("no_person", people=people)
    return chosen


def day_of(value: dt.date | dt.datetime) -> dt.date:
    """The day of an event start, in the time zone of Home Assistant."""
    return dt_util.as_local(value).date() if isinstance(value, dt.datetime) else value
