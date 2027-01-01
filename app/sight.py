"""Knows where marked lines are in every single picture of a window, also in the middle of a scroll.

A browser says where its words are, but not while it scrolls: Chrome tells it once at the start, and then not again until
about a third of a second after the page has come to rest. So its word counts only while the page stands still. From there
on the way the page has gone is measured in the pictures of the window, to the pixel, and every line is looked at before it
is said to be there.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

import numpy as np

from stream import Shot, _frame_of

Box = tuple[float, float, float, float]  # x, y, width, height, in real pixels of the desktop
Rows = dict[int, list[Box]]

_AGREE = 1.6  # pixels; closer than this, two places are the same
_STANDS_S = .15  # without a move for so long, the page stands still
_SILENT_S = .8  # longer than any browser stays silent after a scroll: from then on its last word is about now
_HOLDS_S = .2  # it can also be a moment ahead of its own picture. A word that contradicts the picture has to hold for so long
_BAND, _DEEP = 32, 6  # a piece of the page to know again: so many pixels wide, so many lines of pixels high
_ENOUGH = 24  # so many pieces have to have gone the same way
_ALIKE = .3  # so much of a line may look different, for example because the pointer is on a link in it

_user, _gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
_user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user.GetDC.argtypes, _user.GetDC.restype = [wintypes.HWND], wintypes.HDC
_user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
_user.PrintWindow.argtypes, _user.PrintWindow.restype = [wintypes.HWND, wintypes.HDC, wintypes.UINT], wintypes.BOOL
_gdi.CreateCompatibleDC.argtypes, _gdi.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
_gdi.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
_gdi.CreateDIBSection.restype = wintypes.HBITMAP
_gdi.SelectObject.argtypes, _gdi.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
_gdi.DeleteObject.argtypes, _gdi.DeleteDC.argtypes = [wintypes.HGDIOBJ], [wintypes.HDC]


class Camera:
    """The slow way, for a window that Windows gives no live pictures of: it is asked to paint itself once more."""

    def __init__(self, hwnd: int) -> None:
        self.hwnd, self.size = hwnd, (0, 0)
        self._dc = self._bitmap = self._before = None
        self._bits = ctypes.c_void_p()

    def take(self) -> Shot | None:
        full = wintypes.RECT()
        _user.GetWindowRect(self.hwnd, ctypes.byref(full))
        w, h = full.right - full.left, full.bottom - full.top
        if w <= 0 or h <= 0:
            return None
        if self.size != (w, h) and not self._canvas(w, h):
            return None
        if not _user.PrintWindow(self.hwnd, self._dc, 2):
            return None
        whole = np.ctypeslib.as_array(ctypes.cast(self._bits, ctypes.POINTER(ctypes.c_uint8)), (h, w, 4))
        left, top = _frame_of(self.hwnd)  # it paints its invisible rim too: the picture has to begin where the live ones do, or all that is drawn stands beside its words
        return Shot(whole[max(0, top - full.top):, max(0, left - full.left):].copy(), max(left, full.left), max(top, full.top))

    def _canvas(self, w: int, h: int) -> bool:
        self.close()
        screen = _user.GetDC(None)
        self._dc = _gdi.CreateCompatibleDC(screen)
        head = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-h).value, 1 | (32 << 16))
        self._bitmap = _gdi.CreateDIBSection(self._dc, head, 0, ctypes.byref(self._bits), None, 0)
        _user.ReleaseDC(None, screen)
        if not self._bitmap:
            self.close()
            return False
        self._before, self.size = _gdi.SelectObject(self._dc, self._bitmap), (w, h)
        return True

    def close(self) -> None:
        if self._bitmap:
            _gdi.SelectObject(self._dc, self._before)
            _gdi.DeleteObject(self._bitmap)
        if self._dc:
            _gdi.DeleteDC(self._dc)
        self._dc = self._bitmap = self._before = None
        self.size = (0, 0)


_WEIGHT = np.random.default_rng(7).integers(1, 1 << 62, _BAND // 8, dtype=np.uint64) | np.uint64(1)
_MIX = np.random.default_rng(8).integers(1, 1 << 62, _DEEP, dtype=np.uint64) | np.uint64(1)


class Pieces:
    """A part of a picture cut into small pieces, each with a number that stands for exactly what is in it."""

    def __init__(self, part: np.ndarray, left: int = 0, top: int = 0) -> None:
        """``part``: one shade per pixel. ``left`` and ``top``: where it lies in the picture."""
        self.across, self.low = (left, part.shape[1]), top + part.shape[0]
        high, across = part.shape[0], part.shape[1] // _BAND
        self.number, self.at = np.zeros(0, np.uint64), np.zeros(0, np.int64)
        if high < _DEEP or not across:
            return
        eights = np.ascontiguousarray(part[:, :across * _BAND]).view(np.uint64).reshape(high, across, _BAND // 8)  # eight pixels at a time
        rows = eights[:, :, 0] * _WEIGHT[0]
        for k in range(1, _BAND // 8):
            rows += eights[:, :, k] * _WEIGHT[k]
        tall = high - _DEEP + 1
        deep, busy = np.zeros((tall, across), np.uint64), np.zeros((tall, across), bool)
        for k in range(_DEEP):
            deep += rows[k:k + tall] * _MIX[k]
            busy |= rows[k:k + tall] != rows[:tall]  # bare paper, and upright lines, look alike everywhere
        y, x = np.nonzero(busy)
        number, first, often = np.unique(deep[y, x] * np.uint64(1009) + x.astype(np.uint64), return_index=True, return_counts=True)
        once = often == 1  # a piece that is there twice cannot say which one it is
        self.number, self.at = number[once], y[first[once]] + top

    def gone(self, before: Pieces) -> int | None:
        """How many pixels lower things are than in the picture before. Nothing when that cannot be told."""
        if self.across != before.across:
            return None
        _, mine, theirs = np.intersect1d(self.number, before.number, assume_unique=True, return_indices=True)
        if len(mine) < _ENOUGH:
            return 0 if len(self.number) < _ENOUGH and len(before.number) < _ENOUGH else None  # an empty page
        way = self.at[mine] - before.at[theirs]
        none = max(self.low, before.low)
        votes = np.bincount(way + none, minlength=none + 1)
        stays, votes[none] = int(votes[none]), 0
        most = int(votes.argmax())
        # What is fixed to the window stays where it is while the page goes by. A small thing that moves is not the page.
        if votes[most] >= _ENOUGH and votes[most] > .25 * stays:
            return most - none
        return 0 if stays >= _ENOUGH else None


class _Print:
    """What one line of a mark looks like, and where that line is among the lines of the mark."""

    def __init__(self, look: np.ndarray, dx: int, dy: int) -> None:
        self.look, self.dx, self.dy = look, dx, dy


class Sight:
    """Where the marked lines are in the newest picture. All places inside are measured from the corner of the window."""

    def __init__(self) -> None:
        self.lost = False  # the page has jumped, and nobody has said yet where its lines are now
        self.found = 0  # how often its lines had to be found again
        self._known: Rows = {}  # each line, as if the page had not moved since the beginning
        self._prints: dict[int, _Print] = {}
        self._looks: dict[int, tuple[np.ndarray, int, float]] = {}  # the same, kept through a jump: how it looks, and where that is in the line
        self._way = 0  # how far the page has moved since then
        self._pieces: Pieces | None = None
        self._shade: np.ndarray | None = None
        self._field: tuple[int, int, int, int] | None = None  # the page inside the window
        self._corner = (0, 0)
        self._moved = self._told = float("-inf")
        self._raw: Rows = {}

    def still(self, now: float) -> bool:
        return now - self._moved >= _STANDS_S

    def see(self, now: float, shot: Shot, view: Box) -> None:
        """A new picture of the window."""
        self._corner = shot.left, shot.top
        high, wide = shot.pixels.shape[:2]
        x0, y0 = max(0, round(view[0]) - shot.left), max(0, round(view[1]) - shot.top)
        field = x0, y0, min(wide, round(view[0] + view[2]) - shot.left), min(high, round(view[1] + view[3]) - shot.top)
        self._shade = shot.pixels[:, :, 1]
        left, right = self._across(field)
        pieces = Pieces(self._shade[field[1]:field[3], left:right], left, field[1])  # a browser is not always sure of its upper edge
        if self._pieces is None:
            self._pieces, self._field = pieces, field
            return
        way = pieces.gone(self._pieces)
        self._pieces, self._field = pieces, field
        if way is None:
            self._lose(now)
        elif way:
            self._way, self._moved = self._way + way, now

    def _across(self, field: tuple[int, int, int, int]) -> tuple[int, int]:
        """The part of the page from its left to its right that is looked at. A wide one is looked at in the middle."""
        spare = max(0, field[2] - field[0] - 1280) // 2
        return field[0] + spare, field[2] - spare

    def _lose(self, now: float) -> None:
        self.lost, self._moved = True, now
        self._known, self._prints, self._way = {}, {}, 0

    def hear(self, now: float, raw: Rows, asked: float) -> bool:
        """What the browser said about where its lines are, when it was asked at that moment. Gives back whether it counts."""
        raw = {key: [(x - self._corner[0], y - self._corner[1], w, h) for x, y, w, h in rows] for key, rows in raw.items()}
        if any(key in self._raw and not _same(rows, self._raw[key]) for key, rows in raw.items()):
            self._told = asked
        self._raw = raw
        seen = {key: rows for key, rows in raw.items() if rows}
        if not self.still(now) or asked <= self._moved:
            return False
        both = [near for key, rows in seen.items() if key in self._known and (near := self._off(key, rows)) is not None]
        fits = bool(both) and sorted(both)[len(both) // 2] <= _AGREE
        new = [key for key in seen if key not in self._known]
        if not fits and self.lost:  # after a jump the pictures can tell whether the browser is right
            fits = any(self._seen_at(key, rows) for key, rows in seen.items())
        holds = asked - self._told >= _HOLDS_S
        if not fits and (asked - self._moved < _SILENT_S or not holds):
            return False  # it can still be about where the page was before, or already about where it will be
        if fits:
            for key, rows in seen.items():
                if key in new:
                    self._keep(key, rows)
                    continue
                off = self._off(key, rows)
                if off is None or off > _AGREE:  # the page itself has been laid out anew
                    if holds:
                        self._keep(key, rows)
                elif not self._looks_right(key) or sum(r[3] for r in rows) > sum(r[3] for r in self._known[key]) + 1:
                    self._keep(key, rows)
        elif seen:
            self._known, self._prints, self._way = {}, {}, 0  # it has been standing for long, so the browser is right
            for key, rows in seen.items():
                self._keep(key, rows)
        else:
            for key in [key for key in self._known if self._inside(key)]:  # they are gone from where they should be
                self._known.pop(key)
                self._prints.pop(key, None)
        if self.lost:
            self.lost, self.found = False, self.found + 1
        return True

    def _keep(self, key: int, rows: list[Box]) -> None:
        self._known[key] = [(x, y - self._way, w, h) for x, y, w, h in rows]
        self._prints.pop(key, None)
        if self._shade is None or self._field is None:
            return
        left, top, right, low = self._field
        for x, y, w, h in rows:
            x0, y0, x1, y1 = round(x), round(y), round(x + w), round(y + h)
            if x1 - x0 >= 12 and y1 - y0 >= 6 and x0 >= left and y0 >= top and x1 <= right and y1 <= low:
                look = self._shade[y0:y1, x0:x1].copy()
                self._prints[key] = _Print(look, x0, y0 - self._way)
                self._looks[key] = look, x0, w
                return

    def _seen_at(self, key: int, rows: list[Box]) -> bool:
        """Whether a line that was seen before the jump is really where the browser says it is now."""
        was = self._looks.get(key)
        if was is None or self._shade is None or self._field is None:
            return False
        look, x0, wide = was
        for x, y, w, _ in rows:
            top = round(y)
            if round(x) == x0 and abs(w - wide) < 2 and self._field[1] <= top and top + look.shape[0] <= self._field[3]:
                here = self._shade[top:top + look.shape[0], x0:x0 + look.shape[1]]
                if here.shape == look.shape and _alike(here, look):
                    return True
        return False

    def _off(self, key: int, rows: list[Box]) -> float | None:
        """How far the browser is from what is known about a line. At the edge of the page it may leave a part of it out."""
        off = []
        for x, y, w, h in rows:
            here = [min(abs(y - b - self._way), abs(y + h - b - d - self._way)) for a, b, c, d in self._known[key]
                    if abs(a - x) < 3 and abs(c - w) < 6]
            if here:
                off.append(min(here))
        return min(off) if off else None

    def _inside(self, key: int) -> bool:
        assert self._field is not None
        return any(self._field[1] <= y + self._way and y + h + self._way <= self._field[3] for _, y, _, h in self._known[key])

    def _looks_right(self, key: int) -> bool:
        """Whether the words of the line can really be seen in its place. Something may lie over them."""
        one, field = self._prints.get(key), self._field
        if one is None or self._shade is None or field is None:
            return True
        high, wide = one.look.shape
        top = one.dy + self._way
        a, b = max(top, field[1]), min(top + high, field[3])
        if b - a < 4:
            return True  # that line of it is out of sight, others may not be
        here = self._shade[a:b, one.dx:one.dx + wide]
        want = one.look[a - top:b - top]
        return here.shape == want.shape and _alike(here, want)

    def rows(self, corner: tuple[float, float] | None = None) -> Rows:
        """Every line that is known, in the pixels of the desktop. ``corner``: where the window is by now."""
        left, top = corner or self._corner
        return {
            key: [(x + left, y + self._way + top, w, h) for x, y, w, h in rows] if self._looks_right(key) else []
            for key, rows in self._known.items()
        }


def _alike(here: np.ndarray, want: np.ndarray) -> bool:
    if (here == want).all():  # nearly always, while a page goes by. All that follows takes ten times as long, and there is a picture every 16.7 ms
        return True
    paper = int(np.bincount(want.ravel(), minlength=256).argmax())
    apart = np.abs(here.astype(np.int16) - want) > 40
    words = np.abs(want.astype(np.int16) - paper) > 40
    return not words.any() or float(apart[words].mean()) < _ALIKE and float(apart.mean()) < _ALIKE


def _same(a: list[Box], b: list[Box]) -> bool:
    return len(a) == len(b) and all(abs(p[0] - q[0]) + abs(p[1] - q[1]) <= .5 for p, q in zip(a, b))
