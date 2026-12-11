"""Setting up In Flight and changing its options."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.in_flight.const import CONF_PERSONS, DOMAIN, FR24_DOMAIN

from .common import set_people


async def test_flow_creates_an_entry(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=FR24_DOMAIN).add_to_hass(hass)
    set_people(hass, "anna", "erik")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PERSONS: []})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "no_persons"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PERSONS: ["person.anna"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "In Flight" and result["data"] == {CONF_PERSONS: ["person.anna"]}
    await hass.async_block_till_done()
    assert hass.states.get("device_tracker.anna_current_flight") is not None
    assert hass.states.get("device_tracker.erik_current_flight") is None

    # Only one entry.
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert again["type"] is FlowResultType.ABORT and again["reason"] == "single_instance_allowed"


async def test_flow_aborts_without_flightradar24(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "flightradar24_missing"


async def test_options_change_the_people(hass: HomeAssistant) -> None:
    set_people(hass, "anna", "erik")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_PERSONS: ["person.anna"]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("device_tracker.erik_current_flight") is None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_PERSONS: []})
    assert result["errors"] == {"base": "no_persons"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PERSONS: ["person.erik", "person.anna"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("device_tracker.erik_current_flight") is not None
    assert hass.states.get("device_tracker.anna_current_flight") is not None
    assert entry.runtime_data.persons == ["person.erik", "person.anna"]

    # The next time the options form starts from the people that are followed now.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    default = next(iter(result["data_schema"].schema)).default()
    assert default == ["person.erik", "person.anna"]
