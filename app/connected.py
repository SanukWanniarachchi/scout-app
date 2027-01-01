"""The pages and files he keeps up with, because you connected them in his settings.

A file is read anew each time you ask something about it. Of a page he keeps the words as he last read them, on this PC only, and
reads it again when it is open somewhere. Private windows can't be connected."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import desk
import document
import find
import keep
import page
import store
import windows
from jobs import Trouble

LONGEST, MOST = 200_000, 40
SHUT = "It is not open now"


class Quiet:
    """Work for the settings: nobody has to be told how it goes."""
    going, over = True, threading.Event()

    def tell(self, words: str) -> None: pass


class Connected:
    def __init__(self, folder: Path) -> None:
        self.file, self.all, self.lock = folder / "connected.json", [], threading.Lock()
        self.all = store.read(self.file, [], lambda got: [one for one in got if isinstance(one, dict) and {"id", "name", "kind", "when"} <= one.keys()])

    def save(self) -> None:
        with self.lock:
            if not store.write(self.file, self.all, neat=True):
                raise OSError("What he keeps up with could not be written")

    @staticmethod
    def same(a: dict, b: dict) -> bool:
        if a["kind"] != b["kind"]:
            return False
        return windows.same_page(a["url"], b["url"]) if a["kind"] == "page" else os.path.normcase(a["path"]) == os.path.normcase(b["path"])

    def get(self, number) -> dict | None:
        return next((one for one in self.all if one["id"] == number), None)

    # --- connecting ------------------------------------------------------------------------------------------
    def open_now(self, going=lambda: True) -> list[dict]:
        """What is open and can be connected: pages, and files whose place is known. Takes a moment, so never on the thread that draws him."""
        out: list[dict] = []
        for hwnd in desk.all_windows()[:16]:
            if not going() or len(out) == 8:
                break
            try:
                exe, title = windows.program(hwnd), windows.title(hwnd)
                if not title or windows.private(title, exe):
                    continue
                it = windows.about(hwnd, True)
            except Exception as e:  # a window can go away in the middle of a question
                print("Not looked at:", repr(e)[:120], flush=True)
                continue
            path, one = it["file"], None
            if path and not os.path.isabs(path):  # only its name is known: look where it is
                hits, _ = find.newest(find.wish(path), most=8, stop=lambda: not going())
                path = next((h["path"] for h in hits if h["name"].casefold() == os.path.basename(path).casefold()), "")
            if path and os.path.isfile(path):
                one = {"kind": "file", "name": os.path.basename(path), "where": os.path.basename(os.path.dirname(path)) or path[:3], "path": path}
            elif it["url"]:
                one = {"kind": "page", "name": it["subject"][:90], "where": f"{windows.called(exe)}, {it['url'].split('//')[-1].split('/')[0].removeprefix('www.')}", "url": it["url"], "hwnd": hwnd}
            if one and not any(self.same(one, o) for o in (*out, *self.all)):
                out.append(one)
        return out

    def connect(self, one: dict, job=None) -> dict:
        """Reads it, and keeps it when that went well."""
        if len(self.all) >= MOST:
            raise Trouble(f"I keep up with {MOST} already", "Disconnect one first.")
        new = {"id": time.time_ns(), **{k: one[k] for k in ("kind", "name", "where", "url", "path") if k in one}, "when": 0.0}
        self.read(new, job or Quiet(), one.get("hwnd"))
        self.all = [*self.all, new]
        self.save()
        return new

    def cut(self, number) -> None:
        self.all = [one for one in self.all if one["id"] != number]
        self.save()

    # --- reading ------------------------------------------------------------------------------------------------
    def window_of(self, one: dict) -> int:
        """The window in which that page is open, on the tab that you see."""
        for hwnd in desk.all_windows()[:16]:
            if windows.short(windows.program(hwnd)) in windows.BROWSERS and not windows.private(windows.title(hwnd), windows.program(hwnd)) and windows.same_page(windows.clean(windows.address(hwnd)), one["url"]):
                return hwnd
        return 0

    def read(self, one: dict, job, hwnd: int = 0) -> None:
        if one["kind"] == "file":
            if not os.path.isfile(one["path"]):
                raise Trouble("It is not there any more", "It was moved, renamed or deleted.")
            got = document.read_document(one["path"], lambda: job.going)
            if not (got.text.strip() or got.pictures):
                raise Trouble("There are no words in it")
        else:
            hwnd = hwnd or self.window_of(one)
            if not hwnd:
                raise Trouble(SHUT, "Open the page and choose Read again.")
            words = page.read(hwnd, job, whole=True).body.strip()
            if len(words) < 40:
                raise Trouble("I can't read the words of this page")
            one["text"] = words[:LONGEST]
        one["when"] = time.time()

    def again(self, number, job=None) -> None:
        one = self.get(number)
        if one:
            self.read(one, job or Quiet())
            self.save()

    # --- for a question --------------------------------------------------------------------------------------------
    def things(self) -> list[dict]:
        """As the other things that a question can be about."""
        return [{**keep.Store.of_file(one["path"]), "connected": one["id"]} if one["kind"] == "file" else {"kind": "text", "name": one["name"], "text": one.get("text", ""), "connected": one["id"]} for one in self.all]

    def newest(self, it: dict, job) -> dict:
        """The same thing with its newest words, and when they were read."""
        one = self.get(it.get("connected"))
        if not one:
            return it
        try:
            if one["kind"] == "file":
                one["when"] = time.time()  # it is read for this question
            else:
                self.read(one, job)
            self.save()
        except Trouble as e:
            print("Kept as it was:", e.title, flush=True)
        except Exception as e:  # what he read before is still good
            print("Not read again:", repr(e)[:160], flush=True)
        return it if one["kind"] == "file" else {**it, "text": f"(The page “{one['name']}”, as it was on {time.strftime('%A %d %B %Y, %H:%M', time.localtime(one['when']))}.)\n{one.get('text', '')}"}

    def line(self, it: dict) -> str:
        """Under an answer: where it comes from, and how fresh that is."""
        one = self.get(it.get("connected")) if it else None
        return f"From {one['name']}, read {keep.ago(one['when'])}" if one else ""
