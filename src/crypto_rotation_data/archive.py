"""Binance public-archive discovery and reliable downloads."""

from __future__ import annotations

import hashlib
import time
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

ARCHIVE_LIST_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
ARCHIVE_FILE_URL = "https://data.binance.vision"
REST_URL = "https://api.binance.com"
HOUR_MS = 60 * 60 * 1000


@dataclass(frozen=True)
class ArchiveObject:
    key: str
    symbol: str
    kind: str
    period_start: datetime
    period_end: datetime

    @property
    def url(self) -> str:
        return f"{ARCHIVE_FILE_URL}/{self.key}"


class BinanceClient:
    def __init__(self, attempts: int = 5, timeout: float = 60.0) -> None:
        self.attempts = attempts
        self.client = httpx.Client(timeout=timeout, follow_redirects=True)

    def close(self) -> None:
        self.client.close()

    def _get(self, url: str, **kwargs: object) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(self.attempts):
            try:
                response = self.client.get(url, **kwargs)
                if response.status_code in {429, 500, 502, 503, 504}:
                    response.raise_for_status()
                return response
            except (httpx.HTTPError, httpx.TimeoutException) as error:
                last_error = error
                if attempt == self.attempts - 1:
                    raise
                time.sleep(min(30.0, 1.0 * (2**attempt)))
        raise RuntimeError("unreachable") from last_error

    @staticmethod
    def _xml_items(content: bytes) -> tuple[list[str], list[str], str | None]:
        root = ET.fromstring(content)
        namespace = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
        prefixes = [node.text or "" for node in root.findall("s3:CommonPrefixes/s3:Prefix", namespace)]
        keys = [node.text or "" for node in root.findall("s3:Contents/s3:Key", namespace)]
        token = root.findtext("s3:NextContinuationToken", namespaces=namespace)
        return prefixes, keys, token

    def list_keys(self, prefix: str, delimiter: str | None = None) -> Iterable[tuple[list[str], list[str]]]:
        token: str | None = None
        while True:
            params: dict[str, str] = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
            if delimiter:
                params["delimiter"] = delimiter
            if token:
                params["continuation-token"] = token
            response = self._get(ARCHIVE_LIST_URL, params=params)
            response.raise_for_status()
            prefixes, keys, token = self._xml_items(response.content)
            yield prefixes, keys
            if not token:
                break

    def discover_symbols(self) -> list[str]:
        symbols: set[str] = set()
        for root_prefix in ("data/spot/monthly/klines/", "data/spot/daily/klines/"):
            for prefixes, _ in self.list_keys(root_prefix, delimiter="/"):
                for prefix in prefixes:
                    symbol = prefix.rstrip("/").split("/")[-1]
                    if symbol.endswith("USDT"):
                        symbols.add(symbol)
        return sorted(symbols)

    def archive_objects(
        self, symbol: str, start: date, end: date, kind: str = "monthly"
    ) -> list[ArchiveObject]:
        prefix = f"data/spot/{kind}/klines/{symbol}/1h/"
        result: list[ArchiveObject] = []
        for _, keys in self.list_keys(prefix):
            for key in keys:
                filename = key.rsplit("/", 1)[-1]
                stem = filename.removesuffix(".zip")
                expected = f"{symbol}-1h-"
                if not stem.startswith(expected):
                    continue
                period = stem.removeprefix(expected)
                try:
                    if kind == "monthly":
                        period_start = datetime.strptime(period, "%Y-%m").replace(tzinfo=UTC)
                        next_month = (period_start.replace(day=28) + timedelta(days=4)).replace(day=1)
                        period_end = next_month - timedelta(microseconds=1)
                    else:
                        period_start = datetime.strptime(period, "%Y-%m-%d").replace(tzinfo=UTC)
                        period_end = period_start + timedelta(days=1) - timedelta(microseconds=1)
                except ValueError:
                    continue
                if period_end.date() >= start and period_start.date() <= end:
                    result.append(ArchiveObject(key, symbol, f"archive_{kind}", period_start, period_end))
        return sorted(result, key=lambda item: item.key)

    def download(self, obj: ArchiveObject, destination: Path) -> tuple[str, str | None]:
        """Download atomically and return (actual_sha256, advertised_sha256)."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        response = self._get(obj.url)
        response.raise_for_status()
        digest = hashlib.sha256(response.content).hexdigest()
        checksum: str | None = None
        checksum_response = self._get(f"{obj.url}.CHECKSUM")
        if checksum_response.status_code == 200:
            checksum = checksum_response.text.strip().split()[0].lower()
            if checksum and checksum != digest:
                raise ValueError(f"SHA256 mismatch for {obj.key}")
        elif checksum_response.status_code not in {403, 404}:
            checksum_response.raise_for_status()
        temporary = destination.with_suffix(destination.suffix + ".part")
        temporary.write_bytes(response.content)
        temporary.replace(destination)
        return digest, checksum

    def exchange_info(self) -> dict:
        response = self._get(f"{REST_URL}/api/v3/exchangeInfo")
        response.raise_for_status()
        return response.json()

    def klines(self, symbol: str, start: datetime, end: datetime) -> list[list]:
        rows: list[list] = []
        cursor = int(start.timestamp() * 1000)
        end_ms = int(end.timestamp() * 1000)
        while cursor <= end_ms:
            response = self._get(
                f"{REST_URL}/api/v3/klines",
                params={
                    "symbol": symbol,
                    "interval": "1h",
                    "startTime": str(cursor),
                    "endTime": str(end_ms),
                    "limit": "1000",
                },
            )
            response.raise_for_status()
            batch = response.json()
            if not batch:
                break
            rows.extend(batch)
            cursor = int(batch[-1][0]) + HOUR_MS
            if len(batch) < 1000:
                break
        return rows
