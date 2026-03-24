from __future__ import annotations

import io
import logging
from pathlib import PurePosixPath

logger = logging.getLogger(__name__)

_PIL_AVAILABLE = False
try:
    from PIL import Image

    _PIL_AVAILABLE = True
except ImportError:
    pass


class ImageOptimizer:
    """Compress and optionally convert images using Pillow."""

    def __init__(self, quality: int = 85, convert_to_webp: bool = False) -> None:
        if not _PIL_AVAILABLE:
            raise RuntimeError("Pillow is not installed. Install with: pip install Pillow")
        self.quality = quality
        self.convert_to_webp = convert_to_webp

    def optimize(self, image_bytes: bytes, filename: str) -> tuple[bytes, str]:
        """Optimize an image.

        Returns (optimized_bytes, new_filename).
        The filename extension may change if converting to WebP.
        """
        ext = PurePosixPath(filename).suffix.lower()

        # Skip formats we shouldn't touch
        if ext in (".svg", ".ico"):
            return image_bytes, filename
        if ext == ".gif":
            # Animated GIFs lose frames when re-saved — skip
            return image_bytes, filename

        try:
            img = Image.open(io.BytesIO(image_bytes))
        except Exception:
            logger.debug("Cannot open image %s for optimization, skipping", filename)
            return image_bytes, filename

        # Convert RGBA → RGB for JPEG output
        output_format = self._target_format(ext, img)
        if output_format == "JPEG" and img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

        buf = io.BytesIO()
        save_kwargs: dict = {"optimize": True}

        if output_format == "JPEG":
            save_kwargs["quality"] = self.quality
        elif output_format == "WEBP":
            save_kwargs["quality"] = self.quality
        elif output_format == "PNG":
            pass  # PNG optimize is lossless

        img.save(buf, format=output_format, **save_kwargs)
        optimized = buf.getvalue()

        # Only use optimized if it's actually smaller
        if len(optimized) >= len(image_bytes):
            return image_bytes, filename

        new_ext = self._format_to_ext(output_format)
        new_filename = str(PurePosixPath(filename).with_suffix(new_ext))
        logger.debug(
            "Optimized %s: %d → %d bytes (%s)",
            filename,
            len(image_bytes),
            len(optimized),
            output_format,
        )
        return optimized, new_filename

    def _target_format(self, ext: str, img: "Image.Image") -> str:
        if self.convert_to_webp and ext in (".jpg", ".jpeg", ".png", ".bmp", ".tiff"):
            return "WEBP"
        fmt_map = {
            ".jpg": "JPEG",
            ".jpeg": "JPEG",
            ".png": "PNG",
            ".webp": "WEBP",
            ".bmp": "BMP",
            ".tiff": "TIFF",
        }
        return fmt_map.get(ext, img.format or "PNG")

    def _format_to_ext(self, fmt: str) -> str:
        return {
            "JPEG": ".jpg",
            "PNG": ".png",
            "WEBP": ".webp",
            "BMP": ".bmp",
            "TIFF": ".tiff",
        }.get(fmt, ".png")


def is_pillow_available() -> bool:
    return _PIL_AVAILABLE
