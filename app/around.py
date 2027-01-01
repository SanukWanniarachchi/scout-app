"""What is going on on this PC at the moment you ask: open windows, tabs, drives, the desktop. Names only, never what is in them.

Call it from a job. Private windows and password programs are counted, not named."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import apps
import desk
import keep
import page
import pc
import selection
import windows
from jobs import Trouble

SHOWN, TABS = 40, 30
MEMORY = re.compile(r"\s+-\s+(?:Memory usage|High memory usage)\b.*$|\s+-\s+(?:Part of group|Audio playing|Audio muted|Pinned)\b.*$", re.I)
HIDDEN = re.compile(r"service|helper|host\b|updater?\b|driver|agent\b|daemon|webview|addin|broker|server|tray\b|svc\b|sqlservr|\.root$", re.I)  # runs by itself: nothing you opened


def quoted(name: str, most: int = 90) -> str:
    return json.dumps(" ".join(name.split())[:most], ensure_ascii=False)


def open_windows() -> tuple[list[tuple], int]:
    """(its number, its program, what is in it, whether it is put away) of each, the front one first; and how many private ones there are."""
    out, hidden = [], 0
    for hwnd in desk.all_windows():
        exe, title = windows.program(hwnd), windows.title(hwnd)
        if windows.private(title, exe):
            hidden += 1
        else:
            out.append((hwnd, windows.of(hwnd), windows.subject(title, exe), desk.small(hwnd)))
    return out, hidden


def tabs(hwnd: int) -> list[tuple[str, bool]]:
    """(name, whether you see it) of each tab of a browser. A page can have tabs of its own: those lie in the page."""
    if windows.short(windows.program(hwnd)) not in windows.BROWSERS:
        return []
    try:
        auto, _ = windows.uia()
        top, ask = auto.ElementFromHandle(hwnd), auto.CreateCacheRequest()
        for what in (30005, 30001, 30079):
            ask.AddProperty(what)
        inside = top.FindFirst(4, auto.CreatePropertyCondition(30003, 50030))
        edge = inside.CurrentBoundingRectangle if inside else None
        found, out = top.FindAllBuildCache(4, auto.CreatePropertyCondition(30003, 50019), ask), []
        for one in map(found.GetElement, range(min(found.Length, 200))):
            r = one.CachedBoundingRectangle
            if edge and edge.bottom > edge.top and r.top >= edge.top and r.bottom > r.top:
                continue
            if name := MEMORY.sub("", one.CachedName or "").strip():
                out.append((name, one.GetCachedPropertyValue(30079) is True))
        return out
    except (page.ui_error(), OSError, ValueError, AttributeError) as e:  # it is only a help
        print("The browser did not tell its tabs:", repr(e)[:120], flush=True)
        return []


def in_folder(paths: list[str], most: int = SHOWN) -> list[str]:
    """What lies in these folders, as you see it there."""
    out = []
    for path in paths:
        try:
            with os.scandir(path) as all_:
                for one in all_:
                    if one.name.startswith((".", "~$")) or one.name.casefold() in ("desktop.ini", "thumbs.db"):
                        continue
                    stem, end = os.path.splitext(one.name)
                    out.append(f"folder {quoted(one.name)}" if one.is_dir() else f"shortcut {quoted(stem)}" if end.lower() in (".lnk", ".url") else f"file {quoted(one.name)}")
        except OSError:
            continue
    out.sort(key=str.casefold)
    return out[:most] + ([f"and {len(out) - most} more"] if len(out) > most else [])


def desktops() -> list[str]:
    import at
    return [p for p in dict.fromkeys((at.desktop_folder(), str(Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"))) if p and os.path.isdir(p)]


def by_shortcut(name: str) -> str:
    """The folder behind a shortcut of that name on your desktop: you know it by the name you see there."""
    import meant
    for path in desktops():
        one = os.path.join(path, name.strip() + ".lnk")
        if name.strip() and os.path.isfile(one) and (it := meant.item(one)).get("folder"):
            return it["path"]
    return ""


def contents(name: str, stop=lambda: False, most: int = 250, path: str = "", near: str = "", odd: dict | None = None) -> tuple[str, list[str], int]:
    """(what it is, a line for each thing in it, the newest first, how many there are). path: where it is, when that is known. near: the folder that is open in front. odd: a place that is no real folder."""
    if odd:
        return odd["name"], *selection.listing(odd, most, lambda: not stop())
    said = re.sub(r"^(?:the|my)\s+|\s+folder$", "", name.strip(), flags=re.I)
    known, rows = apps.folder(name), []
    if path:
        paths, known = [path], None
    elif apps.plain(said) in ("recycle bin", "bin", "trash"):
        windows.load()
        import comtypes.client
        bin_ = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace(10)
        items = bin_.Items()
        for i in range(min(items.Count, most)):
            one = items.Item(i)
            rows.append(f"{quoted(one.Name)}, {bin_.GetDetailsOf(one, 3)}, deleted {bin_.GetDetailsOf(one, 2)}".replace("\u200e", "").replace("\u200f", ""))
        return "The Recycle Bin", rows, items.Count
    elif apps.plain(said) == "desktop":
        paths = desktops()
    elif known:
        paths = [p for n, p in keep.places() if n == known["name"]] or ([known["id"]] if os.path.isdir(known["id"]) else [])
    elif (place := apps.drive(name)) and place.get("path"):
        paths = [place["path"]]
    else:
        spot = apps.inside(name)
        paths = [p for p in [by_shortcut(said)] if p] or [g["id"] for g in (apps.within(*spot, stop) if spot else []) if os.path.isdir(g["id"])][:1] or [p for p in [apps.folder_called(spot[0] if spot else said, near, stop)] if p]
    if not paths:
        raise Trouble(f"I can't find {name}" if name else "Which folder?", "Say its name, and the drive or folder it is in.")
    all_ = []
    for path in paths:
        try:
            with os.scandir(path) as there:
                for one in there:
                    if one.name.casefold() not in ("desktop.ini", "thumbs.db") and not one.name.startswith(("$", "~$")):
                        facts = one.stat()
                        all_.append((facts.st_mtime, one.name, one.is_dir(), facts.st_size))
        except OSError as e:
            raise Trouble(f"Windows doesn't let me look in {name}") from e
    all_.sort(reverse=True)
    rows = [f"{'folder' if folder else 'file'} {quoted(what)}, {'' if folder else f'{size / 1e6:.1f} MB, '}{time.strftime('%d %B %Y', time.localtime(when))}" for when, what, folder, size in all_[:most]]
    return known["name"] if known else os.path.basename(paths[0].rstrip("\\")) or paths[0], rows, len(all_)


def running(shown: set) -> list[str]:
    """Programs of yours that run without a window."""
    try:
        now = pc.processes()
        all_ = pc.gather(now, now, 1.0, pc.family(now, os.getpid()), os.cpu_count() or 1)
    except (OSError, ValueError, ZeroDivisionError):
        return []
    return [p.name for p in all_ if not p.kind and not HIDDEN.search(p.name) and not any(p.name.casefold() in (s, f"google {s}", f"microsoft {s}") for s in shown)][:20]


def the_pc(front: int, folder: str = "", odd: dict | None = None) -> str:
    """All of it in some lines, for Claude. odd: what is open in front when it is no real folder, see selection.place."""
    lines = [f"Drives: {'; '.join(f'{d['letter']}: {quoted(d['label'])}, {d['free']:.0f} of {d['whole']:.0f} GB free' + (', a USB stick or card' if d['usb'] else '') for d in apps.drives())}"]
    all_, hidden = open_windows()
    lines.append("Open windows, the front one first: " + ("; ".join(f"{program} {quoted(what)}" + (" (minimised)" if small else "") for _, program, what, small in all_[:SHOWN]) or "none") + (f"; and {hidden} private, which Kettle leaves alone" if hidden else ""))
    if any(w[0] == front for w in all_):
        if got := tabs(front):
            lines.append("Tabs in the window in front, from left to right: " + "; ".join(f"{quoted(name, 70)}{' (the one you see)' if on else ''}" for name, on in got[:TABS]) + (f"; and {len(got) - TABS} more" if len(got) > TABS else ""))
    if more := running({program.casefold() for _, program, _, _ in all_}):
        lines.append("Running without a window: " + ", ".join(more))
    lines.append("On the desktop: " + ("; ".join(["This PC and the Recycle Bin", *in_folder(desktops())])))
    if folder:
        lines.append(f"In the folder that is open in front: {'; '.join(in_folder([folder])) or 'nothing'}")
    if odd:
        try:
            rows, count = selection.listing(odd, SHOWN)
            lines.append(f"In {quoted(odd['name'])}, which is open in front: {'; '.join(rows) or 'nothing'}" + (f"; and {count - len(rows)} more" if count > len(rows) else ""))
        except Trouble as e:
            lines.append(f"In front is {quoted(odd['name'])}, but {e.title}")
    return "\n".join(lines)
