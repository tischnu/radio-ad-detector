# Radio Ad Detector

![logo](logo.png)

You pay the Rundfunkbeitrag — €18.36 a month, whether you listen or not, whether
you are even home or not. In return, the public broadcasters fund investigative
journalism, radio plays, and hourly ad breaks — some of which advertise the
Rundfunkbeitrag itself.

**Radio Ad Detector** is a Home Assistant integration that skips those breaks on your Sonos. Consider it
the receipt.

Two detectors run side by side (they compete; keep whichever wins):

- **C — `binary_sensor.1live_marker`**: polls the WDR **origin** stream's ICY
  metadata every ~5 s. Real-time `*** ` marker. Note: WDR does not mark every
  ad block (verified 2026-12-29 18:53 block went unmarked), so C alone is not
  sufficient.
- **B — `binary_sensor.1live_jingle`**: taps the same stream's audio through
  ffmpeg (bundled with HA), matches it against the packaged jingle template and
  fires on a match. One template only — the jingle does not rotate (verified by
  cross-matching the 12-29 evening, 12-30 morning and 12-30 13:52 copies).
  Matcher detail that matters: the template's self-peak is exactly ONE
  0.125-s alignment wide, so the matcher tests **every** alignment as its end
  frame arrives (a newest-frame-only rule with the 0.5-s chunk stride missed
  two consecutive live blocks). Threshold 0.55: clean copies score 0.87–1.0,
  a voiced-over copy measured 0.651, music stays ≤0.36.

Also exposed: `sensor.1live_origin_title` (live origin ICY title).

## Title polling (option)

`constant_title_poll` (default **off**): with it off, the origin-title poller
only runs while the gate is active (playing 1LIVE inside the window) and only
writes state on real changes. Turn it on if you want a constant now-playing
entity for other automations. The marker detector additionally requires 2
marker hits out of the last 3 polls — WDR's load-balanced icecast backends
disagree by seconds, and single-poll reads can flap between titles.

## Resource use

Both detectors are gated to **reference player playing 1LIVE inside the
detection window** (default :49–:55). Outside that: no network traffic, no
ffmpeg process, no polling. Inside: one ffmpeg decode (~1 % CPU) + a 5 s ICY
poll (one ~16 kB connection per poll).

## Install (Marketplace, the HACS successor)

Repository: `tischnu/radio-ad-detector`.

1. HA → Settings → Marketplace → ⋮ → Custom repositories → add
   `https://github.com/tischnu/radio-ad-detector`, category *Integration*.
2. Install "Radio Ad Detector", then add the integration under
   Devices & Services. Defaults match the measured kitchen setup.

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
                source: "Hause"
                entity_id: "{{ coordinator }}"
        - conditions:
            - "{{ trigger.platform == 'time_pattern' }}"
            - "{{ is_state(ref,'playing') }}"
            - "{{ (state_attr(ref,'media_content_id') or '') is not search('1live') }}"
          sequence:
            - action: media_player.select_source
              data:
                source: "1LIVE MP3"
                entity_id: "{{ coordinator }}"
```

The restore uses the Sonos favorite "1LIVE MP3" — the same favorite the
kitchen's IKEA remote plays; it re-resolves a fresh relay mirror every time,
so no expiring token is stored anywhere.

## Adding a new jingle variant

The entry jingle does not rotate (cross-checked across four blocks); a second
template is only justified if a capture's jingle scores **below 0.55** against
the shipped one. Workflow (scripts in `debug/`): capture ~8 min covering the
window (`debug/capture_round.sh`), locate the block via the silence-gap
pattern, anchor a 3-s template on the jingle intro — then **cross-match the
candidate against every known jingle copy** in `debug/captures/` (their
`.jingle.json` sidecars carry the positions). A candidate that scores <0.7
against a known copy is NOT the jingle — the 2026-12-30 11:52 block's ad sting
at 11:52:53 scored 0.16 and was briefly shipped as "v3" before being dropped.
Commit the recording with its sidecar so the next analysis starts from data.

## Notes

- Known limit: `mode: single` can postpone a restore by one hour if triggers
  collide in the same tick at :57:30 — self-heals at the next restore.
- The engine was validated offline; the first live install is its first
  in-HA run — watch the first real block together.
