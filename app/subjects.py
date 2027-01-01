"""What the two of you talked about, one entry for each subject: what it is called, the file or page it came from, and your questions with his answers.

So "and how much is that?" goes on with the last one, "back to the contract" with an older one, and a new question starts clean.
Kept in local/subjects.json on this PC for a week. What was said over a private window is never written down."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import keep
import store
import windows
from facts import alike, stems
from lookout import covered

DAYS, MOST, TURNS = 7, 60, 12
RECENT = 600  # seconds that the last subject is still "now"
ASKED, SAID, SENT, SHORT = 300, 1500, 6, 500  # letters of a question and of an answer that are kept, how many of them go along, and how much of all but the last two
READ = 5  # so many subjects still have what he read for them, in memory only


@dataclass(eq=False)
class Subject:
    id: int
    name: str
    on: dict | None = None  # the file or page it is about, see place_of()
    turns: list = field(default_factory=list)  # [when, what you asked, what he said]
    last: float = 0.0
    private: bool = False  # stays in memory
    seen: object = None    # what he read for it (looks.Seen), in memory only

    def words(self, now: float) -> str:
        """The talk so far, for Claude: the last answers in full, of older ones only what you asked."""
        old, new = self.turns[:-SENT], self.turns[-SENT:]
        if not new:
            return ""
        head = [f"(This was {ago(now - self.last)}.)"] if now - self.last > 3600 else []
        if old:
            head.append(f"Asked before that: {'; '.join(asked[:90] for _, asked, _ in old)}")
        return "\n".join([*head, *(f"User: {asked}\nKettle: {said if n >= len(new) - 2 else said[:SHORT]}" for n, (_, asked, said) in enumerate(new))])

    def line(self, now: float) -> str:
        """One line for the list that Claude chooses from."""
        where = f", about the {'page' if self.on['kind'] == 'page' else 'folder' if self.on.get('folder') else 'file'} {json.dumps(self.on['name'][:80], ensure_ascii=False)}" if self.on else ""
        asked = f", last asked {json.dumps(self.turns[-1][1][:110], ensure_ascii=False)}" if self.turns else ""
        return f"{json.dumps(self.name, ensure_ascii=False)}{where}{asked}, {ago(now - self.last)}"


def ago(seconds: float) -> str:
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            n = round(seconds / size)
            return f"{n} {name}{'s' * (n != 1)} ago"
    return "just now"


def place_of(thing: dict | None = None, window: dict | None = None) -> dict | None:
    """How he knows a file or a page again. The address of a page is one from windows.clean(): without anything in it that lets somebody in."""
    if thing and thing.get("kind") == "file" and thing.get("path") and not thing.get("lent"):
        return {"kind": "file", **{k: thing[k] for k in ("name", "path", "number", "folder") if thing.get(k)}}
    if window and window.get("subject"):
        if os.path.isabs(window.get("file") or "") and os.path.isfile(window["file"]):  # a PDF in a browser is that file
            return place_of(keep.Store.of_file(window["file"]))
        return {"kind": "page", "name": window["subject"][:120], **{k: window[k] for k in ("url", "exe") if window.get(k)}}
    return None


def same_place(a: dict | None, b: dict | None) -> bool:
    if not a or not b or a["kind"] != b["kind"]:
        return False
    if a["kind"] == "file":
        return bool(a.get("number")) and a.get("number") == b.get("number") or os.path.normcase(a["path"]) == os.path.normcase(b["path"])
    if a.get("url") or b.get("url"):
        return windows.same_page(a.get("url", ""), b.get("url", ""))
    return a.get("exe") == b.get("exe") and a["name"] == b["name"]


class Subjects:
    def __init__(self, folder: Path, clock=time.time) -> None:
        self.file, self.all, self.clock = folder / "subjects.json", [], clock  # the newest first
        self.all = store.read(self.file, [], lambda got: [Subject(int(one["id"]), str(one["name"]), one["on"] if isinstance(one.get("on"), dict) and {"kind", "name"} <= one["on"].keys() else None,
                                                                  [[float(when), str(asked), str(said)] for when, asked, said in one["turns"]], float(one["last"])) for one in got])
        self.tidy()

    def tidy(self) -> None:
        now = self.clock()
        self.all = [s for s in self.all if now - s.last < DAYS * 86400][:MOST]
        for s in self.all[READ:]:
            s.seen = None

    def save(self) -> None:
        store.soon(self.file, [{"id": s.id, "name": s.name, "on": s.on, "turns": s.turns, "last": s.last} for s in self.all if not s.private], neat=True)

    # --- which one ------------------------------------------------------------------------------------------
    @property
    def now(self) -> Subject | None:
        """The one you are on, if that is not too long ago."""
        return self.all[0] if self.all and self.clock() - self.all[0].last < RECENT else None

    def about(self, on: dict | None) -> Subject | None:
        """The last one about this file or page."""
        return next((s for s in self.all if same_place(s.on, on)), None) if on else None

    def fitting(self, text: str) -> list[Subject]:
        """Those that your words may name, the best first."""
        want = stems(text)
        scored = [(alike(want, stems(f"{s.name} {s.on['name'] if s.on else ''}")) * 2 + alike(want, stems(" ".join(asked for _, asked, _ in s.turns))), s) for s in self.all]
        return [s for n, s in sorted(scored, key=lambda one: -one[0]) if n]

    def offered(self, text: str, most: int = 8) -> list[Subject]:
        """What Claude chooses from: the last five, and older ones that your words fit. In the order of time."""
        first = self.all[:5]
        some = first + [s for s in self.fitting(text) if s not in first][:most - len(first)]
        return sorted(some, key=lambda s: -s.last)

    # --- what is said ----------------------------------------------------------------------------------------
    def new(self, name: str = "", on: dict | None = None) -> Subject:
        """It is only kept once something was said about it."""
        return Subject(time.time_ns(), " ".join(name.split())[:60], on)

    def had(self, one: Subject, asked: str, said: str, on: dict | None = None, seen=None, private: bool = False) -> None:
        """You asked this and he said that: now this is the subject you are on."""
        now = self.clock()
        one.name = one.name or " ".join(asked.split())[:60]
        one.on = on or one.on
        one.seen = seen or one.seen
        one.private = one.private or private
        one.last = now
        one.turns = [*one.turns, [now, covered(" ".join(asked.split()))[:ASKED], covered(" ".join(said.split()))[:SAID]]][-TURNS:]
        self.all = [one, *(s for s in self.all if s is not one)]
        self.tidy()
        self.save()

    def take_back(self, one: Subject, turn: list | None) -> None:
        """That question was not about this subject after all."""
        if one in self.all and any(t is turn for t in one.turns):
            one.turns = [t for t in one.turns if t is not turn]
            if one.turns:
                one.last = one.turns[-1][0]
            self.all = sorted((s for s in self.all if s.turns), key=lambda s: -s.last)
            self.save()

    def forget(self, one: Subject | None = None) -> list:
        """That one, or all. Gives what was there, for Undo."""
        was, self.all = self.all, [s for s in self.all if one and s is not one]
        self.save()
        return was

    def put_back(self, was: list) -> None:
        self.all = sorted({s.id: s for s in [*was, *self.all]}.values(), key=lambda s: -s.last)
        self.save()
