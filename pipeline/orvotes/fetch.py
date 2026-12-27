import hashlib
import json
import threading
import time
import zipfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel

from orvotes.errors import StageError
from orvotes.lookups import load_yaml
from orvotes.paths import Paths

RETRY_WAITS = (2, 8, 32)
REQUESTS_PER_HOST = 2
USER_AGENT = f"oregon-votes-atlas/{version('orvotes')} (+https://mrballistic.com)"


class UrlFile(BaseModel):
    source_id: str
    url: str
    file: str


class FetchConfig(BaseModel):
    urls: list[UrlFile] = []
    by_hand: list[UrlFile] = []  # `url` is a page that only a person can download from


def load_config() -> FetchConfig:
    return FetchConfig(**load_yaml("sources.yaml"))


def is_zip(content: bytes) -> bool:
    return zipfile.is_zipfile(BytesIO(content))


def is_pdf(content: bytes) -> bool:
    return content.startswith(b"%PDF-")


def is_gzip(content: bytes) -> bool:
    return content.startswith(b"\x1f\x8b")


def is_place_table(content: bytes) -> bool:
    return content.startswith(b"USPS\t")


_VALID = {".zip": is_zip, ".pdf": is_pdf, ".gz": is_gzip, ".txt": is_place_table}


def fetch_all(
    paths: Paths,
    client: httpx.Client,
    sleep: Callable[[float], None] = time.sleep,
    config: FetchConfig | None = None,
    only: str | None = None,
) -> None:
    """Download every configured source, skipping files that are already present and unchanged."""
    config = config or load_config()
    fetcher = _Fetcher(paths.raw, client, sleep)
    try:
        fetcher.save_all(
            (f.source_id, f.file, f.url, _VALID[Path(f.file).suffix])
            for f in config.urls
            if only in (None, f.source_id)
        )
        for item in config.by_hand:
            if only in (None, item.source_id):
                fetcher.expect(item)
    finally:
        fetcher.write_manifest()


Job = tuple[str, str, str, Callable[[bytes], bool]]


class _Fetcher:
    def __init__(self, raw: Path, client: httpx.Client, sleep: Callable[[float], None]) -> None:
        self.raw = raw
        self._client = client
        self._sleep = sleep
        self._lock = threading.Lock()
        self._hosts: dict[str, threading.Semaphore] = {}
        self._manifest_path = raw / "_manifest.json"
        self._manifest: dict[str, dict[str, Any]] = (
            json.loads(self._manifest_path.read_text()) if self._manifest_path.exists() else {}
        )

    def save_all(self, jobs: Iterable[Job]) -> None:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(self._save, *job) for job in jobs]
            try:
                for future in as_completed(futures):
                    future.result()
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                raise

    def expect(self, item: UrlFile) -> None:
        """Record a file someone downloaded by hand, or say where to get it."""
        target = self.raw / item.source_id / item.file
        if not target.exists():
            raise StageError(
                2, f"{item.source_id}: download this file from {item.url} in a browser, as {target}"
            )
        content = target.read_bytes()
        if not _VALID[target.suffix](content):
            raise StageError(2, f"{item.source_id}: {target} is not a {target.suffix[1:]} file")
        self._record(f"{item.source_id}/{item.file}", item.url, content)

    def _save(self, source_id: str, file: str, url: str, valid: Callable[[bytes], bool]) -> None:
        key, target = f"{source_id}/{file}", self.raw / source_id / file
        known = self._manifest.get(key)
        if known and target.exists() and _sha256(target.read_bytes()) == known["sha256"]:
            return
        content = self._get(source_id, url, valid)
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        partial.write_bytes(content)
        partial.replace(target)
        self._record(key, url, content)

    def _record(self, key: str, url: str, content: bytes) -> None:
        digest = _sha256(content)
        if self._manifest.get(key, {}).get("sha256") == digest:
            return
        entry = {
            "url": url,
            "retrieved": datetime.now(UTC).isoformat(timespec="seconds"),
            "bytes": len(content),
            "sha256": digest,
        }
        with self._lock:
            self._manifest[key] = entry

    def _get(self, source_id: str, url: str, valid: Callable[[bytes], bool]) -> bytes:
        with self._lock:
            host = self._hosts.setdefault(
                urlsplit(url).netloc, threading.Semaphore(REQUESTS_PER_HOST)
            )
        problem = ""
        for wait in (*RETRY_WAITS, None):
            try:
                with host:
                    response = self._client.get(url)
                response.raise_for_status()
                if valid(response.content):
                    return response.content
                problem = "the response is not the expected file type"
            except httpx.HTTPError as error:
                problem = str(error) or type(error).__name__
            if wait is not None:
                self._sleep(wait)
        raise StageError(2, f"{source_id}: could not download {url}: {problem}")

    def write_manifest(self) -> None:
        self.raw.mkdir(parents=True, exist_ok=True)
        self._manifest_path.write_text(json.dumps(self._manifest, indent=2, sort_keys=True))


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def new_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(30, read=180),
        follow_redirects=True,
    )
