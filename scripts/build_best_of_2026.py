#!/usr/bin/env python3
"""Erzeugt den Jahresrückblick /best-of-2026/ aus Feed, Episodendaten und Transkripten."""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_episodes import (  # noqa: E402
    BERLIN,
    ROOT,
    fetch_feed,
    format_duration,
    format_timestamp,
    german_date,
    load_episodes,
    load_transcript,
    plain_text,
    transcript_paragraphs,
)
from build_preview import (  # noqa: E402
    CONTACT,
    RESSORTS,
    SHOW_NAME,
    SITE,
    SPOTIFY_SHOW,
    assign_ressorts,
    duration_seconds,
    footer,
    load_spotify,
    platform_row,
    ticker,
    topbar,
    write,
)

YEAR = 2026
PAGE = f"{SITE}/best-of-2026/"
OG_IMAGE = f"{SITE}/og-best-of-2026.png"
VIDEO_ID = "B0zW8Cmc92Q"
VIDEO_TITLE = "Best of 2026 – die besten O-Töne des Jahres | mauerstrassenwetten Podcast"
VIDEO_WATCH = f"https://www.youtube.com/watch?v={VIDEO_ID}"
VIDEO_SHORT = f"https://youtu.be/{VIDEO_ID}"
VIDEO_EMBED = f"https://www.youtube-nocookie.com/embed/{VIDEO_ID}"
VIDEO_THUMB = f"https://i.ytimg.com/vi/{VIDEO_ID}/maxresdefault.jpg"
VIDEO_DESCRIPTION = (
    "Jahresrückblick 2026 des mauerstrassenwetten Podcast: die besten O-Töne des Jahres."
)
MONTHS = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)

# Redaktionelle Auswahl nach Gästen, Marktereignissen und Themen. Keine Abrufzahlen.
EDITORIAL = (
    ("189", "Dr. Gerd Kommer beantwortet Community-Fragen ohne Filter."),
    ("192", "Zahlgraf und Chemical Stats sprechen über gehebelte ETFs."),
    ("200", "Jules alias Affenkönig erzählt von einem großen Hebelverlust."),
    ("204", "GameStop, eBay und die Formel half cash, half stock."),
    ("208", "Die Folge zum SpaceX-Börsengang, live vom Berg in Montenegro."),
    ("223", "Michael Hinterleitner vergleicht Trading mit Poker."),
    ("229", "Tobias Kramer rechnet vor, warum Optionen oft der schlechtere Deal sind."),
    ("233", "Markus Koch spricht über Einzelaktien, Trump und den Ruhestand."),
    ("236", "Christian W. Röhl über einen frühen Hebel und ein LETF für den Sohn."),
    ("244", "Saidi von Finanztip über frühere Hebel und den Heiligen Gral."),
)

# Ein bis zwei Folgen je Monat, gewählt nach Titel und Shownotes.
TIMELINE = {
    1: ("184", "188"),
    2: ("189", "192"),
    3: ("195", "197"),
    4: ("198", "200"),
    5: ("204", "206"),
    6: ("208", "210"),
    7: ("211", "215"),
    8: ("217", "223"),
    9: ("225", "228"),
    10: ("229", "233"),
    11: ("236", "239"),
    12: ("240", "244"),
}

# Nur Namen, die in Titel oder Shownotes der Folge stehen.
GUESTS = (
    ("Dr. Gerd Kommer", "189", "Gerd Kommer"),
    ("Dr. Holger Graf", "190", "Holger Graf"),
    ("Zahlgraf", "192", "Zahlgraf"),
    ("Chemical Stats", "192", "Chemical Stats"),
    ("Prof. Marco Thomisch", "194", "Marco Thomisch"),
    ("Prof. Hartmut Walz", "195", "Hartmut Walz"),
    ("Philipp, Wirtschaftswoche", "198", "Philipp"),
    ("Maia, Wirtschaftswoche", "198", "Maia"),
    ("Jules, Affenkönig", "200", "Affenkönig"),
    ("Dizium", "201", "Dizium"),
    ("Ramit", "218", "Ramit"),
    ("Bastian, Versicherungen mit Kopf", "222", "Bastian"),
    ("Michael Hinterleitner", "223", "Michael Hinterleitner"),
    ("Tobias Kramer", "229", "Tobias Kramer"),
    ("MDMX", "230", "MDMX"),
    ("Markus Koch", "233", "Markus Koch"),
    ("Aleks Bleck", "234", "Aleks Bleck"),
    ("Jannes Lorenzen", "235", "Jannes Lorenzen"),
    ("Christian W. Röhl", "236", "Christian W. Röhl"),
    ("Natascha, Madame Moneypenny", "237", "Madame Moneypenny"),
    ("Max, Stiftung Warentest Finanzen", "239", "Stiftung Warentest"),
    ("Richy, Börse Stuttgart", "243", "Richy"),
    ("Saidi, Finanztip", "244", "Saidi"),
)

# Wortlaut muss als zusammenhängender Text im Transkript stehen.
QUOTES = (
    ("233", "Du, mein Leben ist schon gefährlich genug."),
    ("233", "noch ne Börse, die wie auf Drogen ist. Also, das, und dann soll ich in Rente gehen."),
    ("237", "Also mein Investment-Strategie ist super langweilig."),
    ("244", "Ihr könnt es auch in euren 20ern mit einem bescheuerten, Entschuldigung, bescheuerten langweiligen ETF-Sparplan richtig anstellen und in euren 50ern euch bedanken"),
    ("225", "Es ging zum Mond. Ja. Und ich war nicht dabei."),
    ("227", "wenn das kommt, dann ist der TLT komplett gefickt."),
    ("230", "Ja, bin ich fast eingepennt, als ich das Research-Fahrt zu der Bude gemacht habe."),
    ("236", "habe das Glück gehabt, schon in relativ jungen Jahren relativ viele Fehler machen zu dürfen"),
)


def year_episodes(episodes: list[dict]) -> list[dict]:
    chosen = [ep for ep in episodes if ep["published"].astimezone(BERLIN).year == YEAR]
    chosen.sort(key=lambda ep: ep["published"])
    return chosen


def by_label(episodes: list[dict], label: str) -> dict:
    for ep in episodes:
        if ep["label"] == label:
            return ep
    raise SystemExit(f"Folge {label} fehlt im Feed für {YEAR}.")


def hook(episode: dict) -> str:
    text = plain_text(episode["description"])
    text = text.split("Dieser Podcast")[0].split("Keine Anlageberatung")[0].strip()
    text = re.sub(r"\s+", " ", text)
    if len(text) <= 150:
        return text
    return text[:149].rsplit(" ", 1)[0] + "…"


def transcript_blob(slug: str) -> tuple[str, list[dict]]:
    data = load_transcript(slug)
    if not data:
        return "", []
    segments = data.get("segments") or []
    blob = " ".join((seg.get("text") or "").strip() for seg in segments)
    return blob, segments


def locate_quote(slug: str, quote: str) -> float:
    blob, segments = transcript_blob(slug)
    if quote not in blob:
        raise SystemExit(f"Zitat nicht im Transkript {slug}: {quote}")
    for start, text in transcript_paragraphs(segments):
        if quote in text:
            return float(start)
    # Das Zitat kann über eine Absatzgrenze laufen. Dann gilt der Absatz, in dem es beginnt.
    needle = quote[:32]
    for start, text in transcript_paragraphs(segments):
        if needle in text:
            return float(start)
    raise SystemExit(f"Zeitstempel für Zitat nicht gefunden: {quote}")


def video_json_ld() -> str:
    payload = {
        "@context": "https://schema.org",
        "@type": "VideoObject",
        "name": VIDEO_TITLE,
        "description": VIDEO_DESCRIPTION,
        "thumbnailUrl": VIDEO_THUMB,
        "uploadDate": "2026-12-23",
        "duration": "PT10M29S",
        "embedUrl": VIDEO_EMBED,
        "contentUrl": VIDEO_WATCH,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def head() -> str:
    title = "Das war 2026 · mauerstrassenwetten Podcast"
    description = "Jahresrückblick 2026 des mauerstrassenwetten Podcast. Folgen, Gäste und Zitate aus Feed und Transkripten."
    desc = html.escape(description, quote=True)
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{PAGE}">
<meta name="theme-color" content="#07060a">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{SHOW_NAME}">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{PAGE}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:video" content="{VIDEO_EMBED}">
<meta property="og:video:url" content="{VIDEO_EMBED}">
<meta property="og:video:secure_url" content="{VIDEO_EMBED}">
<meta property="og:video:type" content="text/html">
<meta property="og:video:width" content="1280">
<meta property="og:video:height" content="720">
<meta property="og:locale" content="de_DE">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title, quote=True)}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{OG_IMAGE}">
<script type="application/ld+json">{video_json_ld()}</script>
<link rel="icon" href="../assets/favicon.png" type="image/png">
<link rel="preload" href="../fonts/InstrumentSerif-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="../fonts/Inter-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="../fonts/JetBrainsMono-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="../site.css" as="style">
<link rel="stylesheet" href="../site.css">
</head>
<body>
<a class="skip" href="#inhalt">Zum Inhalt</a>
"""


def episode_href(episode: dict) -> str:
    return f"../episoden/{html.escape(episode['slug'], quote=True)}/index.html"


def _font(candidates: tuple[str, ...], size: int):
    from PIL import ImageFont

    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def render_og(cover: Path) -> None:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (1200, 630), "#07060a")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 16, 630), fill="#ff3fd1")
    draw.rectangle((0, 614, 1200, 630), fill="#8b7cff")
    serif = _font((
        "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ), 78)
    serif_i = _font((
        "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ), 78)
    sans = _font((
        "/usr/share/fonts/truetype/macos/Inter-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ), 28)
    mono = _font((
        "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ), 22)
    draw.text((64, 72), "mauerstrassenwetten Podcast", font=mono, fill="#b7adc4")
    draw.text((64, 150), "Das war", font=serif, fill="#f6f1fa")
    draw.text((64, 240), "2026", font=serif_i, fill="#ffd0f3")
    draw.text((64, 370), "Jahresrückblick", font=sans, fill="#f6f1fa")
    draw.text((64, 520), "Folgen, Gäste und Zitate aus dem Jahr", font=sans, fill="#b7adc4")
    if cover.is_file():
        art = Image.open(cover).convert("RGB")
        art.thumbnail((390, 390))
        image.paste(art, (760, 120))
    image.save(ROOT / "og-best-of-2026.png", "PNG", optimize=True)


def ressort_chart(episodes: list[dict]) -> str:
    counts = []
    for slug, name, _keys in RESSORTS:
        counts.append((name, sum(1 for ep in episodes if slug in ep["ressorts"])))
    max_count = max((count for _name, count in counts), default=1) or 1
    width, row_h = 720, 46
    height = 24 + row_h * len(counts)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Folgen je Ressort im Jahr 2026">'
    ]
    for i, (name, count) in enumerate(counts):
        y = 16 + i * row_h
        bar_w = int((count / max_count) * 420)
        parts.append(f'<text x="0" y="{y + 18}" fill="#f6f1fa" font-size="16">{html.escape(name)}</text>')
        parts.append(f'<rect x="180" y="{y}" width="{bar_w}" height="22" rx="6" fill="#ff3fd1"></rect>')
        parts.append(
            f'<text x="{190 + bar_w}" y="{y + 17}" fill="#b7adc4" font-size="14" font-family="JetBrains Mono, monospace">{count}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def render(episodes: list[dict]) -> str:
    total_seconds = sum(duration_seconds(ep["duration"]) for ep in episodes)
    hours = round(total_seconds / 3600, 1)
    longest = max(episodes, key=lambda ep: duration_seconds(ep["duration"]))
    spotify = load_spotify()
    rating = spotify.get("spotify_rating")
    rating_count = spotify.get("spotify_rating_count")
    rating_label = f"{rating:.1f}".replace(".", ",") + "★" if isinstance(rating, (int, float)) else "–"

    picks = []
    for label, reason in EDITORIAL:
        ep = by_label(episodes, label)
        picks.append(
            f"""<article class="pick-card">
  <p class="kicker">#{html.escape(ep['label'])} · {html.escape(german_date(ep['published']))}</p>
  <h3>{html.escape(ep['title'])}</h3>
  <p class="excerpt">{html.escape(hook(ep))}</p>
  <p class="recap-note">{html.escape(reason)}</p>
  <div class="actions">
    <a class="btn primary" href="{episode_href(ep)}">Zur Folge</a>
    <a class="btn" href="{SPOTIFY_SHOW}" target="_blank" rel="noopener noreferrer">Spotify</a>
  </div>
</article>"""
        )

    months = []
    for month in range(1, 13):
        items = []
        for label in TIMELINE[month]:
            ep = by_label(episodes, label)
            if ep["published"].astimezone(BERLIN).month != month:
                raise SystemExit(f"Folge {label} liegt nicht im Monat {month}.")
            items.append(
                f"""<div>
  <a href="{episode_href(ep)}"><strong>{html.escape(ep['title'])}</strong></a>
  <p class="meta">{html.escape(german_date(ep['published']))} · {html.escape(format_duration(ep['duration']))}</p>
  <p class="excerpt">{html.escape(hook(ep))}</p>
</div>"""
            )
        months.append(
            f"""<article class="month-card">
  <div class="month-name">{MONTHS[month - 1]}</div>
  <div class="month-eps">{''.join(items)}</div>
</article>"""
        )

    guests = []
    for name, label, needle in GUESTS:
        ep = by_label(episodes, label)
        blob = f"{ep['title']} {plain_text(ep['description'])}"
        if needle.lower() not in blob.lower():
            raise SystemExit(f"Gastname nicht in Titel oder Shownotes: {name}")
        guests.append(
            f"""<a class="guest-card" href="{episode_href(ep)}">
  <strong>{html.escape(name)}</strong>
  <span>#{html.escape(ep['label'])} · {html.escape(german_date(ep['published']))}</span>
</a>"""
        )

    quotes = []
    for label, quote in QUOTES:
        ep = by_label(episodes, label)
        start = locate_quote(ep["slug"], quote)
        stamp = format_timestamp(start)
        quotes.append(
            f"""<figure class="quote-card">
  <blockquote>„{html.escape(quote)}“</blockquote>
  <p class="meta"><a href="{episode_href(ep)}#t{int(start)}">{html.escape(ep['title'])} · {html.escape(stamp)}</a></p>
</figure>"""
        )

    share_text = "Jahresrückblick 2026 des mauerstrassenwetten Podcast"
    share_url = PAGE
    x_href = "https://twitter.com/intent/tweet?text=" + html.escape(share_text, quote=True) + "&url=" + html.escape(share_url, quote=True)
    reddit_href = (
        "https://www.reddit.com/r/mauerstrassenwetten/submit?title="
        + html.escape(share_text, quote=True)
        + "&url="
        + html.escape(share_url, quote=True)
    )
    wa_href = "https://wa.me/?text=" + html.escape(share_text + " " + share_url, quote=True)

    rating_card = ""
    if isinstance(rating, (int, float)):
        rating_card = f'<article class="card"><div class="label">Spotify</div><div class="value">{html.escape(rating_label)}</div></article>'
    count_card = ""
    if isinstance(rating_count, int):
        count_card = f'<article class="card"><div class="label">Spotify-Bewertungen</div><div class="value" data-count="{rating_count}">0</div></article>'

    return (
        head()
        + topbar("../", "../")
        + ticker("../")
        + f"""<main class="wrap" id="inhalt">
  <section class="hero reveal">
    <div>
      <p class="wordmark">mauerstrassenwetten Podcast</p>
      <h1>Das war <em>2026.</em></h1>
      <p class="lede">Jahresrückblick des mauerstrassenwetten Podcast. Zahlen aus dem Feed, Gäste aus Titeln und Shownotes, Zitate nur aus vorhandenen Transkripten.</p>
      <div class="actions">
        <a class="btn primary" href="{SPOTIFY_SHOW}" target="_blank" rel="noopener noreferrer">Spotify</a>
        <a class="btn" href="https://podcasts.apple.com/de/podcast/mauerstrassenwetten-podcast/id6849402416" target="_blank" rel="noopener noreferrer">Apple Podcasts</a>
        <a class="btn" href="https://www.youtube.com/channel/UCKLsFpd0BHsOrMY_cb8tZLA" target="_blank" rel="noopener noreferrer">YouTube</a>
      </div>
    </div>
    <figure class="cover">
      <img src="../media/cover.jpg" alt="Cover des mauerstrassenwetten Podcast" width="640" height="640" fetchpriority="high">
    </figure>
  </section>

  <section class="section reveal recap-film" id="video">
    <div class="section-head"><h2>{html.escape(VIDEO_TITLE)}</h2></div>
    <div class="yt-facade" data-yt="{VIDEO_ID}" data-title="{html.escape(VIDEO_TITLE, quote=True)}">
      <button class="yt-play" type="button" aria-label="Video abspielen: {html.escape(VIDEO_TITLE, quote=True)}">
        <img src="{VIDEO_THUMB}" alt="" width="1280" height="720" loading="lazy" decoding="async">
        <span class="yt-play-btn" aria-hidden="true"></span>
      </button>
      <noscript>
        <iframe src="{VIDEO_EMBED}" title="{html.escape(VIDEO_TITLE, quote=True)}" loading="lazy" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>
      </noscript>
    </div>
    <p class="recap-film-link"><a href="{VIDEO_SHORT}" target="_blank" rel="noopener noreferrer">Auf YouTube ansehen</a></p>
  </section>

  <section class="section reveal" id="zahlen">
    <div class="section-head"><h2>Das Jahr in Zahlen</h2></div>
    <p class="recap-note">Gezählt sind alle Folgen, deren Veröffentlichungsdatum in Europe/Berlin im Jahr 2026 liegt. Spielzeit ist die Summe der im Feed angegebenen Laufzeiten.</p>
    <div class="stat-grid recap-stats">
      <article class="card"><div class="label">Folgen 2026</div><div class="value" data-count="{len(episodes)}">0</div></article>
      <article class="card"><div class="label">Stunden</div><div class="value" data-count="{hours}" data-decimals="1">0</div></article>
      <article class="card"><div class="label">Längste Folge</div><div class="value">{html.escape(format_duration(longest['duration']))}</div><p class="longest-title">{html.escape(longest['title'])}</p></article>
      <article class="card"><div class="label">Gäste</div><div class="value" data-count="{len(GUESTS)}">0</div></article>
      {rating_card}
      {count_card}
    </div>
  </section>

  <section class="section reveal" id="auswahl">
    <div class="section-head"><h2>Redaktionsauswahl</h2></div>
    <p class="recap-note">Redaktionelle Auswahl nach Gästen, Marktereignissen und Themen. Keine Rangliste nach Abrufen oder Downloads.</p>
    <div class="pick-grid">{''.join(picks)}</div>
  </section>

  <section class="section reveal" id="monate">
    <div class="section-head"><h2>Monat für Monat</h2></div>
    <div class="timeline">{''.join(months)}</div>
  </section>

  <section class="section reveal" id="gaeste">
    <div class="section-head"><h2>Gäste 2026</h2></div>
    <p class="recap-note">Aufgenommen sind nur Namen, die in Titel oder Shownotes der Folge stehen. Regelmäßige Hosts zählen nicht als Gäste.</p>
    <div class="guest-grid">{''.join(guests)}</div>
  </section>

  <section class="section reveal" id="zitate">
    <div class="section-head"><h2>Zitate des Jahres</h2></div>
    <p class="recap-note">Wörtlich aus den automatischen Transkripten übernommen. Die Erkennung kann Hörfehler enthalten. Für 2026 liegen Transkripte ab Folge 222 vor.</p>
    <div class="quote-grid">{''.join(quotes)}</div>
  </section>

  <section class="section reveal" id="ressorts">
    <div class="section-head"><h2>Folgen je Ressort</h2></div>
    <p class="recap-note">Eine Folge kann mehreren Ressorts zugeordnet sein. Die Balken zählen Zuordnungen, nicht eine Aufteilung der {len(episodes)} Folgen.</p>
    <div class="chart-wrap">{ressort_chart(episodes)}</div>
  </section>

  <section class="section reveal" id="teilen">
    <div class="share-box">
      <h2>Teile deinen Lieblingsmoment</h2>
      <p class="lede">Schick den Jahresrückblick weiter oder kopier den Link.</p>
      <div class="actions">
        <a class="btn" href="{x_href}" target="_blank" rel="noopener noreferrer">X</a>
        <a class="btn" href="{reddit_href}" target="_blank" rel="noopener noreferrer">Reddit</a>
        <a class="btn" href="{wa_href}" target="_blank" rel="noopener noreferrer">WhatsApp</a>
        <button class="btn primary" type="button" id="copy-link" data-url="{PAGE}">Link kopieren</button>
      </div>
      <p class="share-status" id="share-status" role="status"></p>
    </div>
  </section>

  <section class="section reveal" id="hoeren">
    <div class="section-head"><h2>Hören auf</h2></div>
    {platform_row()}
  </section>
</main>
"""
        + footer("../")
    )


def add_transcript_anchors() -> None:
    """Setzt Sprungmarken in vorhandene Transkripte, damit Zitat-Links auf die Stelle zeigen."""
    from build_preview import render_episode

    _show, episodes = load_episodes(fetch_feed())
    for episode in episodes:
        episode["ressorts"] = assign_ressorts(episode)
    for episode in episodes:
        path = ROOT / "episoden" / episode["slug"] / "index.html"
        if not path.is_file() or not load_transcript(episode["slug"]):
            continue
        path.write_text(render_episode(episode, episodes), encoding="utf-8", newline="\n")


def write_recap(episodes: list[dict]) -> None:
    chosen = year_episodes(episodes)
    for episode in chosen:
        if "ressorts" not in episode:
            episode["ressorts"] = assign_ressorts(episode)
    if not chosen:
        raise SystemExit("Keine Folgen für 2026.")
    render_og(ROOT / "media" / "cover.jpg")
    write(ROOT / "best-of-2026" / "index.html", render(chosen))


def main() -> int:
    _show, episodes = load_episodes(fetch_feed())
    chosen = year_episodes(episodes)
    for episode in chosen:
        episode["ressorts"] = assign_ressorts(episode)
    if not chosen:
        print("Keine Folgen für 2026.", file=sys.stderr)
        return 1
    write_recap(episodes)
    add_transcript_anchors()
    total_seconds = sum(duration_seconds(ep["duration"]) for ep in chosen)
    longest = max(chosen, key=lambda ep: duration_seconds(ep["duration"]))
    print(f"Folgen 2026: {len(chosen)}")
    print(f"Sekunden: {total_seconds}")
    print(f"Stunden: {round(total_seconds / 3600, 1)}")
    print(f"Längste: {longest['label']} {longest['duration']}")
    print(f"Gäste: {len(GUESTS)}")
    print(f"Zitate: {len(QUOTES)}")
    print(f"Kontakt: {CONTACT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
