"""Where was I? He notes which windows you worked in and for how long: their titles, files and addresses, never what is in them.

It stays on this PC in local/past.json, for a week. Private windows and password programs are left out. "Forget what I did" empties it."""

from __future__ import annotations

import time
import traceback
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

import store
import windows

DAYS, MOST = 7, 400


class Watcher(QThread):
    """Looks once a second which window is in front. A window that has settled is told as `came`."""
    came, stayed = pyqtSignal(object), pyqtSignal(object, float)

    def __init__(self, front, quiet, look=lambda: None) -> None:
        """look: called once a second too, for what is open, see back.py."""
        super().__init__()
        self.front, self.quiet, self.look, self.alive = front, quiet, look, True

    def run(self) -> None:
        last, since, told, it, counted = None, 0.0, False, None, 0.0
        while self.alive:
            self.msleep(1000)
            try:
                self.look()
            except Exception:  # only for later: it never stands in the way of the rest
                traceback.print_exc()
            try:
                hwnd, now = self.front(), time.monotonic()
                here = hwnd, windows.title(hwnd) if hwnd else ""
                if here != last:
                    if it and counted:
                        self.stayed.emit(it, counted)
                    last, since, told, it, counted = here, now, False, None, 0.0
                    continue
                if not hwnd or not here[1]:
                    continue
                if not told and now - since > 1.2:
                    it, told = windows.about(hwnd, True), True
                    if windows.private(it["title"], it["exe"]):
                        it = None
                    else:
                        self.came.emit(it)
                elif it and self.quiet() < 120:
                    counted += 1
                    if counted >= 30:
                        self.stayed.emit(it, counted)
                        counted = 0.0
            except Exception:  # a window can go away in the middle of a question
                traceback.print_exc()
                last = None

    def end(self) -> None:
        self.alive = False
        self.wait(3000)


class Past:
    def __init__(self, folder: Path) -> None:
        self.file, self.all = folder / "past.json", []
        self.all = store.read(self.file, [], lambda got: [one for one in got if isinstance(one, dict) and {"subject", "exe", "last", "seconds"} <= one.keys()])

    def save(self) -> None:
        store.soon(self.file, self.all)

    @staticmethod
    def same(a: dict, b: dict) -> bool:
        return a["exe"] == b["exe"] and (a["subject"] == b["subject"] or windows.same_page(a.get("url", ""), b.get("url", "")))

    def add(self, it: dict, seconds: float, now: float | None = None) -> None:
        now = now or time.time()
        day = time.strftime("%Y-%m-%d", time.localtime(now))
        old = next((one for one in self.all if self.same(one, it) and now - one["last"] < 12 * 3600), None)
        if old:
            self.all.remove(old)
        days = dict(old.get("days") or {}) if old else {}  # how long on each day: work can go on past midnight
        days[day] = days.get(day, 0) + seconds
        self.all.insert(0, {**{k: it.get(k, "") for k in ("subject", "exe", "url", "file", "hwnd")}, "last": now, "seconds": seconds + (old["seconds"] if old else 0), "days": days})
        self.all = [one for one in self.all[:MOST] if now - one["last"] < DAYS * 86400]
        self.save()

    def forget(self) -> list:
        was, self.all = self.all, []
        self.save()
        return was

    def on(self, day: str) -> list[tuple]:
        """Where that day went: (program, seconds, [(what it was, seconds)]), the most first. day: 2026-12-27."""
        all_: dict = {}
        for one in self.all:
            days = one.get("days")
            much = days.get(day, 0) if isinstance(days, dict) else one["seconds"] if time.strftime("%Y-%m-%d", time.localtime(one["last"])) == day else 0
            if much:
                part = all_.setdefault(windows.called(one["exe"]), {})
                part[one["subject"] or "Something else"] = part.get(one["subject"] or "Something else", 0) + much
        return sorted(((name, sum(p.values()), sorted(p.items(), key=lambda i: -i[1])) for name, p in all_.items()), key=lambda i: -i[1])

    def before(self, here: dict | None = None, most: int = 3, now: float | None = None) -> list[dict]:
        """What you were really at, newest first: not the window you are in, and nothing you only passed by."""
        now, out = now or time.time(), []
        for least in (60, 15):
            for one in self.all:
                if one["seconds"] >= least and one not in out and not (here and self.same(one, here)) and one["subject"].casefold() not in ("new tab", "downloads", "start", "settings"):
                    out.append(one)
            if len(out) >= most:
                break
        return sorted(out[:most], key=lambda one: -one["last"])


def long(seconds: float) -> str:
    minutes = round(seconds / 60)
    if minutes < 1:
        return "less than a minute"
    if minutes < 60:
        return f"{minutes} minute{'s' * (minutes != 1)}"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} hour{'s' * (hours != 1)}" + (f" and {minutes} minutes" if minutes > 4 else "")
