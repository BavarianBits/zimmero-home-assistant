"""Exercise the blueprints through Home Assistant's automation engine."""

import asyncio
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers.entity import entity_sources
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


@pytest.fixture
async def areas(hass):
    """Populate Home Assistant's registry as MQTT discovery would."""
    entry = MockConfigEntry(domain="mqtt")
    entry.add_to_hass(hass)
    return AreaDevices(hass, entry)


class AreaDevices:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.devices = dr.async_get(hass)
        self.entities = er.async_get(hass)
        self.create = ar.async_get(hass).async_create

    def device(self, area, name, model):
        device = self.devices.async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={("mqtt", name)},
            model=model,
        )
        self.devices.async_update_device(device.id, area_id=area.id)
        return device.id

    def entity(self, device, entity_id, state, attrs):
        domain, name = entity_id.split(".")
        entity = self.entities.async_get_or_create(
            domain,
            "mqtt",
            name,
            suggested_object_id=name,
            device_id=device,
            config_entry=self.entry,
        )
        entity_sources(self.hass)[entity.entity_id] = {"domain": "mqtt"}
        self.hass.states.async_set(entity.entity_id, state, attrs)
        return entity.entity_id

    def thermostat(self, area, name, mode="heat"):
        device = self.device(area, name, "Heater")
        return self.entity(
            device,
            f"climate.{name}",
            mode,
            {"temperature": 18, "min_temp": 5, "max_temp": 30},
        )

    def thermometer(self, area, name, value, label=None):
        device = self.device(area, name, "Thermometer")
        sensor = self.entity(
            device,
            f"sensor.{name}",
            value,
            {"device_class": "temperature", "unit_of_measurement": "°C"},
        )
        self.entity(
            device,
            f"sensor.{name}_humidity",
            "45",
            {"device_class": "humidity", "unit_of_measurement": "%"},
        )
        if label:
            self.entities.async_update_entity(sensor, labels={label})
        return sensor

    def valve(self, area, name, reading="unknown", source="local_temperature"):
        device = self.device(area, name, "TRVZB")
        self.entity(device, f"climate.{name}", "heat", {"temperature": 18})
        self.entity(
            device,
            f"sensor.{name}_internal",
            "26",
            {"device_class": "temperature", "unit_of_measurement": "°C"},
        )
        num = self.entity(
            device, f"number.{name}_external_temperature_input", reading, LIMITS
        )
        sel = self.entity(
            device,
            f"select.{name}_temperature_sensor_select",
            source,
            {"options": ["local_temperature", "remote_temperature"]},
        )
        return num, sel


async def run_automation(hass, name, service="trigger"):
    await hass.services.async_call(
        "automation", service, {"entity_id": f"automation.{name}"}, blocking=True
    )
    await hass.async_block_till_done()


@pytest.fixture
async def trvs(hass, areas, freezer):
    freezer.move_to(dt.utcnow().replace(minute=1, second=1, microsecond=0))
    writes = {}
    choices = async_mock_service(hass, "select", "select_option")
    failures = set()

    async def write(call):
        entity = call.data["entity_id"][0]
        if entity in failures:
            raise HomeAssistantError("Simulated failure")
        writes[entity] = call.data["value"]
        hass.states.async_set(entity, str(writes[entity]), LIMITS)

    hass.services.async_register("number", "set_value", write)
    yield writes, choices, failures
    await run_automation(hass, "sonoff_trvzb_areas", "turn_off")


@pytest.mark.freeze_time(tick=True)
async def test_areas_trv_selection(hass, areas, trvs):
    writes, choices, failures = trvs
    await setup_blueprint(hass, "sonoff_trvzb_areas", {})
    a = areas.create("ZIMMER 100")
    areas.thermometer(a, "room", 20.5)
    old, bad = areas.valve(a, "failed", reading="20.5")
    failures.add(old)
    n, s = areas.valve(a, "first")
    m, t = areas.valve(a, "second")
    b = areas.create("Zimmer 101")
    areas.thermometer(b, "room_b", 19)
    areas.thermometer(b, "extra_b", 27)
    areas.valve(b, "ambiguous")
    c = areas.create("Lobby")
    areas.thermometer(c, "room_c", 18)
    areas.valve(c, "lobby")
    await run_automation(hass, "sonoff_trvzb_areas")
    assert writes == {n: 20.5, m: 20.5}
    assert {call.data["entity_id"][0] for call in choices} == {s, t}
    assert old not in writes and bad not in {
        call.data["entity_id"][0] for call in choices
    }


@pytest.mark.freeze_time(tick=True)
async def test_areas_trv_lost_labelled_sensor(hass, areas, trvs):
    writes, choices, _ = trvs
    a = areas.create("Suite 3")
    label = lr.async_get(hass).async_create("Raumfühler").label_id
    probe = areas.thermometer(a, "correct", 20, label)
    areas.thermometer(a, "wrong", 31)
    n, s = areas.valve(a, "first")
    await setup_blueprint(
        hass, "sonoff_trvzb_areas", {"prefix": "suite", "source_label": "Raumfühler"}
    )
    await run_automation(hass, "sonoff_trvzb_areas")
    assert writes == {n: 20}
    assert choices[0].data["entity_id"] == [s]
    writes.clear()
    choices.clear()
    hass.states.async_remove(probe)
    await run_automation(hass, "sonoff_trvzb_areas")
    assert not writes and not choices


@pytest.fixture
async def hotel(hass, entry, aioclient_mock, payload, areas, freezer, request):
    freezer.move_to(dt.utcnow().replace(second=5, microsecond=0))
    room = payload["rooms"][0]
    room.update(
        status="vacant", reserved=False, next_arrival_at=None, arrival_today=False
    )
    rooms = [
        {**room, "id": str(uuid4()), "name": f"Room {index}"} for index in range(16)
    ]
    payload["rooms"] = rooms
    aioclient_mock.get(ENDPOINT, json=payload)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    by_id = {
        identifier: device.id
        for device in dr.async_entries_for_config_entry(areas.devices, entry.entry_id)
        for domain, identifier in device.identifiers
        if domain == DOMAIN
    }
    devices = [by_id[item["id"]] for item in rooms]
    calls = async_mock_service(hass, "climate", "set_temperature")

    async def refresh(outage=False):
        calls.clear()
        aioclient_mock.clear_requests()
        if outage:
            aioclient_mock.get(ENDPOINT, status=503)
        else:
            aioclient_mock.get(ENDPOINT, json=payload)
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    inputs = {"comfort": 21, "setback": 16, "preheat": 90}
    inputs.update(getattr(request, "param", {}))
    await setup_blueprint(hass, "heating_areas", inputs)
    yield rooms, devices, calls, refresh
    await run_automation(hass, "heating_areas", "turn_off")


def targets(calls):
    return {call.data["entity_id"][0]: call.data["temperature"] for call in calls}


async def test_areas_heating(hass, areas, hotel):
    rooms, devices, calls, refresh = hotel
    expected = {}
    for i, device in enumerate(devices):
        area = areas.create(f"Zimmer {i}")
        areas.devices.async_update_device(device, area_id=area.id)
        climate = areas.thermostat(area, f"heat_{i}")
        expected[climate] = 16
    areas.thermostat(area, "cooler", "cool")
    expected[areas.thermostat(area, "extra")] = 16
    rooms[0].update(next_arrival_at=(dt.utcnow() + timedelta(minutes=80)).isoformat())
    expected["climate.heat_0"] = 21
    await refresh()
    await run_automation(hass, "heating_areas")
    assert targets(calls) == expected
    for i in [1, 2, 15]:
        rooms[i].update(status="occupied", occupied=True)
    await refresh()
    assert targets(calls) == {
        f"climate.{name}": 21 for name in ["heat_1", "heat_2", "heat_15", "extra"]
    }
    assert len(calls) == 4
    hass.states.async_set("climate.heat_2", "heat", {"temperature": 24})
    await refresh(outage=True)
    await run_automation(hass, "heating_areas")
    assert not calls
    await refresh()
    assert not calls
    await run_automation(hass, "heating_areas")
    assert "climate.heat_2" not in targets(calls)
    rooms[2].update(status="vacant", occupied=False)
    await refresh()
    await run_automation(hass, "heating_areas")
    assert targets(calls)["climate.heat_2"] == 16


@pytest.mark.parametrize(
    "hotel", [{"prefix": "suite", "thermostat_label": "Radiators"}], indirect=True
)
async def test_areas_heating_prefix_and_label(hass, areas, hotel):
    rooms, devices, calls, refresh = hotel
    label = lr.async_get(hass).async_create("Radiators").label_id
    for i, name in enumerate(["Suite 10", "Junior Suite 11", "Zimmer 10"]):
        area = areas.create(name)
        areas.devices.async_update_device(devices[i], area_id=area.id)
        entity = areas.thermostat(area, f"radiator_{i}")
        areas.entities.async_update_entity(entity, labels={label})
        areas.thermostat(area, f"other_{i}")
    rooms[0].update(
        status="reserved",
        reserved=True,
        arrival_today=True,
        departure_today=True,
        next_arrival_at=(dt.utcnow() + timedelta(hours=4)).isoformat(),
    )
    await refresh()
    await run_automation(hass, "heating_areas")
    assert targets(calls) == {"climate.radiator_0": 21}
    for room in rooms[:3]:
        room.update(status="occupied", occupied=True)
    await refresh()
    assert targets(calls) == {"climate.radiator_0": 21}


async def test_areas_heating_skips_ambiguous_and_blocked(hass, areas, hotel):
    rooms, devices, calls, refresh = hotel
    for i, name in enumerate(["Zimmer A", "Zimmer B", "Zimmer C", "Suite 10"]):
        area = areas.create(name)
        areas.devices.async_update_device(devices[i], area_id=area.id)
        areas.thermostat(area, f"heat_{i}")
        if i == 0:
            areas.devices.async_update_device(devices[4], area_id=area.id)
    rooms[1].update(blocked=True, status="occupied", occupied=True)
    rooms[2].update(active=False, status="occupied", occupied=True)
    rooms[3].update(status="occupied", occupied=True)
    rooms[4].update(status="occupied", occupied=True)
    await refresh()
    await run_automation(hass, "heating_areas")
    assert not calls


@pytest.mark.freeze_time(tick=True)
async def test_areas_trv_warning_and_recovery(hass, areas, trvs, freezer):
    """Warn once for a persistent gap and clear the same notification after recovery."""
    problem = areas.create("Zimmer 20")
    transient = areas.create("Zimmer 21")
    for area in (problem, transient):
        areas.valve(area, area.id, reading="21", source="remote_temperature")
    warnings = async_mock_service(hass, "persistent_notification", "create")
    dismissals = async_mock_service(hass, "persistent_notification", "dismiss")
    await setup_blueprint(hass, "sonoff_trvzb_areas", {})
    start = dt.utcnow().replace(minute=5, second=5, microsecond=0)
    freezer.move_to(start)
    async_fire_time_changed(hass)
    for _ in range(10):
        await asyncio.sleep(0)
    assert not warnings
    areas.thermometer(transient, "recovered", 21)
    freezer.tick(timedelta(seconds=65))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(warnings) == 1
    assert "Zimmer 20" in warnings[0].data["message"]
    assert "Zimmer 21" not in warnings[0].data["message"]
    areas.thermometer(problem, "restored", 21)
    freezer.move_to(start + timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert dismissals[-1].data["notification_id"] == warnings[0].data["notification_id"]


@pytest.mark.freeze_time(tick=True)
async def test_areas_trv_requires_fresh_report(hass, areas, trvs):
    """The service can return normally without any feedback from the valve."""
    _, choices, _ = trvs
    a = areas.create("Zimmer 22")
    areas.thermometer(a, "probe", 20)
    areas.valve(a, "silent", reading="20")
    numbers = async_mock_service(hass, "number", "set_value")
    await setup_blueprint(hass, "sonoff_trvzb_areas", {})
    await run_automation(hass, "sonoff_trvzb_areas")
    assert len(numbers) == 1
    assert not choices


@pytest.mark.freeze_time(tick=True)
async def test_areas_trv_heartbeat(hass, areas, trvs, freezer):
    writes, choices, _ = trvs
    a = areas.create("Zimmer 30")
    areas.thermometer(a, "thermometer", 21)
    num, _ = areas.valve(a, "trv", reading="21", source="remote_temperature")
    await setup_blueprint(hass, "sonoff_trvzb_areas", {})
    for minute, second, expected in [(1, 15, {}), (5, 0, {num: 21})]:
        writes.clear()
        freezer.move_to(
            dt.utcnow().replace(minute=minute, second=second, microsecond=0)
        )
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert writes == expected
    assert not choices


@pytest.mark.freeze_time(tick=True)
async def test_areas_trv_stale_probe(hass, areas, trvs, freezer):
    writes, choices, _ = trvs
    a = areas.create("Zimmer 31")
    areas.thermometer(a, "stale", 21)
    areas.valve(a, "unserved")
    freezer.tick(timedelta(minutes=31))
    await setup_blueprint(hass, "sonoff_trvzb_areas", {})
    await run_automation(hass, "sonoff_trvzb_areas")
    assert not writes and not choices
