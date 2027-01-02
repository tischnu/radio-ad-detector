# Radio Ad Detector

<img src="custom_components/radio_ad_detector/brand/icon.png" alt="Radio Ad Detector icon" width="96" align="right">

A Home Assistant integration with one job: a sensor that says **whether an ad
break is playing on a radio stream right now**. It listens to the stream and
recognises the station's ad jingle by its audio fingerprint, so it reacts
within about two seconds of the jingle starting, without relying on delayed
stream metadata.

What you do with that (dim the speaker, play a playlist) is an automation. A
ready-made [blueprint](#blueprint-dim-or-play-something-else) is included.

![The HA house character smashing a smart speaker blaring radio advertisements](docs/explainer.jpg)

## Stations in the library

| Station | Intro | Outro | Typical ad slots |
|---|---|---|---|
| WDR 1LIVE | ✓ | ✓ | `46-56` |
| WDR 2 | ✓ | ✓ | `58-59` |

**Add a station:** [docs/jingle-extraction.md](docs/jingle-extraction.md) —
the agent playbook: record a few ad breaks, align the copies, cut the
fingerprint, validate against real captures.

## How it works

- **Setup:** pick the speaker you listen to the radio on. That's it. No
  stream URL and no station: the integration reads the stream the speaker
  plays (for Sonos, from its media content id, including the fresh access
  token) and listens to exactly that.
- **On:** the intro jingle of an ad break is heard.
- **Off:** the outro jingle is heard, the maximum ad length runs out
  (default 4 min), or an optional force-end minute is reached (e.g. `0, 30`
  for news), whichever comes first.
- **When it listens:** only inside your ad slots (minutes of the hour,
  default `46-56`), only while the speaker plays a live radio stream, and only
  while the detection switch is on. Tracks (Spotify, files) are skipped. While
  an ad runs it keeps listening to the same stream, even if an automation
  switched the speaker away, to hear the outro. Otherwise there is no ffmpeg
  process and no network traffic.
- **Cost while listening:** one ffmpeg process decoding the stream to 8 kHz
  mono (about 1 % of a small CPU core). The matcher uses about 0.03 % for two
  jingles and 0.13 % for twenty.
- **Any station in the library:** every stream is matched against all known
  jingles, so switching stations or changed stream URLs just work.

## Tuning

The entities appear on the speaker's device. Tune them under the
integration's **Configure** dialog; changes apply immediately.

| Option | Meaning |
|---|---|
| Ad slots | Up to 3 minute ranges per hour where ad breaks *start*, e.g. `46-56` or `20-23, 46-56` (inclusive, may wrap past :59). Use `0-59` to listen the whole hour. |
| Maximum ad break length | Fallback off-timer if no outro jingle is heard (default 4 min). |
| Force-end minutes | Optional. Minutes of the hour at which a running ad always ends, e.g. `0, 30` when news starts on the hour and half hour. Empty = off. |
| Detection confidence | Minimum match score for the opening jingle (default 75 %). Real jingles score 90–99 %, other audio can reach about 72 %. |
| Outro confidence | Minimum match score for the closing jingle (default 65 %). A false outro only ends a running break early, so this gate sits lower; other audio peaks below 63 %. |
| Fallback stream URL | Optional. Only used when the speaker plays live radio without exposing a URL (some app-provided stations). |

## Entities (on the speaker's device)

| Entity | Description |
|---|---|
| `binary_sensor.<speaker>_ad_playing` | **On while an ad break plays.** Attributes: `media_player`, `listening`, `stream` (without token), `started`, `trigger` (jingle and score), `last_end_reason` (`outro` / `timeout` / `end_minute` / `disabled`). |
| `sensor.<speaker>_last_ad_jingle` | Time the last jingle (intro or outro) was heard; attributes `jingle`, `role`, `score`. |
| `sensor.<speaker>_last_jingle_confidence` | Match confidence (0–1) of the last recognised jingle as a numeric state, so it graphs; attributes `jingle`, `role`, `at`, `threshold` (intro minimum), `outro_threshold` (outro minimum). |
| `switch.<speaker>_ad_detection` | Detection on/off. Off stops ffmpeg and all network use. |

## Blueprint: dim or play something else

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftischnu%2Fradio-ad-detector%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fradio_ad_detector%2Fad_break.yaml)

Pick the ad sensor; its speaker comes with it. If that speaker is grouped,
the whole group is included automatically. While an ad runs, the blueprint
can:

- **lower the volume** by a share of the current volume (`0` = off,
  `100` = mute): every speaker in the group is dimmed and gets its own
  volume back afterwards, and/or
- **play something else** (a playlist, favourite or another station) on the
  speaker and its group. The speaker inside the media picker is only used to
  browse favourites; playback always happens on the ad sensor's speaker.
  Leave it empty to stay on the radio.

When the sensor turns off, it switches back to the radio (by source name if
the player has one, otherwise by the previous media id) and restores the
volume.

**Timing:** *Speaker delay* (0–90 s, default 0) holds both reactions back by
the time your speaker lags behind the stream, so the end of the programme and
the outro are heard before the swap and the restore. If the ad is over before
the delay has passed, nothing happens. *Give up after* restores anyway if the
sensor stays on too long.

**Advanced:** *Control a different speaker instead* replaces the ad sensor's
speaker (it does not add one). Leave it empty in almost all cases.

## Notes

- The detector usually hears the stream slightly earlier than the speaker
  plays it (speakers buffer), so it reacts before the ad is audible. For the
  same reason, the speaker may still play the last second of an ad after the
  sensor turns off. Use the blueprint's speaker delay to compensate.
- Upgrading from 0.3.0: existing entries are migrated automatically; their
  stream URL becomes the fallback URL. For the full experience, delete the
  entry and add your speaker instead.
- Development: see [AGENTS.md](AGENTS.md).

## License

Code and fingerprints: [Apache-2.0](LICENSE), copyright 2026 Tim Schnurpfeil (tischnu). The audio
excerpts in `jingles/` are third-party broadcast recordings and are not covered
by this license (see [NOTICE](NOTICE)).
