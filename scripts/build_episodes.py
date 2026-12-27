#!/usr/bin/env python3
"""Erzeugt Episodenseiten, Episodenliste, Sitemap und robots.txt aus dem RSS-Feed."""

from __future__ import annotations

import gzip
import html
import json
import re
import shutil
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

FEED_URL = "https://anchor.fm/s/11b8b0d28/podcast/rss"
SITE = "https://aep-sudo.github.io/msw-podcast"
SHOW_NAME = "mauerstrassenwetten Podcast"
BERLIN = ZoneInfo("Europe/Berlin")

ROOT = Path(__file__).resolve().parents[1]
EPISODES_DIR = ROOT / "episoden"
TRANSCRIPTS_DIR = ROOT / "transkripte"

ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"

MONTHS = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)

ALLOWED_TAGS = {"p", "br", "a", "b", "strong", "i", "em", "ul", "ol", "li"}
VOID_TAGS = {"br"}

TITLE_RE = re.compile(
    r"^\s*(RE\s+)?#?\s*(\d+(?:\.\d+)?)\s*[|.:\-]?\s*(.*)$",
    re.IGNORECASE,
)

PLATFORMS = [
    ("Spotify", "https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe", "#1ed760",
     "M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"),
    ("Apple Podcasts", "https://podcasts.apple.com/de/podcast/mauerstrassenwetten-podcast/id6849402416", "#b150e2",
     "M12 1a9 9 0 0 0-3.4 17.33l.3-1.97A7.2 7.2 0 1 1 15.1 16.36l.3 1.97A9 9 0 0 0 12 1zm0 3.6a5.4 5.4 0 0 0-2.9 9.96l.33-2.12a3.6 3.6 0 1 1 5.14 0l.33 2.12A5.4 5.4 0 0 0 12 4.6zm0 4a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6zm0 4.8c-1 0-1.8.5-1.8 1.4l.7 7.2c.1.6.5 1 1.1 1s1-.4 1.1-1l.7-7.2c0-.9-.8-1.4-1.8-1.4z"),
    ("YouTube", "https://www.youtube.com/channel/UCKLsFpd0BHsOrMY_cb8tZLA", "#ff0033",
     "M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.6 12 3.6 12 3.6s-7.5 0-9.4.5A3 3 0 0 0 .5 6.2 31 31 0 0 0 0 12a31 31 0 0 0 .5 5.8 3 3 0 0 0 2.1 2.1c1.9.5 9.4.5 9.4.5s7.5 0 9.4-.5a3 3 0 0 0 2.1-2.1A31 31 0 0 0 24 12a31 31 0 0 0-.5-5.8zM9.6 15.6V8.4l6.3 3.6z"),
    ("Amazon Music", "https://music.amazon.de/podcasts/e2310931-097e-4c97-8c76-6b1a92ccd970", "#25d1da",
     "M9 4v10.6A3.5 3.5 0 1 0 11 17.7V8.3l8-1.8v6.1a3.5 3.5 0 1 0 2 3.1V2zM2.5 19.2c4.6 3 13.4 3.4 19-.3.4-.3.1-.8-.3-.6-5.4 2.4-12.6 2.2-18.3.3-.4-.1-.7.4-.4.6z"),
    ("Deezer", "https://www.deezer.com/show/1003912842", "#a238ff",
     "M2 17h4v2H2zm5 0h4v2H7zm5 0h4v2h-4zm5 0h5v2h-5zm0-3h5v2h-5zm-5 0h4v2h-4zm-5 0h4v2H7zm10-3h5v2h-5zm-5 0h4v2h-4zm5-3h5v2h-5zm0-3h5v2h-5z"),
    ("Podimo", "https://podimo.com/de/shows/mauerstrassenwetten-podcast", "#7c5cff",
     "M7 3.5h6.4A5.1 5.1 0 0 1 18.5 8.6 5.1 5.1 0 0 1 13.4 13.7H10.2V20.5H7V3.5zm3.2 3.1v4h3.1a2 2 0 0 0 0-4H10.2z"),
    ("Overcast", "https://overcast.fm/itunes6849402416", "#fc7e0f",
     "M12 3a9 9 0 1 0 9 9h-2.4A6.6 6.6 0 1 1 12 5.4V3zm0 4.2A4.8 4.8 0 1 0 16.8 12H14.4A2.4 2.4 0 1 1 12 9.6V7.2zM11 11h2v6h-2z"),
    ("Castro", "https://castro.fm/podcast/9a6c4aba-e215-425c-9b1b-39e260f2de70", "#00b3a4",
     "M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v11a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 17.5v-11zM7 8v8h2.2l1.6-2.4L12.4 16H15V8h-2.2v4.6L11.2 10 9.6 12.6V8H7z"),
    ("Fountain", "https://fountain.fm/show/L9A1EAfxJ4K1Oo84wwXT", "#c084fc",
     "M12 3c2.8 3.4 4.2 5.6 4.2 7.4A4.2 4.2 0 0 1 12 14.6a4.2 4.2 0 0 1-4.2-4.2C7.8 8.6 9.2 6.4 12 3zM6 16.2c1.6.8 3.6 1.2 6 1.2s4.4-.4 6-1.2V19c-1.6.8-3.6 1.2-6 1.2s-4.4-.4-6-1.2v-2.8z"),
    ("TuneIn", "https://tunein.com/radio/p4885604", "#14d8cc",
     "M3 4h18a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zm2 4v2h3v6h2v-6h3V8zm10 0v8h4V8z"),
    ("Pocket Casts", "https://pca.st/itunes/6849402416", "#f43e37",
     "M12 0a12 12 0 1 0 0 24 12 12 0 0 0 0-24zm0 4.5a7.5 7.5 0 0 1 7.5 7.5h-2.4A5.1 5.1 0 1 0 12 17.1v2.4A7.5 7.5 0 0 1 12 4.5zm0 4a3.5 3.5 0 0 1 3.5 3.5h-1.9A1.6 1.6 0 1 0 12 13.6v1.9A3.5 3.5 0 0 1 12 8.5z"),
    ("Castbox", "https://castbox.fm/channel/id7538725", "#f55b23",
     "M12 2 3 7v10l9 5 9-5V7zm-1 14H9V9h2zm4 0h-2V6h2z"),
    ("Podcast Addict", "https://podcastaddict.com/podcast/mauerstrassenwetten-podcast/7450861", "#f4842d",
     "M12 2a10 10 0 0 0-10 10v6a3 3 0 0 0 3 3h2v-8H4.1v-1a7.9 7.9 0 0 1 15.8 0v1H17v8h2a3 3 0 0 0 3-3v-6A10 10 0 0 0 12 2z"),
    ("iHeartRadio", "https://www.iheart.com/podcast/269-mauerstrassenwetten-podcas-352809888/", "#c6002b",
     "M12 21s-7.5-4.6-9.6-9.3C.9 8.2 3 4.5 6.6 4.5c2.1 0 3.6 1.2 5.4 3 1.8-1.8 3.3-3 5.4-3 3.6 0 5.7 3.7 4.2 7.2C19.5 16.4 12 21 12 21z"),
    ("Podcast Index", "https://podcastindex.org/podcast/8164726", "#e90000",
     "M10.5 3a7.5 7.5 0 0 1 6 12l5 5-1.5 1.5-5-5A7.5 7.5 0 1 1 10.5 3zm0 2.2a5.3 5.3 0 1 0 0 10.6 5.3 5.3 0 0 0 0-10.6z"),
    ("RSS-Feed", "https://anchor.fm/s/11b8b0d28/podcast/rss", "#ffa500",
     "M4 4.5v2.8A12.7 12.7 0 0 1 16.7 20h2.8A15.5 15.5 0 0 0 4 4.5zm0 5.6v2.8a7.1 7.1 0 0 1 7.1 7.1h2.8A9.9 9.9 0 0 0 4 10.1zM6.2 15.6a2.2 2.2 0 1 0 0 4.4 2.2 2.2 0 0 0 0-4.4z"),
]


class Sanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag not in ALLOWED_TAGS:
            return
        if tag == "a":
            href = ""
            for key, value in attrs:
                if key.lower() == "href" and value:
                    href = value.strip()
            if not re.match(r"^(https?://|mailto:)", href, re.IGNORECASE):
                return
            self.parts.append(
                f'<a href="{html.escape(href, quote=True)}" target="_blank" rel="noopener noreferrer">'
            )
            self.stack.append(tag)
            return
        if tag in VOID_TAGS:
            self.parts.append(f"<{tag}>")
            return
        self.parts.append(f"<{tag}>")
        self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in VOID_TAGS or tag not in ALLOWED_TAGS:
            return
        if tag in self.stack:
            while self.stack:
                open_tag = self.stack.pop()
                self.parts.append(f"</{open_tag}>")
                if open_tag == tag:
                    break

    def handle_data(self, data: str) -> None:
        self.parts.append(html.escape(data, quote=False))

    def close(self) -> None:
        super().close()
        while self.stack:
            self.parts.append(f"</{self.stack.pop()}>")


def sanitize(raw: str) -> str:
    parser = Sanitizer()
    parser.feed(raw or "")
    parser.close()
    return "".join(parser.parts).strip()


def plain_text(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def meta_description(raw: str, limit: int = 155) -> str:
    text = plain_text(raw)
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:")
    return (cut or text[: limit - 1]) + "…"


def slugify(value: str) -> str:
    table = str.maketrans({
        "ä": "ae", "ö": "oe", "ü": "ue",
        "Ä": "ae", "Ö": "oe", "Ü": "ue",
        "ß": "ss",
    })
    value = value.translate(table).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def parse_title(title: str) -> tuple[str, str, str]:
    match = TITLE_RE.match(title or "")
    if not match:
        return "", "", title
    reissue, number, rest = match.group(1), match.group(2), match.group(3).strip()
    label = number
    prefix = number.replace(".", "-")
    if reissue:
        label = f"RE {number}"
        prefix = f"re-{prefix}"
    return prefix, label, rest or title


def german_date(dt: datetime) -> str:
    local = dt.astimezone(BERLIN)
    return f"{local.day}. {MONTHS[local.month - 1]} {local.year}"


def iso_date(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def format_duration(raw: str) -> str:
    parts = [int(p) for p in raw.split(":") if p.isdigit() or p.isdecimal()]
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours, minutes, seconds = 0, parts[0], parts[1]
    else:
        return raw
    if hours:
        return f"{hours} Std. {minutes} Min."
    if minutes and seconds:
        return f"{minutes} Min. {seconds} Sek."
    if minutes:
        return f"{minutes} Min."
    return f"{seconds} Sek."


def iso_duration(raw: str) -> str:
    parts = [int(p) for p in raw.split(":") if p.isdigit() or p.isdecimal()]
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours, minutes, seconds = 0, parts[0], parts[1]
    else:
        return ""
    out = "PT"
    if hours:
        out += f"{hours}H"
    if minutes:
        out += f"{minutes}M"
    if seconds or out == "PT":
        out += f"{seconds}S"
    return out


def _decode_feed(raw: bytes, encoding: str | None) -> bytes:
    if encoding == "gzip":
        return gzip.decompress(raw)
    if encoding == "deflate":
        return zlib.decompress(raw)
    return raw


def _download_feed(encoding: str) -> bytes:
    req = urllib.request.Request(
        FEED_URL,
        headers={
            "User-Agent": "msw-podcast-episode-build/1.0",
            "Accept-Encoding": encoding,
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=90) as response:
        return _decode_feed(response.read(), response.headers.get("Content-Encoding"))


def _newest_pubdate(feed: bytes) -> datetime:
    root = ET.fromstring(feed)
    newest = datetime.min.replace(tzinfo=timezone.utc)
    for item in root.findall("./channel/item"):
        raw = text_of(item, "pubDate")
        if not raw:
            continue
        published = parsedate_to_datetime(raw)
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published > newest:
            newest = published
    return newest


def fetch_feed() -> bytes:
    """Liest den RSS-Feed und nimmt die frischere CDN-Variante, falls eine Kodierung veraltet ist."""
    feeds: list[bytes] = []
    errors: list[str] = []
    for encoding in ("identity", "gzip"):
        try:
            feeds.append(_download_feed(encoding))
        except Exception as exc:  # noqa: BLE001 - eine Kodierung darf ausfallen
            errors.append(f"{encoding}: {exc}")
    if not feeds:
        raise SystemExit("RSS-Feed nicht erreichbar: " + "; ".join(errors))
    return max(feeds, key=_newest_pubdate)


def text_of(item: ET.Element, tag: str) -> str:
    node = item.find(tag)
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def load_episodes(feed: bytes) -> tuple[str, list[dict]]:
    root = ET.fromstring(feed)
    channel = root.find("channel")
    if channel is None:
        raise SystemExit("RSS-Feed ohne channel")
    show_image_node = channel.find(f"{ITUNES}image")
    show_image = show_image_node.get("href") if show_image_node is not None else f"{SITE}/assets/logo.jpg"

    episodes: list[dict] = []
    used: set[str] = set()
    for item in channel.findall("item"):
        title = text_of(item, "title")
        guid = text_of(item, "guid") or title
        enclosure = item.find("enclosure")
        audio = enclosure.get("url") if enclosure is not None else ""
        if not title or not audio:
            continue
        pub_raw = text_of(item, "pubDate")
        published = parsedate_to_datetime(pub_raw) if pub_raw else datetime.now(timezone.utc)
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        description = text_of(item, "description") or text_of(item, f"{CONTENT}encoded")
        duration = text_of(item, f"{ITUNES}duration")
        image_node = item.find(f"{ITUNES}image")
        image = image_node.get("href") if image_node is not None and image_node.get("href") else show_image
        prefix, label, rest = parse_title(title)
        base = slugify(rest) or "folge"
        slug = f"{prefix}-{base}" if prefix else base
        slug = slug[:90].strip("-")
        if slug in used:
            slug = f"{slug}-{slugify(guid)[:8]}"
        used.add(slug)
        episodes.append({
            "title": title,
            "label": label,
            "slug": slug,
            "guid": guid,
            "published": published,
            "duration": duration,
            "description": description,
            "audio": audio,
            "image": image,
        })

    episodes.sort(key=lambda ep: ep["published"], reverse=True)
    return show_image, episodes


def head_common(title: str, description: str, canonical: str, image: str, asset_prefix: str) -> str:
    desc = html.escape(description, quote=True)
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{html.escape(canonical, quote=True)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="de_DE">
<meta property="og:site_name" content="{SHOW_NAME}">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{html.escape(canonical, quote=True)}">
<meta property="og:image" content="{html.escape(image, quote=True)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title, quote=True)}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{html.escape(image, quote=True)}">
<meta name="theme-color" content="#0c0912">
<link rel="icon" href="{asset_prefix}assets/favicon.png" type="image/png">
<link rel="preconnect" href="https://api.fontshare.com" crossorigin>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://api.fontshare.com/v2/css?f[]=satoshi@500,700&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{asset_prefix}style.css">
<link rel="stylesheet" href="{asset_prefix}episoden.css">
</head>
"""


def background() -> str:
    return """<body>

<div class="bg" aria-hidden="true">
  <div class="bg-grid"></div>
  <div class="bg-glow bg-glow-a"></div>
  <div class="bg-glow bg-glow-b"></div>
  <div class="bg-noise"></div>
</div>
"""


def footer(asset_prefix: str) -> str:
    return f"""  <footer class="foot">
    <p class="disclaimer">Keine Anlageberatung. Alles hier ist Unterhaltung und persönliche Meinung. Wer nach dem Podcast YOLO geht, macht das auf eigene Rechnung.</p>
    <p class="legal">
      <a href="{SITE}/impressum.html">Impressum</a>
      <span class="sep" aria-hidden="true">·</span>
      <a href="{SITE}/datenschutzerklaerung.html">Datenschutzerklärung</a>
    </p>
    <p class="colophon">Offizielles Format von r/mauerstrassenwetten. Nicht von Reddit Inc. autorisiert oder betrieben.</p>
  </footer>
"""


def platform_buttons() -> str:
    rows = []
    for name, url, brand, path in PLATFORMS:
        rows.append(
            f'      <a class="link link-mini" style="--brand:{brand}" href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">\n'
            f'        <span class="link-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="{path}"/></svg></span>\n'
            f'        <span class="link-text"><span class="link-title">{html.escape(name)}</span></span>\n'
            f"      </a>"
        )
    return "\n".join(rows)


def load_transcript(slug: str) -> dict | None:
    path = TRANSCRIPTS_DIR / f"{slug}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    segments = data.get("segments")
    if not isinstance(segments, list) or not segments:
        return None
    return data


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def transcript_paragraphs(segments: list[dict]) -> list[tuple[float, str]]:
    paragraphs: list[tuple[float, str]] = []
    buf: list[str] = []
    start: float | None = None
    last_break = 0.0
    for segment in segments:
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        seg_start = float(segment.get("start") or 0.0)
        seg_end = float(segment.get("end") or seg_start)
        if start is None:
            start = seg_start
        buf.append(text)
        if seg_end - start >= 42 or (seg_end - last_break >= 180 and seg_end - start >= 20):
            paragraphs.append((start, " ".join(buf)))
            last_break = seg_end
            buf = []
            start = None
    if buf and start is not None:
        paragraphs.append((start, " ".join(buf)))
    return paragraphs


def render_transcript(data: dict) -> tuple[str, str]:
    paragraphs = transcript_paragraphs(data["segments"])
    full_text = " ".join(text for _, text in paragraphs)
    blocks = []
    next_stamp = 0.0
    for start, text in paragraphs:
        stamp = ""
        if start >= next_stamp:
            stamp = f'<span class="transcript-time">{html.escape(format_timestamp(start))}</span> '
            next_stamp = start + 180
        blocks.append(f'    <p id="t{int(start)}">{stamp}{html.escape(text)}</p>')
    section = (
        '  <details class="transcript">\n'
        '    <summary><span class="prompt">$</span> Transkript</summary>\n'
        '    <p class="transcript-note">Automatisch erstellt, kann Fehler enthalten.</p>\n'
        + "\n".join(blocks)
        + "\n  </details>\n"
    )
    return section, full_text


def pager_link(episode: dict | None, direction: str, href_prefix: str) -> str:
    if episode is None:
        return f'<span><span class="dir">{direction}</span><span class="name">Keine weitere Folge</span></span>'
    return (
        f'<a href="{href_prefix}{html.escape(episode["slug"], quote=True)}/">'
        f'<span class="dir">{direction}</span>'
        f'<span class="name">{html.escape(episode["title"])}</span></a>'
    )


def render_episode(episode: dict, newer: dict | None, older: dict | None) -> str:
    canonical = f"{SITE}/episoden/{episode['slug']}/"
    page_title = f"{episode['title']} – {SHOW_NAME}"
    description = meta_description(episode["description"])
    notes = sanitize(episode["description"]) or "<p>Für diese Folge liegen keine Shownotes vor.</p>"
    published_iso = episode["published"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    duration_iso = iso_duration(episode["duration"])
    schema = {
        "@context": "https://schema.org",
        "@type": "PodcastEpisode",
        "name": episode["title"],
        "url": canonical,
        "datePublished": published_iso,
        "description": plain_text(episode["description"]),
        "image": episode["image"],
        "partOfSeries": {
            "@type": "PodcastSeries",
            "name": SHOW_NAME,
            "url": f"{SITE}/",
        },
        "associatedMedia": {
            "@type": "AudioObject",
            "contentUrl": episode["audio"],
            "encodingFormat": "audio/mpeg",
        },
    }
    if episode["label"]:
        schema["episodeNumber"] = episode["label"]
    if duration_iso:
        schema["timeRequired"] = duration_iso
        schema["associatedMedia"]["duration"] = duration_iso
    transcript = load_transcript(episode["slug"])
    transcript_html = ""
    if transcript:
        rendered, transcript_text = render_transcript(transcript)
        transcript_html = "\n" + rendered
        schema["transcript"] = transcript_text
    schema_json = json.dumps(schema, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    kicker = f"Folge {episode['label']}" if episode["label"] else "Folge"
    return (
        head_common(page_title, description, canonical, episode["image"], "../../")
        + background()
        + f"""
<main class="wrap wrap-episode">
  <p class="ep-nav"><a href="../../">Startseite</a><span class="sep" aria-hidden="true">·</span><a href="../">Alle Episoden</a></p>

  <header>
    <p class="ep-kicker"><span class="prompt">$</span> {html.escape(kicker)}</p>
    <h1 class="ep-title">{html.escape(episode["title"])}</h1>
    <p class="ep-meta">{html.escape(german_date(episode["published"]))} · {html.escape(format_duration(episode["duration"]))}</p>
  </header>

  <div class="player">
    <audio controls preload="none" src="{html.escape(episode["audio"], quote=True)}">
      Dein Browser kann diese Folge nicht direkt abspielen.
    </audio>
    <p class="player-note">Die Folge direkt im Browser hören.</p>
  </div>

  <section class="platforms" aria-label="Podcast Plattformen">
    <p class="platforms-head"><span class="prompt">$</span> Podcast hören auf</p>
    <div class="platform-grid">
{platform_buttons()}
    </div>
  </section>

  <section class="shownotes" aria-label="Shownotes">
    <p class="platforms-head"><span class="prompt">$</span> Shownotes</p>
    {notes}
  </section>
{transcript_html}
  <nav class="ep-pager" aria-label="Weitere Folgen">
    {pager_link(older, "Vorherige Folge", "../")}
    {pager_link(newer, "Nächste Folge", "../")}
  </nav>

{footer("../../")}
</main>

<script type="application/ld+json">{schema_json}</script>
</body>
</html>
"""
    )


def render_index(episodes: list[dict], show_image: str) -> str:
    canonical = f"{SITE}/episoden/"
    title = f"Alle Episoden – {SHOW_NAME}"
    description = "Alle Folgen vom mauerstrassenwetten Podcast, neueste zuerst. Shownotes, Player und Links zu jeder Episode."
    items = []
    for episode in episodes:
        items.append(
            "    <li data-title=\"{data}\">\n"
            "      <a href=\"./{slug}/\">\n"
            "        <span class=\"ep-list-title\">{title}</span>\n"
            "        <span class=\"ep-list-meta\">{meta}</span>\n"
            "      </a>\n"
            "    </li>".format(
                data=html.escape(episode["title"].lower(), quote=True),
                slug=html.escape(episode["slug"], quote=True),
                title=html.escape(episode["title"]),
                meta=html.escape(
                    f"{german_date(episode['published'])} · {format_duration(episode['duration'])}"
                ),
            )
        )
    return (
        head_common(title, description, canonical, show_image, "../")
        + background()
        + f"""
<main class="wrap wrap-episode">
  <p class="ep-nav"><a href="../">Startseite</a></p>

  <header>
    <p class="ep-kicker"><span class="prompt">$</span> Episoden</p>
    <h1 class="ep-title">Alle Episoden</h1>
    <p class="ep-meta">{len(episodes)} Folgen, neueste zuerst.</p>
  </header>

  <div>
    <label class="search-label" for="episoden-suche">Folge suchen</label>
    <input class="search-input" id="episoden-suche" type="search" placeholder="Titel eingeben" autocomplete="off">
    <p class="search-status" id="suche-status">{len(episodes)} Folgen</p>
  </div>

  <ol class="episode-list" id="episoden-liste">
{chr(10).join(items)}
  </ol>

{footer("../")}
</main>

<script src="../episoden-suche.js"></script>
</body>
</html>
"""
    )


def render_sitemap(episodes: list[dict]) -> str:
    latest = iso_date(episodes[0]["published"]) if episodes else datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [
        (f"{SITE}/", latest),
        (f"{SITE}/episoden/", latest),
    ]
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


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def main() -> int:
    from build_preview import main as build_site

    return build_site()


if __name__ == "__main__":
    raise SystemExit(main())
