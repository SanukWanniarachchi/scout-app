"""What Kettle does outside his own small window: his portal, knocking rings, a light.

A see-through sheet that clicks go straight through. It exists only while something is on it."""

from __future__ import annotations

import ctypes
import math
from ctypes import wintypes

from PyQt6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QBackingStore, QColor, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QRegion, QSurface, QWindow

user32 = ctypes.WinDLL("user32")
user32.GetWindow.argtypes, user32.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
user32.GetTopWindow.argtypes, user32.GetTopWindow.restype = [wintypes.HWND], wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]


class Air(QWindow):
    def __init__(self, mouse=None) -> None:
        super().__init__()
        self.setSurfaceType(QSurface.SurfaceType.RasterSurface)
        form = self.format()
        form.setAlphaBufferSize(8)
        self.setFormat(form)
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint
        self.setFlags(flags if mouse else flags | Qt.WindowType.WindowTransparentForInput)
        self.setTitle("Scout")
        self.store, self.mouse, self.draw = QBackingStore(self), mouse, None  # mouse(what, x, y): clicks still go through where nothing is drawn

    def spread(self, left: float, top: float, right: float, bottom: float, draw, parts=None) -> None:
        """Over this part of the screen. draw(painter) works in screen units. parts: only these places are different from the last picture.
        All of a large sheet takes 2 ms, but five times as long while the browser is busy too, and then pictures get lost."""
        box = QRect(math.floor(left / 2) * 2, math.floor(top / 2) * 2, 0, 0)  # whole dots on a 150 % screen too
        box.setSize(QSize(math.ceil((right - box.left()) / 2) * 2, math.ceil((bottom - box.top()) / 2) * 2))
        same = self.draw == draw and self.geometry() == box and self.isVisible() and self.store.size() == box.size()
        self.draw = draw
        if same and parts is not None:
            some, all_ = [], QRect(0, 0, box.width(), box.height())
            for a, b, c, d in parts:  # in whole dots on a 150 % screen too
                x, y = math.floor((a - box.x()) / 2) * 2, math.floor((b - box.y()) / 2) * 2
                some.append(QRect(x, y, math.ceil((c - box.x() - x) / 2) * 2, math.ceil((d - box.y() - y) / 2) * 2) & all_)
            return self.paint([one for one in some if not one.isEmpty()])
        self.setGeometry(box)
        self.show()
        self.paint()

    def ready(self) -> None:
        """Shown once with nothing on it, far off the screen. Windows takes 20 ms to make a sheet, and that would be in the middle of a movement."""
        nothing = lambda p: None
        self.spread(-9000, -9000, -7800, -8300, nothing)
        QTimer.singleShot(150, lambda: self.draw is nothing and self.fold())

    def behind(self) -> None:
        """In front of every page, but behind him and his cards. Only those that stay on top count: behind another one it would lie under the page too."""
        mine, me, pid, last = int(self.winId()), ctypes.windll.kernel32.GetCurrentProcessId(), wintypes.DWORD(), None
        one = user32.GetTopWindow(None)
        for _ in range(300):
            if not one:
                break
            user32.GetWindowThreadProcessId(one, ctypes.byref(pid))
            if pid.value == me and one != mine and user32.IsWindowVisible(one) and user32.GetWindowLongW(one, -20) & 8:
                last = one
            one = user32.GetWindow(one, 2)
        if last:
            user32.SetWindowPos(mine, last, 0, 0, 0, 0, 0x13)

    def fold(self) -> None:
        self.draw = None
        self.hide()
        self.store.resize(QSize(1, 1))  # a sheet as large as the screen is 9 MB

    def paint(self, some: list[QRect] | None = None) -> None:
        if not self.draw or not self.isExposed() or some == []:
            return
        parts, all_ = some or [QRect(0, 0, self.width(), self.height())], QRegion()
        for one in parts:
            all_ += one
        if self.store.size() != self.size():
            self.store.resize(self.size())
        self.store.beginPaint(all_)
        p = QPainter(self.store.paintDevice())
        if some:
            p.setClipRegion(all_)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(QRect(0, 0, self.width(), self.height()), QColor(0, 0, 0, 0))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(-self.x(), -self.y())
        self.draw(p)
        p.end()
        self.store.endPaint()
        for one in parts:  # together Qt would send all that lies between them as well
            self.store.flush(QRegion(one))

    def exposeEvent(self, e) -> None:
        self.paint()

    def tell(self, what: str, e) -> None:
        if self.mouse:
            at = e.globalPosition()
            self.mouse(what, at.x(), at.y())

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.tell("press", e)

    def mouseMoveEvent(self, e) -> None:
        self.tell("move", e)

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.tell("release", e)

    def event(self, e) -> bool:
        if e.type() == QEvent.Type.Leave and self.mouse:
            self.mouse("leave", -9999, -9999)
        return super().event(e)


def rings(p: QPainter, x: float, y: float, size: float, q: float) -> None:
    """One knock on the glass, q from 0 to 1."""
    for late in (0, .22):
        if q > late:
            e = (q - late) / (1 - late)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for wide, colour in ((3.4, QColor(20, 26, 32)), (1.8, QColor(255, 255, 255))):  # a dark edge, or it would vanish on a white page
                p.setOpacity((1 - e) * (.25 if wide > 3 else .9))
                p.setPen(QPen(colour, wide * (1 - e) + .5))
                p.drawEllipse(QPointF(x, y), (.06 + .34 * e) * size, (.06 + .34 * e) * size)
    p.setOpacity(1)


def show_in_folder(path: str) -> None:
    """Explorer opens with the file picked out. Not through a command line, which stumbles over commas in names."""
    shell, ole = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    shell.ILCreateFromPathW.restype, shell.ILCreateFromPathW.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p]
    shell.ILFree.argtypes, shell.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p], [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_ulong]
    ole.CoInitializeEx(None, 2)
    where = shell.ILCreateFromPathW(path)
    if where:
        shell.SHOpenFolderAndSelectItems(where, 0, None, 0)
        shell.ILFree(where)
    ole.CoUninitialize()


def dim(p: QPainter, screen: QRectF, hole: QRectF, a: float) -> None:
    """Everything goes quiet except one place."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)  # each replaces what is there: one large plain field and four small ones, instead of four large ones on top of each other
    p.fillRect(screen, QColor(9, 14, 20, round(255 * .652 * a)))
    for i in range(8, -1, -1):  # a soft edge
        grow, q = 1.4 * i, i / 9
        p.setBrush(QColor(9, 14, 20, round(255 * a * .652 * q * q * (3 - 2 * q))))
        p.drawRoundedRect(hole.adjusted(-grow, -grow, grow, grow), 8 + grow, 8 + grow)
    p.restore()


def beams(p: QPainter, hole: QRectF, eye: tuple, size: float, a: float) -> None:
    """The light from the two eyes in his visor."""
    p.setPen(Qt.PenStyle.NoPen)
    far = math.hypot(hole.center().x() - eye[0], hole.center().y() - eye[1])
    for side in (-1, 1):
        at = QPointF(eye[0] + side * .1 * size, eye[1])
        corners = [at, hole.topLeft(), hole.topRight(), hole.bottomRight(), hole.bottomLeft()]
        beam = QRadialGradient(at, max(20, far * 1.15))
        for where, much in ((0, .6), (.18, .22), (1, .05)):
            beam.setColorAt(where, QColor(255, 218, 148, round(255 * much * a)))
        path = QPainterPath()
        path.addPolygon(hull(corners))
        path.closeSubpath()
        p.fillPath(path, beam)


def hull(points: list) -> QPolygonF:
    points = sorted(points, key=lambda q: (q.x(), q.y()))
    def half(line):
        out = []
        for q in line:
            while len(out) > 1 and (out[-1].x() - out[-2].x()) * (q.y() - out[-2].y()) - (out[-1].y() - out[-2].y()) * (q.x() - out[-2].x()) <= 0:
                out.pop()
            out.append(q)
        return out[:-1]
    return QPolygonF(half(points) + half(points[::-1]))
