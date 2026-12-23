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

# Tagesänderung darüber ist für Indizes und Megacaps unplausibel.
MAX_ABS_CHANGE = 25.0
GUARDED_GROUPS = {"mag7", "tech", "index"}
CROSSCHECK = (
    ("AAPL", "aapl.us", "AAPL", "AAPL"),
    ("NVDA", "nvda.us", "NVDA", "NVDA"),
    ("SPX", "^spx", "^GSPC", ".SPX"),
)
CROSSCHECK_TOLERANCE = 0.5


def get(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 msw-podcast-quotes"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def pct(price: float, prev: float) -> float | None:
    if not prev:
        return None
    return round((price / prev - 1) * 100, 2)


def quote_row(display: str, price: float, prev: float, group: str) -> dict | None:
    change = pct(price, prev)
    if change is None:
        return None
    if group in GUARDED_GROUPS and abs(change) > MAX_ABS_CHANGE:
        print(
            f"Übersprungen: {display} Änderung {change}% liegt über {MAX_ABS_CHANGE}%.",
            file=sys.stderr,
        )
        return None
    return {
        "symbol": display,
        "name": NAMES.get(display, display),
        "price": price,
        "change_pct": change,
        "group": group,
    }


def from_stooq() -> list[dict]:
    symbols = ",".join(item[1] for item in SYMBOLS)
    url = "https://stooq.com/q/l/?s=" + symbols + "&f=sd2t2ohlcvp&h&e=csv"
    raw = get(url, timeout=12).decode("utf-8", "replace")
    rows = list(csv.DictReader(io.StringIO(raw)))
    by_symbol = {(row.get("Symbol") or "").lower(): row for row in rows}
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
        if price <= 0 or prev <= 0:
            continue
        item = quote_row(display, price, prev, group)
        if item:
            quotes.append(item)
    if len(quotes) < 8:
        raise RuntimeError(f"Stooq lieferte nur {len(quotes)} Kurse")
    return quotes


def yahoo_chart(symbol: str, range_: str, interval: str) -> dict:
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(symbol)
        + f"?interval={interval}&range={range_}"
    )
    payload = json.loads(get(url).decode("utf-8"))
    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise RuntimeError(f"Yahoo ohne Daten für {symbol}")
    return result[0]


def previous_close_from_daily(result: dict) -> float | None:
    """Vortagesschluss aus range=5d. Eine fehlende Kerze wird nicht übersprungen."""
    stamps = result.get("timestamp") or []
    closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    bars = []
    for stamp, close in zip(stamps, closes):
        day = datetime.fromtimestamp(stamp, timezone.utc).date()
        bars.append((day, close))
    if len(bars) < 2:
        return None
    # Die letzte Kerze ist die laufende oder gerade beendete Sitzung.
    previous = bars[-2][1]
    if previous is None:
        return None
    return float(previous)


def spark_series(symbol: str) -> list[float]:
    try:
        result = yahoo_chart(symbol, "5d", "1d")
    except Exception:  # noqa: BLE001 - Sparkline ist optional
        return []
    closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    values = [round(float(close), 4) for close in closes if close is not None]
    return values[-8:]


def yahoo_previous_close(symbol: str) -> tuple[float, float]:
    # range=1d: chartPreviousClose ist der Schluss des vorherigen Handelstags.
    # range=5d setzt chartPreviousClose auf den Schluss vor dem Fenster.
    result = yahoo_chart(symbol, "1d", "1d")
    meta = result.get("meta") or {}
    price = meta.get("regularMarketPrice")
    prev = meta.get("previousClose")
    if prev is None:
        prev = meta.get("chartPreviousClose")
    if price is None or prev is None:
        daily = yahoo_chart(symbol, "5d", "1d")
        meta = daily.get("meta") or meta
        price = meta.get("regularMarketPrice") if price is None else price
        prev = previous_close_from_daily(daily)
    if price is None or prev is None:
        raise RuntimeError(f"Kein Vortagesschluss für {symbol}")
    return float(price), float(prev)


def from_yahoo() -> list[dict]:
    quotes = []
    for display, _stooq, yahoo, group in SYMBOLS:
        try:
            price, prev = yahoo_previous_close(yahoo)
        except Exception as exc:  # noqa: BLE001 - einzelner Titel darf fehlen
            print(f"Yahoo {display}: {exc}", file=sys.stderr)
            continue
        if price <= 0 or prev <= 0:
            continue
        item = quote_row(display, price, prev, group)
        if item:
            quotes.append(item)
    if len(quotes) < 8:
        raise RuntimeError(f"Yahoo lieferte nur {len(quotes)} Kurse")
    return quotes


def stooq_change(stooq_symbol: str) -> float | None:
    url = "https://stooq.com/q/l/?s=" + stooq_symbol + "&f=sd2t2ohlcvp&h&e=csv"
    raw = get(url, timeout=12).decode("utf-8", "replace")
    rows = list(csv.DictReader(io.StringIO(raw)))
    if not rows:
        return None
    price = float(rows[0]["Close"])
    prev = float(rows[0]["Prev"])
    return pct(price, prev)


def cnbc_changes() -> dict[str, float]:
    symbols = "|".join(item[3] for item in CROSSCHECK)
    url = (
        "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
        "?symbols=" + urllib.parse.quote(symbols, safe="|.")
        + "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json&events=1"
    )
    payload = json.loads(get(url).decode("utf-8"))
    found = {}
    for row in (payload.get("FormattedQuoteResult") or {}).get("FormattedQuote") or []:
        symbol = row.get("symbol")
        raw = str(row.get("change_pct") or "").replace("%", "").replace("+", "").strip()
        try:
            found[symbol] = float(raw)
        except ValueError:
            continue
    return found


def yahoo_change(yahoo_symbol: str) -> float:
    price, prev = yahoo_previous_close(yahoo_symbol)
    change = pct(price, prev)
    if change is None:
        raise RuntimeError(f"Yahoo ohne Änderung für {yahoo_symbol}")
    return change


def crosscheck(quotes: list[dict], primary: str) -> str:
    by_symbol = {item["symbol"]: item for item in quotes}
    source = None
    references: dict[str, float] = {}
    if primary != "stooq":
        try:
            for display, stooq, _yahoo, _cnbc in CROSSCHECK:
                change = stooq_change(stooq)
                if change is None:
                    raise RuntimeError(f"Stooq ohne Änderung für {display}")
                references[display] = change
            source = "stooq"
        except Exception as exc:  # noqa: BLE001
            print(f"Stooq-Gegenprobe nicht möglich: {exc}", file=sys.stderr)
    if source is None and primary != "yahoo":
        try:
            for display, _stooq, yahoo, _cnbc in CROSSCHECK:
                references[display] = yahoo_change(yahoo)
            source = "yahoo"
        except Exception as exc:  # noqa: BLE001
            print(f"Yahoo-Gegenprobe nicht möglich: {exc}", file=sys.stderr)
            references = {}
    if source is None:
        cnbc = cnbc_changes()
        for display, _stooq, _yahoo, cnbc_symbol in CROSSCHECK:
            if cnbc_symbol not in cnbc:
                raise RuntimeError(f"CNBC ohne Änderung für {display}")
            references[display] = cnbc[cnbc_symbol]
        source = "cnbc"

    problems = []
    for display, _stooq, _yahoo, _cnbc in CROSSCHECK:
        quote = by_symbol.get(display)
        if not quote or quote.get("change_pct") is None:
            problems.append(f"{display} fehlt")
            continue
        delta = abs(quote["change_pct"] - references[display])
        print(
            f"Gegenprobe {display}: {quote['change_pct']}% vs {source} "
            f"{references[display]}% (Delta {delta:.2f})"
        )
        if delta > CROSSCHECK_TOLERANCE:
            problems.append(
                f"{display} {quote['change_pct']}% weicht von {source} "
                f"{references[display]}% um {delta:.2f} Punkte ab"
            )
    if problems:
        raise RuntimeError("Gegenprobe fehlgeschlagen: " + "; ".join(problems))
    return source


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

    yahoo_by_display = {display: yahoo for display, _stooq, yahoo, _group in SYMBOLS}
    for item in quotes:
        if item.get("spark"):
            continue
        spark = spark_series(yahoo_by_display.get(item["symbol"], item["symbol"]))
        if spark:
            item["spark"] = spark

    try:
        checked_against = crosscheck(quotes, source)
    except Exception as exc:  # noqa: BLE001
        print(f"Kursabruf verworfen: {exc}", file=sys.stderr)
        if OUT.is_file():
            print("Letzte gute quotes.json bleibt erhalten.")
            return 0
        return 1

    payload = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": source,
        "checked_against": checked_against,
        "delayed": True,
        "quotes": quotes,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(quotes)} Kurse von {source} geschrieben, gegengeprüft mit {checked_against}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
