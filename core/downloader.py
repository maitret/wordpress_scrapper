from __future__ import annotations

import asyncio
import logging
import time
from pathlib import PurePosixPath
from urllib.parse import urlparse

import aiohttp
import requests
from requests.adapters import HTTPAdapter, Retry

from config import ScrapeConfig
from core.auth import BaseAuth

logger = logging.getLogger(__name__)


class Downloader:
    """HTTP client with retry, rate-limiting and optional authentication."""

    def __init__(self, config: ScrapeConfig, auth: BaseAuth | None = None) -> None:
        self.config = config
        self.auth = auth
        self._session = self._build_session()
        self._last_request_time: float = 0

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update({
            "User-Agent": self.config.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        })
        retry = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("http://", adapter)
        session.mount("https://", adapter)

        if self.auth:
            self.auth.apply(session)

        return session

    def _rate_limit(self) -> None:
        if self.config.delay > 0:
            elapsed = time.monotonic() - self._last_request_time
            wait = self.config.delay - elapsed
            if wait > 0:
                time.sleep(wait)
        self._last_request_time = time.monotonic()

    def download_page(self, url: str) -> str | None:
        """Download an HTML page. Returns HTML string or None on failure."""
        self._rate_limit()
        try:
            resp = self._session.get(url, timeout=30)
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or "utf-8"
            return resp.text
        except requests.RequestException as exc:
            logger.warning("Failed to download page %s: %s", url, exc)
            return None

    def download_resource(self, url: str) -> bytes | None:
        """Download a binary resource. Returns bytes or None on failure."""
        self._rate_limit()
        try:
            resp = self._session.get(url, timeout=30, stream=True)
            resp.raise_for_status()
            return resp.content
        except requests.RequestException as exc:
            logger.warning("Failed to download resource %s: %s", url, exc)
            return None

    def close(self) -> None:
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---------------------------------------------------------------------------
# Async downloader for concurrency > 1
# ---------------------------------------------------------------------------

class AsyncDownloader:
    """Asynchronous HTTP client using aiohttp for concurrent downloads."""

    def __init__(self, config: ScrapeConfig, auth: BaseAuth | None = None) -> None:
        self.config = config
        self.auth = auth
        self._semaphore = asyncio.Semaphore(config.concurrency)
        self._session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        jar = aiohttp.CookieJar(unsafe=True)
        if self.auth:
            cookies = self.auth.get_cookies_dict()
            for name, value in cookies.items():
                jar.update_cookies({name: value})

        self._session = aiohttp.ClientSession(
            headers={
                "User-Agent": self.config.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
            cookie_jar=jar,
            timeout=aiohttp.ClientTimeout(total=30),
        )

    async def close(self) -> None:
        if self._session:
            await self._session.close()
            self._session = None

    async def download_page(self, url: str) -> str | None:
        async with self._semaphore:
            if self.config.delay > 0:
                await asyncio.sleep(self.config.delay)
            try:
                async with self._session.get(url) as resp:
                    if resp.status >= 400:
                        logger.warning("HTTP %d for %s", resp.status, url)
                        return None
                    return await resp.text()
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                logger.warning("Async download failed for %s: %s", url, exc)
                return None

    async def download_resource(self, url: str) -> bytes | None:
        async with self._semaphore:
            if self.config.delay > 0:
                await asyncio.sleep(self.config.delay)
            try:
                async with self._session.get(url) as resp:
                    if resp.status >= 400:
                        logger.warning("HTTP %d for resource %s", resp.status, url)
                        return None
                    return await resp.read()
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                logger.warning("Async resource download failed for %s: %s", url, exc)
                return None

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, *exc):
        await self.close()
