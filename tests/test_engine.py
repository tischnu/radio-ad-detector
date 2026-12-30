"""Regression test: the live matcher finds every labelled jingle and nothing else.

Runs the shipped fingerprints over every capture in jingles/*/labels.json,
fed in 0.25 s chunks exactly like the integration does. Needs ffmpeg (on
PATH or via `pip install imageio-ffmpeg`).
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from _common import FINGERPRINTS, JINGLES, decode, engine  # noqa: E402

THRESHOLD = 0.75
CHUNK = engine.SAMPLE_RATE // 4

CASES = [
    (labels.parent / name, spec)
    for labels in sorted(JINGLES.glob("*/labels.json"))
    for name, spec in json.loads(labels.read_text(encoding="utf-8"))["captures"].items()
]


@pytest.mark.parametrize(("capture", "spec"), CASES, ids=[c.name for c, _ in CASES])
def test_stream_matcher_finds_labelled_jingles(capture, spec):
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
