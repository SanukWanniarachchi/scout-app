"""Where on a window there is something to read, so that he and his card can stand where there is nothing.

He takes one look at the picture of the window that is in front, on this PC. Only where it is busy is kept, no picture and no words,
and nothing goes out. Private windows and password programs are never looked at."""

from __future__ import annotations

import math
import threading
import time

import numpy as np

import page
import stands
import windows

SHARP, BUSY, PART = 22, .1, 6  # how much two dots beside each other must differ; how much of a square has such dots; its size, on the halved picture
INK, LEAST = .8, 400          # what one dot of hidden writing weighs, against a dot of walking; for less than this he stays where he is
WIDE_LOOK = 110                # so many points above and below count too for where text tends to be
OLD = 5.0                      # seconds that a look is good for


class Blank:
    def __init__(self, image, left: float, top: float, k: float = 1) -> None:
        """image: the window as a Pillow picture, with its place on the screen in dots; k: dots to one of his own points."""
        grey = np.asarray(image.convert("L").reduce(2), np.int16)
        sharp = np.zeros(grey.shape, bool)
        sharp[:, 1:] |= np.abs(grey[:, 1:] - grey[:, :-1]) > SHARP
        sharp[1:] |= np.abs(grey[1:] - grey[:-1]) > SHARP
        self.rows, self.columns = grey.shape[0] // PART, grey.shape[1] // PART
        busy = sharp[:self.rows * PART, :self.columns * PART].reshape(self.rows, PART, self.columns, PART).mean((1, 3)) > BUSY
        wide = np.pad(busy, 1)
        near = wide[1:-1, 1:-1] | wide[:-2, 1:-1] | wide[2:, 1:-1] | wide[1:-1, :-2] | wide[1:-1, 2:]  # the space between two lines belongs to the text
        self.left, self.top, self.cell = left / k, top / k, PART * 2 / k
        self.sum = np.pad(near.cumsum(0).cumsum(1), ((1, 0), (1, 0))).tolist()
        # a wide look: how much there is above and below each square, so that a column of text stays one between its lines
        reach, down = max(1, round(WIDE_LOOK / self.cell)), np.pad(near.cumsum(0), ((1, 0), (0, 0)))
        rows = np.arange(self.rows)
        a, b = np.maximum(0, rows - reach), np.minimum(self.rows, rows + reach + 1)
        self.wide = np.minimum(1, (down[b] - down[a]) / (b - a)[:, None] * 1.4)
        self.wide_sum = self.summed(self.wide)

    @staticmethod
    def summed(what) -> list:
        return np.pad(what.cumsum(0).cumsum(1), ((1, 0), (1, 0))).tolist()

    def look_back(self, was: Blank, left_of_it: float) -> None:
        """Where there was text at his last look there may be again."""
        self.wide = np.maximum(self.wide, was.wide * left_of_it)
        self.wide_sum = self.summed(self.wide)

    def tends(self, box: tuple) -> float:
        return self.ink(box, self.wide_sum)

    def ink(self, box: tuple, all_=None) -> float:
        """How much of the writing lies under this box, in his own points."""
        left, top, cell, wide, high, all_ = self.left, self.top, self.cell, self.columns, self.rows, all_ or self.sum
        a, c = min(wide, max(0, round((box[0] - left) / cell))), min(wide, max(0, round((box[2] - left) / cell)))
        b, d = min(high, max(0, round((box[1] - top) / cell))), min(high, max(0, round((box[3] - top) / cell)))
        return (all_[d][c] - all_[b][c] - all_[d][a] + all_[b][a]) * cell ** 2 if c > a and d > b else 0.0


def shared(one: tuple, two: tuple) -> float:
    return max(0, min(one[2], two[2]) - max(one[0], two[0])) * max(0, min(one[3], two[3]) - max(one[1], two[1]))


def least(him, bad, step: float = 1) -> tuple:
    """Of 160 places all over the screen the one where bad(x, y) is least, as (how bad, x, y). bad grows by at least step for every dot he has to walk,
    so the near ones are weighed first, and the rest is left out as soon as the walk alone is worse than the best so far: the same choice for less work.
    bad also gets how bad the best one was; when a place is worse than that already, it needn't look at the rest of it."""
    s, a, x0, y0 = him.size_, him.screen_(), him.x_, him.y_
    left, right, top, low = a[0] + s * .7, a[2] - s * .7, a[1] + s * 1.1, a[3] - 4
    places = sorted((step * (abs(x - x0) + abs(y - y0)), x, y) for x in [left + (right - left) * i / 15 for i in range(16)] for y in [top + (low - top) * j / 9 for j in range(10)])
    best = None
    him.room = a  # it doesn't change meanwhile, and asking Windows a thousand times took longer than all the rest
    try:
        for far, x, y in places:
            if best is not None and far > best[0] + 1e-6:
                break
            one = bad(x, y, best[0] + 1e-6 if best else math.inf), x, y
            if best is None or one < best:
                best = one
    finally:
        him.room = None
    return best


class Clearing(stands.Stands):
    """Part of Skills: he and his card hide as little as they can of what you read."""

    seen_blank: tuple = (0, None, -99.0)  # the window, what he saw, and when
    looker, judged, held, clear_of = None, None, None, False
    judging = None  # he is still weighing the places: for what, from where, and how far he is

    def look_for_blank(self, hwnd: int, passing: bool = False) -> None:
        """passing: the page is moving, so this look only tells what comes by."""
        if self.looker and self.looker.is_alive():
            return
        k, now = self.him.devicePixelRatio(), time.perf_counter()

        def work():
            got = None
            try:
                if not windows.private(windows.title(hwnd), windows.program(hwnd)) and (shot := page.photo(hwnd)):
                    got = Blank(shot, *page.frame(hwnd)[:2], k)
            except Exception as e:  # it is only a help: then he goes by the window alone
                print("He could not see where that window is empty:", repr(e)[:120], flush=True)
            if passing:
                self.passing = hwnd, got, now
                return
            if got:
                self.remember_text(hwnd, got)
            self.seen_blank = hwnd, got, now
        self.looker = threading.Thread(target=work, daemon=True, name="Kettle blank")
        self.looker.start()

    def blank(self) -> Blank | None:
        """What he saw of the window you are in."""
        return self.seen_blank[1] if self.seen_blank[0] == self.skills.in_front() else None

    def seen_now(self) -> bool:
        """Is his last look still right: not long ago, and nothing has scrolled since?"""
        hwnd, _, at = self.seen_blank
        return hwnd == self.skills.in_front() and time.perf_counter() - at < OLD and at > max(self.him.wheel_at, self.him.scroll_at, self.slid_at)

    slid_at = -99.0  # when the page last moved under his marks

    def hides(self, x: float, y: float, blank: Blank) -> float:
        """How much writing he and his card would hide if he stood there."""
        return INK * sum(blank.ink(z) for z in (self.him.body(x, y), *self.talk.zones_at(x, y)))

    def stay(self) -> None:
        """You scroll through his cards with the pointer on him: he doesn't walk off from under it because another card has another size."""
        m = self.talk.cur
        self.judged = m, m.title, m.text

    def keep_clear(self) -> None:
        self.settle_place()
