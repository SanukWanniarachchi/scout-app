"""Which window is it, and what is open in it? Titles, programs and addresses only; the words in a window are read by reader.py, and only when you ask."""

from __future__ import annotations

import ctypes
import functools
import os
import re
import sys
import threading
from ctypes import wintypes
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
for name in ("GetWindowTextW", "GetWindowThreadProcessId", "IsWindow", "IsIconic", "ShowWindow", "SetForegroundWindow", "IsWindowVisible"):
    getattr(user32, name).argtypes = {"GetWindowTextW": [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], "GetWindowThreadProcessId": [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)],
                                      "ShowWindow": [wintypes.HWND, ctypes.c_int]}.get(name, [wintypes.HWND])
BROWSERS = frozenset("chrome msedge firefox brave opera vivaldi".split())
NICE = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "code": "VS Code", "notepad": "Notepad", "explorer": "File Explorer", "acrobat": "Acrobat", "mspaint": "Paint", "snippingtool": "Snipping Tool", "windowsterminal": "Windows Terminal", "cmd": "Command Prompt"}
FILE = re.compile(r"([^\\/:*?\"<>|\r\n]+\.(?:docx?|pdf|txt|md|xlsx?|xlsm|csv|pptx?|rtf|odt|py|js|ts|html?|css|json|java|c|cpp|cs|ipynb|png|jpe?g|psd|mp4|mkv))\b", re.I)
SECRET = re.compile(r"token|auth|session|sid|code|key|sig|pass|secret|ticket|nonce", re.I)
user32.GetForegroundWindow.restype = wintypes.HWND
local = threading.local()


loading, loaded = threading.Lock(), threading.Event()


def load(join: bool = True) -> None:
    """The two libraries that talk to other programs, loaded once and in a thread of their own. Whichever thread loads one of them is
    set to one way of working for good, and then can't use the other. That thread stays and sleeps: when the last one signs off,
    Windows clears away all that they share, also what another is still letting go of. join: this thread will use Windows' reader."""
    with loading:
        if not loaded.is_set():
            def go():
                try:
                    sys.coinit_flags = 0
                    import comtypes.client  # noqa: F401
                    import pythoncom  # noqa: F401
                    import win32com.client  # noqa: F401
                    try:
                        comtypes.CoInitializeEx(0)
                    except OSError:
                        pass
                finally:
                    loaded.set()
                threading.Event().wait()
            threading.Thread(target=go, name="Kettle loads", daemon=True).start()
            loaded.wait()
    if join:
        import comtypes
        try:
            comtypes.CoInitializeEx(0)
            local.times = getattr(local, "times", 0) + 1
        except OSError as e:
            if e.winerror != -2147417850:  # it is set already, the other way: that works too
                raise


def let_go() -> None:
    """A thread that ends tells Windows that it is done. Otherwise something of it stays behind each time."""
    for name in ("auto", "ui"):
        if hasattr(local, name):
            delattr(local, name)
    for _ in range(getattr(local, "times", 0)):
        sys.modules["comtypes"].CoUninitialize()
    local.times = 0


def uia():
    """Windows' own reader for other programs. One for each thread; it must not be called on the thread that draws him."""
    if not hasattr(local, "auto"):
        load()
        import comtypes
        import comtypes.client
        with loading:  # one after the other: Windows refuses now and then when several ask at the same moment
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as ui
            local.ui, local.auto = ui, comtypes.client.CreateObject("{e22ad333-b25f-460c-83d0-0581107395c9}", interface=ui.IUIAutomation)
        try:
            limits = local.auto.QueryInterface(ui.IUIAutomation2)
            limits.ConnectionTimeout, limits.TransactionTimeout = 1500, 6000
        except (comtypes.COMError, AttributeError):
            pass
    return local.auto, local.ui


def there(hwnd: int) -> bool:
    """Is this window still there at all, also when it is minimised?"""
    return bool(hwnd and user32.IsWindow(hwnd))


def title(hwnd: int) -> str:
    text = ctypes.create_unicode_buffer(400)
    user32.GetWindowTextW(hwnd, text, 400)
    return text.value


def program(hwnd: int) -> str:
    """The whole path of the program it belongs to, or nothing."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    door = kernel32.OpenProcess(0x1000, False, pid.value) if pid.value else None
    if not door:
        return ""
    size = wintypes.DWORD(600)
    text = ctypes.create_unicode_buffer(600)
    ok = kernel32.QueryFullProcessImageNameW(door, 0, text, ctypes.byref(size))
    kernel32.CloseHandle(door)
    return text.value if ok else ""


def short(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0].casefold()


@functools.lru_cache(maxsize=300)
def own_name(path: str) -> str:
    """What the program calls itself in its own file, if it says so."""
    try:
        import win32api
        lang, page = win32api.GetFileVersionInfo(path, r"\VarFileInfo\Translation")[0]
        name = str(win32api.GetFileVersionInfo(path, rf"\StringFileInfo\{lang:04x}{page:04x}\FileDescription") or "").strip()
    except Exception:  # it has no name, or lets nobody look
        return ""
    return name if 1 < len(name) < 40 and not name.lower().endswith(".exe") else ""


def called(path: str) -> str:
    return NICE.get(short(path)) or own_name(path) or os.path.splitext(os.path.basename(path))[0].capitalize()


def of(hwnd: int) -> str:
    """The name of the program that this window belongs to. An app of Windows sits in a frame that is the same for all of them: then its title says it."""
    exe = program(hwnd)
    return title(hwnd).split(" - ")[-1].strip() or called(exe) if short(exe) == "applicationframehost" else called(exe)


def subject(text: str, exe: str = "") -> str:
    """The title without the name of the program, a count of messages or a star for "not saved"."""
    text = re.sub(r"^\(\d+\+?\)\s*|^[*●•]\s*|\s+and \d+ more pages?\b.*$", "", text.replace("\u200b", "")).strip()
    parts = re.split(r"\s+[-–—|]\s+", text)
    names = {short(exe), called(exe).casefold(), "google chrome", "microsoft edge", "microsoft​ edge", "mozilla firefox", "visual studio code", "word", "excel", "powerpoint", "notepad", "adobe acrobat reader (64-bit)", "file explorer", "compatibility mode", "personal", "protected view", "read-only", "saved", "last saved by user"}
    while len(parts) > 1 and (parts[-1].casefold().strip("[]() ") in names or re.fullmatch(r"(?i)profile \d+|saved to .*", parts[-1])):
        parts.pop()
    return " - ".join(parts).strip(" *●•") or text


def private(text: str, exe: str) -> bool:
    """Windows he takes no note of."""
    return bool(re.search(r"\b(?:inprivate|incognito|private browsing)\b", text, re.I)) or short(exe) in {"1password", "bitwarden", "keepass", "keepassxc", "lastpass", "dashlane", "nordpass", "protonpass", "credentialuibroker"}


def clean(url: str) -> str:
    """An address without anything in it that lets somebody in. Empty when it is no web page."""
    try:
        at = urlsplit(url)
        if at.scheme not in ("http", "https") or not at.hostname:
            return ""
        host = at.hostname + (f":{at.port}" if at.port else "")
    except ValueError:
        return ""
    return urlunsplit((at.scheme, host, at.path, urlencode([(k, v) for k, v in parse_qsl(at.query) if not SECRET.search(k) and len(v) < 80]), ""))


def document(hwnd: int):
    """The largest page in a window, as (element, its address)."""
    auto, ui = uia()
    found, best = auto.ElementFromHandle(hwnd).FindAll(4, auto.CreatePropertyCondition(30003, 50030)), (0, None, "")
    for one in map(found.GetElement, range(found.Length)):
        r = one.CurrentBoundingRectangle
        size = max(0, r.right - r.left) * max(0, r.bottom - r.top)
        if size > 40_000 and size > best[0]:
            best = size, one, str(one.GetCurrentPropertyValue(30045) or "")
    return best[1:]


def address(hwnd: int) -> str:
    """Where a browser is. Its page is the first document in it, so there is no need to go through everything on it."""
    try:
        auto, _ = uia()
        one = auto.ElementFromHandle(hwnd).FindFirst(4, auto.CreatePropertyCondition(30003, 50030))
        found = str(one.GetCurrentPropertyValue(30045) or "") if one else ""
        return found if found.startswith(("http", "file")) else document(hwnd)[1]
    except Exception:  # the program is busy or closing; it is only a help
        return ""


def about(hwnd: int, deep: bool = False) -> dict:
    """What is known of a window. deep: also the address of a web page, which takes a moment and must not be asked on the thread that draws him."""
    exe, text = program(hwnd), title(hwnd)
    it = {"hwnd": hwnd, "exe": exe, "title": text, "subject": subject(text, exe), "url": "", "file": ""}
    if short(exe) in BROWSERS:
        url = address(hwnd) if deep else ""
        it["url"] = clean(url)
        if url.startswith("file:///"):
            from PyQt6.QtCore import QUrl
            it["file"] = QUrl(url).toLocalFile().replace("/", "\\")
    elif hit := FILE.search(it["subject"]):
        it["file"] = hit[1].strip()  # only its name; where it is has to be looked up
    return it


def same_page(a: str, b: str) -> bool:
    return bool(a) and a.split("#")[0].rstrip("/") == b.split("#")[0].rstrip("/")


class Nudge(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("x", ctypes.c_long), ("y", ctypes.c_long), ("data", wintypes.DWORD), ("what", wintypes.DWORD), ("when", wintypes.DWORD), ("more", ctypes.c_void_p)]


did = 1, 0  # when he last sent Windows anything himself, a nudge or keys, by Windows' own clock


def sends(events, n: int, size: int) -> int:
    """Everything that he presses himself goes through here. Else his own keys look like yours, and he would think that you scroll or type."""
    global did
    began = kernel32.GetTickCount() & 0xFFFFFFFF
    did = began - 16, began + 1000  # until it has been sent: he can be looking just now
    try:
        return user32.SendInput(n, events, size)
    finally:
        did = began - 16, (kernel32.GetTickCount() & 0xFFFFFFFF) + 30


def by_him(tick: int) -> bool:
    return did[0] <= tick <= did[1]


nudged = 0, 0  # when he did that last, by Windows' own clock: that was not you


def nudge() -> None:
    """A mouse message in which nothing moves and nothing is pressed. Once the PC has been left alone for a while, Windows ignores a program that puts a window in front, until there is some input again."""
    global nudged
    began = kernel32.GetTickCount() & 0xFFFFFFFF
    sends(ctypes.byref(Nudge()), 1, ctypes.sizeof(Nudge))
    nudged = began, (kernel32.GetTickCount() & 0xFFFFFFFF) + 30


def is_front(hwnd: int) -> bool:
    """Did it really come in front? Windows can refuse. A box that it opened counts, another window of the same program doesn't."""
    front = user32.GetForegroundWindow() or 0
    return front == hwnd or bool(front) and user32.GetAncestor(wintypes.HWND(front), 3) == user32.GetAncestor(wintypes.HWND(hwnd), 3) != 0  # 3: the one that all of it belongs to


def bring(hwnd: int, text: str = "") -> bool:
    """Back in front, if it is still there and still about the same. True says that it is there, not that Windows let him: see is_front."""
    if not hwnd or not user32.IsWindow(hwnd) or text and subject(title(hwnd), program(hwnd)) != text:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if not user32.SetForegroundWindow(hwnd) or user32.GetForegroundWindow() != hwnd:
        nudge()
        user32.SetForegroundWindow(hwnd)
    if user32.GetForegroundWindow() != hwnd:  # or ask together with the program that is in front
        here, there = kernel32.GetCurrentThreadId(), user32.GetWindowThreadProcessId(user32.GetForegroundWindow() or 0, None)
        if there and there != here and user32.AttachThreadInput(here, there, True):
            user32.SetForegroundWindow(hwnd)
            user32.AttachThreadInput(here, there, False)
    return True
