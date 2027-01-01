"""Putting files somewhere else, and back. The one place where a file of yours changes its place.

Nothing is ever overwritten: Windows itself refuses a name that is taken. On the same disk a move is one act. To another disk it is
copied under a name of its own first, checked, given its real name, and only then the old one goes: whatever goes wrong halfway,
the file is whole in one of the two places. What is thrown away goes into the Recycle Bin or stays where it is."""

from __future__ import annotations

import ctypes
import errno
import os
import shutil
import stat
import threading
import uuid
from ctypes import wintypes

import keep
import windows

OPEN, FULL, TAKEN, GONE, CLOUD, DENIED, STOPPED, LONG = "open", "full", "taken", "gone", "cloud", "denied", "stopped", "long"
CLOUDY = 0x400000 | 0x40000 | 0x1000  # Windows only fetches it when it is opened
LARGE = 260
kernel32 = keep.kernel32


class Stuck(Exception):
    """This one could not be moved. why: one of the words above."""

    def __init__(self, why: str, path: str = "") -> None:
        super().__init__(why)
        self.why, self.path = why, path


def why_of(e) -> str:
    """What Windows means by its number."""
    n = getattr(e, "winerror", None) or 0
    if n in (32, 33, 1224):
        return OPEN
    if n in (112, 39) or getattr(e, "errno", None) == errno.ENOSPC:
        return FULL
    if n in (80, 183):
        return TAKEN
    if n in (2, 3, 53, 67, 21, 15, 1167):
        return GONE
    if 358 <= n <= 404 or n in (426, 476, 1236):
        return CLOUD
    if n in (206, 111):
        return LONG
    return DENIED


def deep(path: str) -> str:
    """The same place, for names longer than Windows usually takes."""
    path = os.path.abspath(path)
    if len(path) < LARGE - 12 or path.startswith("\\\\?\\"):
        return path
    return "\\\\?\\UNC" + path[1:] if path.startswith("\\\\") else "\\\\?\\" + path


def busy(path: str) -> str:
    """Why it can't be taken away now, or "". Asked in the way that a move will ask it, and nothing is changed."""
    file = kernel32.CreateFileW(deep(path), 0x10000, 7, None, 3, 0x02200000, None)  # may I delete it? A link is asked itself, not what it points to
    if file in (None, wintypes.HANDLE(-1).value):
        return why_of(ctypes.WinError(ctypes.get_last_error()))
    kernel32.CloseHandle(file)
    return ""


def in_cloud(path: str) -> bool:
    """Its words are not on this PC now, only its name."""
    try:
        return bool(os.lstat(deep(path)).st_file_attributes & CLOUDY)
    except OSError:
        return False


def clouds() -> list[str]:
    return [os.environ[n] for n in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer") if os.environ.get(n)]


def cloud_of(path: str) -> str:
    """The cloud folder it is in, or ""."""
    return next((c for c in clouds() if within(path, c)), "")


def within(path: str, folder: str) -> bool:
    a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder)).rstrip("\\")
    return a == b or a.startswith(b + "\\")


def disk_of(path: str) -> str:
    """The disk it is on, also for a folder that isn't there yet."""
    path = os.path.abspath(path)
    while not os.path.exists(deep(path)) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    try:
        return str(os.stat(deep(path)).st_dev)
    except OSError:
        return os.path.splitdrive(path)[0].upper()


def files_in(path: str) -> list[str]:
    """The file itself, or everything in a folder. Links are taken as what they are, never followed."""
    if not os.path.isdir(deep(path)) or os.path.islink(path) or os.path.isjunction(path):
        return [path]
    out = []
    for folder, inside, files in os.walk(path):
        inside[:] = [d for d in inside if not os.path.islink(os.path.join(folder, d)) and not os.path.isjunction(os.path.join(folder, d))]
        out += [os.path.join(folder, f) for f in files]
    return out


def weight(path: str) -> int:
    out = 0
    for one in files_in(path):
        try:
            out += os.lstat(deep(one)).st_size
        except OSError:
            pass
    return out


def room_on(path: str) -> int:
    """How much still fits there."""
    while not os.path.isdir(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return 1 << 62


def free_name(path: str, taken=()) -> str:
    """The same name when it is free, else with a number behind it. taken: places that others of the same move will get."""
    away = {os.path.normcase(t) for t in taken}
    stem, end = (path, "") if os.path.isdir(path) else os.path.splitext(path)
    out, n = path, 2
    while os.path.lexists(deep(out)) or os.path.normcase(out) in away:
        out, n = f"{stem} ({n}){end}", n + 1
    return out


def mark(path: str) -> list:
    """What it looks like from outside: size and time. Different later: somebody has changed it since."""
    there = os.stat(deep(path))
    return [there.st_size, there.st_mtime_ns] if not stat.S_ISDIR(there.st_mode) else [0, 0]


# --- one of them -----------------------------------------------------------------------------------------------------------
def carry(old: str, new: str, going=lambda: True, tell=lambda part: None) -> None:
    """From here to there. Raises Stuck and leaves everything as it was, or it is there as a whole."""
    if not os.path.lexists(deep(old)):
        raise Stuck(GONE, old)
    if os.path.lexists(deep(new)) and not (os.path.normcase(old) == os.path.normcase(new) and old != new):  # only its capitals change
        raise Stuck(TAKEN, new)
    try:
        return os.rename(deep(old), deep(new))
    except OSError as e:
        if e.winerror != 17:  # not another disk
            why = why_of(e)
            if why in (DENIED, OPEN) and (shut := next((f for f in files_in(old) if busy(f) == OPEN), None)):
                raise Stuck(OPEN, shut) from None
            raise Stuck(why, old) from None
    across(old, new, going, tell)


def across(old: str, new: str, going, tell) -> None:
    """To another disk."""
    folder, all_ = os.path.isdir(deep(old)), files_in(old)
    for one in all_:
        if why := busy(one):
            raise Stuck(why, one)
    need = sum(os.lstat(deep(f)).st_size for f in all_)
    if need > room_on(os.path.dirname(new)) - 50_000_000:
        raise Stuck(FULL, new)
    half, made, was, done = os.path.join(os.path.dirname(new), f".kettle-{uuid.uuid4().hex[:10]}.part"), [], {}, 0

    def forget() -> None:
        """What was copied so far goes: it is his own copy, and yours is still whole."""
        for one in made:
            try:
                os.chmod(deep(one), stat.S_IWRITE)
                os.remove(deep(one))
            except OSError:
                pass
        if folder and os.path.isdir(deep(half)):
            for at, inside, files in os.walk(deep(half), topdown=False):
                try:
                    os.rmdir(at)
                except OSError:
                    pass
    try:
        if folder:
            os.mkdir(deep(half))
            for at, inside, _ in os.walk(old):
                for d in inside:
                    if os.path.islink(os.path.join(at, d)) or os.path.isjunction(os.path.join(at, d)):
                        raise Stuck(DENIED, os.path.join(at, d))
                    os.makedirs(deep(os.path.join(half, os.path.relpath(os.path.join(at, d), old))), exist_ok=True)
        for one in all_:
            to = os.path.join(half, os.path.relpath(one, old)) if folder else half
            was[one] = mark(one)
            made.append(to)
            copy(one, to, going, lambda n, done=done: tell((done + n) / max(1, need)))
            if os.stat(deep(to)).st_size != was[one][0] or mark(one) != was[one]:
                raise Stuck(OPEN, one)  # it was being written meanwhile
            done += was[one][0]
        os.rename(deep(half), deep(new))
    except Stuck:
        forget()
        raise
    except OSError as e:
        forget()
        raise Stuck(why_of(e), new if why_of(e) in (TAKEN, FULL) else old) from None
    # it is there: now the old one goes, each file only if it is still what was copied
    for one in all_:
        try:
            if mark(one) != was[one]:
                raise Stuck(OPEN, one)
            os.chmod(deep(one), stat.S_IWRITE) if os.stat(deep(one)).st_file_attributes & 1 else None
            os.remove(deep(one))
        except (Stuck, OSError) as e:
            if not folder:  # then the new one goes, so there is never a second one by accident
                try:
                    os.chmod(deep(new), stat.S_IWRITE)
                    os.remove(deep(new))
                except OSError:
                    pass
                raise Stuck(e.why if isinstance(e, Stuck) else why_of(e), one) from None
            raise Stuck("part", one) from None
    if folder:
        for at, inside, files in os.walk(deep(old), topdown=False):
            try:
                os.rmdir(at)
            except OSError:
                pass


def twin(old: str, new: str, going=lambda: True, tell=lambda part: None) -> None:
    """A second one of it, whole or not at all."""
    if not os.path.lexists(deep(old)):
        raise Stuck(GONE, old)
    if os.path.lexists(deep(new)):
        raise Stuck(TAKEN, new)
    half, all_, done = os.path.join(os.path.dirname(new), f".kettle-{uuid.uuid4().hex[:10]}.part"), files_in(old), 0
    need = sum(os.lstat(deep(f)).st_size for f in all_)
    if need > room_on(os.path.dirname(new)) - 50_000_000:
        raise Stuck(FULL, new)
    folder = os.path.isdir(deep(old))
    try:
        if folder:
            for at, _, _ in os.walk(old):
                os.makedirs(deep(os.path.join(half, os.path.relpath(at, old))), exist_ok=True)
        for one in all_:
            copy(one, os.path.join(half, os.path.relpath(one, old)) if folder else half, going, lambda n, done=done: tell((done + n) / max(1, need)))
            done += os.lstat(deep(one)).st_size
        os.rename(deep(half), deep(new))
    except (Stuck, OSError) as e:
        if folder:
            shutil.rmtree(deep(half), ignore_errors=True)
        elif os.path.exists(deep(half)):
            os.remove(deep(half))
        raise e if isinstance(e, Stuck) else Stuck(why_of(e), old) from None


def copy(old: str, new: str, going, tell) -> None:
    """With everything that belongs to it: its times, its marks, and where it came from. Never over another."""
    import pywintypes
    import win32file
    try:
        win32file.CopyFileEx(deep(old), deep(new), lambda whole, n, *_: 1 if not going() else tell(n) or 0, None, False, 1)
    except pywintypes.error as e:
        if not going() or e.winerror == 1235:
            raise Stuck(STOPPED, old) from None
        raise Stuck(why_of(e), old) from None


def new_folder(path: str) -> list[str]:
    """Makes it, and what it lies in. Gives those that were not there before, the outermost first."""
    made, at = [], os.path.abspath(path)
    while not os.path.isdir(deep(at)):
        if os.path.lexists(deep(at)):
            raise Stuck(TAKEN, at)
        made.append(at)
        if os.path.dirname(at) == at:
            raise Stuck(GONE, at)
        at = os.path.dirname(at)
    done = []
    for one in reversed(made):
        try:
            os.mkdir(deep(one))
        except OSError as e:
            drop_folders(done)
            raise Stuck(why_of(e), one) from None
        done.append(one)
    return done


def drop_folders(all_: list) -> list[str]:
    """Those he made, when there is nothing in them. Gives what stayed."""
    stay = []
    for one in reversed(all_):
        try:
            os.rmdir(deep(one))
        except OSError:
            if os.path.isdir(deep(one)):
                stay.append(one)
    return stay


# --- the Recycle Bin ------------------------------------------------------------------------------------------------------------
def sink():
    from win32com.server.policy import DesignatedWrapPolicy
    from win32com.shell import shell, shellcon
    names = ["StartOperations", "FinishOperations", "PreRenameItem", "PostRenameItem", "PreMoveItem", "PostMoveItem", "PreCopyItem", "PostCopyItem",
             "PreDeleteItem", "PostDeleteItem", "PreNewItem", "PostNewItem", "UpdateProgress", "ResetTimer", "PauseTimer", "ResumeTimer"]

    class Sink(DesignatedWrapPolicy):
        """Windows tells what it does with each one. One that can't go into the bin is left alone, never thrown away for good."""
        _com_interfaces_, _public_methods_ = [shell.IID_IFileOperationProgressSink], names

        def __init__(self) -> None:
            self._wrap_(self)
            self.went = ""

        def PreDeleteItem(self, flags, item):
            return 0 if flags & 0x80 else -2147467259  # it may be recycled, or it stays

        def PostDeleteItem(self, flags, item, how, new):
            if new:
                self.went = new.GetDisplayName(shellcon.SHGDN_FORPARSING)
            return 0
    for name in names:
        if name not in vars(Sink):
            setattr(Sink, name, lambda self, *_: 0)
    return Sink()


def recycle(path: str) -> str:
    """Into the Recycle Bin. Gives where it lies there, so that it can come back."""
    got: list = []

    def work() -> None:
        windows.load(False)
        import pythoncom
        from win32com.shell import shell
        pythoncom.CoInitialize()
        try:
            op = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None, pythoncom.CLSCTX_ALL, shell.IID_IFileOperation)
            op.SetOperationFlags(0x40 | 0x10 | 0x400 | 0x4 | 0x200 | 0x80000 | 0x100000)  # can be undone, no questions, no windows, into the bin, and stop at the first trouble
            hears = sink()
            op.Advise(pythoncom.WrapObject(hears, shell.IID_IFileOperationProgressSink))
            op.DeleteItem(shell.SHCreateItemFromParsingName(os.path.abspath(path), None, shell.IID_IShellItem), None)
            op.PerformOperations()
            got.append(hears.went)
        except Exception as e:
            got.append(e)
        finally:
            op = hears = None
            pythoncom.CoUninitialize()
    if why := busy(path) if os.path.lexists(deep(path)) else GONE:
        raise Stuck(why, path)
    thread = threading.Thread(target=work, daemon=True, name="Kettle bin")
    thread.start()
    thread.join(60)
    if os.path.lexists(deep(path)):
        raise Stuck("no bin" if not isinstance(got[0] if got else None, str) else DENIED, path)
    return got[0] if got and isinstance(got[0], str) else ""


def note_of(lies: str) -> str:
    """Windows keeps a note next to each thing in the bin: where it came from."""
    folder, name = os.path.split(lies)
    return os.path.join(folder, "$I" + name[2:]) if name.upper().startswith("$R") else ""


def out_of_bin(lies: str, back: str) -> None:
    """Where it was before, if that place is still free."""
    if not lies or not os.path.lexists(deep(lies)):
        raise Stuck("emptied", back)
    if os.path.lexists(deep(back)):
        raise Stuck(TAKEN, back)
    new_folder(os.path.dirname(back))
    carry(lies, back)
    if (note := note_of(lies)) and os.path.isfile(note):
        try:
            os.remove(note)  # else the bin goes on showing something that isn't there
        except OSError:
            pass


# --- in words ----------------------------------------------------------------------------------------------------------------------
def in_words(e: Stuck, who=None) -> str:
    """Why, in one sentence about that file. who: the names of the programs that have it open."""
    name = f"“{os.path.basename(e.path.rstrip(chr(92)))[:60]}”"
    return {OPEN: f"{name} is open" + (f" in {' and '.join(who[:2])}" if who else " in a program"), FULL: "The disk there is full", TAKEN: f"There is a {name} there already", GONE: f"{name} is not there any more",
            CLOUD: f"{name} is only in the cloud, and it doesn't come down now", STOPPED: "You stopped it", LONG: f"The way to {name} gets too long for Windows", "no bin": f"{name} can't go into the Recycle Bin from that disk, so I left it",
            "emptied": f"{name} is not in the Recycle Bin any more", "part": f"All of it is in the new place, but {name} could not be taken away from the old one"}.get(e.why, f"Windows doesn't let me touch {name}")


def place(path: str) -> str:
    """How you would call that folder."""
    path = path.rstrip("\\")
    return os.path.basename(path) or f"the {path[:1].upper()} drive"
