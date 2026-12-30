#!/usr/bin/env python3
"""Erzeugt die öffentliche Startseite, Episoden, Ressorts und die Sitemap."""

from __future__ import annotations

import html
import io
import json
import re
import shutil
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_episodes import (  # noqa: E402
    BERLIN,
    FEED_URL,
    ROOT,
    fetch_feed,
    format_duration,
    german_date,
    iso_date,
    load_episodes,
    load_transcript,
    plain_text,
    render_transcript,
    sanitize,
)

SITE = "https://aep-sudo.github.io/msw-podcast"
SHOW_NAME = "mauerstrassenwetten Podcast"

# Hart codierte Apple-Podcasts-Bewertung, Stand der Vorgabe.
CONTACT = "monchella420@gmail.com"
SPOTIFY_SHOW = "https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe"


def load_spotify() -> dict:
    path = ROOT / "data" / "spotify.json"
    if not path.is_file():
        return {
            "spotify_rating": None,
            "spotify_rating_count": None,
            "spotify_followers": None,
        }
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {
            "spotify_rating": None,
            "spotify_rating_count": None,
            "spotify_followers": None,
        }


def spotify_stats_html() -> str:
    data = load_spotify()
    bits = []
    rating = data.get("spotify_rating")
    count = data.get("spotify_rating_count")
    followers = data.get("spotify_followers")
    if isinstance(rating, (int, float)):
        label = f"{rating:.1f}".replace(".", ",") + "★"
        bits.append(f'<article class="card"><div class="label">Spotify</div><div class="value">{html.escape(label)}</div></article>')
    if isinstance(count, int):
        bits.append(f'<article class="card"><div class="label">Spotify Bewertungen</div><div class="value" data-count="{count}">0</div></article>')
    if isinstance(followers, int):
        bits.append(f'<article class="card"><div class="label">Spotify Follower</div><div class="value" data-count="{followers}">0</div></article>')
    return "".join(bits)

PLATFORMS = [
    ("Spotify", "https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe"),
    ("Apple Podcasts", "https://podcasts.apple.com/de/podcast/mauerstrassenwetten-podcast/id1572657389"),
    ("YouTube", "https://www.youtube.com/channel/UCKLsFpd0BHsOrMY_cb8tZLA"),
    ("Amazon Music", "https://music.amazon.de/podcasts/e2310931-097e-4c97-8c76-6b1a92ccd970"),
    ("Deezer", "https://www.deezer.com/show/1003912842"),
    ("Podimo", "https://podimo.com/de/shows/mauerstrassenwetten-podcast"),
    ("Overcast", "https://overcast.fm/itunes1572657389"),
    ("Castro", "https://castro.fm/podcast/9a6c4aba-e215-425c-9b1b-39e260f2de70"),
    ("Fountain", "https://fountain.fm/show/L9A1EAfxJ4K1Oo84wwXT"),
    ("TuneIn", "https://tunein.com/radio/p4885604"),
    ("Pocket Casts", "https://pca.st/itunes/1572657389"),
    ("Castbox", "https://castbox.fm/channel/id7538725"),
    ("Podcast Addict", "https://podcastaddict.com/podcast/mauerstrassenwetten-podcast/7450861"),
    ("iHeartRadio", "https://www.iheart.com/podcast/269-mauerstrassenwetten-podcas-352809888/"),
    ("Podcast Index", "https://podcastindex.org/podcast/8164726"),
    ("Podchaser", "https://www.podchaser.com/podcasts/mauerstrassenwetten-podcast-1953654"),
    ("Podverse", "https://podverse.fm/podcast/--kSoJqFe1g"),
    ("RSS", FEED_URL),
]

RESSORTS = [
    ("krypto", "Krypto", (r"bitcoin", r"krypto", r"crypto", r"ethereum", r"\bbtc\b", r"blockchain")),
    ("meme-stocks", "Meme-Stocks", (r"gamestop", r"\bgme\b", r"meme", r"\bamc\b", r"wallstreetbets")),
    ("makro", "Makro", (r"\bfed\b", r"inflation", r"zinsen", r"leitzins", r"notenbank", r"rezession", r"\bdollar\b", r"makro", r"zölle", r"zoelle")),
    ("gaeste", "Gäste", (r"zu gast", r"interview", r"\bceo\b", r"gründer", r"gruender", r"stellt sich")),
    ("verluste-gains", "Verluste & Gains", (r"verlust", r"\bgain", r"pleite", r"\byolo\b", r"nachschuss", r"totalverlust")),
    ("maerkte", "Märkte", (r"markt", r"märkte", r"maerkte", r"aktie", r"börse", r"boerse", r"\bdax\b", r"nasdaq", r"earnings")),
]


def duration_seconds(raw: str) -> int:
    parts = [int(p) for p in raw.split(":") if p.isdigit()]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return 0


def assign_ressorts(episode: dict) -> list[str]:
    notes = plain_text(episode["description"])
    notes = re.split(r"Keine Anlageberatung", notes, maxsplit=1)[0]
    blob = f"{episode['title']} {notes}".lower()
    hits = [slug for slug, _name, keys in RESSORTS if any(re.search(key, blob) for key in keys)]
    return hits or ["maerkte"]


def ressort_name(slug: str) -> str:
    for item_slug, name, _keys in RESSORTS:
        if item_slug == slug:
            return name
    return slug


def excerpt(episode: dict, limit: int = 220) -> str:
    text = plain_text(episode["description"])
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"


OG_IMAGE = SITE + "/og.png"

PLATFORM_BRAND = {
    "Spotify": "#1ed760",
    "Apple Podcasts": "#d56cff",
    "YouTube": "#ff4d4d",
    "Amazon Music": "#46c3ff",
    "Deezer": "#a238ff",
    "Podimo": "#7c5cff",
    "Overcast": "#fc7e0f",
    "Castro": "#00b3a4",
    "Fountain": "#c084fc",
    "TuneIn": "#3ad0c8",
    "Pocket Casts": "#f43e37",
    "Castbox": "#f55b23",
    "Podcast Addict": "#f4842d",
    "iHeartRadio": "#c6002b",
    "Podcast Index": "#f5c518",
    "Podchaser": "#5b8cff",
    "Podverse": "#7aa2ff",
    "RSS": "#ff3fd1",
}

PLATFORM_ICON = {
    "Spotify": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm4.6 14.4a.7.7 0 0 1-1 .2 8.4 8.4 0 0 0-8.3-.8.7.7 0 1 1-.5-1.3 9.8 9.8 0 0 1 9.7 1 .7.7 0 0 1 .1.9zm1.2-2.7a.9.9 0 0 1-1.2.3 10.4 10.4 0 0 0-10.3-1 .9.9 0 1 1-.7-1.6 12.2 12.2 0 0 1 12 1.2.9.9 0 0 1 .2 1.1zm.1-2.8a1 1 0 0 1-1.4.3 12.6 12.6 0 0 0-12.4-1.1 1 1 0 1 1-.8-1.9 14.6 14.6 0 0 1 14.4 1.3 1 1 0 0 1 .2 1.4z"/></svg>',
    "Apple Podcasts": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a6 6 0 0 0-2.2 11.6V17a2.2 2.2 0 0 0 4.4 0v-2.4A6 6 0 0 0 12 3zm0 2.2a3.8 3.8 0 0 1 1.4 7.3V17a1.4 1.4 0 0 1-2.8 0v-4.5A3.8 3.8 0 0 1 12 5.2zM7.2 16.4a6.8 6.8 0 0 0 9.6 0 .8.8 0 1 1 1.1 1.1 8.4 8.4 0 0 1-11.8 0 .8.8 0 0 1 1.1-1.1z"/></svg>',
    "YouTube": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21.6 7.2a2.7 2.7 0 0 0-1.9-1.9C18 5 12 5 12 5s-6 0-7.7.3A2.7 2.7 0 0 0 2.4 7.2 28 28 0 0 0 2 12a28 28 0 0 0 .4 4.8 2.7 2.7 0 0 0 1.9 1.9C6 19 12 19 12 19s6 0 7.7-.3a2.7 2.7 0 0 0 1.9-1.9A28 28 0 0 0 22 12a28 28 0 0 0-.4-4.8zM10 15.2V8.8L15.5 12 10 15.2z"/></svg>',
    "Amazon Music": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 15.5c4.8 2.6 11.2 2.6 16 0 .5-.3 1 .3.6.7-2.2 2.2-6.2 3.4-8.6 3.4s-6.4-1.2-8.6-3.4c-.4-.4.1-1 .6-.7zM15.2 6.2v7.1c0 .4-.3.7-.7.6l-1.3-.3a.6.6 0 0 1-.5-.6V8.1L9.4 9v5.6c0 .4-.3.6-.7.6l-1.3-.2a.6.6 0 0 1-.5-.6V7.2c0-.3.2-.6.5-.6l7.2-1.2c.4-.1.6.2.6.8z"/></svg>',
    "Deezer": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 14h3v2H3zm0-3.5h3v2H3zM8 17h3v2H8zm0-3.5h3v2H8zm0-3.5h3v2H8zM13 17h3v2h-3zm0-3.5h3v2h-3zm0-3.5h3v2h-3zm0-3.5h3v2h-3zM18 17h3v2h-3zm0-3.5h3v2h-3zm0-3.5h3v2h-3zm0-3.5h3v2h-3zM18 3.5h3v2h-3z"/></svg>',
    "Podimo": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3.5h6.4A5.1 5.1 0 0 1 18.5 8.6 5.1 5.1 0 0 1 13.4 13.7H10.2V20.5H7V3.5zm3.2 3.1v4h3.1a2 2 0 0 0 0-4H10.2z"/></svg>',
    "Overcast": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8 14.4 9h6.6l-5.3 3.9 2 6.3L12 15.4 6.3 19.2l2-6.3L3 9h6.6L12 2.8z"/></svg>',
    "Castro": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v11a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 17.5v-11zM7 8v8h2.2l1.6-2.4L12.4 16H15V8h-2.2v4.6L11.2 10 9.6 12.6V8H7z"/></svg>',
    "Fountain": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3c2.8 3.4 4.2 5.6 4.2 7.4A4.2 4.2 0 0 1 12 14.6a4.2 4.2 0 0 1-4.2-4.2C7.8 8.6 9.2 6.4 12 3zM6 16.2c1.6.8 3.6 1.2 6 1.2s4.4-.4 6-1.2V19c-1.6.8-3.6 1.2-6 1.2s-4.4-.4-6-1.2v-2.8z"/></svg>',
    "TuneIn": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4a8 8 0 0 0-8 8h2a6 6 0 0 1 12 0h2a8 8 0 0 0-8-8zm0 4a4 4 0 0 0-4 4h2a2 2 0 0 1 4 0h2a4 4 0 0 0-4-4zm-1 6h2v6h-2z"/></svg>',
    "Pocket Casts": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 1 0 9 9h-2.2A6.8 6.8 0 1 1 12 5.2V3zm0 4.2A4.8 4.8 0 1 0 16.8 12H14.6A2.6 2.6 0 1 1 12 9.4V7.2z"/></svg>',
    "Castbox": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 6h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2zm2 3v7h10V9H7zm2 2h2v3H9zm4 0h2v3h-2z"/></svg>',
    "Podcast Addict": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a5 5 0 0 0-5 5v3a5 5 0 0 0 10 0V8a5 5 0 0 0-5-5zm-7 9h2a5 5 0 0 0 10 0h2a7 7 0 0 1-6 6.9V21h-2v-2.1A7 7 0 0 1 5 12z"/></svg>',
    "iHeartRadio": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-9.2A3.8 3.8 0 0 1 12 8a3.8 3.8 0 0 1 7 2.8C19 15.6 12 20 12 20z"/></svg>',
    "Podcast Index": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h14v2H5zm0 6h14v2H5zm0 6h9v2H5z"/></svg>',
    "Podchaser": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 4 7v10l8 4 8-4V7l-8-4zm0 2.2 5.5 2.7L12 10.6 6.5 7.9 12 5.2zM6 9.4l5 2.5v6.2l-5-2.5V9.4zm12 0v6.2l-5 2.5v-6.2l5-2.5z"/></svg>',
    "Podverse": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 1 0 .1 18A9 9 0 0 0 12 3zm0 2a7 7 0 0 1 6.3 4H14a3 3 0 0 0-3 2.2A3 3 0 0 0 8 9H5.7A7 7 0 0 1 12 5zm-7 7h2.2A3 3 0 0 0 11 14.8V19a7 7 0 0 1-6-7zm9 7v-4.2A3 3 0 0 0 16.8 12H19a7 7 0 0 1-6 7z"/></svg>',
    "RSS": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 17.5A1.5 1.5 0 1 1 4.5 16 1.5 1.5 0 0 1 6 17.5zM4 10.2v2.2A7.6 7.6 0 0 1 11.6 20h2.2A9.8 9.8 0 0 0 4 10.2zM4 4v2.2A13.8 13.8 0 0 1 17.8 20H20A16 16 0 0 0 4 4z"/></svg>',
}


def head(title: str, description: str, css_prefix: str, canonical: str, image: str = OG_IMAGE) -> str:
    font_prefix = css_prefix + "fonts/"
    desc = html.escape(description, quote=True)
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{html.escape(canonical, quote=True)}">
<meta name="theme-color" content="#07060a">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{SHOW_NAME}">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{html.escape(canonical, quote=True)}">
<meta property="og:image" content="{html.escape(image, quote=True)}">
<meta property="og:locale" content="de_DE">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title, quote=True)}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{html.escape(image, quote=True)}">
<link rel="icon" href="{css_prefix}assets/favicon.png" type="image/png">
<link rel="preload" href="{font_prefix}InstrumentSerif-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{font_prefix}Inter-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{font_prefix}JetBrainsMono-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{css_prefix}site.css" as="style">
<link rel="stylesheet" href="{css_prefix}site.css">
</head>
<body>
<a class="skip" href="#inhalt">Zum Inhalt</a>
"""


def topbar(prefix: str, search_prefix: str) -> str:
    return f"""<header class="topbar">
  <a class="brand" href="{prefix}index.html">
    <img src="{prefix}media/logo.jpg" alt="mauerstrassenwetten Podcast" width="32" height="32">
    <strong>mauerstrassenwetten Podcast</strong>
  </a>
  <div class="search">
    <input id="global-search" type="search" placeholder="Folge suchen" aria-label="Folge suchen" autocomplete="off" data-src="{search_prefix}episodes.json" data-index="{prefix}episoden/index.html">
    <div class="search-results" id="search-results" role="listbox"></div>
  </div>
</header>
"""


def footer(prefix: str) -> str:
    return f"""<footer class="footer">
  <p>Kontakt: <a href="mailto:{CONTACT}">{CONTACT}</a></p>
  <p><a href="{FEED_URL}">RSS-Feed</a> · <a href="{prefix}impressum.html">Impressum</a> · <a href="{prefix}datenschutzerklaerung.html">Datenschutzerklärung</a></p>
  <p>Keine Anlageberatung. Offizielles Format von r/mauerstrassenwetten.</p>
</footer>
<script src="{prefix}site.js" defer></script>
</body>
</html>
"""


def ticker(prefix: str) -> str:
    return (
        f'<div class="ticker" aria-label="US-Kurse">'
        f'<div class="ticker-track" id="quote-ticker"><span class="quote">Kurse werden geladen</span></div>'
        f'<p class="quote-stand" id="quote-stand" data-src="{prefix}data/quotes.json">Stand: … · verzögert</p>'
        f"</div>"
    )


def platform_row(compact: bool = False) -> str:
    cls = "listen compact" if compact else "listen"
    links = []
    for name, url in PLATFORMS:
        brand = PLATFORM_BRAND.get(name, "#ff3fd1")
        icon = PLATFORM_ICON.get(name, "")
        links.append(
            f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer" style="--brand:{brand}">'
            f"{icon}<span>{html.escape(name)}</span></a>"
        )
    return f'<div class="{cls}">{"".join(links)}</div>'


def year_chart(episodes: list[dict]) -> str:
    counts = Counter(ep["published"].astimezone(BERLIN).year for ep in episodes)
    years = sorted(counts)
    if not years:
        return ""
    max_count = max(counts.values())
    width, height = 420, 150
    gap = 8
    bar_w = max(12, int((width - 20) / max(1, len(years)) - gap))
    bars = []
    for i, year in enumerate(years):
        h = int((counts[year] / max_count) * 100)
        x = 16 + i * (bar_w + gap)
        y = 118 - h
        bars.append(f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" fill="#ffd60a"></rect>')
        bars.append(f'<text x="{x}" y="138">{year}</text>')
        bars.append(f'<text x="{x}" y="{y - 4}">{counts[year]}</text>')
    return f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-label="Folgen pro Jahr">{"".join(bars)}</svg>'


def cache_cover(url: str) -> str:
    dest = ROOT / "media" / "cover.jpg"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 msw-podcast-preview"})
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
        from PIL import Image
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        image.thumbnail((800, 800))
        image.save(dest, "JPEG", quality=82, optimize=True)
        return "media/cover.jpg"
    except Exception as exc:  # noqa: BLE001 - Cover darf remote bleiben
        print(f"Cover nicht lokal gespeichert: {exc}", file=sys.stderr)
        return url


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def recap_banner(episodes: list[dict]) -> str:
    from build_best_of_2026 import GUESTS, YEAR, duration_seconds as _duration
    from build_episodes import BERLIN

    year_eps = [ep for ep in episodes if ep["published"].astimezone(BERLIN).year == YEAR]
    hours = round(sum(_duration(ep["duration"]) for ep in year_eps) / 3600)
    return f"""<a class="recap-banner reveal" href="best-of-2026/index.html">
    <span class="kicker">Jahresrückblick</span>
    <strong>Jahresrückblick {YEAR}</strong>
    <span>Jetzt als Video · {len(year_eps)} Folgen, {hours} Stunden, {len(GUESTS)} Gäste →</span>
  </a>"""


def render_home(episodes: list[dict], show_image: str, cover_src: str) -> str:
    latest = episodes[0]
    grid = episodes[1:4]
    total_seconds = sum(duration_seconds(ep["duration"]) for ep in episodes)
    hours = total_seconds / 3600
    avg_min = (total_seconds / max(1, len(episodes))) / 60
    oldest = min(ep["published"] for ep in episodes)
    newest = max(ep["published"] for ep in episodes)
    weeks = max(1, int((newest - oldest).days / 7))

    cards = []
    for episode in grid:
        cards.append(
            f"""<a class="news-card" href="episoden/{html.escape(episode['slug'], quote=True)}/index.html">
  <span class="kicker">#{html.escape(episode['label'] or '')}</span>
  <h3>{html.escape(episode['title'])}</h3>
  <p>{html.escape(excerpt(episode, 120))}</p>
  <span class="meta">{html.escape(german_date(episode['published']))} · {html.escape(format_duration(episode['duration']))}</span>
</a>"""
        )

    return (
        head("mauerstrassenwetten Podcast", "Jeden Donnerstag: Märkte, Hebel und die Mauerstraße. Ungefiltert.", "", SITE + "/")
        + topbar("", "")
        + ticker("")
        + f"""<main class="wrap" id="inhalt">
  <section class="hero reveal">
    <div>
      <p class="wordmark">mauerstrassenwetten Podcast</p>
      <h1>Die Mauerstraße,<br><em>jeden Donnerstag.</em></h1>
      <p class="lede">Märkte, Hebel und Community. Ungefiltert, auf Deutsch, ohne Anlageberatung.</p>
      <div class="latest">
        <p class="kicker">Neueste Folge</p>
        <h2>{html.escape(latest['title'])}</h2>
        <p class="meta">{html.escape(german_date(latest['published']))} · {html.escape(format_duration(latest['duration']))}</p>
        <p class="excerpt">{html.escape(excerpt(latest))}</p>
      </div>
      <div class="actions">
        <a class="btn primary" href="https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe" target="_blank" rel="noopener noreferrer">Spotify</a>
        <a class="btn" href="https://podcasts.apple.com/de/podcast/mauerstrassenwetten-podcast/id1572657389" target="_blank" rel="noopener noreferrer">Apple Podcasts</a>
        <a class="btn" href="https://www.youtube.com/channel/UCKLsFpd0BHsOrMY_cb8tZLA" target="_blank" rel="noopener noreferrer">YouTube</a>
        <a class="btn" href="episoden/{html.escape(latest['slug'], quote=True)}/index.html">Zur Folge</a>
      </div>
      <div class="player-card">
        <audio controls preload="none" src="{html.escape(latest['audio'], quote=True)}">Audio nicht verfügbar.</audio>
      </div>
    </div>
    <figure class="cover">
      <img src="{html.escape(cover_src, quote=True)}" alt="Cover der aktuellen Folge" width="640" height="640" fetchpriority="high">
    </figure>
  </section>

  {recap_banner(episodes)}

  <section class="section reveal" id="hoeren">
    <div class="section-head"><h2>Hören auf</h2></div>
    {platform_row()}
  </section>

  <section class="section reveal" id="podcast-stats">
    <div class="section-head"><h2>Podcast</h2></div>
    <div class="stat-grid">
      <article class="card"><div class="label">Folgen</div><div class="value" data-count="{len(episodes)}">0</div></article>
      <article class="card"><div class="label">Stunden</div><div class="value" data-count="{hours:.1f}" data-decimals="1">0</div></article>
      <article class="card"><div class="label">Ø Länge</div><div class="value" data-count="{avg_min:.0f}" data-suffix=" Min">0</div></article>
      {spotify_stats_html()}
    </div>
  </section>

  <section class="section reveal">
    <div class="section-head"><h2>Weitere Folgen</h2><a href="episoden/index.html">Alle Episoden</a></div>
    <div class="news-grid">{''.join(cards)}</div>
  </section>

  <section class="music reveal">
    <div>
      <p class="kicker">MSW Musik</p>
      <h2>Grün bei Schließung</h2>
      <p class="excerpt">Die Hymne für jeden grünen Depot Tag.</p>
      <div class="actions">
        <a class="btn primary" href="https://open.spotify.com/track/6GSvFtSczYIrEON5sxuQ1K" target="_blank" rel="noopener noreferrer">Spotify</a>
        <a class="btn" href="https://music.apple.com/de/album/gr%C3%BCn-bei-schlie%C3%9Fung/6817122887?i=6817122888" target="_blank" rel="noopener noreferrer">Apple Music</a>
      </div>
    </div>
    <div class="tagrow">
      <a class="tag" href="https://open.spotify.com/artist/68SB9lo98IauZxugk7CCTY" target="_blank" rel="noopener noreferrer">Spotify · monchella420</a>
      <a class="tag" href="https://music.apple.com/de/artist/monchella420/1759540379" target="_blank" rel="noopener noreferrer">Apple Music · monchella420</a>
    </div>
    <div class="spotify-embed">
      <iframe title="Grün bei Schließung von monchella420 auf Spotify" src="https://open.spotify.com/embed/track/6GSvFtSczYIrEON5sxuQ1K?utm_source=generator&amp;theme=0" width="100%" height="152" loading="lazy" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" allowfullscreen></iframe>
    </div>
  </section>
</main>
"""
        + footer("")
    )


def table_rows(episodes: list[dict], href_prefix: str) -> str:
    rows = []
    for episode in episodes:
        tags = " ".join(episode["ressorts"])
        rows.append(
            "<tr data-ressorts=\"{tags}\">"
            "<td class=\"num\" data-sort=\"{sort}\">{label}</td>"
            "<td class=\"num\" data-sort=\"{date}\">{date_h}</td>"
            "<td><a href=\"{href}\">{title}</a></td>"
            "<td class=\"num\" data-sort=\"{dur}\">{dur_h}</td>"
            "</tr>".format(
                tags=html.escape(tags, quote=True),
                sort=html.escape(episode["label"] or "", quote=True),
                label=html.escape(episode["label"] or "–"),
                date=episode["published"].strftime("%Y-%m-%d"),
                date_h=html.escape(german_date(episode["published"])),
                href=html.escape(href_prefix + episode["slug"] + "/index.html", quote=True),
                title=html.escape(episode["title"]),
                dur=f"{duration_seconds(episode['duration']):06d}",
                dur_h=html.escape(format_duration(episode["duration"])),
            )
        )
    return "\n".join(rows)


def render_index(episodes: list[dict]) -> str:
    options = "".join(f'<option value="{slug}">{html.escape(name)}</option>' for slug, name, _k in RESSORTS)
    return (
        head("Alle Episoden · mauerstrassenwetten Podcast", "Alle Folgen vom mauerstrassenwetten Podcast, neueste zuerst.", "../", SITE + "/episoden/")
        + topbar("../", "../")
        + f"""<main class="wrap" id="inhalt">
  <p class="kicker">Daten</p>
  <h1>Alle Episoden</h1>
  <p class="meta">{len(episodes)} Folgen · Spaltenkopf klicken zum Sortieren · <a href="../best-of-2026/index.html">Jahresrückblick 2026</a></p>
  <div class="filters">
    <input id="table-filter" type="search" placeholder="Filtern nach Titel, Nummer, Datum">
    <select id="table-ressort"><option value="">Alle Ressorts</option>{options}</select>
  </div>
  <div class="table-wrap">
    <table id="episode-table">
      <thead><tr><th class="num">Nr.</th><th>Datum</th><th>Titel</th><th class="num">Dauer</th></tr></thead>
      <tbody>
      {table_rows(episodes, "")}
      </tbody>
    </table>
  </div>
</main>
"""
        + footer("../")
    )


def render_ressort(slug: str, name: str, episodes: list[dict]) -> str:
    members = [ep for ep in episodes if slug in ep["ressorts"]]
    return (
        head(f"{name} · mauerstrassenwetten Podcast", f"Folgen im Ressort {name}.", "../../", f"{SITE}/ressorts/{slug}/")
        + topbar("../../", "../../")
        + f"""<main class="wrap" id="inhalt">
  <p class="kicker">Ressort</p>
  <h1>{html.escape(name)}</h1>
  <p class="meta">{len(members)} Folgen</p>
  <div class="table-wrap">
    <table>
      <thead><tr><th class="num">Nr.</th><th>Datum</th><th>Titel</th><th class="num">Dauer</th></tr></thead>
      <tbody>
      {table_rows(members, "../../episoden/")}
      </tbody>
    </table>
  </div>
</main>
"""
        + footer("../../")
    )


def render_episode(episode: dict, episodes: list[dict]) -> str:
    tags = "".join(
        f'<a class="tag" href="../../ressorts/{slug}/index.html">{html.escape(ressort_name(slug))}</a>'
        for slug in episode["ressorts"]
    )
    notes = sanitize(episode["description"]) or "<p>Keine Shownotes.</p>"
    transcript = load_transcript(episode["slug"])
    transcript_html = ""
    transcript_text = ""
    if transcript:
        rendered, transcript_text = render_transcript(transcript)
        transcript_html = rendered
    canonical = f"{SITE}/episoden/{episode['slug']}/"
    schema = {
        "@context": "https://schema.org",
        "@type": "PodcastEpisode",
        "name": episode["title"],
        "url": canonical,
        "datePublished": episode["published"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "description": plain_text(episode["description"]),
        "image": episode.get("image") or OG_IMAGE,
        "partOfSeries": {"@type": "PodcastSeries", "name": SHOW_NAME, "url": SITE + "/"},
        "associatedMedia": {
            "@type": "AudioObject",
            "contentUrl": episode["audio"],
            "encodingFormat": "audio/mpeg",
        },
    }
    if episode.get("label"):
        schema["episodeNumber"] = episode["label"]
    if transcript_text:
        schema["transcript"] = transcript_text
    schema_json = json.dumps(schema, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    primary = episode["ressorts"][0]
    related = [ep for ep in episodes if ep["slug"] != episode["slug"] and primary in ep["ressorts"]][:6]
    related_html = "".join(
        f'<a href="../{html.escape(ep["slug"], quote=True)}/index.html">{html.escape(ep["title"])}</a>'
        for ep in related
    ) or "<p>Keine verwandten Folgen.</p>"
    return (
        head(
            f"{episode['title']} · mauerstrassenwetten Podcast",
            excerpt(episode, 155),
            "../../",
            canonical,
            episode.get("image") or OG_IMAGE,
        )
        + topbar("../../", "../../")
        + f"""<main class="wrap" id="inhalt">
  <p class="kicker">Folge</p>
  <h1>{html.escape(episode['title'])}</h1>
  <div class="ep-head">
    <div><span class="label">Nr.</span>{html.escape(episode['label'] or '–')}</div>
    <div><span class="label">Datum</span>{html.escape(german_date(episode['published']))}</div>
    <div><span class="label">Dauer</span>{html.escape(format_duration(episode['duration']))}</div>
    <div><span class="label">Ressort</span><div class="tagrow">{tags}</div></div>
  </div>
  <div class="actions">
    <a class="btn primary" href="https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe" target="_blank" rel="noopener noreferrer">Auf Spotify hören</a>
    <a class="btn" href="../../episoden/index.html">Alle Episoden</a>
  </div>
  <div class="player-card" style="margin-top:14px">
    <audio controls preload="none" src="{html.escape(episode['audio'], quote=True)}">Audio nicht verfügbar.</audio>
  </div>
  <div class="listen-block compact-block">
    <p class="kicker">Hören auf</p>
    {platform_row(True)}
  </div>
  <hr class="rule">
  <p class="kicker">Shownotes</p>
  <div class="shownotes">{notes}</div>
  {transcript_html}
  <hr class="rule">
  <p class="kicker">Verwandt · {html.escape(ressort_name(primary))}</p>
  <div class="related">{related_html}</div>
</main>
<script type="application/ld+json">{schema_json}</script>
"""
        + footer("../../")
    )


def render_sitemap(episodes: list[dict]) -> str:
    latest = iso_date(episodes[0]["published"]) if episodes else ""
    urls = [(f"{SITE}/", latest), (f"{SITE}/episoden/", latest), (f"{SITE}/best-of-2026/", latest)]
    for slug, _name, _keys in RESSORTS:
        urls.append((f"{SITE}/ressorts/{slug}/", latest))
    for episode in episodes:
        urls.append((f"{SITE}/episoden/{episode['slug']}/", iso_date(episode["published"])))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod in urls:
        lines.append("  <url>")
        lines.append(f"    <loc>{html.escape(loc)}</loc>")
        lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    show_image, episodes = load_episodes(fetch_feed())
    if not episodes:
        print("Keine Episoden.", file=sys.stderr)
        return 1
    for episode in episodes:
        episode["ressorts"] = assign_ressorts(episode)

    for name in ("episoden", "ressorts"):
        path = ROOT / name
        if path.exists():
            shutil.rmtree(path)

    search = [
        {"title": ep["title"], "href": f"episoden/{ep['slug']}/index.html"}
        for ep in episodes
    ]
    write(ROOT / "episodes.json", json.dumps(search, ensure_ascii=False))
    cover_src = cache_cover(episodes[0].get("image") or show_image)
    write(ROOT / "index.html", render_home(episodes, show_image, cover_src))
    write(ROOT / "episoden" / "index.html", render_index(episodes))
    for episode in episodes:
        write(ROOT / "episoden" / episode["slug"] / "index.html", render_episode(episode, episodes))
    for slug, name, _keys in RESSORTS:
        write(ROOT / "ressorts" / slug / "index.html", render_ressort(slug, name, episodes))
    write(ROOT / "sitemap.xml", render_sitemap(episodes))
    from build_best_of_2026 import write_recap

    write_recap(episodes)
    write(
        ROOT / "robots.txt",
        "User-agent: *\nAllow: /\nSitemap: https://aep-sudo.github.io/msw-podcast/sitemap.xml\n",
    )

    counts = {name: sum(1 for ep in episodes if slug in ep["ressorts"]) for slug, name, _k in RESSORTS}
    print(f"Seiten erzeugt: {len(episodes)} Folgen")
    for name, count in counts.items():
        print(f"  {name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
