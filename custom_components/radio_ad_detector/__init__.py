"""The WDR 1LIVE ad detector integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.const import Platform

from .const import DOMAIN
from .coordinator import RadioAdCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})
    coord = RadioAdCoordinator(hass, entry)
    await coord.async_start()
    hass.data[DOMAIN][entry.entry_id] = coord
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coord = hass.data[DOMAIN].pop(entry.entry_id, None)
    if coord is not None:
        await coord.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
