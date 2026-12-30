# WDR 1LIVE Ad Detector

Private Home Assistant custom integration. Repo: `tischnu/wdr-one-live-detector`.

Detects the hourly WDR 1LIVE ad block in the kitchen in real time and hands
the decision to a plain Home Assistant automation. Two independent detectors
run side by side (they compete; keep whichever wins):

- **C — `binary_sensor.1live_marker`**: polls the WDR **origin** stream's ICY
  metadata every ~5 s. Real-time `*** ` marker. Note: WDR does not mark every
  ad block (verified 2026-12-29 18:53 block went unmarked), so C alone is not
  sufficient.
- **B — `binary_sensor.1live_jingle`**: taps the same stream's audio through
  ffmpeg (bundled with HA), fingerprints it (band-energy template of the entry
  jingle, 2026-12-29 recording) and fires on a match (threshold 0.60, 60 s
  refractory). Offline validation over a full recorded hour: match score
  0.77–0.94 at the jingle vs ≤0.34 anywhere else, on both the origin and the
  radio.net relay audio.

Also exposed: `sensor.1live_origin_title` (live origin ICY title).

## Title polling (option)

`constant_title_poll` (default **off**): with it off, the origin-title poller
only runs while the gate is active (playing 1LIVE inside the window) and only
writes state on real changes. Turn it on if you want a constant now-playing
entity for other automations. The marker detector additionally requires 2
marker hits out of the last 3 polls — WDR's load-balanced icecast backends
disagree by seconds, and single-poll reads can flap between titles.

## Jingle library

WDR rotates entry jingles: the 2026-12-29 evening variant and the 2026-12-30
morning variant share almost nothing (cross-match 0.45/0.26). The packaged
`jingle_template.json` is therefore a **library** — the matcher fires when any
template clears its threshold (all at 0.60). Adding a variant: capture the
block, run the auto-anchor search (debug/wdr_auto_anchor.py), append a
template entry. `binary_sensor.1live_jingle` exposes which template hit.

## Resource use

Both detectors are gated to **reference player playing 1LIVE inside the
detection window** (default :49–:55). Outside that: no network traffic, no
ffmpeg process, no polling. Inside: one ffmpeg decode (~1 % CPU) + a 5 s ICY
poll (one ~16 kB connection per poll).

## Install (Marketplace, the HACS successor)

1. Repository is on GitHub: `tischnu/wdr-one-live-detector` (private).
2. HA → Settings → Marketplace → ⋮ → Custom repositories → add
   `https://github.com/tischnu/wdr-one-live-detector`, category *Integration*
   (sign in with GitHub for private repos).
3. Install "WDR 1LIVE Ad Detector", then add the integration (Settings →
   Devices & Services). Defaults match the measured kitchen setup.

## The consuming automation

```yaml
- id: wdr1live_ad_detour
  alias: "1LIVE Ad-Block Detour (Küche)"
  mode: single
  triggers:
    - trigger: state
      entity_id: binary_sensor.1live_jingle
      to: "on"
    - trigger: state
      entity_id: binary_sensor.1live_marker
      to: "on"
    - trigger: time_pattern
      minutes: "57"
      seconds: "30"
  actions:
    - variables:
        ref: media_player.move_2_2
        coordinator: "{{ (state_attr(ref,'group_members') or [ref])[0] }}"
    - choose:
        - conditions:
            - "{{ trigger.platform != 'time_pattern' }}"
            - "{{ is_state(ref,'playing') }}"
            - "{{ 49 <= now().minute < 55 }}"
          sequence:
            - action: media_player.select_source
              data:
                source: "The Sound of Iceland"
                entity_id: "{{ coordinator }}"
        - conditions:
            - "{{ trigger.platform == 'time_pattern' }}"
            - "{{ is_state(ref,'playing') }}"
            - "{{ (state_attr(ref,'media_content_id') or '') is search('spotify') }}"
          sequence:
            - action: media_player.select_source
              data:
                source: "1LIVE MP3"
                entity_id: "{{ coordinator }}"
```

The restore uses the Sonos favorite "1LIVE MP3" — the same favorite the
kitchen's IKEA remote plays; it re-resolves a fresh relay mirror every time,
so no expiring token is stored anywhere.

## Competition bookkeeping

Each detector stamps its attributes on fire (`last_on` / `last_match` +
`score`). After a handful of real blocks, compare first-fire times and
hit-rate per block and disable the loser via the automation triggers.

## Notes

- The jingle template ships inside the package (`jingle_template.json`,
  4 s onset from the 2026-12-29 recording). If WDR ever changes the jingle,
  re-record, re-run the offline matcher, replace the JSON.
- The engine was validated offline; the first live install is its first
  in-HA run — watch the first real block together.
