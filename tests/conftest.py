"""Synthetic public API responses only."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.zimmero.const import DOMAIN


@pytest.fixture
def payload():
    return {
        "property": {
            "id": "00000000-0000-4000-8000-000000000001",
            "name": "Test House",
            "timezone": "Europe/Berlin",
        },
        "summary": {
            "occupancy_percent": 0.0,
            "occupied_rooms": 0,
            "vacant_rooms": 0,
            "expected_arrivals_today": 1,
            "expected_departures_today": 0,
            "rooms_to_clean": None,
        },
        "rooms": [
            {
                "id": "00000000-0000-4000-8000-000000000002",
                "name": "Test 101",
                "status": "reserved",
                "active": True,
                "occupied": False,
                "reserved": True,
                "blocked": False,
                "arrival_today": True,
                "departure_today": False,
                "next_arrival_at": "2026-03-29T15:00:00+02:00",
                "next_departure_at": "2026-03-31T11:00:00+02:00",
                "cleaning_status": "no_plan",
            }
        ],
    }


@pytest.fixture
def credentials():
    return {"client_key": "test-client", "api_key": "test-only"}


@pytest.fixture
def entry(hass, enable_custom_integrations, credentials, payload):
    item = MockConfigEntry(
        domain=DOMAIN,
        unique_id=payload["property"]["id"],
        title="Test House",
        data=credentials,
    )
    item.add_to_hass(hass)
    return item
