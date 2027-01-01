"""Everything Kettle makes for you is in one folder: Kettle, in your own user folder. Nothing in it is ever overwritten."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

FOLDER = Path.home() / "Kettle"  # not in Documents: that is often copied to the internet


def room(name: str) -> Path:
    """A free place for a file of this name."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    stem, end = os.path.splitext(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name))
    stem = " ".join(stem.split()).strip(". ")[:90] or "Kettle"
    if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", stem):
        stem += " file"
    path, n = FOLDER / f"{stem}{end}", 2
    while path.exists():
        path, n = FOLDER / f"{stem} {n}{end}", n + 1
    return path


def write(title: str, words: str, about: str = "") -> Path:
    """Words as a plain text file, with where they came from on top."""
    path = room(f"{title}.txt")
    head = f"{title}\n{time.strftime('%d %B %Y, %H:%M').lstrip('0')}{f', {about}' if about else ''}\n\n"
    path.write_text(head + words.strip() + "\n", encoding="utf-8-sig")
    return path


def latest(most: int = 4) -> list[Path]:
    try:
        return sorted((p for p in FOLDER.iterdir() if p.is_file()), key=lambda p: -p.stat().st_mtime)[:most]
    except OSError:
        return []
