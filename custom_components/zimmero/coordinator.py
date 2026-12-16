"""Shared polling and device lifecycle for one property."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CannotConnect, InvalidAuth, Snapshot, ZimmeroAPI
from .const import CONF_CLIENT_KEY, DOMAIN

type ZimmeroEntry = ConfigEntry[ZimmeroCoordinator]


class ZimmeroCoordinator(DataUpdateCoordinator[Snapshot]):
    """Share one HTTPS request and one set of room identities per config entry."""

    config_entry: ZimmeroEntry

    def __init__(self, hass: HomeAssistant, entry: ZimmeroEntry) -> None:
        super().__init__(
            hass,
            logging.getLogger(__name__),
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=60),
            always_update=False,
        )
        self.api = ZimmeroAPI(
            async_get_clientsession(hass),
            entry.data[CONF_CLIENT_KEY],
            entry.data[CONF_API_KEY],
        )

    async def _async_update_data(self) -> Snapshot:
        try:
            snapshot = await self.api.fetch()
        except InvalidAuth:
            raise ConfigEntryAuthFailed from None
        except CannotConnect:
            raise UpdateFailed("Unable to read Zimmero room states") from None
        if snapshot.property_id != self.config_entry.unique_id:
            raise ConfigEntryAuthFailed
        if snapshot != self.data:
            self._sync_devices(snapshot)
        return snapshot

    def _sync_devices(self, snapshot: Snapshot) -> None:
        """Reconcile a complete list, including rooms removed while HA was offline."""
        registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        for device in dr.async_entries_for_config_entry(registry, entry_id):
            for domain, identifier in device.identifiers:
                if domain != DOMAIN:
                    continue
                if identifier == snapshot.property_id:
                    name = snapshot.name
                elif identifier in snapshot.rooms:
                    name = snapshot.room_name(identifier)
                else:
                    registry.async_update_device(
                        device.id, remove_config_entry_id=entry_id
                    )
                    break
                if name != device.name:
                    registry.async_update_device(device.id, name=name)
