"""Common identities and discovery for the Zimmero platforms."""

from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ZimmeroCoordinator, ZimmeroEntry


class ZimmeroEntity(CoordinatorEntity[ZimmeroCoordinator]):
    """Use stable API identities, keeping mutable labels out of the unique ID."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ZimmeroCoordinator,
        description: EntityDescription,
        room_id: str | None = None,
    ) -> None:
        super().__init__(coordinator)
        data = coordinator.data
        self.entity_description = description
        self.room_id = room_id
        identifier = room_id or data.property_id
        self._attr_unique_id = (
            f"{data.property_id}_{room_id or 'property'}_{description.key}"
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identifier)},
            name=data.room_name(room_id) if room_id else data.name,
            manufacturer="Zimmero",
            model="Room" if room_id else "Property",
        )

    @property
    def available(self) -> bool:
        return super().available and (
            self.room_id is None or self.room_id in self.coordinator.data.rooms
        )

    @property
    def values(self) -> dict[str, Any]:
        """A removal event may reach the registry after the coordinator listener."""
        data = self.coordinator.data
        return (
            data.summary if self.room_id is None else data.rooms.get(self.room_id, {})
        )


@callback
def discover_rooms(
    entry: ZimmeroEntry,
    add_entities: AddConfigEntryEntitiesCallback,
    entity_type: type[ZimmeroEntity],
    descriptions: tuple[EntityDescription, ...],
) -> None:
    """Discover new rooms without reloading or polling from each entity."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def sync() -> None:
        if not coordinator.last_update_success:
            return
        rooms = coordinator.data.rooms
        added = rooms.keys() - known
        known.intersection_update(rooms)
        if added:
            known.update(added)
            add_entities(
                entity_type(coordinator, description, room_id)
                for room_id in sorted(added)
                for description in descriptions
            )

    sync()
    entry.async_on_unload(coordinator.async_add_listener(sync))
