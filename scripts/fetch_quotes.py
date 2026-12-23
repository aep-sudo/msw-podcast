#!/usr/bin/env python3
"""Holt verzögerte US-Kurse und schreibt preview/data/quotes.json."""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "preview" / "data" / "quotes.json"

# Anzeigename, Stooq-Symbol, Yahoo-Symbol, Gruppe
SYMBOLS = [
    ("AAPL", "aapl.us", "AAPL", "mag7"),
    ("MSFT", "msft.us", "MSFT", "mag7"),
    ("NVDA", "nvda.us", "NVDA", "mag7"),
    ("GOOGL", "googl.us", "GOOGL", "mag7"),
    ("AMZN", "amzn.us", "AMZN", "mag7"),
    ("META", "meta.us", "META", "mag7"),
    ("TSLA", "tsla.us", "TSLA", "mag7"),
    ("AMD", "amd.us", "AMD", "tech"),
    ("AVGO", "avgo.us", "AVGO", "tech"),
    ("NFLX", "nflx.us", "NFLX", "tech"),
    ("PLTR", "pltr.us", "PLTR", "tech"),
    ("SPX", "^spx", "^GSPC", "index"),
    ("NDX", "^ndq", "^NDX", "index"),
    ("DJI", "^dji", "^DJI", "index"),
    ("VIX", "^vix", "^VIX", "index"),
    ("BTC", "btcusd", "BTC-USD", "crypto"),
]

NAMES = {
    "SPX": "S&P 500",
    "NDX": "Nasdaq 100",
    "DJI": "Dow",
    "VIX": "VIX",
    "BTC": "Bitcoin",
}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 msw-podcast-quotes"})
    with urllib.request.urlopen(req, timeout=25) as response:
        return response.read()


def pct(price: float, prev: float) -> float | None:
    if not prev:
        return None
    return round((price - prev) / prev * 100, 2)


def from_stooq() -> list[dict]:
    symbols = ",".join(item[1] for item in SYMBOLS)
    url = "https://stooq.com/q/l/?s=" + symbols + "&f=sd2t2ohlcvp&h&e=csv"
    raw = get(url).decode("utf-8", "replace")
    rows = list(csv.DictReader(io.StringIO(raw)))
    by_symbol = { (row.get("Symbol") or "").lower(): row for row in rows }
    quotes = []
    for display, stooq, _yahoo, group in SYMBOLS:
        row = by_symbol.get(stooq.lower())
        if not row:
            continue
        try:
            price = float(row["Close"])
            prev = float(row["Prev"])
        except (KeyError, TypeError, ValueError):
            continue
        if price <= 0:
            continue
        quotes.append({
            "symbol": display,
            "name": NAMES.get(display, display),
            "price": price,
            "change_pct": pct(price, prev),
            "group": group,
        })
    if len(quotes) < 8:
        raise RuntimeError(f"Stooq lieferte nur {len(quotes)} Kurse")
    return quotes


def from_yahoo() -> list[dict]:
    quotes = []
    for display, _stooq, yahoo, group in SYMBOLS:
        url = (
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            + urllib.parse.quote(yahoo)
            + "?interval=1d&range=5d"
        )
        payload = json.loads(get(url).decode("utf-8"))
        result = (payload.get("chart") or {}).get("result") or []
        if not result:
            continue
        meta = result[0].get("meta") or {}
        price = meta.get("regularMarketPrice")
        prev = meta.get("chartPreviousClose") or meta.get("previousClose")
        if price is None or prev is None:
            continue
        quotes.append({
            "symbol": display,
            "name": NAMES.get(display, display),
            "price": float(price),
            "change_pct": pct(float(price), float(prev)),
            "group": group,
        })
    if len(quotes) < 8:
        raise RuntimeError(f"Yahoo lieferte nur {len(quotes)} Kurse")
    return quotes


def main() -> int:
    source = None
    quotes = None
    errors = []
    for name, loader in (("stooq", from_stooq), ("yahoo", from_yahoo)):
        try:
            quotes = loader()
            source = name
            break
        except Exception as exc:  # noqa: BLE001 - Quelle darf ausfallen
            errors.append(f"{name}: {exc}")
    if not quotes:
        print("Kursabruf fehlgeschlagen: " + " | ".join(errors), file=sys.stderr)
        if OUT.is_file():
            print("Letzte gute quotes.json bleibt erhalten.")
            return 0
        return 1

    payload = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": source,
        "delayed": True,
        "quotes": quotes,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(quotes)} Kurse von {source} geschrieben.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
