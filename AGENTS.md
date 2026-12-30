# Agent instructions

Home Assistant custom integration (`radio_ad_detector`, distributed through the
HA Marketplace via `hacs.json`) that exposes per radio stream a binary sensor
"Ad playing", driven by audio-fingerprint matching of the station's ad
jingles (intro turns on; outro or timeout turns off).

## Layout

| Path | What |
|---|---|
| `custom_components/radio_ad_detector/engine.py` | Features, fingerprint format, `StreamMatcher`. **Pure numpy, no HA imports** — shared by the integration, `tools/` and tests. |
| `custom_components/radio_ad_detector/runner.py` | `StationRunner`: gating (slots, player, switch), ffmpeg subprocess, ad state machine. |
| `custom_components/radio_ad_detector/fingerprints/*.json` | Shipped jingle fingerprints (one file per jingle, `role` = intro/outro). |
| `custom_components/radio_ad_detector/presets.json` | Station presets for the config flow (name, stream URL, ad slots). |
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
- Changing any feature constant in `engine.py` changes `FEATURE_ID`; old
  fingerprints then fail to load. Rebuild all of them with `tools/fingerprint.py`
  from the positions in `jingles/*/labels.json` and the `source` field.
- The matcher must test every alignment (score peaks are ~0.1 s wide); the
  16 ms hop keeps worst-case true scores ≥ 0.90.
- No ffmpeg process and no network traffic when not listening; the detection
  switch off must stop everything.
- Settings live in `entry.options` and are edited in the options flow
  (`OptionsFlowWithReload`), not in `entry.data`.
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
