"""Room states, scheduled dates and property totals."""

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CLEANING_STATES, ROOM_STATES
from .coordinator import ZimmeroEntry
from .entity import ZimmeroEntity, discover_rooms

PARALLEL_UPDATES = 0

ROOM_SENSORS = (
    SensorEntityDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=list(ROOM_STATES),
        icon="mdi:door",
    ),
    SensorEntityDescription(
        key="cleaning_status",
        translation_key="cleaning_status",
        device_class=SensorDeviceClass.ENUM,
        options=list(CLEANING_STATES),
        icon="mdi:broom",
    ),
    SensorEntityDescription(
        key="next_arrival_at",
        translation_key="next_arrival_at",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(
        key="next_departure_at",
        translation_key="next_departure_at",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
)
PROPERTY_SENSORS = tuple(
    SensorEntityDescription(
        key=key,
        translation_key=key,
        icon=icon,
        native_unit_of_measurement=PERCENTAGE if key == "occupancy_percent" else None,
        state_class=SensorStateClass.MEASUREMENT,
    )
    for key, icon in (
        ("occupancy_percent", "mdi:percent"),
        ("occupied_rooms", "mdi:bed"),
        ("vacant_rooms", "mdi:bed-empty"),
        ("expected_arrivals_today", "mdi:login"),
        ("expected_departures_today", "mdi:logout"),
        ("rooms_to_clean", "mdi:broom"),
    )
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ZimmeroEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        ZimmeroSensor(entry.runtime_data, description)
        for description in PROPERTY_SENSORS
    )
    discover_rooms(entry, async_add_entities, ZimmeroSensor, ROOM_SENSORS)


class ZimmeroSensor(ZimmeroEntity, SensorEntity):
    """Report one value from the shared snapshot."""

    @property
    def native_value(self) -> Any:
        return self.values.get(self.entity_description.key)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Publish the schedule atomically with room status, including explicit nulls."""
        if self.entity_description.key != "status" or not self.available:
            return None
        arrival = self.values["next_arrival_at"]
        return {
            "active": self.values.get("active"),
            "blocked": self.values["blocked"],
            "next_arrival_at": arrival.isoformat() if arrival else None,
            "turnover_today": self.values["departure_today"]
            and self.values["arrival_today"],
        }
