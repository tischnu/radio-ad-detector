#!/usr/bin/env python3
"""Offline analysis of the 07:49 window capture: locate the ad block via the
gap pattern, then run the shipped jingle matcher over the recorded audio and
report true-vs-other score separation with wall-clock times.

Usage: python3 wdr_analyze_capture.py
"""
import json, subprocess, sys, os

BASE = "/home/tim/wdr-one-live-detector"
sys.path.insert(0, "/home/tim/wdr-one-live-detector/custom_components/wdr_one_live")
from engine import load_template, band_matrix, score_stream, SR, HOP

T0 = "07:48:20"          # capture-meta start (CET)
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
template, threshold, refractory = load_template()
L = template.shape[0]

for name in ("origin", "relay"):
    path = f"{BASE}/debug/{name}.mp3"
    pcm = decode_mp3(path)
    print(f"\n===== {name}: {len(pcm)/SRATE:.1f} s =====")
    gaps = silences(path)
    print("gaps (wall, dur):",
          [(hhmmss(t0abs + s), round(d, 2)) for s, d in gaps])
    # ad-block location: >=2 gaps within 45 s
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
    gt_frame = int(((block if block is not None else t0abs + 250) - t0abs) * SRATE / HOP) + L - 1
    lo, hi = max(0, gt_frame - 80), min(n, gt_frame + 80)   # ±10 s
    best_true = float(sc[lo:hi].max()) if hi > lo else 0.0
    mask = np.ones(n, dtype=bool)
    mask[max(0, lo - 240): min(n, hi + 240)] = False        # ±30 s out
    best_other = float(sc[mask].max()) if mask.any() else 0.0
    peak_idx = lo + int(np.argmax(sc[lo:hi])) if hi > lo else 0
    print(f"best score near block onset: {best_true:.3f} @ {hhmmss(t0abs + (peak_idx - L + 1) * HOP / SRATE)}"
          f" | best elsewhere: {best_other:.3f} | margin x{best_true/max(best_other,1e-6):.1f}")
    thr = 0.60
    hits = [i for i in range(n) if sc[i] >= thr]
    if hits:
        first = hits[0]
        print(f"LIVE-RULE (>= {thr}) first fire at jingle-onset ~{hhmmss(t0abs + (first - L + 1) * HOP / SRATE)}")
    else:
        print(f"LIVE-RULE (>= {thr}): NO hit — the shipped template would NOT fire on this audio")
