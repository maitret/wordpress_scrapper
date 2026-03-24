from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

# Query params to strip (tracking / noise)
_TRACKING_PARAMS = re.compile(
    r"^(utm_\w+|fbclid|gclid|gclsrc|mc_cid|mc_eid|_ga|_gl|"
    r"msclkid|ref|source|campaign|medium|term|content)$",
    re.IGNORECASE,
)


def normalize_url(url: str, base: str) -> str:
    """Resolve *url* against *base* and strip fragment."""
    resolved = urljoin(base, url)
    parsed = urlparse(resolved)
    # Drop fragment
    return urlunparse(parsed._replace(fragment=""))


def clean_url(url: str) -> str:
    """Remove tracking query-params and trailing slashes on the path."""
    parsed = urlparse(url)
    qs = parse_qs(parsed.query, keep_blank_values=True)
    filtered = {k: v for k, v in qs.items() if not _TRACKING_PARAMS.match(k)}
    new_query = urlencode(filtered, doseq=True) if filtered else ""
    return urlunparse(parsed._replace(query=new_query, fragment=""))


def is_same_domain(url: str, target_domain: str) -> bool:
    """Check whether *url* belongs to *target_domain* (including sub-domains)."""
    parsed = urlparse(url)
    host = parsed.netloc.lower().split(":")[0]  # strip port
    target = target_domain.lower()
    return host == target or host.endswith(f".{target}")


def get_domain(url: str) -> str:
    """Extract domain (netloc without port) from a URL."""
    return urlparse(url).netloc.split(":")[0].lower()


def url_to_filepath(url: str, base_domain: str) -> str:
    """Convert a URL to a local file path relative to the output directory.

    Examples
    --------
    https://example.com/               -> index.html
    https://example.com/about/         -> about/index.html
    https://example.com/page/2/        -> page/2/index.html
    https://example.com/style.css      -> style.css
    https://example.com/img/logo.png   -> img/logo.png
    https://example.com/?p=123         -> _query/p_123.html
    """
    parsed = urlparse(url)
    path = parsed.path.strip("/")

    # Handle query-string pages (e.g. ?p=123)
    if parsed.query:
        safe_query = re.sub(r"[^\w]", "_", parsed.query)
        if not path:
            return f"_query/{safe_query}.html"
        stem = PurePosixPath(path).stem
        return f"{path}/_query/{stem}_{safe_query}.html"

    if not path:
        return "index.html"

    # If the path has an extension, keep it as-is
    posix = PurePosixPath(path)
    if posix.suffix and posix.suffix in (
        ".html", ".htm", ".css", ".js", ".json", ".xml",
        ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
        ".woff", ".woff2", ".ttf", ".eot", ".otf",
        ".pdf", ".mp4", ".webm", ".ogg", ".mp3",
        ".map", ".txt", ".csv",
    ):
        return path

    # Directory-like path → index.html inside it
    return f"{path}/index.html"


def make_relative_path(from_file: str, to_file: str) -> str:
    """Compute the relative path from *from_file* to *to_file*.

    Both paths should be relative to the same output root.
    """
    from_dir = PurePosixPath(from_file).parent
    to_path = PurePosixPath(to_file)
    try:
        rel = to_path.relative_to(from_dir)
        return str(rel)
    except ValueError:
        # Need to go up
        parts_from = from_dir.parts
        parts_to = to_path.parts
        common = 0
        for a, b in zip(parts_from, parts_to):
            if a == b:
                common += 1
            else:
                break
        ups = len(parts_from) - common
        remainder = parts_to[common:]
        return "/".join([".."] * ups + list(remainder)) if ups else "/".join(remainder)
