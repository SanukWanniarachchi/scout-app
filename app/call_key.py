"""Win+Alt+S, also while Kettle is closed. A tiny helper that starts with Windows ("Set up call key.ps1") and only waits for these keys.

Kettle runs: the press is passed on to him, so he goes home or comes back. He is closed, or stuck and does not answer: he is started.
It sees no other key: Windows itself tells it when this one combination is pressed."""

import ctypes
import subprocess
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELPER, CALL, ANSWER = "Scout.CallKey", "Scout.Kettle.Call", "Scout.Kettle.Answer"
KEY, MODS, HOTKEY, TIMER = ord("S"), 0x4009, 0x0312, 0x0113  # Win+Alt, and not again while held down
user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = kernel32.OpenEventW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.SetEvent.argtypes = kernel32.ResetEvent.argtypes = kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]


def note(text: str) -> None:
    """Only faults. Kept small."""
    try:
        file = ROOT / "local" / "call-key.log"
        file.parent.mkdir(exist_ok=True)
        old = file.read_text(encoding="utf-8", errors="replace")[-20_000:] if file.exists() else ""
        file.write_text(f"{old}{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n", encoding="utf-8")
    except OSError:
        pass


def tell_him() -> bool:
    """Pass the press on. False when he is not there or does not answer."""
    call, answer = (kernel32.OpenEventW(0x100002, False, name) for name in (CALL, ANSWER))
    try:
        if not call or not answer:
            return False
        kernel32.ResetEvent(answer)
        kernel32.SetEvent(call)
        if kernel32.WaitForSingleObject(answer, 2000) == 0:
            return True
        kernel32.ResetEvent(call)
        return False
    finally:
        for one in (call, answer):
            if one:
                kernel32.CloseHandle(one)


def main() -> None:
    kernel32.CreateMutexW(None, False, HELPER)
    if ctypes.get_last_error() == 183:  # one is enough
        return
    started, at, have, message = None, 0.0, False, wintypes.MSG()
    user32.SetTimer(None, 0, 1, None)
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == TIMER and not have:
            have = bool(user32.RegisterHotKey(None, 1, MODS, KEY))
            user32.KillTimer(None, message.wParam)
            if not have:  # another program has the keys, perhaps a Kettle started before this helper: try again later
                user32.SetTimer(None, 0, 5000, None)
        elif message.message == HOTKEY:
            try:
                if not tell_him() and (started is None or started.poll() is not None or time.monotonic() - at > 15):
                    at = time.monotonic()
                    started = subprocess.Popen([str(Path(sys.executable).with_name("pythonw.exe")), str(ROOT / "app" / "kettle.py")], cwd=ROOT, creationflags=0x20)  # normal speed, whatever this helper runs at
            except Exception:
                note(traceback.format_exc())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        note(traceback.format_exc())
        raise SystemExit(1)
