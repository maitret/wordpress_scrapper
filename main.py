#!/usr/bin/env python3
"""WP_Scrapper — Convert WordPress sites to static HTML."""

from __future__ import annotations

import argparse
import logging
import sys

from config import ScrapeConfig
from core.scraper import ScrapeProgress, ScrapeStats, scrape_site


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="wp_scrapper",
        description="Convert a live WordPress site into static HTML files.",
    )

    # Required
    p.add_argument("--url", "-u", help="WordPress site URL (e.g. https://example.com)")

    # Config file
    p.add_argument("--config", "-c", help="Path to JSON config file")

    # Output
    p.add_argument("--output", "-o", help="Output directory (default: ./webs)")

    # URL rewriting
    p.add_argument("--new-domain", help="Replace original domain with this one")
    p.add_argument(
        "--relative-paths",
        action="store_true",
        default=None,
        help="Convert URLs to relative paths",
    )

    # Crawling
    p.add_argument("--depth", type=int, help="Max crawl depth (0 = unlimited)")
    p.add_argument("--concurrency", type=int, help="Concurrent downloads (default: 1)")
    p.add_argument("--delay", type=float, help="Delay between requests in seconds")

    # Auth
    p.add_argument(
        "--auth-method",
        choices=["login", "cookies"],
        help="Authentication method",
    )
    p.add_argument("--wp-user", help="WordPress username (for --auth-method login)")
    p.add_argument("--wp-pass", help="WordPress password (for --auth-method login)")
    p.add_argument("--cookies-file", help="Path to cookies file (for --auth-method cookies)")

    # Playwright
    p.add_argument("--playwright", action="store_true", default=None, help="Enable JS rendering")

    # Image optimization
    p.add_argument("--optimize-images", action="store_true", default=None, help="Optimize images")
    p.add_argument("--image-quality", type=int, help="Image quality 1-100 (default: 85)")
    p.add_argument("--convert-to-webp", action="store_true", default=None, help="Convert images to WebP")

    # Upload
    p.add_argument(
        "--upload-to",
        choices=["git", "s3", "gcs", "azure"],
        help="Upload destination after scraping",
    )

    # Verbosity
    p.add_argument("--verbose", "-v", action="store_true", help="Verbose logging")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Setup logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # Build config
    if args.config:
        config = ScrapeConfig.from_json_file(args.config)
    elif args.url:
        config = ScrapeConfig(url=args.url)
    else:
        parser.error("Either --url or --config is required")
        return 1

    # Merge CLI overrides
    overrides = {}
    if args.output:
        overrides["output_dir"] = args.output
    if args.new_domain:
        overrides["new_domain"] = args.new_domain
    if args.relative_paths is not None:
        overrides["use_relative_paths"] = args.relative_paths
    if args.depth is not None:
        overrides["max_depth"] = args.depth
    if args.concurrency is not None:
        overrides["concurrency"] = args.concurrency
    if args.delay is not None:
        overrides["delay"] = args.delay
    if args.auth_method:
        overrides["auth_method"] = args.auth_method
    if args.wp_user:
        overrides["wp_username"] = args.wp_user
    if args.wp_pass:
        overrides["wp_password"] = args.wp_pass
    if args.cookies_file:
        overrides["cookies_file"] = args.cookies_file
    if args.playwright is not None:
        overrides["use_playwright"] = args.playwright
    if args.optimize_images is not None:
        overrides["optimize_images"] = args.optimize_images
    if args.image_quality is not None:
        overrides["image_quality"] = args.image_quality
    if args.convert_to_webp is not None:
        overrides["convert_to_webp"] = args.convert_to_webp
    if args.upload_to:
        overrides["upload_to"] = args.upload_to

    if overrides:
        config = config.merge_cli_args(**overrides)

    # Progress callback for CLI
    def on_progress(p: ScrapeProgress) -> None:
        print(f"\r  {p.message}", end="", flush=True)

    print(f"WP_Scrapper — Scraping {config.url}")
    print(f"  Output: {config.output_dir}")
    print(f"  Depth: {'unlimited' if config.max_depth == 0 else config.max_depth}")
    print(f"  Concurrency: {config.concurrency}")
    print()

    try:
        stats = scrape_site(config, progress_callback=on_progress)
    except KeyboardInterrupt:
        print("\n\nAborted by user.")
        return 130
    except Exception as exc:
        logging.error("Scraping failed: %s", exc, exc_info=True)
        return 1

    print("\n")
    print("=" * 60)
    print(f"  Pages downloaded:    {stats.pages_downloaded}")
    print(f"  Resources downloaded:{stats.resources_downloaded}")
    print(f"  Resources skipped:   {stats.resources_skipped}")
    print(f"  Errors:              {stats.errors}")
    print(f"  Total size:          {stats.total_bytes / 1024 / 1024:.1f} MB")
    print(f"  Time:                {stats.elapsed_seconds:.1f}s")
    print(f"  Output:              {stats.output_dir}")
    print("=" * 60)

    # Upload if configured
    if config.upload_to:
        print(f"\nUploading to {config.upload_to}...")
        try:
            from uploaders import get_uploader

            uploader = get_uploader(config.upload_to, config.upload_config or {})
            uploader.upload(stats.output_dir)
            print("Upload completed!")
        except Exception as exc:
            logging.error("Upload failed: %s", exc, exc_info=True)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
