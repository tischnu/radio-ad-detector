#!/usr/bin/env python3
"""Re-anchor template v2 on the TRUE jingle onset (Tim: 07:52:52).
Sweep 5-s template windows around it, validate against the morning capture
(discrimination) and yesterday's audio (cross-match), pick the best."""
import subprocess, sys
import numpy as np

sys.path.insert(0, "/home/tim/radio-ad-detector/custom_components/radio_ad_detector")
from engine import band_matrix, score_stream, load_templates, SR, HOP

SRATE = SR

BASE = "/home/tim/wdr-one-live-detector"
OLDDIR = "/home/tim/wdr-ad-probe-2026-12-29/origin-1live"

def decode(path, ss=None, t=None):
    cmd = ["ffmpeg", "-v", "error"]
    if ss is not None:
        cmd += ["-ss", str(ss)]
    if t is not None:
        cmd += ["-t", str(t)]
    cmd += ["-i", path, "-ac", "1", "-ar", str(SRATE), "-f", "f32le", "-"]
    out = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(out) // 4
    return np.frombuffer(out[: n * 4], dtype="<f4").astype(np.float32)

capture = decode(f"{BASE}/debug/origin.mp3")
yesterday = np.concatenate([decode(f"{OLDDIR}/{f}") for f in ("10-45.mp3", "10-52.mp3", "10-56.mp3")])
y_feats = band_matrix(yesterday)

T0 = 7 * 3600 + 48 * 60 + 20
JINGLE_START = 272.0   # 07:52:52 (Tim's 0:27 into the 07:52:25 clip)

results = []
for step in range(-6, 7):   # template start 07:52:49 - 07:53:01, 0.5 s steps
    onset = JINGLE_START - 2.5 + step * 0.5   # 5-s window around the onset
    tpl = capture[int(onset * SRATE): int((onset + 5.0) * SRATE)]
    if len(tpl) < int(5.0 * SRATE):
        continue
    template = band_matrix(tpl)
    cap_feats = band_matrix(capture)
    sc = score_stream(cap_feats, template)
    L = template.shape[0]
    self_center = int(onset * SRATE / HOP)
    lo, hi = max(0, self_center - 16), min(len(sc), self_center + 48)
    best_self = float(sc[lo:hi].max()) if hi > lo else 0.0
    mask = np.ones(len(sc), dtype=bool)
    mask[max(0, lo - 40): min(len(sc), hi + 40)] = False
    best_other_cap = float(sc[mask].max()) if mask.any() else 0.0
    y_sc = score_stream(y_feats, template)
    best_y = float(y_sc.max())
    margin = best_self / max(best_other_cap, best_y, 1e-6)
    results.append((margin, best_self, best_other_cap, best_y, onset))

results.sort(reverse=True)
print("5-s template candidates around the jingle onset:")
for margin, bs, boc, by, onset in results[:8]:
    wall = T0 + onset
    print(f"  onset {int(wall)//3600:02d}:{(int(wall)%3600)//60:02d}:{int(wall)%60:02d} "
          f"margin x{margin:.1f} (self {bs:.3f}, cap-other {boc:.3f}, yest {by:.3f})")

best = results[0]
np.save(f"{BASE}/debug/jingle_v2_reanchored.npy",
        capture[int(best[4] * SRATE): int((best[4] + 5.0) * SRATE)])
print(f"\nsaved re-anchored v2 PCM (onset {best[4]:.1f}s = "
      f"{T0 + best[4]:.0f}s wall) -> jingle_v2_reanchored.npy")
