"""Detection engine (offline-validated 2026-12-29 against the recorded hour).

Band-energy fingerprint + normalized cross-correlation for the entry jingle
(B), and an ICY first-block reader for the real-time origin title (C).
All functions are synchronous; callers run them in executors.
"""
import json
import urllib.request
from pathlib import Path

import numpy as np

SR = 8000
FRAME = 2000          # 0.25 s
HOP = 1000            # 0.125 s
N_BANDS = 16
BAND_EDGES = tuple(np.unique(np.geomspace(80, 4000, N_BANDS + 1).astype(int)))


def load_templates():
    """Template library from the packaged jingle fingerprint file.

    Accepts both the legacy single-template format and the multi-template
    format. Returns ([(matrix, threshold), ...], refractory_seconds)."""
    path = Path(__file__).parent / "jingle_template.json"
    data = json.loads(path.read_text())
    if "templates" in data:
        templates = [(np.asarray(t["matrix"], dtype=np.float32), float(t["threshold"]))
                     for t in data["templates"]]
    else:
        templates = [(np.asarray(data["matrix"], dtype=np.float32),
                      float(data["threshold"]))]
    return templates, int(data.get("refractory_s", 60))


def band_matrix(pcm):
    """(n_frames, N_BANDS) log band-energy matrix, z-scored per frame."""
    if len(pcm) < FRAME:
        return np.zeros((0, N_BANDS), dtype=np.float32)
    n = 1 + (len(pcm) - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
    frames = pcm[idx] * np.hanning(FRAME).astype(np.float32)[None, :]
    spec = np.abs(np.fft.rfft(frames, FRAME)) ** 2
    freqs = np.fft.rfftfreq(FRAME, 1.0 / SR)
    bands = np.zeros((n, N_BANDS), dtype=np.float32)
    for b in range(N_BANDS):
        m = (freqs >= BAND_EDGES[b]) & (freqs < BAND_EDGES[b + 1])
        bands[:, b] = np.sqrt(spec[:, m].sum(axis=1) + 1e-12)
    feats = np.log1p(bands)
    mu = feats.mean(axis=1, keepdims=True)
    sd = feats.std(axis=1, keepdims=True) + 1e-6
    return ((feats - mu) / sd).astype(np.float32)


def match_last_window(pcm_tail, templates):
    """Best (score, template_index) over the template library for the
    alignment whose END is the newest frame of pcm_tail."""
    if not isinstance(templates, list):
        templates = [templates]
    best = None
    for idx, entry in enumerate(templates):
        template = entry[0] if isinstance(entry, tuple) else entry
        feats = band_matrix(pcm_tail)
        L = template.shape[0]
        if feats.shape[0] < L:
            continue
        t = template / (np.linalg.norm(template, axis=1, keepdims=True) + 1e-6)
        window = feats[-L:]
        w = window / (np.linalg.norm(window, axis=1, keepdims=True) + 1e-6)
        score = float((w * t).sum(axis=1).mean())
        if best is None or score > best[0]:
            best = (score, idx)
    return best


def score_stream(stream_feats, template):
    """Offline scorer: mean cosine similarity for every full-template
    alignment ending at frame i (used by the validation workflow)."""
    n = stream_feats.shape[0]
    L = template.shape[0]
    if n < L:
        return np.zeros(0, dtype=np.float32)
    t = template / (np.linalg.norm(template, axis=1, keepdims=True) + 1e-6)
    s = stream_feats / (np.linalg.norm(stream_feats, axis=1, keepdims=True) + 1e-6)
    out = np.zeros(n - L + 1, dtype=np.float32)
    for k in range(L):
        out += (s[k: k + n - L + 1] * t[k]).sum(axis=1)
    return out / L


def read_icy(url, timeout=6.0, max_blocks=12):
    """One poll: open the stream and read ICY metadata blocks until a
    non-empty one yields a StreamTitle. Icecast pads empty metadata blocks,
    so the first block after connect is often empty — scan a few."""
    req = urllib.request.Request(
        url, headers={"Icy-MetaData": "1", "User-Agent": "ha-wdr-one-live/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        metaint = int(resp.headers.get("icy-metaint", "0") or 0)
        if not metaint:
            return None
        for _ in range(max_blocks):
            resp.read(metaint)
            n = resp.read(1)[0] * 16
            if n:
                meta = resp.read(n).decode("utf-8", "replace")
                for part in meta.split(";"):
                    if part.startswith("StreamTitle="):
                        return part[len("StreamTitle="):].strip("'")
    return None
