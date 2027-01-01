"""Where the things he points at are in a window, from now until he is told to stop: sentences of a page, files and folders in File Explorer, buttons.

Windows says where they are only while the page stands still; in between eyes.py follows the page in its own pictures. A sentence that
isn't there yet, because the page is still being built, is looked for again."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import at
import page
import windows
from eyes import Eyes, Now, corner_of

AGAIN, GIVE_UP = 1.2, 14.0  # seconds between two looks for what isn't there yet, and after which it is not there


@dataclass(frozen=True)
class Want:
    """One thing to point at. words: that sentence. file: the name of a file or folder in a File Explorer window. button: its name and its kind, and how many of the same come before it.
    place: a part of a picture. at: the number of a thing that goes along with it, where the part is seen from its corner, and how large that thing was; without a number seen from the window."""
    kind: str
    name: str
    role: str = ""
    nth: int = 0
    at: tuple = ()


def desktop() -> int:
    return windows.user32.FindWindowW("Progman", None) or 0


class Follow(threading.Thread):
    def __init__(self, hwnd: int, want: dict) -> None:
        super().__init__(name="Kettle follows", daemon=True)
        self.hwnd, self.host, self.want = hwnd, hwnd or desktop(), dict(want)
        self.marks_at = lambda view, rows: None  # how the marks look, for the graphics card: see Marks.for_card()
        self.drawn = lambda: None  # called, in a thread of its own, when a page that moves has a new picture
        self.found: dict = {}  # key: is it there? Nothing at all while he still looks
        self.eyes, self.over, self.news, self.to = None, threading.Event(), threading.Event(), None
        self.places: dict = {}
        self.before: dict = {}  # how far from the start of its line a sentence begins
        self.over_by: dict = {}  # how much too wide its last line is told
        self.told_area, self.told_at = None, 0.0
        self.whole: set = set()  # of these only the paragraph has a place
        self.again = 0.0  # when he last looked for a file that is out of sight
        self.told_once: set = set()  # places that only his eyes can follow
        self.frames: list = []  # what a PDF in a browser lies in, see page.frames_of()
        self.main = self.text = self.inner = None  # inner: the part of the page that scrolls, when that is not all of it

    # --- asked by the one who draws -----------------------------------------------------------------------
    @property
    def now(self) -> Now:
        return self.eyes.now if self.eyes else Now(moving=True)

    @property
    def slides(self) -> bool:
        """The page itself moves. now.moving is more than that: also that he can't see yet, or no longer, where the lines are."""
        return bool(self.eyes) and not self.eyes.still

    @property
    def settled(self) -> bool:
        """He knows of each of them whether it is there."""
        return len(self.found) == len(self.want)

    def go_to(self, key) -> None:
        """Scroll there."""
        self.to = key
        self.news.set()

    def stop(self) -> None:
        self.over.set()
        self.news.set()

    # --- the thread ---------------------------------------------------------------------------------------
    def run(self) -> None:
        errors = (page.ui_error(), OSError, ValueError, AttributeError)
        try:
            windows.uia()
            begun, looked = time.monotonic(), -9.0
            while not self.over.is_set() and windows.user32.IsWindow(self.host):
                now = time.monotonic()
                try:
                    if len(self.places) < len(self.want) and now - looked > AGAIN and now - begun < GIVE_UP or not self.main and now - looked > .3:
                        looked = now
                        self.look()
                        if now - begun > GIVE_UP / 2 or now - begun > 2 and all(w.kind != "words" for w in self.want.values()):
                            self.found = {k: k in self.places or self.found.get(k, False) for k in self.want}
                    if self.main:
                        self.tell()
                    if self.to is not None:
                        key, self.to = self.to, None
                        self.scroll(key)
                except errors as e:  # another page came into the window, or it is being built
                    print("Following it:", repr(e)[:160], flush=True)
                    begun = now if self.settled else begun  # one that keeps failing has to come to an end
                    self.forget()
                    self.over.wait(.3)
                if now - begun > GIVE_UP and not self.settled:
                    self.found = {k: k in self.places or self.found.get(k, False) for k in self.want}
                still = self.eyes and self.eyes.still
                self.news.wait(.03 if not still else .06 if now - begun < 3 else .12)
                self.news.clear()
        finally:
            if self.eyes:
                self.eyes.stop()
                self.eyes.join(1.5)
            self.main = self.places = self.text = self.inner = None
            self.frames = []
            windows.let_go()

    def forget(self) -> None:
        """Look all of it up again."""
        self.main, self.text, self.inner, self.places, self.whole, self.frames = None, None, None, {}, set(), []

    def look(self) -> None:
        """Find what isn't found yet."""
        kinds = {w.kind for w in self.want.values()}
        if "place" in kinds:
            self.look_places(kinds)
            if "words" not in kinds:
                return
        if "words" in kinds:
            got = page.main_part(self.host)
            if not got or not got[1]:
                return
            self.main, pattern = got[0], got[1]
            self.frames = page.frames_of(got[0]) if got[3] else []
            text = pattern.DocumentRange.GetText(page.LONGEST)
            if text != self.text:
                self.text = text
                for key, w in self.want.items():
                    if key not in self.places and (hit := page.place_of(pattern, text, w.name)):
                        self.places[key] = hit
                        self.found = {**self.found, key: True}
                if not got[3] and self.places:  # in many programs the side bar stays and only the middle moves
                    try:
                        inner = [page.scroller_of(hit, self.main) for hit in self.places.values()]
                        auto, _ = windows.uia()
                        self.inner = inner[0] if inner[0] and all(one and auto.CompareElements(one, inner[0]) for one in inner) else None
                    except (page.ui_error(), AttributeError, ValueError):  # then the whole page counts
                        self.inner = None
                if got[3] and len(text) > 20:
                    some = page.pieces(self.main)
                    if not page.tells_places(pattern, some, self.area(), text):  # only the paragraphs have a place
                        for key, w in self.want.items():
                            if one := next((e for e, name in some if page.stands(name, w.name)), None):
                                self.places[key] = one
                                self.whole.add(key)
                                self.found = {**self.found, key: True}
            return
        auto, _ = windows.uia()
        if "file" in kinds:
            self.main = at.items_view(self.host)
            if self.main:
                there = at.items_in(self.main)
                for key, w in self.want.items():
                    if key not in self.places and (one := at.item_called(there, w.name)):
                        self.places[key] = one
                    if not self.found.get(key):  # out of sight further down is there too
                        self.found = {**self.found, key: key in self.places or at.is_in(self.hwnd, w.name)}
            return
        import lead
        self.main = auto.ElementFromHandle(self.host)
        there = lead.elements(self.host)
        for key, w in self.want.items():
            same = [one for one, name, role in there if w.name == name and w.role in ("", role)] if key not in self.places else []
            if len(same) > w.nth:
                self.places[key] = same[w.nth]
                self.found = {**self.found, key: True}

    def look_places(self, kinds: set) -> None:
        """Parts of a picture: the thing that goes along with them is found back by its number."""
        auto, _ = windows.uia()
        if not self.main:
            got = page.main_part(self.host)
            if not got and "words" in kinds:
                return
            self.main = got[0] if got else auto.ElementFromHandle(self.host)
        things: dict = {}
        for key, w in self.want.items():
            if w.kind != "place" or key in self.places:
                continue
            number = w.at[0]
            if number and number not in things:
                import array
                things[number] = self.main.FindFirst(4, auto.CreatePropertyCondition(30000, array.array("i", number)))
            if not number or things[number]:
                self.places[key] = things[number] if number else "still"
                self.found = {**self.found, key: True}

    def part(self, key) -> list:
        """Where a part of a picture is now."""
        one, (_, (a, b, c, d), (wide, _)) = self.places[key], self.want[key].at
        x, y, w, h = self.area()
        if one == "still":  # Windows knows nothing there: as long as his eyes could follow it, it is where they say
            if self.eyes and key in self.told_once:
                return [] if self.eyes.sight.lost else self.eyes.now.spots.get(key, [])
            left, top = corner_of(self.host)[:2]
            self.told_once.add(key)
        else:
            r = one.CurrentBoundingRectangle
            left, top = r.left, r.top
            if r.right - r.left < 4 or r.bottom - r.top < 4:
                return []
            if abs(r.right - r.left - wide) > 1.5:  # the page is shown larger or smaller now
                k = (r.right - r.left) / wide
                a, b, c, d = a * k, b * k, c * k, d * k
        a, b, c, d = a + left, b + top, c + left, d + top
        a, b, e, f = max(a, x), max(b, y), min(c, x + w), min(d, y + h)
        return [(a, b, e - a, f - b)] if e - a > 5 and f - b > min(12, .5 * (d - b)) else []

    def area(self) -> tuple:
        """The part of the window that scrolls: x, y, width, height."""
        w, boxes = corner_of(self.host), []
        for one in (self.inner or self.main, *self.frames):
            r = one.CurrentBoundingRectangle
            boxes.append((r.left, r.top, r.right, r.bottom))
        left, top, right, bottom = page.within([boxes[0], (w[0], w[1], w[0] + w[2], w[1] + w[3]), *boxes[1:]])
        return left, top, max(1, right - left), max(1, bottom - top)

    def rows(self, key) -> list:
        one = self.places[key]
        if self.want[key].kind == "place":
            return self.part(key)
        if key in self.whole:
            r, (_, top, _, high) = one.CurrentBoundingRectangle, self.area()
            return [(r.left - 4, r.top, r.right - r.left + 8, r.bottom - r.top)] if r.bottom > top + 12 and r.top < top + high - 12 else []
        if self.want[key].kind == "words":
            rows = page.lines_of(one)
            if rows:
                how = rows[0][0], rows[-1][2], len(rows)
                if self.over_by.get(key, (0, 0))[1] != how:  # the page got another width
                    self.over_by[key] = page.past_it(one), how
                x, y, w, h = rows[-1]
                rows[-1] = x, y, w - self.over_by[key][0], h
            return rows
        try:
            r = one.CurrentBoundingRectangle
            if one.CurrentIsOffscreen or r.right - r.left < 4 or r.bottom - r.top < 4:
                return []
            return [(r.left, r.top, r.right - r.left, r.bottom - r.top)]
        except page.ui_error():  # File Explorer throws away what scrolls out of sight, and makes it anew
            self.places.pop(key, None)
            return []

    def tell(self) -> None:
        asked, area = time.monotonic(), self.area()
        if min(area[2:]) < 40:  # it is only just being made: another look at what is there
            return self.forget()
        if self.eyes and area != self.told_area and not self.eyes.still and asked - self.told_at > 1.5:  # the page has another place now, and they still watch the old one
            self.eyes.stop()
            self.eyes = None
        if not self.eyes:
            self.eyes = Eyes(self.host, corner_of(self.host), area, self.drawn, lambda view, rows: self.marks_at(view, rows))
            self.eyes.start()
            self.told_area, self.told_at = area, asked
        if not self.eyes.still:  # on the move Windows says nothing that is true
            return
        self.told_area, self.told_at = area, asked
        told = {key: self.rows(key) for key in list(self.places)}
        self.eyes.tell(asked, corner_of(self.host), area, told)
        self.eyes.heard(.3)
        for key, rows in told.items():
            if rows and self.want[key].kind == "words" and key not in self.whole and self.before.get(key, (0, 0))[1] != (rows[0][0], len(rows)):  # the page got another width
                self.before[key] = page.before_it(self.places[key]), (rows[0][0], len(rows))
        if asked - self.again > .4 and any(w.kind == "file" and k not in self.places and self.found.get(k) for k, w in self.want.items()):
            self.again = asked
            self.look()

    def scroll(self, key) -> None:
        if self.want[key].kind == "file":
            at.bring_item(self.hwnd, self.want[key].name)
            time.sleep(.15)
            return self.look()
        one = self.places.get(key)
        if one is None or one == "still":
            return
        ways = page.bring_into_view(one) if self.want[key].kind == "words" and key not in self.whole else [lambda: one.GetCurrentPattern(10017).QueryInterface(windows.uia()[1].IUIAutomationScrollItemPattern).ScrollIntoView()]
        _, y, _, h = self.area()

        def in_sight() -> bool:  # not half behind the edge
            return any(y + 6 <= r[1] and r[1] + r[3] <= y + h - 20 for r in self.rows(key))
        for way in ways:
            if in_sight():
                return
            try:
                way()
            except (page.ui_error(), AttributeError, ValueError):
                continue
            for _ in range(8):  # some pages glide there
                if self.over.wait(.1) or in_sight():
                    return
