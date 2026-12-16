"""Exercise the actual blueprint through Home Assistant's automation engine."""

from datetime import timedelta
from pathlib import Path

from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt, yaml
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.zimmero.api import ENDPOINT
from custom_components.zimmero.const import DOMAIN

PATH = Path("blueprints/automation/zimmero/heating.yaml")


async def test_heating(hass, entry, aioclient_mock, payload):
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
    data = await hass.async_add_executor_job(yaml.load_yaml, PATH)
    blueprint = Blueprint(
        data, schema=AUTOMATION_BLUEPRINT_SCHEMA, expected_domain="automation"
    )
    instance = BlueprintInputs(
        blueprint,
        {
            "alias": "Heating",
            "use_blueprint": {
                "input": {
                    "room": device.id,
                    "thermostats": thermostats,
                    "comfort": 21,
                    "setback": 16,
                    "preheat": 90,
                }
            },
        },
    )
    instance.validate()
    assert await async_setup_component(
        hass, "automation", {"automation": [instance.async_substitute()]}
    )
    await hass.async_block_till_done()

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
        await hass.services.async_call(
            "automation",
            "trigger",
            {"entity_id": "automation.heating", "skip_condition": False},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert [call.data["temperature"] for call in calls] == expected
        if expected:
            assert len({str(call.data["entity_id"]) for call in calls}) == len(expected)

    soon = (dt.utcnow() + timedelta(minutes=80)).isoformat()
    later = (dt.utcnow() + timedelta(hours=3)).isoformat()
    await check([16, 16])
    await check([21, 21], next_arrival_at=soon)
    await check([16, 16], next_arrival_at=later)
    await check([21, 21], status="occupied", occupied=True, next_arrival_at=None)
    hass.states.async_set(thermostats[0], "heat", {"temperature": 23})
    hass.states.async_set(thermostats[1], "heat", {"temperature": 19})
    await check([])
    async_fire_time_changed(hass, dt.utcnow() + timedelta(seconds=65))
    await hass.async_block_till_done()
    assert not calls
    await check([], outage=True)
    await check([])
    await check(
        [21, 21],
        status="reserved",
        reserved=True,
        occupied=False,
        arrival_today=True,
        departure_today=True,
        next_arrival_at=later,
    )
    await check(
        [16, 16],
        status="vacant",
        reserved=False,
        arrival_today=False,
        next_arrival_at=None,
    )
    await check([], status="blocked", blocked=True)
    await check([16, 16], status="vacant", blocked=False)
    await check([], status="occupied", occupied=True, blocked=True)
    await check([], status="blocked", occupied=False)
    await check([16, 16], status="vacant", blocked=False)
    await check([], status="occupied", occupied=True, active=False)
    await check([], status="inactive", occupied=False)
    room.pop("active")
    await check([], status="vacant")
    for mode in ("cool", "off", "auto", "heat_cool", "unavailable"):
        hass.states.async_set(thermostats[0], mode, {"temperature": 23})
        await check([16], active=True)
        assert calls[0].data["entity_id"] == [thermostats[1]]
    hass.states.async_set(
        thermostats[0], "heat", {"target_temp_low": 17, "target_temp_high": 23}
    )
    await check([16])
    hass.states.async_set(thermostats[0], "heat", {"temperature": 21})
    await check([21], status="vacant", blocked=False, next_arrival_at=soon)
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.heating"}, blocking=True
    )
