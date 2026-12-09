"""Constants for In Flight."""

from __future__ import annotations

import datetime as dt
import re

DOMAIN = "in_flight"
CONF_PERSONS = "persons"

# The Flightradar24 integration (AlexandrErohin/home-assistant-flightradar24). It is used only through its
# entities, its actions and its events.
FR24_DOMAIN = "flightradar24"
FR24_TRACKED = "sensor.flightradar24_additional_tracked"
FR24_ADD = "text.flightradar24_add_to_track"
FR24_REMOVE = "text.flightradar24_remove_from_track"
FR24_EVENTS = {
    "flightradar24_tracked_left_gate": "left_gate",
    "flightradar24_tracked_took_off": "took_off",
    "flightradar24_tracked_landed": "landed",
    "flightradar24_tracked_arrived_gate": "arrived_gate",
}

# Events that In Flight fires, one per person on the flight.
EVENT_LEFT_GATE = "in_flight_left_gate"
EVENT_TOOK_OFF = "in_flight_took_off"
EVENT_LANDED = "in_flight_landed"
EVENT_ARRIVED_GATE = "in_flight_arrived_gate"
EVENT_DELAYED = "in_flight_delayed"
EVENT_BACK_ON_TIME = "in_flight_back_on_time"
EVENT_OF = {
    "left_gate": EVENT_LEFT_GATE,
    "took_off": EVENT_TOOK_OFF,
    "landed": EVENT_LANDED,
    "arrived_gate": EVENT_ARRIVED_GATE,
}

STATUSES = ["scheduled", "left_gate", "in_air", "landed", "arrived", "cancelled"]

FLIGHT_RE = re.compile(r"^[A-Z0-9]{2}\d{1,4}[A-Z]?$")

# All times below are in seconds, to compare with the epoch times that Flightradar24 reports.
HOUR = 3600
MINUTE = 60
SAME_FLIGHT = 12 * HOUR  # the same number flies every day: the timetable must be this close to the booking
TRACK_BEFORE_DEPARTURE = 3 * HOUR  # ask Flightradar24 to track the flight this long before it leaves
CURRENT_BEFORE_DEPARTURE = 24 * HOUR  # a flight is the person's current flight from this long before departure
KEEP_AFTER_LANDING = 45 * MINUTE  # long enough to fetch the bags
POSITION_AFTER_LANDING = 30 * MINUTE  # the plane's position is kept while it taxis to the gate
GIVE_UP_AFTER_ARRIVAL = 6 * HOUR  # a flight that never reported its landing stops being current
LOOKUP_AHEAD = 36 * HOUR  # a flight added without a date must leave within this time
LOOKUP_BEHIND_CURRENT = 24 * HOUR  # ... and a flight to follow now must have left no longer ago than this
LOOKUP_BEHIND_NEXT = 3 * HOUR
DELAY_THRESHOLD = 10 * MINUTE  # a new arrival estimate this far off is announced
PRUNE_AFTER = 7 * 24 * HOUR  # finished flights are forgotten after this long

ADD_RETRY = dt.timedelta(minutes=10)  # at most one attempt to add a flight to Flightradar24 per this time
SYNC_INTERVAL = dt.timedelta(minutes=1)

# How long an action waits for Flightradar24 to show a flight that was just added.
FETCH_TIMEOUT = 20.0
FETCH_POLL = 1.0

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.flights"
