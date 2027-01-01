"""What you told Kettle to remember: your own names for files, links and words. On this PC only, in local/memory.json, and always yours to see and change.

Only what you name on purpose is kept. A file is known by its place and the number Windows gave it, so its name still works after you move it."""

from __future__ import annotations

import re
import time
from pathlib import Path

import keep
import store

MOST = 200


def tidy(name: str) -> str:
    return re.sub(r"^(?:my|the) ", "", " ".join(re.sub(r"[^\w' -]", " ", name.casefold().replace("’", "'")).split()).strip(" '-"))


class Memory:
    def __init__(self, folder: Path) -> None:
        self.file, self.names = folder / "memory.json", {}
        self.names = store.read(self.file, {}, lambda got: {n: t for n, t in got["names"].items() if isinstance(t, dict) and {"kind", "name"} <= t.keys()})

    def save(self) -> bool:
        return store.write(self.file, {"names": self.names}, neat=True)

    def keep(self, name: str, thing: dict) -> dict | None:
        """Give it a name. Returns what the name meant before, for Undo and for telling you."""
        name, old = tidy(name), self.names.get(tidy(name))
        if not name or len(self.names) >= MOST and old is None:
            raise ValueError("That is not a name I can keep." if not name else f"I already know {MOST} names.")
        self.names[name] = {k: v for k, v in thing.items() if k in ("kind", "name", "path", "number", "url", "text", "folder", "copy", "things", "id", "type", "holds", "where", "within")} | {"since": time.time()}
        if not self.save():
            self.names.pop(name)
            if old:
                self.names[name] = old
            raise ValueError("I couldn't write that down. Is the disk full?")
        return old

    def forget(self, name: str) -> dict | None:
        """Only the name. The file itself is never touched."""
        old = self.names.pop(tidy(name), None)
        if old and not self.save():
            self.names[tidy(name)] = old
            raise ValueError("I couldn't write that down. Is the disk full?")
        return old

    def put_back(self, name: str, old: dict | None) -> None:
        self.names.pop(tidy(name), None)
        if old:
            self.names[tidy(name)] = old
        self.save()

    def find(self, name: str) -> dict | None:
        """What it stands for, with the place it is in now. Its state is 'lost' when the file is gone. Asks the disk, so not from the window."""
        thing = self.names.get(tidy(name))
        if not thing or thing["kind"] != "file":
            return thing and dict(thing, state="")
        now = keep.check(thing)
        if new := {k: now[k] for k in ("path", "name", "number") if k in now and now[k] != thing.get(k)}:
            thing.update(new)
            self.save()
        return dict(thing, **now)

    programs: tuple = ()  # names of programs you may say, filled in when he starts

    def hints(self, things=()) -> str:
        """Words he is likely to hear, for the speech model: names of yours, and what he can do. Never a path or an address."""
        named = [re.sub(r"[_\W]+", " ", i["name"].rsplit(".", 1)[0]).strip()[:40] for i in things if i["kind"] == "file"]
        return ", ".join(["Kettle", *self.programs, "D drive", "E drive", "Codex", "Claude", "YouTube", "translate this page", "digest this", "fact check", "summarize this PDF", "quiz me", "in your bag", "find the catch", "trace it back", *dict.fromkeys(filter(None, named)), *sorted(self.names, key=lambda n: -self.names[n].get("since", 0))[:30]])
