"""“Tell me when …”: he keeps an eye on something and calls you when it is there or done.

What he can watch: a window that is busy, a program until it closes, a file that comes, a page that changes, words that come or go on it,
and a figure on it. All of that he looks at himself, in a quiet thread; Claude is only asked once, and only when your words don't say it
plainly. A public page he fetches again himself, every five minutes, as anybody could: nobody is signed in and nothing of you goes along.
A page that he can't fetch he only sees while its tab is in front, and then he says so. What he watches is in local/waits.json."""

from __future__ import annotations

import hashlib
import ipaddress
import math
import os
import re
import socket
import threading
import time
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from PyQt6.QtCore import QThread, pyqtSignal

import apps
import ask as claude_asks
import at
import claude
import desk
import page
import pc
import shapes
import store
import when
import windows
from jobs import Final, Trouble
from meant import settled
from page import flat
from whatif import numbers_in
from wrong import PROMPT
from parts import Part

EVERY = {"closed": 3, "busy": 3, "file": 3, "window": 12, "web": 300, "again": 20}
LASTS = {"closed": 2, "busy": 2, "file": 7, "download": 2}  # days; 14 for a page
MOST, CALM, HARD, TURN = 12, 20.0, 3.0, 1.0  # things at a time; so long it has to be quiet before he calls it done; percent of one core that counts as work; seconds between two rounds
MONEY = r"(?:€|\$|£|₹|Rs\.?|USD|EUR|LKR)"
FIGURE = re.compile(rf"(?:-\s?)?(?:{MONEY}\s?)?-?(?<![\d.,])(?:\d{{1,3}}(?:[ \u00a0]\d{{3}})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,]\d+)*)(?:\s?(?:%|°[CF]?|{MONEY}))?", re.I)
ASKS = ('{"kind":"closed|busy|file|word|gone|figure|page|none","name":"what is watched, max 6 words","program":"","file":"","word":"","before":"","now":0,"way":"under|over|changes","number":0,"why":""}\n'
        "The user wants to be told when something happens. A small program will watch it for them, by simple means only. Say which of these it is:\n"
        "closed: a program closes; program: its name. busy: the window in front, or program, is working on something and will be done. file: a new file comes in a folder; file: words of its name or its kind like pdf, or empty for any.\n"
        "word: words that are not on the page now will stand there; word: exactly those words, as short as is safe, as the page itself would write them. gone: words that stand on it now will be gone (Sold out, Loading, In progress); word: copied EXACTLY from THE PAGE. "
        "figure: a number on the page gets under or over something, or changes; before: the 2 to 6 words that stand right before that number on THE PAGE, copied EXACTLY; now: the number as it is; way and number: what they wait for. page: anything on it changes.\n"
        "none: it can't be seen in a window, a page, a folder or a program on this PC, like a delivery, a person or the weather, or it is a moment in time; why: one short sentence that says so. Never pick something that only looks like it.")


# places that are yours alone, or where only going there does something: those he never fetches
YOURS = re.compile(r"^(?:[\w-]+\.)*(?:web|e|i)?-?(?:mail|webmail|inbox|outlook|office|teams|accounts?|login|signin|auth|sso|id|my|mijn|portal|secure|banking|bank|pay|wallet|docs|drive|sheets|calendar|keep|photos|cloud|icloud|onedrive|chat|messages|messenger|whatsapp|discord|slack|app|admin|dashboard|claude|chatgpt|canvas|moodle)\.", re.I)
DOES = re.compile(r"(?:^|[/_.-])(?:u|me|my|mine|mijn|accounts?|profile|inbox|messages?|chats?|settings|preferences|login|log-?in|log-?out|sign-?(?:in|out|up)|auth|oauth|sso|cart|basket|bag|checkout|pay(?:ment)?s?|orders?|admin|dashboard|edit|confirm|verify|activate|unsubscribe|reset|invite|join|share|shared|token|session|delete|remove|download)(?=$|[/_.-])", re.I)


def anybodys(url: str) -> bool:
    """A page that anybody can see, as far as its address tells. In doubt it isn't."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if not page.public(url) or parts.username or parts.port not in (None, 80, 443) or YOURS.search(f"{parts.hostname}.") and not re.fullmatch(r"(?:www\.)?[\w-]+\.[a-z.]{2,6}", parts.hostname) or DOES.search(parts.path):
        return False
    odd = re.findall(r"[A-Za-z0-9_-]{20,}", f"{parts.path} {parts.query}")  # a link that only you were given has a long string of letters and figures in it
    return len(parts.query) < 120 and not any(re.search(r"\d", o) and re.search(r"[A-Z]", o) and re.search(r"[a-z]", o) or re.search(r"[0-9a-f]{20,}", o) for o in odd)


def born(hwnd: int) -> tuple[int, int]:
    """The process of that window and when it began: a number alone is used again."""
    try:
        pid = pc._owner(hwnd)
        one = pc.processes().get(pid)
        return (pid, one.born) if one else (pid, 0)
    except Exception:  # the window goes while he looks
        return 0, 0


def still(one: dict) -> bool:
    """That window is there, and is still of that program: Windows gives the number of a closed one to another."""
    return bool(windows.user32.IsWindow(one["hwnd"])) and windows.program(one["hwnd"]).casefold() == one["exe"].casefold()


def fetched(url: str, going=lambda: True, transport=None) -> str:
    """The words of a public page, as somebody sees them who is not signed in."""
    import httpx
    from oldpages import words_of
    end = time.monotonic() + 25
    with httpx.Client(timeout=httpx.Timeout(12, connect=6), follow_redirects=False, trust_env=False, transport=transport, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html", "Accept-Language": "en"}) as web:
        for _ in range(6):
            if not anybodys(url):  # also after being sent on: never something in your own network
                raise ValueError("not a public page")
            if not transport and not all(ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in socket.getaddrinfo(urlsplit(url).hostname, None)):
                raise ValueError("in your own network")
            with web.stream("GET", url) as reply:
                if reply.is_redirect:
                    url = str(reply.next_request.url) if reply.next_request else ""
                    continue
                reply.raise_for_status()
                data = bytearray()
                for block in reply.iter_bytes():
                    data += block
                    if len(data) > 4_000_000 or time.monotonic() > end or not going():
                        raise ValueError("too long")
                try:
                    return words_of(bytes(data).decode(reply.encoding or "utf-8", "replace"))
                except LookupError:
                    return words_of(bytes(data).decode("utf-8", "replace"))
    raise ValueError("sent round and round")


# --- in the words of a page --------------------------------------------------------------------------------------------------------------
def lines_of(text: str) -> dict[str, str]:
    """Each line that says something, by a short mark of it: figures that tick along (a clock, a count) don't make it another one."""
    out = {}
    for line in text.split("\n"):
        line = " ".join(line.split())
        if len(re.findall(r"[^\W\d_]{2,}", line)) >= 3:
            out[hashlib.md5(re.sub(r"\d+", "#", line.casefold()).encode()).hexdigest()[:10]] = line
    return out


def holds(text: str, words: str) -> bool:
    return bool(re.search(rf"(?<!\w){r'\W+'.join(map(re.escape, re.findall(r'\w+', words.casefold())))}(?!\w)", text.casefold())) if re.search(r"\w", words) else words in text


def figures_after(text: str, before: str) -> list[tuple[set, str]]:
    """Each figure that stands right after those words: (what it can mean, how it is written). 1,299 can be a thousand and can be a little over one."""
    small, where = flat(text)
    want, out, start = flat(before)[0], [], 0
    while want and (i := small.find(want, start)) >= 0:
        start = i + 1
        end = where[i + len(want) - 1] + 1
        m = FIGURE.search(text[end:end + 60])
        if m and len(re.findall(r"\w{3,}", text[end:end + m.start()])) < 2:
            sign = -1 if "-" in m[0] else 1
            if values := {sign * v for v in numbers_in(m[0])}:
                out.append((values, " ".join(m[0].split())))
    return out


def nearest(values: set, was: float) -> float:
    """What a figure most likely is, seen from what it was: from 1299 on, 1,199 is no 1.199."""
    return min(values, key=lambda v: abs(math.log((abs(v) + 1e-9) / (abs(was) + 1e-9))) + abs(v - was) * 1e-12)


def there(way: str, number: float, was: float, now: float) -> bool:
    return now < number if way == "under" else now > number if way == "over" else abs(now - was) > 1e-9


# --- in a window -----------------------------------------------------------------------------------------------------------------------------
def last_line(hwnd: int) -> str | None:
    """The last line of a terminal. None: it doesn't tell."""
    try:
        found = page.main_part(hwnd)
        return next((line for line in reversed(found[1].DocumentRange.GetText(-1).replace("\r", "\n").split("\n")) if line.strip()), "") if found else None
    except (page.ui_error(), OSError, ValueError):
        return None


def free(line: str | None) -> bool:
    """That is a terminal that waits for a command. A line there goes on in spaces to the edge of the window."""
    return line is not None and any(PROMPT.fullmatch(line.rstrip() + end) for end in ("", " "))


def bars(hwnd: int) -> list[float]:
    """How far each progress bar in that window is, in percent; -1 for one that only shows that it is busy."""
    try:
        auto, ui = windows.uia()
        found, out = auto.ElementFromHandle(hwnd).FindAll(4, auto.CreatePropertyCondition(30003, 50012)), []
        for one in map(found.GetElement, range(min(found.Length, 20))):
            r = one.CurrentBoundingRectangle
            if one.CurrentIsOffscreen or r.right - r.left < 30:
                continue
            low, high, v = (one.GetCurrentPropertyValue(n) for n in (30049, 30050, 30047))
            out.append(100 * (v - low) / (high - low) if isinstance(v, (int, float)) and isinstance(high, (int, float)) and high > low else -1.0)
        return out
    except (page.ui_error(), OSError, ValueError, TypeError, AttributeError):
        return []


def percent(title: str) -> int | None:
    m = re.search(r"(?<![\d.,])(\d{1,3})(?:[.,]\d+)?\s?%", title)
    return int(m[1]) if m and int(m[1]) <= 100 else None


def used(pid: int) -> tuple[float, float] | None:
    """How much that program and all it started have worked, in seconds, and when that was."""
    all_ = pc.processes()
    if pid not in all_:
        return None
    return sum(all_[p].used for p in pc.family(all_, pid) if p in all_) / 1e7, time.monotonic()


def way_to_see(hwnd: int, wait) -> str:
    """How he can see that this window is done: at its prompt, in its title, by a bar, or by how hard it works. "" when there is nothing to go by."""
    exe = windows.short(windows.program(hwnd))
    if at.class_of(hwnd) in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow"):
        line = last_line(hwnd)
        return "free" if free(line) else "prompt" if line is not None else ""
    if (n := percent(windows.title(hwnd))) is not None and n < 100:
        return "title"
    if any(-1 < b < 99.5 for b in bars(hwnd)):
        return "bar"
    if exe in windows.BROWSERS:
        return ""
    pid, _ = born(hwnd)
    one = used(pid)
    wait(1.6)
    two = used(pid)
    return "work" if one and two and 100 * (two[0] - one[0]) / max(.1, two[1] - one[1]) > 25 else ""


class Looker(QThread):
    """Looks at each of them when it is time. No window and no page is ever touched."""
    news = pyqtSignal(object, str, bool, str)  # which, how it stands, whether it is there, what there is to say

    def __init__(self) -> None:
        super().__init__()
        self.all, self.alive, self.wake, self.next, self.seen = [], True, threading.Event(), {}, {}

    def run(self) -> None:
        try:
            while self.alive:
                self.wake.wait(TURN if self.all else 30.0)
                self.wake.clear()
                for one in list(self.all):
                    if not self.alive:
                        break
                    if time.monotonic() >= self.next.get(one["id"], 0):
                        self.turn(one)
        finally:
            windows.let_go()

    def turn(self, one: dict) -> None:
        self.next[one["id"]] = time.monotonic() + EVERY.get(one.get("mode"), EVERY.get(one["kind"], 12))
        try:
            state, done, say = getattr(self, f"see_{'text' if one['kind'] in ('word', 'gone', 'figure', 'page') else one['kind']}")(one, self.seen.setdefault(one["id"], {}))
        except Exception as e:
            print("Could not look at that now:", one["kind"], repr(e)[:160], flush=True)
            state, done, say = "I can't see it at the moment", False, ""
        self.news.emit(one["id"], state, done, say)

    def see_closed(self, one: dict, had: dict) -> tuple:
        if any(windows.program(h).casefold() == one["exe"].casefold() for h in desk.all_windows()):
            had["gone"] = 0
            return "still open", False, ""
        had["gone"] = had.get("gone", 0) + 1  # between two of its windows there can be none for a moment
        return "just closed", had["gone"] > 1, "All its windows are closed."

    def see_busy(self, one: dict, had: dict) -> tuple:
        hwnd, how = one["hwnd"], one["mode"]
        if not still(one):
            return "closed", True, "Its window is gone."
        if how == "prompt":
            line = last_line(hwnd)
            if line is None:
                return "I can't read it at the moment", False, ""
            calm = free(line)
            had["calm"] = had.get("calm", 0) + 1 if calm else 0
            return "busy", had["calm"] > 1, "It waits for a new command."
        if how in ("title", "bar"):
            now = percent(windows.title(hwnd)) if how == "title" else max((b for b in bars(hwnd) if b >= 0), default=None)
            over = now is None or now >= 99.5
            had["calm"] = had.get("calm", 0) + 1 if over else 0
            return f"at {now:.0f}%" if now is not None else "nearly there", had["calm"] > 2, "It went to the end." if now is not None else "It no longer shows how far it is."
        now, was = used(one["pid"]), had.get("used")
        if not now:
            return "closed", True, "The program has ended."
        had["used"] = now
        hard = 100 * (now[0] - was[0]) / max(.1, now[1] - was[1]) if was else 100
        had["since"] = had.get("since") or now[1] if hard < HARD else 0
        return "works hard" if hard >= HARD else "gets quiet", bool(had["since"]) and now[1] - had["since"] > CALM, "It has stopped working hard, so it is most likely done."

    def see_file(self, one: dict, had: dict) -> tuple:
        try:
            now = {e.path: (e.stat().st_size, e.stat().st_mtime) for e in os.scandir(one["folder"]) if e.is_file() and fits(e.name, one["like"])}
        except OSError:
            return "I can't get into that folder now", False, ""
        for path, (size, at_) in sorted(now.items(), key=lambda i: -i[1][1]):
            if path in one["known"] or path.lower().endswith(at.PARTIAL) or os.path.basename(path).startswith(("~$", ".")):
                continue
            if had.get(path) == size and size:  # it no longer grows
                one["found"] = path
                return "there", True, ""
            had[path] = size
        return "not there yet", False, ""

    def see_text(self, one: dict, had: dict) -> tuple:
        if one["mode"] == "web":
            try:
                text = fetched(one["url"], lambda: self.alive)
            except Exception as e:
                print("The page did not come:", type(e).__name__, flush=True)
                had["bad"] = had.get("bad", 0) + 1
                return "I can't reach the page at the moment" if had["bad"] > 1 else one.get("state", ""), False, ""
            had["bad"] = 0
        else:
            hwnd = one["hwnd"]
            if not still(one):
                return "closed", True, "I lost sight of it: its window is closed."
            here = windows.same_page(windows.clean(windows.address(hwnd)), one["url"]) if one["url"] else windows.subject(windows.title(hwnd), one["exe"]) == one["subject"]
            if not here or desk.small(hwnd):
                return "waits until you have it in front again", False, ""
            found = page.main_part(hwnd)
            text = found[1].DocumentRange.GetText(200_000) if found else ""
        return judge(one, had, text)


def judge(one: dict, had: dict, text: str) -> tuple:
    """What the words of the page say about it. Something has to be so twice in a row: a page can be half there."""
    if len(text.strip()) < 40:
        return "the page is empty at the moment", False, ""
    kind, say = one["kind"], ""
    if kind in ("word", "gone"):
        so = holds(text, one["word"]) == (kind == "word")
        state = "not there yet" if kind == "word" else "still there"
        say = f"“{one['word']}” {'stands there now' if kind == 'word' else 'is gone'}."
    elif kind == "figure":
        got = figures_after(text, one["before"])
        if not got:
            return "I don't see that figure at the moment", False, ""
        so, state, say = there(one["way"], one["number"], one["was"], nearest(got[0][0], one["was"])), f"now {got[0][1]}", f"It is {got[0][1]} now."
    else:
        now = lines_of(text)
        new = [line for key, line in now.items() if key not in one["known"]]
        gone = sum(key not in now for key in one["known"])
        so, state = bool(new) or gone > max(2, len(one["known"]) * .1), "the same"
        say = f"New: “{new[0][:140]}”" + (f" and {len(new) - 1} more" if len(new) > 1 else "") if new else "Something was taken off it."
    had["so"] = had.get("so", 0) + 1 if so else 0
    if so and had["so"] < 2 and one["mode"] == "web":
        one["soon"] = True  # so he looks again in a moment instead of in five minutes
    return state, had["so"] > 1, say


def fits(name: str, like: str) -> bool:
    kinds = {"pdf", "docx", "xlsx", "pptx", "zip", "jpg", "png", "mp4", "mp3", "csv", "txt"}
    words = [w for w in re.findall(r"\w+", like.casefold()) if w not in ("file", "new", "a", "an", "the", "called", "named", "any")]
    base, end = os.path.splitext(name.casefold())
    return all(end == f".{w}" if w in kinds else w in f"{base}{end}" for w in words)


class TellMe(Part):
    """Part of Skills. Each is {"id", "kind", "name", "made", "until", "state", "mode", …}."""
    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.watched = []  # what he keeps an eye on

    sentry, watched = None, ()

    def load_waits(self) -> None:
        """At his start: what can still be watched goes on, and of the rest he says that it can't."""
        all_ = store.read(self.skills.folder / "waits.json", [], lambda got: [w for w in got if isinstance(w, dict) and {"id", "kind", "name", "made", "until", "mode"} <= w.keys()][:MOST])
        lost, self.watched = [], []
        for w in all_:
            if w["kind"] == "download":
                left = [p for p in w.get("paths", []) if os.path.exists(p)]
                if left:
                    self.skills.handy.watch_downloads(left, None, "")
                else:
                    lost.append(w)
                continue
            here = w["kind"] == "file" or w["mode"] == "web" or (any(windows.program(h).casefold() == w["exe"].casefold() for h in desk.all_windows()) if w["kind"] == "closed" else still(w))
            (self.watched if here else lost).append(w)
        self.look_out()
        self.keep_waits()
        if lost:
            names = ", ".join(w["name"] for w in lost[:3]) + (f" and {len(lost) - 3} more" if len(lost) > 3 else "")
            tell = lambda: self.talk.words("I lost sight of something", f"I was off for a while, and can't watch this any more: {names}.", [("Got it", lambda m: m.put())], reply=True, mood="present")
            self.skills.clocks.can_wait(tell) or tell()

    def new_number(self) -> int:
        """Never one that was there before: what he saw of that one says nothing about this one."""
        return max([time.time_ns() // 1000, *(w["id"] + 1 for w in self.watched)])

    def look_out(self) -> None:
        """The thread runs only when there is something to look at."""
        mine = [w for w in self.watched if w["kind"] != "download"]
        if mine and not self.sentry:
            self.sentry = Looker()
            self.sentry.news.connect(self.heard_of)
            self.sentry.start(QThread.Priority.LowPriority)
        if self.sentry:
            here = {w["id"] for w in mine}
            for had in (self.sentry.next, self.sentry.seen):
                for number in [n for n in list(had) if n not in here]:
                    had.pop(number, None)
            self.sentry.all = mine
            self.sentry.wake.set()

    def end_waits(self) -> None:
        if self.sentry:
            self.sentry.alive = False
            self.sentry.wake.set()
            self.sentry.wait(4000)

    def keep_waits(self) -> None:
        store.soon(self.skills.folder / "waits.json", [{k: v for k, v in list(w.items()) if k not in ("job", "soon")} for w in self.watched])

    # --- what you mean ----------------------------------------------------------------------------------------------------------------------
    def do_tellwhen(self, ask, said: str) -> None:
        what = re.sub(r"^(?:that |the moment )", "", ask.what.strip(" .?!"))
        what = "this page changes" if re.fullmatch(r"(?:this|the)(?: web ?)? ?(?:page|site|website)", what, re.I) else what
        clock = re.sub(r"^it(?:.s| is) ", "", when.figures(what.casefold()))
        clock = re.sub(r"^(\d{1,2})[. ](\d\d)\b", r"\1:\2", clock)
        if re.fullmatch(r"\d{1,2}(?:[:.]\d\d)?(?: ?(?:am|pm|o'?clock))?|(?:half|quarter|\d+) (?:past|to) \d+|noon|midnight", clock) and when.read(f"at {clock}"):
            return self.skills.clocks.do_timer(replace(ask, do="timer", what=f"at {clock}"), said)
        if len(self.watched) >= MOST:
            return self.talk.words("I have my eyes full", f"I watch {MOST} things already. Stop one first.", [("Show them", lambda m: (m.put(), self.do_waits(None, "")))], said=said, reply=True, mood="fail", life=9)
        hwnd, spot = self.skills.in_front(), next(iter(self.skills.handy.places()), None)

        def work(job):
            return self.what_to_watch(what, said, hwnd, spot, job)

        def done(m, one):
            if one["kind"] == "download":
                return self.skills.handy.watch_downloads(one["paths"], m, said)
            now = time.time()
            one.update(id=self.new_number(), made=now, until=now + 86400 * LASTS.get(one["kind"], 14), said=said)
            self.watched.append(one)
            self.keep_waits()
            self.look_out()
            how = one.pop("how", "")
            m.say(f"I'll tell you: {one['name']}", how, [("Stop it", lambda m: self.stop_wait(one["id"], m)), *([("What else?", lambda m: (m.put(), self.do_waits(None, "")))] if len(self.watched) > 1 else [])], life=11, said=said, reply=True, mood="done", seconds=1.6)
        self.jobs.go("Finding out what to watch", work, done, said)

    def what_to_watch(self, what: str, said: str, hwnd: int, spot, job) -> dict:
        """In a job. By your words when they are plain, else Claude says which kind it is; what he then can't see for himself he doesn't watch."""
        low = when.figures(what.casefold())
        exe, title = (windows.program(hwnd), windows.title(hwnd)) if hwnd else ("", "")
        if hwnd and windows.private(title, exe):
            raise Final("I leave this window alone", "It is a private window or a password program.")
        if m := re.fullmatch(r"(?:the |my )?(.+?) (?:closes|is closed|has closed|(?:has )?(?:quit|quits|exits|exited|ended|ends|stops running|is gone|crashes|shuts down))", low):
            return self.till_closed(m[1], hwnd)
        if re.fullmatch(r"(?:this|the|that|it|something|anything)(?: \w+)?(?: on (?:this|the|it)(?: \w+)?)? (?:changes|is (?:changed|updated|different)|gets updated|has changed|updates)", low) and not re.search(r"price|number|figure|amount|score|count", low):
            return self.on_page({"kind": "page", "name": ""}, hwnd, spot, job)
        if m := re.fullmatch(r"(?:(?:there is |i get |i have )?(?:a |the )?(?:new )?(.*?)(?:file|pdf|picture|photo|scan|document|video|recording)s? ?(.*?)) ?(?:is there|appears|arrives|comes?(?: in)?|lands|shows up|is (?:made|saved|in))?(?: in (?:this|the|my) (?P<where>.+?)(?: folder)?| here)?", low):
            if re.search(r"\b(?:appears|arrives|comes?|lands|shows up|is there|is made|is saved|new)\b", low):
                kind = next((k for k in ("pdf", "photo", "picture", "scan", "video") if k in low.split(" in ")[0]), "")
                name = re.search(r"\b(?:called|named) ([\w .-]+?)(?: (?:is|appears|arrives|comes|lands|shows).*)?$", low.split(" in ")[0])
                return self.till_file(name[1] if name else "pdf" if kind == "pdf" else "", m["where"] or "", hwnd)
        if m := re.fullmatch(r"(?:it|this|this page|the page|that) (?:says|shows|has|reads) [“\"']?(.+?)[”\"']?", what, re.I):
            return self.on_page({"kind": "word", "word": m[1], "name": ""}, hwnd, spot, job)
        ready = re.fullmatch(r"(.+?)(?:'s|'re| is| are| has| have)? (?:all )?(?:been )?(?:done|finished|finishes|ready|complete|completed|completes|over|through|stops|stopped)(?: \w+ing)?(?: with .+)?", low)
        if ready:
            named = self.skills.clocks.windows_called(re.sub(r"^(?:the|my|this|that) ", "", ready[1])) if not re.fullmatch(r"(?:it|this|that|they|everything|.*\b(?:command|build|export|render|install|installation|upload|copy|script|test|tests|update|program|download|downloads))", ready[1]) else []
            target = named[0][0] if named else hwnd
            if target and (one := self.till_done(target, job)):
                return one
            if coming := at.coming_in(at.download_folders()):
                return {"kind": "download", "paths": coming}
        return self.ask_what(what, said, hwnd, spot, job)

    def ask_what(self, what: str, said: str, hwnd: int, spot, job) -> dict:
        got, text = None, ""
        if hwnd:
            try:
                got = settled(page.read(hwnd, job, point=spot), said)
                text = got.chosen or got.text
            except (Trouble, Final):
                pass
        open_ = ", ".join(dict.fromkeys(windows.of(h) for h in desk.all_windows()[:12] if not windows.private(windows.title(h), windows.program(h))))
        words = f"THEY WANT TO BE TOLD WHEN: {what}\nThey said: {said}\nWindow in front: {windows.of(hwnd) if hwnd else 'none'}, “{got.title if got else ''}”\nOther programs: {open_}" + (f"\n{'They point at: ' + got.pointed[:300] if got and got.pointed else ''}\n\nTHE PAGE:\n{text[:7000]}" if text else "")
        told = claude.shaped(claude_asks.RULES + ASKS, words, "What to watch", job, seconds=60)
        kind, name = told.get("kind"), claude_asks.words(told.get("name"), 60) or what[:60]
        if kind == "closed":
            return self.till_closed(str(told.get("program") or ""), hwnd)
        if kind == "busy":
            named = self.skills.clocks.windows_called(str(told["program"])) if told.get("program") else []
            if (target := named[0][0] if named else hwnd) and (one := self.till_done(target, job)):
                return {**one, "name": name}
            raise Final("I can't see when that is done", "It shows no percentage and no bar, and it isn't working hard either. I can tell you when its window closes, or when certain words appear.")
        if kind == "file":
            return self.till_file(str(told.get("file") or ""), "", hwnd)
        if kind in ("word", "gone", "figure", "page") and hwnd:
            one = {"kind": kind, "name": name, "word": " ".join(str(told.get("word") or "").split())[:120]}
            if kind == "figure":
                try:
                    one.update(before=" ".join(str(told.get("before") or "").split())[:120], was=float(told.get("now")), way=told.get("way") if told.get("way") in ("under", "over") else "changes", number=float(told.get("number") or 0))
                    if one["way"] != "changes" and not any(abs(v - one["number"]) < 1e-9 for v in numbers_in(name)):  # what he waits for belongs in its name
                        one["name"] = f"{name} {one['way']} {one['number']:g}"
                except (TypeError, ValueError):
                    raise Final("I can't find that figure", "Select it on the page, and ask me again.") from None
            return self.on_page(one, hwnd, spot, job, got)
        raise Final("That I can't watch", claude_asks.words(told.get("why"), 200) or "I only see what is on this PC: a window, a page, a folder or a program.")

    # --- one of each kind ----------------------------------------------------------------------------------------------------------------------
    def till_closed(self, name: str, hwnd: int) -> dict:
        name = re.sub(r"^(?:the|my) | (?:app|program|window)$", "", name.strip())
        if re.fullmatch(r"(?:it|this|that|this (?:window|program|app)|)", name):
            hit = hwnd
        else:
            hit = next(iter([h for h, *_ in self.skills.clocks.windows_called(name)]), 0)
        if not hit:
            raise Final(f"{name[:1].upper() + name[1:]} isn't open", "I see no window of it, so there is nothing to wait for.") if name else Final("There is no window in front")
        called = windows.of(hit)
        return {"kind": "closed", "mode": "closed", "name": f"{called} closes", "exe": windows.program(hit), "hwnd": hit, "how": ""}

    def till_done(self, hwnd: int, job) -> dict | None:
        how, called = way_to_see(hwnd, job.over.wait), windows.of(hwnd)
        if how == "free":
            raise Final("Nothing is running there", f"{called} waits for a command already.")
        if not how:
            return None
        pid, _ = born(hwnd)
        subject = windows.subject(windows.title(hwnd), windows.program(hwnd))[:50]
        say = {"prompt": "I look whether it asks for a new command.", "title": f"I go by the percentage in its title: {percent(windows.title(hwnd))}% now.", "bar": "I go by its progress bar.",
               "work": f"It doesn't show how far it is, so I go by how hard it works: {CALM:.0f} seconds of rest counts as done."}[how]
        return {"kind": "busy", "mode": how, "name": f"{called} is done", "exe": windows.program(hwnd), "hwnd": hwnd, "pid": pid, "subject": subject, "how": say}

    def till_file(self, like: str, where: str, hwnd: int) -> dict:
        folder = ""
        if where:
            hit = apps.folder(where) or {}
            folder = str(Path.home() / where.capitalize()) if where in ("downloads", "documents", "pictures", "desktop", "videos", "music") else apps.folder_called(where)
            folder = folder if os.path.isdir(folder) else str(hit.get("path") or "")
            if where == "downloads" and (some := at.download_folders()):
                folder = some[0]
        elif hwnd and at.class_of(hwnd) in ("CabinetWClass", "ExploreWClass"):
            folder = at.folder_in(hwnd)
        folder = folder or (at.download_folders() or [""])[0]
        if not folder or not os.path.isdir(folder):
            raise Final("I don't know which folder", "Open it, and ask me again.")
        known = [e.path for e in os.scandir(folder) if e.is_file()]
        what = f"a file with “{like}”" if like and like != "pdf" else "a PDF" if like else "a new file"
        return {"kind": "file", "mode": "file", "name": f"{what} comes in {os.path.basename(folder) or folder}", "folder": folder, "like": like, "known": known, "how": ""}

    def on_page(self, one: dict, hwnd: int, spot, job, got=None) -> dict:
        """What he waits for has to be true now, or untrue, as the case may be: else he would call you at once, or never."""
        if not hwnd:
            raise Final("There is no window in front", "Click the page you mean, and ask again.")
        got = got or page.read(hwnd, job, point=spot)
        if got.pictured:
            raise Final("I can't watch this window", "It is a picture to me: there are no words in it that I could look at every time.")
        text, kind = got.body or got.text, one["kind"]
        if kind in ("word", "gone"):
            if len(one["word"]) < 2:
                raise Final("I don't know which words to look for", "Say it like this: tell me when it says “In stock”.")
            if holds(text, one["word"]) == (kind == "word"):
                raise Final(f"“{one['word']}” {'stands there already' if kind == 'word' else 'does not stand there now'}")
        elif kind == "figure":
            all_ = figures_after(text, one["before"])
            hit = [written for values, written in all_ if any(abs(v - one["was"]) < 1e-9 for v in values)]
            if not hit:
                raise Final("I can't find that figure on the page", "Select it, and ask me again.")
            if hit[0] != all_[0][1]:  # those words stand there more than once, and the first is another one
                raise Final("I can't tell that figure from the others", "The same words stand before several of them.")
            if one["way"] != "changes" and there(one["way"], one["number"], one["was"], one["was"]):
                raise Final(f"It is {hit[0]} already", "So there is nothing to wait for.")
        if not one["name"]:  # with the name of the page: in the list there can be more of them
            it = got.subject[:36].rstrip() + "…" * (len(got.subject) > 36) or windows.of(hwnd)
            one["name"] = f"{it} changes" if kind == "page" else f"{it} says “{one['word'][:40]}”"
        url = windows.clean(got.url)
        one.update(url=url, hwnd=hwnd, exe=got.exe, subject=got.subject, mode="window", known=list(lines_of(text)))
        public = anybodys(got.url) and windows.clean(got.url).rstrip("/") == got.url.split("#")[0].rstrip("/")
        if public:
            job.tell("Trying whether I can fetch it myself")
            try:
                web = fetched(url, lambda: job.going)
                mine, theirs = lines_of(text), lines_of(web)
                alike = sum(k in theirs for k in mine) >= .4 * max(1, len(mine))
                if alike and (kind == "page" or kind == "figure" and (f := figures_after(web, one["before"])) and abs(nearest(f[0][0], one["was"]) - one["was"]) < 1e-9 or kind in ("word", "gone") and holds(web, one["word"]) == (kind == "gone")):
                    one["mode"] = "web"
                    if kind == "page":
                        job.over.wait(3)
                        again = lines_of(fetched(url, lambda: job.going))
                        one["known"] = list({**theirs, **again})
                        if len(set(theirs) ^ set(again)) > max(3, len(theirs) * .15):
                            raise Final("This page is different every time", "It would call you for nothing. Tell me which words or which figure to look for.")
            except Final:
                raise
            except Exception as e:
                print("That page can't be fetched:", type(e).__name__, flush=True)
        now = f"It is {hit[0]} now. " if kind == "figure" else ""
        one["how"] = now + ("I fetch the page every 5 minutes, so you can close it. That goes on for two weeks at most." if one["mode"] == "web" else "I can't fetch this page by myself. I only see it while it is in front, and only what it shows without being loaded again." if url else "I see it while this window is open and not put away.")
        return one

    # --- downloads: they have a card and a thread of their own, and are in the list ---------------------------------------------------------------
    def note_download(self, paths: list, job) -> None:
        now = time.time()
        self.watched.append({"id": self.new_number(), "kind": "download", "mode": "download", "name": "a download is done" if len(paths) == 1 else f"{len(paths)} downloads are done",
                           "paths": paths, "job": job, "made": now, "until": now + 86400 * LASTS["download"], "state": "coming in"})
        self.keep_waits()

    def download_over(self, paths: list) -> None:
        self.watched = [w for w in self.watched if w.get("paths") != paths]
        self.keep_waits()

    check_waits = 0.0

    def waits_step(self, dt: float) -> None:
        """A download you stopped on its own card is off the list too."""
        self.check_waits += dt
        if self.check_waits > 1:
            self.check_waits = 0.0
            if off := [w for w in self.watched if w.get("job") and not w["job"].going]:
                self.watched = [w for w in self.watched if w not in off]
                self.keep_waits()

    # --- it is there -----------------------------------------------------------------------------------------------------------------------------------
    def heard_of(self, number: int, state: str, done: bool, say: str) -> None:
        one = next((w for w in self.watched if w["id"] == number), None)
        if not one:
            return
        one["state"] = state
        if one.pop("soon", False) and self.sentry:
            self.sentry.next[number] = time.monotonic() + EVERY["again"]
        if not done:
            if time.time() > one["until"]:
                self.drop_wait(number)
                tell = lambda: self.talk.words(f"I stopped watching: {one['name']}", "It didn't happen in all that time.", [("Go on watching", lambda m: self.watch_again(one, m)), ("Fine", lambda m: m.put())], reply=True, mood="present")
                self.skills.clocks.can_wait(tell) or tell()
            return
        self.drop_wait(number)
        tell = lambda: self.call_you(one, state, say)
        self.skills.clocks.can_wait(tell) or tell()

    def call_you(self, one: dict, state: str, say: str) -> None:
        lost = one["kind"] not in ("closed", "busy", "file") and state == "closed"
        title = f"I lost sight of it: {one['name']}" if lost else one["name"][:1].upper() + one["name"][1:]
        acts = [("Got it", lambda m: m.put())]
        if one["kind"] == "file":
            it = {"kind": "file", "name": os.path.basename(one["found"]), "path": one["found"]}
            title, say = f"{it['name']} is there", f"In {os.path.basename(one['folder']) or one['folder']}."
            acts = [("Open", lambda m: self.talk.open(it, m)), ("Show the folder", lambda m: self.talk.folder_of(it, m))]
        elif one.get("url", "").startswith("http"):
            acts.insert(0, ("Go to the page", lambda m: (m.put(), windows.bring(one["hwnd"], one["subject"]) or self.him.bag.launch({"kind": "link", "name": one["subject"], "url": one["url"]}))))
        elif one["kind"] == "busy" and state != "closed":
            acts.insert(0, ("Go there", lambda m: (m.put(), windows.bring(one["hwnd"]))))
        self.skills.clocks.ding()
        self.talk.words(title, say, acts, reply=True, mood="fail" if lost else "done", seconds=2)
        self.skills.clocks.be_seen()

    def drop_wait(self, number: int) -> dict | None:
        one = next((w for w in self.watched if w["id"] == number), None)
        if one:
            self.watched.remove(one)
            if one.get("job"):
                self.jobs.stop(one["job"])
                if one["job"].message:
                    one["job"].message.put()
            self.keep_waits()
            self.look_out()
        return one

    def watch_again(self, one: dict, m) -> None:
        self.watched.append({**one, "id": self.new_number(), "until": time.time() + 86400 * LASTS.get(one["kind"], 14)})
        self.keep_waits()
        self.look_out()
        m.say("I watch it again", one["name"], life=4, reply=True, mood="done")

    def stop_wait(self, number: int, m) -> None:
        one = self.drop_wait(number)
        m.say("I stopped watching it", one["name"] if one else "", [self.skills.undo.undoable("no longer watching that", lambda m: self.watch_again(one, m))] if one and one["kind"] != "download" else [], life=6, reply=True, mood="done")

    # --- what he watches -----------------------------------------------------------------------------------------------------------------------------
    def do_waits(self, ask, said: str) -> None:
        if not self.watched:
            return self.talk.words("I'm not watching anything", "Say for example: tell me when this is done.", said=said, reply=True, mood="present", life=8)

        def state(w):
            return w.get("state") or "I just began"
        shape = shapes.Eyes("What I keep an eye on", lambda: [(w["id"], w["name"][:1].upper() + w["name"][1:], state(w)) for w in self.watched])
        m = self.talk.words("What I keep an eye on", "", said=said, reply=True, shape=shape, mood="present")

        def stop(number):
            self.drop_wait(number)
            if not self.watched:
                m.say("I'm not watching anything now", life=4, reply=True, mood="done")
        shape.pick = stop

    def do_unwait(self, ask, said: str) -> None:
        if not self.watched:
            return self.do_waits(ask, said)
        want = set(re.findall(r"[^\W_]{3,}", ask.what.casefold())) - {"the", "that", "this", "for", "watching", "everything", "all"}
        if re.search(r"\b(?:everything|all)\b", said.casefold()):
            hits = list(self.watched)
        else:
            hits = [w for w in self.watched if want & set(re.findall(r"[^\W_]{3,}", f"{w['name']} {w.get('said', '')}".casefold()))] if want else self.watched[-1:] if len(self.watched) == 1 else []
        if not hits:
            return self.do_waits(ask, said)
        for w in hits:
            self.drop_wait(w["id"])
        self.talk.words("I stopped watching it" if len(hits) == 1 else f"I stopped watching {len(hits)} things", hits[0]["name"] if len(hits) == 1 else "", said=said, reply=True, mood="done", life=6)
