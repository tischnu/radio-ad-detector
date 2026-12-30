"""Constants for the WDR 1LIVE ad detector."""

DOMAIN = "radio_ad_detector"

CONF_STREAM_URL = "stream_url"
CONF_REF_PLAYER = "ref_player"
CONF_WINDOW_START_MIN = "window_start_minute"
CONF_WINDOW_END_MIN = "window_end_minute"
CONF_POLL_SECONDS = "poll_seconds"
CONF_CONSTANT_TITLE_POLL = "constant_title_poll"
CONF_THRESHOLD = "jingle_threshold"

DEFAULT_STREAM_URL = (
    "https://wdr-1live-live.icecastssl.wdr.de/wdr/1live/live/mp3/128/stream.mp3"
)
DEFAULT_REF_PLAYER = "media_player.move_2_2"
DEFAULT_WINDOW_START_MIN = 49
DEFAULT_WINDOW_END_MIN = 55
DEFAULT_POLL_SECONDS = 5
DEFAULT_CONSTANT_TITLE_POLL = False
DEFAULT_THRESHOLD = 0.60

MARKER_PREFIX = "***"  # origin ICY title during non-music (ads/news/IDs)
