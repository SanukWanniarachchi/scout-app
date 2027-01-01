"""“Put everything back”: the windows, files and pages you had open before a restart or a crash.

He goes by what he notes already: which windows are open, with the file, folder or address he has seen in them. That stays on this PC, in
local/open.json, and nothing of what is in them. Private windows and password programs are never in it. After a restart he offers it once,
and first he shows what there is, so that you can leave things out. What he can't bring back he says."""

from __future__ import annotations

import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

import apps
import around
import at
import desk
import keep
import pc
import shapes
import store
import windows
from jobs import Final
from past import DAYS
from parts import Part

EVERY, LAST, SOON, MOST = 10.0, 100.0, 3600.0, 60  # seconds between two looks; what went in the last seconds before the PC went off went with it; so long after you signed in he may still offer it; windows he keeps
NOT = {"applicationframehost", "searchapp", "lockapp", "systemsettings", "taskmgr", "consent", "msiexec", "snippingtool", "kettle", "rundll32", "werfault"}
RUNS = at.RUNS  # opening one by its name would start it
EMPTY = {"new tab", "nieuw tabblad", "start", "home", "untitled", "about:blank", "new inprivate tab", ""}


class _Session(ctypes.Structure):
    _fields_ = [("state", wintypes.DWORD), ("id", wintypes.DWORD), ("bytes", wintypes.DWORD * 6), ("station", wintypes.WCHAR * 32), ("domain", wintypes.WCHAR * 17), ("user", wintypes.WCHAR * 21),
                ("times", ctypes.c_longlong * 5)]  # connected, disconnected, last input, signed in, now


def signed_in() -> float:
    """When you signed in to Windows. That is new after a restart, and also after switching off, when Windows itself only sleeps."""
    try:
        wts, info, size = ctypes.WinDLL("wtsapi32"), ctypes.POINTER(_Session)(), wintypes.DWORD()
        if wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 24, ctypes.byref(info), ctypes.byref(size)):
            try:
                when = info.contents.times[3]
            finally:
                wts.WTSFreeMemory(info)
            if when > 0:
                return when / 1e7 - 11644473600
    except (OSError, AttributeError, ValueError):
        pass
    return time.time() - ctypes.WinDLL("kernel32").GetTickCount64() / 1000


def same(a: dict, b: dict) -> bool:
    """The same window, or the same thing in another one."""
    if a["exe"].casefold() != b["exe"].casefold():
        return False
    if a.get("url") and b.get("url"):
        return windows.same_page(a["url"], b["url"])
    return a["subject"] == b["subject"]


class Open:
    """What is open now, and what went away."""

    def __init__(self, folder: Path, past, on=lambda: True) -> None:
        self.file, self.past, self.on, self.lock = folder / "open.json", past, on, threading.Lock()
        self.now, self.gone, self.at, self.offered, self.login, self.next = [], [], 0.0, 0.0, 0.0, 0.0
        good = lambda all_: [w for w in all_ if isinstance(w, dict) and all(isinstance(w.get(k), str) for k in ("exe", "subject", "url", "file")) and isinstance(w.get("box"), list) and len(w["box"]) == 4]
        if got := store.read(self.file, None, lambda got: (good(got["now"]), good(got["gone"]), float(got["at"]), float(got["offered"]), float(got["login"]))):
            self.now, self.gone, self.at, self.offered, self.login = got

    def begin(self, login: float | None = None, now: float | None = None) -> bool:
        """At his start. Was there a restart since he last looked? Then what was open went with it."""
        login, now = login or signed_in(), now or time.time()
        with self.lock:
            new = bool(self.login) and abs(login - self.login) > 5
            if new:
                for w in self.gone:
                    if w.get("why") == "closed" and self.at - w["went"] < LAST:
                        w["why"], w["went"] = "restart", self.at
                    elif w.get("why") == "restart":  # of the time before that
                        w["why"] = "before"
                self.gone = [{**w, "why": "restart", "went": self.at} for w in self.now] + self.gone
                self.now = []
            self.login = login
            self.gone = [w for w in self.gone if now - w["went"] < DAYS * 86400][:MOST]
        self.save()
        return new

    def look(self) -> None:
        """From the thread that watches which window you are in."""
        now = time.monotonic()
        if now < self.next or not self.on():
            return
        self.next = now + EVERY
        self.take(self.windows())

    def windows(self) -> list[dict]:
        out, had = [], {w["hwnd"]: w for w in self.now if w.get("hwnd")}
        seen = {}
        for one in list(self.past.all):  # what he knows of it from when you were in it
            if one.get("hwnd") and (one.get("url") or one.get("file")):
                seen.setdefault((one["hwnd"], one["subject"]), one)
        front = True
        for hwnd in desk.all_windows():
            exe, title = windows.program(hwnd), windows.title(hwnd)
            name = windows.short(exe)
            if not exe or name in NOT or windows.private(title, exe) or pc.guarded(name, "") and name not in ("cmd", "powershell", "pwsh", "windowsterminal"):
                front = False
                continue
            subject, was = windows.subject(title, exe), had.get(hwnd) or {}
            known = seen.get((hwnd, subject)) or (was if was.get("subject") == subject else {})
            _, how, box = desk.state(hwnd)
            one = {"hwnd": hwnd, "exe": exe, "subject": subject, "url": known.get("url", ""), "file": known.get("file", ""), "how": how, "box": list(box), "tabs": was.get("tabs", [])}
            if name == "explorer":
                if at.class_of(hwnd) not in ("CabinetWClass", "ExploreWClass"):
                    continue
                one["file"] = at.folder_in(hwnd) or one["file"]
            if name in windows.BROWSERS and (front or not was):  # only the one you are in: the tabs of the others stay as they were
                one["tabs"] = self.tabs(hwnd, was.get("tabs", []))
            out.append(one)
            front = False
        return out[:MOST]

    def tabs(self, hwnd: int, before: list) -> list:
        """[its name, its address or nothing]: the address is known of the ones you have been in."""
        known = {n: u for n, u in before if u}
        for one in reversed(list(self.past.all)):
            if one.get("url"):
                known[one["subject"]] = one["url"]
        out = []
        for name, _ in around.tabs(hwnd)[:MOST]:
            name = windows.subject(name)
            out.append([name, known.get(name, "")])
        return out or before

    def take(self, new: list, now: float | None = None) -> None:
        """This is open now. What was and isn't any more has gone."""
        now = now or time.time()
        with self.lock:
            here = {w["hwnd"] for w in new}
            went = [{**w, "why": "closed", "went": now} for w in self.now if w["hwnd"] not in here]
            changed = went or [{**w, "box": 0} for w in new] != [{**w, "box": 0} for w in self.now]
            self.now = new
            if went:
                self.gone = (went + [g for g in self.gone if not any(same(g, w) for w in went)])[:MOST]
            due = changed or now - self.at > 45
            if due:
                self.at = now
        if due:
            self.save()

    def missing(self) -> list[dict]:
        """What went and isn't open now, the last one first."""
        with self.lock:
            return [g for g in self.gone if not any(same(g, w) for w in self.now)]

    def restored(self, some: list) -> None:
        with self.lock:
            self.gone = [g for g in self.gone if g not in some]
        self.save()

    def forget(self) -> tuple:
        with self.lock:
            was, self.now, self.gone = (self.now, self.gone), [], []
        self.save()
        return was

    def save(self) -> None:
        with self.lock:
            store.soon(self.file, {"login": self.login, "at": self.at, "offered": self.offered, "now": self.now, "gone": self.gone})



# --- what can come back ------------------------------------------------------------------------------------------------------------------
def host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def file_of(w: dict, stop=lambda: False) -> tuple[str, str]:
    """(where the file of that window is, or nothing; why not). Often only its name is known: then it is looked for in your own folders."""
    name = w.get("file") or ""
    if not name:
        return "", ""
    if os.path.isabs(name):
        return (name, "") if os.path.exists(name) else ("", "it isn't where it was")
    hits = []
    for _, root in keep.places():
        for folder, below, names in os.walk(root):
            below[:] = [b for b in below if not b.startswith((".", "$")) and b not in ("node_modules", "__pycache__")]
            hits += [os.path.join(folder, n) for n in names if n.casefold() == name.casefold()]
            if stop() or len(hits) > 1:
                break
    hits = list({os.path.normcase(h): h for h in hits}.values())
    return (hits[0], "") if len(hits) == 1 else ("", "there is more than one file of that name" if hits else "I don't know where that file is")


def plan(gone: list, stop=lambda: False) -> tuple[list, list]:
    """What he can open again: {"w": the window, "name", "small", "way": file, page or program, "what"}. And what he can't: (its name, why)."""
    out, lost = [], []
    for w in gone:
        browser, called = windows.short(w["exe"]) in windows.BROWSERS, windows.called(w["exe"])
        if browser:
            rows, front = [], w["subject"]
            tabs = w.get("tabs") or [[front, w["url"]]]
            if front not in [n for n, _ in tabs]:
                tabs = [[front, w["url"]], *tabs]
            for name, url in tabs:
                url = url or (w["url"] if name == front else "")
                if url.startswith(("http://", "https://")):
                    if not any(windows.same_page(url, r["what"]) for r in rows):
                        rows.append({"w": w, "name": name, "small": host(url), "way": "page", "what": url})
                elif name.casefold() not in EMPTY:
                    lost.append((name, "I never saw its address"))
            out += rows
            continue
        path, why = file_of(w, stop)
        if path:
            out.append({"w": w, "name": os.path.basename(path.rstrip("\\")) or path, "small": " › ".join(Path(path).parent.parts[-2:]).replace("\\", ""), "way": "file", "what": path})
        elif w.get("file"):
            lost.append((w["file"], why))
        elif os.path.isfile(w["exe"]):
            out.append({"w": w, "name": called, "small": "" if w["subject"].casefold() in (called.casefold(), *EMPTY) else f"only the program, not “{w['subject'][:50]}”", "way": "program", "what": w["exe"]})
        else:
            lost.append((called, "the program isn't there any more"))
    once, seen = [], set()
    for o in out:
        key = o["way"], o["what"].casefold(), o["w"]["exe"].casefold()
        if key not in seen:
            seen.add(key)
            once.append(o)
    return once, lost


def start(exe: str, rows: list) -> None:
    """Opens what belongs together in one window, in the program it was in. A file that could run is only ever handed to its program."""
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "creationflags": 0x00000008 | 0x00000200, "close_fds": True}
    way, what = rows[0]["way"], rows[0]["what"]
    store = "\\windowsapps\\" in exe.casefold()
    if way == "page":
        urls = [r["what"] for r in rows]
        firefox = windows.short(exe) == "firefox"
        if os.path.isfile(exe):
            subprocess.Popen([exe, "-new-window" if firefox else "--new-window", urls[0], *(x for u in urls[1:] for x in (("-new-tab", u) if firefox else (u,)))], **quiet)
        else:
            for u in urls:
                os.startfile(u)
    elif way == "program":
        hit = apps.fitting(windows.called(exe), apps.programs()) if store else []
        if hit:
            apps.start(hit[0])
        else:
            os.startfile(exe)
    elif os.path.isdir(what):
        os.startfile(what)
    elif os.path.isfile(exe) and not store and windows.short(exe) != "explorer":
        subprocess.Popen([exe, what], **quiet)
    elif os.path.splitext(what)[1].casefold() not in RUNS:
        os.startfile(what)
    else:
        raise OSError("opening it would run it")


class Back(Part):
    """Part of Skills."""
    back_at = 0.0

    def begin_open(self) -> None:
        """At his start: what was open before, and whether to offer it."""
        if self.skills.open_.begin() and time.time() - self.skills.open_.login < SOON:
            self.back_at = self.skills.now() + 25  # the programs that start with Windows go first

    def back_step(self) -> None:
        if self.back_at and self.skills.now() > self.back_at and not self.talk.state and not self.jobs.all:
            self.back_at = 0.0
            self.offer_open()

    def offer_open(self) -> None:
        """Once after a restart, and never again for the same one."""
        one = self.skills.open_
        if self.skills.likes.get("back", True) is False or one.offered == one.login or not one.on():
            return
        gone = [g for g in one.missing() if g["why"] == "restart"]
        one.offered = one.login
        one.save()
        if not gone or self.skills.clocks.can_wait(self.offer_open_now):
            return
        self.offer_open_now()

    def offer_open_now(self) -> None:
        gone = [g for g in self.skills.open_.missing() if g["why"] == "restart"]
        if gone:
            names = list(dict.fromkeys(windows.called(g["exe"]) for g in gone))
            what = ", ".join(names[:-1]) + f" and {names[-1]}" if 1 < len(names) < 5 else f"{', '.join(names[:3])} and more" if len(names) > 1 else names[0]
            self.talk.words("Put back what you had open?", f"Before the restart: {len(gone)} window{'s' * (len(gone) > 1)}, in {what}.", [("Show me", lambda m: self.show_back(m)), ("Not now", lambda m: m.put())], reply=True, mood="ask", seconds=2, life=45)

    def do_putback(self, ask, said: str) -> None:
        if self.skills.likes.get("past", True) is False:
            return self.skills.showing.not_kept(said)
        bare = not ask.what
        if bare and self.skills.undos.all and not any(g["why"] == "restart" for g in self.skills.open_.missing()):
            return self.skills.undo.do_undo(type(ask)("undo", ""), said)  # "put everything back", after something he did himself
        self.show_back(None, said)

    def show_back(self, m=None, said: str = "") -> None:
        def work(job):
            self.skills.open_.take(self.skills.open_.windows())
            gone = self.skills.open_.missing()
            restart = [g for g in gone if g["why"] == "restart"]
            if not restart:
                gone = [g for g in gone if g["why"] == "closed" and time.time() - g["went"] < 4 * 3600]
            else:
                gone = restart
            if not gone:
                raise Final("Everything is still open", "I know of nothing that was open and isn't any more.")
            rows, lost = plan(gone, lambda: not job.going)
            here = [u for w in self.skills.open_.now for _, u in w.get("tabs", []) if u] + [w["url"] for w in self.skills.open_.now if w["url"]]
            rows = [r for r in rows if r["way"] != "page" or not any(windows.same_page(r["what"], u) for u in here)]
            if not rows and not lost:
                raise Final("Everything is open again already")
            return rows, lost, bool(restart)

        def done(m, got):
            rows, lost, restart = got
            note = "Not possible: " + "; ".join(f"“{n[:40]}”, {why}" for n, why in lost[:3]) + (f"; and {len(lost) - 3} more" if len(lost) > 3 else "") + "." if lost else ""
            if not rows:
                return m.say("I can't bring that back", note, said=said, reply=True, mood="fail", life=12)
            heads = list(dict.fromkeys(windows.called(r["w"]["exe"]) for r in rows))
            note = " ".join(filter(None, ("What you hadn't saved can be gone." if any(r["way"] == "file" for r in rows) else "", note)))
            rows.sort(key=lambda r: heads.index(windows.called(r["w"]["exe"])))
            old = [i for i, r in enumerate(rows) if not restart and time.time() - r["w"]["went"] > 900]  # you closed that yourself a while ago
            shape = shapes.Choose("You had this open", [(heads.index(windows.called(r["w"]["exe"])), r["name"][:90], None, r["small"]) for r in rows], [(h, "") for h in heads], note=note, said=lambda one: f"{len(one.on)} of {len(rows)}, from {'before the restart' if restart else 'the last hours'}", off=old)
            m.say("You had this open", "", [("Open them", lambda m: self.bring_back([rows[i] for i in shape.on], m)), ("Leave it", lambda m: m.put())], said=said, reply=True, shape=shape, mood="present", seconds=2)
        self.jobs.go("Looking at what you had open", work, done, said, m)

    def bring_back(self, rows: list, m) -> None:
        if not rows:
            return m.put()
        groups: dict = {}
        for r in rows:  # the pages of one window go in one window again
            groups.setdefault((r["w"].get("hwnd"), r["w"]["exe"]) if r["way"] == "page" else (r["what"], r["w"]["exe"]), []).append(r)

        def work(job):
            before, waits, bad = set(desk.all_windows()), [], []
            for n, some in enumerate(groups.values(), 1):
                if not job.going:
                    break
                job.tell(f"{n} of {len(groups)}: {some[0]['name'][:40]}")
                try:
                    start(some[0]["w"]["exe"], some)
                    waits.append(some)
                except OSError as e:
                    print("Could not open that again:", repr(e)[:160], flush=True)
                    bad.append(some[0]["name"])
                job.over.wait(.35)
            until, there = time.monotonic() + 20, []
            while waits and job.going and time.monotonic() < until:
                new = [h for h in desk.all_windows() if h not in before]
                for some in list(waits):
                    w, stems = some[0]["w"], [stem for r in some if (stem := os.path.splitext(r["name"])[0].casefold())]
                    alone = not any(o is not some and o[0]["w"]["exe"].casefold() == w["exe"].casefold() for o in waits)
                    mine = [h for h in new if windows.program(h).casefold() == w["exe"].casefold() or windows.short(w["exe"]) == "explorer" and at.class_of(h) == "CabinetWClass"]
                    hit = next((h for h in mine if any(stem in windows.title(h).casefold() for stem in stems)), 0)
                    if not hit and mine and (alone and some[0]["way"] != "file" or time.monotonic() > until - 12):  # a new window has no name yet: with two on their way he waits until they have
                        hit = mine[0]
                    if hit:
                        job.over.wait(.4)  # it sets its own size first
                        desk.put_back((hit, w["how"], w["box"]))
                        before.add(hit)
                        new.remove(hit)
                        waits.remove(some)
                        there.append(some)
                job.over.wait(.25)
            self.skills.open_.restored([some[0]["w"] for some in groups.values() if some[0]["name"] not in bad])
            return bad, [some[0]["name"] for some in waits], len(rows) - sum(len(s) for s in groups.values() if s[0]["name"] in bad)

        def done(m, got):
            bad, slow, n = got
            text = "\n".join(filter(None, (bad and f"I couldn't open {', '.join(b[:40] for b in bad[:3])}.", slow and f"I didn't see {', '.join(b[:40] for b in slow[:3])} appear: it may have come as a tab, or still be on its way.")))
            m.say(f"{n} thing{'s' * (n != 1)} back" if n else "I couldn't open them", text, life=0 if text else 7, reply=True, mood="done" if n else "fail", seconds=1.6)
        self.jobs.go("Opening them", work, done, "", m)
