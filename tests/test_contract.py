"""Validate the public contract and integration metadata together."""

import json
import re
import struct
from pathlib import Path

import yaml
from homeassistant.components.automation.config import async_validate_config_item
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate

from custom_components.zimmero.api import ENDPOINT, parse_snapshot
from custom_components.zimmero.binary_sensor import ROOM_FLAGS
from custom_components.zimmero.const import CLEANING_STATES, ROOM_STATES
from custom_components.zimmero.sensor import PROPERTY_SENSORS, ROOM_SENSORS

ROOT = Path("custom_components/zimmero")


def test_contract(payload):
    contract = yaml.safe_load(Path("docs/openapi.yaml").read_text())
    validate(contract)
    (path,) = contract["paths"]
    assert ENDPOINT == contract["servers"][0]["url"] + path
    assert list(contract["paths"][path]) == ["get"]
    schema = {
        "$ref": "#/components/schemas/Snapshot",
        "components": contract["components"],
    }
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(payload)
    response = contract["paths"][path]["get"]["responses"]["200"]
    example = response["content"]["application/json"]["example"]
    validator.validate(example)
    assert parse_snapshot(example).property_id == example["property"]["id"]
    snapshot = parse_snapshot(payload)
    assert snapshot.property_id == payload["property"]["id"]
    fields = contract["components"]["schemas"]["Room"]["properties"]
    assert set(fields) == {
        "id",
        "name",
        "active",
        *(item.key for item in (*ROOM_FLAGS, *ROOM_SENSORS)),
    }
    assert set(fields["status"]["enum"]) == set(ROOM_STATES)
    assert set(fields["cleaning_status"]["enum"]) == set(CLEANING_STATES)
    assert set(snapshot.summary) == {item.key for item in PROPERTY_SENSORS}


def test_translations():
    strings = json.loads((ROOT / "strings.json").read_text())
    for locale in ("en", "de"):
        lang = json.loads((ROOT / f"translations/{locale}.json").read_text())
        if locale == "en":
            assert lang == strings
        for platform, descriptions in (
            ("sensor", (*ROOM_SENSORS, *PROPERTY_SENSORS)),
            ("binary_sensor", ROOM_FLAGS),
        ):
            for item in descriptions:
                value = lang["entity"][platform][item.translation_key]
                assert value["name"]
                if getattr(item, "options", None):
                    assert set(value["state"]) == set(item.options)


async def test_documented_automations(hass):
    examples = re.findall(
        r"```yaml\n(.*?)```", Path("docs/examples.md").read_text(), re.DOTALL
    )
    assert len(examples) == 2
    for example in examples:
        assert await async_validate_config_item(
            hass, "automation", yaml.safe_load(example)
        )


def test_hacs_metadata():
    manifest = json.loads((ROOT / "manifest.json").read_text())
    hacs = json.loads(Path("hacs.json").read_text())
    assert manifest["domain"] == ROOT.name
    assert manifest["name"] == hacs["name"]
    assert manifest["config_flow"] is True
    assert manifest["iot_class"] == "cloud_polling"
    for field in ("version", "documentation", "issue_tracker", "codeowners"):
        assert manifest[field]
    icon = (ROOT / "brand/icon.png").read_bytes()
    assert icon.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack_from(">II", icon, 16) == (256, 256)


def test_room_dashboard_example():
    card = yaml.safe_load(Path("docs/room-card.yaml").read_text())
    assert card["type"] == "entities"
    assert card["show_header_toggle"] is False
    assert [entity.split(".")[0] for entity in card["entities"]] == [
        "sensor",
        "sensor",
        "sensor",
        "climate",
    ]
