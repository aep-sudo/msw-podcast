#!/usr/bin/env python3
"""Liest öffentliche Spotify-Show-Werte. Fehlende Werte bleiben null."""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "preview" / "data" / "spotify.json"
SHOW_URL = "https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe"

# Nur setzen, wenn ein Wert nicht öffentlich lesbar ist. Nicht erfinden.
SPOTIFY_RATING = None
SPOTIFY_RATING_COUNT = None
SPOTIFY_FOLLOWERS = None


def fetch_show() -> str:
    req = urllib.request.Request(SHOW_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def parse(html: str) -> dict:
    rating = SPOTIFY_RATING
    count = SPOTIFY_RATING_COUNT
    followers = SPOTIFY_FOLLOWERS
    match = re.search(
        r'aria-label="([0-9]+(?:\.[0-9]+)?) stars, ([0-9][0-9,]*) ratings"',
        html,
    )
    if match:
        rating = float(match.group(1))
        count = int(match.group(2).replace(",", ""))
    follower_match = re.search(
        r'([0-9][0-9,\.]*)\s+(?:followers|Follower)',
        html,
        re.IGNORECASE,
    )
    if follower_match:
        raw = follower_match.group(1).replace(",", "").replace(".", "")
        if raw.isdigit():
            followers = int(raw)
    return {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": SHOW_URL,
        "spotify_rating": rating,
        "spotify_rating_count": count,
        "spotify_followers": followers,
    }


def main() -> int:
    try:
        payload = parse(fetch_show())
    except Exception as exc:  # noqa: BLE001
        print(f"Spotify-Abruf fehlgeschlagen: {exc}", file=sys.stderr)
        if OUT.is_file():
            print("Letzte gute spotify.json bleibt erhalten.")
            return 0
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        "spotify_rating={spotify_rating} spotify_rating_count={spotify_rating_count} "
        "spotify_followers={spotify_followers}".format(**payload)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
