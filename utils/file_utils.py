from __future__ import annotations

import re
from pathlib import Path


# Characters not allowed in filenames on Windows
_INVALID_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')


def sanitize_filename(name: str) -> str:
    """Replace characters that are invalid for Windows/Linux filenames."""
    return _INVALID_CHARS.sub("_", name)


def save_file(content: bytes | str, filepath: str | Path) -> Path:
    """Save *content* to *filepath*, creating parent directories as needed.

    Returns the resolved Path.
    """
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_bytes(content)

    return path
