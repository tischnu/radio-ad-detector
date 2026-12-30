"""Record a radio stream at a given wall-clock time.

    python tools/capture.py URL --at 13:50 --minutes 6 --out jingles/wdr-1live/captures/20270102-1350.mp3

Waits until --at (local time, today or tomorrow), then stream-copies the
audio for --minutes. Without --at it starts immediately.
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import time
from pathlib import Path

from _common import ffmpeg_exe


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url")
    parser.add_argument("--at", help="start time HH:MM[:SS], local")
    parser.add_argument("--minutes", type=float, default=6.0)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    if args.at:
        now = dt.datetime.now()
        start = dt.datetime.combine(now.date(), dt.time.fromisoformat(args.at))
        if start < now:
            start += dt.timedelta(days=1)
        print(f"waiting until {start:%Y-%m-%d %H:%M:%S}", flush=True)
        time.sleep(max(0.0, (start - dt.datetime.now()).total_seconds()))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"recording {args.minutes} min from {dt.datetime.now():%H:%M:%S} to {out}", flush=True)
    subprocess.run(
        [ffmpeg_exe(), "-y", "-v", "error", "-i", args.url, "-vn", "-c", "copy",
         "-t", str(args.minutes * 60), str(out)],
        check=True,
    )
    print("done", flush=True)


if __name__ == "__main__":
    main()
