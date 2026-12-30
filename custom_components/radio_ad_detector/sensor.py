"""Sensor: when the last jingle (intro or outro) was heard, with its score."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RadioAdConfigEntry
from .entity import StationEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RadioAdConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([LastJingleSensor(entry.runtime_data, "last_jingle")])


class LastJingleSensor(StationEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        return self.runner.last_jingle_at

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.runner.last_jingle
