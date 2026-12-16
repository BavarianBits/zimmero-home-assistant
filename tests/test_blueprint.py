"""Exercise both blueprints through Home Assistant's automation engine."""

import asyncio
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt, yaml
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.zimmero.api import ENDPOINT
from custom_components.zimmero.const import DOMAIN

BLUEPRINTS = Path("blueprints/automation/zimmero")


async def setup_blueprint(hass, name, inputs):
    data = await hass.async_add_executor_job(
        yaml.load_yaml, BLUEPRINTS / f"{name}.yaml"
    )
    blueprint = Blueprint(
        data, schema=AUTOMATION_BLUEPRINT_SCHEMA, expected_domain="automation"
    )
    instance = BlueprintInputs(
        blueprint, {"alias": name, "use_blueprint": {"input": inputs}}
    )
    instance.validate()
    assert await async_setup_component(
        hass, "automation", {"automation": [instance.async_substitute()]}
    )
    await hass.async_block_till_done()


@pytest.fixture
async def check_heating(hass, entry, aioclient_mock, payload, freezer):
    freezer.move_to(dt.utcnow().replace(second=10, microsecond=0))
    room = payload["rooms"][0]
    room.update(
        status="vacant", reserved=False, next_arrival_at=None, arrival_today=False
    )
    aioclient_mock.get(ENDPOINT, json=payload)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    device = next(
        device
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        if (DOMAIN, room["id"]) in device.identifiers
    )
    thermostats = ["climate.first", "climate.second"]
    for entity_id in thermostats:
        hass.states.async_set(
            entity_id, "heat", {"temperature": 18, "min_temp": 6, "max_temp": 30}
        )
    calls = async_mock_service(hass, "climate", "set_temperature")
    await setup_blueprint(
        hass,
        "heating",
        {
            "room": device.id,
            "thermostats": thermostats,
            "comfort": 21,
            "setback": 16,
            "preheat": 90,
        },
    )

    async def check(expected, *, outage=False, **changes):
        calls.clear()
        room.update(**changes)
        aioclient_mock.clear_requests()
        if outage:
            aioclient_mock.get(ENDPOINT, status=503)
        else:
            aioclient_mock.get(ENDPOINT, json=payload)
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        freezer.tick(timedelta(minutes=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert [call.data["temperature"] for call in calls] == expected
        if expected:
            assert len({str(call.data["entity_id"]) for call in calls}) == len(expected)
        return calls

    yield check
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.heating"}, blocking=True
    )


async def test_preheat_and_cancellation(check_heating):
    soon = (dt.utcnow() + timedelta(minutes=80)).isoformat()
    later = (dt.utcnow() + timedelta(hours=3)).isoformat()
    await check_heating([16, 16])
    await check_heating([21, 21], next_arrival_at=soon)
    await check_heating([16, 16], next_arrival_at=later)
    await check_heating([16, 16], next_arrival_at=None)


async def test_check_in_preserves_guest_settings_until_checkout(hass, check_heating):
    later = (dt.utcnow() + timedelta(hours=3)).isoformat()
    await check_heating(
        [16, 16], status="reserved", reserved=True, next_arrival_at=later
    )
    await check_heating(
        [21, 21], status="occupied", occupied=True, reserved=False, next_arrival_at=None
    )
    hass.states.async_set("climate.first", "heat", {"temperature": 23})
    hass.states.async_set("climate.second", "heat", {"temperature": 19})
    await check_heating([])
    for service in ("turn_off", "turn_on"):
        await hass.services.async_call(
            "automation", service, {"entity_id": "automation.heating"}, blocking=True
        )
    await check_heating([])
    await check_heating([], outage=True)
    await check_heating([])
    await check_heating([16, 16], status="vacant", occupied=False)


async def test_same_day_turnover(check_heating):
    later = (dt.utcnow() + timedelta(hours=3)).isoformat()
    await check_heating(
        [21, 21], status="occupied", occupied=True, next_arrival_at=None
    )
    await check_heating(
        [21, 21],
        status="reserved",
        reserved=True,
        occupied=False,
        arrival_today=True,
        departure_today=True,
        next_arrival_at=later,
    )
    await check_heating(
        [16, 16],
        status="vacant",
        reserved=False,
        arrival_today=False,
        next_arrival_at=None,
    )


async def test_blocked_inactive_and_legacy_rooms(check_heating, payload):
    await check_heating([], outage=True)
    await check_heating([], status="blocked", blocked=True)
    await check_heating([16, 16], status="vacant", blocked=False)
    await check_heating([], status="occupied", occupied=True, blocked=True)
    await check_heating([], status="blocked", occupied=False)
    await check_heating([16, 16], status="vacant", blocked=False)
    await check_heating([], status="occupied", occupied=True, active=False)
    await check_heating([], status="inactive", occupied=False)
    payload["rooms"][0].pop("active")
    await check_heating([], status="vacant")


async def test_only_single_target_heating_thermostats(hass, check_heating):
    soon = (dt.utcnow() + timedelta(minutes=80)).isoformat()
    for mode in ("cool", "off", "auto", "heat_cool", "unavailable"):
        hass.states.async_set("climate.first", mode, {"temperature": 23})
        calls = await check_heating([16])
        assert calls[0].data["entity_id"] == ["climate.second"]
    hass.states.async_set(
        "climate.first", "heat", {"target_temp_low": 17, "target_temp_high": 23}
    )
    await check_heating([16])
    hass.states.async_set("climate.first", "heat", {"temperature": 21})
    await check_heating([21], next_arrival_at=soon)


THERMOMETER = "sensor.room_temperature"
EXTERNAL = "number.valve_input"
SOURCE = "select.valve_source"
LIMITS = {"min": 0, "max": 99.9, "unit_of_measurement": "°C"}


@pytest.fixture
async def valve(hass, freezer):
    freezer.move_to(dt.utcnow().replace(minute=0, second=10, microsecond=0))
    entry = MockConfigEntry(domain="mqtt")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mqtt", "test_valve")}
    )
    for entity_id in (EXTERNAL, SOURCE):
        domain, name = entity_id.split(".")
        er.async_get(hass).async_get_or_create(
            domain,
            "mqtt",
            name,
            suggested_object_id=name,
            device_id=device.id,
            config_entry=entry,
        )
    hass.states.async_set(EXTERNAL, "unknown", LIMITS)
    hass.states.async_set(
        SOURCE,
        "local_temperature",
        {"options": ["local_temperature", "remote_temperature"]},
    )
    hass.states.async_set(THERMOMETER, "unknown", {"unit_of_measurement": "°C"})
    numbers = []
    choices = async_mock_service(hass, "select", "select_option")

    async def report_value(call):
        numbers.append(call)
        await asyncio.sleep(0)
        assert not choices
        hass.states.async_set(EXTERNAL, str(call.data["value"]), LIMITS)

    hass.services.async_register("number", "set_value", report_value)
    await setup_blueprint(
        hass,
        "sonoff_trvzb",
        {
            "thermometer": THERMOMETER,
            "external_input": EXTERNAL,
            "sensor_select": SOURCE,
        },
    )
    yield numbers, choices
    await hass.services.async_call(
        "automation",
        "turn_off",
        {"entity_id": "automation.sonoff_trvzb"},
        blocking=True,
    )


@pytest.mark.parametrize("option", ["remote_temperature", "external"])
async def test_external_reading_before_source_selection(hass, valve, option):
    numbers, choices = valve
    hass.states.async_set(SOURCE, "unknown", {"options": [option]})
    hass.states.async_set(THERMOMETER, "70.7", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert [call.data["value"] for call in numbers] == [21.5]
    assert numbers[0].data["entity_id"] == [EXTERNAL]
    assert [call.data["option"] for call in choices] == [option]
    assert choices[0].data["entity_id"] == [SOURCE]


@pytest.mark.freeze_time(real_asyncio=True)
async def test_no_switch_without_matching_valve_reading(hass, valve):
    _, choices = valve
    sent = asyncio.Event()

    async def no_reply(call):
        sent.set()

    hass.services.async_register("number", "set_value", no_reply)
    hass.states.async_set(THERMOMETER, "20", {"unit_of_measurement": "°C"})
    await asyncio.wait_for(sent.wait(), timeout=2)
    hass.states.async_set(EXTERNAL, "22", LIMITS)
    await asyncio.sleep(0)
    hass.states.async_set(THERMOMETER, "unavailable", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert not choices


async def test_temperature_heartbeat_stops_when_stale(hass, freezer, valve):
    numbers, choices = valve
    hass.states.async_set(
        SOURCE, "remote_temperature", {"options": ["remote_temperature"]}
    )
    hass.states.async_set(THERMOMETER, "19.24", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    for minutes in (5, 26):
        freezer.tick(timedelta(minutes=minutes))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert [call.data["value"] for call in numbers] == [19.2, 19.2]
    assert not choices
    hass.states.async_set(THERMOMETER, "19.4", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert numbers[-1].data["value"] == 19.4


async def test_invalid_external_readings_and_mismatched_valve(hass, valve):
    numbers, choices = valve
    for value, unit in (
        ("unavailable", "°C"),
        ("unknown", "°C"),
        ("-1", "°C"),
        ("100", "°C"),
        ("45", "%"),
    ):
        hass.states.async_set(THERMOMETER, value, {"unit_of_measurement": unit})
        await hass.async_block_till_done()
    hass.states.async_set(SOURCE, "unavailable", {"options": ["remote_temperature"]})
    hass.states.async_set(THERMOMETER, "21", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    hass.states.async_set(
        SOURCE, "local_temperature", {"options": ["remote_temperature"]}
    )
    er.async_get(hass).async_update_entity(SOURCE, device_id=None)
    hass.states.async_set(THERMOMETER, "22", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert not numbers
    assert not choices
