"""Entities: origin title sensor (C)."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OneLiveCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coord: OneLiveCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([OneLiveTitleSensor(coord, entry)])


def _device(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)},
                      name="WDR 1LIVE Ad Detector",
                      entry_type=DeviceEntryType.SERVICE,
                      manufacturer="bios-bernhard")


class _Base(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coord: OneLiveCoordinator, entry: ConfigEntry):
        super().__init__(coord)
        self._coord = coord
        self._attr_device_info = _device(entry)

    @property
    def available(self) -> bool:
        return True


class OneLiveTitleSensor(_Base, SensorEntity):
    _attr_name = "1LIVE origin title"
    _attr_unique_id = "wdr_one_live_title"
    _attr_object_id = "1live_origin_title"
    _attr_icon = "mdi:radio"

    @property
    def native_value(self):
        return self._coord.data.origin_title

    @property
    def extra_state_attributes(self):
        d = self._coord.data
        return {"polled_at": d.origin_polled_at, "gate_active": d.gate_active}
