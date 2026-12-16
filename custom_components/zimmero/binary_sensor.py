"""Operational flags. A checked-in stay does not imply physical presence."""

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ZimmeroEntry
from .entity import ZimmeroEntity, discover_rooms

PARALLEL_UPDATES = 0

ROOM_FLAGS = tuple(
    BinarySensorEntityDescription(key=key, translation_key=key, icon=icon)
    for key, icon in (
        ("occupied", "mdi:bed"),
        ("reserved", "mdi:calendar-check"),
        ("arrival_today", "mdi:login"),
        ("departure_today", "mdi:logout"),
        ("blocked", "mdi:door-closed-lock"),
    )
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ZimmeroEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    discover_rooms(entry, async_add_entities, ZimmeroFlag, ROOM_FLAGS)


class ZimmeroFlag(ZimmeroEntity, BinarySensorEntity):
    """Report one room flag."""

    @property
    def is_on(self) -> bool | None:
        return self.values.get(self.entity_description.key)
