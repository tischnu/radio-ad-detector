"""Binary sensor: is an ad break playing on this station right now."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RadioAdConfigEntry
from .entity import StationEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RadioAdConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([AdPlayingSensor(entry.runtime_data, "ad_playing")])


class AdPlayingSensor(StationEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool:
        return self.runner.ad_playing

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        runner = self.runner
        return {
            "media_player": runner.media_player,
            "listening": runner.listening,
            "stream": runner.stream,
            "started": runner.ad_started.isoformat() if runner.ad_playing and runner.ad_started else None,
            "trigger": runner.ad_trigger if runner.ad_playing else None,
            "last_end_reason": runner.ad_end_reason,
        }
