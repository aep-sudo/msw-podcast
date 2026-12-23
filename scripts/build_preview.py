#!/usr/bin/env python3
"""Erzeugt die noindex-Vorschau unter /preview/ aus demselben RSS-Feed."""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_episodes import (  # noqa: E402
    BERLIN,
    FEED_URL,
    ROOT,
    fetch_feed,
    format_duration,
    german_date,
    load_episodes,
    load_transcript,
    plain_text,
    render_transcript,
    sanitize,
)

PREVIEW = ROOT / "preview"
SITE = "https://aep-sudo.github.io/msw-podcast"

# Hart codierte Apple-Podcasts-Bewertung, Stand der Vorgabe.
APPLE_RATING = "4,6"
APPLE_RATING_COUNT = 83
CONTACT = "alexander.pletter@gmail.com"

PLATFORMS = [
    ("Spotify", "https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe"),
    ("Apple Podcasts", "https://podcasts.apple.com/de/podcast/mauerstrassenwetten-podcast/id6849402416"),
    ("YouTube", "https://www.youtube.com/channel/UCKLsFpd0BHsOrMY_cb8tZLA"),
    ("Amazon Music", "https://music.amazon.de/podcasts/e2310931-097e-4c97-8c76-6b1a92ccd970"),
    ("Deezer", "https://www.deezer.com/show/1003912842"),
    ("TuneIn", "https://tunein.com/radio/p4885604"),
    ("Pocket Casts", "https://pca.st/itunes/6849402416"),
    ("Castbox", "https://castbox.fm/channel/id7538725"),
    ("Podcast Addict", "https://podcastaddict.com/podcast/mauerstrassenwetten-podcast/7450861"),
    ("iHeartRadio", "https://www.iheart.com/podcast/269-mauerstrassenwetten-podcas-352809888/"),
    ("Podcast Index", "https://podcastindex.org/podcast/8164726"),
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


def head(title: str, description: str, css_prefix: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description, quote=True)}">
<meta name="theme-color" content="#0c0912">
<link rel="icon" href="{css_prefix}../assets/favicon.png" type="image/png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&family=Newsreader:opsz,wght@6..72,500;6..72,650&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{css_prefix}preview.css">
</head>
<body>
"""


def topbar(prefix: str, search_prefix: str) -> str:
    return f"""<header class="topbar">
  <a class="brand" href="{prefix}index.html">
    <img src="{prefix}../assets/logo.jpg" alt="MSW Logo" width="36" height="36">
    <strong>MSW <span>TERMINAL · VORSCHAU</span></strong>
  </a>
  <div class="clockbox">
    <span class="clock" id="live-clock">--:--:-- FFM</span>
    <span class="market closed" id="market-status">XETRA …</span>
  </div>
  <div class="search">
    <label class="preview-flag" for="global-search">Suche</label>
    <input id="global-search" type="search" placeholder="Folge suchen" autocomplete="off" data-src="{search_prefix}episodes.json" data-index="{prefix}episoden/index.html">
    <div class="search-results" id="search-results" role="listbox"></div>
  </div>
</header>
"""


def footer(prefix: str) -> str:
    return f"""<footer class="footer">
  <p>Kontakt: <a href="mailto:{CONTACT}">{CONTACT}</a></p>
  <p><a href="{FEED_URL}">RSS-Feed</a> · <a href="{prefix}../impressum.html">Impressum</a> · <a href="{prefix}../datenschutzerklaerung.html">Datenschutzerklärung</a></p>
  <p>Vorschau. Nicht die öffentliche Startseite. Keine Anlageberatung.</p>
</footer>
<script src="{prefix}preview.js"></script>
</body>
</html>
"""


def ticker(episodes: list[dict], prefix: str) -> str:
    items = []
    for episode in episodes[:18]:
        label = html.escape(episode["title"])
        items.append(
            f'<a class="quote" href="{prefix}episoden/{html.escape(episode["slug"], quote=True)}/index.html"><b>▲ {html.escape(episode["label"] or "MSW")}</b> {label} +∞%</a>'
        )
    track = "".join(items)
    return f'<div class="ticker" aria-hidden="true"><div class="ticker-track">{track}{track}</div></div>'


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


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def render_home(episodes: list[dict]) -> str:
    latest = episodes[0]
    grid = episodes[1:7]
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

    ressort_blocks = []
    for slug, name, _keys in RESSORTS:
        members = [ep for ep in episodes if slug in ep["ressorts"]]
        lis = "".join(
            f'<li><a href="episoden/{html.escape(ep["slug"], quote=True)}/index.html">{html.escape(ep["title"])}</a></li>'
            for ep in members[:4]
        )
        ressort_blocks.append(
            f"""<article class="ressort">
  <div class="count">{len(members)} FOLGEN</div>
  <h3><a href="ressorts/{slug}/index.html">{html.escape(name)}</a></h3>
  <ol>{lis}</ol>
</article>"""
        )

    listen = "".join(
        f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{html.escape(name)}</a>'
        for name, url in PLATFORMS
    )

    return (
        head("MSW Terminal · Vorschau", "Vorschau der mauerstrassenwetten Podcast Terminal-Startseite.", "")
        + topbar("", "")
        + ticker(episodes, "")
        + f"""<main class="wrap">
  <p class="preview-flag">PREVIEW · NOINDEX</p>
  <section class="lead">
    <div>
      <p class="kicker">Neueste Folge</p>
      <h1>{html.escape(latest['title'])}</h1>
      <p class="meta">{html.escape(german_date(latest['published']))} · {html.escape(format_duration(latest['duration']))}</p>
      <p class="excerpt">{html.escape(excerpt(latest))}</p>
      <div class="actions">
        <a class="btn primary" href="episoden/{html.escape(latest['slug'], quote=True)}/index.html">Zur Folge</a>
        <a class="btn" href="https://open.spotify.com/show/4F53gWxLNexCYxnEAkcfZe" target="_blank" rel="noopener noreferrer">Auf Spotify hören</a>
      </div>
    </div>
    <div class="player-card">
      <iframe title="Spotify Player" src="https://open.spotify.com/embed/show/4F53gWxLNexCYxnEAkcfZe" height="152" allow="encrypted-media" loading="lazy"></iframe>
      <audio controls preload="none" src="{html.escape(latest['audio'], quote=True)}">Audio nicht verfügbar.</audio>
    </div>
  </section>

  <hr class="rule">
  <div class="section-head"><h2>Weitere Folgen</h2><a href="episoden/index.html">Alle Episoden</a></div>
  <div class="news-grid">{''.join(cards)}</div>

  <hr class="rule">
  <div class="section-head"><h2>MSW Terminal</h2></div>
  <section class="terminal">
    <div class="stats">
      <div class="stat"><div class="label">Folgen</div><div class="value" data-count="{len(episodes)}">0</div></div>
      <div class="stat"><div class="label">Stunden</div><div class="value" data-count="{hours:.1f}" data-decimals="1">0</div></div>
      <div class="stat"><div class="label">Ø Länge</div><div class="value" data-count="{avg_min:.0f}" data-suffix=" Min">0</div></div>
      <div class="stat"><div class="label">Wochen on air</div><div class="value" data-count="{weeks}">0</div></div>
      <div class="stat"><div class="label">Apple Bewertung</div><div class="value">{APPLE_RATING}★</div></div>
      <div class="stat"><div class="label">Apple Stimmen</div><div class="value" data-count="{APPLE_RATING_COUNT}">0</div></div>
    </div>
    <div>
      <p class="kicker">Folgen pro Jahr</p>
      {year_chart(episodes)}
    </div>
  </section>

  <hr class="rule">
  <div class="section-head"><h2>Ressorts</h2></div>
  <div class="ressort-grid">{''.join(ressort_blocks)}</div>

  <hr class="rule">
  <div class="section-head"><h2>Hören auf</h2></div>
  <div class="listen">{listen}</div>

  <hr class="rule">
  <section class="music">
    <div>
      <p class="kicker">MSW Musik</p>
      <h2>Grün bei Schließung</h2>
      <p class="excerpt">Von u/Skandalbank. Die Hymne für jeden grünen Depot Tag.</p>
      <div class="actions">
        <a class="btn primary" href="https://open.spotify.com/track/6GSvFtSczYIrEON5sxuQ1K" target="_blank" rel="noopener noreferrer">Spotify</a>
        <a class="btn" href="https://music.apple.com/de/album/gr%C3%BCn-bei-schlie%C3%9Fung/6817122887?i=6817122888" target="_blank" rel="noopener noreferrer">Apple Music</a>
      </div>
    </div>
    <div class="tagrow">
      <a class="tag" href="https://open.spotify.com/artist/68SB9lo98IauZxugk7CCTY" target="_blank" rel="noopener noreferrer">Spotify · monchella420</a>
      <a class="tag" href="https://music.apple.com/de/artist/monchella420/1759540379" target="_blank" rel="noopener noreferrer">Apple Music · monchella420</a>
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
        head("Alle Episoden · MSW Terminal Vorschau", "Sortierbare Episodenliste der Vorschau.", "../")
        + topbar("../", "../")
        + f"""<main class="wrap">
  <p class="kicker">Daten</p>
  <h1>Alle Episoden</h1>
  <p class="meta">{len(episodes)} Folgen · Spaltenkopf klicken zum Sortieren</p>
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
        head(f"{name} · MSW Terminal Vorschau", f"Folgen im Ressort {name}.", "../../")
        + topbar("../../", "../../")
        + f"""<main class="wrap">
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
    if transcript:
        rendered, _text = render_transcript(transcript)
        transcript_html = rendered
    primary = episode["ressorts"][0]
    related = [ep for ep in episodes if ep["slug"] != episode["slug"] and primary in ep["ressorts"]][:6]
    related_html = "".join(
        f'<a href="../{html.escape(ep["slug"], quote=True)}/index.html">{html.escape(ep["title"])}</a>'
        for ep in related
    ) or "<p>Keine verwandten Folgen.</p>"
    return (
        head(f"{episode['title']} · MSW Terminal Vorschau", excerpt(episode, 155), "../../")
        + topbar("../../", "../../")
        + f"""<main class="wrap">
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
  <hr class="rule">
  <p class="kicker">Shownotes</p>
  <div class="shownotes">{notes}</div>
  {transcript_html}
  <hr class="rule">
  <p class="kicker">Verwandt · {html.escape(ressort_name(primary))}</p>
  <div class="related">{related_html}</div>
</main>
"""
        + footer("../../")
    )


def main() -> int:
    _show_image, episodes = load_episodes(fetch_feed())
    if not episodes:
        print("Keine Episoden.", file=sys.stderr)
        return 1
    for episode in episodes:
        episode["ressorts"] = assign_ressorts(episode)

    for name in ("episoden", "ressorts"):
        path = PREVIEW / name
        if path.exists():
            shutil.rmtree(path)

    search = [
        {
            "title": ep["title"],
            "href": f"episoden/{ep['slug']}/index.html",
        }
        for ep in episodes
    ]
    write(PREVIEW / "episodes.json", json.dumps(search, ensure_ascii=False))
    write(PREVIEW / "index.html", render_home(episodes))
    write(PREVIEW / "episoden" / "index.html", render_index(episodes))
    for episode in episodes:
        write(PREVIEW / "episoden" / episode["slug"] / "index.html", render_episode(episode, episodes))
    for slug, name, _keys in RESSORTS:
        write(PREVIEW / "ressorts" / slug / "index.html", render_ressort(slug, name, episodes))

    counts = {name: sum(1 for ep in episodes if slug in ep["ressorts"]) for slug, name, _k in RESSORTS}
    print(f"Vorschau erzeugt: {len(episodes)} Folgen")
    for name, count in counts.items():
        print(f"  {name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
