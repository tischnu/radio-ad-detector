#!/usr/bin/env python3
"""Offline analysis of the 07:49 window capture: locate the ad block via the
gap pattern, then run the shipped jingle matcher over the recorded audio and
report true-vs-other score separation with wall-clock times.

Usage: python3 wdr_analyze_capture.py
"""
import json, subprocess, sys, os

BASE = "/home/tim/radio-ad-detector"
sys.path.insert(0, "/home/tim/radio-ad-detector/custom_components/radio_ad_detector")
from engine import load_templates, band_matrix, score_stream, SR, HOP

T0 = sys.argv[1] if len(sys.argv) > 1 else "07:48:20"  # capture-meta start (CET)
SRATE = 8000

def hhmmss(sec):
    sec = int(sec)
    return f"{sec//3600:02d}:{(sec%3600)//60:02d}:{sec%60:02d}"

def decode_mp3(path):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SRATE),
         "-f", "f32le", "-"], capture_output=True, check=True).stdout
    n = len(out) // 4
    return np.frombuffer(out[: n * 4], dtype="<f4").astype(np.float32)

import numpy as np

h0, m0, s0 = map(int, T0.split(":"))
t0abs = h0 * 3600 + m0 * 60 + s0

# gap pattern via silencedetect on the raw mp3 (wall-clock mapped)
def silences(path):
    out = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", path,
         "-af", "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    starts, gaps = [], []
    cur = None
    for line in out.splitlines():
        if "silence_start:" in line:
            cur = float(line.split("silence_start:")[1].strip().split("|")[0])
        elif "silence_duration:" in line and cur is not None:
            gaps.append((cur, float(line.split("silence_duration:")[1].strip())))
            cur = None
    return gaps

jingle_pcm = None
_t_list, _refr = load_templates()
template, threshold = _t_list[0]
L = template.shape[0]

paths = [(sys.argv[2], "capture")] if len(sys.argv) > 2 else \
    [(f"{BASE}/debug/{name}.mp3", name) for name in ("origin", "relay")]

for path, name in paths:
    if not os.path.exists(path) or os.path.getsize(path) < 10000:
        print(f"\n===== {name}: missing — skipped =====")
        continue
    pcm = decode_mp3(path)
    print(f"\n===== {name}: {len(pcm)/SRATE:.1f} s =====")
    gaps = silences(path)
    print("gaps (wall, dur):",
          [(hhmmss(t0abs + s), round(d, 2)) for s, d in gaps])
    # ad-block location: >=2 gaps within 45 s (block = capture-relative offset)
    block = None
    for i, (s1, _) in enumerate(gaps):
        for s2, _ in gaps[i + 1:]:
            if 0 < s2 - s1 <= 45:
                block = s1
                break
        if block is not None:
            break
    feats = band_matrix(pcm)
    sc = score_stream(feats, template)
    n = len(sc)
    top = np.argsort(sc)[::-1][:5]
    print("GLOBAL top-5 alignments (start wall, score):")
    for i in top:
        print(f"   {hhmmss(t0abs + (i - L + 1) * HOP / SRATE)}  {sc[i]:.3f}")
    # score max in the block-entry region (first gap -15 s .. +30 s)
    if block is not None:
        w0 = int((block - 15) * SRATE / HOP)
        w1 = int((block + 30) * SRATE / HOP)
        w0, w1 = max(0, w0), min(n, w1)
        if w1 > w0:
            seg = sc[w0:w1]
            bi = w0 + int(np.argmax(seg))
            print(f"block-entry region max: {seg.max():.3f} @ start {hhmmss(t0abs + (bi - L + 1) * HOP / SRATE)}")
        else:
            print("block-entry region outside capture range")
    thr = 0.60
    hits = [i for i in range(n) if sc[i] >= thr]
    if hits:
        first = hits[0]
        print(f"LIVE-RULE (>= {thr}) first fire at jingle-onset ~{hhmmss(t0abs + (first - L + 1) * HOP / SRATE)}"
              f" ({len(hits)} frames above)")
    else:
        print(f"LIVE-RULE (>= {thr}): NO hit — the shipped template would NOT fire on this audio")
