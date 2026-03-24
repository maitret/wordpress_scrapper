from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_PLAYWRIGHT_AVAILABLE = False
try:
    from playwright.sync_api import sync_playwright  # noqa: F401

    _PLAYWRIGHT_AVAILABLE = True
except ImportError:
    pass


class PlaywrightRenderer:
    """Render pages with a headless browser to capture JS-generated content."""

    def __init__(self, cookies: dict[str, str] | None = None, timeout: int = 30_000) -> None:
        if not _PLAYWRIGHT_AVAILABLE:
            raise RuntimeError(
                "Playwright is not installed. Install it with: "
                "pip install playwright && playwright install chromium"
            )
        self.cookies = cookies or {}
        self.timeout = timeout
        self._pw = None
        self._browser = None

    def start(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=True)
        logger.info("Playwright browser started")

    def stop(self) -> None:
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()
        self._browser = None
        self._pw = None
        logger.info("Playwright browser stopped")

    def render_page(self, url: str) -> str:
        """Navigate to *url*, wait for network idle, return final HTML."""
        if not self._browser:
            self.start()

        context = self._browser.new_context()
        if self.cookies:
            from urllib.parse import urlparse

            parsed = urlparse(url)
            domain = parsed.netloc.split(":")[0]
            cookie_list = [
                {
                    "name": name,
                    "value": value,
                    "domain": domain,
                    "path": "/",
                }
                for name, value in self.cookies.items()
            ]
            context.add_cookies(cookie_list)

        page = context.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=self.timeout)
            html = page.content()
        finally:
            page.close()
            context.close()

        return html

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()


def is_playwright_available() -> bool:
    return _PLAYWRIGHT_AVAILABLE
