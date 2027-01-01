"""What you have selected or highlighted, of any kind and in any window: the one place that says it.

File Explorer and the desktop tell which icons (picked) and which place is open (place). Not all of them are files: the Recycle Bin, a drive, something in a zip,
on a phone or already thrown away. Those are things too, of the kind "shell": they have a name, what Windows calls them and where they are, and never a path. So whatever
changes files can't touch them by mistake, and why_not() says it in words. What can be read there he reads from a copy (lend), and what lies in such a place comes from listing().

Every other program tells itself what is highlighted in it (marked): words, a picture, cells, or rows of a list.

Nothing that is selected is dropped in silence. Never call it on the thread that draws him."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass, field

import at
import keep
import windows
from jobs import Trouble

MOST = 200                      # things that are looked at one by one; how many there are he always knows
BIN = "\\$recycle.bin\\"
LENDS = 80_000_000              # bytes: the most he takes out of a zip to read it
CELLS = 400
THIS_ONE = re.compile(r"\bth(?:is|at)\s+(?:\w+\s+)?(?:row|cell|item|entry|line|one|number|figure|value|formula)\b|\b(?:selected|selection|highlighted|clicked)\b", re.I)  # then one row or cell is enough, though it may only be where the cursor stands
ADDRESS = re.compile(r"\$?([A-Z]{1,3})\$?(\d{1,7})")
LIST, DATA, TREE, IMAGE = 50007, 50029, 50024, 50006


# --- icons ------------------------------------------------------------------------------------------------------------
def odd(path: str, name: str, type_: str = "", holds: bool = False) -> dict:
    """A thing without a file of its own that he may touch. holds: there can be things in it."""
    where = within = ""
    if BIN in path.casefold():
        where = "bin"
    elif "\\\\?\\" in path:
        where = "device"
    elif os.path.isabs(path):
        where, up = "gone", path
        while (above := os.path.dirname(up)) != up:
            up = above
            if os.path.isfile(up):
                where, within = "zip", up
                break
    return {"kind": "shell", "name": " ".join(name.split()) or "something without a name", "id": f"shell:{path}" if path.startswith("::") else path, "type": type_, "holds": holds, "where": where, "within": within}


def told(one) -> dict:
    """One icon, as File Explorer tells it: {"path": ...} for a file, folder or drive, else a thing of the kind "shell"."""
    path = str(one.Path or "")
    if os.path.isabs(path) and BIN not in path.casefold() and os.path.exists(path):
        return {"path": path, **({} if os.path.basename(path) else {"name": str(one.Name or path)})}
    return odd(path, str(one.Name or ""), str(one.Type or ""), bool(one.IsFolder))


def picked(hwnd: int, most: int = MOST) -> tuple[list[dict], int]:
    """(the icons you have selected in that File Explorer window, or on the desktop for 0; how many there really are)."""
    try:
        view = at.explorer_view(hwnd)
        if not view:
            return [], 0
        items = view.Document.SelectedItems()
        count = int(items.Count)
        first = turned(hwnd, items, count) if count > 1 else 0
    except Exception as e:  # a window that is just closing, or a view without files
        print("Could not see what is selected:", repr(e)[:160], flush=True)
        return [], 0
    out = []
    for i in range(min(count, most)):
        try:
            out.append(told(items.Item((first + i) % count)))
        except Exception as e:  # one that doesn't answer is no reason to lose the others
            print("Something that is selected did not answer:", repr(e)[:160], flush=True)
            out.append(odd("", "", "", False))
    return out, count


def turned(hwnd: int, items, count: int) -> int:
    """Windows tells what is selected in the order in which you see it, but begins at the one you clicked last: 15, 11, 12, 13, 14. Where the first one is that you see."""
    at_ = str(items.Item(0).Path)
    for seen in in_view(hwnd):
        if len(seen) == count and at_ in seen:
            first = (count - seen.index(at_)) % count
            if str(items.Item(first).Path) == seen[0]:
                return first
    return 0


def in_view(hwnd: int) -> list[list[str]]:
    """What is selected in each tab of that File Explorer window, or on the desktop for 0, from the first one you see to the last."""
    import ctypes
    from ctypes import POINTER, c_uint, c_void_p, c_wchar_p

    from comtypes import COMMETHOD, GUID, HRESULT, IServiceProvider, IUnknown

    class One(IUnknown):
        _iid_ = GUID("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")
        _methods_ = [COMMETHOD([], HRESULT, n) for n in ("BindToHandler", "GetParent")] + [COMMETHOD([], HRESULT, "GetDisplayName", (["in"], c_uint), (["out"], POINTER(c_void_p)))]

    class Many(IUnknown):
        _iid_ = GUID("{B63EA76D-1F85-456F-A19C-48159EFA858B}")
        _methods_ = [COMMETHOD([], HRESULT, n) for n in ("BindToHandler", "GetPropertyStore", "GetPropertyDescriptionList", "GetAttributes")] + [
            COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint))), COMMETHOD([], HRESULT, "GetItemAt", (["in"], c_uint), (["out"], POINTER(POINTER(One))))]

    class View(IUnknown):
        _iid_ = GUID("{CDE725B0-CCC9-4519-917E-325D72FAB4CE}")
        _methods_ = [COMMETHOD([], HRESULT, n) for n in ("GetCurrentViewMode", "SetCurrentViewMode", "GetFolder", "Item", "ItemCount")] + [
            COMMETHOD([], HRESULT, "Items", (["in"], c_uint), (["in"], POINTER(GUID)), (["out"], POINTER(POINTER(Many))))]

    def name(one) -> str:
        at_ = one.GetDisplayName(0x80028000)  # as FolderItem.Path has it
        try:
            return ctypes.cast(at_, c_wchar_p).value or ""
        finally:
            ctypes.windll.ole32.CoTaskMemFree(c_void_p(at_))
    out = []
    try:
        for view in views(hwnd):
            try:
                many = view.QueryInterface(IServiceProvider).QueryService(View._iid_, View).Items(0x80000001, Many._iid_)  # the selected ones, as they are seen
                out.append([name(many.GetItemAt(i)) for i in range(many.GetCount())])
            except Exception as e:  # a tab that is just closing, or has nothing selected
                print("A folder did not tell the order of what is selected:", repr(e)[:160], flush=True)
    except Exception as e:
        print("Windows did not tell the order of what is selected:", repr(e)[:160], flush=True)
    return out


def views(hwnd: int) -> list:
    """The tabs of that File Explorer window, or the desktop for 0."""
    import comtypes.client
    all_ = comtypes.client.CreateObject("Shell.Application", dynamic=True).Windows()
    if not hwnd:
        return [all_.FindWindowSW(0, None, 8, 0, 1)]
    return [one for one in (all_.Item(i) for i in range(all_.Count)) if one is not None and int(one.HWND) == hwnd]


def place(hwnd: int) -> dict | None:
    """What is open in that File Explorer window: {"path": ...} for a folder, else a place of Windows, the inside of a zip or the results of a search."""
    if not hwnd:
        return None
    try:
        view = at.explorer_view(hwnd)
        if not view:
            return None
        folder = view.Document.Folder
        path, name = str(folder.Self.Path or ""), str(folder.Title or folder.Self.Name or "")
    except Exception as e:
        print("File Explorer did not say where it is:", repr(e)[:160], flush=True)
        return None
    if os.path.isabs(path) and BIN not in path.casefold() and os.path.isdir(path):
        return {"path": path}
    it = {**odd(path, name, "", True), "hwnd": hwnd}
    return {**it, "where": "zip", "within": path} if os.path.isfile(path) else it


def of_view(hwnd: int) -> list[dict]:
    """The icons in the place that is open there, when that is no real folder: the results of a search, a library, the Gallery."""
    try:
        view, out = at.explorer_view(hwnd), []
        items = view.Document.Folder.Items() if view else None
        for i in range(min(int(items.Count), 1000) if items else 0):
            out.append(told(items.Item(i)))
        return out
    except Exception as e:
        print("File Explorer did not say what is there:", repr(e)[:160], flush=True)
        return []


def elsewhere(front: int) -> list[dict]:
    """What is selected where you are not now: in the other File Explorer windows, the nearest first, and on the desktop. [{"hwnd", "where", "all": as picked() tells them, "count"}]"""
    import desk
    out = []
    for hwnd in [*(h for h in desk.all_windows() if h != front and at.class_of(h) in ("CabinetWClass", "ExploreWClass")), *([0] if front else [])]:
        got, count = picked(hwnd)
        if got:
            spot = place(hwnd) or {}
            out.append({"hwnd": hwnd, "where": "on the desktop" if not hwnd else f"in {spot.get('name') or os.path.basename(spot.get('path', '').rstrip(chr(92))) or spot.get('path') or 'another folder'}", "all": got, "count": count})
    return out


def is_odd(it) -> bool:
    return isinstance(it, dict) and it.get("kind") == "shell" and "where" in it


def apart(it) -> bool:
    """Nothing may be changed there: an odd one, or a copy that he only has to read it."""
    return is_odd(it) or isinstance(it, dict) and bool(it.get("lent"))


def readable(it: dict) -> bool:
    """An odd one of which he can have a copy to read."""
    return it["where"] in ("zip", "bin") and not it["holds"]


def why_not(it: dict) -> tuple[str, str]:
    """Why nothing can be done with it as if it were a file: a title and a line."""
    name, zip_ = f"“{it['name'][:50]}”", os.path.basename(it.get("within") or "")
    if it.get("lent"):
        it = {**it, "where": it["lent"]}
    if it["where"] == "bin":
        return f"{name} is in the Recycle Bin", "I can read it there, but I change nothing in the bin. Put it back first, then ask me again."
    if it["where"] == "zip":
        return (f"{name} is still inside {zip_[:40]}" if zip_ else f"{name} is still inside a zip"), "I can read it there. To change it or use it, take it out of the zip first."
    if it["where"] == "device":
        return f"{name} is on another device", "I see its name, but I can't reach what is in it. Copy it to this PC first."
    if it["where"] == "gone":
        return f"I can't reach {name}", "Windows shows it, but there is no file behind it now. It may be moved, deleted, or only in the cloud."
    if it["holds"]:
        return f"{name} is not a folder with files", "It is a place that Windows makes itself. I can open it and tell you what is in it, but not do that with it."
    return f"{name} is not a file", f"Windows calls it “{it['type']}”. I can open it, but not do that with it." if it.get("type") else "I can open it, but not do that with it."


def in_words(it: dict) -> str:
    """For the list that Claude sees."""
    where = {"bin": "in the Recycle Bin: can be read, not changed, moved or opened", "zip": f"inside the zip {json.dumps(os.path.basename(it.get('within') or ''), ensure_ascii=False)}: can be read, not changed", "device": "on a phone or other device: only its name is known",
             "gone": "Windows shows it, but it can't be reached"}.get(it["where"], "a place of Windows itself, not a file: it can be opened and looked into" if it["holds"] else "something of Windows itself, not a file")
    return f"{it['type']}, {where}" if it.get("type") else where


def plain(it: dict) -> dict:
    """Without what is only true now, to keep it under a name."""
    return {k: v for k, v in it.items() if k != "hwnd"}


def opened(id_: str):
    """That place as Windows lists it, also when no window shows it."""
    windows.load()
    import comtypes.client
    return comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace(id_.removeprefix("shell:"))


def listing(it: dict, most: int = 250, going=lambda: True) -> tuple[list[str], int]:
    """(a line for each thing in that place, under the heads that Windows gives them; how many there are)."""
    try:
        folder = opened(it["id"])
        if not folder and it.get("hwnd") and (now := place(it["hwnd"])) and now.get("id") == it["id"]:  # the results of a search: only that window has them
            folder = at.explorer_view(it["hwnd"]).Document.Folder
        if not folder:
            raise Trouble(*why_not({**it, "where": it["where"] or "gone"}))
        items = folder.Items()
        count = int(items.Count)
        clean = lambda text: " ".join(str(text or "").replace("\u200e", "").replace("\u200f", "").split())[:200]
        clean = lambda text, tidy=clean: f"the folder {json.dumps(os.path.basename(t.rstrip(chr(92))) or t, ensure_ascii=False)}" if os.path.isabs(t := tidy(text)) else t[:120]  # never a whole path
        heads, out = [(i, clean(folder.GetDetailsOf(None, i))) for i in range(1, 6)], []
        heads = [(i, head) for i, head in heads if head]
        for n in range(min(count, most)):
            if not going():
                break
            one = items.Item(n)
            facts = [f"{head}: {value}" for i, head in heads if (value := clean(folder.GetDetailsOf(one, i)))]
            out.append(", ".join([json.dumps(clean(one.Name), ensure_ascii=False), *(["folder"] if one.IsFolder else []), *facts]))
        return out, count
    except Trouble:
        raise
    except Exception as e:
        print("Could not look into that place:", repr(e)[:200], flush=True)
        raise Trouble(f"I can't look into “{it['name'][:50]}”", "Windows didn't let me see what is in it.") from None


def lend(it: dict) -> dict:
    """A copy of something in a zip or in the Recycle Bin, only to read. It is a file, but never one that he changes: see lent."""
    folder = os.path.join(tempfile.gettempdir(), f"kettle-lent-{os.getpid()}")
    path = it["id"]
    end = os.path.splitext(path)[1]
    name = keep.clean(it["name"] if it["name"].casefold().endswith(end.casefold()) else it["name"] + end)
    try:
        if not lend.ready:  # what an earlier Kettle left behind
            for old in os.scandir(tempfile.gettempdir()):
                if old.name.startswith("kettle-lent-") and old.path != folder and time.time() - old.stat().st_mtime > 86400:
                    shutil.rmtree(old.path, ignore_errors=True)
            lend.ready = True
        to = os.path.join(tempfile.mkdtemp(dir=_made(folder)), name)
        if it["where"] == "bin" and os.path.isfile(path):
            if os.path.getsize(path) > LENDS:
                raise Trouble(f"“{it['name'][:50]}” is too big to read there", "Put it back first, then ask me again.")
            shutil.copyfile(path, to)
        elif it["where"] == "zip":
            inside = path[len(it["within"]):].strip("\\").replace("\\", "/")
            with zipfile.ZipFile(it["within"]) as z:
                one = next((i for i in z.infolist() if i.filename.casefold() == inside.casefold()), None)
                if one is None or one.is_dir():
                    raise KeyError(inside)
                if one.file_size > LENDS:
                    raise Trouble(f"“{it['name'][:50]}” is too big to read there", "Take it out of the zip first.")
                with z.open(one) as a, open(to, "wb") as b:
                    left = LENDS
                    while left > 0 and (part := a.read(min(left, 1 << 20))):
                        b.write(part)
                        left -= len(part)
        else:
            raise Trouble(*why_not(it))
    except RuntimeError:
        raise Trouble(f"“{it['name'][:50]}” is locked with a password", "Take it out of the zip first.") from None
    except (zipfile.BadZipFile, KeyError, NotImplementedError):
        raise Trouble(f"I can't reach “{it['name'][:50]}” in there", f"Take it out of {os.path.basename(it['within']) or 'it'} first, then ask me again.") from None
    except OSError as e:
        print("Could not take a copy to read:", repr(e)[:200], flush=True)
        raise Trouble(f"I can't read “{it['name'][:50]}” there", "Windows didn't let me have a copy.") from None
    return {**keep.Store.of_file(to), "name": name, "copy": True, "lent": it["where"], "within": it["within"]}


lend.ready = False


def _made(folder: str) -> str:
    os.makedirs(folder, exist_ok=True)
    return folder


# --- what is highlighted in a program ------------------------------------------------------------------------------------
@dataclass
class Marked:
    kind: str = "words"     # words, picture, cells or rows
    words: str = ""         # what stands in it; cells and rows with a tab between them
    n: int = 1
    sure: bool = True       # you did it on purpose. One row or one cell is often only where the cursor stands
    boxes: list = field(default_factory=list)  # where the pictures in it are, in screen dots
    where: str = ""         # A3:B6
    partly: bool = False    # the program only tells what is on the screen, and it goes on beyond that
    tinted: bool = False    # the colour of the selection lay over the picture, as browsers do: its own colours are only about right

    @property
    def said(self) -> str:
        what = {"words": f"{self.n} word{'s' * (self.n != 1)}", "picture": "a picture" if self.n == 1 else f"{self.n} pictures", "cells": f"{self.n} cell{'s' * (self.n != 1)}", "rows": f"{self.n} row{'s' * (self.n != 1)} of a list"}[self.kind]
        return what + (f" ({self.where})" if self.where else "") + (" and a picture" if self.kind == "words" and self.boxes else "")


_held: dict = {}  # window: (what was highlighted when you said it, until when)


def hold(hwnd: int, mark: Marked | None) -> None:
    """What was highlighted when you said your sentence stays meant, whatever you click while he thinks."""
    if hwnd:
        _held[hwnd] = mark, time.monotonic() + 90


def let_go() -> None:
    _held.clear()


def marked(hwnd: int, main=None) -> Marked | None:
    """In a job. None: nothing, or the program doesn't tell. main: the part with the text, when that is known, see page.main_part."""
    if hwnd in _held and time.monotonic() < _held[hwnd][1]:
        return _held[hwnd][0]
    import hands
    import page
    if at.class_of(hwnd) in at.SHELL or windows.private(windows.title(hwnd), windows.program(hwnd)):
        return None
    try:
        words, pictures = hands.selection(hwnd)[1].replace("\ufffc", " ").strip(), pictures_in(hwnd, main)
        if words:
            return Marked("words", words, len(words.split()), True, pictures)
        return Marked("picture", "", len(pictures), True, pictures) if pictures else cells(hwnd)
    except (page.ui_error(), OSError, ValueError, AttributeError) as e:
        print("Could not see what is highlighted:", repr(e)[:160], flush=True)
        return None


def chain(hwnd: int) -> list:
    """Where your cursor stands in that window, and what is round it."""
    import hands
    up, out, walk = hands.focused(hwnd), [], windows.uia()[0].ControlViewWalker
    for _ in range(6):
        if not up:
            break
        out.append(up)
        up = walk.GetParentElement(up)
    return out


def pictures_in(hwnd: int, main=None) -> list[tuple]:
    """Where the pictures are that lie in the highlighted text."""
    import hands
    import page
    edge = page.frame(hwnd)
    main = main or page.main_part(hwnd)
    for el in [*([main[0]] if main else []), *chain(hwnd)[:4]]:
        text = hands.way(el, hands.TEXT, "IUIAutomationTextPattern")
        got = text.GetSelection() if text else None
        out: list = []
        for one in map(got.GetElement, range(min(got.Length, 8))) if got else ():
            if "\ufffc" not in one.GetText(40_000):
                continue
            box = lambda e: (lambda r: (r.left, r.top, r.right, r.bottom))(e.CurrentBoundingRectangle)
            kids, round_ = one.GetChildren(), one.GetEnclosingElement()
            some = [box(kids.GetElement(i)) for i in range(min(kids.Length, 60)) if kids.GetElement(i).CurrentControlType == IMAGE]
            if not some and round_ and round_.CurrentControlType == IMAGE:
                some = [box(round_)]
            if not some:  # the lines of it: a picture is a tall one
                flat = list(one.GetBoundingRectangles() or [])
                some = [(x, y, x + w, y + h) for x, y, w, h in zip(*[iter(flat)] * 4) if h > 48]
            for b in some:
                seen = max(b[0], edge[0]), max(b[1], edge[1]), min(b[2], edge[2]), min(b[3], edge[3])
                if seen[2] - seen[0] > 23 and seen[3] - seen[1] > 23 and seen not in out:
                    out.append(seen)
        if out:
            return out[:6]
    return []


def cells(hwnd: int) -> Marked | None:
    """Cells of a spreadsheet, rows of a list, or a picture that lies on a sheet. In a browser only where your cursor is: its page can be enormous."""
    import hands
    auto, _ = windows.uia()
    top, near = auto.ElementFromHandle(hwnd), chain(hwnd)
    holders = [(e, True) for e in near if e.GetCurrentPropertyValue(30037) is True]
    if windows.short(windows.program(hwnd)) not in windows.BROWSERS:
        found = top.FindAll(4, auto.CreatePropertyCondition(30037, True))
        holders += [(found.GetElement(i), False) for i in range(min(found.Length, 40))]
    best = None
    for holder, here in holders:
        if holder.CurrentControlType == 50003 or holder.CurrentIsOffscreen:  # a list that folds out has always one chosen
            continue
        got = (way := hands.way(holder, 10001, "IUIAutomationSelectionPattern")) and way.GetCurrentSelection()
        n = got.Length if got else 0
        some = [got.GetElement(i) for i in range(min(n, CELLS))]
        if not some or some[0].CurrentControlType not in (LIST, DATA, TREE, IMAGE) or n == 1 and not here and some[0].CurrentControlType != IMAGE and not ADDRESS.fullmatch(some[0].CurrentName or ""):
            continue
        rank = here, n > 1 or some[0].CurrentControlType == IMAGE, n
        if not best or rank > best[0]:
            best = rank, holder, some, n
    if not best:
        some = by_state(top)
        return in_rows(top, some, len(some)) if some else None
    return in_rows(*best[1:])


def by_state(top) -> list:
    """An older grid has no word for "these are selected", but each of its cells knows it of itself."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    for p in (30096, 30003):
        ask.AddProperty(p)
    grids, out = top.FindAll(4, auto.CreateOrCondition(auto.CreatePropertyCondition(30003, 50036), auto.CreatePropertyCondition(30003, 50028))), []
    for g in map(grids.GetElement, range(min(grids.Length, 6))):
        got = g.FindAllBuildCache(4, auto.CreateOrCondition(auto.CreatePropertyCondition(30003, DATA), auto.CreatePropertyCondition(30003, LIST)), ask)
        out = [e for e in map(got.GetElement, range(min(got.Length, 3000))) if int(e.GetCachedPropertyValue(30096) or 0) & 2]
        if out:
            return out[:CELLS]
    return out


def in_rows(holder, some: list, n: int) -> Marked:
    import tables
    auto, _ = windows.uia()
    box = lambda e: (lambda r: (r.left, r.top, r.right, r.bottom))(e.CurrentBoundingRectangle)
    if some[0].CurrentControlType == IMAGE:
        return Marked("picture", "", n, True, [box(e) for e in some[:6]])
    names = [str(e.CurrentName or "").strip() for e in some]
    value = lambda e: str(e.GetCurrentPropertyValue(30045) or e.GetCurrentPropertyValue(30093) or "").strip()
    if places := [m for m in map(ADDRESS.fullmatch, names) if m]:  # a spreadsheet: the name is where it is, the value what stands in it
        rows: dict = {}
        for name, e in zip(names, some):
            if m := ADDRESS.fullmatch(name):
                rows.setdefault(int(m[2]), []).append(value(e))
        low, first = max(some, key=lambda e: box(e)[3]), min(int(m[2]) for m in places)
        high, edge, last = box(low)[3] - box(low)[1], box(holder), max(int(m[2]) for m in places)
        partly = n > 1 and (box(low)[3] > edge[3] - 1.8 * high or first > 1 and box(some[0])[1] < edge[1] + 1.8 * high)
        return Marked("cells", "\n".join("\t".join(r) for _, r in sorted(rows.items())), n, n > 1, [], names[0] if n == 1 else f"{places[0][1]}{first}:{places[-1][1]}{last}", partly or n > len(some))
    if all(e.GetCurrentPropertyValue(30029) is True for e in some[:3]) and some[0].CurrentControlType == DATA:  # cells of a grid
        rows = {}
        for name, e in zip(names, some):
            rows.setdefault(e.GetCurrentPropertyValue(tables.ROW), []).append(value(e) or name)
        return Marked("cells", "\n".join("\t".join(r) for r in rows.values()), n, n > 1, partly=n > len(some))
    lines, rows = [], {}
    for name, e in zip(names, some):
        kids = e.FindAll(2, auto.CreateTrueCondition()) if len(lines) < 60 else None
        parts = [p for p in (str(kids.GetElement(i).CurrentName or "").strip() for i in range(min(kids.Length, 14))) if p] if kids else []
        if not parts and (v := value(e)):  # the cells of an older grid: their name says the row
            rows.setdefault(name, []).append(v)
            continue
        lines.append("\t".join(parts) if len(parts) > 1 else name or " ".join(parts))
    if rows and not lines:
        return Marked("cells", "\n".join("\t".join(r) for r in rows.values()), n, n > 1)
    return Marked("rows", "\n".join(filter(None, [*lines, *("\t".join(r) for r in rows.values())])), n, n > 1, partly=n > len(some))


def cleared(image) -> tuple:
    """(the picture without the colour of the selection over it, whether there was one). What is left of its own colours lies in a small part of each of them, so that part is made whole again."""
    from PIL import ImageOps
    image = image.convert("RGB")
    ends = []
    for band in image.resize((min(image.width, 400), min(image.height, 400))).split():
        counts, seen, low, high = band.histogram(), 0, 255, 0
        most = sum(counts)
        for value, n in enumerate(counts):
            seen += n
            if seen > most * .005:
                low = min(low, value)
            if seen < most * .995:
                high = value + 1
        ends.append((low, high))
    spans = [high - low for low, high in ends]
    if max(spans) > 100 or max(spans) < 12:  # as it is; or all of one colour
        return image, False
    return ImageOps.autocontrast(image, cutoff=.5), True


def put_on(one, hwnd: int, main=None) -> None:
    """A page as page.read() gives it learns what is highlighted in it, of whatever kind."""
    import page
    held = hwnd in _held and time.monotonic() < _held[hwnd][1]
    raw, one.chosen = one.chosen, one.chosen.replace("\ufffc", " ").strip()
    if one.chosen and "\ufffc" not in raw and not held:
        one.marked = Marked("words", one.chosen, len(one.chosen.split()))
        return
    mark = one.marked = marked(hwnd, main)
    if mark or held:  # also when nothing was highlighted at that moment
        one.chosen = mark.words if mark and mark.sure else ""
    if mark and mark.boxes:
        clear = [cleared(image) for box in mark.boxes[:4] if (image := page.shown(hwnd, box))]
        one.cut, mark.tinted = [page.jpeg(image, 1100) for image, _ in clear], any(tint for _, tint in clear)
