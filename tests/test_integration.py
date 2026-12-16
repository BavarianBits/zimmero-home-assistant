"""Test real Home Assistant flows, polling, registry and recovery."""

from datetime import timedelta
from uuid import uuid4

import pytest
from aiohttp import ClientConnectionError
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.zimmero.api import ENDPOINT, CannotConnect, parse_snapshot
from custom_components.zimmero.const import DOMAIN


async def setup(hass, entry, aioclient_mock, payload):
    aioclient_mock.get(ENDPOINT, json=payload, headers={"ETag": '"v1"'})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert aioclient_mock.call_count == 1
    return entry.runtime_data


async def refresh(hass, coordinator, aioclient_mock, **response):
    aioclient_mock.clear_requests()
    aioclient_mock.get(ENDPOINT, **response)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1


def entities(hass, entry):
    return er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)


async def test_config_flow(
    hass, enable_custom_integrations, aioclient_mock, payload, credentials
):
    flow = hass.config_entries.flow
    context = {"source": config_entries.SOURCE_USER}
    result = await flow.async_init(DOMAIN, context=context)
    assert result["type"] is FlowResultType.FORM
    for status, error in (
        (401, "invalid_auth"),
        (403, "invalid_auth"),
        (503, "cannot_connect"),
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(ENDPOINT, status=status)
        result = await flow.async_configure(result["flow_id"], credentials)
        assert result["errors"] == {"base": error}
    aioclient_mock.clear_requests()
    aioclient_mock.get(ENDPOINT, status=403, json={"code": "access_suspended"})
    result = await flow.async_configure(result["flow_id"], credentials)
    assert result["errors"] == {"base": "access_suspended"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(ENDPOINT, json=payload)
    result = await flow.async_configure(result["flow_id"], credentials)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert result["result"].unique_id == payload["property"]["id"]
    result = await flow.async_init(DOMAIN, context=context, data=credentials)
    assert result["reason"] == "already_configured"
    payload["property"]["id"] = str(uuid4())
    payload["rooms"][0]["id"] = str(uuid4())
    aioclient_mock.clear_requests()
    aioclient_mock.get(ENDPOINT, json=payload)
    result = await flow.async_init(DOMAIN, context=context, data=credentials)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2


async def test_updates(hass, entry, aioclient_mock, payload):
    coordinator = await setup(hass, entry, aioclient_mock, payload)
    assert coordinator.update_interval == timedelta(seconds=60)
    assert len(entities(hass, entry)) == 15
    headers = aioclient_mock.mock_calls[0][3]
    assert headers["X-Zimmero-Client-Key"] == entry.data["client_key"]
    assert headers["Authorization"] == f"Bearer {entry.data['api_key']}"
    states = {
        item.translation_key: hass.states.get(item.entity_id).state
        for item in entities(hass, entry)
    }
    assert states["reserved"] == "on"
    assert states["occupied"] == "off"
    assert states["status"] == "reserved"
    assert states["rooms_to_clean"] == "unknown"
    assert states["next_arrival_at"] == "2026-03-29T13:00:00+00:00"
    await refresh(hass, coordinator, aioclient_mock, status=304)
    assert aioclient_mock.mock_calls[0][3]["If-None-Match"] == '"v1"'
    registry = dr.async_get(hass)
    original = payload["rooms"][0]
    device = next(
        device
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if (DOMAIN, original["id"]) in device.identifiers
    )
    old_ids = {item.entity_id for item in entities(hass, entry)}
    original.update(
        name="East",
        status="occupied",
        occupied=True,
        reserved=False,
        next_arrival_at=None,
    )
    payload["rooms"].append({**original, "id": str(uuid4()), "name": "West"})
    await refresh(hass, coordinator, aioclient_mock, json=payload)
    assert registry.async_get(device.id).name == "Test House East"
    assert old_ids.issubset({item.entity_id for item in entities(hass, entry)})
    assert len(entities(hass, entry)) == 24
    payload["rooms"].pop(0)
    await refresh(hass, coordinator, aioclient_mock, json=payload)
    assert registry.async_get(device.id) is None
    assert len(entities(hass, entry)) == 15
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.NOT_LOADED


async def test_outage_and_recovery(hass, entry, aioclient_mock, payload, caplog):
    coordinator = await setup(hass, entry, aioclient_mock, payload)
    for problem in (
        {"exc": ClientConnectionError()},
        {"exc": TimeoutError()},
        {"status": 429},
        {"status": 503},
        {"json": {"rooms": []}},
    ):
        await refresh(hass, coordinator, aioclient_mock, **problem)
        assert len(entities(hass, entry)) == 15
        assert all(
            hass.states.get(item.entity_id).state == "unavailable"
            for item in entities(hass, entry)
        )
        await refresh(hass, coordinator, aioclient_mock, status=304)
        assert all(
            hass.states.get(item.entity_id).state != "unavailable"
            for item in entities(hass, entry)
        )
    assert entry.data["api_key"] not in caplog.text
    assert entry.data["client_key"] not in caplog.text


async def test_suspended_access_recovers_on_next_poll(
    hass, entry, aioclient_mock, payload
):
    coordinator = await setup(hass, entry, aioclient_mock, payload)
    await refresh(
        hass, coordinator, aioclient_mock, status=403, json={"code": "access_suspended"}
    )
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert all(
        hass.states.get(item.entity_id).state == "unavailable"
        for item in entities(hass, entry)
    )
    aioclient_mock.clear_requests()
    aioclient_mock.get(ENDPOINT, status=304)
    async_fire_time_changed(hass, dt.utcnow() + timedelta(seconds=65))
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1
    assert all(
        hass.states.get(item.entity_id).state != "unavailable"
        for item in entities(hass, entry)
    )


@pytest.mark.parametrize("code", ["revoked", "insufficient_scope"])
async def test_permanent_denial_requires_reauth(
    hass, entry, aioclient_mock, payload, code
):
    coordinator = await setup(hass, entry, aioclient_mock, payload)
    await refresh(hass, coordinator, aioclient_mock, status=403, json={"code": code})
    (flow,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flow["step_id"] == "reauth_confirm"


@pytest.mark.parametrize("mismatch", [True, False])
async def test_reauth(hass, entry, aioclient_mock, payload, credentials, mismatch):
    coordinator = await setup(hass, entry, aioclient_mock, payload)
    await refresh(hass, coordinator, aioclient_mock, status=401)
    flow = hass.config_entries.flow
    (current,) = flow.async_progress_by_handler(DOMAIN)
    assert current["step_id"] == "reauth_confirm"
    if mismatch:
        payload["property"]["id"] = str(uuid4())
    aioclient_mock.clear_requests()
    aioclient_mock.get(ENDPOINT, json=payload)
    result = await flow.async_configure(
        current["flow_id"], {**credentials, "api_key": "replacement"}
    )
    await hass.async_block_till_done()
    if mismatch:
        assert result["reason"] == "unique_id_mismatch"
        assert entry.data == credentials
    else:
        assert result["reason"] == "reauth_successful"
        assert entry.data["api_key"] == "replacement"
        assert entry.state is config_entries.ConfigEntryState.LOADED


def test_invalid_snapshots(payload):
    room = payload["rooms"][0]
    for changes in (
        {"status": "other"},
        {"next_arrival_at": "2026-03-01"},
        {"occupied": True},
        {"next_arrival_at": None},
        {"occupied": "false"},
        {"active": "false"},
    ):
        with pytest.raises(CannotConnect):
            parse_snapshot({**payload, "rooms": [{**room, **changes}]})
    with pytest.raises(CannotConnect):
        parse_snapshot({**payload, "rooms": [room, room]})
    assert (
        "new_field"
        not in parse_snapshot({**payload, "rooms": [{**room, "new_field": 1}]}).rooms[
            room["id"]
        ]
    )


async def test_offline_changes_and_property_mismatch(
    hass, entry, aioclient_mock, payload
):
    """No refresh can transfer a device or delete it on a failed read."""
    await setup(hass, entry, aioclient_mock, payload)
    assert await hass.config_entries.async_unload(entry.entry_id)
    payload["rooms"] = []
    aioclient_mock.clear_requests()
    coordinator = await setup(hass, entry, aioclient_mock, payload)
    assert len(entities(hass, entry)) == 6
    payload["property"]["id"] = str(uuid4())
    await refresh(hass, coordinator, aioclient_mock, json=payload)
    assert not coordinator.last_update_success
    assert len(entities(hass, entry)) == 6
    assert coordinator.data.property_id == entry.unique_id


async def test_initial_failure_retries(hass, entry, aioclient_mock):
    aioclient_mock.get(ENDPOINT, status=503)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_RETRY
    assert not entities(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)


def test_large_snapshot(payload):
    room = payload["rooms"][0]
    payload["rooms"] = [
        {**room, "id": str(uuid4()), "name": str(index)} for index in range(1000)
    ]
    assert len(parse_snapshot(payload).rooms) == 1000
