"""What he remembers, as small files: read, and written whole or not at all. One way for all of them.

A file that can't be understood is put aside under another name and never written over: it may still be yours to save."""

from __future__ import annotations

import json
import os
import time
import traceback
from pathlib import Path

import later

BROKEN = (ValueError, KeyError, TypeError, AttributeError)


def read(file: Path, empty, make=lambda got: got):
    """make(what the file holds). empty when there is none, or when it can't be read."""
    later.done()  # what is still on its way to the disk comes first
    try:
        words = _patient(lambda: file.read_text(encoding="utf-8"))
        return make(json.loads(words))
    except FileNotFoundError:
        return empty
    except (OSError, *BROKEN):
        traceback.print_exc()
        aside(file)
        return empty


def aside(file: Path) -> None:
    try:
        _patient(lambda: file.replace(file.with_name(f"{file.stem}-unreadable-{int(time.time())}{file.suffix}")))
    except OSError:
        traceback.print_exc()


def write(file: Path, what, neat: bool = False) -> bool:
    """Now, on this thread. False: it isn't written, and what stood there still does."""
    return _write(file, json.dumps(what, ensure_ascii=False, indent=1 if neat else None))


def soon(file: Path, what, neat: bool = False) -> None:
    """As it is at this moment, written by the thread that writes: he never waits for the disk."""
    words = json.dumps(what, ensure_ascii=False, indent=1 if neat else None)
    later.do(lambda: _write(file, words))


def _write(file: Path, words: str) -> bool:
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        new = file.with_suffix(".new")
        with new.open("w", encoding="utf-8") as f:
            f.write(words)
            f.flush()
            os.fsync(f.fileno())  # on the disk before it takes the place of the old one: also when the power goes
        _patient(lambda: new.replace(file))
        return True
    except OSError:
        traceback.print_exc()
        return False


def _patient(do):
    """A virus scanner or a backup can hold a file for a moment."""
    for wait in (.02, .05, .1):
        try:
            return do()
        except FileNotFoundError:
            raise
        except OSError:
            time.sleep(wait)
    return do()
