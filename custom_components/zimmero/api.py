"""Read-only client for the Zimmero Automation API."""

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from aiohttp import ClientError, ClientSession

from .const import CLEANING_STATES, ROOM_STATES
from .schema import vol

ENDPOINT = "https://dashboard.zimmero.app/api/v1/automation/state"


class InvalidAuth(Exception):
    """The credentials cannot read this resource."""


class CannotConnect(Exception):
    """No complete and valid snapshot was received."""


class AccessSuspended(CannotConnect):
    """The property is temporarily unavailable with the current credentials."""


@dataclass(frozen=True)
class Snapshot:
    """One validated, complete property snapshot."""

    property_id: str
    name: str
    summary: dict[str, Any]
    rooms: dict[str, dict[str, Any]]

    def room_name(self, room_id: str) -> str:
        """Distinguish rooms sharing a number across properties."""
        return f"{self.name} {self.rooms[room_id]['name']}"


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise vol.Invalid("Missing offset")
    return parsed


_IDENTIFIER = vol.All(str, vol.Coerce(UUID), vol.Coerce(str))
_LABEL = vol.All(str, vol.Length(min=1))
_COUNT = vol.All(int, vol.Range(min=0))
_TIME = vol.Any(None, vol.All(str, _timestamp))
_SCHEMA = vol.Schema(
    {
        "property": {"id": _IDENTIFIER, "name": _LABEL, "timezone": _LABEL},
        "summary": {
            "occupancy_percent": vol.All(
                vol.Any(float, int), vol.Range(min=0, max=100)
            ),
            "occupied_rooms": _COUNT,
            "vacant_rooms": _COUNT,
            "expected_arrivals_today": _COUNT,
            "expected_departures_today": _COUNT,
            "rooms_to_clean": vol.Any(None, _COUNT),
        },
        "rooms": [
            {
                "id": _IDENTIFIER,
                "name": _LABEL,
                "status": vol.In(ROOM_STATES),
                vol.Optional("active"): bool,
                "cleaning_status": vol.In(CLEANING_STATES),
                "occupied": bool,
                "reserved": bool,
                "blocked": bool,
                "arrival_today": bool,
                "departure_today": bool,
                "next_arrival_at": _TIME,
                "next_departure_at": _TIME,
            }
        ],
    },
    required=True,
    extra=vol.REMOVE_EXTRA,
)


def parse_snapshot(payload: Any) -> Snapshot:
    """Reject partial or inconsistent rooms before changing the device registry."""
    try:
        data = _SCHEMA(payload)
    except (vol.Invalid, ValueError, TypeError) as err:
        raise CannotConnect from err
    rooms = {room["id"]: room for room in data["rooms"]}
    if len(rooms) != len(data["rooms"]) or any(
        room["occupied"] != (room["status"] == "occupied")
        or (room["reserved"] and room["next_arrival_at"] is None)
        or (room["status"] == "reserved" and not room["reserved"])
        or (room["status"] == "vacant" and (room["reserved"] or room["blocked"]))
        for room in rooms.values()
    ):
        raise CannotConnect
    info = data["property"]
    return Snapshot(info["id"], info["name"], data["summary"], rooms)


class ZimmeroAPI:
    """Use only the fixed TLS endpoint and keep credentials out of errors."""

    def __init__(self, session: ClientSession, client_key: str, api_key: str) -> None:
        self._session = session
        self._headers = {
            "X-Zimmero-Client-Key": client_key,
            "Authorization": f"Bearer {api_key}",
        }
        self._cached: Snapshot | None = None

    async def fetch(self) -> Snapshot:
        """Reuse only a previously validated response on HTTP 304."""
        try:
            async with (
                asyncio.timeout(15),
                self._session.get(
                    ENDPOINT, headers=self._headers.copy(), allow_redirects=False
                ) as response,
            ):
                if response.status == 401:
                    raise InvalidAuth
                if response.status == 403:
                    problem = json.loads(await response.read() or b"{}")
                    if (
                        isinstance(problem, dict)
                        and problem.get("code") == "access_suspended"
                    ):
                        raise AccessSuspended
                    raise InvalidAuth
                if response.status == 304 and self._cached is not None:
                    return self._cached
                if response.status != 200:
                    raise CannotConnect
                snapshot = parse_snapshot(await response.json())
                self._headers.pop("If-None-Match", None)
                if etag := response.headers.get("ETag"):
                    self._headers["If-None-Match"] = etag
                self._cached = snapshot
                return snapshot
        except (ClientError, TimeoutError, ValueError) as err:
            raise CannotConnect from err
