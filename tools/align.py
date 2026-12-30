"""Find the exact extent of a jingle from rough timestamps in several captures.

    python tools/align.py CAPTURE@SECONDS CAPTURE@SECONDS [CAPTURE@SECONDS ...]

Each argument is a recording plus where a person heard the jingle (+-6 s is
fine, e.g. ``jingles/x/captures/a.mp3@72``). The first capture is the
reference. Method: cut the reference window into 0.5 s chunks, search each
chunk in the other windows (waveform cross-correlation); chunks inside the
jingle all agree on one time shift. At that shift, a 40 ms similarity
profile between every pair of copies shows where the identical audio
starts and stops. Prints onset/offset per capture and a fingerprint
command for the cleanest copy.

With a single capture (``--segments``) it prints the loud/silent segments
around the hint instead, which is how one-off jingles (e.g. a first outro)
are bounded.
"""

from __future__ import annotations

import argparse
from itertools import combinations

import numpy as np

from _common import decode, fmt_time

SR = 16000
CHUNK = 0.5
STEP = 0.25
SILENCE_DB = -50.0


def ncc(signal: np.ndarray, template: np.ndarray) -> np.ndarray:
    """Normalized cross-correlation of template over signal (valid lags)."""
    n = template.size
    t = template - template.mean()
    t /= np.linalg.norm(t) + 1e-12
    size = 1 << int(np.ceil(np.log2(signal.size + n)))
    num = np.fft.irfft(np.fft.rfft(signal, size) * np.conj(np.fft.rfft(t, size)), size)[: signal.size - n + 1]
    c1 = np.concatenate([[0.0], np.cumsum(signal, dtype=np.float64)])
    c2 = np.concatenate([[0.0], np.cumsum(signal.astype(np.float64) ** 2)])
    s1, s2 = c1[n:] - c1[:-n], c2[n:] - c2[:-n]
    return num / np.sqrt(np.maximum(s2 - s1 * s1 / n, 1e-12))


def window_ncc(a: np.ndarray, b: np.ndarray, win: int, hop: int) -> np.ndarray:
    out = []
    for i in range(0, min(a.size, b.size) - win, hop):
        x, y = a[i:i + win] - a[i:i + win].mean(), b[i:i + win] - b[i:i + win].mean()
        den = np.linalg.norm(x) * np.linalg.norm(y)
        out.append(float(x @ y / den) if den > 1e-6 else 0.0)
    return np.array(out)


def level_db(pcm: np.ndarray, win: int) -> np.ndarray:
    frames = pcm[: pcm.size // win * win].reshape(-1, win)
    return 10 * np.log10((frames ** 2).mean(axis=1) + 1e-12)


def segments(path: str, hint: float, radius: float) -> None:
    pcm = decode(path, SR)
    start = max(0.0, hint - radius)
    win = int(0.01 * SR)
    db = level_db(pcm[int(start * SR): int((hint + radius) * SR)], win)
    loud = db > SILENCE_DB
    print(f"{path}: segments louder than {SILENCE_DB:.0f} dBFS around {fmt_time(hint)}")
    i = 0
    while i < loud.size:
        j = i
        while j < loud.size and loud[j] == loud[i]:
            j += 1
        if (j - i) * 0.01 >= 0.05:
            kind = "sound  " if loud[i] else "silence"
            print(f"  {kind} {start + i * 0.01:8.3f} - {start + j * 0.01:8.3f} s  ({(j - i) * 0.01:.2f} s)")
        i = j


def align(items: list[tuple[str, float]], radius: float) -> None:
    pcms = [decode(path, SR) for path, _ in items]
    ref, ref_hint = pcms[0], items[0][1]
    ref_start = max(0.0, ref_hint - radius)
    chunk_n = int(CHUNK * SR)
    shifts = [0.0]  # shift[k] = time in capture k minus time in reference
    for k in range(1, len(items)):
        other, hint = pcms[k], items[k][1]
        o_start = max(0.0, hint - radius - 3)
        window = other[int(o_start * SR): int((hint + radius + 3) * SR)]
        votes = []
        t = ref_start
        while t + CHUNK <= ref_hint + radius:
            chunk = ref[int(t * SR): int(t * SR) + chunk_n]
            corr = ncc(window, chunk)
            best = int(np.argmax(corr))
            if corr[best] > 0.7:
                votes.append((round((o_start + best / SR - t) / 0.005) * 0.005, t))
            t += STEP
        if len(votes) < 4:
            raise SystemExit(f"{items[k][0]}: no common audio found near {hint}s "
                             f"({len(votes)} agreeing chunks); check the hints")
        values, counts = np.unique([v for v, _ in votes], return_counts=True)
        coarse = float(values[np.argmax(counts)])
        # Sample-accurate refinement over the reference chunks that agreed.
        times = [t for v, t in votes if abs(v - coarse) < 0.006]
        core_t = min(times)
        core = ref[int(core_t * SR): int((max(times) + CHUNK) * SR)]
        lo = int((core_t + coarse - 0.02) * SR)
        corr = ncc(other[lo: lo + core.size + int(0.04 * SR)], core)
        shifts.append((lo + int(np.argmax(corr))) / SR - core_t)
        print(f"{items[k][0]}: shift {shifts[-1]:+.4f} s vs reference "
              f"({counts.max()} of {len(votes)} chunks agree, peak NCC {corr.max():.3f})")

    # Pairwise 40 ms similarity profile on the reference timeline.
    span0, span1 = ref_hint - radius, ref_hint + radius
    win, hop = int(0.04 * SR), int(0.01 * SR)
    cuts = []
    for k, pcm in enumerate(pcms):
        a = int((span0 + shifts[k]) * SR)
        cuts.append(pcm[max(0, a): a + int((span1 - span0) * SR)])
    pairs = {pair: window_ncc(cuts[pair[0]], cuts[pair[1]], win, hop) for pair in combinations(range(len(cuts)), 2)}
    profile = np.min(np.vstack(list(pairs.values())), axis=0)
    smooth = np.convolve(profile, np.ones(11) / 11, mode="same")
    above = smooth > 0.5
    if not above.any():
        raise SystemExit("aligned, but copies never agree above 0.5; not the same audio")
    # Longest contiguous run above 0.5 is the jingle.
    edges = np.flatnonzero(np.diff(np.concatenate([[0], above.astype(int), [0]])))
    runs = list(zip(edges[::2], edges[1::2]))
    first, last = max(runs, key=lambda r: r[1] - r[0])
    onset, offset = span0 + first * 0.01 + 0.02, span0 + last * 0.01 + 0.02
    quality = [np.mean([pairs[p][first:last].mean() for p in pairs if k in p]) for k in range(len(cuts))]
    best = int(np.argmax(quality))

    print(f"\nidentical audio: {offset - onset:.3f} s (reference {fmt_time(onset)} - {fmt_time(offset)})")
    for k, (path, _) in enumerate(items):
        print(f"  {path}: {onset + shifts[k]:8.3f} - {offset + shifts[k]:8.3f} s   "
              f"similarity {quality[k]:.3f}{'  <- cleanest' if k == best else ''}")
    print("\nfingerprint suggestion (trims 0.1 s of crossfade at both ends):")
    print(f"  python tools/fingerprint.py {items[best][0]} --start {onset + shifts[best] + 0.1:.3f} "
          f"--end {offset + shifts[best] - 0.1:.3f} --id <family>-intro --role intro --family <family>")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("items", nargs="+", metavar="CAPTURE@SECONDS")
    parser.add_argument("--radius", type=float, default=6.0, help="search +- seconds around each hint")
    parser.add_argument("--segments", action="store_true", help="print loud/silent segments per capture")
    args = parser.parse_args()
    items = []
    for item in args.items:
        path, _, sec = item.rpartition("@")
        minutes, _, rest = sec.rpartition(":")
        items.append((path, float(rest) + 60 * float(minutes or 0)))
    if args.segments or len(items) == 1:
        for path, hint in items:
            segments(path, hint, args.radius)
        return
    align(items, args.radius)


if __name__ == "__main__":
    main()
