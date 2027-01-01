"""What is in Kettle's bag, on disk. No windows and no drawing in here.

A file stays where it is: he remembers its place and the number Windows gave it, so he finds it again when it is moved or renamed.
Only what has no file of its own (words, a picture out of a web page) is kept as a copy, in local/bag. Nothing leaves this PC."""

from __future__ import annotations

import ctypes
import html
import os
import re
import struct
import time
from ctypes import wintypes
from pathlib import Path
from urllib.parse import unquote, urlparse

from PyQt6.QtCore import QMimeData, QUrl
from PyQt6.QtGui import QImage

import store

KINDS = {"doc": "doc docx odt rtf txt md", "pdf": "pdf", "sheet": "xls xlsx xlsm ods", "slides": "ppt pptx key odp", "csv": "csv tsv", "zip": "zip rar 7z gz tar iso",
         "img": "png jpg jpeg webp gif bmp svg heic tif tiff ico", "code": "py js ts html css json xml sql java c cpp h cs rs go sh bat ps1 ipynb yml yaml toml",
         "film": "mp4 mkv mov avi webm wmv", "sound": "mp3 wav flac m4a ogg wma"}
KIND = {end: kind for kind, ends in KINDS.items() for end in ends.split()}
LARGEST = 80_000_000  # a picture or attachment that has no file of its own
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateFileW.restype = kernel32.OpenFileById.restype = wintypes.HANDLE
kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel32.OpenFileById.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
kernel32.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class _Number(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("kind", ctypes.c_int), ("number", ctypes.c_uint64), ("rest", ctypes.c_uint64)]


def look_of(it: dict) -> tuple[str, str]:
    """Which small sheet stands for it, and the word on it."""
    if it["kind"] in ("text", "link"):
        return it["kind"], ""
    if it.get("folder") or it.get("holds"):
        return "folder", ""
    end = it["name"].rpartition(".")[2].lower() if "." in it["name"] else ""
    return KIND.get(end, "other"), end.upper()[:4] or "FILE"


def by_number(path: str, number: int) -> str | None:
    """Where the file with this number is now, on the same disk. Windows knows it at once, whatever it is called."""
    root = os.path.splitdrive(path)[0] + "\\"
    if not number or number >= 1 << 64:
        return None
    bad, share, folder = wintypes.HANDLE(-1).value, 7, 0x02000000
    disk = kernel32.CreateFileW(root, 0, share, None, 3, folder, None)
    if disk in (None, bad):
        return None
    try:
        file = kernel32.OpenFileById(disk, ctypes.byref(_Number(ctypes.sizeof(_Number), 0, number, 0)), 0, share, None, folder)
        if file in (None, bad):
            return None
        try:
            name = ctypes.create_unicode_buffer(4096)
            if not kernel32.GetFinalPathNameByHandleW(file, name, 4096, 0):
                return None
            got = name.value
            return "\\" + got[7:] if got.startswith("\\\\?\\UNC") else got.removeprefix("\\\\?\\")
        finally:
            kernel32.CloseHandle(file)
    finally:
        kernel32.CloseHandle(disk)


def check(it: dict) -> dict:
    """Is the file still there? Returns what has changed. May be slow on a network disk, so never call it from the window."""
    try:
        there = os.stat(it["path"])
        return {"state": "", "number": there.st_ino, "changed": there.st_mtime}
    except OSError:
        pass
    new = by_number(it["path"], it.get("number", 0))
    if new and "\\$recycle.bin\\" in new.lower():
        return {"state": "lost", "why": "It is in the Recycle Bin."}
    if new:
        try:
            return {"state": "", "path": new, "name": os.path.basename(new), "changed": os.stat(new).st_mtime}
        except OSError:
            pass
    return {"state": "lost", "why": "It may be deleted, or on another disk."}


def near(path: str) -> bool:
    """On a disk of this PC, so that asking for it takes no time."""
    return not path.startswith("\\\\") and kernel32.GetDriveTypeW(os.path.splitdrive(path)[0] + "\\") != 4


REAL = {"Desktop": "Desktop", "Documents": "Personal", "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}", "Pictures": "My Pictures", "Videos": "My Video", "Music": "My Music"}


def moved() -> list[tuple[str, str]]:
    """Where Windows really keeps them: you can have put them on another drive."""
    import winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            for name, value in REAL.items():
                try:
                    out.append((name, os.path.expandvars(winreg.QueryValueEx(key, value)[0])))
                except OSError:
                    continue
    except OSError:
        pass
    return out


def places() -> list[tuple[str, str]]:
    """Where you are likely to have put it."""
    home, seen, out = Path.home(), set(), moved()
    cloud = [Path(os.environ[n]) for n in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer") if os.environ.get(n)]
    for base in (home, *cloud):
        for name in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music"):
            out.append((name, str(base / name)))
    out += [("OneDrive", str(c)) for c in cloud]
    return [(n, p) for n, p in out if os.path.isdir(p) and not (os.path.normcase(p) in seen or seen.add(os.path.normcase(p)))]


def search(name: str, near: str, tell, stop, roots=None, seconds: float = 45) -> str | None:
    """The newest file with this name in your own folders. tell(place) says where he is looking, stop() whether to give up."""
    until, want, best = time.monotonic() + seconds, name.lower(), None
    up = os.path.dirname(os.path.dirname(near))
    first = [("where it was", up)] if up and os.path.dirname(up) != up and os.path.isdir(up) else []
    seen = set()
    for label, root in [*first, *(places() if roots is None else roots)]:
        tell(label)
        for folder, inside, files in os.walk(root):
            if stop() or time.monotonic() > until:
                return best and best[1]
            inside[:] = [d for d in inside if not d.startswith((".", "$")) and d not in ("node_modules", "__pycache__", "AppData") and os.path.normcase(os.path.join(folder, d)) not in seen]
            seen.add(os.path.normcase(folder))
            for one in (*files, *inside):
                if one.lower() == want:
                    path = os.path.join(folder, one)
                    try:
                        best = max(best or (0, ""), (os.stat(path).st_mtime, path))
                    except OSError:
                        pass
        if best:
            return best[1]
    return None


def begin(text: str) -> str:
    """A line begins with a capital."""
    return text[:1].upper() + text[1:]


def ago(when: float, now: float | None = None) -> str:
    past = (now or time.time()) - when
    if past < 90:
        return "just now"
    for size, name in ((3600, "minute"), (86400, "hour"), (86400 * 14, "day")):
        if past < size:
            n = max(1, round(past / {"minute": 60, "hour": 3600, "day": 86400}[name]))
            return f"{n} {name}{'s' * (n > 1)} ago"
    day = time.localtime(when)
    return f"on {day.tm_mday} {time.strftime('%B %Y', day)}"


def clean(name: str) -> str:
    """Safe as the name of a file."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name).strip(" .")[:120]
    return "_" + name if name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"{n}{i}" for n in ("COM", "LPT") for i in range(1, 10))} else name or "Picture"


def first_words(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= 44 else line[:44].rsplit(" ", 1)[0] + "…"


class Store:
    def __init__(self, folder: Path) -> None:
        self.folder, self.file, self.last = folder, folder / "bag.json", 0
        self.items = store.read(self.file, [], lambda got: [i for i in got if isinstance(i, dict) and {"id", "kind", "name"} <= i.keys()])
        clear = not any(folder.glob("bag-unreadable-*"))  # a list that he once could not read still knows of copies: then clean nothing up, not at a later start either
        for it in self.items:
            it["state"] = ""
            self.last = max(self.last, it["id"])
        if clear:
            self.sweep()

    def sweep(self) -> None:
        """Copies of things you took out earlier. Only at the start, so that Undo always works."""
        kept = {os.path.normcase(i["path"]) for i in self.items if i.get("copy")}
        for one in (self.folder / "copies").glob("*"):
            if one.is_file() and os.path.normcase(str(one)) not in kept:
                try:
                    one.unlink()
                except OSError:
                    pass

    def save(self) -> None:
        store.soon(self.file, [{k: v for k, v in i.items() if k not in ("state", "why")} for i in self.items], neat=True)


    def add(self, new: dict) -> tuple[dict, bool]:
        """To the front. The same thing twice stays one thing. Also says whether it is new."""
        old = next((i for i in self.items if self.same(i, new)), None)
        if old:
            self.items.remove(old)
            old.update(new, state="")  # it is here, so it is not lost, wherever it was before
        else:
            self.last += 1
            old = {"id": self.last, "state": "", "kept": time.time(), **new}
            new = None
        self.items.insert(0, old)
        self.save()
        return old, new is None

    @staticmethod
    def same(a: dict, b: dict) -> bool:
        if a["kind"] != b["kind"]:
            return False
        if a["kind"] != "file":
            key = "text" if a["kind"] == "text" else "id" if a["kind"] == "shell" else "url"  # several things under one name have one too
            return a.get(key) == b.get(key)
        one, two = (os.path.normcase(i.get("path", "")) for i in (a, b))
        return one == two or bool(b.get("number")) and a.get("number") == b["number"] and os.path.splitdrive(one)[0] == os.path.splitdrive(two)[0]  # the same file, moved or renamed

    def remove(self, it: dict) -> int:
        at = self.items.index(it)
        self.items.pop(at)
        self.save()
        return at

    def put_back(self, it: dict, at: int) -> None:
        if it not in self.items:
            self.items.insert(at, it)
            self.save()

    def copy(self, name: str, write) -> str | None:
        """A copy for something without a file. write(path) returns whether it worked."""
        folder = self.folder / "copies"
        folder.mkdir(parents=True, exist_ok=True)
        stem, end = os.path.splitext(clean(name))
        path, n = folder / f"{stem}{end}", 2
        while path.exists():
            path, n = folder / f"{stem} {n}{end}", n + 1
        return str(path) if write(path) else None

    # --- what you drop on him -------------------------------------------------------------------
    def read(self, mime: QMimeData) -> list[dict]:
        """What is in a drop. Files first, then a picture, then an address, then words."""
        urls = mime.urls()
        files = [os.path.normpath(u.toLocalFile()) for u in urls if u.isLocalFile()]
        if files:
            return [self.of_file(f) for f in files]
        page, link = mime.html() if mime.hasHtml() else "", next((u.toString() for u in urls if u.scheme() in ("http", "https", "mailto")), "")
        loose = self.attached(mime, page)
        if loose:
            return loose
        if mime.hasImage():
            image, name = QImage(mime.imageData()), self.picture_name(link)
            path = None if image.isNull() else self.copy(name + ".png", lambda p: image.save(str(p), "PNG"))
            if path:
                return [{**self.of_file(path), "copy": True}]
        words = mime.text().strip() if mime.hasText() else ""
        if not link and re.fullmatch(r"https?://\S+", words):
            link = words
        if link:
            return [{"kind": "link", "url": link, "name": self.title_of(mime, page, link)}]
        return [{"kind": "text", "text": words[:200_000], "name": first_words(words)}] if words else []

    @staticmethod
    def of_file(path: str) -> dict:
        it = {"kind": "file", "name": os.path.basename(path) or path, "path": path, "number": 0}
        if not path.startswith("\\\\"):  # not on a network disk that may be asleep
            try:
                there = os.stat(path)
                it.update(number=there.st_ino, changed=there.st_mtime, folder=os.path.isdir(path))
            except OSError:
                pass
        return it

    @staticmethod
    def picture_name(link: str) -> str:
        name = os.path.splitext(unquote(urlparse(link).path.rpartition("/")[2]))[0]
        return name if 2 < len(name) < 60 else time.strftime("Picture %d %b %H.%M")

    @staticmethod
    def title_of(mime: QMimeData, page: str, link: str) -> str:
        """The words of the link, or else its address."""
        both = bytes(mime.data("text/x-moz-url")).decode("utf-16-le", "ignore").replace("\0", "").split("\n")  # Windows ends it with a zero
        found = both[1] if len(both) > 1 else re.sub(r"<[^>]+>", " ", "".join(re.findall(r"<a\b[^>]*>(.*?)</a>", page, re.S | re.I)[:1]))
        name = " ".join(html.unescape(found).split())
        if name and not name.startswith("http"):
            return first_words(name)
        at = urlparse(link)
        return first_words((at.netloc.removeprefix("www.") + unquote(at.path).rstrip("/")) or link)

    def attached(self, mime: QMimeData, page: str) -> list[dict]:
        """A picture from a web page or an attachment from a mail: Windows hands over its name and its contents, but no file."""
        about = bytes(mime.data('application/x-qt-windows-mime;value="FileGroupDescriptorW"'))
        if len(about) < 4 + 592 or page and "<img" not in page.lower():
            return []
        out, many = [], min(struct.unpack_from("<I", about)[0], (len(about) - 4) // 592, 20)
        for i in range(many):
            name = about[4 + 592 * i + 72:4 + 592 * (i + 1)].decode("utf-16-le", "ignore").split("\0")[0]
            if name.lower().endswith((".url", ".lnk")):
                continue
            inside = bytes(mime.data(f'application/x-qt-windows-mime;value="FileContents";index={i}'))
            if 0 < len(inside) <= LARGEST:
                path = self.copy(name, lambda p: p.write_bytes(inside))
                if path:
                    out.append({**self.of_file(path), "copy": True})
        return out


def out(items: dict | list) -> QMimeData:
    """What another program gets when you drag or copy it there. Files go as files; words and links as words, one under the other."""
    items = [items] if isinstance(items, dict) else items
    mime, files = QMimeData(), [QUrl.fromLocalFile(i["path"]) for i in items if i["kind"] == "file"]
    links, words = [QUrl(i["url"]) for i in items if i["kind"] == "link"], [i.get("text") or i["url"] for i in items if i["kind"] != "file"]
    if files or links and len(links) == len(items):
        mime.setUrls(files or links)
    if words:
        mime.setText("\n".join(words))
    return mime
