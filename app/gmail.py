"""Files into the new Gmail message that he opened, through Windows' own "choose a file" window. From Dart.

The only things pressed are "Attach files" in that one message, and "Open" in the file window that comes out of it. There is
nothing in here that can send."""

from __future__ import annotations

import ctypes
import os
import re
import time
from ctypes import wintypes
from urllib.parse import urlsplit

import page
import windows
from jobs import Trouble

ATTACH = ("Attach files", "Bestanden bijvoegen", "Joindre des fichiers")  # the exact name of the button
OPEN = {"open", "openen", "ouvrir"}
COMPOSE = re.compile(r"[?&](?:view|tf)=cm(?:&|$)")
NAME, ADDRESS, TYPE, ID = 30005, 30045, 30003, 30011
DOCUMENT, BUTTON, SPLIT, EDIT, BUSY = 50030, 50000, 50031, 50004, 50012
user32 = windows.user32


def seen(wanted) -> list[int]:
    out: list[int] = []

    def one(hwnd, _):
        if user32.IsWindowVisible(wintypes.HWND(hwnd)) and wanted(int(hwnd)):
            out.append(int(hwnd))
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(one), 0)
    return out


def class_of(hwnd: int) -> str:
    name = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(wintypes.HWND(hwnd), name, 64)
    return name.value


def messages() -> list[tuple]:
    """Every open new message: (window, the number of the page, the page)."""
    auto, _ = windows.uia()
    out = []
    for hwnd in seen(lambda h: class_of(h) == "Chrome_WidgetWin_1" and not windows.private(windows.title(h), windows.program(h))):
        try:
            pages = auto.ElementFromHandle(hwnd).FindAll(4, auto.CreatePropertyCondition(TYPE, DOCUMENT))
            for one in map(pages.GetElement, range(pages.Length)):
                at = urlsplit(str(one.GetCurrentPropertyValue(ADDRESS) or ""))
                if at.scheme == "https" and at.netloc.casefold() == "mail.google.com" and COMPOSE.search(f"?{at.query}"):
                    out.append((hwnd, tuple(one.GetRuntimeId()), one))
        except (OSError, page.ui_error()):
            continue
    return out


def open_now() -> set:
    return {number for _, number, _ in messages()}


def until(ask, seconds: float, job, pause: float = .2):
    end = time.monotonic() + seconds
    while job.going:
        try:
            if got := ask():
                return got
        except (OSError, ValueError, page.ui_error()):  # it is still being built
            pass
        if time.monotonic() >= end:
            return None
        time.sleep(pause)
    return None


def the_button(one):
    auto, _ = windows.uia()
    named = auto.CreatePropertyCondition(NAME, ATTACH[0])
    for other in ATTACH[1:]:
        named = auto.CreateOrCondition(named, auto.CreatePropertyCondition(NAME, other))
    all_ = one.FindAll(4, auto.CreateAndCondition(auto.CreatePropertyCondition(TYPE, BUTTON), named))
    can = [b for b in map(all_.GetElement, range(all_.Length)) if b.CurrentIsEnabled and not b.CurrentIsOffscreen]
    return can[0] if len(can) == 1 else None


def press(one) -> None:
    one.GetCurrentPattern(10000).QueryInterface(windows.uia()[1].IUIAutomationInvokePattern).Invoke()


def fill(chooser: int, path: str) -> bool:
    """The path in the field for the name, and Open. Only in Windows' own file window."""
    auto, ui = windows.uia()
    window = auto.ElementFromHandle(chooser)
    fields = window.FindAll(4, auto.CreateAndCondition(auto.CreatePropertyCondition(ID, "1148"), auto.CreatePropertyCondition(TYPE, EDIT)))
    buttons = window.FindAll(4, auto.CreateAndCondition(auto.CreatePropertyCondition(ID, "1"), auto.CreateOrCondition(auto.CreatePropertyCondition(TYPE, BUTTON), auto.CreatePropertyCondition(TYPE, SPLIT))))
    if fields.Length != 1 or buttons.Length != 1 or (buttons.GetElement(0).CurrentName or "").replace("&", "").casefold() not in OPEN:
        return False
    fields.GetElement(0).GetCurrentPattern(10002).QueryInterface(ui.IUIAutomationValuePattern).SetValue(path)
    press(buttons.GetElement(0))
    return True


def attach(paths: list[str], before: set, job, wait: float = 25) -> int:
    """How many of them are in the message that was opened after `before` was looked at. A Trouble says why it is none."""
    auto, _ = windows.uia()
    paths = [os.path.normpath(p) for p in paths if os.path.isfile(p)]

    def ready():
        return next(((hwnd, one, b) for hwnd, number, one in messages() if number not in before and (b := the_button(one))), None)
    got = until(ready, wait, job, .4)
    if not got:
        raise Trouble("I couldn't find the new message")
    hwnd, one, button = got

    def choosers():
        return seen(lambda h: class_of(h) == "#32770" and int(user32.GetWindow(wintypes.HWND(h), 4) or 0) == hwnd)
    done = 0
    for path in paths:
        if choosers():
            raise Trouble("Another file window is open")
        press(until(lambda: the_button(one), 6, job) or button)
        there = until(choosers, 8, job)
        if not there or not until(lambda: fill(there[0], path), 6, job):
            break
        same = auto.CreatePropertyConditionEx(NAME, os.path.basename(path), 3)
        if not until(lambda: not choosers(), 5, job) or not until(lambda: one.FindFirst(4, same), 20, job, .3):
            break
        until(lambda: not one.FindFirst(4, auto.CreatePropertyCondition(TYPE, BUSY)), 30, job, .4)
        done += 1
    return done
