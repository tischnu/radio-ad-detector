"""Constants for Radio Ad Detector."""

from pathlib import Path

DOMAIN = "radio_ad_detector"

FINGERPRINT_DIR = Path(__file__).parent / "fingerprints"
PRESETS_FILE = Path(__file__).parent / "presets.json"

CONF_PRESET = "preset"
CONF_STREAM_URL = "stream_url"
CONF_MEDIA_PLAYER = "media_player"
CONF_AD_SLOTS = "ad_slots"
CONF_MAX_AD_MINUTES = "max_ad_minutes"
CONF_CONFIDENCE = "confidence"

PRESET_CUSTOM = "custom"
DEFAULT_AD_SLOTS = "49-56"
DEFAULT_MAX_AD_MINUTES = 4.0
DEFAULT_CONFIDENCE = 75
MAX_SLOTS = 3

PLAYING_STATES = ("playing", "buffering")


def parse_slots(text: str) -> list[tuple[int, int]]:
    """Parse "49-56, 20-23" into minute ranges (inclusive, may wrap past :59)."""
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


def minute_in_slots(minute: int, slots: list[tuple[int, int]]) -> bool:
    return any(
        first <= minute <= last if first <= last else (minute >= first or minute <= last)
        for first, last in slots
    )
