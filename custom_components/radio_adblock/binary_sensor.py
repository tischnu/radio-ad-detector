"""Binary sensors: C (non-music marker on the origin stream) and B (jingle
fingerprint match in the tapped audio). These are the two competitors."""
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import OneLiveCoordinator
from .entity_base import _Base


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coord: OneLiveCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        OneLiveMarkerSensor(coord, entry),
        OneLiveJingleSensor(coord, entry),
    ])


class OneLiveMarkerSensor(_Base, BinarySensorEntity):
    """C detector: on while the origin title carries the non-music marker."""

    _attr_name = "1LIVE non-music marker"
    _attr_unique_id = "radio_adblock_marker"
    _attr_object_id = "1live_marker"

    @property
    def is_on(self):
        return self._coord.data.marker_on

    @property
    def extra_state_attributes(self):
        return {"last_on": self._coord.data.marker_last_on}


class OneLiveJingleSensor(_Base, BinarySensorEntity):
    """B detector: pulses on when the entry jingle is matched in the audio."""

    _attr_name = "1LIVE ad jingle"
    _attr_unique_id = "radio_adblock_jingle"
    _attr_object_id = "1live_jingle"

    @property
    def is_on(self):
        return self._coord.data.jingle_on

    @property
    def extra_state_attributes(self):
        d = self._coord.data
        return {"last_match": d.jingle_last_match, "score": d.jingle_last_score,
                "template": d.jingle_last_template}
