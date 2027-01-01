"""The page that moves, with its marks on it, drawn by the graphics card.

Marks can't be drawn on a page of another program in time: they would lag behind the words. So while a page moves, its newest picture is shown
over it with the marks in it. That picture never leaves the graphics card: through ordinary memory it is 9 MB there and back for each picture, and
then Windows shows only half of them. A see-through window of its own, that clicks fall through; it belongs to the thread that made it."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from stream import GUID, HRESULT, _com_query, _com_release, _vtable_fn

P = ctypes.c_void_p
F = ctypes.c_float
user32 = ctypes.WinDLL("user32")
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, P]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
user32.DestroyWindow.argtypes = user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetTopWindow.argtypes, user32.GetTopWindow.restype = [wintypes.HWND], wintypes.HWND
user32.GetWindow.argtypes, user32.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]

BGRA, PREMULTIPLIED = 87, 1
# see-through for clicks, never in front of what you type in, not in the taskbar, and without a picture of its own in ordinary memory
LOOKS = 0x20 | 0x80000 | 0x8 | 0x80 | 0x08000000 | 0x200000


class SwapLooks(ctypes.Structure):
    _fields_ = [(n, wintypes.UINT) for n in ("Width", "Height", "Format", "Stereo", "Count", "Quality", "Usage", "Buffers", "Scaling", "Effect", "Alpha", "Flags")]


class BitmapLooks(ctypes.Structure):
    _fields_ = [("format", wintypes.UINT), ("alpha", wintypes.UINT), ("x", F), ("y", F), ("options", wintypes.UINT), ("colours", P)]


class PlainLooks(ctypes.Structure):
    _fields_ = [("format", wintypes.UINT), ("alpha", wintypes.UINT), ("x", F), ("y", F)]


class Four(ctypes.Structure):
    _fields_ = [("a", F), ("b", F), ("c", F), ("d", F)]


class Rounded(ctypes.Structure):
    _fields_ = [("box", Four), ("rx", F), ("ry", F)]


class Part(ctypes.Structure):
    _fields_ = [(n, wintypes.UINT) for n in ("left", "top", "front", "right", "bottom", "back")]


class Size(ctypes.Structure):
    _fields_ = [("w", wintypes.UINT), ("h", wintypes.UINT)]


def ok(result: int) -> None:
    if result < 0:
        raise OSError(f"The graphics card can't draw it (0x{result & 0xFFFFFFFF:08X})")


class Sheet:
    def __init__(self, stream) -> None:
        """stream: the WindowStream whose pictures it shows; both use the same graphics card."""
        self.stream, self.have, self.box, self.shown, self.pictures = stream, {}, (0, 0, 0, 0), False, {}
        self.hwnd = 0
        try:
            self._open()
        except Exception:
            self.close()
            raise

    def _new(self, name: str) -> P:
        _com_release(self.have.get(name))
        self.have[name] = P()
        return self.have[name]

    def _open(self) -> None:
        self.hwnd = user32.CreateWindowExW(LOOKS, "Static", "", 0x80000000, -9000, -9000, 16, 16, None, None, None, None)
        if not self.hwnd:
            raise OSError("No window for it")
        self.dxgi = self.have["dxgi"] = _com_query(self.stream._kept["device"], GUID.from_str("54EC77FA-1377-44E6-8C32-88FD5F44C84C"))
        adapter = self._new("adapter")
        ok(_vtable_fn(self.dxgi, 7, HRESULT, ctypes.POINTER(P))(self.dxgi, ctypes.byref(adapter)))
        factory2 = GUID.from_str("50C83A1C-E072-4C48-87B0-3630FA36A6D0")
        ok(_vtable_fn(adapter, 6, HRESULT, ctypes.POINTER(GUID), ctypes.POINTER(P))(adapter, ctypes.byref(factory2), ctypes.byref(self._new("factory"))))
        d2d, dcomp = ctypes.WinDLL("d2d1"), ctypes.WinDLL("dcomp")
        d2d.D2D1CreateDevice.argtypes, d2d.D2D1CreateDevice.restype = [P, P, ctypes.POINTER(P)], HRESULT
        ok(d2d.D2D1CreateDevice(self.dxgi, None, ctypes.byref(self._new("painter device"))))
        painter = self.have["painter device"]
        ok(_vtable_fn(painter, 4, HRESULT, wintypes.UINT, ctypes.POINTER(P))(painter, 0, ctypes.byref(self._new("painter"))))
        self.p = p = self.have["painter"]
        ok(_vtable_fn(p, 8, HRESULT, ctypes.POINTER(Four), P, ctypes.POINTER(P))(p, ctypes.byref(Four(0, 0, 0, 1)), None, ctypes.byref(self._new("brush"))))
        self.brush = self.have["brush"]
        self.colour = _vtable_fn(self.brush, 8, None, ctypes.POINTER(Four))
        self.line, self.fill = _vtable_fn(p, 18, None, ctypes.POINTER(Rounded), P, F, P), _vtable_fn(p, 19, None, ctypes.POINTER(Rounded), P)
        self.image = _vtable_fn(p, 26, None, P, ctypes.POINTER(Four), F, wintypes.UINT, P)
        self.clip, self.unclip = _vtable_fn(p, 45, None, ctypes.POINTER(Four), wintypes.UINT), _vtable_fn(p, 46, None)
        self.clear_, self.begin, self.end = _vtable_fn(p, 47, None, ctypes.POINTER(Four)), _vtable_fn(p, 48, None), _vtable_fn(p, 49, HRESULT, P, P)
        self.target = _vtable_fn(p, 74, None, P)
        dcomp.DCompositionCreateDevice.argtypes, dcomp.DCompositionCreateDevice.restype = [P, ctypes.POINTER(GUID), ctypes.POINTER(P)], HRESULT
        ok(dcomp.DCompositionCreateDevice(self.dxgi, ctypes.byref(GUID.from_str("C37EA93A-E7AA-450D-B16F-9746CB0407F3")), ctypes.byref(self._new("stage"))))
        stage = self.have["stage"]
        ok(_vtable_fn(stage, 6, HRESULT, wintypes.HWND, wintypes.BOOL, ctypes.POINTER(P))(stage, self.hwnd, True, ctypes.byref(self._new("place"))))
        ok(_vtable_fn(stage, 7, HRESULT, ctypes.POINTER(P))(stage, ctypes.byref(self._new("view"))))
        place, view = self.have["place"], self.have["view"]
        ok(_vtable_fn(place, 3, HRESULT, P)(place, view))

    # --- its size ------------------------------------------------------------------------------------------------
    def _fits(self, box: tuple) -> None:
        """Over that part of the desktop: left, top, right, bottom in real dots."""
        if box == self.box:
            return
        w, h = box[2] - box[0], box[3] - box[1]
        if (w, h) != (self.box[2] - self.box[0], self.box[3] - self.box[1]):
            self.target(self.p, None)
            for name in ("canvas", "back", "chain"):
                _com_release(self.have.pop(name, None))
            looks = SwapLooks(w, h, BGRA, 0, 1, 0, 0x20, 3, 0, 3, PREMULTIPLIED, 0)
            factory, chain = self.have["factory"], self._new("chain")
            ok(_vtable_fn(factory, 24, HRESULT, P, ctypes.POINTER(SwapLooks), P, ctypes.POINTER(P))(factory, self.stream._kept["device"], ctypes.byref(looks), None, ctypes.byref(chain)))
            texture = GUID.from_str("6F15AAF2-D208-4E89-9AB4-489535D34F9C")
            ok(_vtable_fn(chain, 9, HRESULT, wintypes.UINT, ctypes.POINTER(GUID), ctypes.POINTER(P))(chain, 0, ctypes.byref(texture), ctypes.byref(self._new("back"))))
            surface = _com_query(self.have["back"], GUID.from_str("CAFCB56C-6AC3-4889-BF47-9E23BBD260EC"))
            try:
                how = BitmapLooks(BGRA, PREMULTIPLIED, 96, 96, 3, None)  # something to draw on, not to draw with
                ok(_vtable_fn(self.p, 62, HRESULT, P, ctypes.POINTER(BitmapLooks), ctypes.POINTER(P))(self.p, surface, ctypes.byref(how), ctypes.byref(self._new("canvas"))))
            finally:
                _com_release(surface)
            self.target(self.p, self.have["canvas"])
            self.present = _vtable_fn(chain, 8, HRESULT, wintypes.UINT, wintypes.UINT)
            view, stage = self.have["view"], self.have["stage"]
            ok(_vtable_fn(view, 15, HRESULT, P)(view, chain))
            ok(_vtable_fn(stage, 3, HRESULT)(stage))
        user32.SetWindowPos(self.hwnd, None, box[0], box[1], w, h, 0x14)
        self.box = box

    # --- one picture ---------------------------------------------------------------------------------------------
    def draw(self, view: tuple, marks: list, numbers: list, k: float, patches=()) -> None:
        """view: the page, x, y, width, height. marks: (is it words, its lines, how much it is chosen); numbers: (key, picture, x, y of its middle). All in real dots; k: how many of them in one of his screen units.
        patches: translations that lie on the page, see patches.py: (key, picture, left, top, how strong, the part of the page it stays in or None)."""
        texture = self.stream.held
        if texture is None:
            return
        rim = round(14 * k)
        x, y, w, h = (round(v) for v in view)
        self._fits((x - rim, y - rim, x + w + rim, y + h + rim))
        self.begin(self.p)
        self.clear_(self.p, ctypes.byref(Four(0, 0, 0, 0)))
        ok(self.end(self.p, None, None))
        left, top = self.stream.corner
        wide, high = self.stream._size
        a, b, c, d = max(0, x - left), max(0, y - top), min(wide, x + w - left), min(high, y + h - top)
        if c > a and d > b:
            context, part = self.stream._kept["context"], Part(a, b, 0, c, d, 1)
            _vtable_fn(context, 46, None, P, wintypes.UINT, wintypes.UINT, wintypes.UINT, wintypes.UINT, P, wintypes.UINT, ctypes.POINTER(Part))(
                context, self.have["back"], 0, a + left - self.box[0], b + top - self.box[1], 0, texture, 0, ctypes.byref(part))
        ox, oy = self.box[:2]
        self.begin(self.p)
        self.clip(self.p, ctypes.byref(Four(x - ox, y - oy, x + w - ox, y + h - oy)), 0)
        for key, picture, left_, top_, strong, inside in patches:
            one, pw, ph = self._picture(key, picture)
            if inside:
                self.clip(self.p, ctypes.byref(Four(inside[0] - ox, inside[1] - oy, inside[2] - ox, inside[3] - oy)), 0)
            self.image(self.p, one, ctypes.byref(Four(left_ - ox, top_ - oy, left_ - ox + pw, top_ - oy + ph)), strong, 0, None)
            if inside:
                self.unclip(self.p)
        if patches and len(self.pictures) > 2 * len(patches) + 40:  # those that have gone by long ago
            for key in self.pictures.keys() - {one[0] for one in patches} - {one[0] for one in numbers}:
                _com_release(self.pictures.pop(key)[1])
        for words, rows, warm in marks:
            for i, (a, b, c, d) in enumerate(rows):
                a, b, c, d = a - ox, b - oy, c - ox, d - oy
                if words:
                    self._paint((236, 178, 60, 74 + 20 * warm))
                    self.fill(self.p, ctypes.byref(Rounded(Four(a - 1.5 * k, b - k, c + 1.5 * k, d + k), 3 * k, 3 * k)), self.brush)
                    if warm > 0:
                        self._paint((214, 150, 30, 255))
                        self.fill(self.p, ctypes.byref(Rounded(Four(a - 1.5 * k, d + .5 * k, a - 1.5 * k + (c - a + 3 * k) * warm, d + 2.5 * k), 0, 0)), self.brush)
                elif not i:
                    ring = Rounded(Four(a - 3 * k, b - 3 * k, c + 3 * k, d + 3 * k), 6 * k, 6 * k)
                    self._paint((236, 178, 60, 26 + 34 * warm))
                    self.fill(self.p, ctypes.byref(ring), self.brush)
                    for colour, thick in (((20, 20, 24, 150), 4), ((226, 178, 84, 255), 2)):
                        self._paint(colour)
                        self.line(self.p, ctypes.byref(ring), self.brush, thick * k, None)
        self.unclip(self.p)
        for key, picture, mx, my in numbers:
            one, pw, ph = self._picture(key, picture)
            left_, top_ = round(mx - ox - pw / 2), round(my - oy - ph / 2)
            self.image(self.p, one, ctypes.byref(Four(left_, top_, left_ + pw, top_ + ph)), 1.0, 0, None)
        ok(self.end(self.p, None, None))
        ok(self.present(self.have["chain"], self.each, 0))
        if not self.shown:
            self.shown = True
            user32.SetWindowPos(self.hwnd, self._over_it(), 0, 0, 0, 0, 0x53)

    def _paint(self, c: tuple) -> None:
        self.colour(self.brush, ctypes.byref(Four(c[0] / 255, c[1] / 255, c[2] / 255, c[3] / 255)))

    def _picture(self, key, picture: tuple) -> tuple:
        """A number, painted once by whoever gave it: (its dots, width, height, bytes in a line)."""
        had = self.pictures.get(key)
        if not had or had[0] is not picture:
            if had:
                _com_release(had[1])
            data, w, h, line = picture
            out = P()
            ok(_vtable_fn(self.p, 4, HRESULT, Size, P, wintypes.UINT, ctypes.POINTER(PlainLooks), ctypes.POINTER(P))(
                self.p, Size(w, h), ctypes.cast(ctypes.c_char_p(data), P), line, ctypes.byref(PlainLooks(BGRA, PREMULTIPLIED, 96, 96)), ctypes.byref(out)))
            had = self.pictures[key] = picture, out
        return had[1], picture[1], picture[2]

    each = 1  # one picture for each time the screen refreshes: two that are ready at once are shown after each other, not one of them never
    under = 0  # his own sheet with the marks at rest: this one comes just over it, and under him and his cards

    def _over_it(self) -> int | None:
        me, pid, last, one = os.getpid(), wintypes.DWORD(), None, user32.GetTopWindow(None)
        for _ in range(300):
            if not one or one == self.under:
                break
            user32.GetWindowThreadProcessId(one, ctypes.byref(pid))
            if pid.value == me and one != self.hwnd and user32.IsWindowVisible(one):
                last = one
            one = user32.GetWindow(one, 2)
        return last or wintypes.HWND(-1)

    def hide(self) -> None:
        if self.shown:
            self.shown = False
            user32.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x97)

    def pump(self) -> None:
        """Windows wants an answer now and then from whoever has a window."""
        one = wintypes.MSG()
        while user32.PeekMessageW(ctypes.byref(one), None, 0, 0, 1):
            user32.DispatchMessageW(ctypes.byref(one))

    def close(self) -> None:
        for _, one in self.pictures.values():
            _com_release(one)
        self.pictures = {}
        if self.have.get("painter"):
            _vtable_fn(self.have["painter"], 74, None, P)(self.have["painter"], None)
        for name in ("canvas", "back", "brush", "painter", "painter device", "view", "place", "stage", "chain", "factory", "adapter", "dxgi"):
            _com_release(self.have.pop(name, None))
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = 0
