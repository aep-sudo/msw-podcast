#!/usr/bin/env python3
"""Rendert das vertikale Jahresrückblick-Video aus echten Jahreszahlen und Folgenaudio."""

from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "best-of-2026"
WORK = Path("/tmp/rueckblick")
W, H, FPS = 1080, 1920, 30
DURATION = 30.5
SAFE_TOP = 220
SAFE_BOTTOM = 1540

BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
SERIF = "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf"
MONO = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf"

PICKS = (
    "Gerd Kommer",
    "Zahlgraf & Chemical Stats",
    "Affenkönig AMA",
    "Half Cash Half Stock",
    "SpaceX-IPO in Montenegro",
    "Hinterleitner",
    "Tobias Kramer",
    "Markus Koch",
    "Christian W. Röhl",
    "Saidi von Finanztip",
)

# Cuts from the episode files. Subtitles follow the transcript text inside each cut.
BITES = (
    {
        "episode": "233",
        "start": 1029.50,
        "duration": 3.40,
        "video_at": 2.55,
        "text": "ob du wie du zu gehäbelten ETFs stehst. Du, mein Leben ist schon gefährlich genug.",
    },
    {
        "episode": "225",
        "start": 2001.40,
        "duration": 4.00,
        "video_at": 16.70,
        "text": "Es ging zum Mond. Ja. Und ich war nicht dabei.",
    },
    {
        "episode": "227",
        "start": 3558.35,
        "duration": 4.00,
        "video_at": 20.05,
        "text": "wenn das kommt, dann ist der TLT komplett gefickt.",
    },
    {
        "episode": "237",
        "start": 763.40,
        "duration": 3.50,
        "video_at": 22.55,
        "text": "Also mein Investment-Strategie ist super langweilig.",
    },
)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def wrap(draw: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else current + " " + word
        if draw.textlength(trial, font=face) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def caption(draw: ImageDraw.ImageDraw, text: str, y: int, size: int = 78, fill: str = "#ffffff") -> None:
    face = font(BOLD, size)
    lines = wrap(draw, text, face, 920)
    line_h = int(size * 1.12)
    top = y - (len(lines) * line_h) // 2
    top = max(SAFE_TOP, min(top, SAFE_BOTTOM - len(lines) * line_h))
    for i, line in enumerate(lines):
        x = (W - draw.textlength(line, font=face)) / 2
        yy = top + i * line_h
        draw.text((x, yy), line, font=face, fill=fill, stroke_width=8, stroke_fill="#07060a")


def background(cover: Image.Image, t: float, shake: tuple[int, int] = (0, 0)) -> Image.Image:
    img = Image.new("RGB", (W, H), "#07060a")
    glow = Image.new("RGB", (W, H), "#07060a")
    gdraw = ImageDraw.Draw(glow)
    pulse = 40 + int(18 * math.sin(t * 6))
    gdraw.ellipse((620 - pulse, 40, 1180 + pulse, 620 + pulse), fill="#3a1030")
    img = Image.blend(img, glow, 0.85)
    art = cover.resize((240, 240))
    img.paste(art, (70 + shake[0], 310 + shake[1]))
    return img


def ticker(draw: ImageDraw.ImageDraw, t: float, quotes: list[str]) -> None:
    face = font(MONO, 28)
    text = "   ·   ".join(quotes)
    width = draw.textlength(text, font=face)
    x = W - ((t * 180) % (width + W))
    y = 236
    draw.rectangle((0, 220, W, 284), fill="#120814")
    draw.text((x, y), text, font=face, fill="#ffd0f3")
    draw.text((x - width - 80, y), text, font=face, fill="#ffd0f3")


def candle_chart(draw: ImageDraw.ImageDraw, progress: float, crash: bool) -> None:
    left, top, right, bottom = 90, 900, 990, 1240
    draw.rounded_rectangle((left, top, right, bottom), radius=24, outline="#ffffff", width=3)
    n = 14
    shown = max(1, int(progress * n))
    for i in range(shown):
        x = left + 36 + i * 62
        if crash and i > 8:
            up = False
            height = 40 + (i - 8) * 28
        else:
            up = i % 4 != 2
            height = 36 + i * 18
        color = "#3dd68c" if up and not (crash and i > 8) else "#ff5d6c"
        if crash and i > 8:
            y1 = top + 70 + (i - 8) * 36
            y2 = y1 + height
        else:
            y2 = bottom - 30 - i * 16
            y1 = y2 - height
        draw.line((x + 12, y1 - 16, x + 12, y2 + 16), fill=color, width=4)
        draw.rectangle((x, y1, x + 24, y2), fill=color)


def scene_for(t: float) -> dict:
    if t < 2.4:
        return {"kind": "hook"}
    if t < 5.0:
        return {"kind": "number", "value": "62", "label": "FOLGEN", "shake": True}
    if t < 7.6:
        return {"kind": "pov"}
    if t < 10.0:
        return {"kind": "number", "value": "23", "label": "GÄSTE", "shake": True}
    if t < 12.6:
        return {"kind": "longest"}
    if t < 16.6:
        idx = min(9, int((t - 12.6) / 0.4))
        return {"kind": "pick", "index": idx}
    if t < 20.0:
        return {"kind": "stonks", "progress": (t - 16.6) / 3.4}
    if t < 22.4:
        return {"kind": "crash", "progress": (t - 20.0) / 2.4}
    if t < 25.2:
        return {"kind": "spotify"}
    if t < 27.4:
        return {"kind": "depot"}
    return {"kind": "outro"}


def render_frame(t: float, cover: Image.Image, quotes: list[str]) -> Image.Image:
    scene = scene_for(t)
    shake = (0, 0)
    if scene.get("shake"):
        shake = (int(10 * math.sin(t * 55)), int(8 * math.cos(t * 47)))
    img = background(cover, t, shake)
    draw = ImageDraw.Draw(img)
    ticker(draw, t, quotes)
    flash = any(abs(t - cut) < 0.05 for cut in (2.4, 5.0, 7.6, 10.0, 12.6, 16.6, 20.0, 22.4, 25.2, 27.4))
    if flash:
        draw.rectangle((0, 0, W, H), fill="#ff3fd1")
        draw = ImageDraw.Draw(img)

    kind = scene["kind"]
    if kind == "hook":
        caption(draw, "Niemand:", 620, 64, "#b7adc4")
        caption(draw, "mauerstrassenwetten Podcast 2026:", 860, 70)
    elif kind == "number":
        zoom = 1 + 0.08 * math.sin(t * 18)
        caption(draw, scene["value"], 820, int(220 * zoom), "#ff3fd1")
        caption(draw, scene["label"], 1080, 84)
    elif kind == "pov":
        caption(draw, "67 STUNDEN", 700, 120, "#ff3fd1")
        caption(draw, "POV: du hast 67 Stunden Podcast gehört statt zu arbeiten", 980, 58)
    elif kind == "longest":
        caption(draw, "LÄNGSTE FOLGE", 700, 64, "#b7adc4")
        caption(draw, "#229", 860, 140, "#ff3fd1")
        caption(draw, "2:45:39", 1060, 110)
    elif kind == "pick":
        caption(draw, "REDAKTIONSAUSWAHL", 680, 48, "#b7adc4")
        caption(draw, f"{scene['index'] + 1:02d}  {PICKS[scene['index']]}", 900, 72)
    elif kind == "stonks":
        caption(draw, "STONKS", 640, 110, "#3dd68c")
        caption(draw, "Podcast-Stats gehen nur nach oben", 760, 44)
        candle_chart(draw, scene["progress"], crash=False)
    elif kind == "crash":
        caption(draw, "VERLUSTE & GAINS", 640, 78, "#ff5d6c")
        caption(draw, "7 Folgen im Ressort", 760, 48)
        candle_chart(draw, 1, crash=True)
    elif kind == "spotify":
        caption(draw, "SPOTIFY", 700, 64, "#b7adc4")
        caption(draw, "4,6★", 880, 160, "#ff3fd1")
        caption(draw, "553 Bewertungen", 1080, 64)
    elif kind == "depot":
        caption(draw, "Mein Depot vs.", 740, 72)
        caption(draw, "meine Podcast-Stats", 880, 72, "#ff3fd1")
        caption(draw, "62 Folgen. 67 Stunden. 23 Gäste.", 1060, 48)
    else:
        caption(draw, "Jetzt hören:", 700, 64, "#b7adc4")
        caption(draw, "Spotify · Apple · YouTube", 840, 64)
        caption(draw, "mauerstrassenwetten Podcast", 1020, 52)
        caption(draw, "aep-sudo.github.io/msw-podcast", 1160, 40, "#ffd0f3")

    for bite in BITES:
        if bite["video_at"] <= t <= bite["video_at"] + bite["duration"]:
            face = font(BOLD, 40)
            lines = wrap(draw, bite["text"], face, 900)
            block_h = len(lines) * 50
            y = 1288
            draw.rounded_rectangle((50, y - 18, 1030, y + block_h + 12), radius=18, fill="#07060a")
            for i, line in enumerate(lines):
                x = (W - draw.textlength(line, font=face)) / 2
                draw.text((x, y + i * 50), line, font=face, fill="#ffffff", stroke_width=4, stroke_fill="#000000")
    return img


def synth_beat(path: Path, seconds: float) -> None:
    sr = 44100
    n = int(sr * seconds)
    t = np.arange(n) / sr
    audio = np.zeros(n, dtype=np.float32)
    bpm = 128
    beat = 60 / bpm
    for i, start in enumerate(np.arange(0, seconds, beat)):
        idx = int(start * sr)
        length = int(0.18 * sr)
        env = np.exp(-np.linspace(0, 8, length))
        kick = np.sin(2 * np.pi * np.linspace(140, 42, length) * np.arange(length) / sr) * env
        end = min(n, idx + length)
        audio[idx:end] += kick[: end - idx] * 0.9
        hat_len = int(0.04 * sr)
        hat = (np.random.default_rng(i).uniform(-1, 1, hat_len) * np.exp(-np.linspace(0, 12, hat_len))).astype(np.float32)
        hidx = int((start + beat / 2) * sr)
        hend = min(n, hidx + hat_len)
        if hidx < n:
            audio[hidx:hend] += hat[: hend - hidx] * 0.18
    # Bass drop at the rocket beat.
    drop_at = int(16.6 * sr)
    drop_len = int(1.4 * sr)
    drop_t = np.arange(drop_len) / sr
    drop = np.sin(2 * np.pi * (90 - 50 * drop_t) * drop_t) * np.linspace(1, 0.05, drop_len)
    audio[drop_at : drop_at + drop_len] += drop.astype(np.float32) * 0.7
    audio = np.clip(audio, -1, 1)
    pcm = (audio * 28000).astype(np.int16)
    with wave.open(str(path), "w") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sr)
        wav.writeframes(pcm.tobytes())


def cut_bite(bite: dict, dest: Path) -> None:
    src = WORK / "full" / f"{bite['episode']}.mp3"
    subprocess.check_call(
        [
            "ffmpeg", "-y", "-ss", f"{bite['start']:.2f}", "-t", f"{bite['duration']:.2f}",
            "-i", str(src), "-ac", "1", "-ar", "44100", str(dest),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def mix_audio(beat: Path, dest: Path) -> None:
    inputs = ["-i", str(beat)]
    filters = ["[0:a]volume=0.55[beat]"]
    labels = ["[beat]"]
    for i, bite in enumerate(BITES, start=1):
        clip = WORK / "audio" / f"bite-{bite['episode']}.wav"
        cut_bite(bite, clip)
        inputs += ["-i", str(clip)]
        delay = int(bite["video_at"] * 1000)
        filters.append(f"[{i}:a]adelay={delay}|{delay},volume=1.8[v{i}]")
        labels.append(f"[v{i}]")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0,volume=1.45,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    subprocess.check_call(
        ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[a]", "-ar", "44100", str(dest)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def quote_labels() -> list[str]:
    path = ROOT / "data" / "quotes.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ["mauerstrassenwetten Podcast", "Jahresrückblick 2026"]
    labels = []
    for row in data.get("quotes") or []:
        symbol = row.get("symbol")
        change = row.get("change_pct")
        if symbol is None or change is None:
            continue
        labels.append(f"{symbol} {change:+.2f}%")
    return labels or ["mauerstrassenwetten Podcast"]


def main() -> None:
    frames = WORK / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    cover = Image.open(ROOT / "media" / "cover.jpg").convert("RGB")
    quotes = quote_labels()
    total = int(DURATION * FPS)
    for i in range(total):
        frame = render_frame(i / FPS, cover, quotes)
        frame.save(frames / f"frame-{i:04d}.jpg", quality=86)
    beat = WORK / "beat.wav"
    mix = WORK / "mix.wav"
    synth_beat(beat, DURATION)
    mix_audio(beat, mix)
    mp4 = OUT_DIR / "rueckblick-2026.mp4"
    subprocess.check_call(
        [
            "ffmpeg", "-y",
            "-framerate", str(FPS),
            "-i", str(frames / "frame-%04d.jpg"),
            "-i", str(mix),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-crf", "26", "-preset", "medium",
            "-af", "volume=1.7",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", "-movflags", "+faststart",
            str(mp4),
        ]
    )
    poster = OUT_DIR / "rueckblick-2026.jpg"
    Image.open(frames / "frame-0090.jpg").save(poster, quality=86)
    print(mp4, mp4.stat().st_size)


if __name__ == "__main__":
    main()
