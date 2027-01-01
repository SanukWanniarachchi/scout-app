"""Did it really open? He looks at your windows before he opens something and after it, until it is there or it is clear that it won't come.

Only titles, programs and the address of a page; nothing in a window is read."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass

import apps
import at
import desk
import windows
from jobs import Final, Trouble

PROGRAM, OTHER = 25.0, 15.0  # how long he looks out for it, in seconds
LONG = 3.0                   # after so long, a window that came up counts as it, whatever its name
COMMON = {"microsoft", "google", "app", "the", "for", "and", "windows", "new", "desktop"}
DEAD = re.compile(r"^(?:error\s*)?(?:40[034]|410|50[0234])\b|\b(?:page not found|404 not found|site not found)\b|^not found$", re.I)


@dataclass
class Before:
    titles: dict  # each window and its title
    front: int


@dataclass
class Came:
    hwnd: int
    title: str      # what is in it, or that it is private
    how: str = ""   # "": it is what you asked for. likely: a window came up with another name. asks: Windows wants to know with which program


def look() -> Before:
    return Before({h: windows.title(h) for h in desk.all_windows()}, windows.user32.GetForegroundWindow() or 0)


def words(text: str) -> set:
    return set(apps.plain(text).split())


def site(url: str) -> str:
    """The part of an address that says whose page it is: accounts.google.com and google.com are the same."""
    host = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0].casefold().split(".")
    return ".".join(host[-3:] if len(host) > 2 and len(host[-1]) == 2 and len(host[-2]) < 4 else host[-2:])


def is_folder(it: dict) -> bool:
    return bool(it.get("folder")) or it.get("kind") == "shell" and not it["id"].startswith("ms-settings:") and (it["id"].startswith("shell:") or os.path.isdir(it["id"]))


def fits(it: dict, hwnd: int, title: str) -> bool:
    """Is this window the program, the folder or the file that was opened? For a page, see page_there()."""
    exe = windows.short(windows.program(hwnd))
    if it.get("kind") == "shell" and it["id"].startswith("ms-settings:"):
        return exe == "systemsettings" or apps.plain(title) == "settings"
    if is_folder(it):
        path = it.get("path") or it.get("id", "")
        names = {apps.plain(re.sub(r"^(?:the|your own|my) ", "", it["name"])), apps.plain(os.path.basename(path.rstrip("\\")) if not path.startswith("shell:") else "")} - {""}
        return exe == "explorer" and apps.plain(windows.subject(title, "explorer.exe")) in names
    path = it.get("path") or (it.get("id", "") if it.get("kind") == "shell" else "")
    if path and not path.lower().endswith((".exe", ".lnk")):
        return os.path.splitext(os.path.basename(path))[0].casefold() in title.casefold()
    want, has = words(it["name"]), words(f"{title} {windows.of(hwnd)}")
    want = {w for w in want - COMMON if len(w) > 1 and not w.isdigit()} or want
    return bool(want) and (want <= has or any(len(w) > 2 and exe.startswith(w) for w in want))


def page_there(it: dict, hwnd: int, moved: bool, waited: float) -> bool | None:
    """Is that page in this browser? None: the browser doesn't say where it is. Raises a Trouble when it can't show the page."""
    if windows.short(windows.program(hwnd)) not in windows.BROWSERS:
        return False
    url = windows.address(hwnd)
    if re.match(r"(?:chrome|edge|about)-?(?:error|neterror)", url):
        raise Trouble(f"{it['name'][:50]} doesn't open", "Your browser can't reach that page. The address may be wrong, or there is no internet.")
    if not url:
        return None
    if not url.startswith("http") or not moved and waited < LONG and windows.clean(url).split("?")[0].rstrip("/") != windows.clean(it["url"]).split("?")[0].rstrip("/"):
        return False
    if site(url) != site(it["url"]) and waited < 2 * LONG:  # it may still be on its way there; a site can also send you to another one
        return False
    if DEAD.search(windows.subject(windows.title(hwnd), windows.program(hwnd))):
        raise Trouble(f"{it['name'][:50]} is not there", f"The site opened, but it says: {windows.subject(windows.title(hwnd), windows.program(hwnd))[:80]}")
    return True


def told(hwnd: int, how: str = "") -> Came:
    title, exe = windows.title(hwnd), windows.program(hwnd)
    return Came(hwnd, "a private window" if windows.private(title, exe) else windows.subject(title, exe)[:100], how)


def wait(it: dict, before: Before, going=lambda: True, limit: float = 0) -> Came:
    """In a thread: until it is there. A Trouble says what happened instead."""
    link = it.get("kind") == "link"
    program = not link and not is_folder(it) and not it.get("path") and it.get("kind") != "shell"
    began, limit, asked = time.monotonic(), limit or (PROGRAM if program else OTHER), 0.0
    silent = 0  # a browser in front that doesn't say where it is
    while going():
        waited, now = time.monotonic() - began, look()
        fresh = [h for h in now.titles if h not in before.titles]
        changed = [h for h in now.titles if h in before.titles and now.titles[h] != before.titles[h]]
        came_up = [now.front] if now.front in now.titles and now.front != before.front else []
        for h in fresh:
            if at.class_of(h) == "#32770" and windows.short(windows.program(h)) in ("explorer", "rundll32") and not fits(it, h, now.titles[h]):
                raise Trouble(f"{it['name'][:50]} didn't open", f"Windows shows a message: {now.titles[h][:80]}")
            if windows.short(windows.program(h)) == "openwith":
                return told(h, "asks")
        near = dict.fromkeys([*fresh, *came_up, *changed, *([now.front] if now.front in now.titles and waited > .6 else [])])
        if link and waited - asked < .4:  # asking a browser for its address is work for it
            near = {}
        elif link:
            asked = waited
        for h in near:
            moved = h in fresh or h in changed or h in came_up
            there = page_there(it, h, moved, waited) if link else fits(it, h, now.titles[h])
            if there:
                return told(h)
            if there is None and (moved or h == now.front):
                silent = h
                if moved and waited > 2 * LONG:  # something came, and he can't see what
                    return told(h, "likely")
        if waited > LONG and (other := fresh or came_up) and not (link and windows.short(windows.program(other[0])) in windows.BROWSERS):
            return told(other[0], "likely")
        if waited > LONG and not link and (there := next((h for h in now.titles if fits(it, h, now.titles[h])), 0)):  # it was open already, and stays behind the others
            return told(there)
        if waited > limit:
            break
        time.sleep(.15)
    if not going():
        raise Final("Stopped")
    if silent:  # it can be there: he doesn't call that wrong
        return told(silent, "likely")
    raise Final(f"I don't see {it['name'][:50]} open", f"I started it, but after {limit:.0f} seconds no window of it came up. It may still be busy, or run without a window.")
