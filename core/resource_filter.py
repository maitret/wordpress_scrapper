from __future__ import annotations

import enum
from urllib.parse import urlparse

from utils.url_utils import is_same_domain


class ResourceType(enum.Enum):
    LOCAL = "local"
    CDN = "cdn"
    EXTERNAL = "external"


def is_cdn_resource(url: str, target_domain: str, cdn_patterns: list[str]) -> bool:
    """Return True if *url* matches a known CDN pattern."""
    parsed = urlparse(url)
    host = parsed.netloc.lower().split(":")[0]
    if not host:
        return False
    for pattern in cdn_patterns:
        if pattern.lower() in host:
            return True
    return False


def classify_resource(
    url: str,
    target_domain: str,
    cdn_patterns: list[str],
) -> ResourceType:
    """Classify a resource URL as LOCAL, CDN, or EXTERNAL."""
    parsed = urlparse(url)

    # Relative URLs and same-domain are local
    if not parsed.netloc:
        return ResourceType.LOCAL

    if is_same_domain(url, target_domain):
        return ResourceType.LOCAL

    if is_cdn_resource(url, target_domain, cdn_patterns):
        return ResourceType.CDN

    return ResourceType.EXTERNAL


def should_download_resource(
    url: str,
    target_domain: str,
    cdn_patterns: list[str],
    *,
    resource_ext: str = "",
    download_images: bool = True,
    download_css: bool = True,
    download_js: bool = True,
    download_fonts: bool = True,
) -> bool:
    """Determine if a resource should be downloaded locally."""
    res_type = classify_resource(url, target_domain, cdn_patterns)
    if res_type != ResourceType.LOCAL:
        return False

    ext = resource_ext.lower()
    if ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".bmp", ".avif"):
        return download_images
    if ext in (".css",):
        return download_css
    if ext in (".js", ".mjs"):
        return download_js
    if ext in (".woff", ".woff2", ".ttf", ".eot", ".otf"):
        return download_fonts

    # Default: download local resources
    return True
