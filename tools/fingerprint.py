"""Cut a jingle out of a capture and store its fingerprint.

    python tools/fingerprint.py CAPTURE --start 72.19 --end 74.90 \
        --id wdr-1live-intro --role intro --family wdr-1live

Writes custom_components/radio_ad_detector/fingerprints/<id>.json (shipped
with the integration) and jingles/<family>/<id>.wav (the reference audio,
kept in git only). Use the times printed by tools/align.py.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from _common import FINGERPRINTS, JINGLES, REPO, decode, engine, write_wav


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("capture")
    parser.add_argument("--start", type=float, required=True, help="seconds into the capture")
    parser.add_argument("--end", type=float, required=True)
    parser.add_argument("--id", required=True, help="e.g. wdr-1live-intro")
    parser.add_argument("--role", choices=[engine.ROLE_INTRO, engine.ROLE_OUTRO], required=True)
    parser.add_argument("--family", required=True, help="station family folder, e.g. wdr-1live")
    args = parser.parse_args()
    if not re.fullmatch(rf"{re.escape(args.family)}-{args.role}(-([2-9]|[1-9]\d+))?", args.id):
        parser.error(f"--id must be {args.family}-{args.role}, or {args.family}-{args.role}-2, -3 ... for variants")

    rate = engine.SAMPLE_RATE
    pcm = decode(args.capture)[int(args.start * rate): int(args.end * rate)]
    capture = Path(args.capture).resolve()
    source = capture.relative_to(REPO).as_posix() if capture.is_relative_to(REPO) else capture.name
    doc = engine.fingerprint_json(
        args.id, args.role, args.family, pcm, f"{source} @ {args.start:.3f}-{args.end:.3f} s"
    )
    FINGERPRINTS.mkdir(parents=True, exist_ok=True)
    out = FINGERPRINTS / f"{args.id}.json"
    out.write_text(json.dumps(doc, separators=(",", ":")) + "\n", encoding="utf-8")

    family = JINGLES / args.family
    family.mkdir(parents=True, exist_ok=True)
    audio = decode(args.capture, 16000)[int(args.start * 16000): int(args.end * 16000)]
    write_wav(family / f"{args.id}.wav", audio, 16000)
    print(f"wrote {out.relative_to(REPO)} ({doc['duration_s']} s, {len(doc['frames'])} frames)")
    print(f"wrote {(family / f'{args.id}.wav').relative_to(REPO)}")


if __name__ == "__main__":
    main()
