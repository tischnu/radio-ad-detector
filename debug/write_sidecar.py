#!/usr/bin/env python3
"""Archive a capture as a jingle-window trim + sidecar.

Usage: write_sidecar.py <capture.mp3> <capture_start HH:MM:SS> [stream]

Locates the ad-block entry via the silence-gap pattern (>=2 gaps within 45 s),
trims block entry -75 s .. +165 s (falling back to the whole capture when no
block is found), encodes the trim as captures/<YYYYMMDD>-<HHMM>-<stream>.mp3,
measures the jingle position in the trim with the shipped template and writes
the sibling .jingle.json. Concat/trimming happens on decoded PCM — never via
the mp3 concat demuxer (garbled timelines).
"""
import json, os, subprocess, sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent /
                       "custom_components/radio_ad_detector"))
from engine import load_templates, band_matrix, score_stream, SR

CAP = Path(__file__).resolve().parent / "captures"

def decode(path, ar=44100):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(ar),
         "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out[: len(out) // 4 * 4], dtype="<f4").astype(np.float32)

def encode_mp3(pcm, ar, out):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(ar),
         "-ac", "1", "-i", "-", "-c:a", "libmp3lame", "-b:a", "128k",
         "-ar", "44100", "-ac", "1", str(out)],
        input=pcm.astype("<f4").tobytes(), check=True)

def silences(path):
    out = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(path),
         "-af", "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    gaps, cur = [], None
    for line in out.splitlines():
        if "silence_start:" in line:
            cur = float(line.split("silence_start:")[1].strip().split("|")[0])
        elif "silence_duration:" in line and cur is not None:
            gaps.append((cur, float(line.split("silence_duration:")[1].strip())))
            cur = None
    return gaps

def hhmmss(sec):
    sec = int(round(sec))
    return f"{sec//3600:02d}:{(sec%3600)//60:02d}:{sec%60:02d}"

def main():
    src = Path(sys.argv[1])
    h0, m0, s0 = map(int, sys.argv[2].split(":"))
    start_wall = h0 * 3600 + m0 * 60 + s0
    stream = sys.argv[3] if len(sys.argv) > 3 else "origin"
    pcm = decode(src)
    dur = len(pcm) / 44100.0

    gaps = silences(src)
    block = None
    for i, (s1, _) in enumerate(gaps):
        for s2, _ in gaps[i + 1:]:
            if 0 < s2 - s1 <= 45:
                block = s1
                break
        if block is not None:
            break
    if block is not None:
        w0, w1 = max(0.0, block - 75.0), min(dur, block + 165.0)
    else:
        w0, w1 = 0.0, dur
    cut = pcm[int(w0 * 44100): int(w1 * 44100)]

    trim_start = start_wall + w0
    hh, mm = hhmmss(trim_start).split(":")[:2]
    date = sys.argv[4] if len(sys.argv) > 4 else datetime.now().strftime("%Y%m%d")
    name = f"{date}-{hh}{mm}-{stream}.mp3"

    encode_mp3(cut, 44100, CAP / name)

    templates, _ = load_templates()
    tpl, thr = templates[0]
    L = tpl.shape[0]
    sc = score_stream(band_matrix(decode(CAP / name, ar=SR)), tpl)
    i = int(np.nanargmax(sc))
    off = (i - L + 1) * 0.125
    score = float(sc[i])

    gap_walls = [hhmmss(start_wall + s) for s, _ in gaps]
    side = {
        "recording": name,
        "stream": stream,
        "capture_start": f"{hhmmss(trim_start)} (trim of capture starting "
                         f"{hhmmss(start_wall)}; trim window "
                         f"{w0:.0f}-{w1:.0f}s of the capture)",
        "duration_s": round(len(cut) / 44100.0, 1),
        "jingle": {
            "detected": bool(score >= thr),
            "offset_s": round(off, 3),
            "wall": hhmmss(trim_start + off),
            "score": round(score, 3),
            "template": f"jingle-intro (v2, 23 frames = 2.875 s, thr {thr})",
        },
        "analyzed_at": datetime.now().isoformat(timespec="seconds"),
        "method": "engine.score_stream full-grid max over 0.125-s alignments",
    }
    if block is not None:
        side["silence_gaps_wall"] = gap_walls
        side["jingle"]["note"] = (f"block entry (first silence gap) "
                                  f"{hhmmss(start_wall + block)}")
    else:
        side["jingle"]["note"] = "no block found in capture; full capture kept"
    (CAP / f"{name}.jingle.json").write_text(json.dumps(side, indent=2) + "\n")
    print(f"{name}: {len(cut)/44100:.1f}s trim, jingle offset {off:.2f}s "
          f"(wall {side['jingle']['wall']}) score {score:.3f} thr {thr}")

if __name__ == "__main__":
    main()
