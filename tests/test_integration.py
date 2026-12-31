"""Integration tests: config/options flow, speaker following, ad state machine (no network, no ffmpeg)."""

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
    CONF_END_MINUTES,
    CONF_FALLBACK_URL,
    CONF_MAX_AD_MINUTES,
    CONF_MEDIA_PLAYER,
    DOMAIN,
    stream_url_from_content,
)
from custom_components.radio_ad_detector.engine import Hit, Jingle

PLAYER = "media_player.kitchen"
SONOS_ID = "x-rincon-mp3radio://https://relay.example/1live/stream.mp3?token=secret"
OPTIONS = {CONF_AD_SLOTS: "0-59", CONF_MAX_AD_MINUTES: 4, CONF_CONFIDENCE: 75}
INTRO = Jingle("t-intro", "intro", "t", np.zeros((1, 24), np.float32))
OUTRO = Jingle("t-outro", "outro", "t", np.zeros((1, 24), np.float32))
AD = "binary_sensor.kitchen_ad_playing"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    return


@pytest.fixture
def listened():
    """Replace the ffmpeg loop by an idle task and record which URLs it was started with."""
    urls = []

    async def fake_listen(self, url):
        urls.append(url)
        await asyncio.Event().wait()

    with patch("custom_components.radio_ad_detector.runner.StationRunner._listen", fake_listen):
        yield urls


def _play(hass: HomeAssistant, content_id: str, state: str = "playing", **attrs) -> None:
    hass.states.async_set(PLAYER, state, {"friendly_name": "Kitchen", "media_content_id": content_id, **attrs})


async def _setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Kitchen", version=2, data={CONF_MEDIA_PLAYER: PLAYER}, options={**OPTIONS, **options}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def test_stream_url_from_content() -> None:
    assert stream_url_from_content(SONOS_ID) == "https://relay.example/1live/stream.mp3?token=secret"
    assert stream_url_from_content("x-rincon-mp3radio://host/a.mp3") == "http://host/a.mp3"
    assert stream_url_from_content("https://host/a.mp3") == "https://host/a.mp3"
    assert stream_url_from_content("x-sonos-spotify:spotify:track:1") is None
    assert stream_url_from_content(None) is None


async def test_config_flow(hass: HomeAssistant) -> None:
    _play(hass, SONOS_ID, "paused")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.radio_ad_detector.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MEDIA_PLAYER: PLAYER})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Kitchen"
    assert result["options"][CONF_AD_SLOTS] == "46-56"

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MEDIA_PLAYER: PLAYER})
    assert result["type"] is FlowResultType.ABORT


async def test_options_flow_validates_slots(hass: HomeAssistant, listened) -> None:
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**OPTIONS, CONF_AD_SLOTS: "49-61", CONF_END_MINUTES: "0, 60"}
    )
    assert result["errors"] == {CONF_AD_SLOTS: "invalid_slots", CONF_END_MINUTES: "invalid_end_minutes"}


async def test_end_minute_force_ends_ad(hass: HomeAssistant, listened) -> None:
    _play(hass, SONOS_ID)
    entry = await _setup(hass, **{CONF_END_MINUTES: "0, 30"})
    runner = entry.runtime_data
    runner._on_hit(Hit(INTRO, 0.95, 0))
    runner._on_minute(dt_util.now().replace(minute=29, second=0))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "on"
    runner._on_minute(dt_util.now().replace(minute=30, second=0))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "off"
    assert hass.states.get(AD).attributes["last_end_reason"] == "end_minute"


async def test_follows_the_speaker(hass: HomeAssistant, listened) -> None:
    _play(hass, SONOS_ID, "paused")
    entry = await _setup(hass)
    runner = entry.runtime_data
    assert not runner.listening

    _play(hass, SONOS_ID)
    await hass.async_block_till_done()
    assert listened == ["https://relay.example/1live/stream.mp3?token=secret"]
    assert hass.states.get(AD).attributes["stream"] == "https://relay.example/1live/stream.mp3"

    _play(hass, "x-sonos-spotify:spotify:track:1", media_duration=200)
    await hass.async_block_till_done()
    assert not runner.listening

    _play(hass, "https://other.example/live.mp3")
    await hass.async_block_till_done()
    assert listened[-1] == "https://other.example/live.mp3"


async def test_keeps_stream_during_ad_and_ends_on_outro_or_timeout(hass: HomeAssistant, listened) -> None:
    _play(hass, SONOS_ID)
    entry = await _setup(hass)
    runner = entry.runtime_data

    runner._on_hit(Hit(INTRO, 0.95, 0))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "on"
    assert hass.states.get("sensor.kitchen_last_ad_jingle").attributes["jingle"] == "t-intro"
    conf = hass.states.get("sensor.kitchen_last_jingle_confidence")
    assert float(conf.state) == 0.95
    assert conf.attributes["jingle"] == "t-intro"
    assert conf.attributes["role"] == "intro"
    assert conf.attributes["threshold"] == 0.75
    assert conf.attributes["at"] is not None

    # An automation swaps the speaker to a playlist: keep listening for the outro.
    _play(hass, "x-sonos-spotify:spotify:playlist:1", media_duration=200)
    await hass.async_block_till_done()
    assert runner.listening and len(listened) == 1

    runner._on_hit(Hit(OUTRO, 0.9, 0))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "off"
    assert hass.states.get(AD).attributes["last_end_reason"] == "outro"
    assert float(hass.states.get("sensor.kitchen_last_jingle_confidence").state) == 0.9
    assert not runner.listening  # speaker plays the playlist now

    _play(hass, SONOS_ID)
    await hass.async_block_till_done()
    runner._last_hit.clear()
    runner._on_hit(Hit(INTRO, 0.95, 0))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=4, seconds=1))
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "off"
    assert hass.states.get(AD).attributes["last_end_reason"] == "timeout"


async def test_intro_variant_right_after_intro_is_debounced(hass: HomeAssistant, listened) -> None:
    _play(hass, SONOS_ID)
    entry = await _setup(hass)
    runner = entry.runtime_data
    runner._on_hit(Hit(INTRO, 0.95, 0))
    runner._on_hit(Hit(Jingle("t-intro-2", "intro", "t", INTRO.frames), 0.8, 0))
    await hass.async_block_till_done()
    assert runner.last_jingle == runner.ad_trigger == {"jingle": "t-intro", "role": "intro", "score": 0.95}
    runner._on_hit(Hit(OUTRO, 0.9, 0))  # other role: not debounced
    await hass.async_block_till_done()
    assert hass.states.get(AD).state == "off"


async def test_switch_off_stops_everything(hass: HomeAssistant, listened) -> None:
    _play(hass, SONOS_ID)
    entry = await _setup(hass)
    runner = entry.runtime_data
    runner._on_hit(Hit(INTRO, 0.95, 0))
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.kitchen_ad_detection"}, blocking=True
    )
    assert not runner.listening
    assert hass.states.get(AD).state == "off"
    assert hass.states.get(AD).attributes["last_end_reason"] == "disabled"


async def test_migrates_v1_entry(hass: HomeAssistant, listened) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, title="1LIVE", version=1, data={},
        options={**OPTIONS, "stream_url": "https://origin.example/live.mp3", CONF_MEDIA_PLAYER: PLAYER},
    )
    entry.add_to_hass(hass)
    _play(hass, "x-sonosapi-stream:s123")  # live radio without a URL -> fallback
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.version == 2
    assert entry.data == {CONF_MEDIA_PLAYER: PLAYER}
    assert entry.options[CONF_FALLBACK_URL] == "https://origin.example/live.mp3"
    assert listened == ["https://origin.example/live.mp3"]
