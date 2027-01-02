"""Per-speaker runtime: follows what the speaker plays, runs ffmpeg, keeps the ad state."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import numpy as np

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.util import dt as dt_util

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
    PLAYING_STATES,
    minute_in_slots,
    parse_minutes,
    parse_slots,
    public_url,
    stream_url_from_content,
)
from .engine import ROLE_INTRO, ROLE_OUTRO, SAMPLE_RATE, Hit, Jingle, StreamMatcher

_LOGGER = logging.getLogger(__name__)

CHUNK_BYTES = SAMPLE_RATE // 4 * 2  # 0.25 s of s16le mono
RETRY_SECONDS = 10
HIT_DEBOUNCE_SECONDS = 10


class StationRunner:
    """Listens to whatever radio stream the speaker plays, only when it matters."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, jingles: list[Jingle], ffmpeg: str
    ) -> None:
        self.hass = hass
        self.entry = entry
        self._jingles = jingles
        self._ffmpeg = ffmpeg
        options = entry.options
        self.media_player: str | None = entry.data.get(CONF_MEDIA_PLAYER)
        self.fallback_url: str | None = options.get(CONF_FALLBACK_URL) or None
        self.slots = parse_slots(options.get(CONF_AD_SLOTS, DEFAULT_AD_SLOTS))
        self.max_ad_seconds = float(options.get(CONF_MAX_AD_MINUTES, DEFAULT_MAX_AD_MINUTES)) * 60
        self.confidence = float(options.get(CONF_CONFIDENCE, DEFAULT_CONFIDENCE)) / 100
        self.outro_confidence = float(options.get(CONF_OUTRO_CONFIDENCE, DEFAULT_OUTRO_CONFIDENCE)) / 100
        self.end_minutes = parse_minutes(options.get(CONF_END_MINUTES))

        self.enabled = True
        self.ad_playing = False
        self.ad_started: datetime | None = None
        self.ad_trigger: dict[str, Any] | None = None
        self.ad_end_reason: str | None = None
        self.last_jingle: dict[str, Any] | None = None
        self.last_jingle_at: datetime | None = None

        self._url: str | None = None  # stream being listened to
        self._task: asyncio.Task | None = None
        self._timeout_unsub: CALLBACK_TYPE | None = None
        self._unsubs: list[CALLBACK_TYPE] = []
        self._listeners: set[Callable[[], None]] = set()
        self._last_hit: dict[str, float] = {}

    @property
    def listening(self) -> bool:
        return self._task is not None

    @property
    def stream(self) -> str | None:
        return public_url(self._url)

    @callback
    def add_listener(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.add(update)
        return lambda: self._listeners.discard(update)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    @callback
    def async_start(self) -> None:
        self._unsubs.append(async_track_time_change(self.hass, self._on_minute, second=0))
        if self.media_player:
            self._unsubs.append(
                async_track_state_change_event(self.hass, [self.media_player], self._on_change)
            )
        self._evaluate()

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._cancel_timeout()
        self._stop_listening()

    @callback
    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled and self.ad_playing:
            self._end_ad("disabled")
        self._evaluate()
        self._notify()

    # ---- what to listen to ----------------------------------------------------

    @callback
    def _on_change(self, _event: Event | datetime) -> None:
        self._evaluate()

    @callback
    def _on_minute(self, now: datetime) -> None:
        # Fixed programme points (e.g. news at :00 and :30) end any running ad.
        if self.ad_playing and dt_util.as_local(now).minute in self.end_minutes:
            self._end_ad("end_minute")
            self._notify()
        else:
            self._evaluate()

    def _speaker_stream(self) -> str | None:
        """The live stream the speaker plays now, or None (paused, track, no URL)."""
        if not self.media_player:
            return self.fallback_url
        state = self.hass.states.get(self.media_player)
        if state is None or state.state not in PLAYING_STATES:
            return None
        if state.attributes.get("media_duration"):
            return None  # a track with a length (Spotify, files), not live radio
        return stream_url_from_content(state.attributes.get("media_content_id")) or self.fallback_url

    @callback
    def _evaluate(self) -> None:
        if not self.enabled:
            url = None
        elif self.ad_playing and self._task is not None:
            # Keep the stream until the ad ends, even if an automation switched the speaker away.
            url = self._url
        elif minute_in_slots(dt_util.now().minute, self.slots):
            url = self._speaker_stream()
        else:
            url = None
        if url == self._url and (url is None) == (self._task is None):
            return
        self._stop_listening()
        self._url = url
        if url:
            self._task = self.entry.async_create_background_task(
                self.hass, self._listen(url), f"radio_ad_detector {self.entry.title}"
            )
            _LOGGER.debug("%s: listening to %s", self.entry.title, public_url(url))
        else:
            _LOGGER.debug("%s: not listening", self.entry.title)
        self._notify()

    def _stop_listening(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    # ---- audio ---------------------------------------------------------------

    async def _listen(self, url: str) -> None:
        matcher = StreamMatcher(self._jingles, self.confidence, self.outro_confidence)
        while True:
            matcher.reset()
            try:
                proc = await asyncio.create_subprocess_exec(
                    self._ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
                    "-i", url, "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-",
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                )
            except OSError as err:
                _LOGGER.error("%s: cannot start ffmpeg: %s", self.entry.title, err)
                await asyncio.sleep(RETRY_SECONDS * 6)
                continue
            try:
                while True:
                    data = await proc.stdout.readexactly(CHUNK_BYTES)
                    pcm = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
                    for hit in matcher.feed(pcm):
                        self._on_hit(hit)
            except asyncio.IncompleteReadError:
                pass
            finally:
                if proc.returncode is None:
                    proc.kill()
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(proc.wait(), 5)
            _LOGGER.warning(
                "%s: stream %s ended (ffmpeg exit %s), retrying in %s s",
                self.entry.title, public_url(url), proc.returncode, RETRY_SECONDS,
            )
            await asyncio.sleep(RETRY_SECONDS)
            if not self.ad_playing:  # pick up a fresh token or a new station
                url = self._speaker_stream() or url
                self._url = url

    @callback
    def _on_hit(self, hit: Hit) -> None:
        now = time.monotonic()
        role = hit.jingle.role
        # Per role, not per id: a variant (x-intro-2) firing right after x-intro is the same jingle.
        if not self.enabled or now - self._last_hit.get(role, -1e9) < HIT_DEBOUNCE_SECONDS:
            return
        self._last_hit[role] = now
        self.last_jingle = {"jingle": hit.jingle.id, "role": hit.jingle.role, "score": round(hit.score, 3)}
        self.last_jingle_at = dt_util.utcnow()
        _LOGGER.info("%s: %s detected (score %.3f)", self.entry.title, hit.jingle.id, hit.score)
        if hit.jingle.role == ROLE_INTRO and not self.ad_playing:
            self.ad_playing = True
            self.ad_started = self.last_jingle_at
            self.ad_trigger = self.last_jingle
            self.ad_end_reason = None
            self._timeout_unsub = async_call_later(self.hass, self.max_ad_seconds, self._on_timeout)
        elif hit.jingle.role == ROLE_OUTRO and self.ad_playing:
            self._end_ad("outro")
        self._notify()

    # ---- ad state -------------------------------------------------------------

    @callback
    def _on_timeout(self, _now: datetime) -> None:
        self._timeout_unsub = None
        self._end_ad("timeout")
        self._notify()

    @callback
    def _end_ad(self, reason: str) -> None:
        self.ad_playing = False
        self.ad_end_reason = reason
        self._cancel_timeout()
        self._evaluate()

    def _cancel_timeout(self) -> None:
        if self._timeout_unsub is not None:
            self._timeout_unsub()
            self._timeout_unsub = None
