"""What he does while he is busy for you: he searches among small cards of light, reads a page, or sits inside a ring of screens. How it looks is in work.js; this says when.

It never holds up an answer. A job that is done within a moment shows nothing of it, and when the answer comes his light is gone in a quarter of a second and he reacts at once.
It keeps out of the way of the messages too: he takes nothing up while a card of theirs moves, for both at once is more than one picture has time for."""

from __future__ import annotations

import random
import re

SOON, LONG, MOST = .45, 3.0, 90.0  # seconds before he takes up his cards; before he opens the ring; after that he just stands there, for a job of ten minutes would keep the PC busy with him
LATE, REST = 5, 60.0  # so many late pictures out of the last 45 are too many; and so long he then does without his light
BIG = 20.0  # a job as long as this gets the big cheer
WAITS = re.compile(r"I |Asking |Closing |Opening |Copying")  # there he only waits for something else
SEARCH = re.compile(r"Look(?:ing)? (?!in .+\.\w{2,5}$)|Finding|Seeing|Searching|Checking")
READ = re.compile(r"Looking|Reading|Thinking|Translating|Putting it in plain|Working out what it means|Going through|Holding them|Rewriting|Writing")
CALM = {"idle", "ledge", "polish", "doze", "present", "land"}  # acts that make way for it
KINDS = {**dict.fromkeys("png jpg jpeg gif webp bmp heic svg tif tiff".split(), "pic"), **dict.fromkeys("xlsx xls csv ods".split(), "table"), **dict.fromkeys("mp4 mov mkv avi webm mp3 wav m4a".split(), "film"), **dict.fromkeys("eml msg".split(), "mail")}


def kind_of(title: str) -> str:
    """The scene for a job with this title: search, read, ring, or none at all."""
    return "" if not title or WAITS.match(title) else "search" if SEARCH.match(title) else "read" if READ.match(title) else "ring"


def rows_of(text: str) -> list[float]:
    """How long the first seven lines of a page are, each as a part of the longest. Only that goes onto his card, never a word."""
    lines = [len(part) for line in text[:3000].splitlines() if line.strip() for part in (line.strip()[i:i + 80] for i in range(0, len(line.strip()), 80))][:7]
    return [round(max(.12, n / max(lines)), 2) for n in lines] + [0.0] * (7 - len(lines)) if lines else []


class AtWork:
    def __init__(self, him) -> None:
        self.him, self.job, self.kind, self.began, self.since, self.shown = him, None, "", 0.0, {}, None
        self.proud = False  # that was a long one
        self.hushed = False
        self.slow, self.pace, self.tired = 0, [], -99.0  # how late his pictures come while his light is on, and when it was too much
        self.next, self.own = None, 0  # when he does something of his own again, and what it was

    def js(self, name: str, *values) -> None:
        self.him.fig.check(self.him.fig.js.evaluate(f"work.{name}({','.join(repr(v) for v in values)})"))

    def free(self) -> bool:
        him = self.him
        return him.mode == "stand" and not (him.play or him.grip or him.home or him.absent or him.ghost or him.napping or him.unseen or him.talk.state or him.bag.open) and him.hot < .02

    def step(self, now: float) -> None:
        him, jobs = self.him, self.him.talk.skills.jobs.all
        self.since = {n: self.since.get(n, now) for n in (j.number for j in jobs)}
        if (moves := self.moves()) != self.hushed and (self.kind or not moves):
            self.hushed = moves
            self.him.fig.check(self.him.fig.js.evaluate(f"work.hush = {int(moves)}"))
        if self.kind:
            if not self.free() or self.job and not self.job.going or now - self.began > (MOST if self.job else 26):
                return self.drop()
            if not self.job and not him.fig.busy:  # what he did for himself is finished
                self.kind = ""
            him.disturb(now)
            if self.job and self.job.rows and self.job.rows is not self.shown:
                self.shown = self.job.rows
                self.js("reads", ",".join(map(str, self.shown)))
            if self.job or not self.known(now):
                return
            self.drop()  # work for you comes before his own
        if not moves and now - self.tired > REST and self.free() and him.fig.mood in CALM:
            if job := self.known(now):
                self.begin(kind_of(job.title), now, job)
            else:
                self.pastime(now)

    def moves(self) -> bool:
        """Does the card with the messages come, go or change its size?"""
        f = self.him.talk.frame
        return abs(f.p.to - f.p.x) > .03 or f.p.to > 0 and not f.settled()

    def brake(self, now: float, gone: float) -> None:
        """Every picture. A busy PC never makes him shake: when pictures come late his light is painted more seldom, and when that isn't enough it goes away for a while."""
        if not self.him.fig.wide:
            self.pace = []
            if self.slow and not self.kind:
                self.slow = 0
                self.js("ease", 0)
            return
        self.pace = [*self.pace[-44:], gone > self.him.period * 1.5]
        if len(self.pace) < 20 or sum(self.pace) < LATE:
            return
        self.pace = []
        if not self.slow:
            self.slow = 1
            self.js("ease", 1)
        else:
            self.tired = now
            if self.kind:
                self.drop()

    def known(self, now: float):
        """The newest job that has gone on long enough to show."""
        for job in sorted(self.him.talk.skills.jobs.all, key=lambda j: -j.number):
            kind = "" if job.quiet else kind_of(job.title)
            if kind and (LONG if kind == "ring" else SOON) < now - self.since.get(job.number, now) < MOST:
                return job
        return None

    def begin(self, kind: str, now: float, job=None) -> None:
        self.kind, self.job, self.began, self.shown, self.proud = kind, job, now, None, False
        self.js("begin", kind)

    def drop(self) -> None:
        self.kind, self.job = "", None
        self.js("fold")

    def pastime(self, now: float) -> None:
        """Nothing to do for a few minutes: he works at something of his own, or builds a small castle. Not while you type, focus or watch, and not with a message beside him."""
        him, quiet = self.him, self.him.quiet()
        if self.next is None:
            self.next = now + 150 + random.random() * 120
        if now < self.next or not 5 < quiet < 140 or now - him.calm_at < 60 or him.talk.list or him.visit or him.ears.music or him.talk.skills.clocks.focused:
            return
        self.next, self.own = now + 240 + random.random() * 240, self.own + 1
        self.begin("screens" if self.own % 2 else "idle", now)

    # --- what the jobs tell -----------------------------------------------------------------------
    def hears(self, job, words: str) -> None:
        """What a job says it is at. The next card is of that kind, and "3 of 40" is how far the bright line runs round the ring."""
        if job is not self.job:
            return
        if name := re.search(r"\.([A-Za-z0-9]{2,5})\b(?=\W*$|, )", words):
            self.js("sees", KINDS.get(name[1].lower(), "text"))
        if (part := re.search(r"\b(\d+) of (\d+)\b", words)) and int(part[2]):
            self.js("far", min(1.0, int(part[1]) / int(part[2])))

    def over(self, job, well: bool) -> None:
        """The answer is there."""
        if job is self.job and self.kind:
            self.proud = well and self.kind == "ring" and self.him.last - self.began > BIG
            self.drop()

    def holds(self, mood: str, seconds: float) -> bool:
        """He would show a feeling now. After a long job at his ring he is prouder than that."""
        proud, self.proud = self.proud and mood == "done", False
        if proud:
            self.him.fig.feel("cheer", 2.7)
        return proud
