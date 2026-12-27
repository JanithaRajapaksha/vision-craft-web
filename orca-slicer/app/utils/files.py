"""Utility helpers for hashing, time formatting, and safe file paths."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def safe_slug(value: str, max_len: int = 60) -> str:
    """Convert arbitrary text into a filesystem-safe slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", value.strip())
    cleaned = cleaned.strip("_.-") or "item"
    return cleaned[:max_len]


def format_duration(seconds: float | None) -> str:
    """Format seconds into human-readable duration (e.g. '1h 12m 05s' or '11m 18s')."""
    if seconds is None:
        return "N/A"
    total = int(round(seconds))
    if total < 0:
        total = 0
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes or hours or days:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def format_duration_minutes(seconds: float | None) -> str:
    """Format seconds in minutes with 2 decimal places."""
    if seconds is None:
        return "N/A"
    return f"{seconds / 60.0:.2f} min"
