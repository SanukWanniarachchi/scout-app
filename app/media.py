"""What is playing, and how loud. Through Windows' own media control, so "pause" can never start something instead."""

from __future__ import annotations

import ctypes

import windows
from jobs import Final, Trouble

PLAYING = 4


async def _do(what: str) -> tuple[str, str]:
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    manager = await Manager.request_async()
    all_ = list(manager.get_sessions())
    if not all_:
        raise Trouble("Nothing is playing", "I see no music or video that I can control.")
    state = {id(s): int(s.get_playback_info().playback_status) for s in all_}
    on, now = [s for s in all_ if state[id(s)] == PLAYING], manager.get_current_session()
    if what == "pause":
        if not on:
            raise Final("It is quiet already", "Nothing is playing right now.")
        done = [await s.try_pause_async() for s in on]
        first = on[0]
    else:
        first = on[0] if on else now or all_[0]
        if what == "play" and on:
            raise Final("It is playing already")
        done = [await {"play": first.try_play_async, "next": first.try_skip_next_async, "previous": first.try_skip_previous_async}[what]()]
    if not any(done):
        raise Trouble("That didn't work", "The program that plays it doesn't let me do that.")
    if what in ("next", "previous"):
        import asyncio
        await asyncio.sleep(.7)  # the new name takes a moment
    try:
        about = await first.try_get_media_properties_async()
        return str(about.title or ""), str(about.artist or "")
    except OSError:
        return "", ""


def control(what: str) -> tuple[str, str]:
    """pause, play, next or previous. Gives (title, artist) of what it was done to. Not from the window."""
    import asyncio  # takes 60 ms, so not when he starts
    try:
        return asyncio.run(asyncio.wait_for(_do(what), 6))
    except (OSError, TimeoutError) as e:
        print("media:", repr(e), flush=True)
        raise Trouble("I can't reach what is playing", "Windows did not answer. Try it once more.") from e


def _speaker():
    windows.load()
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    class Volume(IUnknown):
        _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
        _methods_ = [COMMETHOD([], HRESULT, n) for n in ("RegisterControlChangeNotify", "UnregisterControlChangeNotify", "GetChannelCount", "SetMasterVolumeLevel")] + [
            COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], ctypes.c_float), (["in"], ctypes.c_void_p)),
            COMMETHOD([], HRESULT, "GetMasterVolumeLevel"),
            COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], ctypes.POINTER(ctypes.c_float))),
            *(COMMETHOD([], HRESULT, n) for n in ("SetChannelVolumeLevel", "SetChannelVolumeLevelScalar", "GetChannelVolumeLevel", "GetChannelVolumeLevelScalar")),
            COMMETHOD([], HRESULT, "SetMute", (["in"], ctypes.c_int), (["in"], ctypes.c_void_p)),
            COMMETHOD([], HRESULT, "GetMute", (["out"], ctypes.POINTER(ctypes.c_int)))]

    class Device(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], ctypes.POINTER(GUID)), (["in"], ctypes.c_ulong), (["in"], ctypes.c_void_p), (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown))))]

    class Devices(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints"), COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], ctypes.c_ulong), (["in"], ctypes.c_ulong), (["out"], ctypes.POINTER(ctypes.POINTER(Device))))]

    try:
        device = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), Devices, 0x17).GetDefaultAudioEndpoint(0, 1)
        return device.Activate(ctypes.byref(Volume._iid_), 0x17, None).QueryInterface(Volume)
    except (OSError, comtypes.COMError) as e:
        raise Final("I can't reach the sound", "Windows says there are no speakers or headphones.") from e


def microphone() -> tuple[str, str, str]:
    """The one that Windows uses: its name, "need" when something is wrong with it, and how it is. It is not opened for this."""
    import winreg
    windows.load()
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    class Key(ctypes.Structure):
        _fields_ = [("group", GUID), ("number", ctypes.c_ulong)]

    class Value(ctypes.Structure):
        _fields_ = [("kind", ctypes.c_ushort), ("_", ctypes.c_ushort * 3), ("text", ctypes.c_void_p), ("more", ctypes.c_void_p)]

    class Store(IUnknown):
        _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
        _methods_ = [COMMETHOD([], HRESULT, "GetCount"), COMMETHOD([], HRESULT, "GetAt"), COMMETHOD([], HRESULT, "GetValue", (["in"], ctypes.POINTER(Key)), (["in"], ctypes.POINTER(Value)))]

    class Device(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "Activate"), COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], ctypes.c_ulong), (["out"], ctypes.POINTER(ctypes.POINTER(Store))))]

    class Devices(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints"), COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], ctypes.c_ulong), (["in"], ctypes.c_ulong), (["out"], ctypes.POINTER(ctypes.POINTER(Device))))]
    try:
        one = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), Devices, 0x17).GetDefaultAudioEndpoint(1, 0)
        value = Value()
        one.OpenPropertyStore(0).GetValue(ctypes.byref(Key(GUID("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14)), ctypes.byref(value))
        name = ctypes.wstring_at(value.text) if value.kind == 31 and value.text else ""
        ctypes.WinDLL("ole32").PropVariantClear(ctypes.byref(value))
    except (OSError, comtypes.COMError):
        return "", "need", "None found"
    try:  # does Windows let programs use it at all?
        for more in ("", r"\NonPackaged"):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone" + more) as key:
                if winreg.QueryValueEx(key, "Value")[0] == "Deny":
                    return name, "need", "Blocked"
    except OSError:
        pass
    return name, "", "Working"


def loud() -> tuple[int, bool]:
    """(percent, muted)"""
    it = _speaker()
    return round(it.GetMasterVolumeLevelScalar() * 100), bool(it.GetMute())


def set_loud(percent: int | None = None, mute: bool | None = None) -> None:
    it = _speaker()
    if percent is not None:
        it.SetMasterVolumeLevelScalar(max(0, min(100, percent)) / 100, None)
    if mute is not None:
        it.SetMute(int(mute), None)


async def _heard(name: str, start: bool) -> bool | None:
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    plain = lambda s: "".join(c for c in s.casefold() if c.isalnum())
    for one in (await Manager.request_async()).get_sessions():
        try:
            about = await one.try_get_media_properties_async()
        except OSError:
            continue
        if plain(name)[:30] and plain(name)[:30] in plain(str(about.title or "")):
            if int(one.get_playback_info().playback_status) == PLAYING:
                return True
            return bool(await one.try_play_async()) if start else False
    return None


def plays(name: str, start: bool = False) -> bool | None:
    """Is this playing? None: no program tells of it. start: and if it only stands ready, it begins. Not from the window."""
    import asyncio
    try:
        return asyncio.run(asyncio.wait_for(_heard(name, start), 5))
    except (OSError, TimeoutError, ImportError) as e:
        print("media:", repr(e), flush=True)
        return None
