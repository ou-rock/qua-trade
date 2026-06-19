#!/usr/bin/env python3
"""Download and normalize daily US stock data.

Default output covers 2021-01-01 through 2024-12-31 for a small representative
US universe. The output is intended for offline UAT/backtest simulation, not as
a production market-data entitlement substitute.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


DEFAULT_SYMBOLS = ["SPY", "QQQ", "AAPL", "MSFT", "AMZN", "NVDA", "TSLA", "JPM", "XOM", "UNH"]
STOOQ_URL_TEMPLATE = "https://stooq.com/q/d/l/?s={symbol}.us&d1={start}&d2={end}&i=d"
YAHOO_URL_TEMPLATE = (
    "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?period1={period1}&period2={period2}&interval=1d&events=history&includeAdjustedClose=true"
)
OUTPUT_COLUMNS = ["date", "symbol", "open", "high", "low", "close", "adjusted_close", "volume", "source"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download daily US stock data.")
    parser.add_argument(
        "--source",
        choices=["yahoo", "stooq"],
        default="yahoo",
        help="Data source. Yahoo is the default because Stooq can require browser verification.",
    )
    parser.add_argument("--start", default="2021-01-01", help="Start date, YYYY-MM-DD.")
    parser.add_argument("--end", default="2024-12-31", help="End date, YYYY-MM-DD.")
    parser.add_argument(
        "--symbols",
        default=",".join(DEFAULT_SYMBOLS),
        help="Comma-separated ticker list without .US suffix.",
    )
    parser.add_argument(
        "--out-dir",
        default="data/quant_trading_acceptance/us_daily_2021_2024",
        help="Output directory.",
    )
    parser.add_argument("--timeout-sec", type=float, default=20)
    return parser.parse_args()


def compact_date(value: str) -> str:
    parsed = dt.date.fromisoformat(value)
    return parsed.strftime("%Y%m%d")


def unix_timestamp(value: str, add_days: int = 0) -> int:
    parsed = dt.date.fromisoformat(value) + dt.timedelta(days=add_days)
    instant = dt.datetime(parsed.year, parsed.month, parsed.day, tzinfo=dt.timezone.utc)
    return int(instant.timestamp())


def fetch_raw(source: str, symbol: str, start: str, end: str, timeout_sec: float) -> tuple[str, str]:
    if source == "stooq":
        url = STOOQ_URL_TEMPLATE.format(symbol=symbol.lower(), start=compact_date(start), end=compact_date(end))
    elif source == "yahoo":
        url = YAHOO_URL_TEMPLATE.format(
            symbol=symbol.upper(),
            period1=unix_timestamp(start),
            period2=unix_timestamp(end, add_days=1),
        )
    else:
        raise ValueError(f"unsupported source: {source}")

    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 quant-uat-data/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout_sec) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"failed to download {symbol} from {url}: {exc}") from exc
    return url, raw


def normalize_rows(source: str, symbol: str, raw: str) -> list[dict[str, Any]]:
    if source == "yahoo":
        return normalize_yahoo_rows(symbol, raw)
    if source == "stooq":
        return normalize_stooq_rows(symbol, raw)
    raise ValueError(f"unsupported source: {source}")


def normalize_stooq_rows(symbol: str, raw_csv: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(raw_csv.splitlines())
    required = {"Date", "Open", "High", "Low", "Close", "Volume"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise ValueError(f"{symbol}: missing required columns, got {reader.fieldnames}")

    rows: list[dict[str, Any]] = []
    seen_dates: set[str] = set()
    for row in reader:
        date = row["Date"]
        if date in seen_dates:
            raise ValueError(f"{symbol}: duplicate date {date}")
        seen_dates.add(date)

        open_px = float(row["Open"])
        high_px = float(row["High"])
        low_px = float(row["Low"])
        close_px = float(row["Close"])
        volume = int(float(row["Volume"]))

        if min(open_px, high_px, low_px, close_px) <= 0:
            raise ValueError(f"{symbol} {date}: non-positive OHLC")
        if low_px > min(open_px, close_px) or high_px < max(open_px, close_px):
            raise ValueError(f"{symbol} {date}: inconsistent OHLC")
        if volume < 0:
            raise ValueError(f"{symbol} {date}: negative volume")

        rows.append(
            {
                "date": date,
                "symbol": symbol.upper(),
                "open": f"{open_px:.6f}",
                "high": f"{high_px:.6f}",
                "low": f"{low_px:.6f}",
                "close": f"{close_px:.6f}",
                "adjusted_close": f"{close_px:.6f}",
                "volume": str(volume),
                "source": "stooq",
            }
        )

    rows.sort(key=lambda item: item["date"])
    if not rows:
        raise ValueError(f"{symbol}: no rows returned")
    return rows


def normalize_yahoo_rows(symbol: str, raw_json: str) -> list[dict[str, Any]]:
    payload = json.loads(raw_json)
    chart = payload.get("chart", {})
    error = chart.get("error")
    if error:
        raise ValueError(f"{symbol}: yahoo error {error}")

    results = chart.get("result") or []
    if not results:
        raise ValueError(f"{symbol}: no yahoo chart result")

    result = results[0]
    timestamps = result.get("timestamp") or []
    indicators = result.get("indicators", {})
    quote = (indicators.get("quote") or [{}])[0]
    adjclose = (indicators.get("adjclose") or [{}])[0].get("adjclose") or []

    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    rows: list[dict[str, Any]] = []
    for idx, timestamp in enumerate(timestamps):
        values = [
            opens[idx] if idx < len(opens) else None,
            highs[idx] if idx < len(highs) else None,
            lows[idx] if idx < len(lows) else None,
            closes[idx] if idx < len(closes) else None,
            volumes[idx] if idx < len(volumes) else None,
        ]
        if any(item is None for item in values):
            continue

        open_px = float(values[0])
        high_px = float(values[1])
        low_px = float(values[2])
        close_px = float(values[3])
        volume = int(float(values[4]))
        adjusted_close = (
            float(adjclose[idx])
            if idx < len(adjclose) and adjclose[idx] is not None
            else close_px
        )
        date = dt.datetime.fromtimestamp(int(timestamp), tz=dt.timezone.utc).date().isoformat()

        if min(open_px, high_px, low_px, close_px, adjusted_close) <= 0:
            raise ValueError(f"{symbol} {date}: non-positive OHLC/adjusted close")
        if low_px > min(open_px, close_px) or high_px < max(open_px, close_px):
            raise ValueError(f"{symbol} {date}: inconsistent OHLC")
        if volume < 0:
            raise ValueError(f"{symbol} {date}: negative volume")

        rows.append(
            {
                "date": date,
                "symbol": symbol.upper(),
                "open": f"{open_px:.6f}",
                "high": f"{high_px:.6f}",
                "low": f"{low_px:.6f}",
                "close": f"{close_px:.6f}",
                "adjusted_close": f"{adjusted_close:.6f}",
                "volume": str(volume),
                "source": "yahoo",
            }
        )

    rows.sort(key=lambda item: item["date"])
    if not rows:
        raise ValueError(f"{symbol}: no rows returned")
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    args = parse_args()
    out_dir = Path(args.out_dir)
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    if not symbols:
        raise SystemExit("No symbols supplied.")

    all_rows: list[dict[str, Any]] = []
    manifest: dict[str, Any] = {
        "source": args.source,
        "source_url_template": YAHOO_URL_TEMPLATE if args.source == "yahoo" else STOOQ_URL_TEMPLATE,
        "start": args.start,
        "end": args.end,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "symbols": {},
    }

    for symbol in symbols:
        url, raw = fetch_raw(args.source, symbol, args.start, args.end, args.timeout_sec)
        rows = normalize_rows(args.source, symbol, raw)
        symbol_path = out_dir / f"{symbol}.csv"
        write_csv(symbol_path, rows)
        all_rows.extend(rows)
        manifest["symbols"][symbol] = {
            "rows": len(rows),
            "first_date": rows[0]["date"],
            "last_date": rows[-1]["date"],
            "file": str(symbol_path),
            "sha256": sha256_file(symbol_path),
            "source_url": url,
        }
        print(f"{symbol}: {len(rows)} rows {rows[0]['date']}..{rows[-1]['date']}")

    all_rows.sort(key=lambda item: (item["date"], item["symbol"]))
    combined_path = out_dir / "us_daily_2021_2024.csv"
    write_csv(combined_path, all_rows)
    manifest["combined"] = {
        "rows": len(all_rows),
        "file": str(combined_path),
        "sha256": sha256_file(combined_path),
    }

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    print(f"combined: {len(all_rows)} rows -> {combined_path}")
    print(f"manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
