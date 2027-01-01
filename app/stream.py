"""Live pictures of one window, one for every time it is drawn anew. They stay in memory and only the newest is kept.

Windows itself hands them over (Windows.Graphics.Capture), also when something lies on top of the window, and without
whatever lies there. A window that protects its content from pictures gives none.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import NamedTuple
import uuid

import numpy as np


HRESULT = ctypes.c_long

# Standard COM / WinRT GUIDs for Windows.Graphics.Capture and Direct3D11 interop
_GUID_STRINGS = {
    "IDXGIDevice": "54EC77FA-1377-44E6-8C32-88FD5F44C84C",
    "IDirect3DDevice": "A37624AB-8D5F-4650-9D3E-9EAE3D9BC670",
    "IGraphicsCaptureItemInterop": "3628E81B-3CAC-4C60-B7F4-23CE0E0C3356",
    "IGraphicsCaptureItem": "79C3F95B-31F7-4EC2-A464-632EF5D30760",
    "IDirect3D11CaptureFramePoolStatics2": "589B103F-6BBC-5DF5-A991-02E28B3B66D5",
    "IClosable": "30D5A829-7FA4-4026-83BB-D75BAE4EA99E",
    "IDirect3DDxgiInterfaceAccess": "A9B3D012-3DF2-4EE3-B8D1-8695F457D3C1",
    "ID3D11Texture2D": "6F15AAF2-D208-4E89-9AB4-489535D34F9C",
    "IGraphicsCaptureSession2": "2C39AE40-7D2E-5044-804E-8B6799D4CF9E",
    "IGraphicsCaptureSession3": "F2CDD966-22AE-5EA1-9596-3A289344C3BE",
    "IGraphicsCaptureSession5": "67C0EA62-1F85-5061-925A-239BE0AC09CB",
}


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> "GUID":
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


class SizeInt32(ctypes.Structure):
    _fields_ = [("Width", ctypes.c_int32), ("Height", ctypes.c_int32)]


class D3D11_TEXTURE2D_DESC(ctypes.Structure):
    _fields_ = [
        ("Width", wintypes.UINT),
        ("Height", wintypes.UINT),
        ("MipLevels", wintypes.UINT),
        ("ArraySize", wintypes.UINT),
        ("Format", wintypes.UINT),
        ("SampleDesc_Count", wintypes.UINT),
        ("SampleDesc_Quality", wintypes.UINT),
        ("Usage", wintypes.UINT),
        ("BindFlags", wintypes.UINT),
        ("CPUAccessFlags", wintypes.UINT),
        ("MiscFlags", wintypes.UINT),
    ]


class D3D11_MAPPED_SUBRESOURCE(ctypes.Structure):
    _fields_ = [
        ("pData", ctypes.c_void_p),
        ("RowPitch", wintypes.UINT),
        ("DepthPitch", wintypes.UINT),
    ]


def _vtable_fn(ptr: ctypes.c_void_p, index: int, restype, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn_type = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return fn_type(vtbl[index])


def _com_query(ptr: ctypes.c_void_p, iid: GUID) -> ctypes.c_void_p:
    out = ctypes.c_void_p()
    hr = _vtable_fn(ptr, 0, HRESULT, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
        ptr, ctypes.byref(iid), ctypes.byref(out)
    )
    if hr < 0 or not out.value:
        raise OSError(f"QueryInterface failed (0x{hr & 0xFFFFFFFF:08X})")
    return out


def _com_release(ptr: ctypes.c_void_p | None) -> None:
    if ptr is not None and ptr.value:
        try:
            _vtable_fn(ptr, 2, wintypes.ULONG)(ptr)
        except OSError:
            pass
        ptr.value = None


def _com_close(ptr: ctypes.c_void_p | None, iid_closable: GUID) -> None:
    if ptr is None or not ptr.value:
        return
    try:
        closable = _com_query(ptr, iid_closable)
        try:
            _vtable_fn(closable, 6, HRESULT)(closable)
        finally:
            _com_release(closable)
    except OSError:
        pass


_BGRA8, _STAGING, _CPU_READ, _MAP_READ = 87, 3, 0x20000, 1
_LARGEST = 45_000_000  # pixels
_P = ctypes.c_void_p
_user, _dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
_user.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, _P, wintypes.DWORD]


class Shot(NamedTuple):
    """One picture: rows of pixels (blue, green, red, nothing), and where its corner is on the desktop in real pixels."""

    pixels: np.ndarray
    left: int
    top: int


def _frame_of(hwnd: int) -> tuple[int, int]:
    """Where the picture of a window begins: at what can be seen of it, without the invisible rim for resizing."""
    r = wintypes.RECT()
    if _dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)):
        _user.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return r.left, r.top


class WindowStream:
    """Belongs to the thread that made it. ``take`` gives the newest picture when there is a new one, and never waits."""

    def __init__(self, hwnd: int) -> None:
        self.hwnd = hwnd
        self._ids = {name: GUID.from_str(text) for name, text in _GUID_STRINGS.items()}
        self._kept: dict[str, ctypes.c_void_p] = {}
        self._size = (0, 0)  # of the pictures that were asked for
        self._copy = (0, 0)  # of the place they are copied to
        self.held, self._frame, self.corner = None, _P(), (0, 0)  # the newest picture, still on the graphics card, and where its corner is
        try:
            self._open()
        except Exception:
            self.close()
            raise

    def _open(self) -> None:
        shut = wintypes.DWORD()
        if _user.GetWindowDisplayAffinity(self.hwnd, ctypes.byref(shut)) and shut.value:
            raise OSError("The window protects its content")
        d3d = ctypes.WinDLL("d3d11")
        d3d.D3D11CreateDevice.argtypes = [
            _P, ctypes.c_int, wintypes.HMODULE, wintypes.UINT, _P, wintypes.UINT, wintypes.UINT, ctypes.POINTER(_P),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(_P)]
        d3d.D3D11CreateDevice.restype = HRESULT
        d3d.CreateDirect3D11DeviceFromDXGIDevice.argtypes = [_P, ctypes.POINTER(_P)]
        d3d.CreateDirect3D11DeviceFromDXGIDevice.restype = HRESULT
        level = ctypes.c_int()
        device, context = self._keep("device"), self._keep("context")
        self._check(d3d.D3D11CreateDevice(
            None, 1, None, 0x20, None, 0, 7, ctypes.byref(device), ctypes.byref(level), ctypes.byref(context)))
        dxgi = _com_query(device, self._ids["IDXGIDevice"])
        loose = _P()
        try:
            self._check(d3d.CreateDirect3D11DeviceFromDXGIDevice(dxgi, ctypes.byref(loose)))
            self._kept["bridge"] = _com_query(loose, self._ids["IDirect3DDevice"])
        finally:
            _com_release(dxgi)
            _com_release(loose)
        interop = self._factory("Windows.Graphics.Capture.GraphicsCaptureItem", "IGraphicsCaptureItemInterop")
        try:
            self._check(_vtable_fn(interop, 3, HRESULT, wintypes.HWND, ctypes.POINTER(GUID), ctypes.POINTER(_P))(
                interop, self.hwnd, ctypes.byref(self._ids["IGraphicsCaptureItem"]), ctypes.byref(self._keep("item"))))
        finally:
            _com_release(interop)
        size = SizeInt32()
        item = self._kept["item"]
        self._check(_vtable_fn(item, 7, HRESULT, ctypes.POINTER(SizeInt32))(item, ctypes.byref(size)))
        self._fits(size)
        statics = self._factory("Windows.Graphics.Capture.Direct3D11CaptureFramePool", "IDirect3D11CaptureFramePoolStatics2")
        try:
            self._check(_vtable_fn(statics, 6, HRESULT, _P, ctypes.c_int32, ctypes.c_int32, SizeInt32, ctypes.POINTER(_P))(
                statics, self._kept["bridge"], _BGRA8, 3, size, ctypes.byref(self._keep("pool"))))
        finally:
            _com_release(statics)
        pool, session = self._kept["pool"], self._keep("session")
        self._check(_vtable_fn(pool, 10, HRESULT, _P, ctypes.POINTER(_P))(pool, item, ctypes.byref(session)))
        # Without the pointer, without a coloured rim, and every picture. Windows waits 16 ms between two of them, and a screen of 60 Hz
        # has a new one after 16.7: one that is a little early would be left out, and the page would go by in jerks.
        for name, kind, value in (("IGraphicsCaptureSession2", ctypes.c_bool, False), ("IGraphicsCaptureSession3", ctypes.c_bool, False), ("IGraphicsCaptureSession5", ctypes.c_int64, 10_000)):
            try:
                more = _com_query(session, self._ids[name])
            except OSError:
                continue
            try:
                _vtable_fn(more, 7, HRESULT, kind)(more, value)
            finally:
                _com_release(more)
        self._check(_vtable_fn(session, 6, HRESULT)(session))
        self._next = _vtable_fn(pool, 7, HRESULT, ctypes.POINTER(_P))
        self._again = _vtable_fn(pool, 6, HRESULT, _P, ctypes.c_int32, ctypes.c_int32, SizeInt32)
        self._copy_all = _vtable_fn(context, 47, None, _P, _P)
        self._map = _vtable_fn(
            context, 14, HRESULT, _P, wintypes.UINT, wintypes.UINT, wintypes.UINT, ctypes.POINTER(D3D11_MAPPED_SUBRESOURCE))
        self._unmap = _vtable_fn(context, 15, None, _P, wintypes.UINT)

    def _keep(self, name: str) -> ctypes.c_void_p:
        self._kept[name] = _P()
        return self._kept[name]

    @staticmethod
    def _check(result: int) -> None:
        if result < 0:
            raise OSError(f"Windows gives no pictures of this window (0x{result & 0xFFFFFFFF:08X})")

    def _fits(self, size: SizeInt32) -> None:
        if size.Width <= 0 or size.Height <= 0 or size.Width * size.Height > _LARGEST:
            raise OSError("The window has no size to take a picture of")
        self._size = (size.Width, size.Height)

    def _factory(self, name: str, wanted: str) -> ctypes.c_void_p:
        base = ctypes.WinDLL("combase")
        base.WindowsCreateString.argtypes = [wintypes.LPCWSTR, ctypes.c_uint32, ctypes.POINTER(_P)]
        base.WindowsDeleteString.argtypes = [_P]
        base.RoGetActivationFactory.argtypes = [_P, ctypes.POINTER(GUID), ctypes.POINTER(_P)]
        base.RoGetActivationFactory.restype = HRESULT
        text, out = _P(), _P()
        base.WindowsCreateString(name, len(name), ctypes.byref(text))
        try:
            self._check(base.RoGetActivationFactory(text, ctypes.byref(self._ids[wanted]), ctypes.byref(out)))
        finally:
            base.WindowsDeleteString(text)
        return out

    def take(self) -> Shot | None:
        """The newest picture, or nothing when the window has not been drawn since the last one."""
        pool, frame = self._kept["pool"], _P()
        while True:  # of several that wait only the last one counts
            newer = _P()
            self._check(self._next(pool, ctypes.byref(newer)))
            if not newer.value:
                break
            self._let_go(frame)
            frame = newer
        if not frame.value:
            return None
        self._drop()
        try:
            return self._read(frame)
        finally:  # it is kept until the next one, to be drawn from
            self._frame = frame

    def _drop(self) -> None:
        _com_release(self.held)
        self.held = None
        self._let_go(self._frame)
        self._frame = _P()

    def _let_go(self, frame: ctypes.c_void_p) -> None:
        if frame.value:
            _com_close(frame, self._ids["IClosable"])
            _com_release(frame)

    def _read(self, frame: ctypes.c_void_p) -> Shot | None:
        size = SizeInt32()
        self._check(_vtable_fn(frame, 8, HRESULT, ctypes.POINTER(SizeInt32))(frame, ctypes.byref(size)))
        if (size.Width, size.Height) != self._size:  # the window has a new size: the next picture has it too
            self._fits(size)
            self._check(self._again(self._kept["pool"], self._kept["bridge"], _BGRA8, 3, size))
            return None
        left, top = _frame_of(self.hwnd)
        surface, access, picture = _P(), _P(), _P()
        try:
            self._check(_vtable_fn(frame, 6, HRESULT, ctypes.POINTER(_P))(frame, ctypes.byref(surface)))
            access = _com_query(surface, self._ids["IDirect3DDxgiInterfaceAccess"])
            self._check(_vtable_fn(access, 3, HRESULT, ctypes.POINTER(GUID), ctypes.POINTER(_P))(
                access, ctypes.byref(self._ids["ID3D11Texture2D"]), ctypes.byref(picture)))
            if self._copy != self._size:
                self._place(picture)
            context, place = self._kept["context"], self._kept["place"]
            self._copy_all(context, place, picture)
            self.held, picture, self.corner = picture, _P(), (left, top)
        finally:
            for one in (picture, access, surface):
                _com_release(one)
        lent = D3D11_MAPPED_SUBRESOURCE()
        self._check(self._map(context, place, 0, _MAP_READ, 0, ctypes.byref(lent)))
        try:
            w, h = self._size
            rows = np.ctypeslib.as_array(ctypes.cast(lent.pData, ctypes.POINTER(ctypes.c_uint8)), (h, lent.RowPitch))
            return Shot(rows[:, :w * 4].reshape(h, w, 4).copy(), left, top)
        finally:
            self._unmap(context, place, 0)

    def _place(self, picture: ctypes.c_void_p) -> None:
        """Somewhere in ordinary memory for the graphics card to put a picture."""
        looks = D3D11_TEXTURE2D_DESC()
        _vtable_fn(picture, 10, None, ctypes.POINTER(D3D11_TEXTURE2D_DESC))(picture, ctypes.byref(looks))
        looks.MipLevels, looks.ArraySize, looks.Usage, looks.BindFlags = 1, 1, _STAGING, 0
        looks.CPUAccessFlags, looks.MiscFlags = _CPU_READ, 0
        _com_release(self._kept.get("place"))
        device = self._kept["device"]
        self._check(_vtable_fn(device, 5, HRESULT, ctypes.POINTER(D3D11_TEXTURE2D_DESC), _P, ctypes.POINTER(_P))(
            device, ctypes.byref(looks), None, ctypes.byref(self._keep("place"))))
        self._copy = self._size

    def close(self) -> None:
        self._drop()
        for name in ("session", "pool"):
            _com_close(self._kept.get(name), self._ids["IClosable"])
        for name in ("place", "session", "pool", "item", "bridge", "context", "device"):
            _com_release(self._kept.pop(name, None))
        self._size = self._copy = (0, 0)
