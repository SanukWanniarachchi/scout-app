"""What is said in the YouTube video in front, round the place where it stands.

YouTube shows it in its own transcript panel. If that is closed, its two buttons are pressed through Windows, as a screen
reader would. Nothing is fetched behind the page's back.
"""

from __future__ import annotations

import re
import time
from typing import Any

import windows

VIDEO = re.compile(r"^https?://(?:www\.|m\.)?youtube\.com/watch\b", re.I)
_BUTTON, _SLIDER, _TYPE, _NAME, _VALUE, _INVOKE = 50000, 50015, 30003, 30005, 30045, 10000
_LINE = re.compile(r"^(?:(\d+) hours?,? ?)?(?:(\d+) minutes?,? ?)?(?:(\d+) seconds?,? ?)?(\S.*)$", re.S)  # "1 minute, 4 seconds And so ..."
_BEFORE_S, _AFTER_S, _MOST = 180, 30, 4000


def seconds_in(words: str) -> int | None:
    """"5 Minutes 0 Seconds" -> 300"""
    parts = re.findall(r"(\d+)\s*(hour|minute|second)", words, re.I)
    return sum(int(n) * {"h": 3600, "m": 60, "s": 1}[unit[0].lower()] for n, unit in parts) if parts else None


def round_about(lines: list[tuple[int, str]], at: int | None) -> str:
    """The words said shortly before that moment. Without one, those at the beginning."""
    if at is None:
        at = _BEFORE_S
    words = " ".join(said for when, said in lines if at - _BEFORE_S <= when <= at + _AFTER_S)
    return words[-_MOST:]


def spoken_line(name: str) -> tuple[int, str] | None:
    """One line of the transcript, as its name gives it: when it is said, and the words."""
    match = _LINE.match(name)
    if match is None or not any(match[k] for k in (1, 2, 3)):
        return None
    return int(match[1] or 0) * 3600 + int(match[2] or 0) * 60 + int(match[3] or 0), " ".join(match[4].split())


class _Player:
    """The buttons of the video page. All names are asked for in one go: there are more than a thousand things on it."""

    def __init__(self, uia: Any, hwnd: int, job: Any = None) -> None:
        self.uia, self.hwnd, self.job = uia, hwnd, job

    def _all(self, kind: int) -> list[tuple[str, Any]]:
        import comtypes

        ask = self.uia.CreateCacheRequest()
        ask.AddProperty(_NAME)
        found = self.uia.ElementFromHandle(self.hwnd).FindAllBuildCache(4, self.uia.CreatePropertyCondition(_TYPE, kind), ask)
        out = []
        for one in map(found.GetElement, range(found.Length)):
            try:
                out.append((one.CachedName or "", one))
            except comtypes.COMError:  # it went away in this very moment
                continue
        return out

    def _lines(self) -> tuple[list[tuple[int, str]], Any]:
        """The transcript, if it is open, and the button that closes it."""
        lines, close = [], None
        for name, one in self._all(_BUTTON):
            if (line := spoken_line(name)) is not None:
                lines.append(line)
            elif not lines and name.strip().casefold() == "close":
                close = one
        return (lines, close) if len(lines) >= 5 else ([], None)

    def _named(self, name: str) -> Any:
        return next((one for said, one in self._all(_BUTTON) if said.strip(" .…").casefold() == name), None)

    def _press(self, button: Any) -> bool:
        import comtypes.client

        types = comtypes.client.GetModule("UIAutomationCore.dll")
        way = button.GetCurrentPattern(_INVOKE)
        if not way:
            return False
        way.QueryInterface(types.IUIAutomationInvokePattern).Invoke()
        return True

    def _wait_for(self, ask: Any, seconds: float) -> Any:
        import comtypes

        end = time.monotonic() + seconds
        while time.monotonic() < end and (not self.job or self.job.going):
            try:
                if found := ask():
                    return found
            except comtypes.COMError:  # the page is building itself anew
                pass
            time.sleep(.15)
        return None

    def place(self) -> tuple[int, int] | None:
        """Where it stands and how long it is, in seconds."""
        for _, one in self._all(_SLIDER):
            here, _, whole = str(one.GetCurrentPropertyValue(_VALUE) or "").partition(" of ")
            at, long = seconds_in(here), seconds_in(whole)
            if at is not None and long is not None:
                return at, long
        return None

    def words(self) -> tuple[str, str]:
        lines, _ = self._lines()
        if not lines:
            lines = self._unfold()
        place = self._wait_for(self.place, 1)
        if place is not None and lines and place[1] < lines[-1][0]:
            place = None  # that is the clock of an advert
        whole, last = [], -999  # all of it, in lines of about half a minute, each with its time
        for when, said in lines:
            if when - last >= 30:
                whole.append(f"[{when // 60}:{when % 60:02}] {said}")
                last = when
            else:
                whole[-1] += f" {said}"
        return round_about(lines, place[0] if place else None), "\n".join(whole)

    def _unfold(self) -> list[tuple[int, str]]:
        """Open the transcript, read it, and leave the page as it was found."""
        lines: list[tuple[int, str]] = []
        first = self._wait_for(lambda: self._named("show transcript") or self._named("more"), 3)
        if first is None:
            return lines
        folded = (first.CachedName or "").strip(" .…").casefold() == "more"
        if folded and self._press(first):
            first = self._wait_for(lambda: self._named("show transcript"), 3)
        if first is not None and self._press(first):
            lines, close = self._wait_for(lambda: (found := self._lines())[0] and found, 5) or ([], None)
            if close is not None:
                self._tidy(close)
        if folded:
            self._tidy(self._wait_for(lambda: self._named("show less"), .5))
        return lines

    def _tidy(self, button: Any) -> None:
        import comtypes

        try:
            if button is not None:
                self._press(button)
        except comtypes.COMError:
            pass  # the page was built anew before it could be tidied


def what_is_said(hwnd: int, job: Any = None) -> tuple[str, str]:
    """The words round the place where it stands, and all of them. Nothing, when the video has no transcript or its page is in a language whose buttons are not known here."""
    try:
        return _Player(windows.uia()[0], hwnd, job).words()
    except Exception as error:  # the title and the description are still there to go by
        print("No transcript could be read:", repr(error), flush=True)
        return "", ""
