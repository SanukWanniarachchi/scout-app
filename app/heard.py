"""What he heard, what he took it for, and how it ended: local/heard.txt, on this PC only. It is there to find out why something went wrong, and is never sent.

Passwords, keys and card numbers are left out. The newest 1500 lines are kept. "log": false in local/likes.json turns it off."""

from __future__ import annotations

import time
from pathlib import Path

import later
from lookout import covered

MOST = 1500


class Heard:
    def __init__(self, folder: Path, likes: dict) -> None:
        self.file, self.likes, self.lines = folder / "heard.txt", likes, None

    def note(self, what: str, words: str) -> None:
        if self.likes.get("log") is False:
            return
        try:
            if self.lines is None:
                self.lines = self.file.read_text(encoding="utf-8", errors="replace").splitlines() if self.file.exists() else []
            line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {what:8} {' '.join(covered(str(words)).split())[:400]}"
            self.lines.append(line)
            whole = None
            if len(self.lines) > MOST * 1.2:
                self.lines = self.lines[-MOST:]
                whole = "\n".join(self.lines) + "\n"
            later.do(lambda: self.write(line + "\n", whole))
        except OSError as e:  # a note about him must never stop him
            print("Could not read what he heard before:", repr(e), flush=True)

    def write(self, line: str, whole: str | None) -> None:
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            if whole is not None:
                self.file.write_text(whole, encoding="utf-8")
            else:
                with self.file.open("a", encoding="utf-8") as f:
                    f.write(line)
        except OSError as e:
            print("Could not write down what he heard:", repr(e), flush=True)
