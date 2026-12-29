"""Config flow: one entry, sensible defaults from the 2026-12-29 measurements."""
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
import homeassistant.helpers.config_validation as cv

from .const import (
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

DATA_SCHEMA = vol.Schema({
    vol.Required(CONF_STREAM_URL, default=DEFAULT_STREAM_URL): str,
    vol.Required(CONF_REF_PLAYER, default=DEFAULT_REF_PLAYER): cv.entity_id,
    vol.Required(CONF_WINDOW_START_MIN, default=DEFAULT_WINDOW_START_MIN): vol.All(
        vol.Coerce(int), vol.Range(min=0, max=59)),
    vol.Required(CONF_WINDOW_END_MIN, default=DEFAULT_WINDOW_END_MIN): vol.All(
        vol.Coerce(int), vol.Range(min=0, max=59)),
    vol.Required(CONF_POLL_SECONDS, default=DEFAULT_POLL_SECONDS): vol.All(
        vol.Coerce(int), vol.Range(min=2, max=60)),
    vol.Required(CONF_THRESHOLD, default=DEFAULT_THRESHOLD): vol.All(
        vol.Coerce(float), vol.Range(min=0.0, max=1.0)),
})


class WdrOneLiveFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id("primary")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="WDR 1LIVE Ad Detector",
                                           data=user_input)
        return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return WdrOneLiveOptionsFlow(config_entry)


class WdrOneLiveOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry):
        self.config_entry = config_entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        schema = {}
        for key, default in (
            (CONF_STREAM_URL, DEFAULT_STREAM_URL),
            (CONF_REF_PLAYER, DEFAULT_REF_PLAYER),
            (CONF_WINDOW_START_MIN, DEFAULT_WINDOW_START_MIN),
            (CONF_WINDOW_END_MIN, DEFAULT_WINDOW_END_MIN),
            (CONF_POLL_SECONDS, DEFAULT_POLL_SECONDS),
            (CONF_THRESHOLD, DEFAULT_THRESHOLD),
        ):
            current = self.config_entry.options.get(
                key, self.config_entry.data.get(key, default))
            schema[vol.Required(key, default=current)] = (
                str if key in (CONF_STREAM_URL, CONF_REF_PLAYER) else
                vol.All(vol.Coerce(int), vol.Range(min=0, max=60))
                if key in (CONF_WINDOW_START_MIN, CONF_WINDOW_END_MIN, CONF_POLL_SECONDS)
                else vol.All(vol.Coerce(float), vol.Range(min=0.0, max=1.0)))
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
