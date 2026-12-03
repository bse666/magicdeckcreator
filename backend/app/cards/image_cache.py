"""Keep card images from Scryfall on local disk and serve them from there.

Images are fetched on first request from Scryfall's image server and stored
under ``IMAGE_CACHE_DIR`` (a Docker volume in production), so they survive
restarts and image updates. The file name is a hash of the source URL:
when Scryfall publishes a better scan the URL changes and the new image is
fetched, while the old file ages out. The layout (``v1/ab/<sha256>.<ext>``)
is versioned so later releases can keep reading existing caches.

Scryfall asks clients to identify themselves and to keep request rates
modest, so fetches send a User-Agent, run a few at a time with a short pause
between them, and failures are remembered for a while instead of retried.
"""

import asyncio
import hashlib
import logging
import os
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)

LAYOUT = "v1"
ALLOWED_HOSTS = {"cards.scryfall.io"}
CONTENT_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
FAILURE_TTL = 600.0  # seconds before a failed image is tried again
TOUCH_AFTER = 86400.0  # refresh a file's mtime (last use) at most once a day
PRUNE_EVERY = 200  # check the cache size after this many new files


@dataclass(frozen=True)
class CachedImage:
    path: Path
    media_type: str


class ImageFetchError(Exception):
    pass


def allowed_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname in ALLOWED_HOSTS


class ImageCache:
    def __init__(
        self,
        directory: Path,
        *,
        max_bytes: int,
        max_age_days: float,
        user_agent: str,
        concurrency: int = 4,
        pause: float = 0.05,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.root = directory / LAYOUT
        self.max_bytes = max_bytes
        self.max_age = max_age_days * 86400
        self.user_agent = user_agent
        self.pause = pause
        self.transport = transport
        self._slots = asyncio.Semaphore(concurrency)
        self._pending: dict[str, asyncio.Future[CachedImage]] = {}
        self._failed: dict[str, float] = {}
        self._writes = 0
        self._client: httpx.AsyncClient | None = None
        self._tasks: set[asyncio.Task[int]] = set()
        self.enabled = self._prepare()

    def _prepare(self) -> bool:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            probe = self.root / ".write-test"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError as error:
            logger.warning("Image cache disabled, %s is not writable: %s", self.root, error)
            return False
        return True

    def _key(self, url: str) -> str:
        return hashlib.sha256(url.encode()).hexdigest()

    def _find(self, key: str) -> CachedImage | None:
        folder = self.root / key[:2]
        for media_type, extension in CONTENT_TYPES.items():
            path = folder / f"{key}.{extension}"
            if path.is_file():
                return CachedImage(path, media_type)
        return None

    def _touch(self, path: Path) -> None:
        try:
            if time.time() - path.stat().st_mtime > TOUCH_AFTER:
                os.utime(path)
        except OSError:
            pass

    async def get(self, url: str) -> CachedImage:
        """The cached file for an image URL, fetching it once if needed."""
        if not allowed_url(url):
            raise ImageFetchError("image host not allowed")
        key = self._key(url)
        cached = self._find(key)
        if cached is not None:
            self._touch(cached.path)
            return cached
        failed_at = self._failed.get(key)
        if failed_at is not None and time.monotonic() - failed_at < FAILURE_TTL:
            raise ImageFetchError("recently failed")
        pending = self._pending.get(key)
        if pending is not None:
            return await asyncio.shield(pending)
        future: asyncio.Future[CachedImage] = asyncio.get_running_loop().create_future()
        self._pending[key] = future
        try:
            result = await self._fetch(url, key)
        except BaseException as error:
            self._failed[key] = time.monotonic()
            future.set_exception(error)
            future.exception()  # mark as retrieved when nobody else waits
            raise
        else:
            self._failed.pop(key, None)
            future.set_result(result)
            return result
        finally:
            del self._pending[key]

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers={"User-Agent": self.user_agent, "Accept": "image/*"},
                timeout=httpx.Timeout(20.0),
                follow_redirects=False,
                transport=self.transport,
            )
        return self._client

    async def _fetch(self, url: str, key: str) -> CachedImage:
        async with self._slots:
            try:
                async with self._http().stream("GET", url) as response:
                    media_type = response.headers.get("content-type", "").split(";")[0].strip()
                    if response.status_code != 200 or media_type not in CONTENT_TYPES:
                        raise ImageFetchError(f"HTTP {response.status_code} {media_type}")
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_IMAGE_BYTES:
                            raise ImageFetchError("image too large")
            except httpx.HTTPError as error:
                raise ImageFetchError(str(error)) from error
            finally:
                await asyncio.sleep(self.pause)
        path = self.root / key[:2] / f"{key}.{CONTENT_TYPES[media_type]}"
        await asyncio.to_thread(self._write, path, bytes(body))
        self._writes += 1
        if self._writes % PRUNE_EVERY == 0:
            task = asyncio.create_task(asyncio.to_thread(self.prune))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return CachedImage(path, media_type)

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        temporary.write_bytes(data)
        os.replace(temporary, path)

    def _files(self) -> Iterator[tuple[Path, os.stat_result]]:
        for path in self.root.glob("*/*"):
            if path.name.startswith("."):
                continue
            try:
                yield path, path.stat()
            except OSError:
                continue

    def prune(self) -> int:
        """Delete images unused for longer than the retention time, then the
        least recently used ones while the cache is over its size limit."""
        if not self.enabled:
            return 0
        now = time.time()
        files = sorted(self._files(), key=lambda item: item[1].st_mtime)
        total = sum(stat.st_size for _, stat in files)
        removed = 0
        for path, stat in files:
            too_old = self.max_age > 0 and now - stat.st_mtime > self.max_age
            too_big = self.max_bytes > 0 and total > self.max_bytes
            if not (too_old or too_big):
                break
            try:
                path.unlink()
            except OSError:
                continue
            total -= stat.st_size
            removed += 1
        if removed:
            logger.info("Image cache: removed %d old images", removed)
        return removed

    def usage(self) -> tuple[int, int]:
        """Number of cached images and their size in bytes."""
        files = list(self._files())
        return len(files), sum(stat.st_size for _, stat in files)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
