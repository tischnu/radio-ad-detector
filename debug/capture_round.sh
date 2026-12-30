#!/usr/bin/env bash
# Hourly debug round for the 1LIVE ad detector: capture origin (+relay when
# resolvable) over the ad window, archive into debug/captures/ with a
# capture-meta sidecar, then run the offline analyzer against it.
#
# Usage: capture_round.sh [HHMMSS]   (default 134731)
set -u
REPO=/home/tim/radio-ad-detector
TARGET="${1:-134731}"
cd "$REPO/debug"

while [ "$(date +%H%M%S)" -lt "$TARGET" ]; do sleep 5; done

STAMP=$(date '+%Y%m%d-%H%M')
TS=$(date '+%Y-%m-%d %H:%M:%S %Z')

# relay URL from the kitchen group coordinator (needs HASS_URL+HASS_TOKEN)
RELAY_URL=""
CID=$(python3 - <<'EOF'
import json, urllib.request
try:
    vals = {}
    for p in ("/etc/hermes/.env", "/home/tim/.hermes/.env"):
        for line in open(p):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                vals.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    req = urllib.request.Request(
        vals["HASS_URL"] + "/api/states/media_player.era_300")
    req.add_header("Authorization", "Bearer " + vals["HASS_TOKEN"])
    with urllib.request.urlopen(req, timeout=10) as r:
        st = json.load(r)
    print((st.get("attributes", {}) or {}).get("media_content_id") or "")
except Exception:
    print("")
EOF
)
case "$CID" in
  http*) RELAY_URL="$CID" ;;
  x-rincon-mp3radio://http*) RELAY_URL="${CID#x-rincon-mp3radio://}" ;;
esac

ORIGIN="https://wdr-1live-live.icecastssl.wdr.de/wdr/1live/live/mp3/128/stream.mp3"
CAP_DIR="$REPO/debug/captures"
RAW_DIR="$REPO/debug"
mkdir -p "$CAP_DIR"

{
  echo "recording: ${STAMP}-origin.mp3"
  echo "capture start: $TS"
  echo "start_hms: $(date '+%H:%M:%S')"
  echo "relay url: ${RELAY_URL:-none}"
} > "$CAP_DIR/${STAMP}-capture-meta.txt"

# raw captures stay untracked scratch (debug/); only trims land in captures/
ffmpeg -y -nostats -loglevel error -i "$ORIGIN" -ac 1 -ar 44100 -b:a 128k \
  -t 680 "$RAW_DIR/${STAMP}-origin.mp3" 2>"$RAW_DIR/${STAMP}-ffmpeg-origin.log" &
P1=$!
P2=""
if [ -n "$RELAY_URL" ]; then
  ffmpeg -y -nostats -loglevel error -i "$RELAY_URL" -ac 1 -ar 44100 -b:a 128k \
    -t 680 "$RAW_DIR/${STAMP}-relay.mp3" 2>"$RAW_DIR/${STAMP}-ffmpeg-relay.log" &
  P2=$!
fi

wait $P1
if [ -n "$P2" ]; then wait $P2 2>/dev/null; fi

{
  echo "capture end: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "origin bytes: $(stat -c%s "$RAW_DIR/${STAMP}-origin.mp3")"
} >> "$CAP_DIR/${STAMP}-capture-meta.txt"

START_HMS=$(grep -m1 '^start_hms:' "$CAP_DIR/${STAMP}-capture-meta.txt" | cut -d' ' -f2)
python3 "$REPO/debug/write_sidecar.py" "$RAW_DIR/${STAMP}-origin.mp3" \
    "$START_HMS" origin \
    > "$CAP_DIR/${STAMP}-analysis.txt" 2>&1
if [ -n "$RELAY_URL" ] && [ -s "$RAW_DIR/${STAMP}-relay.mp3" ]; then
  python3 "$REPO/debug/write_sidecar.py" "$RAW_DIR/${STAMP}-relay.mp3" \
      "$START_HMS" relay >> "$CAP_DIR/${STAMP}-analysis.txt" 2>&1
fi
cat "$CAP_DIR/${STAMP}-analysis.txt"
