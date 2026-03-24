from __future__ import annotations

import abc
import http.cookiejar
import json
import logging
from pathlib import Path
from urllib.parse import urljoin

import requests

logger = logging.getLogger(__name__)


class BaseAuth(abc.ABC):
    """Common interface for authentication strategies."""

    @abc.abstractmethod
    def apply(self, session: requests.Session) -> None:
        """Apply authentication to a requests Session."""

    @abc.abstractmethod
    def get_cookies_dict(self) -> dict[str, str]:
        """Return cookies as a plain dict (for Playwright / aiohttp)."""


class WPLoginAuth(BaseAuth):
    """Authenticate by POSTing to wp-login.php with username/password."""

    def __init__(self, site_url: str, username: str, password: str) -> None:
        self.site_url = site_url.rstrip("/")
        self.username = username
        self.password = password
        self._cookies: dict[str, str] = {}

    def apply(self, session: requests.Session) -> None:
        login_url = urljoin(self.site_url + "/", "wp-login.php")
        payload = {
            "log": self.username,
            "pwd": self.password,
            "wp-submit": "Log In",
            "redirect_to": urljoin(self.site_url + "/", "wp-admin/"),
            "testcookie": "1",
        }
        session.cookies.set("wordpress_test_cookie", "WP+Cookie+check")
        resp = session.post(login_url, data=payload, allow_redirects=False)

        if resp.status_code not in (200, 302):
            raise RuntimeError(f"WP login failed with status {resp.status_code}")

        # Check we actually got auth cookies
        cookie_names = [c.name for c in session.cookies]
        has_auth = any(
            name.startswith("wordpress_logged_in") or name.startswith("wordpress_sec")
            for name in cookie_names
        )
        if not has_auth:
            raise RuntimeError(
                "WP login did not return authentication cookies. "
                "Check credentials or if the site uses a custom login."
            )

        self._cookies = {c.name: c.value for c in session.cookies}
        logger.info("WordPress login successful for user '%s'", self.username)

    def get_cookies_dict(self) -> dict[str, str]:
        return dict(self._cookies)


class CookieFileAuth(BaseAuth):
    """Load cookies from a Netscape cookie file or a JSON cookie array."""

    def __init__(self, cookies_file: str) -> None:
        self.cookies_file = cookies_file
        self._cookies: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        path = Path(self.cookies_file)
        if not path.exists():
            raise FileNotFoundError(f"Cookie file not found: {self.cookies_file}")

        text = path.read_text(encoding="utf-8").strip()

        # Try JSON first (array of {name, value, domain, ...})
        if text.startswith("["):
            self._load_json(text)
        else:
            self._load_netscape(path)

        logger.info("Loaded %d cookies from '%s'", len(self._cookies), self.cookies_file)

    def _load_json(self, text: str) -> None:
        data = json.loads(text)
        for entry in data:
            name = entry.get("name", "")
            value = entry.get("value", "")
            if name:
                self._cookies[name] = value

    def _load_netscape(self, path: Path) -> None:
        jar = http.cookiejar.MozillaCookieJar(str(path))
        jar.load(ignore_discard=True, ignore_expires=True)
        for cookie in jar:
            self._cookies[cookie.name] = cookie.value or ""

    def apply(self, session: requests.Session) -> None:
        for name, value in self._cookies.items():
            session.cookies.set(name, value)

    def get_cookies_dict(self) -> dict[str, str]:
        return dict(self._cookies)


def create_auth(
    auth_method: str | None,
    site_url: str,
    wp_username: str | None = None,
    wp_password: str | None = None,
    cookies_file: str | None = None,
) -> BaseAuth | None:
    """Factory: create the appropriate auth handler or None."""
    if auth_method == "login":
        return WPLoginAuth(site_url, wp_username or "", wp_password or "")
    if auth_method == "cookies":
        return CookieFileAuth(cookies_file or "")
    return None
