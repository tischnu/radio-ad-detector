"""Entity base: subscribes to the coordinator's listener callback."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .coordinator import OneLiveCoordinator


class _Base(Entity):
    _attr_has_entity_name = True

    def __init__(self, coord: OneLiveCoordinator, entry: ConfigEntry):
        self._coord = coord
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Adblock for Radio Streams",
            entry_type=DeviceEntryType.SERVICE,
            manufacturer="bios-bernhard",
        )

    @property
    def available(self) -> bool:
        return True

    async def async_added_to_hass(self):
        self.async_on_remove(
            self._coord.async_add_listener(self.async_write_ha_state))
        self.async_write_ha_state()
