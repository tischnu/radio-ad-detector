# Agent instructions

Home Assistant custom integration (`radio_ad_detector`, distributed through the
HA Marketplace via `hacs.json`). One config entry per speaker (media player):
it follows the radio stream the speaker plays (URL taken from
`media_content_id`) and exposes a binary sensor "Ad playing", driven by
audio-fingerprint matching of the stations' ad jingles (intro turns on;
outro, timeout or a force-end minute turns off).

## Layout

| Path | What |
|---|---|
| `custom_components/radio_ad_detector/engine.py` | Features, fingerprint format, `StreamMatcher`. **Pure numpy, no HA imports** — shared by the integration, `tools/` and tests. |
| `custom_components/radio_ad_detector/runner.py` | `StationRunner`: follows the speaker's stream, gating (slots, playing live radio, switch), ffmpeg subprocess, ad state machine (intro on; outro, timeout, force-end minute off). |
| `custom_components/radio_ad_detector/fingerprints/*.json` | Shipped jingle fingerprints (one file per jingle, `role` = intro/outro). |
| `custom_components/radio_ad_detector/translations/` | `en.json` (complete) and `de.json`. Custom integrations ship no `strings.json`. |
| `custom_components/radio_ad_detector/brand/` | `icon.png` 256², `icon@2x.png` 512², trimmed, transparent (HA ≥ 2026.3 serves these). |
| `jingles/<family>/` | Reference audio (`<id>.wav`), labelled captures (`captures/*.mp3` + `labels.json`). Not shipped. |
| `tools/` | `capture.py`, `align.py`, `fingerprint.py`, `scan.py` — see [docs/jingle-extraction.md](docs/jingle-extraction.md). |
| `blueprints/automation/radio_ad_detector/ad_break.yaml` | Dim/swap automation blueprint (own version, see below). |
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
  A new optional option read with a default needs no migration; bump
  `ConfigFlow.VERSION` and extend `async_migrate_entry` only when existing
  data must change (renamed, moved or removed keys).
- Blueprint input keys are public API (existing automations store them):
  never rename or remove one; change only names, descriptions and sections.

## Versioning and releases

Two independent versions, both [SemVer](https://semver.org), never skipping
numbers:

| What | Where | Bump |
|---|---|---|
| Integration | `manifest.json` `version`, git tag `vX.Y.Z`, GitHub release | see below |
| Blueprint | `Version X.Y.Z` line in `ad_break.yaml` description | only when the blueprint changes, same rules |

- **Patch** (`0.8.0` → `0.8.1`): fixes, new or rebuilt jingle fingerprints,
  wording, translations, docs shipped with a release.
- **Minor** (`0.8.x` → `0.9.0`): new option, entity, attribute or blueprint
  input; changed behaviour users notice.
- **Major**: `1.0.0` only when the user decides; after that, breaking changes
  (removed options/entities/inputs, required reconfiguration).
- One release = one bump, however many commits it contains. Repo-only changes
  (AGENTS.md, tools, tests, CI) need no release.
- Release: bump `manifest.json`, commit, tag `vX.Y.Z` on that commit, push
  with tags, `gh release create vX.Y.Z --title "vX.Y.Z – <summary>"` with
  MECE bullet notes.

## Keep current with every change

| When you change | Update |
|---|---|
| Fingerprints (add/remove a station or jingle) | README "Stations in the library" table |
| Options, entities or attributes | README "Tuning" / "Entities" tables, `translations/en.json` + `de.json` |
| Blueprint | README "Blueprint" section, blueprint description and `Version` line |
| Tools or the jingle workflow | [docs/jingle-extraction.md](docs/jingle-extraction.md) |
| Layout, invariants, commands, conventions | this file |

## Commit messages

- Subject: imperative, ≤ 72 characters, says what changed
  (`Add force-end minutes option`). Version numbers appear only in the
  release commit (`Release 0.8.0`), which contains just the bump.
- Body (optional): bullets, one per change, mutually exclusive and together
  complete; facts only, no filler or restating the diff. End with
  `Closes #n` where it applies.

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
