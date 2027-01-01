"""What you mean by "this": the one place that decides it, for everything he can do.

In this order: what you name, what you chose in his bag, what you have selected in File Explorer or on the desktop, the words you selected
in the window in front, the file he stands on or your pointer was on, what the two of you just had, and the window in front. When two of them fit he asks which.
What is selected, of any kind, comes from selection.py. What of it can't be used for what you ask is said, never left out in silence.

Inside a window the same holds: what you selected comes before the place where he stands or your mouse rests, unless your words say that place."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field

import at
import find
import keep
import offer
import selection
import windows
from jobs import Final, Trouble
from parts import Part

PAGE = re.compile(r"\b(?:web ?)?(?:page|article|site|website|window|screen|tab|e?-?mail|message|paragraph|sentence|selection|text|part|post|story|passage|line|chat|conversation|thread|app|program)s?\b", re.I)
FILE = re.compile(r"\b(?:files?|documents?|docs?|pdfs?|pictures?|photos?|images?|screenshots?|sheets?|spreadsheets?|presentations?|slides|reports?|recordings?|songs?|videos?|folders?|zips?|essays?|papers?|assignments?)\b", re.I)
KINDS = {"pdf": "pdf", "picture": "img", "photo": "img", "image": "img", "screenshot": "img", "sheet": "sheet csv", "spreadsheet": "sheet csv", "presentation": "slides", "slides": "slides", "recording": "sound film", "song": "sound", "video": "film", "zip": "zip"}
BAG = re.compile(r"\b(?:bag|pot)\b", re.I)
SELECTED = re.compile(r"\b(?:selected|highlighted|marked|clicked)\b", re.I)
MANY = re.compile(r"\b(?:these|those|them|both|all|two|three|four|every|files|documents|docs|pdfs|pictures|photos|images|ones|things)\b", re.I)
BACK = re.compile(r"^(?:it|that|them|that one)$", re.I)  # points back at what you just had; "this" points at what is there
SMALL = find.SMALL | frozenset("this that these those them they he she his her your yours you kettle bag pot selected highlighted marked whole entire one ones thing things all both two three into inside there here please".split())
KIND_WORDS = frozenset(w for w in re.findall(r"[a-z]+", FILE.pattern + PAGE.pattern) if len(w) > 2) | {w[:-1] for w in re.findall(r"[a-z]+s\b", FILE.pattern + PAGE.pattern)} | {w + "s" for w in KINDS} | find.KINDS.keys()
SHORTCUT = (".lnk", ".url")
WHOLE = re.compile(r"\b(?:page|article|site|website|email|mail|letter|post|story|window|whole|entire|everything|document|pdf)\b", re.I)  # all of it, whatever is selected
PLACE = re.compile(r"\b(?:you(?:'re| are)? (?:now |just )?(?:stand|sit|rest)(?:ing)?\b|you(?:'re| are) (?:now )?(?:on|at|in|over|next to|beside)\b|(?:under|underneath|beneath|below|behind|beside|next to) you\b|i(?:'ve| have)? (?:just )?(?:put|dropped|placed|set) you\b"
                   r"|(?:under|underneath|below|at|by|near|where) (?:my|the) (?:mouse|pointer|cursor)|i(?:'m| am) (?:pointing|hovering))", re.I)  # "the paragraph you stand on"


@dataclass
class Here:
    """Everything "this" can be at this moment. Files are things as his bag keeps them."""
    hwnd: int = 0
    chosen: list = field(default_factory=list)
    selected: list = field(default_factory=list)
    under: dict | None = None
    put: bool = False          # he was put on it just now, so it is meant
    last: dict | None = None   # what the two of you just had
    fresh: bool = False        # less than a minute ago, and you are still in the same window
    bag: list = field(default_factory=list)
    count: int = 0  # how many are selected; he looks at the first of them only
    away: list = field(default_factory=list)  # what is selected in windows that are not in front, see selection.elsewhere
    pictures: list = field(default_factory=list)  # all that lie in the folder in front, for Claude
    folder: dict | None = None  # the folder that is open in front, or a place of Windows that is no real folder
    window: dict | None = None  # windows.about(); nothing for a private one
    private: bool = False
    names: dict = field(default_factory=dict)  # your own names
    card: tuple = ("", ())     # the title of the card that he shows now, and the names of its choices
    shown: tuple = ("", ())    # the title of his last card with things to choose from, and those things
    talked: list = field(default_factory=list)  # files that you talked about lately
    connected: list = field(default_factory=list)  # what he keeps up with, see connected.py
    asks_text: object = None   # tells what is highlighted in the window in front, see selection.marked; asked only when it matters

    @property
    def mark(self):
        if callable(self.asks_text):
            self.asks_text = self.asks_text()
        return self.asks_text

    @property
    def text(self) -> bool:
        """Something is highlighted in the window in front, on purpose."""
        return bool(self.mark and self.mark.sure)

    @property
    def near(self) -> str:
        """The real folder that is open in front."""
        return self.folder.get("path", "") if self.folder else ""


class Which(list):
    """More than one fits: he asks. None among them is the window."""


def by_place(said: str) -> bool:
    """Do your words mean the place he stands on, or where your mouse is?"""
    return bool(PLACE.search(said))


def settled(got, said: str = "", on: str = ""):
    """A page as page.read() gives it: of what you selected and the paragraph at that place only the one you mean is left. on: your words for it, such as "this page"."""
    mark, drop = getattr(got, "marked", None), False
    if mark and not mark.sure and mark.words and selection.THIS_ONE.search(f"{said} {on}"):  # one row, and you say "this row"
        mark.sure, got.chosen = True, mark.words
    if by_place(said):
        drop = bool(got.pointed)
    elif WHOLE.search(on) and not SELECTED.search(on):
        drop = True
    elif got.chosen or mark and mark.boxes:
        got.pointed = ""
    if drop:
        got.chosen = ""
    if mark and (drop or not mark.sure):
        got.marked, got.cut = None, []
    return got


def is_file(it: dict | None) -> bool:
    """One he may change. Not a copy that he only has to read something in a zip or in the Recycle Bin."""
    return bool(it) and it["kind"] == "file" and not it.get("lent")


def thing(got: dict) -> dict:
    """What selection.py tells, as a thing. One without a path stays what it is."""
    if "path" not in got:
        return got
    it = item(got["path"])
    return {**it, "name": got["name"]} if got.get("name") else it


def same(a: dict, b: dict) -> bool:
    return a is b or a["kind"] == b["kind"] and keep.Store.same(a, b)


def once(things: list) -> list:
    out: list = []
    for it in things:
        if it and not any(same(it, o) for o in out):
            out.append(it)
    return out


def kinds(on: str) -> set:
    """The kinds of file that word can be. None for "file" or "document", which can be anything."""
    return {k for word, many in KINDS.items() if re.search(rf"\b{word}s?\b", on, re.I) for k in many.split()}


def fitting(things: list, on: str) -> list:
    want, folder = kinds(on), re.search(r"\bfolders?\b", on, re.I)
    if folder:
        return [i for i in things if i.get("folder") or i.get("holds")]
    return [i for i in things if (i["kind"] == "file" or selection.is_odd(i)) and keep.look_of(i)[0] in want] if want else list(things)


ALL_THERE = re.compile(r"\b(?:these|those|all|every|both|the|my)\b(?:\W+\w+){0,3}?\W+(?:files|documents|docs|pdfs|pictures|photos|images|screenshots|sheets|spreadsheets|presentations|recordings|songs|videos|wallpapers|zips)\b|\ball of (?:these|them|those)\b", re.I)


def all_there(on: str, here: Here) -> list:
    """"These pictures", and none is selected: those that lie in the folder in front of you, on the desktop, or in the folder of the picture you look at."""
    bare = re.fullmatch(r"\W*(?:all )?(?:of )?(?:these|those|them)(?: ones| things)?\W*", on, re.I) and (here.folder or not here.hwnd)  # in File Explorer it can only be what lies there
    if not (ALL_THERE.search(on) or bare) or here.private:
        return []
    import filing
    want, shown = kinds(on), (here.window or {}).get("file") or ""
    if here.folder and not here.near:  # the results of a search, a library: Windows knows what is in it
        got = [thing(i) for i in selection.of_view(here.hwnd)]
        return [i for i in got if keep.look_of(i)[0] in want] if want else got
    folder = here.near or ("" if here.hwnd else at.desktop_folder()) or (os.path.dirname(shown) if os.path.isabs(shown) and keep.look_of(keep.Store.of_file(shown))[0] in want else "")
    if not folder:
        return []
    return [keep.Store.of_file(p) for p in filing.lying_in(folder) if not want or keep.look_of(keep.Store.of_file(p))[0] in want]


def said_away(on: str) -> bool:
    """Do your words fit something that you selected in a window behind the one in front?"""
    return bool(SELECTED.search(on) or re.search(r"\b(?:files?|folders?|icons?|shortcuts?)\b", on, re.I))


def name_words(on: str) -> set:
    """What is left of "the budget pdf in your bag": budget."""
    return {w for w in find.pieces(on) if w not in SMALL and w not in KIND_WORDS and len(w) > 1}


def called(words: set, things: list) -> list:
    """The things whose names those words fit, only the best of them."""
    if not words:
        return []
    scored = [(sum(any(o == w or len(w) > 3 and (o.startswith(w) or w.startswith(o) and len(o) > 3) for o in find.every(it["name"])) for w in words), it) for it in things]
    best = max((n for n, _ in scored), default=0)
    return [it for n, it in scored if n == best] if best * 2 >= len(words) and best else []


def choose(on: str, here: Here, several: bool = False, files: bool = False) -> list:
    """The things meant by these words. []: the window in front, or with `files` nothing at all. A Which has to be asked."""
    ok = is_file if files else bool
    def one(things: list, on_purpose: bool = False) -> list:
        """on_purpose: you chose or selected them yourself, so all of them are meant. Else more than one only if you say so."""
        things = once([t for t in things if ok(t)])
        return things if len(things) < 2 or several and (on_purpose or MANY.search(on)) else Which(things)
    everything = once([*here.chosen, *here.selected, *([here.under] if here.under else []), *([here.last] if here.last else []), *here.bag])
    if words := name_words(on):
        if got := called(words, fitting(everything, on)):
            return one(got)
        if not (here.window and called(words, [{"name": here.window["subject"]}])):
            if got := called(words, fitting(here.talked, on)):
                return one(got)
            return Which()  # named, and nothing here is called that
    if BAG.search(on):
        got = fitting(here.chosen or here.bag, on)
        return one(got, bool(here.chosen)) if got else Which()
    noun, page = FILE.search(on), PAGE.search(on)
    if page and not noun and not files:
        return []
    if SELECTED.search(on):
        mine = here.selected or here.chosen
        return one(fitting(mine, on), True) or one(mine, True)  # you may call it something else than it is
    chosen, selected = fitting(here.chosen, on), fitting(here.selected, on)
    under, last = fitting([here.under] if here.under else [], on), fitting([here.last] if here.last else [], on)
    if BACK.match(on.strip()) and here.fresh and one(last):
        return one(last)
    sure = [g for g in (chosen, selected, under if here.put else []) if one(g)]
    if here.text and not (chosen or selected or noun or files):  # words that you selected come before what he stands on and what you just had
        return []
    if len(sure) > 1:
        first = once(sure[0])
        if not all(any(same(i, f) for f in first) for g in sure[1:] for i in g):  # two different things, both on purpose
            return Which(once([i for g in sure for i in g]))
    if sure:
        return one(sure[0], True)
    if here.fresh and one(last):
        return one(last)
    if one(under) and (noun or files):
        return one(under)
    if here.folder and re.search(r"\bfolder\b", on, re.I):
        return one([here.folder])
    if noun or files:
        it = here.window or {}
        if it.get("file"):  # the file that is open in front of you
            return [] if not files else one([item(it["file"])]) if os.path.isabs(it["file"]) else []
        if one(last):
            return one(last)
        if noun and one(got := fitting(here.bag, on)):
            return one(got)
    return []


def item(path: str) -> dict:
    """A file or folder as a thing. A shortcut is what it leads to, under the name you see: "what is in this folder" is about the folder behind it.
    One that starts a program or opens a page stays itself. Both know that they are a shortcut, see itself()."""
    if not path.lower().endswith(SHORTCUT):
        return keep.Store.of_file(path)
    way, name = at.behind(path), re.sub(r" - (?:Shortcut|Copy)$", "", os.path.splitext(os.path.basename(path))[0])
    to = way.get("to", "")
    if os.path.isabs(to) and keep.near(to) and os.path.exists(to) and (os.path.isdir(to) or os.path.splitext(to)[1].lower() not in at.RUNS):
        it, end = keep.Store.of_file(to), "" if os.path.isdir(to) else os.path.splitext(to)[1]
        return {**it, "name": name if name.lower().endswith(end.lower()) else name + end, "shortcut": path, "way": way}
    return {**keep.Store.of_file(path), "name": name, "shortcut": path, "way": way}


def itself(it: dict) -> dict:
    """What you see there: the shortcut, not what is behind it. Whatever gets another name or place goes through this, so the real thing is never touched by way of its shortcut."""
    return keep.Store.of_file(it["shortcut"]) if it.get("shortcut") else it


def leads(it: dict) -> str:
    """In a few words, for the list that Claude sees."""
    if not it.get("shortcut"):
        return ""
    return "a shortcut to a folder" if it.get("folder") else "a shortcut to a file" if it["path"] != it["shortcut"] else "a shortcut to a web page" if re.match(r"https?:", it["way"].get("to", "")) else "a shortcut that starts a program"


def pair(things: list | None, on: str, who: str, here: Here) -> list:
    """The two that are held against each other, by your words or by what Claude took from them. Each is a thing, None for the window in front,
    a Which to ask about, a text with a name to look for on this PC, or "" when nothing tells which."""
    everything = once([*here.chosen, *here.selected, *([here.under] if here.under else []), *([here.last] if here.last else []), *here.bag])
    window = here.window or {}
    out: list = []

    def free(it) -> bool:
        """Not the one he has already, also not as the window that shows it."""
        shown = os.path.basename(window.get("file") or "").casefold()
        for o in out:
            if o is None or it is None:
                if o is it or shown and (o or it).get("name", "").casefold() == shown:
                    return False
            elif isinstance(o, dict) and same(o, it):
                return False
        return True

    def one(words: str):
        if w := name_words(words):
            got = called(w, [i for i in fitting(once([*everything, *here.talked]), words) if free(i)])
            if got:
                return got[0] if len(got) == 1 else Which(got)
            if window and free(None) and (called(w, [{"name": window["subject"]}]) or re.match(r"(?:this|that|these)\b", words)):  # "this job ad" is what you see
                return None
            return words
        if words:
            got = choose(words, here)
            some = [i for i in got if free(i)]
            if len(some) > 1:
                return Which(some)
            if some:
                return some[0]
            if not got and not isinstance(got, Which) and window and free(None):
                return None
        if here.text and window and free(None) and not here.chosen and not here.selected:
            return None
        near = [i for i in once([*here.chosen, *here.selected, *([here.last] if here.last else []), *([here.under] if here.under and here.put else [])]) if free(i)]
        return near[0] if near else None if window and free(None) else ""
    if things:
        for it in things:
            if free(it):
                out.append(it)
        if len(out) > 1:
            return out[:2]
    else:
        marked = once([*here.chosen, *here.selected])
        if len(marked) == 2 and not name_words(on) and not name_words(who):
            return marked
        out.append(one(on or "this"))
    out.append(one(who))
    return out


class Meant(Part):
    """Part of Skills."""

    which_card = which_then = None

    def snap(self) -> dict:
        """What he knows himself, taken at once. The rest is asked of Windows, in a job."""
        talk, bag, now = self.talk, self.him.bag, time.perf_counter()
        chosen = bag.chosen or (talk.picked[0] if now - talk.picked[1] < 120 else [])
        put = self.skills.handy.put_at and now - self.skills.handy.put_at[2] < 60 and (self.skills.handy.put_at[3] is self.him.spot or self.skills.in_front() == self.skills.handy.put_at[4])
        return {"hwnd": self.meant_front(), "chosen": [i for i in chosen if i in bag.store.items], "last": talk.this, "fresh": bool(talk.this) and talk.now - talk.last_seen < 45 and talk.last_in == self.skills.in_front(),
                "bag": list(bag.store.items), "names": dict(talk.memory.names), "shown": self.skills.offers.things_shown(), "card": (self.skills.offers.newest.title, [name for name, _ in self.skills.offers.on_card()]) if self.skills.offers.on_card() else ("", ()), "put": bool(put), "spots": self.skills.handy.places(), "connected": self.skills.connected.things(),
                "talked": [dict(one.on) for one in self.skills.subjects.all[:20] if one.on and one.on["kind"] == "file"]}

    def look_round(self, snap: dict, job) -> Here:
        """In a job: what you have selected, what is under him or your pointer, and the window in front."""
        snap = dict(snap)
        spots = snap.pop("spots")
        here = Here(**snap)
        here.talked = [{**it, **now} for it in here.talked if (now := keep.check(it)).get("state") != "lost"]
        if here.hwnd:
            it = windows.about(here.hwnd, True)
            here.private = windows.private(it["title"], it["exe"])
            here.window = None if here.private else it
        if not here.private:
            got, here.count = selection.picked(here.hwnd)
            here.selected = [thing(i) for i in got]
            here.folder = thing(spot) if (spot := selection.place(here.hwnd)) else None
        try:
            got = self.skills.handy.look_at(spots, ("file", "place"))
            here.under = item(got["path"]) if got["kind"] == "file" else got["thing"] if got["kind"] == "place" else None
        except Trouble:  # a private window: he saw nothing there
            pass
        here.put = here.put and bool(here.under)
        here.asks_text = (lambda: self.marked_in(here.hwnd)) if here.window else None
        return here

    marked_in = staticmethod(selection.marked)  # in a job

    def meant_front(self) -> int:
        """The window that was in front when you said it: you may have clicked another one while he was thinking."""
        req = self.skills.steps.now_step[0] if self.skills.steps.now_step else None
        hwnd = req.front if req and req.done and self.skills.steps.now_step[1] is req.done[0] else 0
        return hwnd if hwnd and self.him.edges(hwnd) else self.skills.in_front()

    @staticmethod
    def every_one(here: Here) -> list:
        """All that is selected, also when it is more than he looks at when he only looks round."""
        if here.count <= len(here.selected):
            return here.selected
        got, _ = selection.picked(here.hwnd, 5000)
        first = [thing(i) for i in got[:len(here.selected)]]
        if len(first) < len(here.selected) or not all(same(a, b) for a, b in zip(first, here.selected)):
            raise Final("Your selection has changed", "You selected something else while I was busy, so I did nothing. Tell me again.")
        return here.selected + [thing(i) for i in got[len(first):]]

    def able(self, things: list, files: bool, places: bool, job) -> tuple[list, list]:
        """In a job: (what he can use for this, what he can't). files: it has to be real files, because they may be changed. places: what is in a place without files will do."""
        good, left = [], []
        for it in things:
            if not selection.apart(it) or it.get("lent") and not files:
                good.append(it)
            elif files or not (places or selection.readable(it)):
                left.append(it)
            else:
                good.append(selection.lend(it) if selection.readable(it) and len(things) < 100 else it)
                job.tell(it["name"][:60])
        return good, left

    def cannot(self, left: list, said: str) -> None:
        """What you mean is no file, and only a file will do: he says what it is, and what he can do."""
        it, (title, text) = left[0], selection.why_not(left[0])
        self.talk.this = it
        if self.skills.steps.now_step:
            self.skills.steps.now_step[1].final = True  # no other way leads there either
        acts = [a for a in self.skills.handy.odd_acts(it) if a[0] != "What is it?"] if selection.is_odd(it) else []
        if zip_ := it["within"] if it.get("where", it.get("lent")) == "zip" else "":
            acts.append(("Open the zip", lambda m: self.talk.open(keep.Store.of_file(zip_), m)))
        self.talk.words(title if len(left) == 1 else f"None of these {len(left)} is a file I can use", text, acts, said=said, reply=True, pic=it, mood="fail", seconds=2, life=0 if acts else 12)

    def left_out(self, left: list) -> None:
        """Some of what you selected can't be used: he does the rest, and says which."""
        names = ", ".join(i["name"][:40] for i in left[:4]) + (f" and {len(left) - 4} more" if len(left) > 4 else "")
        self.talk.words(f"I left out {names}" if len(left) == 1 else f"I left out {len(left)} of them", selection.why_not(left[0])[1] if len(left) == 1 else f"{names}. They are no files that I can use for this.", life=14, reply=False, mood="ask")

    def meant(self, ask, said: str, then, several: bool = False, files: bool = False, title: str = "", any_: bool = False, places: bool = False, raw: bool = False) -> None:
        """any_: something of yours is meant, of any kind, but never the window. then(things): what you mean by it. []: the window in front. With `files` it is always files, or he asks for them.
        places: a place of Windows, such as the Recycle Bin, will do too. raw: it is only about which one you mean, nothing is read. What can't be used he says."""
        if self.skills.recall.is_gone(ask.things, said):
            return None

        def go(things, left=()):
            if left and not things:
                return self.cannot(left, said)
            if len(things) > 1 and not several:
                self.which(things, then, said, title)
            else:
                then(things)
            if left:
                self.left_out(left)
        if ask.things is not None and (ask.things or not files):
            if not raw and any(map(selection.apart, ask.things)):
                given = [i for i in ask.things if not files or i and i["kind"] in ("file", "shell")]
                self.jobs.go("", lambda job: self.able(given, files, places, job), lambda _, got: go(*got), said, quiet=True)
                return None
            things = [i for i in ask.things if not files or is_file(i)]
            if things or not files:
                return go(things)
        snap, on, rule = self.snap(), ask.on, self.skills.rule

        def work(job):
            here = self.look_round(snap, job)
            got = choose(on, here, several, files)
            words = name_words(on)
            if several and got and not isinstance(got, Which) and here.count > len(here.selected) and len(got) == len(here.selected) and got[0] is here.selected[0]:
                got = self.every_one(here)
            left: list = []
            if files:  # what you mean may be something that is no file: then never something else in its place
                all_ = choose(on, here, several)
                mine = [i for i in all_ if selection.apart(i) and (i is not here.under or here.put or any(i is s for s in here.selected))]
                if mine and (not isinstance(all_, Which) or len(mine) == len(all_)):
                    got, left = [i for i in all_ if is_file(i)], mine
            elif got and not isinstance(got, Which) and not raw:
                got, left = self.able(got, files, places, job)
            if left:
                return got, here, left
            if not files and several and (not got and not isinstance(got, Which) or len(got) == 1 and any(got[0] is i for i in here.selected)):
                there = all_there(on, here)
                if len(there) > len(got):
                    return there, here, []
            if not files and not got and not isinstance(got, Which) and not any_ and said_away(on) and (SELECTED.search(on) or not (here.window or {}).get("file")) and not (here.mark and not FILE.search(on)):
                here.away = selection.elsewhere(here.hwnd)
                if away := fitting([thing(i) for i in here.away[0]["all"]], on) if here.away else []:
                    if len(away) > 1 and not several:
                        return Which(away), here, []
                    got, left = self.able(away, files, places, job)
                    return got, here, left
                if SELECTED.search(on) and not here.mark and not (here.window or {}).get("file"):
                    raise Trouble("I don't see anything selected", "Some programs don't tell me what is highlighted in them. Copy it, or put me on it, and ask again.")
            if isinstance(got, Which) and not got and words and not BAG.search(on):  # it is not here, so look on this PC
                hits, _ = find.newest(find.wish(on), most=4, stop=lambda: not job.going)
                got = hits[:1] if len(hits) == 1 or hits and re.search(r"\b(?:latest|last|newest)\b", on) else Which(hits)
                if not hits:
                    raise Trouble(f"I can't find {' '.join(on.split())}", "Not in my bag, not on your screen, and not in your own folders.")
            if files and not got and not isinstance(got, Which) and SELECTED.search(on):  # then not the document in front: that is not what you selected
                here.away = selection.elsewhere(here.hwnd)
            if any_ and not got and here.last:
                got = [here.last]
            elif files and not got and not here.away and here.window and here.window.get("file"):  # only its name is known: look where it is
                hits, _ = find.newest(find.wish(here.window["file"]), most=8, stop=lambda: not job.going)
                got = [f for f in hits if f["name"].casefold() == os.path.basename(here.window["file"]).casefold()][:1]
            if isinstance(got, Which) and not got and BAG.search(on):
                raise Final("There is nothing like that in my bag", "Drop it on me, and ask again.")
            if files and not got and not isinstance(got, Which) and not here.away:
                here.away = selection.elsewhere(here.hwnd)
            return got, here, left

        def done(_, got):
            things, here, left = got
            if isinstance(things, Which):
                return self.which(things, then, said, title)
            if things or left or not files:
                return go(things, left)
            away = next((a for a in here.away if any("path" in i for i in a["all"])), None)  # behind the window in front: he never takes it without asking
            these = [thing(i) for i in away["all"] if "path" in i] if away else []
            near = [i for i in once([*(these if len(these) == 1 else []), *here.bag, *([here.last] if here.last else [])]) if is_file(i)][:3]
            all_ = [(f"The {len(these)} {away['where']}"[:44], these)] if several and 1 < len(these) == away["count"] else []
            ask_ = lambda: self.skills.handy.ask_for(title or "Which file do you mean?", "Drop it on me, or select it and ask again." if not several else "Drop them on me together.", then, said, near, all_)
            if not near and not all_ and self.skills.offers.on_card_more():  # there is no file, but there is something that he just showed or told: "make a pdf of it"
                return self.skills.mind.astray(said, "no file is selected or known that this can be about. It may be about what Kettle just showed on his card.", ask_, rule)
            ask_()
        self.jobs.go("", work, done, said, quiet=True)

    def two_of(self, ask, said: str, then) -> None:
        """then(one, the other): two things that you mean, None for the window in front. on: what you have, who: what it is held against."""
        if self.skills.recall.is_gone(ask.things, said):
            return
        snap = self.snap()

        def work(job):
            here = self.look_round(snap, job)
            if here.private and not (ask.things and len(ask.things) > 1):
                here.window = None
            got = pair(ask.things, ask.on.strip(" .,!?"), ask.who.strip(" .,!?"), here)
            for i, words in enumerate(got):
                if isinstance(words, str) and words:  # it has a name and is not here: on this PC
                    hits, _ = find.newest(find.wish(words), most=4, stop=lambda: not job.going)
                    hits = [h for h in hits if not any(isinstance(o, dict) and same(o, h) for o in got)]
                    got[i] = hits[0] if len(hits) == 1 else Which(hits) if hits else ""
            return got, here

        def done(_, got):
            got, here = got

            def settle(i: int) -> None:
                if i == 2:
                    return then(*got)

                def take(things):
                    got[i] = things[0] if things else None
                    settle(i + 1)
                title = ("Which one shall I check?", "And what shall I check it against?")[i]
                if isinstance(got[i], Which):
                    return self.which(got[i], take, said, title)
                if got[i] == "":
                    near = [n for n in once([*here.selected, *here.bag, *([here.last] if here.last else []), *here.talked]) if not any(isinstance(o, dict) and same(o, n) for o in got)][:3]
                    return self.skills.handy.ask_for(title, "Drop it on me, or open it and ask me again.", take, said, near)
                settle(i + 1)
            settle(0)
        self.jobs.go("", work, done, said, quiet=True)

    def which(self, things: list, then, said: str = "", title: str = "") -> None:
        """Two things fit: he never picks one for you."""
        def take(it):
            def go(m):
                self.which_card = None
                m.put()
                if it:
                    self.talk.this = it  # that is what the two of you are at now
                then([it] if it else [])
            return go
        shown = list(things)[:4]
        self.which_card = self.talk.words(title or "Which one do you mean?", "" if len(things) < 5 else f"I see {len(things)}. These are the nearest.", [(i["name"][:44], take(i), i) if i else ("The window in front", take(None)) for i in shown], said=said, reply=True, mood="ask", seconds=3)
        self.which_then = [(i, take(i)) for i in shown]

    def which_said(self, words: str) -> bool:
        """You say which one, in place of pressing it."""
        card, self.which_card = self.which_card, None
        if not card or not card.out:
            return False
        text = " ".join(re.sub(r"[^\w ]", " ", words.casefold()).split())
        nth = offer.nth_said(words)
        order = offer.pick(nth, len(self.which_then)) if nth and not offer.other_order(nth, card) else None
        hits = [self.which_then[order]] if order is not None else []
        if not nth and len(text.split()) < 8:
            got = called(name_words(text) or find.pieces(text) - SMALL, [i for i, _ in self.which_then if i])
            hits = [w for w in self.which_then if w[0] and any(w[0] is g for g in got)]
        if len(hits) != 1:
            self.which_card = card
            return False
        self.talk.done()
        hits[0][1](card)
        return True
