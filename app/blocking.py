"""Which program has a file open. Windows keeps that itself (its Restart Manager, made for programs that install things); nothing is opened or closed for it."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

import moves
import windows

MOST = 400  # files of a folder that are asked about in one go


class _One(ctypes.Structure):
    _fields_ = [("pid", wintypes.DWORD), ("low", wintypes.DWORD), ("high", wintypes.DWORD)]


class _Info(ctypes.Structure):
    _fields_ = [("process", _One), ("name", wintypes.WCHAR * 256), ("service", wintypes.WCHAR * 64), ("kind", ctypes.c_int), ("status", wintypes.ULONG), ("session", wintypes.DWORD), ("again", wintypes.BOOL)]


@dataclass(frozen=True)
class Holder:
    pid: int
    name: str   # as you know the program
    exe: str
    kind: int   # 1 and 2: it has windows, 3: a service of Windows, 4: the desktop itself, 1000: Windows can't do without it


def _ask(paths: list[str]) -> list[_Info]:
    rm = ctypes.WinDLL("rstrtmgr")
    session, key = wintypes.DWORD(), ctypes.create_unicode_buffer(33)
    if rm.RmStartSession(ctypes.byref(session), 0, key):
        raise OSError("Windows can't tell now")
    try:
        names = (wintypes.LPCWSTR * len(paths))(*paths)
        if n := rm.RmRegisterResources(session, len(paths), names, 0, None, 0, None):
            raise OSError(n, "Windows can't tell")
        want, room, why = wintypes.UINT(), wintypes.UINT(8), wintypes.DWORD()
        for _ in range(4):  # one more can open it while we ask
            all_ = (_Info * max(1, room.value))()
            got = rm.RmGetList(session, ctypes.byref(want), ctypes.byref(room), all_, ctypes.byref(why))
            if got != 234:
                break
            room = wintypes.UINT(want.value + 4)
        if got:
            raise OSError(got, "Windows can't tell")
        return list(all_)[:room.value]
    finally:
        rm.RmEndSession(session)


def exe_of(pid: int) -> str:
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    one = k.OpenProcess(0x1000, False, pid)
    if not one:
        return ""
    try:
        name, room = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return name.value if k.QueryFullProcessImageNameW(one, 0, name, ctypes.byref(room)) else ""
    finally:
        k.CloseHandle(one)


def holders(path: str) -> list[Holder]:
    """The programs that have this file open, or something in this folder. Those that began first come first."""
    files = moves.files_in(path)
    out: dict[int, Holder] = {}
    for at in range(0, min(len(files), MOST * 10), MOST):
        for one in _ask([os.path.abspath(f) for f in files[at:at + MOST]]):
            exe = exe_of(one.process.pid)
            out.setdefault(one.process.pid, Holder(one.process.pid, windows.called(exe) if exe else one.name or "A program of Windows", exe, one.kind))
        if out:
            break
    return list(out.values())


def who(path: str) -> list[str]:
    """Only their names, for a sentence. Never a trouble of its own."""
    try:
        return list(dict.fromkeys(h.name for h in holders(path)))
    except OSError:
        return []
