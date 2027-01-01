"""What is running on this PC, and closing one program the way its own X does.

Reading changes nothing. Closing only ever asks a program's windows to close: the program itself decides, so it can still
ask about unsaved work. Nothing is ever ended by force, and what really happened is looked up, never assumed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
import ctypes
from dataclasses import dataclass
import os
import re
import shutil
import threading
import time
import traceback
from typing import Any
from datetime import timezone
import winreg

import pywintypes
import win32api
import win32con
import win32gui
import win32process

from windows import load

PROTECTED_APPS = frozenset({"cmd", "powershell", "pwsh", "windowsterminal", "consent", "credentialuibroker", "lockapp", "keepass", "keepassxc", "1password", "bitwarden", "lastpass", "dashlane", "nordpass", "protonpass", "bdservicehost"})
PROTECTED_TITLES = ("windows security", "password manager", "bitdefender")

_MEASURE_S = .6  # how long is watched to see who is working
_SOON_S = 2.5  # a program that has not closed by now probably has a question
_PATIENCE_S = 60.0  # how long an answer to that question is waited for
_SETTLE_S = 1.2  # the last window is gone; its program needs a moment to end
_CLOAKED = 14  # Windows keeps such a window, but nobody sees it
WINDOWS_ITSELF, KETTLE = "Windows itself", "Kettle"
_WINDOWS_OWN = frozenset({
    "dwm.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "smss.exe", "wininit.exe", "svchost.exe", "registry",
    "memory compression", "memcompression", "secure system", "fontdrvhost.exe", "explorer.exe", "sihost.exe", "ctfmon.exe", "audiodg.exe",
    "system", "runtimebroker.exe", "taskhostw.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "searchhost.exe",
    "msmpeng.exe", "lsaiso.exe", "conhost.exe", "dllhost.exe", "wudfhost.exe", "applicationframehost.exe", "textinputhost.exe",
    "shellhost.exe", "lockapp.exe", "logonui.exe", "consent.exe", "wmiprvse.exe", "searchindexer.exe", "spoolsv.exe",
})


@dataclass(frozen=True)
class Process:
    pid: int
    exe: str
    born: int  # with the number this names one process for good: Windows hands numbers out again
    parent: int
    memory: int  # bytes only it uses
    used: int  # processor time so far, in 100 ns


@dataclass(frozen=True)
class Program:
    """Everything that runs under one name."""

    name: str
    mb: float
    cpu: float  # of the whole processor, in percent
    ids: tuple[tuple[int, int], ...] = ()  # (process number, when it began)
    exes: tuple[str, ...] = ()
    kind: str = ""  # "windows", "kettle", "guarded" or "" for an ordinary one


@dataclass(frozen=True)
class Running:
    programs: tuple[Program, ...]
    total_mb: float
    free_mb: float


# ---------- reading ----------
class _Name(ctypes.Structure):
    _fields_ = [("Length", ctypes.c_ushort), ("MaximumLength", ctypes.c_ushort), ("Buffer", ctypes.c_void_p)]


class _Row(ctypes.Structure):
    """SYSTEM_PROCESS_INFORMATION, as far as it is needed."""

    _fields_ = [
        ("Next", ctypes.c_ulong), ("Threads", ctypes.c_ulong), ("PrivateWorkingSet", ctypes.c_longlong), ("HardFaults", ctypes.c_ulong),
        ("HighThreads", ctypes.c_ulong), ("Cycles", ctypes.c_ulonglong), ("Create", ctypes.c_longlong), ("User", ctypes.c_longlong),
        ("Kernel", ctypes.c_longlong), ("Image", _Name), ("Base", ctypes.c_long), ("Pid", ctypes.c_void_p), ("Parent", ctypes.c_void_p),
    ]


class _Memory(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong),
        ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong),
    ]


def processes() -> dict[int, Process]:
    """Every process at this moment."""
    ask = ctypes.WinDLL("ntdll").NtQuerySystemInformation
    ask.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    ask.restype = ctypes.c_ulong
    room = 1 << 20
    for _ in range(8):
        buffer, needs = ctypes.create_string_buffer(room), ctypes.c_ulong()
        status = ask(5, buffer, room, ctypes.byref(needs))
        if status != 0xC0000004:  # it did not fit
            break
        room = max(room, needs.value) + (1 << 18)
    if status:
        raise OSError("Windows did not give the list of programs")
    out: dict[int, Process] = {}
    at, start = 0, ctypes.addressof(buffer)
    while True:
        row = _Row.from_address(start + at)
        name = ctypes.wstring_at(row.Image.Buffer, row.Image.Length // 2) if row.Image.Buffer else ""
        if row.Pid and name:
            pid = int(row.Pid)
            out[pid] = Process(pid, name, row.Create, int(row.Parent or 0), row.PrivateWorkingSet, row.User + row.Kernel)
        if not row.Next:
            return out
        at += row.Next


def memory() -> tuple[float, float]:
    """All of it and what is free, in MB."""
    now = _Memory(size=ctypes.sizeof(_Memory))
    if not ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(now)):
        raise OSError("Windows did not say how much memory there is")
    return now.total / 1048576, now.free / 1048576


def family(everything: dict[int, Process], me: int) -> set[int]:
    """Kettle and all that it has started. A venv starts Python through a small helper of the same name: that is Kettle too."""
    mine = {me}
    own = everything.get(me)
    if own is not None and (above := everything.get(own.parent)) is not None:
        if above.exe.casefold() == own.exe.casefold() and above.born <= own.born:
            mine.add(above.pid)
    grew = True
    while grew:
        grew = False
        for one in everything.values():
            up = everything.get(one.parent)
            if one.pid not in mine and up is not None and up.pid in mine and up.born <= one.born:
                mine.add(one.pid)
                grew = True
    return mine


_names: dict[str, str] = {}


def _nice_name(one: Process) -> str:
    """What the program calls itself, or the name of its file."""
    key = one.exe.casefold()
    if key in _names:
        return _names[key]
    label = re.sub(r"\.exe$", "", one.exe, flags=re.I)
    try:
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, one.pid)
        try:
            path = win32process.GetModuleFileNameEx(handle, 0)
        finally:
            handle.Close()
        lang, page = win32api.GetFileVersionInfo(path, r"\VarFileInfo\Translation")[0]
        found = str(win32api.GetFileVersionInfo(path, rf"\StringFileInfo\{lang:04x}{page:04x}\FileDescription") or "").strip()
        if 1 < len(found) < 40:
            label = found
    except (pywintypes.error, OSError, IndexError, TypeError, ValueError):
        pass  # some programs let nobody look; the name of the file is still true
    _names[key] = label
    return label


def guarded(exe: str, name: str) -> bool:
    """Security, passwords and terminals: Kettle keeps its hands off those everywhere."""
    return exe.casefold().removesuffix(".exe") in PROTECTED_APPS or any(word in name.casefold() for word in PROTECTED_TITLES)


def gather(before: dict[int, Process], after: dict[int, Process], seconds: float, mine: set[int], cores: int) -> tuple[Program, ...]:
    """The processes put together by name, the biggest first."""
    rows: dict[str, dict[str, Any]] = {}
    for one in after.values():
        if one.pid in mine:
            name, kind = KETTLE, "kettle"
        elif one.exe.casefold() in _WINDOWS_OWN:
            name, kind = WINDOWS_ITSELF, "windows"
        else:
            name = _nice_name(one)
            kind = "guarded" if guarded(one.exe, name) else ""
            if name in {KETTLE, WINDOWS_ITSELF}:  # only the real ones may be called that
                name = one.exe
        row = rows.setdefault(name, {"mb": 0.0, "cpu": 0.0, "ids": [], "exes": set(), "kind": kind})
        row["mb"] += one.memory / 1048576
        row["ids"].append((one.pid, one.born))
        row["exes"].add(one.exe.casefold())
        row["kind"] = row["kind"] or kind
        was = before.get(one.pid)
        if was is not None and was.born == one.born and seconds > 0:
            row["cpu"] += max(0, one.used - was.used) / 1e7 / seconds / max(1, cores) * 100
    found = [Program(n, r["mb"], r["cpu"], tuple(r["ids"]), tuple(sorted(r["exes"])), r["kind"]) for n, r in rows.items()]
    return tuple(sorted(found, key=lambda p: -p.mb))


def running(active: Callable[[], bool] = lambda: True) -> Running:
    """What runs now, how much memory each holds and how hard each works. Takes a good half second."""
    before, began = processes(), time.perf_counter()
    end = began + _MEASURE_S
    while active() and time.perf_counter() < end:
        time.sleep(.05)
    after, spent = processes(), time.perf_counter() - began
    total, free = memory()
    return Running(gather(before, after, spent, family(after, os.getpid()), os.cpu_count() or 1), total, free)


# ---------- windows ----------
def _owner(hwnd: int) -> int:
    """The process a window belongs to. Store apps sit in a frame of Windows' own; the app itself is inside it."""
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    if win32gui.GetClassName(hwnd) != "ApplicationFrameWindow":
        return pid
    inside: set[int] = set()

    def look(child: int, _: Any) -> bool:
        if win32gui.GetClassName(child) == "Windows.UI.Core.CoreWindow":
            inside.add(win32process.GetWindowThreadProcessId(child)[1])
        return True

    win32gui.EnumChildWindows(hwnd, look, None)
    inside.discard(pid)
    return inside.pop() if len(inside) == 1 else pid


def _cloaked(hwnd: int) -> bool:
    on = ctypes.c_int()
    ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(ctypes.c_void_p(hwnd), _CLOAKED, ctypes.byref(on), ctypes.sizeof(on))
    return bool(on.value)


def windows() -> list[tuple[int, int]]:
    """(window, process) of every program window somebody can see or has minimised, the front one first. Never Kettle's own."""
    out: list[tuple[int, int]] = []

    def visit(hwnd: int, _: Any) -> bool:
        try:
            if not win32gui.IsWindowVisible(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] == os.getpid():
                return True  # asking one of our own windows for its title could wait for the drawing thread
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            helper = win32gui.GetWindow(hwnd, win32con.GW_OWNER) or style & win32con.WS_EX_TOOLWINDOW
            if helper and not style & win32con.WS_EX_APPWINDOW or not win32gui.GetWindowText(hwnd) or _cloaked(hwnd):
                return True
            out.append((hwnd, _owner(hwnd)))
        except pywintypes.error:
            pass  # it closed while it was being looked at
        return True

    win32gui.EnumWindows(visit, None)
    return out


# ---------- closing ----------
class Closing:
    """One program that has been asked to close, followed from the side until it is clear what came of it.

    ``state``: "asked", "question" (still open, most likely with a question of its own), and then for good one of "closed",
    "hidden" (its windows are gone, it runs on), "open", "windowless", "refused", "changed" or "guarded"."""

    ENDS = frozenset({"closed", "hidden", "open", "windowless", "refused", "changed", "guarded"})

    def __init__(self, program: Program) -> None:
        self.program = program
        self.state = "asked"
        self.freed_mb = 0.0  # measured, once it is over
        self.free_mb = 0.0

    @property
    def done(self) -> bool:
        return self.state in self.ENDS


def _alive(ids: Iterable[tuple[int, int]], everything: dict[int, Process]) -> list[Process]:
    return [now for pid, born in ids if (now := everything.get(pid)) is not None and now.born == born]


def _ask_windows(mine: list[int]) -> bool:
    """The same message as a click on each X. False if Windows does not let us send it."""
    sent = False
    for hwnd in mine:
        try:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            sent = True
        except pywintypes.error as error:
            if error.winerror == 1400:  # it is gone already
                sent = True
            else:
                print("A window could not be asked to close:", error.winerror, flush=True)
    return sent


def _close(job: Closing) -> None:
    program = job.program
    if program.kind:
        job.state = "guarded"
        return
    before = _alive(program.ids, processes())
    if not before:
        job.state = "changed"
        return
    held, who = sum(p.memory for p in before), {p.pid for p in before}
    mine = [hwnd for hwnd, pid in windows() if pid in who]
    if not mine:
        job.state = "windowless"
        return
    if not all(win32gui.IsWindowEnabled(hwnd) for hwnd in mine):
        job.state = "question"  # it has a question open already; pressing X would go nowhere
    elif not _ask_windows(mine):
        job.state = "refused"
        return
    began = time.monotonic()
    while True:
        time.sleep(.1)
        gone = not any(pid in who for _, pid in windows())
        waited = time.monotonic() - began
        if gone:
            break
        if waited > _PATIENCE_S:
            job.state = "open"
            return
        if waited > _SOON_S:
            job.state = "question"
    end = time.monotonic() + _SETTLE_S
    while (left := _alive(program.ids, processes())) and time.monotonic() < end:
        time.sleep(.1)
    if any(pid in who for _, pid in windows()):  # "Save as" can open when the first window has just gone
        job.state = "open"
        return
    job.freed_mb = max(0, held - sum(p.memory for p in left)) / 1048576
    job.free_mb = memory()[1]
    # Helpers such as an updater often stay a little longer; a program that keeps most of itself is still running.
    job.state = "hidden" if left and job.freed_mb < held / 1048576 * .6 else "closed"


def close(program: Program) -> Closing:
    """Ask it to close, once, beside everything else that goes on."""
    job = Closing(program)

    def go() -> None:
        try:
            _close(job)
        except Exception:
            traceback.print_exc()
            job.state = "open" if job.state in {"asked", "question"} else job.state

    threading.Thread(target=go, name="close-program", daemon=True).start()
    return job


# ---------- in words ----------
def size(mb: float) -> str:
    return f"{mb / 1024:.1f} GB" if mb >= 1000 else f"{round(mb)} MB"


def heading(now: Running, free_mb: float | None = None) -> str:
    free = now.free_mb if free_mb is None else free_mb
    return f"{size(now.total_mb - free)} of {size(now.total_mb)} in use"


def disk() -> tuple[float, float]:
    """The disk Windows is on: free and whole, in GB."""
    got = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    return got.free / 1e9, got.total / 1e9


def installed(since: float) -> list[tuple[str, float, bool]]:
    """Programs that were put on or renewed since then: (name, when, whether it is new). Windows keeps that in its own list."""
    out: dict[str, tuple[str, float, bool]] = {}
    for root, path in ((winreg.HKEY_LOCAL_MACHINE, ""), (winreg.HKEY_LOCAL_MACHINE, r"WOW6432Node\\"), (winreg.HKEY_CURRENT_USER, "")):
        try:
            with winreg.OpenKey(root, rf"SOFTWARE\{path}Microsoft\Windows\CurrentVersion\Uninstall".replace("\\\\", "\\")) as all_:
                for i in range(winreg.QueryInfoKey(all_)[0]):
                    try:
                        with winreg.OpenKey(all_, winreg.EnumKey(all_, i)) as one:
                            when = winreg.QueryInfoKey(one)[2] / 1e7 - 11644473600
                            if when < since:
                                continue
                            facts = {}
                            for name in ("DisplayName", "SystemComponent", "InstallDate", "ParentKeyName"):
                                try:
                                    facts[name] = winreg.QueryValueEx(one, name)[0]
                                except OSError:
                                    pass
                    except OSError:
                        continue
                    label = str(facts.get("DisplayName") or "").strip()
                    if label and not facts.get("SystemComponent") and not facts.get("ParentKeyName"):
                        day = str(facts.get("InstallDate") or "")
                        out[label] = label, when, day >= time.strftime("%Y%m%d", time.localtime(since)) if re.fullmatch(r"\d{8}", day) else False
        except OSError:
            continue
    return sorted(out.values(), key=lambda o: -o[1])


def updates(since: float) -> list[tuple[str, float, bool]]:
    """What Windows itself renewed: (title, when, whether it worked). Its own history, on this PC; nothing is asked online."""
    load(False)
    import pythoncom
    from win32com.client import Dispatch

    def read() -> list:  # on its own, so that everything is let go of before Windows is told that we are done
        search = Dispatch("Microsoft.Update.Session").CreateUpdateSearcher()
        n = search.GetTotalHistoryCount()
        out = []
        for one in search.QueryHistory(0, min(n, 60)) if n else ():
            when = one.Date.replace(tzinfo=timezone.utc).timestamp()
            if when >= since and one.Title:
                out.append((str(one.Title), when, int(one.ResultCode) in (2, 3)))
        return out
    pythoncom.CoInitialize()
    try:
        return read()
    except pywintypes.com_error as e:
        print("Windows Update did not answer:", repr(e)[:120], flush=True)
        return []
    finally:
        pythoncom.CoUninitialize()
