"""What is at one place on the screen: a button, a file, a paragraph? Asked only when you put him there or point at it. Never call it on the thread that draws him."""

from __future__ import annotations

import ctypes
import os
import re
import time
from ctypes import wintypes
from pathlib import Path

import page
import windows

# UI Automation's numbers for the kinds of things
BUTTONS = {50000: "button", 50002: "tick box", 50003: "drop-down list", 50004: "text box", 50005: "link", 50011: "menu item", 50013: "choice", 50015: "slider", 50016: "number box", 50019: "tab", 50031: "button", 50006: "picture"}
ITEMS = {50007, 50029, 50024}
SCRIPTS = {".bat", ".cmd", ".ps1", ".vbs", ".js", ".py", ".pyw", ".sh"}
PARTIAL = (".crdownload", ".part", ".partial", ".opdownload", ".download")
SHELL = {"CabinetWClass", "ExploreWClass", "Progman", "WorkerW"}
RUNS = {".exe", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".lnk", ".py", ".pyw", ".jar", ".reg", ".scr", ".hta", ".wsf", ".url", ".appref-ms", ".sh"}  # opening one by its name starts it


def class_of(hwnd: int) -> str:
    name = ctypes.create_unicode_buffer(80)
    windows.user32.GetClassNameW(wintypes.HWND(hwnd), name, 80)
    return name.value


def file_called(hwnd: int, name: str) -> str:
    """The path of a file you see in File Explorer or on the desktop. Its name there can lack the ending."""
    import win32com.client
    folders = []
    if class_of(hwnd) in ("Progman", "WorkerW"):
        folders = [str(Path.home() / "Desktop"), *(str(Path(os.environ[n]) / "Desktop") for n in ("OneDrive", "PUBLIC") if os.environ.get(n))]
    else:
        try:
            for one in win32com.client.Dispatch("Shell.Application").Windows():  # each tab is one of these
                if int(one.HWND) == hwnd:
                    folders.append(one.Document.Folder.Self.Path)
        except Exception as e:
            print("File Explorer did not say where it is:", repr(e), flush=True)
    for folder in dict.fromkeys(folders):
        if not os.path.isdir(folder):
            continue
        if os.path.exists(os.path.join(folder, name)):
            return os.path.join(folder, name)
        hits = [f for f in os.listdir(folder) if os.path.splitext(f)[0] == name]
        if len(hits) == 1:
            return os.path.join(folder, hits[0])
    return ""


def behind(path: str) -> dict:
    """What a shortcut leads to: {"to": a path, or an address, "with": what it hands over, "in": where it starts, "about": its own description}. Only read, never looked for or repaired."""
    if path.lower().endswith(".url"):
        try:
            text = Path(path).read_bytes()[:20_000].decode("utf-8", "replace")
        except OSError:
            return {}
        return {"to": m[1].strip()} if (m := re.search(r"(?im)^URL=(.+)$", text)) else {}
    windows.load()
    try:
        import pythoncom
        from win32com.shell import shell
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink)
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(path)
        got = {"to": link.GetPath(shell.SLGP_RAWPATH)[0], "with": link.GetArguments(), "in": link.GetWorkingDirectory(), "about": link.GetDescription()}
    except Exception as e:  # a broken one, or one of a kind without a path
        print("Could not read that shortcut:", repr(e)[:160], flush=True)
        return {}
    return {k: os.path.expandvars(v) for k, v in got.items() if v}


def facts(path: str, way: dict) -> dict:
    """What Windows and the program itself say about what starts when this is opened: its maker's words, and the first lines of a script. Nothing is started."""
    to = way.get("to") or path
    out = {"opens": to, "with": way.get("with", ""), "described as": way.get("about", "")}
    if re.match(r"[a-z][a-z0-9+.-]+:", to, re.I) and not os.path.isabs(to):  # an address, such as that of a game
        return out
    if not os.path.isabs(to) or to.startswith("\\\\"):
        return out
    if not os.path.exists(to):
        return {**out, "note": "What it opens is not there any more."}
    try:
        import win32api
        for part in ("FileDescription", "ProductName", "CompanyName"):
            a, b = win32api.GetFileVersionInfo(to, r"\VarFileInfo\Translation")[0]
            out[part] = str(win32api.GetFileVersionInfo(to, rf"\StringFileInfo\{a:04x}{b:04x}\{part}") or "").strip()[:120]
    except Exception:  # most scripts and some programs have none
        pass
    words, root = [w.strip('"') for w in re.findall(r'"[^"]*"|\S+', way.get("with", ""))], way.get("in") or os.path.dirname(to)
    if len(words) > 1 and words[0] == "-m":
        near = [os.path.join(root, *words[1].split("."), "__main__.py"), os.path.join(root, *words[1].split("."), "__init__.py"), os.path.join(root, *words[1].split(".")) + ".py"]
    else:
        near = [to, *(os.path.join(root, w) for w in words)]
    for one in near:
        if os.path.splitext(one)[1].lower() in SCRIPTS and not one.startswith("\\\\") and os.path.isfile(one):
            try:
                with open(one, "rb") as f:
                    out[f"{os.path.basename(one)} begins with"] = f.read(1500).decode("utf-8", "replace")
            except OSError:
                pass
            break
    return out


def one_called(view, name: str, most: int = 400):
    """The icon of that name, as Windows shows it, in that folder window or on the desktop."""
    items, want = view.Document.Folder.Items() if view else None, " ".join(name.split()).casefold()
    return next((one for one in (items.Item(i) for i in range(min(int(items.Count), most) if items else 0)) if " ".join(str(one.Name or "").split()).casefold() == want), None)


def icon_called(hwnd: int, name: str, most: int = 400) -> dict | None:
    """The icon of that name in what is open there, when it is no file in that folder: the Recycle Bin, something in a zip, a result of a search."""
    import selection
    try:
        if one := one_called(explorer_view(hwnd), name, most):
            return selection.told(one)
    except Exception as e:
        print("File Explorer did not say what that is:", repr(e)[:160], flush=True)
    return None


def what_is(x: float, y: float) -> dict:
    """x, y: screen dots. {"kind": "button", "file", "download", "place", "text" or ""} and what is known of it. A place has no path, see selection.py."""
    auto, ui = windows.uia()
    out = {"kind": "", "x": x, "y": y, "hwnd": 0}
    error = page.ui_error()
    try:
        one = auto.ElementFromPoint(wintypes.POINT(int(x), int(y)))
        if not one or one.CurrentProcessId == os.getpid():
            return out
        up, chain = one, []
        for _ in range(9):
            if not up:
                break
            r = up.CurrentBoundingRectangle
            chain.append({"one": up, "kind": up.CurrentControlType, "name": " ".join((up.CurrentName or "").split())[:200], "box": (r.left, r.top, r.right, r.bottom), "hwnd": up.CurrentNativeWindowHandle or 0})
            up = auto.ControlViewWalker.GetParentElement(up)
        hwnd = windows.user32.GetAncestor(wintypes.HWND(next((c["hwnd"] for c in chain if c["hwnd"]), 0)), 2) or 0
        out.update(hwnd=hwnd, title=windows.title(hwnd), exe=windows.program(hwnd))
        if windows.private(out["title"], out["exe"]):
            return {**out, "kind": "private"}
        if class_of(hwnd) in SHELL:
            item = next((c for c in chain if c["kind"] in ITEMS and c["name"]), None)
            path = file_called(hwnd, item["name"]) if item else ""
            if item and not path and (icon := icon_called(hwnd, item["name"])):
                path = icon.get("path", "")
                if not path:
                    return {**out, "kind": "place", "thing": icon, "box": item["box"], "name": icon["name"]}
            if path:
                return {**out, "kind": "download" if path.lower().endswith(PARTIAL) else "file", "path": path, "box": item["box"], "name": os.path.basename(path) or path}
        hit = next((c for c in chain[:3] if c["kind"] in BUTTONS and c["box"][3] - c["box"][1] < 160 and not (c["kind"] == 50006 and c is not chain[0])), None)
        in_text = next((c for c in chain[1:4] if c["kind"] == 50020), None)
        if hit and not (hit["kind"] == 50005 and in_text) and not (hit["kind"] == 50004 and hit["box"][3] - hit["box"][1] > 80):
            el = hit["one"]
            secret = hit["kind"] == 50004 and el.CurrentIsPassword
            return {**out, "kind": "button", "role": BUTTONS[hit["kind"]], "name": hit["name"], "help": "" if secret else (el.CurrentHelpText or "")[:300], "key": (el.CurrentAcceleratorKey or el.CurrentAccessKey or "")[:40],
                    "off": not el.CurrentIsEnabled, "box": hit["box"], "inside": [c["name"] for c in chain[chain.index(hit) + 1:] if c["name"]][:4]}
        for c in chain:
            pattern = page.pattern_of(c["one"], ui)
            if pattern:
                words = page.paragraph_at(c["one"], pattern, x, y)
                if words:
                    return {**out, "kind": "text", "text": words}
                break
        name = chain[0]["name"] if chain and chain[0]["kind"] == 50020 else ""
        return {**out, "kind": "text", "text": name} if len(name) > 40 else out
    except (error, OSError, ValueError) as e:
        print("Could not see what is there:", repr(e), flush=True)
        return out


def around(it: dict) -> bytes | None:
    """A picture of the button and a little of what is round it, for a button without a name."""
    a, b, c, d = it["box"]
    image = page.shown(it["hwnd"], (a - 260, b - 160, c + 260, d + 160))
    return page.jpeg(image, 900) if image else None


# --- downloads ------------------------------------------------------------------------------------------------------
def download_folders() -> list[str]:
    """Where your browsers put things."""
    import json

    windows.load()
    import win32com.client
    out = []
    try:
        out.append(win32com.client.Dispatch("Shell.Application").NameSpace("shell:Downloads").Self.Path)
    except Exception:
        out.append(str(Path.home() / "Downloads"))
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    for root in (base / "Google/Chrome/User Data", base / "Microsoft/Edge/User Data"):
        try:
            last = json.loads((root / "Local State").read_text(encoding="utf-8")).get("profile", {}).get("last_used", "Default")
            chosen = json.loads((root / Path(str(last)).name / "Preferences").read_text(encoding="utf-8")).get("download", {}).get("default_directory")
            if chosen:
                out.append(chosen)
        except (OSError, ValueError, AttributeError):
            continue
    return [f for f in dict.fromkeys(out) if os.path.isdir(f)]


def coming_in(folders: list[str]) -> list[str]:
    """Downloads that are not finished. One that lies there untouched for ten minutes is a leftover."""
    out = []
    for folder in folders:
        try:
            for f in os.scandir(folder):
                if f.name.lower().endswith(PARTIAL) and time.time() - f.stat().st_mtime < 600:
                    out.append(f.path)
        except OSError:
            continue
    return out


def wait_for(paths: list[str], job, pause: float = 1.0) -> list[str]:
    """Until all of these downloads are over. What they have become; one that was stopped becomes nothing."""
    folders = {os.path.dirname(p) for p in paths}

    def there(): return {f.path: (f.stat().st_mtime, f.stat().st_size) for folder in folders for f in os.scandir(folder) if f.is_file()}
    before, left, done = there(), set(paths), []
    size = -1
    while left and job.going:
        job.over.wait(pause)
        now = there()
        size_now = sum(os.path.getsize(p) for p in left if p in now and os.path.exists(p))
        if size_now != size:
            size = size_now
            job.tell(f"{size / 1e6:.0f} MB so far" + (f", {len(left)} of them" if len(left) > 1 else ""))
        gone = {p for p in left if p not in now}
        if gone:
            job.over.wait(min(.6, pause))
            now = there()
            fresh = [p for p, at in now.items() if not p.lower().endswith(PARTIAL) and before.get(p) != at and p not in done]  # new, or changed since: an old file of the same name is not it
            known = [k for k in (os.path.splitext(p)[0] for p in gone) if k in fresh]  # "film.mp4.part" becomes "film.mp4"
            done += known if len(known) == len(gone) else fresh
            left -= gone
    return done


def tab_in_front(hwnd: int, views: list):
    """File Explorer gives every tab as a window of the same number: the one whose view you see."""
    if len(views) < 2:
        return views[0] if views else None
    import pythoncom
    from win32com.shell import shell
    top = windows.user32.FindWindowExW(wintypes.HWND(hwnd), None, "ShellTabWindowClass", None)  # the one on top is the tab you see
    for one in views:
        try:
            service = one._oleobj_.QueryInterface(pythoncom.IID_IServiceProvider)
            if service.QueryService(shell.SID_STopLevelBrowser, shell.IID_IShellBrowser).GetWindow() == top:
                return one
        except Exception as e:
            print("A tab of File Explorer did not answer:", repr(e), flush=True)
    return None


def explorer_view(hwnd: int):
    """The folder you see in this File Explorer window, or the desktop for 0. None for any other window."""
    windows.load()
    from win32com.client import Dispatch
    if hwnd and class_of(hwnd) in ("CabinetWClass", "ExploreWClass"):
        views = []
        for one in Dispatch("Shell.Application").Windows():
            try:
                if int(one.HWND) == hwnd:
                    views.append(one)
            except Exception:  # one that is just closing
                continue
        return tab_in_front(hwnd, views)
    if not hwnd or class_of(hwnd) in ("Progman", "WorkerW"):
        import comtypes.client
        return comtypes.client.CreateObject("Shell.Application", dynamic=True).Windows().FindWindowSW(0, None, 8, 0, 1)
    return None


def folder_in(hwnd: int) -> str:
    """The folder that is open in this File Explorer window, if it is a real one. What else can be open there, and what is selected: see selection.py."""
    import selection
    if class_of(hwnd) in ("Progman", "WorkerW"):
        return ""
    return (selection.place(hwnd) or {}).get("path", "")


# --- what can be seen of a folder ---------------------------------------------------------------------------------
def desktop_folder() -> str:
    import keep
    return next((path for name, path in keep.places() if name == "Desktop"), "")


def items_view(hwnd: int):
    """The part of a File Explorer window, or of the desktop, that holds the files."""
    auto, _ = windows.uia()
    top = auto.ElementFromHandle(hwnd)
    one = top.FindFirst(4, auto.CreatePropertyCondition(30012, "UIItemsView"))
    return one or top.FindFirst(4, auto.CreatePropertyCondition(30012, "SysListView32"))


def is_in(hwnd: int, name: str) -> bool:
    """Is it in the folder of that window, also when you would have to scroll to see it?"""
    folder = folder_in(hwnd) if hwnd else desktop_folder()
    if folder and os.path.lexists(os.path.join(folder, name)):
        return True
    try:  # an icon without a file there: the Recycle Bin, a drive, a shortcut that everybody on this PC has
        return (not folder or not hwnd) and any(one_called(explorer_view(hwnd), n) for n in dict.fromkeys((name, os.path.splitext(name)[0])))
    except Exception as e:
        print("File Explorer did not say whether that is there:", repr(e)[:160], flush=True)
        return False


def items_in(view) -> list[tuple]:
    """(the element, its name) of each file and folder that is on the screen or near it."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    ask.AddProperty(30005)
    found = view.FindAllBuildCache(4, auto.CreateOrCondition(auto.CreatePropertyCondition(30003, 50007), auto.CreatePropertyCondition(30003, 50029)), ask)
    return [(found.GetElement(i), str(found.GetElement(i).CachedName or "")) for i in range(found.Length)]


def item_called(there: list, name: str):
    """Explorer may leave the end of a file's name out."""
    want, stem = name.casefold(), os.path.splitext(name)[0].casefold()
    return next((e for e, n in there if n.casefold() == want), None) or next((e for e, n in there if n.casefold() == stem), None)


def bring_item(hwnd: int, name: str) -> bool:
    """Scrolls a folder window to that file or folder. Nothing gets selected."""
    try:
        view = explorer_view(hwnd)
        item = (view.Document.Folder.ParseName(name) or one_called(view, name) or one_called(view, os.path.splitext(name)[0])) if view else None
        if item is None:
            return False
        view.Document.SelectItem(item, 8)
        return True
    except Exception as e:
        print("File Explorer did not scroll there:", repr(e), flush=True)
        return False
