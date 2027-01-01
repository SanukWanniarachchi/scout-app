"""What Kettle can feel: something under his feet to stand on, and what is behind him (a button, a text box, a row of a list, words).

It asks Windows for outlines and kinds only (the same service screen readers use). It never asks for a name, a text or a
value, keeps nothing on disk and sends nothing. It runs on its own thread, because a busy program can take a while to answer,
and it is not even loaded until the first time you put him down somewhere.
"""

from __future__ import annotations

import math
import queue
import threading
import time

from PyQt6.QtCore import QThread, pyqtSignal

# button, tick box, drop-down, text box, link, picture, list item, menu item, progress bar, option, slider, number box, tab, tree item, data item, split button, column title
SOLID = {0, 2, 3, 4, 5, 6, 7, 11, 12, 13, 15, 16, 19, 24, 29, 31, 35}
LOOSE = {17, 18, 21, 34, 36}  # bars and tables. Words are nothing to stand on, nor is a "group": in a page that is an invisible box round a paragraph
PLAIN = {6}  # a picture is often only a part of a button: then the button wins
# what he feels behind him. "click": he must not cover it. "link": the same, unless it is part of a text. "row", "words": he may, until you scroll
CLICK, ROW, WORDS = {0, 2, 3, 4, 5, 11, 13, 15, 16, 19, 31, 35}, {7, 24, 29}, {20, 30}


def sort_of(kinds: list, high: float, tall: float) -> str:
    """kinds: the thing itself, then what it sits in. A file in a list says it is a text box, but it is a row."""
    if any(k in ROW for k in kinds):
        return "row"
    if kinds[0] in CLICK or any(k in CLICK - {4} for k in kinds[1:3]):
        return ("link" if 5 in kinds[:3] else "click") if high <= tall else "words" if kinds[0] == 4 else "row"
    return "words" if kinds[0] in WORDS else ""


class Finder(QThread):
    found = pyqtSignal(int, object)  # the question's number, and (left, top, right, bottom) in screen dots or None
    moved = pyqtSignal(int, object)
    sensed = pyqtSignal(int, object)  # the question's number, and a list of (sort, outline)
    scrolled = pyqtSignal(bool)  # the text near him has moved; False: that text is gone, look again
    typing = pyqtSignal(object, bool)  # the outline of the box you type in, and whether it can be typed in

    def __init__(self) -> None:
        super().__init__()
        self.jobs, self.kept, self.watched, self.alive, self.lock = queue.SimpleQueue(), {}, 0, True, threading.Lock()

    def find(self, number: int, x: int, y: int, reach: dict, like=None) -> None:
        """What can he stand on here? The answer comes as `found`."""
        self.jobs.put((number, x, y, reach, like))
        if not self.isRunning():
            self.start()

    def sense(self, number: int, area: tuple, step: int, tall: int) -> None:
        """What is in this part of the screen? The answer comes as `sensed`."""
        self.jobs.put(("sense", number, area, step, tall))
        if not self.isRunning():
            self.start()

    def where_typing(self) -> None:
        self.jobs.put(("typing",))
        if not self.isRunning():
            self.start()

    def warm(self, x: int, y: int) -> None:
        """He is being carried over this point: let the program there get its answer ready."""
        self.jobs.put((0, x, y))
        if not self.isRunning():
            self.start()

    def watch(self, number: int) -> None:
        """Keep telling where that thing is. 0: stop."""
        if number != self.watched:
            self.watched = number
            self.jobs.put(None)

    def end(self) -> None:
        self.alive = False
        self.jobs.put(None)
        if self.isRunning():
            self.wait(1500)

    def run(self) -> None:
        import windows
        windows.load()
        wait = .3
        while self.alive:  # the service of Windows that he asks can fail at any moment, also while it begins: then he begins afresh, and never stops looking for good
            self.job, began = None, time.monotonic()
            try:
                self.begin()
                self.answer()
            except Exception as e:
                print("Feeling what is there went wrong, he begins afresh:", repr(e)[:200], flush=True)
                self.unanswered(self.job)
                while not self.jobs.empty():
                    self.unanswered(self.jobs.get())
                wait = .3 if time.monotonic() - began > 30 else min(wait * 2, 10)
                until = time.monotonic() + wait
                while self.alive and time.monotonic() < until:
                    time.sleep(.05)

    def unanswered(self, job) -> None:
        """Whoever asked hears that there is nothing, in place of waiting for ever."""
        if not job or not job[0]:
            return
        if job[0] == "sense":
            self.sensed.emit(job[1], [])
        elif job[0] == "typing":
            self.typing.emit(None, False)
        else:
            self.found.emit(job[0], None)

    def begin(self) -> None:
        import comtypes
        import comtypes.client
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as ui
        self.ui, self.auto = ui, comtypes.client.CreateObject("{e22ad333-b25f-460c-83d0-0581107395c9}", interface=ui.IUIAutomation)
        try:  # a program that is stuck must not hold him up: without this one question can take 10 seconds
            limits = self.auto.QueryInterface(ui.IUIAutomation2)
            limits.ConnectionTimeout, limits.TransactionTimeout = 400, 800
        except (comtypes.COMError, AttributeError):  # an old Windows
            pass
        self.up, self.errors = self.auto.ControlViewWalker, (comtypes.COMError, OSError, ValueError)

    def answer(self) -> None:
        last, still, missed = None, 0.0, 0
        while self.alive:
            try:  # looks often while the thing is moving, seldom while it rests
                wait = (.02 if time.monotonic() - still < .6 else .15) if self.watched else None
                job = self.jobs.get(timeout=min(wait or 9, self.follow) if self.follow and self.words else wait)
            except queue.Empty:
                job = None
            self.job = job
            if job and job[0] == "sense":
                self.sensed.emit(job[1], self.look_round(*job[2:]))
            elif job and job[0] == "typing":
                self.typing.emit(*self.box_in_use())
            elif job and not job[0]:
                self.wake(*job[1:])
            elif job:
                self.found.emit(job[0], self.search(*job))
            self.job = None
            if self.follow and self.words and self.alive and time.monotonic() - self.followed > self.follow * .9:
                self.followed = time.monotonic()
                self.has_it_moved()
            number = self.watched
            if number and self.alive:
                box = self.box(self.kept.get(number))
                missed = 0 if box else missed + 1
                if missed in (1, 2):  # a page that is redrawing itself: look again before believing it
                    still = time.monotonic() - .5
                    continue
                if (number, box) != last:
                    last, still = (number, box), time.monotonic()
                    self.moved.emit(number, box)

    def box(self, thing):
        try:
            if not thing or thing.CurrentIsOffscreen:
                return None
            r = thing.CurrentBoundingRectangle
            return (r.left, r.top, r.right, r.bottom) if r.right > r.left and r.bottom > r.top else None
        except self.errors:
            return None

    def search(self, number: int, x: int, y: int, reach: dict, like=None):
        """The best thing to stand on for feet at (x, y). reach, in screen dots: near (how far below or above the feet its top may be),
        tall (put down anywhere inside a thing up to this height, he climbs on top of it), side (how far beside the feet),
        wide (the least width) and top (the highest place he fits). like: only a thing of this width and height, right here."""
        near, tall, side, wide = reach["near"], reach["tall"], reach["side"], reach["wide"]
        for again in range(1 if like else 3):  # browsers only prepare their answer once somebody asks
            best = None
            for across in (0, -side, side):
                for down in (2, near // 3, near * 2 // 3):
                    try:
                        thing, hops = self.auto.ElementFromPoint(self.ui.tagPOINT(x + across, y + down)), 0
                        while thing and hops < 6:
                            kind, r = thing.CurrentControlType - 50000, thing.CurrentBoundingRectangle
                            high, off, beside = r.bottom - r.top, y - r.top, max(r.left - x, x - r.right, 0)
                            within = off > 0 and high <= tall and y <= r.bottom  # his feet are on its face
                            if kind in ROW and not thing.CurrentIsKeyboardFocusable:  # a line in a list of sentences, not a file or an entry you can pick
                                fits = False
                            elif kind in SOLID and high <= tall:
                                fits = within or -near * .65 <= off <= near * .65
                            else:  # a big panel, or a group you can't see: only when he is put right on its edge, else open space would be sticky
                                fits = (kind in SOLID or kind in LOOSE) and abs(off) <= near * .3
                            if fits and like:
                                fits = abs(off) <= 8 and abs(r.right - r.left - like[0]) <= 4 and abs(high - like[1]) <= 4
                            if fits and beside <= side and r.right - r.left >= wide and high >= 8 and r.top >= reach["top"]:
                                score = abs(off) * (.5 if within else 1) + beside + (6 if kind in PLAIN else 0) + (near * .4 if kind in LOOSE else 0) + hops
                                if best is None or score < best[0]:
                                    best = score, thing, (r.left, r.top, r.right, r.bottom)
                            thing, hops = self.up.GetParentElement(thing), hops + 1
                    except self.errors:
                        continue
                if best and best[0] < near * .5:
                    break
            if best:
                while len(self.kept) > 40:
                    self.kept.pop(next(iter(self.kept)))
                self.kept[number] = best[1]
                return best[2]
            if again < 2 and not like and self.jobs.empty() and self.alive:
                time.sleep(.3)
        return None

    def look_round(self, area: tuple, step: int, tall: int) -> list:
        """Every button, box, row and piece of text in this area, found by feeling points a step apart. Never longer than .7 s."""
        left, top, right, bottom = area
        across, down = max(1, round((right - left) / step)), max(1, round((bottom - top) / step))
        seen, end, words = {}, time.monotonic() + .7, []
        points = [(round(left + (i + .5) * (right - left) / across), round(top + (j + .5) * (bottom - top) / down)) for j in range(down) for i in range(across)]
        points.sort(key=lambda q: math.hypot(q[0] - (left + right) / 2, q[1] - (top + bottom) / 2))  # nearest first, in case there is no time for all
        for x, y in points:
            if any(b[0] <= x < b[2] and b[1] <= y < b[3] for b, sort in seen.items() if sort == "click"):
                continue
            if time.monotonic() > end or not self.alive:
                break
            try:
                thing = self.auto.ElementFromPoint(self.ui.tagPOINT(x, y))
                r = thing.CurrentBoundingRectangle
                kinds, b, up = [thing.CurrentControlType - 50000], (r.left, r.top, r.right, r.bottom), thing
                if b in seen or b[2] <= b[0] or b[3] <= b[1]:
                    continue
                while len(kinds) < 4 and kinds[-1] not in CLICK - {4} and (up := self.up.GetParentElement(up)):
                    kinds.append(up.CurrentControlType - 50000)
                    if kinds[-1] in CLICK - {4} and len(kinds) < 4:  # a picture or a word on a button: the button counts
                        r = up.CurrentBoundingRectangle
                        b = r.left, r.top, r.right, r.bottom
                seen[b] = sort_of(kinds, b[3] - b[1], tall)
                if kinds[0] == 30 and thing.CurrentFrameworkId in ("Chrome", "Gecko"):  # the empty part of a web page: its words tell about themselves
                    seen[b] = ""
                elif kinds[0] in (25, 26, 33) or kinds[0] in ROW and not thing.CurrentIsKeyboardFocusable:  # an empty stretch beside the words of a list
                    seen[b] = ""
                if kinds[0] == 20 and len(words) < 4:
                    words.append((thing, b))
            except self.errors:
                continue
        if across * down > 1:
            self.words = words
        return [(sort, b) for b, sort in seen.items() if sort]

    words, follow, followed = [], 0.0, 0.0  # the pieces of text nearest to him, and how often to look whether they move (seconds, 0: never)

    def has_it_moved(self) -> None:
        now, moved, words = [], False, self.words
        for thing, was in words:
            b = self.box(thing)
            if b:
                now.append((thing, b))
                moved = moved or abs(b[1] - was[1]) + abs(b[0] - was[0]) > 7 and abs((b[2] - b[0]) - (was[2] - was[0])) < 3
        if words is self.words:
            self.words = now
            if moved or not now:
                self.scrolled.emit(moved)

    def box_in_use(self) -> tuple:
        """Where you are typing: the outline only, never a letter."""
        try:
            thing = self.auto.GetFocusedElement()
            kind, r = thing.CurrentControlType - 50000, thing.CurrentBoundingRectangle
            free = kind == 4 or kind == 30 and not thing.GetCurrentPropertyValue(30046)  # a web page is a document you can only read
            return (r.left, r.top, r.right, r.bottom) if free else None, bool(free)
        except self.errors:
            return None, False

    def wake(self, x: int, y: int) -> None:
        try:
            self.auto.ElementFromPoint(self.ui.tagPOINT(x, y))
        except self.errors:
            pass
