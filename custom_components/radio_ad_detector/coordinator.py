"""Coordinator: gates both detectors to "reference player playing 1LIVE
inside the window" and runs C (ICY title poll) and B (jingle audio tap)
as executor-backed tasks. Outside the gate everything is stopped: zero
network, zero processes."""
import asyncio
import contextlib
import logging
import subprocess
import threading
import time
from collections import deque

from homeassistant.core import HomeAssistant

from .const import (
    CONF_CONSTANT_TITLE_POLL,
    CONF_POLL_SECONDS,
    CONF_REF_PLAYER,
    CONF_STREAM_URL,
    CONF_THRESHOLD,
    CONF_WINDOW_END_MIN,
    CONF_WINDOW_START_MIN,
    MARKER_PREFIX,
)
from .engine import load_templates, match_last_window, read_icy

_LOGGER = logging.getLogger(__name__)

CHUNK_SECONDS = 0.5          # ffmpeg read granularity
TAIL_SECONDS = 6.0           # rolling PCM kept for matching
PULSE_SECONDS = 5.0          # binary_sensor stays on this long after a match
GATE_CHECK_SECONDS = 10.0


class RadioAdData:
    """Shared state the entities render."""

    def __init__(self):
        self.origin_title = None
        self.origin_polled_at = None
        self.marker_on = False
        self.marker_last_on = None
        self.jingle_on = False
        self.jingle_last_match = None
        self.jingle_last_score = None
        self.jingle_last_template = None
        self.gate_active = False


class RadioAdCoordinator:
    def __init__(self, hass: HomeAssistant, entry):
        self.hass = hass
        self.entry = entry
        self.cfg = {**entry.data, **entry.options}
        self.data = RadioAdData()
        self._listeners: set = set()
        self._tasks: list[asyncio.Task] = []
        self._proc: subprocess.Popen | None = None
        self._pcm_lock = threading.Lock()
        self._pcm = bytearray()
        self._template = None
        self._threshold = 0.60
        self._refractory = 60
        self._last_match_monotonic = 0.0
        self._c_running = False
        self._b_running = False
        self._last_coordinator: str | None = None
        self._diag = {"gate_checks": 0, "gate_on": 0, "icy_polls": 0,
                      "icy_none": 0, "icy_err": 0, "tap_started": 0,
                      "tap_alive": False, "pcm_bytes": 0,
                      "match_ticks": 0, "last_score": None}

    # ---------- listener plumbing (entities subscribe on add) ----------

    def async_add_listener(self, update_callback, context=None):
        self._listeners.add(update_callback)

        def remove_listener():
            self._listeners.discard(update_callback)

        return remove_listener

    def _notify(self):
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("listener notify failed")

    # ---------- lifecycle ----------

    async def async_start(self):
        self._templates, self._refractory = await self.hass.async_add_executor_job(
            load_templates
        )
        self._tasks = [
            asyncio.create_task(self._gate_loop(), name="wdr_gate"),
            asyncio.create_task(self._c_loop(), name="wdr_icy"),
            asyncio.create_task(self._b_loop(), name="wdr_jingle"),
        ]

    async def async_stop(self):
        for t in self._tasks:
            t.cancel()
        self._stop_ffmpeg()

    # ---------- gating ----------

    def _gated(self) -> bool:
        minute = time.localtime().tm_min
        if not (self.cfg.get(CONF_WINDOW_START_MIN, 49)
                <= minute < self.cfg.get(CONF_WINDOW_END_MIN, 55)):
            return False
        return self._playing_1live() is not None

    def _playing_1live(self) -> str | None:
        """Entity id of the player carrying 1LIVE audio right now, else None.

        Resolves the group coordinator from the reference player's
        group_members (the SPEC's target). If the reference player itself is
        unavailable (battery Move powered off while the group keeps playing),
        fall back to the last coordinator ever seen for it."""
        ref = self.cfg.get(CONF_REF_PLAYER, "media_player.move_2_2")
        state = self.hass.states.get(ref)
        members = (state.attributes.get("group_members")
                   if state else None) or []
        if members:
            self._last_coordinator = members[0]
        if state is not None and state.state == "playing":
            target = members[0] if members else ref
        elif self._last_coordinator:
            target = self._last_coordinator
        else:
            return None
        tstate = self.hass.states.get(target)
        if tstate is None or tstate.state != "playing":
            return None
        cid = (tstate.attributes.get("media_content_id") or "").lower()
        return target if "1live" in cid else None

    async def _gate_loop(self):
        while True:
            try:
                self._diag["gate_checks"] += 1
                active = self._gated()
                if active != self.data.gate_active:
                    self.data.gate_active = active
                    self._notify()
                    if active:
                        self._diag["gate_on"] += 1
                    _LOGGER.info("1LIVE gate %s", "ON" if active else "OFF")
                self._c_running = active
                if active and self._proc is None:
                    self._start_ffmpeg()
                elif not active and self._proc is not None:
                    self._stop_ffmpeg()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("gate loop error")
            await asyncio.sleep(GATE_CHECK_SECONDS)

    # ---------- C: real-time origin title ----------

    async def _c_loop(self):
        """Origin title poller. With `constant_title_poll` off (default) it
        only polls while the gate is active; writes are deduped (state changes
        only on real title/marker changes) and the marker needs 2 hits out of
        the last 3 polls — WDR's icecast backends disagree by seconds, so a
        single poll can carry a stale title."""
        constant = bool(self.cfg.get(CONF_CONSTANT_TITLE_POLL, False))
        url = self.cfg.get(CONF_STREAM_URL)
        poll = self.cfg.get(CONF_POLL_SECONDS, 5)
        marker_hits: deque = deque(maxlen=3)
        while True:
            if not (self._c_running or constant):
                await asyncio.sleep(1.0)
                continue
            try:
                # attempt counted BEFORE the await: a poll that never returns
                # still shows up in the diagnostics instead of looking dead.
                self._diag["icy_polls"] += 1
                title = await asyncio.wait_for(
                    self.hass.async_add_executor_job(read_icy, url),
                    timeout=20.0,
                )
                if title is None:
                    self._diag["icy_none"] += 1
                if title is not None:
                    marker_hits.append(title.startswith(MARKER_PREFIX))
                    confirmed = sum(marker_hits) >= 2
                    changed = (title != self.data.origin_title
                               or confirmed != self.data.marker_on)
                    self.data.origin_title = title
                    self.data.marker_on = confirmed
                    if changed:
                        self.data.origin_polled_at = time.time()
                        if confirmed and self.data.marker_last_on is None:
                            self.data.marker_last_on = time.time()
                        elif not confirmed:
                            self.data.marker_last_on = None
                        self._notify()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                self._diag["icy_err"] += 1
                _LOGGER.warning("ICY poll failed", exc_info=True)
                await asyncio.sleep(max(poll, 15))  # back off after a failure
                continue
            await asyncio.sleep(poll)

    # ---------- B: jingle audio tap ----------

    def _start_ffmpeg(self):
        url = self.cfg.get(CONF_STREAM_URL)
        self._diag["tap_started"] += 1
        cmd = [
            "ffmpeg", "-nostats", "-loglevel", "error",
            "-i", url, "-ac", "1", "-ar", "8000", "-f", "f32le", "pipe:1",
        ]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        threading.Thread(target=self._pump, daemon=True,
                         name="wdr-ffmpeg-pump").start()

    def _stop_ffmpeg(self):
        if self._proc is not None:
            with contextlib.suppress(Exception):
                self._proc.terminate()
            self._proc = None
            with self._pcm_lock:
                self._pcm.clear()

    def _pump(self):
        chunk = int(CHUNK_SECONDS * 8000) * 4
        while self._proc is not None:
            data = self._proc.stdout.read(chunk)
            if not data:
                break
            with self._pcm_lock:
                self._pcm.extend(data)
                keep = int(TAIL_SECONDS * 8000) * 4
                if len(self._pcm) > keep:
                    del self._pcm[: len(self._pcm) - keep]

    async def _b_loop(self):
        while True:
            if not (self._c_running and self._proc is not None):
                await asyncio.sleep(1.0)
                continue
            if self._proc.poll() is not None:
                _LOGGER.warning("ffmpeg tap died; gate loop will restart it")
                self._proc = None
                continue
            with self._pcm_lock:
                tail = bytes(self._pcm)
            self._diag["tap_alive"] = self._proc is not None and self._proc.poll() is None
            self._diag["pcm_bytes"] = len(self._pcm)
            self._diag["match_ticks"] += 1
            if len(tail) >= int(TAIL_SECONDS * 8000) * 4:
                import numpy as np

                pcm = np.frombuffer(tail, dtype="<f4").astype(np.float32)
                match = await self.hass.async_add_executor_job(
                    match_last_window, pcm, self._templates)
                now = time.monotonic()
                if match is not None:
                    self._diag["last_score"] = match[0]
                    score, idx = match
                    thr = self._templates[idx][1]
                    if score >= thr and now - self._last_match_monotonic > self._refractory:
                        self._last_match_monotonic = now
                        self.data.jingle_on = True
                        self.data.jingle_last_match = time.time()
                        self.data.jingle_last_score = score
                        self.data.jingle_last_template = idx
                        self._notify()
                        _LOGGER.info("1LIVE jingle matched template %d, score %.3f",
                                     idx, score)
                        asyncio.create_task(self._pulse_off())
            await asyncio.sleep(0.25)

    async def _pulse_off(self):
        await asyncio.sleep(PULSE_SECONDS)
        self.data.jingle_on = False
        self._notify()
