"""Whether sound is playing, and whether it has a beat. Windows gives only how loud it is, never the sound itself."""

from __future__ import annotations

import ctypes
import math
import threading
import time
from collections import deque


def steady(loud: list) -> float:
    """How much a row of loudness (25 a second) repeats itself, 0 to 1. Music has a beat; talking has not."""
    n = len(loud)
    if n < 150:
        return 0.0
    smooth = [loud[i] - sum(loud[max(0, i - 12):i + 13]) / len(loud[max(0, i - 12):i + 13]) for i in range(n)]
    whole = sum(v * v for v in smooth) / n
    if whole < 1e-6:
        return 0.0
    best = 0.0
    for lag in range(8, 26):  # 60 to 190 beats a minute
        once, twice = (sum(smooth[i] * smooth[i + g] for i in range(n - g)) / (n - g) / whole for g in (lag, lag * 2))
        best = max(best, min(once, twice))  # a real beat is still there two beats later
    return best


class Ears(threading.Thread):
    """`music` is true while something with a beat is playing."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.music, self.alive, self.rest = False, True, threading.Event()
        self.rest.set()

    def end(self) -> None:
        self.alive = False
        self.rest.set()

    def run(self) -> None:
        try:
            meter = open_meter()
        except Exception:  # no sound card, or an old Windows: then he just never dances
            return
        loud, quiet, looked = deque(maxlen=200), 0, 0.0
        while self.alive:
            self.rest.wait()
            try:
                now = meter()
            except OSError:  # the headphones were changed
                try:
                    meter, now = (m := open_meter()), m()
                except Exception:
                    time.sleep(5)
                    continue
            if now < .004:
                quiet += 1
                if quiet > 25:
                    loud.clear()
                    self.music = False
                    time.sleep(.7)
                    continue
            else:
                quiet = 0
            loud.append(math.sqrt(now))
            if time.monotonic() - looked > 2 and len(loud) >= 180:
                looked = time.monotonic()
                self.music = steady(list(loud)) > (.35 if self.music else .55)
            time.sleep(.04)


def open_meter():
    """A function that tells how loud the PC is right now, from 0 to 1."""
    import windows
    windows.load()
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
    from ctypes import POINTER, c_float, c_void_p
    from ctypes.wintypes import DWORD

    class Meter(IUnknown):
        _iid_ = GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
        _methods_ = [COMMETHOD([], HRESULT, "GetPeakValue", (["out"], POINTER(c_float), "peak"))]

    class Device(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], DWORD, "context"), (["in"], c_void_p, "extra"), (["out"], POINTER(c_void_p), "got"))]

    class Devices(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], DWORD, "flow"), (["in"], DWORD, "mask"), (["out"], POINTER(c_void_p), "all")),
                     COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], DWORD, "flow"), (["in"], DWORD, "role"), (["out"], POINTER(POINTER(Device)), "device"))]

    device = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), Devices, comtypes.CLSCTX_INPROC_SERVER).GetDefaultAudioEndpoint(0, 1)
    meter = ctypes.cast(device.Activate(Meter._iid_, comtypes.CLSCTX_INPROC_SERVER, None), POINTER(Meter))
    return meter.GetPeakValue
