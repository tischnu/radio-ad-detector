"""Config flow: one entry, sensible defaults from the 2026-12-29 measurements.

All fields use selectors so HA 2026.12+ can serialize the schema for the UI
(a bare cv.entity_id validator breaks the probatio field serializer with
ValueError "unable to serialize schema").
"""
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_CONSTANT_TITLE_POLL,
    DEFAULT_CONSTANT_TITLE_POLL,
    CONF_POLL_SECONDS,
    CONF_REF_PLAYER,
    CONF_STREAM_URL,
    CONF_THRESHOLD,
    CONF_WINDOW_END_MIN,
    CONF_WINDOW_START_MIN,
    DEFAULT_POLL_SECONDS,
    DEFAULT_REF_PLAYER,
    DEFAULT_STREAM_URL,
    DEFAULT_THRESHOLD,
    DEFAULT_WINDOW_END_MIN,
    DEFAULT_WINDOW_START_MIN,
    DOMAIN,
)


def _num_box(**kw) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX, **kw))


FIELDS = {
    CONF_STREAM_URL: (
        DEFAULT_STREAM_URL,
        selector.TextSelector(selector.TextSelectorConfig(multiline=False)),
    ),
    CONF_REF_PLAYER: (
        DEFAULT_REF_PLAYER,
        selector.EntitySelector(
            selector.EntitySelectorConfig(integration="sonos", domain="media_player")),
    ),
    CONF_WINDOW_START_MIN: (DEFAULT_WINDOW_START_MIN, _num_box(min=0, max=59)),
    CONF_WINDOW_END_MIN: (DEFAULT_WINDOW_END_MIN, _num_box(min=0, max=59)),
    CONF_POLL_SECONDS: (DEFAULT_POLL_SECONDS, _num_box(min=2, max=60)),
    CONF_CONSTANT_TITLE_POLL: (
        DEFAULT_CONSTANT_TITLE_POLL, selector.BooleanSelector()),
    CONF_THRESHOLD: (DEFAULT_THRESHOLD, _num_box(min=0.0, max=1.0, step=0.05)),
}


def build_schema(entry=None) -> vol.Schema:
    """Schema with current values as defaults (config or options)."""
    fields = {}
    for key, (default, sel) in FIELDS.items():
        cur = default
        if entry is not None:
            cur = entry.options.get(key, entry.data.get(key, default))
        fields[vol.Required(key, default=cur)] = sel
    return vol.Schema(fields)


class RadioAdDetectorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id("primary")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="WDR 1LIVE Ad Detector",
                                           data=user_input)
        return self.async_show_form(step_id="user", data_schema=build_schema())

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Modern pattern: no config_entry argument to OptionsFlow itself —
        the framework provides self.config_entry."""
        return RadioAdDetectorOptionsFlow()


class RadioAdDetectorOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(step_id="init", data_schema=build_schema(self.config_entry))
