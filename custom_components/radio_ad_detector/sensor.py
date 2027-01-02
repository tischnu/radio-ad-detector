"""Sensors: when the last jingle (intro or outro) was heard, and with what confidence."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RadioAdConfigEntry
from .entity import StationEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RadioAdConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    runner = entry.runtime_data
    async_add_entities([LastJingleSensor(runner, "last_jingle"), JingleConfidenceSensor(runner, "jingle_confidence")])


class LastJingleSensor(StationEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        return self.runner.last_jingle_at

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.runner.last_jingle


class JingleConfidenceSensor(StationEntity, SensorEntity):
    """Match score (0-1) of the last recognised jingle, as a numeric state so it graphs."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        jingle = self.runner.last_jingle
        return jingle.get("score") if jingle else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        jingle = self.runner.last_jingle
        if not jingle:
            return None
        return {
            "jingle": jingle.get("jingle"),
            "role": jingle.get("role"),
            "at": self.runner.last_jingle_at.isoformat() if self.runner.last_jingle_at else None,
            "threshold": round(self.runner.confidence, 3),
            "outro_threshold": round(self.runner.outro_confidence, 3),
        }
