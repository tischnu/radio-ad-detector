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

## How it works

- **On:** the intro jingle of an ad break is heard on the stream.
- **Off:** the outro jingle is heard, or the configured maximum ad length runs
  out (default 4 min), whichever comes first.
- **When it listens:** only inside your ad slots (minutes of the hour, e.g.
  `49-56`), only while the detection switch is on, and, if you pick a media
  player, only while that player plays. It keeps listening past the slot
  while an ad runs, to hear the outro. Otherwise there is no ffmpeg process
  and no network traffic.
- **Cost while listening:** one ffmpeg process decoding the stream to 8 kHz
  mono (about 1 % of a small CPU core). The matcher itself uses about 0.03 %
  for two jingles and 0.13 % for twenty, so many stations stay cheap.
- **Jingles are not tied to a station:** every stream is matched against the
  whole fingerprint library, so a changed stream URL or station name does not
  break detection.

## Install

1. Home Assistant 2026.11+ → **Settings** → **Marketplace** → ⋮ →
   **Custom repositories** → add `https://github.com/tischnu/radio-ad-detector`,
   type *Integration*, then install **Radio Ad Detector**.
2. Add a station:
   [![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=radio_ad_detector)
   Pick a station from the list (settings are filled in) or *Other stream*.
   Add the integration once per station.

Everything can be changed later under the integration's **Configure** dialog.
The change applies immediately.

| Option | Meaning |
|---|---|
| Stream URL | The station's audio stream. ffmpeg reads it only while listening. |
| Only listen while this player plays | Optional media player. Leave it empty to listen in every slot. |
| Ad slots | Up to 3 minute ranges per hour where ad breaks *start*, e.g. `49-56` or `20-23, 49-56` (inclusive, may wrap past :59). |
| Maximum ad break length | Fallback off-timer if no outro jingle is heard (default 4 min). |
| Detection confidence | Minimum match score (default 75 %). Real jingles score 90–99 %, other audio stays below about 60 %. |

## Entities (per station)

| Entity | Description |
|---|---|
| `binary_sensor.<station>_ad_playing` | **On while an ad break plays.** Attributes: `listening`, `started`, `trigger` (jingle and score), `last_end_reason` (`outro` / `timeout` / `disabled`). |
| `sensor.<station>_last_jingle` | Time the last jingle (intro or outro) was heard; attributes `jingle`, `role`, `score`. |
| `switch.<station>_detection` | Detection on/off. Off stops ffmpeg and all network use. |

## Blueprint: dim or play something else

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftischnu%2Fradio-ad-detector%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fradio_ad_detector%2Fad_break.yaml)

When the ad sensor turns on while the chosen speaker plays, the blueprint can:

- **lower the volume** by a percentage of the current volume (`0` = off,
  `100` = mute), and/or
- **play other media** (a playlist, favourite or another station). Leave it
  empty to stay on the radio.

When the sensor turns off, it switches back to the radio (by source name if
the player has one, otherwise by the previous media id) and restores the
volume.

## Stations in the library

| Station | Intro | Outro | Preset slots |
|---|---|---|---|
| WDR 1LIVE | ✓ | ✓ | `49-56` |

Fingerprints are in `custom_components/radio_ad_detector/fingerprints/`. They
are feature matrices, not audio. The reference audio, labelled captures and
how to add a station are in [`jingles/`](jingles) and
[docs/jingle-extraction.md](docs/jingle-extraction.md).

## Notes

- The detector usually hears the station's own stream earlier than the speaker
  plays it (speakers buffer), so it reacts before the ad is audible. For the
  same reason, the speaker may still play the last second of an ad after the
  sensor turns off.
- Development: see [AGENTS.md](AGENTS.md).

## License

Code and fingerprints: [Apache-2.0](LICENSE), copyright 2026 tischnu. The audio
excerpts in `jingles/` are third-party broadcast recordings and are not covered
by this license (see [NOTICE](NOTICE)).
