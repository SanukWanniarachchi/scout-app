"""Notes you stick on a window, a web page or a file. They come back when you do. On this PC only, in local/notes.json."""

from __future__ import annotations

import os
import time
from pathlib import Path

import store
import windows


class Notes:
    def __init__(self, folder: Path) -> None:
        self.file, self.all = folder / "notes.json", []
        self.all = store.read(self.file, [], lambda got: [one for one in got if isinstance(one, dict) and {"id", "text", "on"} <= one.keys()])

    def save(self) -> bool:
        return store.write(self.file, self.all, neat=True)

    def add(self, text: str, on: dict) -> dict | None:
        """on: a file {"path", "name", "number"}, or a window as windows.about() tells it."""
        keep = {k: on[k] for k in ("path", "number", "name", "url", "exe", "subject", "file") if on.get(k)}
        one = {"id": time.time_ns(), "text": " ".join(text.split())[:1200], "on": keep, "when": time.time()}
        self.all.insert(0, one)
        if not self.save():
            self.all.remove(one)
            return None
        return one

    def remove(self, one: dict) -> int:
        at = self.all.index(one)
        self.all.remove(one)
        self.save()
        return at

    def put_back(self, one: dict, at: int) -> None:
        self.all.insert(at, one)
        self.save()

    def on_window(self, it: dict) -> list[dict]:
        """The notes for this window: the same page, the same file, or else the same program with the same title."""
        out = []
        for one in self.all:
            on = one["on"]
            name = on.get("name") if on.get("path") else on.get("file")
            if name:  # a title gives only the name of a file, so two files of the same name look alike, unless the title says more
                hit = bool(it.get("file")) and os.path.basename(it["file"]).casefold() == os.path.basename(name).casefold()
                hit = hit and not (on.get("subject", "").count(" - ") and it["subject"].count(" - ") and on["subject"] != it["subject"])
            elif on.get("url"):
                hit = windows.same_page(on["url"], it.get("url", ""))
            else:
                hit = on.get("exe") == it["exe"] and on.get("subject") == it["subject"]
            if hit:
                out.append(one)
        return out

    @staticmethod
    def place(one: dict) -> str:
        on = one["on"]
        return on.get("name") or on.get("file") or on.get("subject") or "a window"
