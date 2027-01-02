# Jingle extraction playbook (for agents)

Goal: add a station's ad-break **intro** jingle (and **outro**, if the station
has one) to the fingerprint library, verified against real captures. The
user only has to say roughly when ads run and, if no fingerprint exists yet,
roughly where they heard the jingle. You do the rest.

Everything runs from the repo root. Tools need Python with numpy and an
ffmpeg (`ffmpeg` on PATH, or `pip install imageio-ffmpeg`).

## 1. Ask the user

- Station name and a short `family` id (e.g. `wdr-1live`).
- Stream URL to record from. Easiest: the URL in the speaker's
  `media_content_id` attribute while it plays the station (drop a
  `x-rincon-mp3radio://` prefix). Relay URLs with tokens expire, so for
  scheduled recordings prefer the station's own (origin) stream;
  radio-browser.info or the station website list it.
- When ad breaks usually start (minutes past the hour), e.g. "around :52".
- Whether the station plays an outro jingle when the ads end.

## 2. Record ad breaks

Schedule a recording that starts about 2 minutes before the expected break
and runs about 8 minutes. Run it as a background process so it survives
until the time comes, and tell the user when it will be ready:

```powershell
python tools/capture.py <URL> --at 13:50 --minutes 8 --out jingles/<family>/raw/20270102-1350.mp3
```

Get **at least two breaks, ideally three**, from different hours or days:
`align.py` needs two copies, and a third shows that the jingle does not vary.
`jingles/*/raw/` is git-ignored.

## 3. Find the jingle roughly

- **A fingerprint for this station already exists:** let it guess, no user
  needed:
  `python tools/scan.py jingles/<family>/raw/*.mp3 --top 3`.
  A top score ≥ 0.85 is the jingle (the start time is printed).
- **New station:** ask the user to listen to each recording and give the
  approximate time (mm:ss) where the ad jingle plays, and the outro if
  there is one. A guess within ±3 s is enough; do not ask for more
  precision.

## 4. Pin it down to the millisecond

```powershell
python tools/align.py jingles/<family>/raw/A.mp3@1:12 jingles/<family>/raw/B.mp3@15 jingles/<family>/raw/C.mp3@27
```

It aligns the copies by waveform cross-correlation and prints, per capture,
where the identical audio starts and ends, which copy is the cleanest, and a
ready `fingerprint.py` command.

- Expect an identical span of about 1–3 s and similarity > 0.85 per copy.
- "no common audio found": a hint is off by more than the radius (try
  `--radius 10`), or that capture has no (or a different) jingle. Check it with
  the user.
- A jingle heard only once (often the outro at first) cannot be aligned.
  `python tools/align.py file.mp3@2:53 --segments` lists the sound/silence
  segments around the hint; jingles are usually framed by short silences.
  Ask the user to confirm the segment.

## 5. Cut the fingerprint

Use the cleanest copy. The start is 0.1 s after the aligned onset (skips the
crossfade); the length is **2.0 s**:

```powershell
python tools/fingerprint.py jingles/<family>/raw/C.mp3 --start 72.21 --end 74.21 --id <family>-intro --role intro --family <family>
```

- 2.0 s detects about 2 s after the jingle starts, before the ad itself
  begins, with a large margin. Shorter is less specific; longer only delays
  detection.
- **Outro:** use its *first* 2.0 s. Stations cut outros short (1LIVE: a 3.0 s
  outro, aired cut after 2.2 s), so the end is unreliable.
- Avoid stretches with voice-over. If every copy has one, fingerprint the
  part before it.

This writes `custom_components/radio_ad_detector/fingerprints/<id>.json`
(shipped) and `jingles/<family>/<id>.wav` (reference audio, repo only).

## 6. Validate

1. Trim each capture to the interesting part (about 75 s before the intro
   until shortly after the outro or timeout), re-encode it, and store it:
   ```powershell
   ffmpeg -ss <start> -t <seconds> -i jingles/<family>/raw/X.mp3 -ac 1 -b:a 96k jingles/<family>/captures/X.mp3
   ```
   Never join MP3s with the concat demuxer: the timeline gets garbled.
2. Rerun `tools/align.py` on the trimmed captures and write the
   onset/offset per capture to `jingles/<family>/labels.json` (copy the
   format from `jingles/wdr-1live/labels.json`).
3. `python tools/scan.py "jingles/*/captures/*.mp3"` across **all** families:
   - each labelled jingle: HIT with score ≥ 0.85 (the default gates are 0.75
     for intros and 0.65 for outros)
   - best non-hit per jingle and capture: ≤ 0.65
   - the new fingerprints must not hit another family's captures, and
     existing ones must not hit the new captures
4. `pytest tests/test_engine.py -q` must pass. It runs the live matcher over
   every labelled capture.

If a true copy scores low (voice-over, a different mix), add a second
fingerprint with a suffix (`<family>-intro-2`) rather than lowering the
default confidence. See [Multiple jingles per station](#multiple-jingles-per-station).

## 7. Ship

- Add a row to the station table in `README.md` (with the typical ad slots).
- Bump `version` in `manifest.json`.
- Commit the fingerprints, `jingles/<family>/` (wav, trimmed captures,
  `labels.json`). Delete `jingles/<family>/raw/`.
- Keep the reference WAVs committed — they are the in/outro snippets of
  record for future re-cuts and cross-matches. Never gitignore them;
  only `raw/` and `captures/` stay local.

## Multiple jingles per station

A station may have several intros or outros (another mix, a seasonal or
weekend version, a voice-over variant). Add each as its own fingerprint.

- **Naming:** `--id <family>-<role>` for the first, `<family>-<role>-2`,
  `-3`, ... for each further variant of that role. The id is the file name
  (`fingerprints/<id>.json`, `jingles/<family>/<id>.wav`); `fingerprint.py`
  and the loader reject anything else. Never rename a shipped id without
  renaming the file.
- **Layout:** keep `fingerprints/` flat and the reference audio in
  `jingles/<family>/`, one `labels.json` per family. Labels stay per role
  (`intro`/`outro`), not per variant: the test only asks that *some* intro
  hits inside the labelled span.
- **Only add a variant that is really different:** first check that the
  existing fingerprint misses the new copy (`scan.py --top 3` < 0.85). A
  near-duplicate only adds cost.
- **Cross-match every new variant against every existing jingle** before
  shipping, both ways:
  1. `python tools/scan.py "jingles/*/captures/*.mp3"` — the new fingerprint
     may hit only spans labelled with its own role in its own family;
     elsewhere its best non-hit must stay ≤ 0.65.
  2. `python tools/scan.py jingles/<family>/<new-id>.wav` — every *other*
     jingle must stay ≤ 0.65 on the new reference audio, except variants of
     the same role and family (they may hit; they are the same jingle).
     Fingerprints longer than the wav are not listed there; step 1 covers them.
  3. An intro variant must not hit the station's outro and vice versa: a
     wrong role turns the sensor on at the end of the break or off at its
     start.
- **Duplicate hits are fine:** if two variants fire on the same audio, the
  matcher reports only the best-scoring one per role, and the runner
  debounces per role, so the binary sensor, `last_jingle` and the
  confidence sensor see one detection.
- **Any outro ends the ad**, from any family. This keeps the state machine
  role-only and needs nothing per station. The alternative, ending an ad
  only on an outro of the intro's family, was considered and not built: it
  would only help if an outro hit on the wrong station, which the
  cross-match above already rules out, and it ties detection to `family`,
  which is informational only.
- **Cost:** matching is linear in the library size, about 0.006 % of one
  core per jingle (40 jingles: 0.23 %). No index is needed.

## Lessons from 1LIVE

- Rough human estimates were about 2.6 s early. Always align; never trust a
  hand-written offset.
- The lowest-quality copy sets the safety margin; check the minimum true
  score, not the average.
- Intro and outro share sound design but not audio: they score about 0.5
  against each other. That is fine at 0.75 confidence.
- Score peaks are about 0.1 s wide. A matcher that skips alignments misses
  jingles.
