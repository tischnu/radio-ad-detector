"""Shared helpers for the jingle tools: engine import, ffmpeg, decoding."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
INTEGRATION = REPO / "custom_components" / "radio_ad_detector"
FINGERPRINTS = INTEGRATION / "fingerprints"
JINGLES = REPO / "jingles"


def _load_engine():
    # Import engine.py by path: importing the package would pull in Home Assistant.
    spec = importlib.util.spec_from_file_location("rad_engine", INTEGRATION / "engine.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["rad_engine"] = module
    spec.loader.exec_module(module)
    return module


engine = _load_engine()


def ffmpeg_exe() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
    except ImportError:
        sys.exit("ffmpeg not found: install it or run `pip install imageio-ffmpeg`")
    return imageio_ffmpeg.get_ffmpeg_exe()


def decode(path: str | Path, sample_rate: int | None = None) -> np.ndarray:
    """Whole file as mono float32 PCM (default: the engine's sample rate)."""
    rate = sample_rate or engine.SAMPLE_RATE
    proc = subprocess.run(
        [ffmpeg_exe(), "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    )
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def write_wav(path: Path, pcm: np.ndarray, sample_rate: int) -> None:
    import wave

    data = (np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        out.writeframes(data)


def fmt_time(seconds: float) -> str:
    minutes, sec = divmod(seconds, 60)
    return f"{int(minutes)}:{sec:06.3f}"
