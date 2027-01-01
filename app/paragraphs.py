"""The paragraphs of a page that you see now: their words, their lines, and how they look. For a translation that comes in their own place.

Asking a browser for all that can be seen takes seconds on a long page. So he asks at a few points where the picture has writing, and
goes on from there paragraph by paragraph. follow.py does the same for single sentences; from it comes all that has to do with moving."""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from dataclasses import dataclass, field, replace

import numpy as np

import page
import windows
from eyes import Eyes, corner_of
from follow import Follow
from sight import Sight

PARAGRAPH, LETTER = 4, 0
FONT, SIZE, WEIGHT, INK, PAPER = 40005, 40006, 40007, 40008, 40001
MOST, PROBES = 90, 16  # paragraphs in one view, and points at which he asks
AGAIN_S, SELDOM_S, REST_S = 2.0, 8.0, .25  # how often a page that rests but changes is read anew, how often when only something without words moves there, and how often its places are asked
BULLET = re.compile(r"^(?:[•◦▪‣∙●○■□·]|\(?\d{1,3}[.)])\s+")
END = re.compile(r"[.!?…][\"'”’)\]]*(?=\s+[\"'“‘(\[]?[^\W_a-z])|[。！？][」』”’）]*")
SHORT = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|etc|e\.g|i\.e|cf|al|No|Fig|Eq|Vol|pp?|approx|bijv|bv|enz|z\.B|usw|ca)|\b[A-Z])\.$")


def sentences(text: str) -> list[str]:
    """A paragraph in its sentences. "Dr. Smith" is no end of one."""
    out, cuts = [], [0, *(m.end() for m in END.finditer(text)), len(text)]
    for part in filter(None, (text[a:b].strip() for a, b in zip(cuts, cuts[1:]))):
        if out and SHORT.search(out[-1]):
            out[-1] += f" {part}"
        else:
            out.append(part)
    return out


def tidy(text: str) -> str:
    return " ".join(text.replace("\ufffc", " ").replace("\u00ad", "").split())


@dataclass
class Block:
    """One paragraph, heading, cell or button. All places are real dots of the desktop, from when it was last seen standing still."""
    key: int
    words: str
    lines: list  # each line: x, y, width, height. Also those out of sight, as well as he can tell
    seen: list  # which of them are really in view
    how: dict = field(default_factory=dict)  # size, bold, ink, paper, font, align
    form: int = 0  # another number when its lines lie differently
    partly: bool = False  # words out of the middle of a paragraph: its first and last line are not all his
    marked: bool = False  # you selected it: the colour behind it is not the page's

    @property
    def box(self) -> tuple:
        return min(r[0] for r in self.lines), min(r[1] for r in self.lines), max(r[0] + r[2] for r in self.lines), max(r[1] + r[3] for r in self.lines)

    def moved(self, by: float) -> list:
        return [(x, y + by, w, h) for x, y, w, h in self.lines]


def merged(rects: list) -> list:
    """Windows tells a line in parts, one for each link in it. Back: for each line its parts, from left to right."""
    out = []
    for r in rects:
        last = out[-1][-1] if out else None
        if last and min(r[1] + r[3], last[1] + last[3]) - max(r[1], last[1]) > .5 * min(r[3], last[3]) and r[0] >= last[0] - 2:
            out[-1].append(r)
        else:
            out.append([r])
    return out


def whole_line(parts: list) -> tuple:
    a, b = min(p[0] for p in parts), min(p[1] for p in parts)
    return a, b, max(p[0] + p[2] for p in parts) - a, max(p[1] + p[3] for p in parts) - b


def loose(lines: list, words: str) -> list:
    """A PDF tells how high its letters are, not its lines. The same as other programs tell it: with the air over and under them."""
    size = letters(lines, words)
    return [(x, y - .24 * size, w, 1.26 * size) for x, y, w, h in lines]


def letters(lines: list, words: str) -> float:
    """How large the letters are when only their own height is known."""
    return max(r[3] for r in lines) / (1.0 if re.search(r"[gjpqy,;()]", words) else .77)


def gaps(parts: list) -> bool:
    """Two buttons beside each other, or the cells of a table: one line for Windows, but no sentence."""
    return any(b[0] - a[0] - a[2] > 1.1 * max(a[3], b[3]) for a, b in zip(parts, parts[1:]))


def colour(value) -> tuple | None:
    return (value & 255, value >> 8 & 255, value >> 16 & 255) if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 24 else None


def leaves(one) -> list:
    """(the element, its words) of everything in a PDF that has words and nothing inside it: paragraphs, headings, cells, lines of a list."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    ask.AddProperty(page.NAME)
    ask.TreeScope = 5
    out, todo = [], [one.BuildUpdatedCache(ask)]
    while todo:
        at = todo.pop()
        inside = at.GetCachedChildren()
        if inside and inside.Length:
            todo += [inside.GetElement(i) for i in range(inside.Length)][::-1]
        elif (at.CachedName or "").strip():
            out.append((at, str(at.CachedName)))
    return out


class Steady(Sight):
    """Sight for whole paragraphs: it knows what stays fixed to the window while the page goes by under it."""

    def __init__(self) -> None:
        super().__init__()
        self.shot, self.number, self.bars = None, 0, (0, 0, 0, 0)  # bars: how much of the page, from its left, top, right and bottom, does not move along
        self._kept: dict = {}  # how far the page had moved when a line was last told
        self._fixed: frozenset = frozenset()  # what stays in its place while the page moves
        self._memo = None
        self._bars_at = 0.0

    def see(self, now: float, shot, view) -> None:
        before, way, field = self._shade, self._way, self._field
        super().see(now, shot, view)
        self.shot, self.number = shot, self.number + 1
        if self._way != way and field == self._field and before is not None and before.shape == self._shade.shape and now - self._bars_at > .1:
            self._bars_at = now
            self.bars = self._stays(before, self._way - way)

    def _stays(self, before: np.ndarray, way: int) -> tuple:
        """The bars at the edges that are the same as before, though the page has moved."""
        x0, y0, x1, y1 = self._field
        if abs(way) < 2 or abs(way) > (y1 - y0) // 2:
            return self.bars
        was, now = before[y0:y1, x0:x1], self._shade[y0:y1, x0:x1]
        a, b = max(0, way), min(y1 - y0, y1 - y0 + way)
        gone = np.zeros(now.shape, bool)
        gone[a:b] = now[a:b] != was[a - way:b - way]  # not what the moving page would show there
        same = (now == was)
        out = []
        for hold, same_ in ((gone & same, same), ((gone & same).T, same.T)):
            much, all_ = hold.sum(1), same_.mean(1)
            deep = len(much)
            for turn in (1, -1):
                m, s = much[::turn], all_[::turn]
                n = last = 0
                while n < deep * .4 and s[n] > .985:
                    if m[n] > 3:
                        last = n + 1
                    n += 1
                out.append(n if last and n < deep * .4 else 0)
        top, low, left, right = out
        return left, top, right, low

    def _keep(self, key, rows) -> None:
        super()._keep(key, rows)
        self._kept[key], self._memo = self._way, None
        self._fixed = self._fixed - {key}

    def _lose(self, now: float) -> None:
        super()._lose(now)
        self._kept, self._fixed, self._memo = {}, frozenset(), None

    def _looks_right(self, key) -> bool:
        one = self._prints.get(key)
        if super()._looks_right(key) or one is None:
            return True
        return self._shape(key, one.dy + self._way)

    def _shape(self, key, top: int) -> bool:
        """The same letters there, whatever colour lies under them: words that you select are still the same words."""
        one, field = self._prints[key], self._field
        high, wide = one.look.shape
        a, b = max(top, field[1]), min(top + high, field[3])
        if b - a < 4:
            return True
        here, want = self._shade[a:b, one.dx:one.dx + wide], one.look[a - top:b - top]
        if here.shape != want.shape:
            return False
        ink = [np.abs(v.astype(np.int16) - int(np.bincount(v.ravel(), minlength=256).argmax())) > 48 for v in (here, want)]
        both, any_ = (ink[0] & ink[1]).sum(), (ink[0] | ink[1]).sum()
        return any_ < 8 or both > .6 * any_

    def rows(self, corner=None):
        left, top = corner or self._corner
        if self._memo and self._memo[0] == (self.number, self._way, left, top):
            return self._memo[1]
        out = {}
        for key, rows in self._known.items():
            way, right = self._way, self._looks_right(key)
            if way != self._kept.get(key, way) and key in self._prints and (key in self._fixed or not right):
                if self._shape(key, self._prints[key].dy + self._kept[key]):  # it stayed where it was: a bar that is always in sight
                    self._fixed = self._fixed | {key}  # a new one: another thread may be looking at the old
                    way = self._kept[key]
                else:
                    self._fixed = self._fixed - {key}
            out[key] = [(x + left, y + way + top, w, h) for x, y, w, h in rows] if way != self._way or right else []
        self._memo = (self.number, self._way, left, top), out
        return out


class Watch(Eyes):
    def __init__(self, *more) -> None:
        super().__init__(*more)
        self.sight = Steady()

    @staticmethod
    def _in_view(rows, view):
        """A paragraph can be in view though the line he knows it by is not."""
        far = view[3] * 1.2
        return {key: [r for r in lines if view[1] - far < r[1] < view[1] + view[3] + far] for key, lines in rows.items()}


def changed(old, new) -> bool:
    """Is there somewhere enough new for a word? Both are every third dot of the page. Looked at in patches of about a word: one short line is next to nothing of a whole page. Counted is how wide the new is: a blinking cursor is one column, however high."""
    if old.shape != new.shape:
        return True
    high, wide = 12, 20
    other = np.pad(np.abs(new - old) > 14, ((high, high), (wide, wide)))
    for down in (0, high // 2):  # they overlap: a line can lie across the edge of one
        for right in (0, wide // 2):
            some = other[down:, right:]
            rows, columns = some.shape[0] // high, some.shape[1] // wide
            if some[:rows * high, :columns * wide].reshape(rows, high, columns, wide).any(1).sum(2).max() >= 6:
                return True
    return False


class Paragraphs(Follow):
    """Finds them and says where they are, from now until he is told to stop.
    how: "this" is what you selected, and else the whole page as it goes by; "here": what you selected, else the paragraph at that point if there is one, else the page; "part": what you selected, else the paragraph nearest to that point;
    "page": the page, whatever is selected; "point": the paragraph at that point, whatever is selected; "words": only those words, which he has read before."""

    def __init__(self, hwnd: int, how: str = "page", only: list | None = None, point=None, url: str | None = None) -> None:
        super().__init__(hwnd, {})
        self.name = "Kettle reads along"
        self.how, self.only, self.point, self.where = how, only, point, url  # only: the words of each part, when it is not the whole page. where: the page it has to be
        self.elsewhere = False  # another page is in the window now
        self.head = None
        self.blocks: dict = {}  # key: Block
        self.ahead: list = []  # the words of what comes next, below what you see
        self.read = False  # he has seen what is there
        self.trouble = ""  # why there is nothing to translate: private, video, none
        self.url = ""
        self.pdf, self.last_key, self.forms = False, 0, 0
        self.ranges: dict = {}  # key: what Windows knows it by
        self.changed = lambda: None  # called in this thread after he has looked: for whoever makes the pictures
        self.lined = False
        self.later: list = []  # of what you selected: the words that are out of sight still
        self.k = windows.user32.GetDpiForWindow(hwnd) / 96 or 1.0
        self.scrolled = False  # you have gone on since he began
        self.seen_at, self.seen_picture, self.begun_at = -9.0, None, 0.0
        self.pause = AGAIN_S
        self.found_at, self.slid = -9.0, False  # when he last looked for paragraphs, and whether those he knows have moved since

    # --- the thread ---------------------------------------------------------------------------------------
    def run(self) -> None:
        errors = (page.ui_error(), OSError, ValueError, AttributeError, ctypes.ArgumentError)
        try:
            windows.uia()
            begun, rested = time.monotonic(), False
            self.begun_at = begun
            while not self.over.is_set() and windows.user32.IsWindow(self.host):
                now = time.monotonic()
                try:
                    if (head := windows.title(self.host)) != self.head:  # another tab, or another page in this one?
                        self.head = head
                        if not self.same_still():
                            self.forget()
                            begun = now
                        rested = False
                    if self.elsewhere and self.over.wait(.3):
                        break
                    if not self.main:
                        self.begin()
                    if self.trouble:
                        self.read = True
                        break
                    if self.main:
                        self.watch()
                        still = self.eyes.sight.shot is not None and self.eyes.still and (not self.eyes.sight.lost or now - self.seen_at > .5)
                        if not still:
                            rested, self.scrolled, self.pause = False, self.scrolled or self.read, AGAIN_S
                        elif not rested or self.slid:
                            rested = self.find()
                        elif now - self.found_at > self.pause and self.looks_new():
                            had = {b.words for b in self.blocks.values()}
                            rested = self.find()
                            self.pause = AGAIN_S if {b.words for b in self.blocks.values()} != had else min(SELDOM_S, self.pause * 1.6)  # an animation: no new words
                        elif now - self.seen_at > REST_S:
                            self.places_now()
                    elif now - begun > (7 if self.pdf else 3.5) and not self.read and not self.elsewhere:
                        self.trouble = "none"
                except errors as e:  # another page came into the window, or it is being built
                    print("Reading along:", repr(e)[:160], flush=True)
                    self.forget()
                    rested = False
                    self.over.wait(.3)
                self.news.wait(.03 if not rested else .08)
                self.news.clear()
        finally:
            if not self.read:
                self.trouble, self.read = self.trouble or "none", True
            if self.eyes:
                self.eyes.stop()
                self.eyes.join(1.5)
            self.main = self.text = self.inner = self.pattern = None
            self.ranges, self.frames = {}, []
            windows.let_go()

    pattern = None

    def same_still(self) -> bool:
        """Only the title is new, like the number of new messages that a page counts in it: all he knows of the page still holds."""
        if not self.main or not self.url or self.elsewhere:
            return False
        got = page.main_part(self.host)
        return bool(got and got[2] == self.url and windows.uia()[0].CompareElements(got[0], self.main))

    def forget(self) -> None:
        super().forget()
        self.pattern, self.ranges = None, {}

    def begin(self) -> None:
        """Which part of the window is the page?"""
        if windows.private(windows.title(self.host), windows.program(self.host)):
            self.trouble = "private"
            return
        got = page.main_part(self.host)
        if not got or not got[1]:
            return
        if self.where is not None and got[2] and self.where and not windows.same_page(got[2], self.where):
            self.elsewhere = True
            return
        self.main, self.pattern, self.url, self.pdf = got
        self.elsewhere = False
        self.where = self.url
        if self.how in ("this", "here", "part"):  # is anything selected?
            chosen = self.pattern.GetSelection()
            some = "".join(chosen.GetElement(i).GetText(200) for i in range(chosen.Length)) if chosen else ""
            self.how = "chosen" if len(some.strip()) > 1 else "point" if self.how == "part" or self.how == "here" and self.stands_on() else "page"
        if self.how == "page" and page.VIDEO.match(self.url or ""):  # its words are in what is said
            self.trouble = "video"
        self.frames = page.frames_of(got[0]) if got[3] else []
        self.pieces_ = None
        if self.pdf:
            text = self.pattern.DocumentRange.GetText(page.LONGEST)
            if len(page.flat(text)[0]) < 8:  # it is still being built, or it is a scan
                self.main = None
                return
            self.lined = "\r\n" in text  # Chrome: it knows its lines, but takes several paragraphs for one
            if self.lined or not page.tells_places(self.pattern, page.pieces(self.main), self.area(), text):
                self.pieces_ = leaves(self.main)

    def stands_on(self) -> bool:
        """Is there writing at the point where he was put, or right beside it? A browser gives the nearest words, however far away they are."""
        one, (x, y), near = self.pattern.RangeFromPoint(wintypes.POINT(*map(int, self.point))), self.point, 48 * self.k
        one.ExpandToEnclosingUnit(PARAGRAPH)
        return any(a - near <= x <= a + w + near and b - near <= y <= b + h + near for a, b, w, h in page.lines_of(one))

    def watch(self) -> None:
        area, now = self.area(), time.monotonic()
        if min(area[2:]) < 40:
            return self.forget()
        if self.eyes and area != self.told_area and now - self.told_at > .4 and self.eyes.still:
            self.told_area, self.told_at = area, now
        if self.eyes and not self.eyes.is_alive():  # the graphics card was reset
            self.eyes = None
        if not self.eyes:
            self.eyes = Watch(self.host, corner_of(self.host), area, self.drawn, lambda view, rows: self.marks_at(view, rows))
            self.eyes.start()
            self.told_area, self.told_at = area, now
            end = now + 1.5
            while not self.eyes.sight.shot and time.monotonic() < end and not self.over.wait(.02):  # its first picture
                pass

    def looks_new(self) -> bool:
        """Has the picture changed since he last read it, though the page stands still?"""
        now = self.small()
        return self.seen_picture is None or now is None or changed(self.seen_picture, now)

    def small(self):
        shot = self.eyes.sight.shot
        return None if shot is None else shot.pixels[::3, ::3, 1].astype(np.int16)

    # --- where his paragraphs are now ---------------------------------------------------------------------
    def rects(self, one) -> list:
        """Of a range its lines, of a piece of a PDF its box."""
        if isinstance(one, list):  # parts of one paragraph
            out = []
            for e in one:
                r = e.CurrentBoundingRectangle
                out.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
            return [whole_line(out)]
        return page.lines_of(one)

    def places_now(self) -> None:
        """The page stands still: Windows says where each of them is."""
        asked, area = time.monotonic(), self.area()
        fresh, view = {}, (area[1], area[1] + area[3])
        for key, one in list(self.ranges.items()):
            was = self.blocks.get(key)
            if not was:
                continue
            rects = self.rects(one)
            if isinstance(one, list):
                box = rects[0]
                by = box[1] - was.how["top"]
                fresh[key] = replace(was, lines=was.moved(by), how={**was.how, "top": box[1]}) if by else was
                fresh[key].seen = [i for i, r in enumerate(fresh[key].lines) if r[1] >= view[0] and r[1] + r[3] <= view[1]]
                continue
            lines = self.airy([whole_line(p) for p in merged(rects)], was.words) if rects else []
            if not lines:  # out of sight
                fresh[key] = replace(was, seen=[]) if was.seen else was
                continue
            fresh[key] = self.fitted(was, lines, view, one)
        if self.eyes.still and not self.pdf:
            fresh = self.not_under(fresh, area)
        self.slid = self.slid or any(k in self.blocks and self.blocks[k].lines and b.lines and abs(b.lines[-1][1] - self.blocks[k].lines[-1][1]) > 3 for k, b in fresh.items())
        self.scrolled = self.scrolled or self.slid and self.read
        self.blocks = fresh
        self.seen_at = asked
        self.told(asked, area)
        self.changed()

    def not_under(self, blocks: dict, area: tuple) -> dict:
        """Lines that lie under a bar of the page now are not in view, and the bar is as high as they tell."""
        left, top, right, low = self.eyes.sight.bars
        out = dict(blocks)
        for key, b in blocks.items():
            hidden = [i for i in b.seen if self.under(b, b.lines[i], area)]
            if not hidden:
                continue
            out[key] = replace(b, seen=[i for i in b.seen if i not in hidden])
            shot, paper = self.eyes.sight.shot, np.array(b.how["paper"][::-1], np.int16)
            for i in hidden:
                x, y, w, h = b.lines[i]
                column = np.abs(shot.pixels[:, max(0, int(x) - shot.left):int(x + w) - shot.left, :3].astype(np.int16) - paper).max(2).max(1) < 10  # the rows where only the page's paper is seen
                middle, end = int(y + h / 2 - shot.top), shot.pixels.shape[0]
                if y + h / 2 < area[1] + area[3] / 2:
                    edge = next((n for n in range(middle, min(end, middle + 300)) if column[n]), middle) + shot.top - area[1]
                    top = max(top, edge)
                else:
                    edge = next((n for n in range(middle, max(0, middle - 300), -1) if column[n]), middle) + 1 + shot.top
                    low = max(low, area[1] + area[3] - edge)
        self.eyes.sight.bars = left, top, right, low
        return out

    def fixed(self) -> set:
        """The paragraphs that stay where they are while the page moves: what stands in such a bar."""
        sight = self.eyes.sight if self.eyes else None
        if not sight or not self.told_area:
            return set()
        (l, t, r, b), (x, y, w, h) = sight.bars, self.told_area
        return {key for key, _, _ in sight._fixed} | {k for k, one in self.blocks.items() if one.box[3] <= y + t + 1 or one.box[1] >= y + h - b - 1 or one.box[2] <= x + l + 1 or one.box[0] >= x + w - r - 1}

    def told(self, asked: float, area: tuple) -> None:
        """What the eyes keep in sight: up to three lines of each paragraph, and of those only the beginning."""
        raw = {}
        for b in self.blocks.values():
            some = b.seen if len(b.seen) < 4 else [b.seen[0], b.seen[len(b.seen) // 2], b.seen[-1]]
            for i in some:
                x, y, w, h = b.lines[i]
                raw[b.key, b.form, i] = [(x, y, min(w, 200), h)]
        if raw:
            self.eyes.tell(asked, corner_of(self.host), area, raw)
            self.eyes.heard(.25)

    def airy(self, lines: list, words: str) -> list:
        return loose(lines, words) if self.pdf and self.pieces_ is not None else lines

    def fitted(self, was: Block, lines: list, view: tuple, one) -> Block:
        """The same paragraph with the lines he sees of it now. At the edge of the page some of them are missing or cut."""
        for i in range(len(was.lines) - len(lines) + 1):  # is it as it was, only somewhere else?
            by = lines[0][1] + lines[0][3] - was.lines[i][1] - was.lines[i][3]
            if len(lines) == 1:  # one line can be cut at both ends
                by = by if abs(lines[0][3] - was.lines[i][3]) < 2 or lines[0][1] <= view[0] + 2 else lines[0][1] - was.lines[i][1]
            off = [max(abs(a[0] - b[0]), abs(a[2] - b[2]), 0 if n in (0, len(lines) - 1) else abs(a[1] - b[1] - by)) for n, (a, b) in enumerate(zip(lines, was.lines[i:]))]
            if max(off) < 3 and (i == 0 or lines[0][1] <= view[0] + was.lines[0][3]) and (i + len(lines) == len(was.lines) or lines[-1][1] + lines[-1][3] >= view[1] - 1.6 * was.lines[0][3]):
                full = was.moved(by)
                seen = [n for n in range(i, i + len(lines)) if full[n][1] >= view[0] - 1 and full[n][1] + full[n][3] <= view[1] + 1]
                return replace(was, lines=full, seen=seen)
        self.forms += 1
        full, first = self.filled(one, lines, view, len(was.words))
        seen = [n for n in range(first, first + len(lines)) if full[n][1] >= view[0] - 1 and full[n][1] + full[n][3] <= view[1] + 1]
        return replace(was, lines=full, seen=seen, form=self.forms)

    def filled(self, one, lines: list, view: tuple, letters: int) -> tuple:
        """All lines of a paragraph of which some are out of sight: as many as its other words need. Also the number of the first one that is really seen."""
        high = max(r[3] for r in lines)
        lines = list(lines)
        x, y, w, h = lines[0]
        if h < high * .9 and y <= view[0] + 2:
            lines[0] = x, y + h - high, w, high
        x, y, w, h = lines[-1]
        if h < high * .9 and y + h >= view[1] - 2:
            lines[-1] = x, y, w, high
        steps = sorted(b[1] - a[1] for a, b in zip(lines, lines[1:]))
        step = steps[len(steps) // 2] if steps else high * 1.12
        above = below = 0
        top, low = lines[0][1] <= view[0] + step, lines[-1][1] + lines[-1][3] >= view[1] - step
        if (top or low) and self.pattern:
            try:
                begin = self.pattern.RangeFromPoint(wintypes.POINT(int(lines[0][0] + 2), int(max(view[0] + 1, lines[0][1] + lines[0][3] / 2))))
                before, after = one.Clone(), one.Clone()
                before.MoveEndpointByRange(1, begin, 0)
                end = self.pattern.RangeFromPoint(wintypes.POINT(int(lines[-1][0] + lines[-1][2] - 2), int(min(view[1] - 1, lines[-1][1] + lines[-1][3] / 2))))
                after.MoveEndpointByRange(0, end, 1)
                inside = begin.CompareEndpoints(0, one, 0) >= 0 and end.CompareEndpoints(1, one, 1) <= 0  # else something lies over it there
                n, m = len(before.GetText(-1).strip()) if top and inside else 0, len(after.GetText(-1).strip()) if low and inside else 0
                each = max(8, (letters - n - m) / len(lines))
                above, below = -int(-n // each) if n > 2 else 0, -int(-m // each) if m > 2 else 0
            except (page.ui_error(), ValueError, AttributeError):
                pass
        left, right = min(r[0] for r in lines), max(r[0] + r[2] for r in lines)
        a, b = lines[0], lines[-1]
        return [(left, a[1] - step * i, right - left, high) for i in range(min(above, 60), 0, -1)] + lines + [(left, b[1] + step * i, right - left, high) for i in range(1, min(below, 60) + 1)], min(above, 60)

    # --- which there are ----------------------------------------------------------------------------------
    def find(self) -> bool:
        """Everything that can be seen now. Those he knew keep their number."""
        self.places_now()
        if not self.eyes.still:
            return False
        self.slid, self.found_at, self.seen_picture = False, time.monotonic(), self.small()  # the picture of before he looked: what comes meanwhile is new
        area, asked = self.area(), time.monotonic()
        if self.how != "page":
            if not self.ranges or self.later and self.scrolled:
                self.parts_of_it(area)
        elif self.pieces_ is not None and not self.lined:
            self.from_pieces(area)
        else:
            self.walk(area)
        self.sort_out(area)
        if not self.read:
            self.read = bool(self.blocks)
            if not self.read and asked - self.begun_at > 3:
                self.trouble = "none"
        self.told(asked, area)
        self.changed()
        if not self.read and not self.trouble:  # the browser is still building the page: he looks again, else he would wait for ever at a page that stands still
            self.over.wait(.2)
            return False
        return True

    def covers(self, x: float, y: float, more: float = 6) -> bool:
        return any(b.seen and a - more <= x <= c + more and t - more <= y <= d + more for b in self.blocks.values() for a, t, c, d in [b.box])

    def walk(self, area: tuple) -> None:
        left, top, wide, high = area
        shot = self.eyes.sight.shot
        side = 56
        grey = shot.pixels[max(0, int(top - shot.top)):int(top + high - shot.top), max(0, int(left - shot.left)):int(left + wide - shot.left), 1]
        rows, columns = grey.shape[0] // side, grey.shape[1] // side
        if not rows or not columns:
            return
        cells = grey[:rows * side, :columns * side].reshape(rows, side, columns, side).astype(np.int16)
        ink = (np.abs(np.diff(cells, axis=3)) > 30).mean((1, 3))
        tried = 0
        for r, c in ((r, c) for c in np.argsort(-(ink > .02).sum(0)) for r in range(rows)):  # the fullest column first
            if ink[r, c] < .02 or tried >= PROBES or len(self.ranges) >= MOST:
                continue
            x, y = left + (c + .5) * side, top + (r + .5) * side
            if self.covers(x, y, side * .5):
                continue
            tried += 1
            try:
                one = self.pattern.RangeFromPoint(wintypes.POINT(int(x), int(y)))
            except page.ui_error():
                continue
            one.ExpandToEnclosingUnit(PARAGRAPH)
            for way in (1, -1):
                at, out = one.Clone(), 0
                if way < 0 and not at.Move(PARAGRAPH, -1):
                    continue
                for _ in range(MOST):
                    if self.over.is_set() or not self.eyes.still:
                        return
                    out = 0 if self.take(at, area) else out + 1
                    if out > 2 or not at.Move(PARAGRAPH, way):
                        break
        if self.scrolled:
            self.look_ahead()

    def look_ahead(self) -> None:
        """The words of what comes after the lowest one in view: they can be translated before you are there."""
        inside = [b for b in self.blocks.values() if b.seen and not isinstance(self.ranges.get(b.key), list)]
        if not inside:
            return
        at, words, letters = self.ranges[max(inside, key=lambda b: (b.box[2] - b.box[0]) * len(b.lines) + b.box[3]).key].Clone(), [], 0
        while at.Move(PARAGRAPH, 1) and letters < 1500 and len(words) < 40:
            if (text := tidy(at.GetText(4000))) and not page.lines_of(at):
                words.append(BULLET.sub("", text))
                letters += len(text)
        self.ahead = words

    def known(self, words: str, line: tuple) -> bool:
        return any(b.words == words and any(abs(r[0] - line[0]) < 4 and abs(r[1] + r[3] - line[1] - line[3]) < 4 for r in b.lines) for b in self.blocks.values() if b.seen)

    def take(self, one, area: tuple, partly: bool = False) -> bool:
        """This paragraph, if it is in view."""
        rects = [r for r in page.lines_of(one) if r[1] < area[1] + area[3] - 3 and r[1] + r[3] > area[1] + 3 and r[0] < area[0] + area[2] and r[0] + r[2] > area[0]]
        if not rects:
            return False
        if self.lined and "\r\n" in one.GetText(-1).strip():
            self.from_lines(one, area)
            return True
        words = tidy(one.GetText(6000))
        if not words:
            return True
        parts = merged(rects)
        if any(map(gaps, parts)) and not partly:
            for line in parts:
                self.apart(line, area)
            return True
        lines = self.airy([whole_line(p) for p in parts], words)
        if (hit := BULLET.match(words)) and not partly:  # the point before a line: is it one of its letters?
            first = one.Clone()
            first.MoveEndpointByRange(1, first, 0)
            first.MoveEndpointByUnit(1, LETTER, 1)
            spot = page.lines_of(first)
            if not spot or spot[0][0] < lines[0][0] - 3 or lines[0][1] > area[1] + 2 and not first.GetText(-1).strip():
                words = words[hit.end():]
        if words and not self.known(words, lines[0]) and not self.known(words, lines[-1]):
            self.add(one.Clone(), words, lines, area, partly)
        return True

    def apart(self, line: list, area: tuple) -> None:
        """What lies in one line with much room between it: each part is one by itself."""
        groups = [[line[0]]]
        for a, b in zip(line, line[1:]):
            groups[-1].append(b) if b[0] - a[0] - a[2] <= 1.1 * max(a[3], b[3]) else groups.append([b])
        for g in groups:
            x, y, w, h = whole_line(g)
            middle = int(min(max(y + h / 2, area[1] + 2), area[1] + area[3] - 2))
            one, end = (self.pattern.RangeFromPoint(wintypes.POINT(int(at), middle)) for at in (x + 1, x + w - 2))
            one.MoveEndpointByRange(1, end, 1)
            for _ in range(3):  # the point can lie before its last letter
                more = one.Clone()
                more.MoveEndpointByUnit(1, LETTER, 1)
                now = page.lines_of(more)
                if not more.GetText(400)[-1:].strip() or len(merged(now)) != 1 or whole_line(now)[0] + whole_line(now)[2] > x + w + 3 or more.GetText(400) == one.GetText(400):
                    break
                one = more
            words = tidy(one.GetText(400))
            rects = page.lines_of(one)
            if words and rects and abs(rects[0][0] - x) < 6 and not self.known(words, (x, y, w, h)):
                self.add(one, words, self.airy([(x, y, w, h)], words), area)

    def add(self, one, words: str, lines: list, area: tuple, partly: bool = False) -> None:
        self.last_key += 1
        self.forms += 1
        view = area[1], area[1] + area[3]
        how = self.looks(one, lines)
        if len(lines) == 1:  # one line that the edge cuts: is that all of it?
            x, y, w, h = lines[0]
            full = how["size"] * 96 / 72 * self.k * 1.1
            if y + h >= view[1] - 2 or y <= view[0] + 2:
                if h < full * .8 or not full and y + h >= view[1] - 2:
                    if not full:
                        return
                    full *= 1.2
                    lines = [(x, y, w, full) if y + h >= view[1] - 2 else (x, y + h - full, w, full)]
        lines, first = self.filled(one, lines, view, len(words))
        seen = [n for n, r in enumerate(lines) if n >= first and r[1] >= view[0] - 1 and r[1] + r[3] <= view[1] + 1]
        block = Block(self.last_key, words, lines, seen, how, self.forms, partly, self.how == "chosen" or self.selected(one))
        if self.pdf and self.pieces_ is not None:
            block.how["px"] = lines[0][3] / 1.26
        if not self.under(block, lines[first], area, one):
            self.ranges[self.last_key] = one
            self.blocks = {**self.blocks, self.last_key: block}

    def under(self, b: Block, line: tuple, area: tuple, one=None) -> bool:
        """The page goes by under a bar that stays: Windows tells of the words there too, but you don't see them."""
        shot, paper, ink = self.eyes.sight.shot, b.how.get("paper"), b.how.get("ink")
        if not paper or not ink or b.partly:
            return False
        x, y, w, h = (int(v) for v in line)
        part = shot.pixels[max(0, y, int(area[1])) - shot.top:min(y + h, int(area[1] + area[3])) - shot.top, max(0, x - shot.left):x - shot.left + w, :3]
        near = lambda c: (np.abs(part.astype(np.int16) - np.array(c[::-1])) < 16).all(2).mean() if part.size else 0
        return near(paper) < .3 and near(ink) < .012 and not self.selected(self.ranges.get(b.key) if one is None else one)  # what you selected has other colours too

    def selected(self, one) -> bool:
        """Is something of it selected now?"""
        if one is None or isinstance(one, list) or not self.pattern:
            return False
        try:
            got = self.pattern.GetSelection()
            some = [got.GetElement(i) for i in range(got.Length)] if got else []
            return any(s.CompareEndpoints(0, s, 1) and s.CompareEndpoints(0, one, 1) < 0 < s.CompareEndpoints(1, one, 0) for s in some)
        except (page.ui_error(), ValueError, AttributeError):
            return False

    def looks(self, one, lines: list) -> dict:
        """What the program says about its letters. Half of the programs don't know; the picture tells the rest."""
        out = {"size": 0.0, "bold": None, "ink": None, "paper": None, "font": "", "align": ""}
        try:
            word = one.Clone()
            word.MoveEndpointByRange(1, word, 0)
            word.MoveEndpointByUnit(1, LETTER, 1)
            for name, number in (("size", SIZE), ("bold", WEIGHT), ("font", FONT), ("ink", INK), ("paper", PAPER)):
                value = word.GetAttributeValue(number)
                if name == "size" and isinstance(value, float):
                    out[name] = value
                elif name == "bold" and isinstance(value, int):
                    out[name] = value >= 600
                elif name == "font" and isinstance(value, str):
                    out[name] = value
                elif name in ("ink", "paper"):
                    out[name] = colour(value)
            if self.pdf:  # what it says of its letters is made up
                out.update(ink=None, paper=None, bold=None, font="")
            out["align"] = self.side_of(one, lines) if len(lines) > 1 or not self.pdf else ""
        except (page.ui_error(), ValueError, AttributeError):
            pass
        return out

    @staticmethod
    def side_of(one, lines: list) -> str:
        """left, middle or right: from its lines, or for a single one from what it lies in."""
        if len(lines) > 1:
            lefts, rights, mids = ([f(r) for r in lines] for f in (lambda r: r[0], lambda r: r[0] + r[2], lambda r: r[0] + r[2] / 2))
            spread = lambda v: max(v) - min(v)
            return "left" if spread(lefts) < 4 or spread(rights) < 4 and len(lines) > 2 and spread(lefts[1:]) < 4 else "right" if spread(rights) < 4 else "middle" if spread(mids) < 4 else "left"
        auto, _ = windows.uia()
        x, _, w, h = lines[0]
        inside = one.GetEnclosingElement()
        for _ in range(4):
            if not inside:
                break
            r = inside.CurrentBoundingRectangle
            before, after = x - r.left, r.right - x - w
            if before + after > 14:
                return "middle" if abs(before - after) < 5 and before > 7 else "right" if after < before and after < 1.2 * h else "left"
            inside = auto.ControlViewWalker.GetParentElement(inside)
        return "left"

    # --- what you selected, or put him on -----------------------------------------------------------------
    def parts_of_it(self, area: tuple) -> None:
        """Only these words: each paragraph of them by itself."""
        whole, later = [], []
        if self.only:
            text, had = self.pattern.DocumentRange.GetText(page.LONGEST), {b.words for b in self.blocks.values()} if self.ranges else set()
            whole = [hit for words in dict.fromkeys(self.only) if words not in had and (hit := page.place_of(self.pattern, text, words))]
        elif self.how == "chosen":
            got = self.pattern.GetSelection()
            whole = [got.GetElement(i) for i in range(got.Length)] if got else []
        elif self.point:
            one = self.pattern.RangeFromPoint(wintypes.POINT(*map(int, self.point)))
            one.ExpandToEnclosingUnit(PARAGRAPH)
            whole = [one]
        for one in whole:
            at = one.Clone()
            at.MoveEndpointByRange(1, at, 0)
            at.ExpandToEnclosingUnit(PARAGRAPH)
            for _ in range(MOST):
                part, all_ = at.Clone(), at.GetText(6000)
                if part.CompareEndpoints(0, one, 0) < 0:
                    part.MoveEndpointByRange(0, one, 0)
                if part.CompareEndpoints(1, one, 1) > 0:
                    part.MoveEndpointByRange(1, one, 1)
                partly = tidy(part.GetText(6000)) != tidy(all_)  # only the space or the end of the line is missing: it is all of it
                if not self.take(part, area, partly) and self.how != "point" and (words := tidy(part.GetText(6000))) and len(later) < MOST:
                    later.append(words)
                if at.CompareEndpoints(1, one, 1) >= 0 or not at.Move(PARAGRAPH, 1) or at.CompareEndpoints(0, one, 1) >= 0:
                    break
        self.later = later
        if not self.only:
            self.only = [*(b.words for b in self.blocks.values()), *later] if self.blocks else None

    # --- a PDF that knows only its pieces -----------------------------------------------------------------
    def from_pieces(self, area: tuple) -> None:
        left, top, wide, high = area
        if self.scrolled:  # Edge makes the next pages only when you get near them
            self.pieces_ = leaves(self.main) or self.pieces_
        boxes = []
        for one, name in self.pieces_:
            r = one.CurrentBoundingRectangle
            if name.strip() and r.right > r.left and r.bottom > top - high and r.top < top + 2 * high:
                boxes.append((one, name, (r.left, r.top, r.right - r.left, r.bottom - r.top)))
        in_view = lambda b: b[1] < top + high - 8 and b[1] + b[3] > top + 8
        groups = []
        for one, name, b in boxes:
            last = groups[-1] if groups else None
            if last:
                x, y, w, h = whole_line(last[2])
                line = min(b[3], last[2][-1][3])
                near = min(y + h, b[1] + b[3]) - max(y, b[1]) > .5 * min(line, 40) and b[0] < x + w + .8 * min(line, 40) and b[0] + b[2] > x - 4
            if last and near:
                last[0].append(one), last[1].append(name), last[2].append(b)
            else:
                groups.append(([one], [name], [b]))
        for ones, names, parts in groups:
            box = whole_line(parts)
            words = tidy(" ".join(names))
            if not in_view(box) or any(b.words == words and abs(b.how.get("top", 0) - box[1]) < 4 for b in self.blocks.values()):
                continue
            lines = self.lines_in(box, area, words)
            if not lines:
                continue
            self.last_key += 1
            self.forms += 1
            seen = [i for i, r in enumerate(lines) if r[1] >= top and r[1] + r[3] <= top + high]
            self.ranges[self.last_key] = ones
            self.blocks = {**self.blocks, self.last_key: Block(self.last_key, words, lines, seen, {"size": 0.0, "bold": None, "ink": None, "paper": None, "font": "", "align": "", "top": box[1], "px": lines[0][3] / 1.26}, self.forms)}

    def lines_in(self, box: tuple, area: tuple, words: str) -> list:
        """The lines of writing in this place, from the picture. Where it is out of sight they go on in the same way."""
        shot = self.eyes.sight.shot
        x0, x1 = int(box[0] - shot.left), int(box[0] + box[2] - shot.left)
        y0, y1 = int(max(box[1], area[1]) - shot.top), int(min(box[1] + box[3], area[1] + area[3]) - shot.top)
        grey = shot.pixels[max(0, y0):y1, max(0, x0):x1, 1]
        if grey.shape[0] < 6 or grey.shape[1] < 6:
            return []
        paper = int(np.bincount(grey.ravel(), minlength=256).argmax())
        ink = np.abs(grey.astype(np.int16) - paper) > 60
        full, bands, at = ink.sum(1) > 0, [], None
        for i, on in enumerate([*full, False]):
            if on and at is None:
                at = i
            elif not on and at is not None:
                bands.append([at, i])
                at = None
        high = max((b - a for a, b in bands), default=0)
        whole = []
        for a, b in bands:  # the dot of an i, or an accent, belongs to the line under it
            if whole and (whole[-1][1] - whole[-1][0] < .45 * high and a - whole[-1][1] < .3 * high or b - a < .3 * high and a - whole[-1][1] < .25 * high):
                whole[-1][1] = b
            else:
                whole.append([a, b])
        lines = []
        for a, b in whole:
            across = np.flatnonzero(ink[a:b].any(0))
            lines.append((box[0] + int(across[0]), max(y0, 0) + a + shot.top, int(across[-1] - across[0]) + 1, b - a))
        if len(lines) > 1:
            step = (lines[-1][1] - lines[0][1]) / (len(lines) - 1)
            while lines[-1][1] + 1.6 * step < box[1] + box[3]:
                lines.append((box[0], lines[-1][1] + step, box[2], high))
            while lines[0][1] - .8 * step > box[1]:
                lines.insert(0, (box[0], lines[0][1] - step, box[2], high))
        return loose(lines, words if len(lines) == 1 else "g")

    def from_lines(self, piece, area: tuple) -> None:
        """One piece with the ends of its lines in it: which of them belong together?"""
        rows, words = merged(page.lines_of(piece)), [t for t in piece.GetText(-1).split("\r\n")]
        full = self.pattern.DocumentRange.GetText(page.LONGEST) if len(words) > 1 else ""
        words = [w for w in words if w.strip()]
        if not rows:
            return
        hits = []
        for text in words:
            hit = piece.FindText(text.strip(), False, False) if len(words) < 60 else page.place_of(self.pattern, full, text.strip())
            spot = [whole_line(p) for p in merged(page.lines_of(hit))] if hit else []
            hits.append((text, hit, spot[0] if len(spot) == 1 else None, spot and gaps(merged(page.lines_of(hit))[0])))
        steps = sorted(b[2][1] - a[2][1] for a, b in zip(hits, hits[1:]) if a[2] and b[2] and b[2][1] > a[2][1])
        step = steps[len(steps) // 4] if steps else 0
        groups = []
        for one in hits:
            text, hit, spot, apart = one
            last = groups[-1][-1] if groups else None
            wide = max((h[2][2] for h in groups[-1] if h[2]), default=0) if groups else 0
            goes_on = last and spot and last[2] and not apart and not last[3] and 0 < spot[1] - last[2][1] < 1.35 * step and abs(spot[3] - last[2][3]) < .45 * spot[3] and spot[0] < last[2][0] + last[2][2] and not (last[2][2] < .72 * wide and re.search(r"[.!?:]\s*$", last[0]))
            if goes_on or last and not spot and not last[2]:
                groups[-1].append(one)
            else:
                groups.append([one])
        for g in groups:
            if not g[0][1] or not any(h[2] for h in g):
                continue
            one = g[0][1].Clone()
            if g[-1][1]:
                one.MoveEndpointByRange(1, g[-1][1], 1)
            if "\r\n" not in one.GetText(-1).strip() or len(g) > 1:
                self.take_lines(one, area)

    def take_lines(self, one, area: tuple) -> None:
        self.lined = False  # its lines are one paragraph now
        try:
            self.take(one, area)
        finally:
            self.lined = True

    # --- what lies over what ------------------------------------------------------------------------------
    def sort_out(self, area: tuple) -> None:
        """Of two that lie in the same place you see only one: a bar that stays while the page goes by under it. The picture tells which. And those long out of sight are let go."""
        shot, drop = self.eyes.sight.shot, set()
        inside = [b for b in self.blocks.values() if b.seen]
        for n, a in enumerate(inside):
            for b in inside[n + 1:]:
                for i in a.seen:
                    for j in b.seen:
                        r, s = a.lines[i], b.lines[j]
                        if min(r[0] + r[2], s[0] + s[2]) - max(r[0], s[0]) > 4 and min(r[1] + r[3], s[1] + s[3]) - max(r[1], s[1]) > .3 * min(r[3], s[3]):
                            under = min((a, r), (b, s), key=lambda one: self.shows(one[0], one[1], shot))[0]
                            drop.add(under.key)
        far = [k for k, b in self.blocks.items() if not b.seen]
        drop |= set(far[:max(0, len(far) - 150)])
        if drop:
            if self.how == "chosen":  # the page moved while he read it, so two seemed to lie in one place: he looks for these again
                self.later += [b.words for k, b in self.blocks.items() if k in drop and b.words not in self.later]
            self.blocks = {k: b for k, b in self.blocks.items() if k not in drop}
            self.ranges = {k: r for k, r in self.ranges.items() if k not in drop}

    @staticmethod
    def shows(b: Block, line: tuple, shot) -> float:
        """How sure he is that this line is what you see there."""
        x, y, w, h = (int(v) for v in line)
        part = shot.pixels[max(0, y - shot.top):y - shot.top + h, max(0, x - shot.left):x - shot.left + w, :3]
        if not part.size:
            return 0.0
        sure = 1.0 if len(b.lines) == len(b.seen) else .6
        for name, wants in (("paper", .3), ("ink", .015)):
            if b.how.get(name):
                near = (np.abs(part.astype(np.int16) - np.array(b.how[name][::-1])) < 14).all(2).mean()
                sure += 1 if near > wants else -1
        return sure
