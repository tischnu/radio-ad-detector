# Agent instructions

Home Assistant custom integration (`radio_ad_detector`, distributed through the
HA Marketplace via `hacs.json`). One config entry per speaker (media player):
it follows the radio stream the speaker plays (URL taken from
`media_content_id`) and exposes a binary sensor "Ad playing", driven by
audio-fingerprint matching of the stations' ad jingles (intro turns on;
outro or timeout turns off).

## Layout

| Path | What |
|---|---|
| `custom_components/radio_ad_detector/engine.py` | Features, fingerprint format, `StreamMatcher`. **Pure numpy, no HA imports** — shared by the integration, `tools/` and tests. |
| `custom_components/radio_ad_detector/runner.py` | `StationRunner`: follows the speaker's stream, gating (slots, playing live radio, switch), ffmpeg subprocess, ad state machine. |
| `custom_components/radio_ad_detector/fingerprints/*.json` | Shipped jingle fingerprints (one file per jingle, `role` = intro/outro). |
| `custom_components/radio_ad_detector/translations/` | `en.json` (complete) and `de.json`. Custom integrations ship no `strings.json`. |
| `custom_components/radio_ad_detector/brand/` | `icon.png` 256², `icon@2x.png` 512², trimmed, transparent (HA ≥ 2026.3 serves these). |
| `jingles/<family>/` | Reference audio (`<id>.wav`), labelled captures (`captures/*.mp3` + `labels.json`). Not shipped. |
| `tools/` | `capture.py`, `align.py`, `fingerprint.py`, `scan.py` — see [docs/jingle-extraction.md](docs/jingle-extraction.md). |
| `blueprints/automation/radio_ad_detector/ad_break.yaml` | Dim/swap automation blueprint. |
| `tests/` | `test_engine.py` (matcher vs. labelled captures), `test_integration.py` (flows, state machine). |

## Invariants

- No audio is shipped in the integration, only fingerprints.
- Every stream is matched against the whole library; do not bind jingles to
  stations (names and URLs change). `family` is informational.
- Never store or log stream URLs with their query string: relay URLs carry
  short-lived access tokens. Use `public_url()` for attributes and logs.
- While an ad runs, keep listening to the same stream even if the speaker
  switches away (the blueprint may swap media); otherwise the outro is missed.
- Changing any feature constant in `engine.py` changes `FEATURE_ID`; old
  fingerprints then fail to load. Rebuild all of them with `tools/fingerprint.py`
  from the positions in `jingles/*/labels.json` and the `source` field.
- The matcher must test every alignment (score peaks are ~0.1 s wide); the
  16 ms hop keeps worst-case true scores ≥ 0.90.
- No ffmpeg process and no network traffic when not listening; the detection
  switch off must stop everything.
- `entry.data` holds only the speaker (also the unique id); everything else
  lives in `entry.options`, edited in the options flow (`OptionsFlowWithReload`).
  Bump `ConfigFlow.VERSION` and extend `async_migrate_entry` when the schema changes.
- Bump `version` in `manifest.json` for every release; tag the release with
  the same version.

## Commands

```powershell
pip install -r requirements_test.txt      # pytest-homeassistant-custom-component + imageio-ffmpeg (Python 3.14)
pytest -q                                 # all tests (integration tests need Linux/macOS)
pytest tests/test_engine.py -q            # matcher only; works on Windows (needs numpy, imageio-ffmpeg)
python tools/scan.py jingles/*/captures/*.mp3
```

CI (`.github/workflows/validate.yml`) runs hassfest, the Marketplace
validation (`hacs/action`) and pytest.

## Adding a station or jingle

Follow [docs/jingle-extraction.md](docs/jingle-extraction.md) step by step.

## Jingle library conventions (several intros/outros per station)

- **Id = file name**: `fingerprints/<id>.json`, `jingles/<family>/<id>.wav`,
  `id` = `<family>-<role>` for the first jingle of a role, `<family>-<role>-2`,
  `-3`, ... for further variants (another mix, a seasonal version). The loader
  rejects a file whose `id` differs from its stem; `tools/fingerprint.py`
  rejects other ids; `tests/test_engine.py` checks the shipped files.
- **Flat layout**: all fingerprints in one `fingerprints/` folder (loaded with
  one glob), reference material in `jingles/<family>/`. No subfolders or
  registry: the id prefix already groups a family.
- **One hit per role**: `StreamMatcher.feed` reports only the best-scoring hit
  per role per chunk, and the runner debounces per role (10 s), so variants
  firing together give one detection and one `last_jingle`/confidence value.
- **Any outro ends the ad**, whatever family started it. Cross-match
  discipline keeps outros from firing on other stations' audio; see
  [docs/jingle-extraction.md](docs/jingle-extraction.md#multiple-jingles-per-station).
- **Cost** is linear in the library size and negligible: about 0.006 % of one
  core per jingle (20 jingles: 0.13 %, measured on a laptop). No index needed.
