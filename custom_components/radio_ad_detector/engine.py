"""Jingle fingerprints and the streaming matcher.

Pure numpy, no Home Assistant imports: the integration, the tools in
``tools/`` and the tests all use this one module, so a fingerprint built
offline scores exactly like it does live.

Feature: 8 kHz mono, 64 ms Hann frames every 16 ms, 24 log-spaced band
energies (150-3600 Hz), log, per-frame mean removed, unit length. A
fingerprint is the (frames x 24) matrix of a jingle; the score of an
alignment is the mean per-frame cosine similarity (1.0 = identical).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SAMPLE_RATE = 8000
WIN = 512
HOP = 128
N_BANDS = 24
F_MIN = 150.0
F_MAX = 3600.0
FEATURE_ID = f"logband-{SAMPLE_RATE}-{WIN}-{HOP}-{N_BANDS}-{int(F_MIN)}-{int(F_MAX)}"

ROLE_INTRO = "intro"
ROLE_OUTRO = "outro"

_WINDOW = np.hanning(WIN).astype(np.float32)


def _band_pool() -> np.ndarray:
    freqs = np.fft.rfftfreq(WIN, 1.0 / SAMPLE_RATE)
    edges = np.geomspace(F_MIN, F_MAX, N_BANDS + 1)
    pool = np.zeros((freqs.size, N_BANDS), dtype=np.float32)
    for band in range(N_BANDS):
        mask = (freqs >= edges[band]) & (freqs < edges[band + 1])
        if not mask.any():  # narrow low bands: use the nearest bin
            mask[np.argmin(np.abs(freqs - (edges[band] + edges[band + 1]) / 2))] = True
        pool[mask, band] = 1.0 / mask.sum()
    return pool


_POOL = _band_pool()


def features(pcm: np.ndarray) -> np.ndarray:
    """Normalized feature frames for float PCM at SAMPLE_RATE (frame i starts at i*HOP)."""
    pcm = np.asarray(pcm, dtype=np.float32)
    if pcm.size < WIN:
        return np.zeros((0, N_BANDS), dtype=np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(pcm, WIN)[::HOP] * _WINDOW
    power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    feats = np.log(power @ _POOL + 1e-10)
    feats -= feats.mean(axis=1, keepdims=True)
    feats /= np.linalg.norm(feats, axis=1, keepdims=True) + 1e-6
    return feats.astype(np.float32)


def scores(feats: np.ndarray, template: np.ndarray) -> np.ndarray:
    """Score of every full alignment; element k = alignment starting at frame k."""
    length = template.shape[0]
    if feats.shape[0] < length:
        return np.zeros(0, dtype=np.float32)
    windows = np.lib.stride_tricks.sliding_window_view(feats, length, axis=0)
    return np.einsum("nbl,lb->n", windows, template) / length


@dataclass(frozen=True)
class Jingle:
    """One fingerprint from the library."""

    id: str
    role: str
    family: str
    frames: np.ndarray

    @property
    def duration(self) -> float:
        return self.frames.shape[0] * HOP / SAMPLE_RATE


def load_fingerprint(path: Path) -> Jingle:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("feature") != FEATURE_ID:
        raise ValueError(f"{path}: feature {data.get('feature')!r} != {FEATURE_ID!r}")
    if data["role"] not in (ROLE_INTRO, ROLE_OUTRO):
        raise ValueError(f"{path}: unknown role {data['role']!r}")
    if data["id"] != Path(path).stem:
        raise ValueError(f"{path}: id {data['id']!r} != file name")
    return Jingle(
        id=data["id"],
        role=data["role"],
        family=data.get("family", ""),
        frames=np.asarray(data["frames"], dtype=np.float32),
    )


def load_library(folder: Path) -> list[Jingle]:
    return [load_fingerprint(p) for p in sorted(Path(folder).glob("*.json"))]


def fingerprint_json(jingle_id: str, role: str, family: str, pcm: np.ndarray, source: str) -> dict:
    """Fingerprint document for a PCM cut that contains exactly the jingle."""
    frames = features(pcm)
    return {
        "id": jingle_id,
        "role": role,
        "family": family,
        "feature": FEATURE_ID,
        "duration_s": round(frames.shape[0] * HOP / SAMPLE_RATE, 3),
        "source": source,
        "frames": [[round(float(v), 3) for v in row] for row in frames],
    }


@dataclass(frozen=True)
class Hit:
    jingle: Jingle
    score: float
    start_sample: int  # stream sample index where the matched jingle starts


class StreamMatcher:
    """Feeds PCM chunks and tests every alignment once, as its last frame arrives.

    Score peaks are only ~0.1 s wide, so no alignment may be skipped. Cost
    per second of audio: 63 FFTs of 512 points plus one small dot product
    per jingle frame, far below 1 % of one core even with many jingles.
    """

    def __init__(
        self, jingles: list[Jingle], threshold: float, outro_threshold: float | None = None
    ) -> None:
        self.jingles = jingles
        self.threshold = threshold
        self.outro_threshold = threshold if outro_threshold is None else outro_threshold
        self._keep = max((j.frames.shape[0] for j in jingles), default=1) - 1
        self.reset()

    def reset(self) -> None:
        self._pcm = np.zeros(0, dtype=np.float32)
        self._feats = np.zeros((0, N_BANDS), dtype=np.float32)
        self._frames_done = 0

    def feed(self, pcm: np.ndarray) -> list[Hit]:
        """Best hit per role among the alignments completed by this chunk.

        Variants of one jingle (``x-intro``, ``x-intro-2``) that fire together
        are reported once, as the best-scoring one.
        """
        self._pcm = np.concatenate([self._pcm, np.asarray(pcm, dtype=np.float32)])
        new = features(self._pcm)
        n_new = new.shape[0]
        if n_new == 0:
            return []
        self._pcm = self._pcm[n_new * HOP:]
        history = np.concatenate([self._feats, new])
        first_frame = self._frames_done - self._feats.shape[0]
        self._frames_done += n_new
        hits: dict[str, Hit] = {}
        for jingle in self.jingles:
            length = jingle.frames.shape[0]
            offset = max(0, history.shape[0] - (n_new + length - 1))
            result = scores(history[offset:], jingle.frames)
            if result.size == 0:
                continue
            best = int(np.argmax(result))
            score = float(result[best])
            limit = self.outro_threshold if jingle.role == ROLE_OUTRO else self.threshold
            if score >= limit and score > getattr(hits.get(jingle.role), "score", 0.0):
                start_frame = first_frame + offset + best
                hits[jingle.role] = Hit(jingle, score, start_frame * HOP)
        self._feats = history[max(0, history.shape[0] - self._keep):] if self._keep else history[:0]
        return list(hits.values())
