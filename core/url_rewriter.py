from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from config import ScrapeConfig
from core.resource_filter import ResourceType, classify_resource
from utils.url_utils import (
    get_domain,
    make_relative_path,
    normalize_url,
    url_to_filepath,
)

_CSS_URL_RE = re.compile(r'(url\(\s*["\']?)([^"\')\s]+)(["\']?\s*\))', re.IGNORECASE)


def rewrite_html(
    html: str,
    page_url: str,
    config: ScrapeConfig,
    downloaded_resources: set[str],
) -> str:
    """Rewrite all URLs in *html* to point to local files or the new domain.

    *downloaded_resources* is the set of absolute URLs that were actually saved locally.
    """
    soup = BeautifulSoup(html, "lxml")
    domain = get_domain(config.url)
    page_filepath = url_to_filepath(page_url, domain)

    # Attributes that contain URLs
    url_attrs = {
        "a": ["href"],
        "link": ["href"],
        "script": ["src"],
        "img": ["src", "data-src"],
        "source": ["src"],
        "video": ["src", "poster"],
        "audio": ["src"],
        "form": ["action"],
        "iframe": ["src"],
        "object": ["data"],
        "embed": ["src"],
    }

    for tag_name, attrs in url_attrs.items():
        for tag in soup.find_all(tag_name):
            for attr in attrs:
                value = tag.get(attr)
                if not value or value.startswith(("data:", "javascript:", "mailto:", "tel:", "#")):
                    continue
                tag[attr] = _rewrite_url(value, page_url, page_filepath, domain, config, downloaded_resources)

    # srcset attributes (img, source)
    for tag in soup.find_all(["img", "source"], srcset=True):
        tag["srcset"] = _rewrite_srcset(tag["srcset"], page_url, page_filepath, domain, config, downloaded_resources)

    # <style> tags
    for style_tag in soup.find_all("style"):
        if style_tag.string:
            style_tag.string = _rewrite_css_text(style_tag.string, page_url, page_filepath, domain, config, downloaded_resources)

    # inline style attributes
    for tag in soup.find_all(style=True):
        tag["style"] = _rewrite_css_text(tag["style"], page_url, page_filepath, domain, config, downloaded_resources)

    # <link rel="canonical"> + OpenGraph meta
    for meta in soup.find_all("meta", attrs={"property": True, "content": True}):
        prop = meta.get("property", "")
        if prop.startswith("og:") and meta["content"].startswith("http"):
            meta["content"] = _rewrite_url(meta["content"], page_url, page_filepath, domain, config, downloaded_resources)

    for link in soup.find_all("link", rel="canonical"):
        if link.get("href"):
            link["href"] = _rewrite_url(link["href"], page_url, page_filepath, domain, config, downloaded_resources)

    return str(soup)


def rewrite_css(
    css_content: str,
    css_url: str,
    config: ScrapeConfig,
    downloaded_resources: set[str],
) -> str:
    """Rewrite url() references inside a CSS file."""
    domain = get_domain(config.url)
    css_filepath = url_to_filepath(css_url, domain)
    return _rewrite_css_text(css_content, css_url, css_filepath, domain, config, downloaded_resources)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _rewrite_url(
    raw_url: str,
    page_url: str,
    page_filepath: str,
    domain: str,
    config: ScrapeConfig,
    downloaded_resources: set[str],
) -> str:
    """Rewrite a single URL value."""
    abs_url = normalize_url(raw_url, page_url)
    res_type = classify_resource(abs_url, domain, config.cdn_patterns)

    # CDN / external → keep original
    if res_type in (ResourceType.CDN, ResourceType.EXTERNAL):
        return raw_url

    # Local resource
    target_filepath = url_to_filepath(abs_url, domain)

    # If this is a local page link (no file extension or .html)
    parsed = urlparse(abs_url)
    ext = PurePosixPath(parsed.path).suffix.lower()

    if config.new_domain:
        # Domain rewrite: replace original domain with new one
        new_url = abs_url.replace(f"//{urlparse(config.url).netloc}", f"//{config.new_domain}")
        if config.use_relative_paths:
            return make_relative_path(page_filepath, target_filepath)
        return new_url

    if config.use_relative_paths:
        return make_relative_path(page_filepath, target_filepath)

    # Fallback: return absolute URL as-is
    return abs_url


def _rewrite_srcset(
    srcset: str,
    page_url: str,
    page_filepath: str,
    domain: str,
    config: ScrapeConfig,
    downloaded_resources: set[str],
) -> str:
    """Rewrite a srcset attribute."""
    parts = []
    for entry in srcset.split(","):
        entry = entry.strip()
        if not entry:
            continue
        tokens = entry.split()
        if tokens:
            tokens[0] = _rewrite_url(tokens[0], page_url, page_filepath, domain, config, downloaded_resources)
        parts.append(" ".join(tokens))
    return ", ".join(parts)


def _rewrite_css_text(
    css_text: str,
    base_url: str,
    base_filepath: str,
    domain: str,
    config: ScrapeConfig,
    downloaded_resources: set[str],
) -> str:
    """Rewrite url(...) references in CSS text."""

    def replacer(match: re.Match) -> str:
        prefix = match.group(1)
        raw_url = match.group(2)
        suffix = match.group(3)
        if raw_url.startswith("data:"):
            return match.group(0)
        new_url = _rewrite_url(raw_url, base_url, base_filepath, domain, config, downloaded_resources)
        return f"{prefix}{new_url}{suffix}"

    return _CSS_URL_RE.sub(replacer, css_text)
