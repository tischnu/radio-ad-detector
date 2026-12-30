"""Radio Ad Detector: flags radio ad breaks by hearing the station's jingles."""

from __future__ import annotations

from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN, FINGERPRINT_DIR
from .engine import load_library
from .runner import StationRunner

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.SWITCH]

type RadioAdConfigEntry = ConfigEntry[StationRunner]


async def async_setup_entry(hass: HomeAssistant, entry: RadioAdConfigEntry) -> bool:
    if DOMAIN not in hass.data:
        # One fingerprint library for every station: a jingle is recognised on any stream.
        hass.data[DOMAIN] = await hass.async_add_executor_job(load_library, FINGERPRINT_DIR)
    runner = StationRunner(hass, entry, hass.data[DOMAIN], get_ffmpeg_manager(hass).binary)
    entry.runtime_data = runner
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    runner.async_start()
    entry.async_on_unload(runner.async_stop)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RadioAdConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
