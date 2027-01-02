"""Regression test: the live matcher finds every labelled jingle and nothing else.

Runs the shipped fingerprints over every capture in jingles/*/labels.json,
fed in 0.25 s chunks exactly like the integration does. Needs ffmpeg (on
PATH or via `pip install imageio-ffmpeg`).
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from _common import FINGERPRINTS, JINGLES, decode, engine  # noqa: E402

THRESHOLD = 0.75  # strict engine-level gate; the live default is user-tunable (65 %)
CHUNK = engine.SAMPLE_RATE // 4

CASES = [
    (labels.parent / name, spec)
    for labels in sorted(JINGLES.glob("*/labels.json"))
    for name, spec in json.loads(labels.read_text(encoding="utf-8"))["captures"].items()
]


@pytest.mark.parametrize(("capture", "spec"), CASES, ids=[c.name for c, _ in CASES])
def test_stream_matcher_finds_labelled_jingles(capture, spec):
    if not capture.exists():
        pytest.skip(f"{capture.name} is local-only (jingles/*/captures/ is git-ignored)")
    library = engine.load_library(FINGERPRINTS)
    matcher = engine.StreamMatcher(library, THRESHOLD)
    pcm = decode(capture)
    found = set()
    for i in range(0, pcm.size, CHUNK):
        for hit in matcher.feed(pcm[i:i + CHUNK]):
            start = hit.start_sample / engine.SAMPLE_RATE
            role = hit.jingle.role
            assert role in spec, f"unexpected {hit.jingle.id} at {start:.2f}s ({hit.score:.3f})"
            onset, end = spec[role]
            assert onset - 0.2 <= start <= end, f"{hit.jingle.id} at {start:.2f}s, label {spec[role]}"
            found.add(role)
    assert found == {r for r in ("intro", "outro") if r in spec}


def test_shipped_fingerprint_names():
    """File stem == id == <family>-<role>[-<n>] (n >= 2 for further variants of a role)."""
    paths = sorted(FINGERPRINTS.glob("*.json"))
    assert paths
    for path in paths:
        jingle = engine.load_fingerprint(path)
        pattern = rf"{re.escape(jingle.family)}-{jingle.role}(-([2-9]|[1-9]\d+))?"
        assert re.fullmatch(pattern, jingle.id), f"{path.name}: id {jingle.id!r} breaks the naming rule"


def test_variants_firing_together_report_one_best_hit():
    rng = np.random.default_rng(8)
    pcm = rng.standard_normal(engine.SAMPLE_RATE * 6).astype(np.float32) * 0.1
    cut = pcm[2 * engine.SAMPLE_RATE: 4 * engine.SAMPLE_RATE]
    noisy = cut + rng.standard_normal(cut.size).astype(np.float32) * 0.03

    def jingle(jingle_id, role, audio):
        return engine.Jingle(jingle_id, role, "t", engine.features(audio))

    library = [jingle("t-intro-2", "intro", noisy), jingle("t-intro", "intro", cut), jingle("t-outro", "outro", noisy)]
    hits = engine.StreamMatcher(library, THRESHOLD).feed(pcm)
    assert sorted((h.jingle.id, h.jingle.role) for h in hits) == [("t-intro", "intro"), ("t-outro", "outro")]
    intro = next(h for h in hits if h.jingle.role == "intro")
    assert intro.score > 0.99 and intro.start_sample == 2 * engine.SAMPLE_RATE
