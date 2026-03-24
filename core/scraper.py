from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable
from urllib.parse import urlparse

from config import ScrapeConfig
from core.auth import BaseAuth, create_auth
from core.crawler import CrawlResult, Crawler
from core.downloader import Downloader
from core.image_optimizer import ImageOptimizer, is_pillow_available
from core.renderer import PlaywrightRenderer, is_playwright_available
from core.resource_filter import ResourceType, classify_resource, should_download_resource
from core.url_rewriter import rewrite_css, rewrite_html
from utils.file_utils import save_file
from utils.url_utils import get_domain, url_to_filepath

logger = logging.getLogger(__name__)


@dataclass
class ScrapeStats:
    pages_downloaded: int = 0
    resources_downloaded: int = 0
    resources_skipped: int = 0
    errors: int = 0
    total_bytes: int = 0
    elapsed_seconds: float = 0.0
    output_dir: str = ""


@dataclass
class ScrapeProgress:
    status: str = "pending"  # pending | running | completed | failed
    current_page: int = 0
    total_pages: int = 0
    current_resource: int = 0
    total_resources: int = 0
    current_url: str = ""
    message: str = ""


def scrape_site(
    config: ScrapeConfig,
    progress_callback: Callable[[ScrapeProgress], None] | None = None,
) -> ScrapeStats:
    """Main orchestrator: crawl a WordPress site and save it as static HTML."""
    start_time = time.monotonic()
    domain = get_domain(config.url)
    output_root = Path(config.output_dir) / domain
    output_root.mkdir(parents=True, exist_ok=True)

    stats = ScrapeStats(output_dir=str(output_root))
    progress = ScrapeProgress(status="running")

    def _report(msg: str = "") -> None:
        if progress_callback:
            progress.message = msg
            progress_callback(progress)

    _report("Initializing...")

    # --- Auth ---
    auth: BaseAuth | None = create_auth(
        config.auth_method,
        config.url,
        config.wp_username,
        config.wp_password,
        config.cookies_file,
    )

    # --- Downloader ---
    downloader = Downloader(config, auth)

    # --- Playwright renderer (optional) ---
    renderer: PlaywrightRenderer | None = None
    if config.use_playwright:
        if not is_playwright_available():
            logger.warning("Playwright requested but not installed — falling back to plain HTTP")
        else:
            cookies = auth.get_cookies_dict() if auth else None
            renderer = PlaywrightRenderer(cookies=cookies)
            renderer.start()

    # --- Image optimizer (optional) ---
    optimizer: ImageOptimizer | None = None
    if config.optimize_images:
        if not is_pillow_available():
            logger.warning("Image optimization requested but Pillow not installed — skipping")
        else:
            optimizer = ImageOptimizer(
                quality=config.image_quality,
                convert_to_webp=config.convert_to_webp,
            )

    # --- Fetch function ---
    def fetch_page(url: str) -> str | None:
        if renderer:
            try:
                return renderer.render_page(url)
            except Exception as exc:
                logger.warning("Playwright render failed for %s: %s — falling back to HTTP", url, exc)
        return downloader.download_page(url)

    # --- Crawl ---
    _report("Crawling site...")
    crawler = Crawler(
        start_url=config.url,
        max_depth=config.max_depth,
        exclude_patterns=config.exclude_patterns,
    )

    def on_crawl_progress(done: int, total: int) -> None:
        progress.current_page = done
        progress.total_pages = total
        _report(f"Crawling: {done}/{total} pages")

    results: list[CrawlResult] = crawler.crawl(fetch_page, on_crawl_progress)
    stats.pages_downloaded = len(results)

    # --- Collect all resources ---
    all_resources: set[str] = set()
    for result in results:
        all_resources.update(result.resources)

    progress.total_resources = len(all_resources)
    _report(f"Found {len(all_resources)} resources to process")

    # --- Download resources ---
    downloaded_resources: set[str] = set()
    resource_file_map: dict[str, str] = {}  # abs_url -> local filepath

    for idx, res_url in enumerate(all_resources, 1):
        progress.current_resource = idx
        progress.current_url = res_url

        res_type = classify_resource(res_url, domain, config.cdn_patterns)
        if res_type != ResourceType.LOCAL:
            stats.resources_skipped += 1
            continue

        parsed = urlparse(res_url)
        ext = PurePosixPath(parsed.path).suffix.lower()

        if not should_download_resource(
            res_url, domain, config.cdn_patterns,
            resource_ext=ext,
            download_images=config.download_images,
            download_css=config.download_css,
            download_js=config.download_js,
            download_fonts=config.download_fonts,
        ):
            stats.resources_skipped += 1
            continue

        data = downloader.download_resource(res_url)
        if data is None:
            stats.errors += 1
            continue

        local_path = url_to_filepath(res_url, domain)

        # Optimize images if enabled
        if optimizer and ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".gif"):
            data, local_path = optimizer.optimize(data, local_path)

        # Rewrite CSS files
        if ext == ".css":
            try:
                css_text = data.decode("utf-8", errors="replace")
                css_text = rewrite_css(css_text, res_url, config, downloaded_resources)
                data = css_text.encode("utf-8")
            except Exception as exc:
                logger.warning("CSS rewrite failed for %s: %s", res_url, exc)

        save_file(data, output_root / local_path)
        downloaded_resources.add(res_url)
        resource_file_map[res_url] = local_path
        stats.resources_downloaded += 1
        stats.total_bytes += len(data)

        if idx % 50 == 0:
            _report(f"Resources: {idx}/{len(all_resources)}")

    # --- Rewrite and save HTML pages ---
    _report("Rewriting HTML pages...")
    for result in results:
        try:
            rewritten = rewrite_html(
                result.html,
                result.page_url,
                config,
                downloaded_resources,
            )
            local_path = url_to_filepath(result.page_url, domain)
            save_file(rewritten, output_root / local_path)
            stats.total_bytes += len(rewritten.encode("utf-8"))
        except Exception as exc:
            logger.error("Failed to rewrite/save %s: %s", result.page_url, exc)
            stats.errors += 1

    # --- Cleanup ---
    if renderer:
        renderer.stop()
    downloader.close()

    stats.elapsed_seconds = time.monotonic() - start_time
    progress.status = "completed"
    _report(
        f"Done! {stats.pages_downloaded} pages, "
        f"{stats.resources_downloaded} resources, "
        f"{stats.errors} errors, "
        f"{stats.total_bytes / 1024 / 1024:.1f} MB"
    )

    return stats
