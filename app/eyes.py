"""Watches the window a page is in, picture by picture, and says where its marked lines are in each of them.

It has a thread of its own: a browser can take long to answer a question about its words, and meanwhile the page may be
scrolled. What it says is always about one and the same picture (`Now`), so that whoever draws the marks can draw that
picture along with them. Then the two can never be apart.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import threading
import time
from typing import NamedTuple

from sheet import Sheet
from sight import Box, Camera, Rows, Sight
from stream import Shot, WindowStream

_TOUCHED_S = .5  # whoever has just used the mouse, the touchpad or a key may scroll at any moment
_REST_S = .1  # how often a page that rests is looked at
_ROUND_S = .03  # how often it is checked what lies over the window
_STAYS_S = .09  # the moving page stays in sight for so long after it came to rest: by then the marks are drawn on the real one
_HELD_S = .3  # a window that is being moved is left alone for so long
_THROUGH, _CLOAKED = 0x20, 14  # a window that clicks fall through; one that Windows keeps out of sight
_EDGE = 4  # dots: a hidden taskbar leaves its last two on the screen, and those cover nothing you read

_user, _kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
_dwm = ctypes.WinDLL("dwmapi")
_user.WindowFromPoint.argtypes, _user.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
_user.GetAncestor.argtypes, _user.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
_user.GetWindow.argtypes, _user.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
_user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user.IsWindowVisible.argtypes = _user.IsWindow.argtypes = _user.IsIconic.argtypes = [wintypes.HWND]
_dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


class _LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("at", wintypes.DWORD)]


_kernel.GetCurrentThread.restype = wintypes.HANDLE
_kernel.SetThreadInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]


def full_speed(yes: bool) -> None:
    """Windows runs a program that is not in front slowly, to save power. The thread that asks this gets full speed, until it gives it back."""
    _kernel.SetThreadInformation(_kernel.GetCurrentThread(), 3, (wintypes.DWORD * 3)(1, int(yes), 0), 12)


def untouched_s() -> float:
    """Since when nobody has used the mouse, the touchpad or the keys."""
    last = _LastInput(size=ctypes.sizeof(_LastInput))
    if not _user.GetLastInputInfo(ctypes.byref(last)):
        return 0.0
    return ((_kernel.GetTickCount() - last.at) & 0xFFFFFFFF) / 1000


def _pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def corner_of(hwnd: int) -> Box:
    r = wintypes.RECT()
    if _dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)):
        _user.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def in_front(hwnd: int, view: Box) -> bool:
    """Is this window really what you see in the middle of its page?"""
    left, top, wide, high = view
    hits, mine = 0, os.getpid()
    for u, v in ((.5, .5), (.3, .3), (.7, .7)):
        at = _user.WindowFromPoint(wintypes.POINT(int(left + wide * u), int(top + high * v)))
        hits += bool(at) and (_user.GetAncestor(at, 2) == hwnd or _pid(at) == mine)
    return hits >= 2


def hides(over: Box, view: Box) -> bool:
    """Does something in that place take away more of the page than its very edge?"""
    return min(over[0] + over[2], view[0] + view[2]) - max(over[0], view[0]) > _EDGE and min(over[1] + over[3], view[1] + view[3]) - max(over[1], view[1]) > _EDGE


def covered(hwnd: int, view: Box) -> bool:
    """Whether some other window lies over a part of the page: what you see of it, not the unseen rim that Windows puts round a window."""
    mine, above, r = os.getpid(), _user.GetWindow(hwnd, 3), wintypes.RECT()
    for _ in range(400):
        if not above:
            return False
        if _user.IsWindowVisible(above) and not _user.IsIconic(above) and not _user.GetWindowLongW(above, -20) & _THROUGH:
            hidden = wintypes.DWORD()
            _dwm.DwmGetWindowAttribute(above, _CLOAKED, ctypes.byref(hidden), 4)
            _user.GetWindowRect(above, ctypes.byref(r))
            if not hidden.value and hides((r.left, r.top, r.right - r.left, r.bottom - r.top), view) and hides(corner_of(above), view) and _pid(above) != mine:
                return True
        above = _user.GetWindow(above, 3)
    return False


class Now(NamedTuple):
    """One moment of the page. All places are real pixels of the desktop."""

    view: Box = (0, 0, 0, 0)  # the page
    window: Box = (0, 0, 0, 0)
    spots: Rows = {}  # where each marked sentence is
    shot: Shot | None = None  # the picture that all this is about, when it has to be drawn along with the marks
    moving: bool = False  # nobody can say at the moment where the lines are
    found: int = 0  # goes up when the page had jumped and its lines were found again
    drawn: bool = False  # the graphics card shows the moving page with its marks: nobody else has to


class Eyes(threading.Thread):
    def __init__(self, hwnd: int, window: Box, view: Box, drawn=lambda: None, look=lambda view, rows: None) -> None:
        """drawn: called in this thread when there is a new picture to draw the marks with. look: how the marks look with their lines there, see Marks.for_card(); None: he can't say yet."""
        super().__init__(name="page-eyes", daemon=True)
        self.hwnd, self.drawn, self.look, self.sheet = hwnd, drawn, look, None
        self.now = Now(view, window)
        self.front = True
        self.sight = Sight()
        self.live = False  # it gets live pictures
        self._field = self._inside(window, view)
        self._heard: tuple[float, Rows] | None = None
        self._taken, self._ended = threading.Event(), threading.Event()

    @staticmethod
    def _inside(window: Box, view: Box) -> Box:
        return view[0] - window[0], view[1] - window[1], view[2], view[3]

    # ----- asked from the reader -----
    def tell(self, asked: float, window: Box, view: Box, raw: Rows) -> None:
        """What the browser said when it was asked at that moment."""
        self._field = self._inside(window, view)
        self._taken.clear()
        self._heard = asked, raw

    def heard(self, seconds: float) -> bool:
        """Wait until what it was told last has found its way into `now`. False when it did not count."""
        return self._taken.wait(seconds)

    @property
    def still(self) -> bool:
        return self.sight.still(time.monotonic())

    def stop(self) -> None:
        self._ended.set()

    # ----- the thread itself -----
    def run(self) -> None:
        base = ctypes.WinDLL("combase")
        linked = base.RoInitialize(1) >= 0
        source: WindowStream | Camera
        try:
            try:
                source = WindowStream(self.hwnd)
                self.live = True
                try:
                    self.sheet = Sheet(source)
                except (OSError, AttributeError) as error:  # then he draws them himself, slower
                    print("The graphics card can't draw the marks:", error, flush=True)
            except OSError as error:
                print("No live pictures of this window:", error, flush=True)
                source = Camera(self.hwnd)
            try:
                self._watch(source)
            finally:
                if self.sheet:
                    self.sheet.close()
                source.close()
        except Exception as error:  # the window closed, or the graphics card was reset
            print("He lost sight of the page:", repr(error), flush=True)
        finally:
            self.live = False
            self.now = self.now._replace(shot=None, spots={}, moving=True)
            if linked:
                base.RoUninitialize()

    def _watch(self, source: WindowStream | Camera) -> None:
        sight, shot = self.sight, None
        look_at = round_at = 0.0
        held, over, counts, fast, glued_at = float("-inf"), True, False, False, float("-inf")
        while not self._ended.is_set() and _user.IsWindow(self.hwnd):
            now = time.monotonic()
            if _user.IsIconic(self.hwnd):
                self.front = False
                self.now = self.now._replace(shot=None, drawn=False)
                if self.sheet:
                    self.sheet.hide()
                self._ended.wait(.05)
                continue
            window = corner_of(self.hwnd)
            if window != self.now.window:
                held = now
            view = (window[0] + self._field[0], window[1] + self._field[1], self._field[2], self._field[3])
            awake = untouched_s() < _TOUCHED_S or not sight.still(now - .35)
            if awake != fast:
                fast = awake
                full_speed(fast)
            fresh = None
            if awake or now >= look_at:
                look_at = now + _REST_S
                fresh = source.take()
                if fresh is not None:
                    shot = fresh
                    sight.see(time.monotonic(), shot, view)
            heard, self._heard = self._heard, None
            if heard is not None:
                counts = sight.hear(time.monotonic(), heard[1], heard[0])
            if now >= round_at:
                round_at = now + _ROUND_S
                self.front = in_front(self.hwnd, view)
                over = not self.front or covered(self.hwnd, view)
            spots = self._in_view(sight.rows(window[:2]), view)
            glued = self.live and shot is not None and awake and not over and now - held > _HELD_S and any(spots.values())
            drawn = False
            if self.sheet:
                self.sheet.pump()
                if glued:
                    glued_at = now
                    if fresh is None and self.sheet.shown:
                        drawn = True
                    elif (how := self.look(view, spots)) is not None:
                        try:
                            self.sheet.draw(view, *how)
                            drawn = True
                        except OSError as error:  # the graphics card was reset, or has too much to do
                            print("The graphics card stopped drawing the marks:", error, flush=True)
                            self.sheet.close()
                            self.sheet = None
                elif now - glued_at > _STAYS_S or over or now - held <= _HELD_S:
                    self.sheet.hide()
            told = Now(view, window, spots, shot if glued else None, sight.lost or not glued and any(spots.values()) and not sight.still(now), sight.found, drawn)
            if told != self.now if told.shot is None or self.now.shot is None else fresh is not None or told[:3] != self.now[:3]:
                self.now = told
                if told.shot is not None and not drawn:
                    self.drawn()
            if heard is not None and counts and self._heard is None:
                self._taken.set()
            if awake:
                time.sleep(.002)  # waiting for an event takes at least 15 ms in Windows, and by then the next picture is there
            else:
                self._ended.wait(.004)

    @staticmethod
    def _in_view(rows: Rows, view: Box) -> Rows:
        left, top, wide, high = view
        return {
            key: [r for r in lines if r[2] > 4 and left - 3 <= r[0] < left + wide and top < r[1] + r[3] / 2 < top + high]
            for key, lines in rows.items()
        }
