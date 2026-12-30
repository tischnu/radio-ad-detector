"""Config and options flow: pick a preset station, then adjust everything at any time."""

from __future__ import annotations

import json
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_AD_SLOTS,
    CONF_CONFIDENCE,
    CONF_MAX_AD_MINUTES,
    CONF_MEDIA_PLAYER,
    CONF_PRESET,
    CONF_STREAM_URL,
    DEFAULT_AD_SLOTS,
    DEFAULT_CONFIDENCE,
    DEFAULT_MAX_AD_MINUTES,
    DOMAIN,
    PRESET_CUSTOM,
    PRESETS_FILE,
    parse_slots,
)


def _load_presets() -> dict[str, dict[str, str]]:
    return json.loads(PRESETS_FILE.read_text(encoding="utf-8"))


def _station_schema(values: dict[str, Any], with_name: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_name:
        fields[vol.Required(CONF_NAME, default=values.get(CONF_NAME, ""))] = selector.TextSelector()
    fields.update(
        {
            vol.Required(CONF_STREAM_URL, default=values.get(CONF_STREAM_URL, "")): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
            ),
            vol.Optional(
                CONF_MEDIA_PLAYER, description={"suggested_value": values.get(CONF_MEDIA_PLAYER)}
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="media_player")),
            vol.Required(
                CONF_AD_SLOTS, default=values.get(CONF_AD_SLOTS, DEFAULT_AD_SLOTS)
            ): selector.TextSelector(),
            vol.Required(
                CONF_MAX_AD_MINUTES, default=values.get(CONF_MAX_AD_MINUTES, DEFAULT_MAX_AD_MINUTES)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.5, max=30, step=0.5, unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_CONFIDENCE, default=values.get(CONF_CONFIDENCE, DEFAULT_CONFIDENCE)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=50, max=99, step=1, unit_of_measurement="%", mode=selector.NumberSelectorMode.SLIDER
                )
            ),
        }
    )
    return vol.Schema(fields)


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    try:
        parse_slots(user_input[CONF_AD_SLOTS])
    except ValueError:
        return {CONF_AD_SLOTS: "invalid_slots"}
    return {}


class RadioAdDetectorConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._defaults: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        presets = await self.hass.async_add_executor_job(_load_presets)
        if user_input is not None:
            self._defaults = dict(presets.get(user_input[CONF_PRESET], {}))
            return await self.async_step_station()
        options = [selector.SelectOptionDict(value=key, label=p["name"]) for key, p in presets.items()]
        options.append(selector.SelectOptionDict(value=PRESET_CUSTOM, label="Other stream"))
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PRESET, default=options[0]["value"]): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
                    )
                }
            ),
        )

    async def async_step_station(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                name = user_input.pop(CONF_NAME)
                return self.async_create_entry(title=name, data={}, options=user_input)
            self._defaults = user_input
        return self.async_show_form(
            step_id="station", data_schema=_station_schema(self._defaults, with_name=True), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> RadioAdDetectorOptionsFlow:
        return RadioAdDetectorOptionsFlow()


class RadioAdDetectorOptionsFlow(OptionsFlowWithReload):
    """Changes apply right away: the entry reloads with the new options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        values = dict(self.config_entry.options)
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
            values = user_input
        return self.async_show_form(
            step_id="init", data_schema=_station_schema(values, with_name=False), errors=errors
        )
