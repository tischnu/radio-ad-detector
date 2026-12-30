"""Shared base for the entities. They join the speaker's device when there is one."""

from __future__ import annotations

from homeassistant.helpers.device import async_device_info_to_link_from_entity
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .runner import StationRunner


class StationEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runner: StationRunner, key: str) -> None:
        self.runner = runner
        entry = runner.entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        linked = (
            async_device_info_to_link_from_entity(runner.hass, runner.media_player)
            if runner.media_player
            else None
        )
        self._attr_device_info = linked or DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Radio Ad Detector",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.runner.add_listener(self.async_write_ha_state))
