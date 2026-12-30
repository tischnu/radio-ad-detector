# Captures and jingle sidecars

Recordings here are 1LIVE captures (origin = `wdr-1live-live.icecastssl.wdr.de`,
relay = the Sonos `rndfnk.com` mirror) **trimmed to the time around the
jingle/ad-block entry** — typically block entry −75 s … +165 s. Full-length
captures stay untracked scratch files; only the jingle windows are committed.

## Naming

`<YYYYMMDD>-<HHMM>-<stream>.mp3` — wall-clock (CET/CEST) of the **first sample
of the file** (for trims: the trim start, not the original capture start).
Derivative extracts get a suffix, e.g. `20261229-1052-jingle-extract.wav`
(16-s stinger cut from the 10:52 minute).

## Sidecar convention

Each recording has a sibling `<name>.jingle.json` holding the best estimate
of where the jingle is in that file:

```json
{
  "recording": "20261230-1347-origin.mp3",
  "stream": "origin",
  "capture_start": "2026-12-30T13:51:30+01:00",
  "duration_s": 180.0,
  "jingle": {
    "detected": true,
    "offset_s": 30.25,          // seconds into the file (alignment START)
    "wall": "13:52:00",         // capture_start + offset
    "score": 0.867,             // best template alignment score
    "template": "jingle-intro (v2, 23 frames = 2.875 s, thr 0.55)",
    "note": "..."
  },
  "silence_gaps_wall": ["13:52:05", "..."],
  "analyzed_at": "...",
  "method": "engine.score_stream full-grid max over 0.125-s alignments"
}
```

- `offset_s` is the alignment START of the best template match (jingle onset
  ± one 0.125-s grid step). Mark `capture_start` with `(estimated)` where the
  file's true wall start is not recorded.
- `detected: false` files are music/news reference material — valuable
  negatives for threshold checks.
- Threshold history lives in git (0.55 → 0.75 → 0.55).
- `debug/write_sidecar.py` generates sidecars automatically from a capture;
  future rounds archive their trim + sidecar in one step.

## Known quirks

- The 2026-12-30 11:47 capture was overwritten before archiving and is lost.
  Its findings live in the release notes: jingle copy at 11:52:29 scored 0.651
  (voiced-over mix), an ad sting at 11:52:53 was briefly anchored as template
  "v3" and dropped after cross-matching (v2 vs the sting: 0.161 — not the
  jingle).
- Never build trims with the mp3 **concat demuxer** — raw mp3 streams have no
  timestamps and the resulting timeline is garbled (measured 2026-12-30:
  jingle score collapsed 0.95 → 0.30). Concat decoded PCM instead
  (`debug/write_sidecar.py` does this).
- The full 10:39–11:02 dual hour of 2026-12-29 exists untracked in
  `/home/tim/wdr-ad-probe-2026-12-29/` and can be re-trimmed if needed.
