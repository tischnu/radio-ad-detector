"""Constants and small pure helpers for Radio Ad Detector."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

DOMAIN = "radio_ad_detector"

FINGERPRINT_DIR = Path(__file__).parent / "fingerprints"

CONF_MEDIA_PLAYER = "media_player"
CONF_FALLBACK_URL = "fallback_stream_url"
CONF_AD_SLOTS = "ad_slots"
CONF_MAX_AD_MINUTES = "max_ad_minutes"
CONF_CONFIDENCE = "confidence"
CONF_OUTRO_CONFIDENCE = "outro_confidence"
CONF_END_MINUTES = "end_minutes"

DEFAULT_AD_SLOTS = "46-56"
DEFAULT_MAX_AD_MINUTES = 4.0
DEFAULT_CONFIDENCE = 75
# Outros only end a running break, so a false hit merely ends it early:
# the outro gate sits below the intro gate (2027-01-02 sweep: intro-role
# false peaks reach 0.72, outro-role only 0.62).
DEFAULT_OUTRO_CONFIDENCE = 65
MAX_SLOTS = 3

PLAYING_STATES = ("playing", "buffering")


def parse_slots(text: str) -> list[tuple[int, int]]:
    """Parse "46-56, 20-23" into minute ranges (inclusive, may wrap past :59)."""
    slots = []
    for part in filter(None, (p.strip() for p in text.split(","))):
        start, sep, end = part.partition("-")
        first, last = int(start), int(end if sep else start)
        if not (0 <= first <= 59 and 0 <= last <= 59):
            raise ValueError(part)
        slots.append((first, last))
    if not 1 <= len(slots) <= MAX_SLOTS:
        raise ValueError(text)
    return slots


def parse_minutes(text: str | None) -> set[int]:
    """Parse "0, 30" into minutes of the hour; empty text gives an empty set."""
    minutes = set()
    for part in filter(None, (p.strip() for p in (text or "").split(","))):
        minute = int(part)
        if not 0 <= minute <= 59:
            raise ValueError(part)
        minutes.add(minute)
    return minutes


def minute_in_slots(minute: int, slots: list[tuple[int, int]]) -> bool:
    return any(
        first <= minute <= last if first <= last else (minute >= first or minute <= last)
        for first, last in slots
    )


def stream_url_from_content(content_id: str | None) -> str | None:
    """Playable stream URL inside a player's media_content_id, if there is one.

    Handles plain URLs and wrapped ones such as Sonos'
    ``x-rincon-mp3radio://https://host/stream.mp3?token=...``.
    """
    if not content_id:
        return None
    for scheme in ("https://", "http://"):
        index = content_id.find(scheme)
        if index != -1:
            return content_id[index:]
    if content_id.startswith("x-rincon-mp3radio://"):
        return "http://" + content_id.removeprefix("x-rincon-mp3radio://")
    return None


def public_url(url: str | None) -> str | None:
    """URL without query string (tokens), for attributes and logs."""
    if not url:
        return None
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}{parts.path}"
