#!/usr/bin/env python3
"""Plant und erzeugt deutsche Transkripte für Episoden ohne vorhandene Datei."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

from build_episodes import ROOT, fetch_feed, load_episodes

TRANSCRIPTS = ROOT / "transkripte"
MODEL_NAME = "small"
BATCH_LIMIT = 8


def transcript_path(slug: str) -> Path:
    return TRANSCRIPTS / f"{slug}.json"


def missing_episodes() -> list[dict]:
    _, episodes = load_episodes(fetch_feed())
    return [ep for ep in episodes if not transcript_path(ep["slug"]).is_file()]


def cmd_plan(limit: int) -> int:
    missing = missing_episodes()
    batch = missing[:limit]
    matrix = {"include": [{"slug": ep["slug"]} for ep in batch]}
    print(f"missing={len(missing)} batch={len(batch)}", file=sys.stderr)
    json.dump(
        {
            "count": len(batch),
            "missing": len(missing),
            "matrix": matrix,
            "slugs": [ep["slug"] for ep in batch],
        },
        sys.stdout,
        ensure_ascii=False,
    )
    sys.stdout.write("\n")
    return 0


def download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "msw-podcast-transcript/1.0"})
    with urllib.request.urlopen(req, timeout=180) as response, dest.open("wb") as out:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)


def cmd_one(slug: str) -> int:
    if transcript_path(slug).is_file():
        print(f"{slug} already transcribed")
        return 0

    _, episodes = load_episodes(fetch_feed())
    episode = next((ep for ep in episodes if ep["slug"] == slug), None)
    if episode is None:
        print(f"Episode nicht im Feed: {slug}", file=sys.stderr)
        return 1

    audio_path = Path("/tmp") / f"{slug}.mp3"
    print(f"download {slug}", flush=True)
    download(episode["audio"], audio_path)

    from faster_whisper import WhisperModel

    print(f"load model {MODEL_NAME}", flush=True)
    model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
    started = time.time()
    segments_iter, info = model.transcribe(
        str(audio_path),
        language="de",
        vad_filter=True,
        beam_size=5,
    )
    segments = []
    for segment in segments_iter:
        text = (segment.text or "").strip()
        if not text:
            continue
        segments.append({
            "start": round(float(segment.start), 2),
            "end": round(float(segment.end), 2),
            "text": text,
        })
    elapsed = round(time.time() - started, 1)
    audio_seconds = round(float(getattr(info, "duration", 0.0) or 0.0), 1)
    payload = {
        "slug": slug,
        "title": episode["title"],
        "language": "de",
        "model": MODEL_NAME,
        "compute_type": "int8",
        "vad": True,
        "audio_seconds": audio_seconds,
        "transcribe_seconds": elapsed,
        "segments": segments,
    }
    TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
    transcript_path(slug).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    audio_path.unlink(missing_ok=True)
    speed = (audio_seconds / elapsed) if elapsed else 0
    print(
        f"done {slug} segments={len(segments)} audio={audio_seconds}s "
        f"wall={elapsed}s speed={speed:.2f}x",
        flush=True,
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--limit", type=int, default=BATCH_LIMIT)
    one = sub.add_parser("one")
    one.add_argument("slug")
    args = parser.parse_args()
    if args.cmd == "plan":
        return cmd_plan(args.limit)
    return cmd_one(args.slug)


if __name__ == "__main__":
    # scripts/ is not a package; allow importing build_episodes from the same folder.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
