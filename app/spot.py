"""Pointing: whatever he talks about, he shows you which one. Sentences on a page, files and folders in File Explorer, buttons and settings.

One thing is pointed at at a time, for one message, and only while that message is in front and you are in that window. follow.py
knows where things are, marks.py draws."""

from __future__ import annotations

import difflib
import json
import math
import os
import re
import time
from dataclasses import dataclass, field

import apps
import ask as claude_asks
import at
import cards
import claude
import find
import keep
import lead
import selection
import windows
from blank import LEAST, least
from page import flat, stands
from follow import Follow, Want
from jobs import Final
from life import crosses
from light import in_the_beam
from looks import in_points
from sheet import Sheet
from parts import Part

PICK = ('{"ids":[12],"say":"what it is and what it does, max 16 words"}\n'
        "The user wants to be shown something in the program in front. The list holds the controls that can be seen now, with their numbers. Give the ids of what they mean: usually one, more only if they ask for more or two fit equally well, at most 5. "
        "Only what really is it or directly leads there, such as the button that opens those settings; then say so. If none of them is, leave ids empty.")
ALL_OF = ('{"title":"how many of what you marked, max 7 words","items":[{"name":"what it is, max 6 words","say":"what matters about it, max 16 words, or empty","quote":"copied EXACTLY, 2 to 25 words"}]}\n'
          "The user wants certain things in this text highlighted. Give every one of them, at most 12, in the order of the text. Each quote is copied WORD FOR WORD out of ONE unbroken sentence, as short as it can be and still show the thing. If there are none, leave items empty and say so in title.")
KINDS = re.compile(r"\b(?:click|press|tap|button|icon|menu|tab|settings?|options?|checkbox|tick ?box|field|link|switch|slider|box)\b", re.I)
FURTHER = "None of it is on the part you see now. Click a point to go there."
WHOLE = "This PDF only tells where its paragraphs are, so the whole paragraph is marked."
MISSING = "I can't find these exact words on the page, so they are not marked."
SAME, ALIKE = .82, .7  # how alike two names are: the same one, and worth a mention


def plain(name: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", name.casefold()).split())


def alike(want: str, name: str) -> float:
    """1: the same name. What you say is often heard a little wrong, and the end of a file's name is left out."""
    a, b = plain(want), plain(name)
    stem = plain(os.path.splitext(name)[0])
    if not a or not b:
        return 0.0
    if a in (b, stem) or a.replace(" ", "") in (b.replace(" ", ""), stem.replace(" ", "")):
        return 1.0
    words, there = a.split(), b.split()
    if all(any(t == w or len(w) > 3 and (t.startswith(w) or w.startswith(t) and len(t) > 3) for t in there) for w in words):
        return .9
    much = max(difflib.SequenceMatcher(None, a, b).ratio(), difflib.SequenceMatcher(None, a, stem).ratio()) * .97
    return much if sorted(re.findall(r"\d+", a)) == sorted(re.findall(r"\d+", stem)) else min(much, SAME - .02)  # Week 1 is not Week 2


BIN, BIN_ID = re.compile(r"(?:recycl(?:e|ing)|rubbish|trash|waste|garbage)(?: ?(?:bin|can|basket))?|(?:dust)?bin"), "645FF040-5081-101B-9F08-00AA002F954E"


def icons_called(name: str, folder: bool | None, hwnd: int) -> list:
    """The icons of that name that you see in that folder window, or on the desktop for 0: a path, or a thing without one such as the Recycle Bin. By the names that Windows shows, so also what is no file in that folder."""
    bare, out = re.sub(r"^(?:the|my|an?) |(?: (?:icon|shortcut))+$", "", plain(name)), []
    for one in selection.of_view(hwnd):
        path = one.get("path", "")
        much = 1.0 if BIN_ID in one.get("id", "").upper() and BIN.fullmatch(bare) else max(alike(n, one.get("name") or os.path.basename(path)) for n in (name, bare))
        if much >= SAME and (not path or folder in (None, os.path.isdir(at.behind(path).get("to", "") if path.lower().endswith(".lnk") else path))):
            out.append((much, path or one))
    best = max((much for much, _ in out), default=0)
    return [one for much, one in out if much >= best - .02][:6]


def search(name: str, root: str, folder: bool | None, seconds: float = 4, stop=lambda: False, skip: str = "") -> tuple[list, bool]:
    """Files and folders below this one that are called that, the best and the nearest first, and whether he could look at everything. Names only."""
    waiting, out, until, whole = [(root, 0)], [], time.monotonic() + seconds, True
    while waiting:
        if stop() or time.monotonic() > until:
            whole = False
            break
        where, deep = waiting.pop(0)
        try:
            with os.scandir(where) as all_:
                for e in all_:
                    if e.name.startswith((".", "~$", "$")) or e.is_symlink() or e.is_junction() or os.path.normcase(e.path) == skip:
                        continue
                    is_folder = e.is_dir(follow_symlinks=False)
                    if folder in (None, is_folder) and (much := alike(name, e.name)) >= ALIKE:
                        out.append((much, deep, e.path))
                    if is_folder and deep < 7 and e.name.casefold() not in find.SKIP:
                        waiting.append((e.path, deep + 1))
        except OSError:
            continue
    out.sort(key=lambda o: (-round(o[0], 2), o[1], o[2].casefold()))
    return out, whole


@dataclass
class Shown:
    """What he points at now, and for which message."""
    m: object
    hwnd: int
    want: dict
    numbers: bool = False
    follow: Follow | None = None
    stood: bool = False      # he has found his place beside it
    since: float = 0.0
    calm: float = 0.0        # for how long nothing has moved
    was: dict = field(default_factory=dict)
    go: object = None        # scroll there as soon as he can
    below: str | None = None  # what the card said before he added that the marks are further on
    lit: object = None       # the light from his eyes is on this one
    wide: bool = False       # he only knows about where it is
    brief: float = 0.0       # for so many seconds, 0: as long as the card is there
    hand: cards.Hand = field(default_factory=cards.Hand)  # do you go there with your pointer? That it happens to stand there says nothing
    lit_was: tuple = ()
    lit_calm: float = 0.0
    gone: float = 0.0        # for how long he can't see where it is


class Spots(Part):
    """Part of Skills."""

    pointing: Shown | None = None
    said_of: dict = {}  # what his last card said about each sentence
    basis = (-999.0, None, (), ())  # what the last answer rests on: when, what was read, the sentences, the web pages

    # --- pointing -----------------------------------------------------------------------------------------
    def point_at(self, m, hwnd: int, want: dict, numbers: bool = False, go=None) -> None:
        """want: key: Want. With numbers the keys are those of the points on the card, from 0."""
        self.stop_pointing(back=False)
        if not want or not m.out:
            return
        self.pointing = Shown(m, hwnd, want, numbers, since=self.talk.now, go=go)
        self.skills.marks.tapped = lambda key: self.tapped(key)
        self.skills.remember_place()

    def tapped(self, key) -> None:
        s = self.pointing
        if s and s.numbers and s.m.out and s.m.open != key:
            s.m.choose_point(key)

    def picked_point(self, key) -> None:
        """You unfolded a point: its sentence is shown, and the page goes there if you can't see it."""
        s = self.pointing
        if s:
            self.skills.marks.hot = key
            if key is not None and s.follow and not s.follow.now.spots.get(key):
                s.follow.go_to(key)

    def stop_pointing(self, back: bool = True) -> None:
        s, self.pointing = self.pointing, None
        if s:
            if s.follow:
                s.follow.stop()
            self.skills.marks.hot = None
            self.skills.marks.off()
            self.skills.glow.off()
            self.skills.glow.toward = None
            if s.lit is not None:
                self.eyes_rest()
            if back:
                self.skills.go_back()

    def along(self) -> None:
        """The page moved: its marks are drawn at once. At his own next picture they would be one picture later on the screen."""
        if self.pointing and self.pointing.follow and self.pointing.follow.now.shot is not None:
            self.step_pointing(0)
            self.skills.marks.step(0)
        elif self.skills.inplace.over_page and self.skills.inplace.over_page.follow and self.skills.inplace.over_page.follow.now.shot is not None:
            self.skills.inplace.step_over(0)

    def step_pointing(self, dt: float) -> None:
        """Every picture."""
        s, him = self.pointing, self.him
        if not s:
            return
        if not s.m.out:
            return self.stop_pointing()
        if s.m is not self.talk.cur or self.skills.in_front() != s.hwnd or him.home or him.absent:  # you are somewhere else: it waits for you
            if s.follow:
                s.follow.stop()
                s.follow, s.stood = None, False
                self.skills.marks.off()
                self.skills.glow.off()
            return
        if not s.follow:
            s.follow, s.since = self.follower(s.hwnd, s.want), self.talk.now
            s.follow.drawn = self.skills.drawn.emit
            if hasattr(self.skills.marks.air, "winId"):  # the moving page comes over his sheet with the marks, and under him
                Sheet.under = int(self.skills.marks.air.winId())
            s.follow.start()
        f, now, k = s.follow, s.follow.now, him.devicePixelRatio()
        for i, p in enumerate(s.m.points if s.numbers else ()):
            on = f.found.get(i)
            if on != p.on:
                p.on = on
                if on is False and s.want.get(i) and s.want[i].kind == "words" and MISSING not in p.say:  # never something that is only like it
                    p.set_body(f"{p.say}\n{MISSING}".strip(), s.m.wide_ - 30)
                    s.m.measure()
                s.m.update()
            if i in f.whole and WHOLE not in p.say:
                p.set_body(f"{p.say}\n{WHOLE}".strip(), s.m.wide_ - 30)
                s.m.measure()
                s.m.update()
        if s.go is not None and s.go in f.found:
            key, s.go = s.go, None
            if f.found[key] and not now.spots.get(key):
                f.go_to(key)
        if now.view[2] <= 0:
            return
        if s.lit is not None:
            self.light_up(s, now, k, dt)
            if not s.brief:  # there the light is all he points with
                return
        x, y, w, h = (v / k for v in now.view)
        pins = {key: (key + 1 if s.numbers else 0, s.want[key].kind == "words" and key not in f.whole, [(a / k, b / k, (a + c) / k, (b + d) / k) for a, b, c, d in now.spots.get(key, ())]) for key in s.want}
        self.skills.marks.before = {key: far / k for key, (far, _) in f.before.items()}
        if now.drawn:  # the graphics card shows the moving page: his own sheet waits under it, with the marks where they were
            s.was, s.calm = {key: rows for key, (_, _, rows) in pins.items() if rows}, 0.0
            return
        shot = None
        if now.shot:
            shot = getattr(self, "shot_", None)
            if not shot or shot[0].keep is not now.shot.pixels:
                from marks import as_image
                shot = self.shot_ = as_image(now.shot), now.shot.left, now.shot.top, k
        else:
            self.shot_ = None
        self.skills.marks.edge = him.screen_()[0]
        self.skills.marks.pin(pins, (x, y, x + w, y + h), shot, now.moving)
        f.marks_at = self.skills.marks.for_card(k) or (lambda view, rows: None)
        rows = {key: rows for key, (_, _, rows) in pins.items() if rows}
        if s.numbers and f.settled and any(f.found.values()) and not now.moving and (s.below is None) == (not rows) and s.go is None:  # you see no marks: he says why, until you do
            s.below, s.m.text = (s.m.text, f"{s.m.text}\n{FURTHER}".strip()) if not rows else (None, s.below)
            s.m.measure()
            s.m.update()
        s.calm = s.calm + dt if rows == s.was and not now.moving else 0.0
        s.was = rows
        if rows and s.calm > (.35 if s.stood else .12) and (f.settled or self.talk.now - s.since > 1.5) and him.mode == "stand" and not him.play and not him.grip and him.key and him.key[0] == s.hwnd:  # first he comes to that window, else he would move twice
            if s.stood and not self.covers(rows) and not (self.skills.stands.thought < self.skills.stands.stirred() and self.skills.stands.hides_much()):
                pass
            elif self.skills.stands.seen_now() or self.talk.now - s.since > .8 and s.calm > .8:  # he has looked where the page is empty
                s.stood, s.calm = True, -1.5
                self.stand_clear([b for r in rows.values() for b in r])

    # --- the light from his eyes ---------------------------------------------------------------------------------
    def light_up(self, s: Shown, now, k: float, dt: float) -> None:
        """On the one that he is at. While the page moves it is out, and it comes back when the page rests."""
        him, spots = self.him, now.spots.get(s.lit, ())
        rows = [(a / k, b / k, (a + c) / k, (b + d) / k) for a, b, c, d in spots]
        still = bool(rows) and not now.moving and not now.shot and not now.drawn
        box = (min(r[0] for r in rows), min(r[1] for r in rows), max(r[2] for r in rows), max(r[3] for r in rows)) if rows else ()
        s.lit_calm = s.lit_calm + dt if still and s.lit_was and s.lit_was[0] == s.lit and max(abs(a - b) for a, b in zip(s.lit_was[1], box)) < 1.5 else 0.0
        s.lit_was = (s.lit, box) if box else ()
        s.gone = 0.0 if rows else s.gone + dt
        if not still:
            self.skills.glow.off(fast=True)
            if s.gone > 1.6 and s.go is None and s.follow.settled and self.talk.now - s.since > 2:
                self.skills.walk.walk_moved()
            return
        if s.lit_calm < .1:  # a step to another part comes here too: the light then stays where it was until he goes there
            return
        if s.brief and self.skills.glow.want:
            s.brief -= dt
            if s.brief <= 0 or him.pressing() or s.hand.feel(him.pointer(), [box]) >= 0:  # you are there
                s.lit = None
                self.skills.glow.off()
                return self.eyes_rest()
        soft = min(44, 14 + .16 * max(box[2] - box[0], box[3] - box[1])) if s.wide else 6
        self.skills.glow.shine((box[0] - soft, box[1] - soft, box[2] + soft, box[3] + soft))
        if him.mode != "stand" or him.play or him.grip or self.talk.state:
            return
        if him.fig.mood in ("idle", "ledge", "point", "read", "shine"):
            him.disturb(time.perf_counter())
            if him.fig.mood != "shine":
                him.fig.feel("shine")
            him.aim((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        if not s.brief and s.lit_calm > .12 and him.key and him.key[0] == s.hwnd and (not s.stood or self.covers({0: [box]})) and (self.skills.stands.seen_now() or self.talk.now - s.since > .8):
            all_ = [(a / k, b / k, (a + c) / k, (b + d) / k) for key in s.want for a, b, c, d in now.spots.get(key, ())]
            s.stood = True
            self.stand_lit(all_, box)

    def stand_lit(self, all_: list, box: tuple) -> None:
        """Where he and his card cover none of what he is going to show, this part least of all, and his card isn't in the way of the light."""
        him, blank = self.him, self.skills.stands.blank()
        s = him.size_
        whole = min(b[0] for b in all_), min(b[1] for b in all_), max(b[2] for b in all_), max(b[3] for b in all_)
        to = self.skills.glow.toward = (whole[0] + whole[2]) / 2, (whole[1] + whole[3]) / 2
        shared = lambda z, b: max(0, min(z[2], b[2]) - max(z[0], b[0])) * max(0, min(z[3], b[3]) - max(z[1], b[1]))

        def bad(x, y, _=0):
            zones = [him.body(x, y), *self.talk.zones_at(x, y)]
            return (3 * sum(shared(z, b) for z in zones for b in all_) + 30 * sum(shared(z, box) for z in zones) + .1 * sum(shared(z, whole) for z in zones) + 900 * sum(in_the_beam(z, (x, y - .47 * s), to) for z in zones[1:])
                    + (.15 * self.skills.stands.hides(x, y, blank) if blank else 0) + .6 * math.hypot(x - to[0], y - to[1]) + .3 * (abs(x - him.x_) + abs(y - him.y_)))
        best = least(him, bad, .3)
        if best[0] + 120 < bad(him.x_, him.y_):
            him.step_aside(*best[1:], shows=True)

    def eyes_rest(self) -> None:
        if self.him.fig.mood == "shine":
            self.him.fig.feel(self.him.rest_act())

    @staticmethod
    def follower(hwnd: int, want: dict) -> Follow:
        return Follow(hwnd, want)

    def covers(self, rows: dict) -> bool:
        """Does he, or his card, lie over something he shows?"""
        him, m = self.him, self.talk.cur
        mine = [him.body(him.x_, him.y_), m.box, *(c.box for c in m.chips if not c.off)]
        return any(crosses(b, z, -3) for r in rows.values() for b in r for z in mine)

    def stand_clear(self, boxes: list) -> None:
        """Where he and his card cover none of it, and as little as possible of the text round it."""
        blank = self.skills.stands.blank()
        place = self.skills.leads.place_by(boxes[0], []) if len(boxes) == 1 else None
        if len(boxes) == 1 and not (blank and place and self.skills.stands.hides(*place, blank) > LEAST):  # one thing: beside it, unless his card would lie on other words there
            self.skills.leads.stand_by(boxes[0], [])
        else:
            best, there, here, _ = [got for got in self.skills.stands.weighing_places(blank, boxes) if got][-1]
            if self.skills.stands.better_there(there, here):
                self.him.step_aside(*best, shows=True)

    def show_next(self, m, hwnd: int, want: dict) -> None:
        """Scrolls to the first of them you can't see, or marks them again."""
        s = self.pointing
        if not s or s.m is not m or not s.follow:
            return self.point_at(m, hwnd, want, go=0)
        seen = s.follow.now.spots
        s.go = next((k for k in want if not seen.get(k)), 0)

    # --- a card whose points are marked in what it is about -----------------------------------------------------
    def tell_points(self, m, title: str, gist: str, items: list, seen, acts, said: str, **more) -> None:
        """items: (a few words, what there is to say, the sentence as it stands there)."""
        self.basis = self.talk.now, seen, tuple(q for _, _, q in items if q), ()
        want = {i: Want("words", q) for i, (_, _, q) in enumerate(items) if q}
        acts, self.said_of = list(acts), {q: ". ".join(filter(None, (a.rstrip("."), b))) for a, b, q in items if q}
        if want and len(acts) < 4 and self.skills.keepmarks.is_pdf(seen):
            acts.append(("Keep in the PDF", lambda m: self.skills.keepmarks.keep_marks(None)))
        if want and not seen.hwnd and seen.file and self.opens(seen.file):
            acts.insert(0, ("Mark it in the file", lambda m: self.open_and_mark(seen.file, m, want, True)))
        m.say(title, gist, acts[:4], said=said, reply=True, points=[(a, b) for a, b, _ in items], pick=self.picked_point, **more)
        if seen.hwnd:
            self.point_at(m, seen.hwnd, want, True)

    @staticmethod
    def opens(it: dict) -> bool:
        return it["kind"] == "file" and not it.get("folder") and os.path.splitext(it.get("path", ""))[1].lower() in (".pdf", ".docx", ".doc", ".txt", ".md", ".htm", ".html")

    def open_and_mark(self, it: dict, m, want: dict, numbers: bool = False, start=None) -> None:
        """Opens your file, waits until you see it, and marks it there."""
        (start or (lambda: self.him.bag.launch(it)))()
        if not want:
            return
        stem = plain(os.path.splitext(it["name"])[0])
        self.when_open(lambda hwnd: stem and stem in plain(windows.title(hwnd)), lambda hwnd: self.point_at(m, hwnd, want, numbers), m)

    def when_open(self, right, then, m) -> None:
        """then(window) once a window is in front for which right(window) is true. It waits a while, and gives up without a word: you have gone on."""
        def work(job):
            until = time.monotonic() + 25
            while job.going and time.monotonic() < until and m.out:
                hwnd = windows.user32.GetForegroundWindow() or 0
                try:
                    if hwnd and right(hwnd):
                        return hwnd
                except Exception as e:  # a window that is only just being made
                    print("Waiting for it to open:", repr(e)[:120], flush=True)
                job.over.wait(.35)
            return 0
        self.jobs.go("", work, lambda _, hwnd: then(hwnd) if hwnd and m.out else None, quiet=True)

    def point_out(self, m, words: str) -> None:
        """An answer that names files or folders you can see: they are ringed."""
        hwnd = self.skills.in_front()

        def work(job):
            folder = at.folder_in(hwnd) if hwnd else at.desktop_folder()
            if not folder:
                return []
            text, out = f" {plain(words)} ", []
            for name in sorted(os.listdir(folder), key=len, reverse=True):
                stem = plain(os.path.splitext(name)[0])
                if len(stem) > 2 and f" {stem} " in text:
                    out.append(name)
                    text = text.replace(f" {stem} ", " | ")
            return out[:9]
        self.jobs.go("", work, lambda _, names: self.point_at(m, hwnd, {i: Want("file", n) for i, n in enumerate(names)}) if names and m.out and not (self.pointing and self.pointing.m is m) else None, quiet=True)

    # --- where did you get that from ---------------------------------------------------------------------------------
    def do_source(self, ask, said: str) -> None:
        when, seen, quotes, pages = self.basis
        if self.talk.now - when > 900:
            return self.talk.words("Which answer do you mean?", "Ask me something first, then I show you where I have it from.", said=said, reply=True, mood="ask", life=8)
        if pages:
            return self.talk.words("From the web", "\n".join(f"• {p.get('title') or p['url']}"[:110] for p in pages[:4]), [(f"Open {p['url'].split('//')[-1].split('/')[0].removeprefix('www.')}"[:34], lambda m, p=p: self.talk.open({"kind": "link", "name": p["url"], "url": p["url"]}, m)) for p in pages[:3]], said=said, reply=True, mood="point")
        if not quotes:
            return self.talk.words("From what I know", "I didn't find a sentence for it on your screen, and I didn't look it up. Check it if it matters.", [("Look it up", lambda m: (m.put(), self.skills.looks.look_up(self.skills.mind.talked[1], self.skills.mind.talked[1])))] if self.skills.mind.talked[1] else [], said=said, reply=True, mood="ask")
        want = {i: Want("words", q) for i, q in enumerate(quotes)}
        many = len(quotes) > 1
        m = self.talk.words("From these places" if many else "From this sentence", "" if many else f"“{quotes[0]}”", said=said, reply=True, mood="point")
        if many:
            m.say("From these places", "", [], said=said, reply=True, mood="point", points=[(q, "") for q in quotes], pick=self.picked_point)
        if seen.hwnd:
            self.point_at(m, seen.hwnd, want, many, go=0)
        elif seen.file and self.opens(seen.file):
            m.say(m.title, m.text, [("Mark it in the file", lambda m: self.open_and_mark(seen.file, m, want, many))], said=said, reply=True, mood="point", points=[(q, "") for q in quotes] if many else (), pick=self.picked_point)

    # --- where is … ---------------------------------------------------------------------------------------------------
    def do_spot(self, ask, said: str) -> None:
        """A file or folder, or a button: shown where it is."""
        what, kind = ask.what.strip(" .?!“”\"'"), f"{ask.on} {ask.who}".casefold()
        folder = True if "folder" in kind else False if re.search(r"file|document|pdf", kind) else None
        hwnd, button = self.skills.in_front(), bool(KINDS.search(kind))
        if not what:
            return self.talk.type("", lambda w: self.talk.think(f"where is {w}", w), "What are you looking for?")

        def work(job):
            if hwnd:
                it = windows.about(hwnd, False)
                if windows.private(it["title"], it["exe"]):
                    raise Final("I leave this window alone", "It is a private window or a password program.")
            here = at.folder_in(hwnd) if hwnd else at.desktop_folder()
            if (not hwnd or not here and at.class_of(hwnd) in at.SHELL) and (icons := icons_called(what, folder, hwnd)):
                return "file", {"hits": icons, "here": here, "where": "here", "near": "", "whole": True}
            behind = [one for one in icons_called(what, None, 0) if isinstance(one, dict)][:1] if hwnd else []  # on the desktop, with this window over it
            if not (button and hwnd) and (here or folder is not None or not hwnd):
                got = self.look_for(what, folder, here, job, behind)
                if got["hits"] or folder is not None or not hwnd or not lead.controls(hwnd):
                    return "file", got
            got = self.look_on(what, hwnd, it, job, behind)
            return "file" if "where" in got else "button", got

        def done(m, got):
            sort, got = got
            (self.tell_found if sort == "file" else self.tell_button)(m, what, folder, hwnd, got, said)
        self.jobs.go(f"Looking for {what[:40]}", work, done, said)

    # --- highlight the … ------------------------------------------------------------------------------------------------
    def do_mark(self, ask, said: str) -> None:
        """All the dates, everything about the exam: what you ask for is marked, all of it at once."""
        what, subject = ask.what or said, self.skills.recall.dealt()

        def work(seen, job):
            got = claude.shaped(claude_asks.RULES + ALL_OF, f"MARK THIS: {json.dumps(what, ensure_ascii=False)}\n\n{seen.title}\n\n{seen.text}", "What to mark on a page", job, seconds=150)
            items, had = [], set()
            for one in got.get("items") if isinstance(got.get("items"), list) else []:
                quote = " ".join(str(one.get("quote") or "").split()) if isinstance(one, dict) else ""
                key = flat(quote)[0]
                if key not in had and stands(seen.whole, quote):
                    had.add(key)
                    items.append((claude_asks.words(one.get("name"), 70) or claude_asks.short(quote), claude_asks.words(one.get("say"), 200), quote))
            return claude_asks.words(got.get("title"), 80), items[:12]

        def done(m, seen, got):
            title, items = got
            if not items:
                return m.say("I found nothing like that here", title if title.lower() != what.lower() else "", said=said, reply=True, mood="fail", life=9, seconds=2)
            self.skills.recall.had(subject, said or what, in_points(title or f"{len(items)} found", items), seen)
            self.tell_points(m, title or f"{len(items)} found", "", items, seen, [("Save", lambda m: self.skills.handy.save(f"{title} in {seen.title}"[:80], "\n\n".join(f"{a}\n“{q}”" for a, _, q in items), m, seen.place or seen.title))], said, mood="point", seconds=2)
        self.skills.looks.look_at_it(ask, said, "Marking it", work, done, whole=True)

    @staticmethod
    def look_for(what: str, folder: bool | None, here: str, job, behind=()) -> dict:
        """In the open folder, then in all that is below it, then in your own folders. behind: what is called that on the desktop and is no file."""
        near, whole = "", True
        if here:
            hits, whole = search(what, here, folder, stop=lambda: not job.going)
            good = [h for h in hits if h[0] >= SAME]
            top = [h for h in good if h[1] == 0]
            if top or good:
                best = max(h[0] for h in (top or good))
                return {"hits": [h[2] for h in (top or good) if h[0] >= best - .02][:6], "here": here, "where": "here" if top else "below", "near": "", "whole": whole}
            near = next((h[2] for h in hits if h[1] == 0), "")
        if behind:
            return {"hits": behind, "here": here, "where": "desk", "near": "", "whole": True}
        job.tell("In your own folders")
        all_, mine = [], os.path.normcase(here) if here else ""
        for _, root in keep.places():
            hits, every = search(what, root, folder, 3, lambda: not job.going, mine)
            whole = whole and every
            all_ += [h for h in hits if h[0] >= SAME]
        all_.sort(key=lambda h: (-round(h[0], 2), h[1]))
        paths = list(dict.fromkeys(h[2] for h in all_ if h[0] >= all_[0][0] - .02))[:4]
        if not paths and folder is not False and (where := apps.folder_called(what, stop=lambda: not job.going, exact=True)):  # on another drive
            paths = [where]
        return {"hits": paths, "here": here, "where": "away", "near": near, "whole": whole}

    def tell_found(self, m, what: str, folder, hwnd: int, got: dict, said: str) -> None:
        hits, here = [p if isinstance(p, dict) else keep.Store.of_file(p) for p in got["hits"]], got["here"]
        noun = "folder" if folder else "file" if folder is False else "file or folder"
        if not hits:
            near, text = got["near"], "I looked in everything below this folder, and in your own folders." if here else "I looked in all your own folders."
            if not got["whole"]:
                text = "There was too much to look through all of it."
            if near:
                text += f"\nThe nearest name here is “{os.path.basename(near)}”."
            m.say(f"I see no {noun} called “{what[:50]}”", text, [("Other name", lambda m: (m.put(), self.talk.type(what, lambda w: self.talk.think(f"where is the {noun} called {w}" if folder is not None else f"where is {w}", w))))], said=said, reply=True, mood="fail", seconds=2)
            if near:
                self.point_at(m, hwnd, {0: Want("file", os.path.basename(near))}, go=0)
            return
        self.talk.this = first = hits[0]
        many = len(hits) > 1
        go = [("Open it", lambda m: self.talk.open(first, m))]
        if got["where"] == "here":
            want = {i: Want("file", h["name"]) for i, h in enumerate(hits)}
            if many:
                m.say(f"{len(hits)} fit that name", "", [], said=said, reply=True, mood="point", seconds=2, points=[(h["name"], self.size_of(h)) for h in hits], pick=self.picked_point)
            else:
                m.say(f"“{first['name']}” is here", self.size_of(first), go, said=said, reply=True, mood="point", seconds=2, pic=first)
            self.point_at(m, hwnd, want, many, go=0)
            if not many and self.pointing:
                self.pointing.lit, self.pointing.brief = 0, 4.0
            return None
        if got["where"] == "desk":
            return m.say(f"“{first['name']}” is on your desktop", "Your open windows are in front of it.", [("Show the desktop", lambda m: (m.put(), self.talk.think("show me the desktop", ""))), *go], said=said, reply=True, mood="found", seconds=2)
        there = ("Take me there", lambda m: self.take_there(first, m))
        if got["where"] == "below":
            ways = [os.path.relpath(h["path"], here).split(os.sep) for h in hits]
            tops = list(dict.fromkeys(w[0] for w in ways))
            if many:
                m.say(f"{len(hits)} fit that name, further inside", "", [], said=said, reply=True, mood="point", seconds=2, points=[(h["name"], f"{' › '.join(w[:-1])}\n{self.size_of(h)}") for h, w in zip(hits, ways)],
                      pick=lambda i: i is not None and self.point_at(m, hwnd, {0: Want("file", ways[i][0])}, go=0))
            else:
                m.say(f"It is inside “{ways[0][0]}”", f"{' › '.join(ways[0])}\n{self.size_of(first)}", [there, *go], said=said, reply=True, mood="point", seconds=2, pic=first)
            return self.point_at(m, hwnd, {i: Want("file", t) for i, t in enumerate(tops)}, go=0)
        way = " › ".join(first["path"].split(os.sep)[-4:])
        m.say("Not here, but I found it" if here else "I found it", f"{way}\n{self.size_of(first)}" + (f"\nAnd {len(hits) - 1} more with that name." if many else ""), [there, *go], said=said, reply=True, mood="found", seconds=2, pic=first)

    @staticmethod
    def size_of(it: dict) -> str:
        if it["kind"] == "shell":  # Windows keeps no date of it
            return ""
        try:
            when = keep.ago(os.path.getmtime(it["path"]))
            if it.get("folder"):
                n = len([f for f in os.listdir(it["path"]) if f.casefold() != "desktop.ini"])
                return f"A folder with {n} thing{'s' * (n != 1)} in it, changed {when}."
            return f"Changed {when}."
        except OSError:
            return ""

    def take_there(self, it: dict, m) -> None:
        """Its folder opens, and there he shows it."""
        self.him.bag.explorer(it["path"])
        home = os.path.normcase(os.path.dirname(it["path"]))
        self.when_open(lambda hwnd: os.path.normcase(at.folder_in(hwnd)) == home, lambda hwnd: self.point_at(m, hwnd, {0: Want("file", it["name"])}, go=0), m)

    @staticmethod
    def look_on(what: str, hwnd: int, it: dict, job, behind=()) -> dict:
        """A button or a setting: by its name, and only if that gives nothing, Claude picks from the names of what is there. behind: as in look_for."""
        bare = KINDS.sub(" ", what).strip() or what
        for look in (lead.controls, lead.all_controls):
            seen = [c for c in look(hwnd) if not c["over"]]
            scored = [(alike(bare, c["name"]), c) for c in seen if len(c["name"]) < 60]
            best = max((n for n, _ in scored), default=0)
            if best >= SAME:
                break
        if best >= SAME:
            return {"hits": [c for n, c in scored if n >= best - .01][:6], "all": seen, "say": ""}
        if behind:
            return {"hits": behind, "here": "", "where": "desk", "near": "", "whole": True}
        if not seen:
            return {"hits": [], "all": seen, "say": ""}
        job.tell(windows.called(it["exe"]))
        rows = "\n".join(f"{i} {c['role']} {json.dumps(c['name'][:70], ensure_ascii=False)}" for i, c in enumerate(seen[:lead.MOST]))
        got = claude.shaped(claude_asks.RULES + PICK, f"Program: {windows.called(it['exe'])}\nThe user asks for: {json.dumps(what, ensure_ascii=False)}\nCONTROLS:\n{rows}", "Which control is meant", job, effort="low", seconds=45)
        ids = [i for i in got.get("ids") or [] if isinstance(i, int) and 0 <= i < min(len(seen), lead.MOST)] if isinstance(got.get("ids"), list) else []
        return {"hits": [seen[i] for i in dict.fromkeys(ids)][:5], "all": seen, "say": claude_asks.words(got.get("say"), 160)}

    def tell_button(self, m, what: str, _, hwnd: int, got: dict, said: str) -> None:
        hits = got["hits"]
        if not hits:
            return m.say(f"I don't see “{what[:50]}” here", "It may be in a menu, or on another page of this program.", [("Show me the way", lambda m: (m.put(), self.talk.think(f"show me how to find {what}", said)))], said=said, reply=True, mood="fail", seconds=2)
        def same(c):
            before = got["all"][:next(i for i, o in enumerate(got["all"]) if o is c)]
            return sum((o["name"], o["role"]) == (c["name"], c["role"]) for o in before)
        want = {i: Want("button", c["name"], c["role"], same(c)) for i, c in enumerate(hits)}
        many = len(hits) > 1
        if many:
            m.say(f"{len(hits)} fit that", got["say"], [], said=said, reply=True, mood="point", seconds=2, points=[(f"{c['name']}, {c['role']}", "") for c in hits], pick=self.picked_point)
        else:
            m.say(f"“{hits[0]['name']}” is here", got["say"] or f"A {hits[0]['role']}." + (" It can't be used just now." if hits[0]["off"] else ""), [("What does it do?", lambda m: (m.put(), self.skills.looks.ask_here(f"What does the {hits[0]['role']} “{hits[0]['name']}” do in this program?", said)))], said=said, reply=True, mood="point", seconds=2)
        self.point_at(m, hwnd, want, many, go=0)
        if not many and self.pointing:
            self.pointing.lit, self.pointing.brief = 0, 4.0
