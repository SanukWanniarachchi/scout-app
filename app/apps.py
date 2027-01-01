"""Programs, sites, folders, drives and settings you can name. The programs are those in Windows' own Start list, on your desktop and on your taskbar; nothing else is looked through."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import quote

import windows

SAME = {"windows explorer": "file explorer", "my files": "file explorer", "vs code": "visual studio code", "vscode": "visual studio code", "explorer": "file explorer", "files": "file explorer", "file manager": "file explorer", "calc": "calculator", "chrome": "google chrome", "edge": "microsoft edge",
        "browser": "google chrome", "powerpoint": "powerpoint", "cmd": "command prompt", "whats app": "whatsapp", "acrobat": "adobe acrobat", "store": "microsoft store", "snip": "snipping tool", "photoshop": "adobe photoshop"}
SITES = {"youtube": "https://www.youtube.com/", "gmail": "https://mail.google.com/", "google": "https://www.google.com/", "google drive": "https://drive.google.com/", "drive": "https://drive.google.com/", "google docs": "https://docs.google.com/",
         "google maps": "https://www.google.com/maps", "maps": "https://www.google.com/maps", "google calendar": "https://calendar.google.com/", "github": "https://github.com/", "wikipedia": "https://www.wikipedia.org/", "reddit": "https://www.reddit.com/",
         "netflix": "https://www.netflix.com/", "chatgpt": "https://chatgpt.com/", "claude": "https://claude.ai/", "linkedin": "https://www.linkedin.com/", "facebook": "https://www.facebook.com/", "instagram": "https://www.instagram.com/", "twitter": "https://x.com/",
         "outlook": "https://outlook.live.com/", "whatsapp": "https://web.whatsapp.com/", "translate": "https://translate.google.com/", "google translate": "https://translate.google.com/", "spotify": "https://open.spotify.com/", "stack overflow": "https://stackoverflow.com/", "amazon": "https://www.amazon.com/"}
SPELT = {"youtube": "YouTube", "github": "GitHub", "chatgpt": "ChatGPT", "linkedin": "LinkedIn", "whatsapp": "WhatsApp"}
FOLDERS = {"downloads": "Downloads", "documents": "Documents", "desktop": "Desktop", "pictures": "Pictures", "photos": "Pictures", "music": "Music", "videos": "Videos"}
NOT_IT = re.compile(r"\b(?:uninstall|website|documentation|manuals?|help|readme|release notes|support cent(?:er|re)|reset preferences|user guide|skinned)\b", re.I)
SETTINGS = {  # what you say: Windows' own name for that page
    "bluetooth": "bluetooth", "devices": "connecteddevices", "wifi": "network-wifi", "wi fi": "network-wifi", "internet": "network-status", "network": "network-status", "vpn": "network-vpn", "hotspot": "network-mobilehotspot", "airplane mode": "network-airplanemode",
    "display": "display", "screen": "display", "brightness": "display", "night light": "nightlight", "sound": "sound", "audio": "sound", "volume": "sound", "notification": "notifications", "notifications": "notifications", "power": "powersleep", "battery": "powersleep",
    "sleep": "powersleep", "storage": "storagesense", "disk": "storagesense", "update": "windowsupdate", "updates": "windowsupdate", "windows update": "windowsupdate", "mouse": "mousetouchpad", "touchpad": "devices-touchpad", "keyboard": "typing", "typing": "typing",
    "printer": "printers", "printers": "printers", "background": "personalization-background", "wallpaper": "personalization-background", "personalization": "personalization", "theme": "themes", "themes": "themes", "color": "colors", "colors": "colors", "colour": "colors",
    "dark mode": "colors", "lock screen": "lockscreen", "taskbar": "taskbar", "start menu": "personalization-start", "app": "appsfeatures", "apps": "appsfeatures", "programs": "appsfeatures", "default app": "defaultapps", "default apps": "defaultapps", "startup": "startupapps",
    "account": "yourinfo", "accounts": "yourinfo", "sign in": "signinoptions", "password": "signinoptions", "time": "dateandtime", "date": "dateandtime", "date and time": "dateandtime", "language": "regionlanguage", "region": "regionformatting", "privacy": "privacy",
    "camera": "privacy-webcam", "microphone": "privacy-microphone", "mic": "privacy-microphone", "location": "privacy-location", "accessibility": "easeofaccess", "about": "about", "system": "about"}
USB = r"(?:my |the )?(?:usb(?: stick| drive| key)?|flash drive|memory stick|pen ?drive|thumb drive|external (?:drive|disk|hard drive)|sd card|memory card)"
DRIVE = re.compile(r"(?:the |my )?(?:(?:local |hard )?(?:drive|disk|disc|volume) (?P<a>[a-z])|(?P<b>[a-z])[ -]?(?:drive|disk|disc)(?: colon)?|(?P<c>[a-z])(?: colon)?)")
_kept: tuple[float, list] = (0.0, [])
_lock = threading.Lock()


def plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w.+#]+", " ", text.casefold()).split()).strip(". ")


def programs() -> list[dict]:
    """The Start list, and what else you have on your desktop and taskbar: [{"name", "id"}]. Half a second the first time, so never from the window."""
    global _kept
    with _lock:
        if time.monotonic() - _kept[0] < 600 and _kept[1]:
            return _kept[1]
        windows.load(False)
        import pythoncom
        from win32com.client import Dispatch

        def read() -> list:
            return [{"name": str(i.Name), "id": str(i.Path)} for i in Dispatch("Shell.Application").NameSpace("shell:AppsFolder").Items() if i.Name and i.Path]
        pythoncom.CoInitialize()
        try:
            all_ = read()
            had = {plain(a["name"]) for a in all_}
            _kept = time.monotonic(), all_ + [a for a in shortcuts() if plain(a["name"]) not in had]
        finally:
            pythoncom.CoUninitialize()
        return _kept[1]


def shortcuts() -> list[dict]:
    """What you have put on your desktop and your taskbar. Some programs are only there."""
    out = {}
    for folder in (Path.home() / "Desktop", Path(os.environ.get("OneDrive") or Path.home()) / "Desktop", Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop",
                   Path(os.environ.get("APPDATA", "")) / "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar"):
        try:
            for one in sorted(folder.glob("*.lnk")):
                out.setdefault(plain(one.stem), {"kind": "shell", "name": one.stem, "id": str(one)})
        except OSError:
            continue
    return list(out.values())


def likely() -> list[str]:
    """Names of programs you probably say, for his hearing."""
    return list(dict.fromkeys(["Chrome", "Edge", "File Explorer", "Word", "Excel", "PowerPoint", "Spotify", "WhatsApp", "VS Code", *(a["name"][:30] for a in shortcuts())]))[:24]


def drives() -> list[dict]:
    """The disks and sticks that are in it now. Not those of another computer: they can take long to answer."""
    ask, out = ctypes.WinDLL("kernel32"), []
    there = ask.GetLogicalDrives()
    for i in range(26):
        root = f"{chr(65 + i)}:\\"
        if not there >> i & 1 or (kind := ask.GetDriveTypeW(ctypes.c_wchar_p(root))) not in (2, 3):
            continue
        name = ctypes.create_unicode_buffer(261)
        if not ask.GetVolumeInformationW(ctypes.c_wchar_p(root), name, 261, None, None, None, None, 0):
            continue  # a card reader without a card
        try:
            room = shutil.disk_usage(root)
        except OSError:
            continue
        out.append({"letter": root[0], "label": name.value or ("USB drive" if kind == 2 else "Local Disk"), "free": room.free / 1e9, "whole": room.total / 1e9, "usb": kind == 2})
    return out


def drive(said: str) -> dict | None:
    """A drive by its letter or its name. {"missing": what you named, "there": the ones there are} when it isn't in this PC."""
    want = plain(said)
    by_letter, usb = DRIVE.fullmatch(want), re.fullmatch(USB, want)
    all_ = drives()
    as_place = lambda d: {"kind": "shell", "name": f"{d['label']} ({d['letter']}:)", "id": f"{d['letter']}:\\", "path": f"{d['letter']}:\\"}
    if usb:
        sticks = [d for d in all_ if d["usb"]]
        return as_place(sticks[0]) if len(sticks) == 1 else {"missing": "USB stick" if not sticks else "", "there": [as_place(d) for d in sticks]}
    if by_letter:
        letter = (by_letter["a"] or by_letter["b"] or by_letter["c"]).upper()
        if hit := next((d for d in all_ if d["letter"] == letter), None):
            return as_place(hit)
        return None if by_letter["c"] else {"missing": f"{letter} drive", "there": [as_place(d) for d in all_]}
    bare = re.sub(r"^(?:the|my) ", "", want)
    named = [d for d in all_ if bare in ((label := plain(d["label"])), f"{label} drive", f"{label} disk", f"{label} {d['letter'].lower()}", f"{label} {d['letter'].lower()} drive")]
    return as_place(named[0]) if len(named) == 1 else {"missing": "", "there": [as_place(d) for d in named]} if named else None


def inside(said: str) -> tuple[str, str] | None:
    """"the scout folder on the d drive": (what you look for, the folder it is in)."""
    m = re.fullmatch(r"(.+?) (?:on|in|inside|from|under) (.+)", said.strip(" .?!"), re.I)
    if not m:
        return None
    where = plain(re.sub(r"^(?:the|my)\s+|\s+folder$", "", m[2].strip(), flags=re.I))
    if where in FOLDERS:
        import keep
        root = next((p for name, p in keep.places() if name == FOLDERS[where]), "")
    else:
        root = (drive(m[2]) or {}).get("path", "")
    return (m[1].strip(), root) if root else None


def within(name: str, root: str, stop=lambda: False, seconds: float = 3, deepest: int = 3) -> list[dict]:
    """Folders and files of that name in there, at most four folders deep (deepest + 1), the nearest first."""
    import find
    folder = bool(re.search(r"\bfolder\b", name, re.I))
    want = " ".join(re.sub(r"\b(?:the|my|folder|file)\b", " ", name, flags=re.I).split())
    waiting, out, until = [(root, 0)], [], time.monotonic() + seconds
    while waiting and want and not stop() and time.monotonic() < until and len(out) < 40:
        place, deep = waiting.pop(0)
        try:
            with os.scandir(place) as all_:
                for one in all_:
                    if one.name.startswith((".", "$", "~$")):
                        continue
                    is_folder = one.is_dir(follow_symlinks=False)
                    if (is_folder or not folder) and find.has_all(one.name, want):
                        out.append((deep, not find.same_name(one.name if is_folder else os.path.splitext(one.name)[0], want) and not find.same_name(one.name, want), not is_folder, {"kind": "shell", "name": one.name, "id": one.path}))
                    elif is_folder and deep < deepest and one.name.casefold() not in ("windows", "node_modules", "appdata", "programdata", "__pycache__", "site-packages"):
                        waiting.append((one.path, deep + 1))
        except OSError:
            continue
    out.sort(key=lambda o: o[:3])
    best = [o for o in out if o[:3] == out[0][:3]] if out else []
    return [o[3] for o in best][:5]


def folder_called(name: str, near: str = "", stop=lambda: False, exact: bool = False) -> str:
    """Where the folder of that name is: the one that is open in front (near), in it, in your own folders, or near the top of a drive.
    One that is called just that goes before one that only has those words in its name. exact: nothing else will do."""
    import find
    import keep
    bare = re.sub(r"^(?:the|my|this)\s+|\s+folder$", "", name.strip(" .?!"), flags=re.I)
    want, part = find.pieces(bare), ""
    if not want:
        return ""
    if near and find.same_name(os.path.basename(near.rstrip("\\")), bare):
        return near
    for root, seconds, deepest in ([(near, 2, 3)] if near else []) + [(root, 1, 3) for _, root in keep.places()] + [(f"{d['letter']}:\\", 1, 1) for d in drives()]:
        for hit in within(f"{bare} folder", root, stop, seconds, deepest):
            if os.path.isdir(hit["id"]):
                if find.same_name(hit["name"], bare):
                    return hit["id"]
                part = part or hit["id"]
    return "" if exact else part


SEARCH = {"google": "https://www.google.com/search?q=", "youtube": "https://www.youtube.com/results?search_query=", "images": "https://www.google.com/search?udm=2&q=", "maps": "https://www.google.com/maps/search/", "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
          "amazon": "https://www.amazon.com/s?k=", "github": "https://github.com/search?q=", "reddit": "https://www.reddit.com/search/?q=", "netflix": "https://www.netflix.com/search?q=", "spotify": "https://open.spotify.com/search/"}


def searching(words: str, where: str = "") -> dict:
    """The page with the results. A site he has no address for is searched through Google."""
    site = plain(where).removeprefix("www ").removesuffix(" com").strip() or "google"
    known = SEARCH.get(site) or SEARCH.get(site.removeprefix("google "))
    there = "" if known else where.split("//")[-1].split("/")[0] if "." in where else where
    return {"kind": "link", "name": f"{words[:50]} on {(where or 'Google')[:20]}", "url": (known or SEARCH["google"]) + quote(f"{words} {f'site:{there}' if '.' in there else there}".strip(), safe="")}


def setting(said: str) -> dict | None:
    """One page of Windows' settings."""
    want = plain(said)
    m = re.fullmatch(r"(?:the |my |windows )?(.+?) settings?|settings? (?:for|of) (?:the |my )?(.+)", want)
    name = m and (m[1] or m[2])
    page = SETTINGS.get(name or "") or SETTINGS.get((name or "").rstrip("s"))
    return {"kind": "shell", "name": f"the {name} settings", "id": f"ms-settings:{page}"} if page else None


def exact(said: str, all_: list[dict]) -> list[dict]:
    """Only a program that is called just that."""
    want = plain(re.sub(r"^(?:the|my)\s+|\s+(?:app|program|application)$", "", said.strip(), flags=re.I))
    names = {want, SAME.get(want, want)}
    return [a for a in all_ if plain(a["name"]) in names][:1]


def fitting(said: str, all_: list[dict]) -> list[dict]:
    """The programs you can mean, the best first. One: that is it. Whole words count; a guess is never made of half a word."""
    want = plain(re.sub(r"^(?:the|my|a|an)\s+|\s+(?:app|program|application)$", "", said.strip(), flags=re.I))
    if not want:
        return []
    for name in dict.fromkeys((want, SAME.get(want, want))):
        same = [a for a in all_ if plain(a["name"]) == name or plain(a["name"]).replace(" ", "") == name.replace(" ", "")]
        if same:
            return same[:1]
    want = SAME.get(want, want)
    part = [a for a in all_ if re.search(rf"(?:^| ){re.escape(want)}(?: |$)", plain(a["name"])) and (not NOT_IT.search(a["name"]) or NOT_IT.search(want))]
    first = [a for a in part if plain(a["name"]).startswith(want)]
    return sorted(first or part, key=lambda a: len(a["name"]))[:4]


def site(said: str) -> dict | None:
    """A site he knows by name, or an address you said yourself."""
    said = re.sub(r"^\s*(?:the|my)\s+", "", said, flags=re.I)
    want = plain(re.sub(r"\s+dot\s+", ".", re.sub(r"\s+(?:website|site|page|online|in (?:the|my) browser)$", "", said.strip(), flags=re.I)))
    if want in SITES:
        return {"kind": "link", "name": SPELT.get(want, want.title()), "url": SITES[want]}
    bare = re.sub(r"^https?://", "", re.sub(r"\s+dot\s+", ".", said.strip(), flags=re.I), flags=re.I)
    if re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,18}(?:/\S*)?", bare, re.I) and not re.search(r"\.(?:pdf|docx?|xlsx?|pptx?|txt|png|jpe?g|zip|csv|mp[34]|exe|bat|cmd|msi|lnk|js|py|html?)$", bare.split("/")[0], re.I):
        return {"kind": "link", "name": bare.split("/")[0], "url": "https://" + bare}
    return None


def folder(said: str) -> dict | None:
    want = plain(re.sub(r"^(?:the|my)\s+|\s+folder$", "", said.strip(), flags=re.I))
    if want == "recycle bin":
        return {"kind": "shell", "name": "the recycle bin", "id": "shell:RecycleBinFolder"}
    if want in ("this pc", "this computer", "my pc", "my computer", "pc", "computer"):
        return {"kind": "shell", "name": "This PC", "id": "shell:MyComputerFolder"}
    if want == "home":
        return {"kind": "shell", "name": "your own folder", "id": str(Path.home())}
    if want in FOLDERS:
        return {"kind": "shell", "name": FOLDERS[want], "id": f"shell:{'My ' if FOLDERS[want] in ('Pictures', 'Music') else ''}{FOLDERS[want]}".replace("shell:Documents", "shell:Personal").replace("shell:Videos", "shell:My Video")}
    return None


def start(it: dict) -> None:
    """As if you had pressed it in the Start menu."""
    where = it["id"] if it.get("kind") == "shell" else f"shell:AppsFolder\\{it['id']}"
    subprocess.Popen([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe"), where], close_fds=True)
