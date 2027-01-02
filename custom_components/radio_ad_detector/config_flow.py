"""Config flow: pick the speaker. Options: slots, max length, end minutes, confidence, fallback URL."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_AD_SLOTS,
    CONF_CONFIDENCE,
    CONF_END_MINUTES,
    CONF_FALLBACK_URL,
    CONF_MAX_AD_MINUTES,
    CONF_MEDIA_PLAYER,
    CONF_OUTRO_CONFIDENCE,
    DEFAULT_AD_SLOTS,
    DEFAULT_CONFIDENCE,
    DEFAULT_MAX_AD_MINUTES,
    DEFAULT_OUTRO_CONFIDENCE,
    DOMAIN,
    parse_minutes,
    parse_slots,
)

DEFAULT_OPTIONS = {
    CONF_AD_SLOTS: DEFAULT_AD_SLOTS,
    CONF_MAX_AD_MINUTES: DEFAULT_MAX_AD_MINUTES,
    CONF_CONFIDENCE: DEFAULT_CONFIDENCE,
    CONF_OUTRO_CONFIDENCE: DEFAULT_OUTRO_CONFIDENCE,
}


def _options_schema(values: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_AD_SLOTS, default=values.get(CONF_AD_SLOTS, DEFAULT_AD_SLOTS)): selector.TextSelector(),
            vol.Required(
                CONF_MAX_AD_MINUTES, default=values.get(CONF_MAX_AD_MINUTES, DEFAULT_MAX_AD_MINUTES)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.5, max=30, step=0.5, unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional(
                CONF_END_MINUTES, description={"suggested_value": values.get(CONF_END_MINUTES)}
            ): selector.TextSelector(),
            vol.Required(
                CONF_CONFIDENCE, default=values.get(CONF_CONFIDENCE, DEFAULT_CONFIDENCE)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=50, max=99, step=1, unit_of_measurement="%", mode=selector.NumberSelectorMode.SLIDER
                )
            ),
            vol.Required(
                CONF_OUTRO_CONFIDENCE, default=values.get(CONF_OUTRO_CONFIDENCE, DEFAULT_OUTRO_CONFIDENCE)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=50, max=99, step=1, unit_of_measurement="%", mode=selector.NumberSelectorMode.SLIDER
                )
            ),
            vol.Optional(
                CONF_FALLBACK_URL, description={"suggested_value": values.get(CONF_FALLBACK_URL)}
            ): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.URL)),
        }
    )


class RadioAdDetectorConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 2

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            player = user_input[CONF_MEDIA_PLAYER]
            await self.async_set_unique_id(player)
            self._abort_if_unique_id_configured()
            state = self.hass.states.get(player)
            title = state.name if state else player
            return self.async_create_entry(
                title=title, data={CONF_MEDIA_PLAYER: player}, options=dict(DEFAULT_OPTIONS)
            )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_MEDIA_PLAYER): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="media_player")
                    )
                }
            ),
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
            try:
                parse_slots(user_input[CONF_AD_SLOTS])
            except ValueError:
                errors[CONF_AD_SLOTS] = "invalid_slots"
            try:
                parse_minutes(user_input.get(CONF_END_MINUTES))
            except ValueError:
                errors[CONF_END_MINUTES] = "invalid_end_minutes"
            if not errors:
                return self.async_create_entry(data=user_input)
            values = user_input
        return self.async_show_form(step_id="init", data_schema=_options_schema(values), errors=errors)
