"""The newest files in your own folders that a few words fit. Names, places and dates only: no file is opened. From Dart, with days, places and kinds added."""

from __future__ import annotations

import os
import re
import stat
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import keep

SKIP = frozenset("node_modules venv __pycache__ site-packages dist build appdata".split())
ALIKE = tuple(frozenset(g.split()) for g in ("assignment coursework homework essay report submission", "slides presentation deck", "cv resume", "photo picture image", "notes note"))
SMALL = frozenset("my the a an of on for about latest last newest most recent recently file files document documents doc from in i that which was is one called named with to and me it some new old "
                  "made make saved save got worked working wrote written downloaded edited changed used opened yesterday today week month".split())
KINDS = {"pdf": "pdf", "pdfs": "pdf", "word": "doc", "spreadsheet": "sheet", "excel": "sheet", "slides": "slides", "presentation": "slides", "powerpoint": "slides", "picture": "img", "pictures": "img",
         "photo": "img", "photos": "img", "image": "img", "screenshot": "img", "video": "film", "recording": "film sound", "song": "sound", "zip": "zip", "csv": "csv"}
PLACES = {"desktop": "Desktop", "downloads": "Downloads", "documents": "Documents", "pictures": "Pictures", "videos": "Videos", "music": "Music", "onedrive": "OneDrive"}
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
USUAL = frozenset("doc pdf sheet slides csv zip code".split())


@dataclass
class Wish:
    words: frozenset = frozenset()
    kinds: frozenset = frozenset()
    place: str = ""
    since: float = 0.0
    until: float = field(default=float("inf"))


def pieces(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+|\d+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).casefold()))


def every(name: str) -> set[str]:
    """The words of a name on the PC, also the ones with capitals inside them: IoT is one word when you say it, and JavaNotes two."""
    return pieces(name) | pieces(name.casefold())


def same_name(a: str, b: str) -> bool:
    """IoT and iot, Java Notes and JavaNotes, week-2 and Week 2."""
    a, b = (re.sub(r"[\W_]+", "", t.casefold()) for t in (a, b))
    return bool(a) and a == b or bool(pieces(a)) and pieces(a) == pieces(b)


def has_all(name: str, said: str) -> bool:
    """Every word that was said is in the name."""
    has = every(name)
    return any(want and all(any(h == w or len(w) > 3 and h.startswith(w) for h in has) for w in want) for want in (pieces(said), pieces(said.casefold())))


def wish(said: str, today: date | None = None) -> Wish:
    """What was asked for: 'the pdf I downloaded yesterday about shade' has a kind, a place, a day and one word."""
    said, today = said.casefold(), today or date.today()
    w, start = Wish(), lambda d: datetime(d.year, d.month, d.day).timestamp()
    if m := re.search(r"\b(?:in|on|from) (?:my |the )?(desktop|downloads?|documents|pictures|videos|music|onedrive)\b(?: folder)?", said):
        w.place = PLACES.get(m[1], "Downloads")
        said = said.replace(m[0], " ")
    if re.search(r"\bdownloaded\b", said):
        w.place = w.place or "Downloads"
    day = next((i for i, d in enumerate(DAYS) if re.search(rf"\b(?:on|from|last|since) {d}\b", said)), None)
    monday = today - timedelta(today.weekday())
    if "yesterday" in said:
        w.since, w.until = start(today - timedelta(1)), start(today)
    elif re.search(r"\b(?:today|this (?:morning|afternoon|evening))\b", said):
        w.since = start(today)
    elif "last week" in said:
        w.since, w.until = start(monday - timedelta(7)), start(monday)
    elif "this week" in said:
        w.since = start(monday)
    elif day is not None:
        that = today - timedelta((today.weekday() - day) % 7 or 7)
        w.since = start(that)
        if not re.search(r"\bsince\b", said):
            w.until = start(that + timedelta(1))
        said = said.replace(DAYS[day], " ")
    said = re.sub(r"\bthis (morning|afternoon|evening)\b", " ", said)
    words = pieces(said) - SMALL
    w.kinds = frozenset(k for one in words & KINDS.keys() for k in KINDS[one].split())
    w.words = frozenset(words - {o for o in words & KINDS.keys() if o not in ("slides", "presentation", "photo", "picture", "image", "screenshot", "recording")} if w.kinds else words)
    if w.kinds and w.words <= KINDS.keys():
        w.words = frozenset({"screenshot"} & w.words)
    return w


def fits(name: str, around: str, words: frozenset) -> int:
    """3: its name says all of it. 2: something alike, or the folder says it. 0: no."""
    if not words:
        return 3
    has = lambda word, there: any(o == word or len(word) > 3 and o.startswith(word) or len(o) > 3 and word == o + "s" for o in there)
    mine, near = every(name), every(around)
    if all(has(w, mine) for w in words):
        return 3
    both = mine | near
    return 2 if all(has(w, both) or any(w.rstrip("s") in g and any(has(o, both) for o in g) for g in ALIKE) for w in words) else 0


def newest(w: Wish, roots=None, most: int = 4, seconds: float = 4, stop=lambda: False) -> tuple[list[dict], bool]:
    """The best fitting ones, newest first, and whether he could look at everything. Never call it from the window: it takes a moment."""
    roots = keep.places() if roots is None else roots
    roots = [r for r in roots if r[0] == w.place] or roots if w.place else roots
    waiting, seen, found, until, whole = [(p, p, 0) for _, p in roots], set(), {}, time.monotonic() + seconds, True
    while waiting:
        if stop() or time.monotonic() > until:
            whole = False
            break
        folder, root, deep = waiting.pop(0)
        if os.path.normcase(folder) in seen:
            continue
        seen.add(os.path.normcase(folder))
        try:
            with os.scandir(folder) as inside:
                for e in inside:
                    if e.name.startswith((".", "~$", "$")) or e.is_symlink() or e.is_junction():
                        continue
                    info = e.stat(follow_symlinks=False)
                    if info.st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if deep < 6 and e.name.casefold() not in SKIP:
                            waiting.append((e.path, root, deep + 1))
                        continue
                    kind = keep.KIND.get(os.path.splitext(e.name)[1][1:].lower(), "other")
                    if not info.st_size or kind not in (w.kinds or USUAL) and not (not w.kinds and w.words and kind != "other"):
                        continue
                    when = max(info.st_mtime, info.st_birthtime if w.place == "Downloads" else 0)  # a download keeps the date of its maker
                    if w.since <= when < w.until:
                        rank = fits(e.name, os.path.relpath(folder, os.path.dirname(root)), w.words)
                        if rank:
                            found[os.path.normcase(e.path)] = rank, when, e.path
        except OSError:
            whole = False
    best = max((r for r, _, _ in found.values()), default=0)
    picked = sorted((f for f in found.values() if f[0] == best), key=lambda f: -f[1])[:most]
    return [{**keep.Store.of_file(p), "when": when} for _, when, p in picked], whole


def likely(said: str, roots=None, most: int = 4, seconds: float = 4, stop=lambda: False) -> list[dict]:
    """The same for words that Claude gives: "cv, resume, curriculum vitae" are three names for one file, and one of them is enough."""
    hits, _ = newest(wish(said), roots, most, seconds, stop)
    ways = [w for w in re.split(r"\s*[,;/|]\s*|\s+or\s+", said) if w.strip()]
    if not hits and 1 < len(ways) < 7:
        got = {os.path.normcase(h["path"]): h for w in ways if wish(w).words for h in newest(wish(w), roots, most, seconds / 2, stop)[0]}
        hits = sorted(got.values(), key=lambda h: -h["when"])[:most]
    return hits
