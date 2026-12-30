"""Integration tests: config/options flow and the ad state machine (no network, no ffmpeg)."""

import asyncio
from datetime import timedelta
from unittest.mock import patch

import numpy as np
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.radio_ad_detector.const import (
    CONF_AD_SLOTS,
    CONF_CONFIDENCE,
    CONF_MAX_AD_MINUTES,
    CONF_STREAM_URL,
    DOMAIN,
)
from custom_components.radio_ad_detector.engine import Hit, Jingle

URL = "https://example.invalid/stream.mp3"
OPTIONS = {CONF_STREAM_URL: URL, CONF_AD_SLOTS: "0-59", CONF_MAX_AD_MINUTES: 4, CONF_CONFIDENCE: 75}
INTRO = Jingle("t-intro", "intro", "t", np.zeros((1, 24), np.float32))
OUTRO = Jingle("t-outro", "outro", "t", np.zeros((1, 24), np.float32))
AD = "binary_sensor.test_station_ad_playing"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    return


@pytest.fixture
def listen_calls():
    """Replace the ffmpeg loop by an idle task and count how often it starts."""
    calls = []

    async def fake_listen(self):
        calls.append(self)
        await asyncio.Event().wait()

    with patch("custom_components.radio_ad_detector.runner.StationRunner._listen", fake_listen):
        yield calls


async def _setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Test station", options={**OPTIONS, **options})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow_preset(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"preset": "wdr-1live"})
    assert result["step_id"] == "station"
    bad = {"name": "1LIVE", CONF_STREAM_URL: URL, CONF_AD_SLOTS: "49-61", CONF_MAX_AD_MINUTES: 4, CONF_CONFIDENCE: 75}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], bad)
    assert result["errors"] == {CONF_AD_SLOTS: "invalid_slots"}
    with patch("custom_components.radio_ad_detector.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**bad, CONF_AD_SLOTS: "20-23, 49-56"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "1LIVE"
    assert result["options"][CONF_AD_SLOTS] == "20-23, 49-56"


async def test_intro_outro_and_timeout(hass: HomeAssistant, listen_calls) -> None:
    entry = await _setup(hass)
    runner = entry.runtime_data
    assert runner.listening and len(listen_calls) == 1
    assert hass.states.get(AD).state == "off"

    runner._on_hit(Hit(INTRO, 0.95, 0))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "on"
    assert hass.states.get("sensor.test_station_last_jingle").attributes["jingle"] == "t-intro"

    runner._on_hit(Hit(OUTRO, 0.9, 0))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "off"
    assert hass.states.get(AD).attributes["last_end_reason"] == "outro"

    runner._last_hit.clear()
    runner._on_hit(Hit(INTRO, 0.95, 0))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=4, seconds=1))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "off"
    assert hass.states.get(AD).attributes["last_end_reason"] == "timeout"


async def test_gating_and_switch(hass: HomeAssistant, listen_calls) -> None:
    hass.states.async_set("media_player.kitchen", "paused")
    entry = await _setup(hass, media_player="media_player.kitchen")
    runner = entry.runtime_data
    assert not runner.listening

    hass.states.async_set("media_player.kitchen", "playing")
    await hass.async_block_till_done()
    assert runner.listening

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.test_station_detection"}, blocking=True
    )
    runner._on_hit(Hit(INTRO, 0.95, 0))
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.test_station_detection"}, blocking=True
    )
    assert not runner.listening
    assert hass.states.get(AD).state == "off"
    assert hass.states.get(AD).attributes["last_end_reason"] == "disabled"
