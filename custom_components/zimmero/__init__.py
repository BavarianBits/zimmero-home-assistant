"""Zimmero room and property automation."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import ZimmeroCoordinator, ZimmeroEntry

PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR)


async def async_setup_entry(hass: HomeAssistant, entry: ZimmeroEntry) -> bool:
    """Validate the connection before creating devices."""
    coordinator = ZimmeroCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ZimmeroEntry) -> bool:
    """Release both platforms and their coordinator listeners."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
