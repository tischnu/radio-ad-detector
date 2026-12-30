"""Sensor: live origin ICY title (C feed)."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import OneLiveCoordinator
from .entity_base import _Base


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coord: OneLiveCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([OneLiveTitleSensor(coord, entry)])


class OneLiveTitleSensor(_Base, SensorEntity):
    _attr_name = "1LIVE origin title"
    _attr_unique_id = "radio_adblock_title"
    _attr_object_id = "1live_origin_title"
    _attr_icon = "mdi:radio"

    @property
    def native_value(self):
        return self._coord.data.origin_title

    @property
    def extra_state_attributes(self):
        d = self._coord.data
        return {"polled_at": d.origin_polled_at, "gate_active": d.gate_active}
