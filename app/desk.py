"""Where your windows stand, and putting them somewhere else. Every move can be taken back."""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

import windows

user32, dwm = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("dwmapi")
H = wintypes.HWND


class Place(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("show", wintypes.UINT), ("small", wintypes.POINT), ("big", wintypes.POINT), ("box", wintypes.RECT)]


class Monitor(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("whole", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.MonitorFromWindow.argtypes = [H, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(Monitor)]
user32.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.GetWindowPlacement.argtypes = user32.SetWindowPlacement.argtypes = [H, ctypes.POINTER(Place)]
user32.GetWindow.restype, user32.GetWindow.argtypes = H, [H, wintypes.UINT]
user32.ShowWindowAsync.argtypes = [H, ctypes.c_int]
user32.GetWindowLongW.argtypes = [H, ctypes.c_int]
user32.GetWindowRect.argtypes = [H, ctypes.POINTER(wintypes.RECT)]
dwm.DwmGetWindowAttribute.argtypes = [H, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
EACH_WINDOW = ctypes.WINFUNCTYPE(wintypes.BOOL, H, wintypes.LPARAM)
EACH_SCREEN = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)


def edges(r) -> tuple[int, int, int, int]:
    return r.left, r.top, r.right, r.bottom


def seen_box(hwnd: int) -> tuple:
    """Its outline as you see it. Windows counts an unseen border of some dots with it."""
    r = wintypes.RECT()
    if dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)):
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return edges(r)


def is_window(hwnd: int) -> bool:
    """A window of a program that you could see or have minimised. Never one of his own."""
    pid, cloaked = wintypes.DWORD(), ctypes.c_int()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not user32.IsWindowVisible(hwnd) or pid.value == os.getpid():
        return False
    style = user32.GetWindowLongW(hwnd, -20)
    if (user32.GetWindow(hwnd, 4) or style & 0x80) and not style & 0x40000 or not user32.GetWindowTextLengthW(hwnd):
        return False
    dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
    return not cloaked.value


def all_windows() -> list[int]:
    """The front one first."""
    out: list[int] = []
    user32.EnumWindows(EACH_WINDOW(lambda h, _: bool(is_window(h) and out.append(h) or True)), 0)
    return [h for h in out if windows.short(windows.program(h)) not in ("textinputhost", "shellexperiencehost", "searchhost", "startmenuexperiencehost") and windows.title(h) != "Program Manager"]


def small(hwnd: int) -> bool:
    return bool(user32.IsIconic(hwnd))


def screens() -> list[tuple]:
    """The free part of each screen, from left to right."""
    out: list[tuple] = []

    def one(monitor, *_):
        info = Monitor(size=ctypes.sizeof(Monitor))
        if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            out.append(edges(info.work))
        return True
    user32.EnumDisplayMonitors(None, None, EACH_SCREEN(one), 0)
    return sorted(out)


def screen_of(hwnd: int) -> tuple:
    info = Monitor(size=ctypes.sizeof(Monitor))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    return edges(info.work)


def state(hwnd: int) -> tuple:
    """Everything needed to put it back: (window, how it is shown, its box when it is neither large nor small)."""
    p = Place(length=ctypes.sizeof(Place))
    user32.GetWindowPlacement(hwnd, ctypes.byref(p))
    return hwnd, 2 if small(hwnd) else p.show, edges(p.box)


def put_back(was: tuple) -> bool:
    hwnd, show, box = was
    if not user32.IsWindow(hwnd):
        return False
    p = Place(length=ctypes.sizeof(Place))
    user32.GetWindowPlacement(hwnd, ctypes.byref(p))
    p.show, p.box = {2: 7}.get(show, show), wintypes.RECT(*box)
    return bool(user32.SetWindowPlacement(hwnd, ctypes.byref(p)))


def show(hwnd: int, how: str) -> bool:
    """large, small or normal. False when Windows doesn't let him: a program that runs as administrator."""
    test = {"large": lambda: user32.IsZoomed(hwnd), "small": lambda: small(hwnd), "normal": lambda: not small(hwnd) and not user32.IsZoomed(hwnd)}[how]
    for _ in range(2 if how == "normal" else 1):  # one that was large before it was put away comes back large first
        user32.ShowWindowAsync(hwnd, {"large": 3, "small": 6, "normal": 9}[how])
        end = time.monotonic() + .8
        while time.monotonic() < end:
            if test():
                return True
            time.sleep(.03)
            if how == "normal" and not small(hwnd) and user32.IsZoomed(hwnd):
                break
    return bool(test())


def close(hwnd: int) -> bool:
    """As if you pressed its X. Never by force."""
    return bool(is_window(hwnd) and user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0))


def move(hwnd: int, box: tuple) -> bool:
    """So that what you see of it fills this box. A window that won't get that small stays as small as it can."""
    if (small(hwnd) or user32.IsZoomed(hwnd)) and not show(hwnd, "normal"):
        return False
    for _ in range(2):  # another screen can have another scale, and then its border changes on the way
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        whole, seen = edges(r), seen_box(hwnd)
        rim = [s - w for s, w in zip(seen, whole)]
        a = [b - e for b, e in zip(box, rim)]
        if not user32.SetWindowPos(hwnd, None, a[0], a[1], a[2] - a[0], a[3] - a[1], 0x0014 | 0x0200):  # keep the order, take no keyboard
            return False
        time.sleep(.06)
    now, room = seen_box(hwnd), screen_of(hwnd)
    dx, dy = min(0, max(room[2] - now[2], room[0] - now[0])), min(0, max(room[3] - now[3], room[1] - now[1]))
    if (dx or dy) and (now[2] - now[0] > box[2] - box[0] + 8 or now[3] - now[1] > box[3] - box[1] + 8):  # it stayed larger, and a part of it hangs off the screen
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        user32.SetWindowPos(hwnd, None, r.left + dx, r.top + dy, 0, 0, 0x0015 | 0x0200)
        time.sleep(.06)
        now = seen_box(hwnd)
    return all(min(abs(now[i] - box[i]), abs(now[i + 2] - box[i + 2])) < 24 for i in (0, 1))


def part(screen: tuple, where: str) -> tuple:
    """left, top right, middle … of a screen."""
    a, b, c, d = screen
    x, y = (a + c) // 2, (b + d) // 2
    if where in ("middle", "center", "centre"):
        w, h = (c - a) * 3 // 10, (d - b) * 2 // 5
        return x - w, y - h, x + w, y + h
    if "left" in where:
        c = x
    if "right" in where:
        a = x
    if "top" in where:
        d = y
    if "bottom" in where:
        b = y
    return a, b, c, d


def grid(screen: tuple, n: int) -> list[tuple]:
    """n boxes that fill it: two beside each other, three the same, four in two rows."""
    a, b, c, d = screen
    rows = 1 if n < 4 else 2 if n < 9 else 3
    out = []
    for r in range(rows):
        here = n // rows + (r < n % rows)
        out += [(a + (c - a) * i // here, b + (d - b) * r // rows, a + (c - a) * (i + 1) // here, b + (d - b) * (r + 1) // rows) for i in range(here)]
    return out
