<p align="center">
  <img src="assets/icon@2x.png" alt="In Flight" width="160">
</p>

<h1 align="center">In Flight</h1>

<p align="center">
  A Home Assistant integration that follows people while they are on a flight, anywhere in the world.
  Each person gets a live tracker, status sensors and events.
</p>

<p align="center">
  <img alt="Home Assistant" src="https://img.shields.io/badge/Home%20Assistant-2026.2%2B-41BDF5?logo=homeassistant&logoColor=white">
  <img alt="HACS" src="https://img.shields.io/badge/HACS-custom-orange">
  <img alt="IoT class" src="https://img.shields.io/badge/IoT-calculated-success">
  <img alt="Licence" src="https://img.shields.io/badge/licence-MIT-blue">
</p>

---

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Install](#install)
- [Configuration](#configuration)
- [Add flights in the calendar](#add-flights-in-the-calendar)
- [Actions](#actions)
- [Entities](#entities)
- [Events](#events)
- [Examples](#examples)
- [Tips](#tips)
- [Development](#development)
- [Acknowledgements](#acknowledgements)

## Features

- One calendar, "Flights", where you add, edit and delete flights, and where you see them.
- One device for each person, named "Anna current flight" for a person called Anna.
- A `device_tracker` that shows where the plane is while the person is in it.
- Sensors for the status, the airports, the times, the delay, the progress, the terminal, the gate and the baggage belt.
- Events when the plane leaves the gate, takes off, lands and reaches the gate, and when the arrival time moves.
- No home airport. A flight can start and end anywhere.
- No API keys. All data comes from the Flightradar24 integration.
- Connections work. A person can have flights A to B and B to C.

In Flight does not send notifications. You write the automations.

## How it works

In Flight needs the [Flightradar24 integration](https://github.com/AlexandrErohin/home-assistant-flightradar24) for HACS. It uses only its entities, actions and events.

1. You tell In Flight who flies which flight on which day. You do it in the calendar or with an action.
2. Three hours before departure, In Flight adds the flight to the tracked list of Flightradar24. If you gave only a date, the departure time is not known yet. Then In Flight asks Flightradar24 about the flight from three hours before the start of that day, reads the time, and stops tracking it until three hours before departure.
3. In Flight reads the flight from the sensor `sensor.flightradar24_additional_tracked` and listens to its events.
4. The data of each flight is kept for each person. Flightradar24 forgets a flight after arrival. In Flight does not.
5. When nobody needs the flight any more, In Flight removes it from Flightradar24. It only removes flights that it added itself. While someone still follows a flight, it stays at Flightradar24 for as long as the plane is in the air, also on a flight of 12 hours or more. If you remove or clear the flight and nobody else follows it, it leaves Flightradar24 at once, also in the air.

The same flight number flies every day. In Flight matches a flight by its number and by its scheduled time, which must be within 12 hours of the date you gave.

### The current flight

Each person has one current flight. It is the earliest flight that is not finished. It becomes current 24 hours before its scheduled departure. It stays current while the plane is in the air, however long that takes. It stops 45 minutes after landing, so you can still read the baggage belt.

The sensors and the tracker show the current flight. They are unknown when the person has none.

## Install

In Flight is a HACS custom repository.

1. Install and set up the [Flightradar24 integration](https://github.com/AlexandrErohin/home-assistant-flightradar24) first.
2. In HACS, open the menu at the top right and choose **Custom repositories**.
3. Add `https://github.com/calielc/in-flight` with the type **Integration**.
4. Search for **In Flight** in HACS, download it and restart Home Assistant.
5. Go to **Settings**, **Devices & services**, **Add integration** and choose **In Flight**.

To install by hand, copy the folder `custom_components/in_flight` into the `custom_components` folder of your configuration and restart Home Assistant.

## Configuration

The setup asks which `person` entities are travelers. You can choose more than one. To change them later, open the integration and choose **Configure**. The integration reloads by itself.

The setup stops with the reason "Flightradar24 is missing" when the Flightradar24 integration is not installed.

Only one In Flight entry is possible.

## Add flights in the calendar

In Flight has one calendar. Its entity is `calendar.in_flight` and its name is "Flights". It is the place for your flights. In Flight does not read any other calendar.

To add a flight:

1. Open **Calendar** in the sidebar and choose the calendar **Flights**.
2. Add an event.
3. Write the flight number in the title, for example `KL705`.
4. Choose the day of the departure.
5. Write who is on the flight in the description, for example `Anna`, or `both`.
6. Save the event.

The calendar does the same as the action `in_flight.add_flight` for each person.

The rules:

- The title can have more words, for example `KL705 Amsterdam to Lisbon`. In Flight uses the first word that looks like a flight number. A space inside the number is fine: `KL 705`.
- The day is the day of the start of the event. It is read in the time zone of Home Assistant. A time of day is not used.
- The description has the names of the people. A name is the name of the person or the id of the person, for example `Anna` or `anna`. Capitals and accents do not matter.
- Separate the names with a comma, `&`, `+`, `/`, a new line, or the words `and` and `en`. The words `both`, `all` and `everyone` mean all people that In Flight follows.
- The description can start with `People:`, for example `People: Anna, Erik`. In Flight then reads only that line.
- If a name is not known, or the description is empty, In Flight adds nothing and shows an error with the names that it knows. It never guesses.
- A flight cannot repeat.

### What the calendar shows

- One event for each flight, with all people on it.
- The title is the flight number. When the airports are known, it is for example `KL705 AMS → LIS`.
- The event is for the whole day until Flightradar24 shows the times. Then it runs from the departure to the arrival. It uses the best known times: real, then estimated, then scheduled.
- The description lists the people, the airports, the status, the times, and the terminal, gate and baggage belt when they are known. The times are in the time zone of Home Assistant. The text is in English.
- A flight stays in the calendar for 7 days after it ended.
- A person that cleared a flight with `clear_current_flight` is not in the event any more. A flight that nobody follows is not shown.
- The state of `calendar.in_flight` is `on` while an event is going on. This includes the whole day when the times are not known yet. The attributes are those of the flight that is under way, or else of the next flight.
- If Flightradar24 is not available, the calendar is unavailable, like the other entities.

### Edit and delete a flight

- To change the day, move the event to another day. In Flight moves the flight for everyone on it.
- To add or remove a person, change the line `People:` in the description. Keep at least one person.
- To change the flight number, change the title.
- To delete the flight, delete the event. The flight is forgotten for everyone on it. It is removed from Flightradar24 when nobody needs it.

When Flightradar24 shows the times, the event changes from a whole day to a timed event. It keeps the same identity, so an edit that is open at that moment still changes the same flight.

### The same with an action

```yaml
action: calendar.create_event
target:
  entity_id: calendar.in_flight
data:
  summary: KL705
  description: both
  start_date: "2026-12-14"
  end_date: "2026-12-15"
```

`end_date` is the day after. Home Assistant has no action to delete an event. Delete it in the calendar.

## Actions

All actions take a `person`. It must be one of the travelers that you chose. A flight is a flight number, for example `QR168`. Wrong input gives an error with a clear text. The calendar and these actions change the same flights.

Every action can return a response with what it did.

| Action | Fields | What it does |
| --- | --- | --- |
| `in_flight.add_flight` | `person`, `flight`, `date` (optional) | Adds a flight for a person. Without a date, it uses the next flight that Flightradar24 shows within 36 hours. |
| `in_flight.remove_flight` | `person`, `flight`, `date` (optional) | Removes a flight of a person. The date is needed only when the person has the flight on more than one date. |
| `in_flight.set_current_flight` | `person`, `flight` | Follows a flight now. It replaces the current flight of the person. The old flight is cleared for that person. |
| `in_flight.clear_current_flight` | `person` | Stops following the current flight. Other people on the same flight keep it. |

Notes:

- Several people can have the same flight. Flightradar24 tracks it once.
- `date` is the local date of the departure. It is read in the time zone of Home Assistant.
- A cleared flight stays in the storage as cleared. It does not come back by itself. If you add it again with `add_flight`, it is followed again.
- Without a date, `add_flight` and `set_current_flight` need the flight to be in Flightradar24. They add it for a moment to find it.

## Entities

In Flight has one calendar for all people:

| Entity | State | Attributes |
| --- | --- | --- |
| `calendar.in_flight` | `on` while a flight is under way, else `off` | `message`, `all_day`, `start_time`, `end_time`, `location`, `description` of the flight that is under way, or else of the next flight |

Each person has a device with these entities. The names below are for a person called Anna.

| Entity | State | Attributes |
| --- | --- | --- |
| `device_tracker.anna_current_flight` | The position of the plane, only from leaving the gate until about 30 minutes after landing. Unknown at other times, so `person` uses the phone. | `flight`, `from`, `to`, `altitude`, `ground_speed` |
| `sensor.anna_current_flight_flight_number` | The flight number | |
| `sensor.anna_current_flight_status` | `scheduled`, `left_gate`, `in_air`, `landed`, `arrived` or `cancelled` | |
| `sensor.anna_current_flight_origin` | The IATA code of the departure airport | `name`, `city`, `country`, `country_code`, `latitude`, `longitude`, `time_zone` |
| `sensor.anna_current_flight_destination` | The IATA code of the arrival airport | The same attributes |
| `sensor.anna_current_flight_departure` | The best known departure time: real, then estimated, then scheduled | |
| `sensor.anna_current_flight_arrival` | The best known arrival time | |
| `sensor.anna_current_flight_delay` | The delay in minutes, from the arrival time, or the departure time when there is no arrival time | |
| `sensor.anna_current_flight_progress` | 0 to 100. Based on time while the plane is in the air. | |
| `sensor.anna_current_flight_terminal` | The next terminal the person passes | |
| `sensor.anna_current_flight_gate` | The next gate | |
| `sensor.anna_current_flight_baggage_belt` | The next baggage belt | |

The terminal, the gate and the baggage belt are those of the departure airport before take-off, and those of the arrival airport after take-off.

The tracker has a position while the status is `left_gate` or `in_air`, and for 30 minutes after landing while the plane drives to the gate. Add the tracker to the `device_trackers` of the person in the person settings.

Flightradar24 sometimes sends the text `N/A` for a number. In Flight shows it as unknown.

If Flightradar24 is not available, all entities are unavailable. A line in the log says why.

## Events

In Flight fires one event for each person on the flight. Each event fires once for each flight and person.

| Event | When |
| --- | --- |
| `in_flight_left_gate` | The plane leaves the gate. |
| `in_flight_took_off` | The plane takes off. |
| `in_flight_landed` | The plane lands. |
| `in_flight_arrived_gate` | The plane reaches the gate. |
| `in_flight_delayed` | The arrival estimate is 10 minutes or more later than the schedule, and it moved by 10 minutes or more since the last event. |
| `in_flight_back_on_time` | The delay was 10 minutes or more and it is now less. |

The data of every event:

| Key | Meaning |
| --- | --- |
| `person` | The entity id of the person, for example `person.anna` |
| `person_name` | The name of the person |
| `flight` | The flight number |
| `date` | The date of the departure |
| `origin`, `destination` | The IATA codes |
| `origin_name`, `destination_name` | The airport names |
| `origin_city`, `destination_city` | The cities |
| `scheduled_departure`, `scheduled_arrival` | Times in UTC, or `null` |
| `estimated_arrival` | The best known arrival time in UTC, or `null` |

The two delay events also have `delay` and `previous_delay`, in minutes.

## Examples

### An automation when a person lands

```yaml
automation:
  - alias: Tell the family that Anna landed
    triggers:
      - trigger: event
        event_type: in_flight_landed
        event_data:
          person: person.anna
    actions:
      - action: notify.family
        data:
          title: "{{ trigger.event.data.person_name }} landed"
          message: >-
            Flight {{ trigger.event.data.flight }} landed in
            {{ trigger.event.data.destination_city or trigger.event.data.destination }}.
```

### An automation when a flight starts

```yaml
automation:
  - alias: Tell the family that a flight started
    triggers:
      - trigger: calendar
        event: start
        entity_id: calendar.in_flight
    conditions:
      - condition: template
        value_template: "{{ not trigger.calendar_event.all_day }}"
    actions:
      - action: notify.family
        data:
          message: "{{ trigger.calendar_event.summary }} has left."
```

### A map card

```yaml
type: map
entities:
  - entity: device_tracker.anna_current_flight
    label_mode: name
hours_to_show: 12
```

### A template with the status

```yaml
template:
  - sensor:
      - name: Anna in the air
        state: "{{ is_state('sensor.anna_current_flight_status', 'in_air') }}"
        attributes:
          arrives: "{{ states('sensor.anna_current_flight_arrival') }}"
          delay: "{{ states('sensor.anna_current_flight_delay') }}"
```

### Fetch the bags

```yaml
automation:
  - alias: Anna is at the baggage belt
    triggers:
      - trigger: state
        entity_id: sensor.anna_current_flight_baggage_belt
    conditions:
      - condition: template
        value_template: "{{ trigger.to_state.state not in ['unknown', 'unavailable'] }}"
    actions:
      - action: persistent_notification.create
        data:
          message: "Anna's bags come on belt {{ trigger.to_state.state }}."
```

## Tips

- Add flights in the calendar. It is the easiest way, also from the Home Assistant app.
- Add a flight with a date when you know it. Add it without a date when you only know the number. The calendar needs the date.
- Use `set_current_flight` when a person is already on the way. It works for a flight that has left already.
- A person with a connection can have all flights added. The earliest unfinished flight is the current one.
- If a person is not on the flight after all, call `clear_current_flight`. Other people on the flight keep it.
- If the person entity is renamed, In Flight does not follow the new name. Remove the person in the options and add it again.

Known limits:

- In Flight can only see flights that Flightradar24 knows.
- The calendar needs a day for each flight. For a flight without a date, use the action `add_flight`.
- The text in the event description is English only.
- A cancelled flight is detected only when the Flightradar24 data has a status text with the word "cancel".
- If the entity id of a person changes, its flights stay with the old id.

## Development

The tests need Home Assistant and cannot run on Windows. Use Linux, macOS or WSL.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements_test.txt
ruff check .
ruff format --check .
python scripts/check_translations.py
pytest --cov
```

The texts are in `scripts/gen_translations.py`. It writes `custom_components/in_flight/translations/*.json` for English, Dutch, Brazilian Portuguese and Swedish. The script `scripts/check_translations.py` checks that all files have the same keys and placeholders. CI runs it.

The brand icons are made by `scripts/make_icon.py`.

Each merge into `main` makes a release. The title of the pull request, `type: description`, chooses the version: `feat` is a minor version, `feat!` is a major version, and any other type is a patch.

## Acknowledgements

The tracker, the current flight and the airport sensors are based on ideas and some code of [Flight Watch](https://github.com/lolander/flygbevakning) by lolander (MIT licence). In Flight does not use its home airport model, its calendars or its notifications. The notice of that licence is in the file `NOTICE`.

Flight data comes from the [Flightradar24 integration](https://github.com/AlexandrErohin/home-assistant-flightradar24) for Home Assistant.
