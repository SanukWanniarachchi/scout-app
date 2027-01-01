"""Keyboard shortcuts that need a low-level hook: the Copilot key and Win+Alt+T.

Windows does not give the Copilot key to programs that ask nicely, so he watches key events passing by and checks only
against these two chords: nothing else is kept, counted or passed on."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
HOOK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.restype = wintypes.HANDLE
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK, wintypes.HINSTANCE, wintypes.DWORD]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
user32.GetAsyncKeyState.restype = ctypes.c_short
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
COPILOT, TYPE_KEY = 0x86, ord("T")  # Copilot sends Win+Shift+F23; direct typing shortcut is Win+Alt+T
WIN, SHIFT, ALT, CTRL = (0x5B, 0x5C), (0xA0, 0xA1), (0xA4, 0xA5, 0x12), (0xA2, 0xA3, 0x11)


class Press(ctypes.Structure):
    _fields_ = [("key", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class Chord:
    """Knows whether one key chord went down and up again."""

    def __init__(self, held=lambda key: user32.GetAsyncKeyState(key) < 0, key: int = COPILOT, mods: tuple = (WIN, SHIFT), enabled=lambda: True) -> None:
        self.down, self.keys, self.held, self.key, self.mods, self.enabled = False, set(), held, key, mods, enabled
        self.other = tuple(g for g in (WIN, SHIFT, ALT, CTRL) if g not in mods)

    def feed(self, key: int, down: bool) -> tuple[bool, bool]:
        """(swallow this key, it was pressed)."""
        for group in (WIN, SHIFT, ALT, CTRL):
            if key in group:
                (self.keys.add if down else self.keys.discard)(key)
        if key != self.key:
            return False, False
        if down:
            if not self.down and self.enabled():
                has = lambda group: any(k in self.keys or self.held(k) for k in group)
                self.down = all(has(g) for g in self.mods) and not any(has(g) for g in self.other)
            return self.down, False
        was, self.down = self.down, False
        return was, was


class TalkKey(threading.Thread):
    """pressed() and type_pressed() are called from this thread, so give them the emit of a signal."""

    def __init__(self, pressed, type_pressed=None, type_on=lambda: True) -> None:
        super().__init__(daemon=True)
        self.pressed, self.type_pressed, self.type_on = pressed, type_pressed, type_on
        self.number, self.hook, self.works, self.up = 0, None, False, threading.Event()

    def run(self) -> None:
        chords = [(Chord(), self.pressed)]
        if self.type_pressed:
            chords.append((Chord(key=TYPE_KEY, mods=(WIN, ALT), enabled=self.type_on), self.type_pressed))

        def look(code, what, where):
            try:
                if code >= 0:
                    one = ctypes.cast(where, ctypes.POINTER(Press)).contents
                    if not one.flags & 0x10:  # a real finger, not a program
                        down = what in (0x100, 0x104)
                        swallow = False
                        for chord, call in chords:
                            eat, now = chord.feed(one.key, down)
                            swallow = swallow or eat
                            if now:
                                call()
                        if swallow:
                            return 1
            except Exception:  # never stand in the way of your keyboard
                pass
            return user32.CallNextHookEx(None, code, what, where)
        keep = HOOK(look)
        self.number = kernel32.GetCurrentThreadId()
        self.hook = user32.SetWindowsHookExW(13, keep, kernel32.GetModuleHandleW(None), 0)
        self.works = bool(self.hook)
        self.up.set()
        message = wintypes.MSG()
        while self.hook and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            pass
        if self.hook:
            user32.UnhookWindowsHookEx(self.hook)

    def end(self) -> None:
        if self.is_alive():
            self.up.wait(1)
            user32.PostThreadMessageW(self.number, 0x12, 0, 0)
            self.join(1)
