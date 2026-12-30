"""Switch: detection on/off. Off stops the stream and ffmpeg completely."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import RadioAdConfigEntry
from .entity import StationEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RadioAdConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([DetectionSwitch(entry.runtime_data, "detection")])


class DetectionSwitch(StationEntity, SwitchEntity, RestoreEntity):
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state == STATE_OFF:
            self.runner.set_enabled(False)

    @property
    def is_on(self) -> bool:
        return self.runner.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.runner.set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.runner.set_enabled(False)
