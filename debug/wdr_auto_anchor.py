#!/usr/bin/env python3
"""Auto-anchor search for template v2 from this morning's capture.

Slides a 4-s template window across the morning block-entry region
(07:52:20-07:52:52), and for each candidate onset reports:
  - self peak (its own alignment in the morning capture, ~1.0)
  - best score on the REST of the morning capture (music + ads)
  - best score on yesterday's recorded hour (music, different jingle)
The best template maximizes discrimination, not self-match.
"""
import subprocess, sys, os
import numpy as np

sys.path.insert(0, "/home/tim/radio-ad-detector/custom_components/radio_ad_detector")
from engine import band_matrix, score_stream, load_template, SR, HOP

BASE = "/home/tim/wdr-one-live-detector"
OLDDIR = "/home/tim/wdr-ad-probe-2026-12-29/origin-1live"
SRATE = 8000
T0 = 7 * 3600 + 48 * 60 + 20  # capture start 07:48:20

def decode_mp3(path, ss=None, t=None):
    cmd = ["ffmpeg", "-v", "error"]
    if ss is not None:
        cmd += ["-ss", str(ss)]
    if t is not None:
        cmd += ["-t", str(t)]
    cmd += ["-i", path, "-ac", "1", "-ar", str(SRATE), "-f", "f32le", "-"]
    out = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(out) // 4
    return np.frombuffer(out[: n * 4], dtype="<f4").astype(np.float32)

capture = decode_mp3(f"{BASE}/debug/origin.mp3")
print(f"morning capture: {len(capture)/SRATE:.1f} s")

# yesterday's reference audio: two music minutes + the old jingle minute
y_refs = []
for fn, ss, t in (("10-52.mp3", 0, 43), ("10-45.mp3", 0, 60), ("10-56.mp3", 0, 60)):
    y_refs.append(decode_mp3(f"{OLDDIR}/{fn}").astype(np.float32) if False else None)
# simpler: decode full minutes
y_audio = np.concatenate([
    decode_mp3(f"{OLDDIR}/{fn}") for fn in ("10-45.mp3", "10-52.mp3", "10-56.mp3")
])
print(f"yesterday reference: {len(y_audio)/SRATE:.1f} s")

y_feats = band_matrix(y_audio)
y_sc_template = None

results = []
for step in range(0, 44):  # candidate onsets: 07:52:20 + 0..43 * 0.5 s
    onset = 252 + step * 0.5  # file offset seconds (07:52:20 = 252 s into capture)
    tpl_pcm = capture[int(onset * SRATE): int((onset + 4.0) * SRATE)]
    if len(tpl_pcm) < int(4.0 * SRATE):
        continue
    template = band_matrix(tpl_pcm)
    L = template.shape[0]
    cap_feats = band_matrix(capture)
    sc = score_stream(cap_feats, template)
    # self peak: alignment covering [onset, onset+4)
    self_center = int(onset * SRATE / HOP)
    lo, hi = max(0, self_center - 16), min(len(sc), self_center + 32)
    best_self = float(sc[lo:hi].max()) if hi > lo else 0.0
    mask = np.ones(len(sc), dtype=bool)
    mask[max(0, lo - 40): min(len(sc), hi + 40)] = False
    best_other_cap = float(sc[mask].max()) if mask.any() else 0.0
    # yesterday check
    y_sc = score_stream(y_feats, template)
    best_y = float(y_sc.max())
    margin = best_self / max(best_other_cap, best_y, 1e-6)
    results.append((margin, best_self, best_other_cap, best_y, onset))

results.sort(reverse=True)
print("\ncandidate onsets (07:52:xx), sorted by margin:")
for margin, bs, boc, by, onset in results[:8]:
    wall = T0 + onset
    print(f"  onset {int(wall)//3600:02d}:{(int(wall)%3600)//60:02d}:{int(wall)%60:02d} "
          f"margin x{margin:.1f} (self {bs:.3f}, cap-other {boc:.3f}, yest {by:.3f})")

best = results[0]
onset = best[4]
np.save(f"{BASE}/debug/jingle_v2_candidate.npy",
        capture[int(onset * SRATE): int((onset + 4.0) * SRATE)])
print(f"\nsaved best candidate PCM (onset {onset:.1f}s into capture) -> jingle_v2_candidate.npy")
