"""Sensor: live origin ICY title (C feed)."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import RadioAdCoordinator
from .entity_base import _Base


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coord: RadioAdCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([RadioAdTitleSensor(coord, entry)])


class RadioAdTitleSensor(_Base, SensorEntity):
    _attr_name = "1LIVE origin title"
    _attr_unique_id = "radio_ad_detector_title"
    _attr_object_id = "1live_origin_title"
    _attr_icon = "mdi:radio"

    @property
    def native_value(self):
        return self._coord.data.origin_title

    @property
    def extra_state_attributes(self):
        d = self._coord.data
        diag = self._coord._diag
        return {"polled_at": d.origin_polled_at, "gate_active": d.gate_active,
                "icy_polls": diag["icy_polls"], "icy_none": diag["icy_none"],
                "icy_err": diag["icy_err"]}
