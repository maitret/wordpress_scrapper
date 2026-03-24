from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Callable
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from utils.url_utils import clean_url, get_domain, is_same_domain, normalize_url

logger = logging.getLogger(__name__)


@dataclass
class CrawlResult:
    """URLs discovered for a single page."""

    page_url: str
    html: str
    links: set[str] = field(default_factory=set)          # pages to follow
    resources: set[str] = field(default_factory=set)       # assets to download


class Crawler:
    """BFS crawler that discovers pages and resources on a WordPress site."""

    def __init__(
        self,
        start_url: str,
        max_depth: int = 0,
        exclude_patterns: list[str] | None = None,
    ) -> None:
        self.start_url = start_url.rstrip("/")
        self.domain = get_domain(start_url)
        self.max_depth = max_depth  # 0 = unlimited
        self.exclude_patterns = [
            re.compile(p) for p in (exclude_patterns or [])
        ]
        self.visited: set[str] = set()
        self._queue: deque[tuple[str, int]] = deque()  # (url, depth)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def crawl(
        self,
        fetch_fn: Callable[[str], str | None],
        progress_fn: Callable[[int, int], None] | None = None,
    ) -> list[CrawlResult]:
        """Run BFS crawl.  *fetch_fn(url)* must return HTML or None on error.

        Optionally populates the queue from sitemap.xml first.
        """
        results: list[CrawlResult] = []

        # Seed from sitemap
        sitemap_urls = self._parse_sitemap(fetch_fn)
        for u in sitemap_urls:
            clean = clean_url(u)
            if clean not in self.visited and not self._is_excluded(clean):
                self._queue.append((clean, 1))

        # Always ensure start URL is first
        start_clean = clean_url(self.start_url)
        if start_clean not in self.visited:
            self._queue.appendleft((start_clean, 0))

        total_discovered = len(self._queue)

        while self._queue:
            url, depth = self._queue.popleft()
            url = clean_url(url)

            if url in self.visited:
                continue
            if self._is_excluded(url):
                continue
            if not is_same_domain(url, self.domain):
                continue

            self.visited.add(url)

            html = fetch_fn(url)
            if html is None:
                continue

            result = self._extract(url, html)
            results.append(result)

            # Enqueue discovered links
            if self.max_depth == 0 or depth < self.max_depth:
                for link in result.links:
                    link = clean_url(link)
                    if link not in self.visited and not self._is_excluded(link):
                        self._queue.append((link, depth + 1))
                        total_discovered += 1

            if progress_fn:
                progress_fn(len(results), total_discovered)

            logger.info(
                "Crawled [%d/%d] %s (depth=%d, resources=%d)",
                len(results),
                total_discovered,
                url,
                depth,
                len(result.resources),
            )

        return results

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------

    def _extract(self, page_url: str, html: str) -> CrawlResult:
        """Parse HTML and extract links + resource URLs."""
        soup = BeautifulSoup(html, "lxml")
        result = CrawlResult(page_url=page_url, html=html)

        # --- <a href> ---
        for tag in soup.find_all("a", href=True):
            href = normalize_url(tag["href"], page_url)
            if is_same_domain(href, self.domain):
                parsed = urlparse(href)
                ext = PurePosixPath(parsed.path).suffix.lower()
                if ext in ("", ".html", ".htm", ".php"):
                    result.links.add(href)
                else:
                    result.resources.add(href)

        # --- <link href> (stylesheets, icons) ---
        for tag in soup.find_all("link", href=True):
            href = normalize_url(tag["href"], page_url)
            result.resources.add(href)

        # --- <script src> ---
        for tag in soup.find_all("script", src=True):
            src = normalize_url(tag["src"], page_url)
            result.resources.add(src)

        # --- <img src> + srcset ---
        for tag in soup.find_all("img"):
            if tag.get("src"):
                result.resources.add(normalize_url(tag["src"], page_url))
            if tag.get("data-src"):
                result.resources.add(normalize_url(tag["data-src"], page_url))
            if tag.get("srcset"):
                for entry in self._parse_srcset(tag["srcset"], page_url):
                    result.resources.add(entry)

        # --- <source src/srcset> ---
        for tag in soup.find_all("source"):
            if tag.get("src"):
                result.resources.add(normalize_url(tag["src"], page_url))
            if tag.get("srcset"):
                for entry in self._parse_srcset(tag["srcset"], page_url):
                    result.resources.add(entry)

        # --- <video src>, <audio src> ---
        for tag_name in ("video", "audio"):
            for tag in soup.find_all(tag_name, src=True):
                result.resources.add(normalize_url(tag["src"], page_url))

        # --- CSS url() inside <style> tags ---
        for style_tag in soup.find_all("style"):
            if style_tag.string:
                for url_match in self._extract_css_urls(style_tag.string, page_url):
                    result.resources.add(url_match)

        # --- inline style attributes ---
        for tag in soup.find_all(style=True):
            for url_match in self._extract_css_urls(tag["style"], page_url):
                result.resources.add(url_match)

        return result

    def _parse_srcset(self, srcset: str, base_url: str) -> list[str]:
        """Parse the srcset attribute into a list of absolute URLs."""
        urls = []
        for part in srcset.split(","):
            part = part.strip()
            if not part:
                continue
            # Each entry is "url descriptor"
            tokens = part.split()
            if tokens:
                urls.append(normalize_url(tokens[0], base_url))
        return urls

    _CSS_URL_RE = re.compile(r'url\(\s*["\']?([^"\')\s]+)["\']?\s*\)', re.IGNORECASE)

    def _extract_css_urls(self, css_text: str, base_url: str) -> list[str]:
        """Extract url(...) references from CSS text."""
        urls = []
        for match in self._CSS_URL_RE.finditer(css_text):
            raw = match.group(1)
            if raw.startswith("data:"):
                continue
            urls.append(normalize_url(raw, base_url))
        return urls

    # ------------------------------------------------------------------
    # Sitemap
    # ------------------------------------------------------------------

    def _parse_sitemap(self, fetch_fn: Callable[[str], str | None]) -> list[str]:
        """Try to fetch and parse sitemap.xml for additional URLs."""
        sitemap_url = f"{self.start_url}/sitemap.xml"
        xml_text = fetch_fn(sitemap_url)
        if not xml_text:
            logger.debug("No sitemap.xml found at %s", sitemap_url)
            return []

        urls: list[str] = []
        try:
            root = ET.fromstring(xml_text)
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            # Handle sitemap index
            for sitemap_tag in root.findall(".//sm:sitemap/sm:loc", ns):
                if sitemap_tag.text:
                    sub_xml = fetch_fn(sitemap_tag.text.strip())
                    if sub_xml:
                        urls.extend(self._extract_sitemap_urls(sub_xml))
            # Handle direct urlset
            urls.extend(self._extract_sitemap_urls(xml_text))
        except ET.ParseError:
            logger.warning("Failed to parse sitemap.xml")
        logger.info("Sitemap yielded %d URLs", len(urls))
        return urls

    def _extract_sitemap_urls(self, xml_text: str) -> list[str]:
        urls = []
        try:
            root = ET.fromstring(xml_text)
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            for loc in root.findall(".//sm:loc", ns):
                if loc.text:
                    url = loc.text.strip()
                    if is_same_domain(url, self.domain):
                        urls.append(url)
        except ET.ParseError:
            pass
        return urls

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------

    def _is_excluded(self, url: str) -> bool:
        """Check if a URL matches any exclusion pattern."""
        for pattern in self.exclude_patterns:
            if pattern.search(url):
                return True
        return False
