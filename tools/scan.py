"""Scan captures with the fingerprint library, exactly like the live matcher.

    python tools/scan.py jingles/wdr-1live/captures/*.mp3
    python tools/scan.py capture.mp3 --top 5     # best guesses, any score

For every capture and jingle it lists the matches at or above --threshold
(start time of the jingle in the capture) and the best score elsewhere, so
you see the safety margin. ``--top N`` lists the N best peaks regardless of
the threshold: use it to guess where a known jingle sits in a new capture.
"""

from __future__ import annotations

import argparse
import glob

import numpy as np

from _common import FINGERPRINTS, decode, engine, fmt_time

MIN_GAP_S = 3.0  # peaks closer than this belong to the same occurrence


def peaks(curve: np.ndarray, min_gap: int) -> list[tuple[int, float]]:
    order = np.argsort(curve)[::-1]
    picked: list[tuple[int, float]] = []
    for idx in order:
        if all(abs(idx - p) >= min_gap for p, _ in picked):
            picked.append((int(idx), float(curve[idx])))
        if len(picked) >= 20:
            break
    return picked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("captures", nargs="+")
    parser.add_argument("--threshold", type=float, default=0.75, help="detection confidence, 0-1")
    parser.add_argument("--top", type=int, default=0, help="list the N best peaks per jingle")
    parser.add_argument("--only", help="limit to one jingle id")
    args = parser.parse_args()

    library = [j for j in engine.load_library(FINGERPRINTS) if not args.only or j.id == args.only]
    if not library:
        raise SystemExit(f"no fingerprints in {FINGERPRINTS}")
    hop_s = engine.HOP / engine.SAMPLE_RATE
    gap = int(MIN_GAP_S / hop_s)
    files = [f for pattern in args.captures for f in (glob.glob(pattern) or [pattern])]
    for path in files:
        feats = engine.features(decode(path))
        print(f"\n{path}")
        for jingle in library:
            found = peaks(engine.scores(feats, jingle.frames), gap)
            hits = [p for p in found if p[1] >= args.threshold]
            rest = [p for p in found if p[1] < args.threshold]
            for idx, score in hits:
                print(f"  HIT  {jingle.id:<24} at {fmt_time(idx * hop_s)} ({idx * hop_s:8.3f} s)  score {score:.3f}")
            if rest:
                idx, score = rest[0]
                print(f"       {jingle.id:<24} best non-hit {score:.3f} at {fmt_time(idx * hop_s)}")
            for idx, score in found[: args.top]:
                print(f"  top  {jingle.id:<24} at {fmt_time(idx * hop_s)} ({idx * hop_s:8.3f} s)  score {score:.3f}")


if __name__ == "__main__":
    main()
