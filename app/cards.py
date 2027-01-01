"""The smoked glass Kettle's things are made of, and the two real little windows of his bag: the list, and the buttons for what you chose.

Glass is a window that Windows itself blurs what is behind (nothing is ever photographed). It can be any size and strength, so it
grows out of his pot and goes back in. Everything is a spring with a goal: nothing ever jumps. What he says is in talk.py."""

from __future__ import annotations

import ctypes
import math
from ctypes import wintypes

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import look
from look import CARD, DIM, DOWN, FOCUS, HELD, LINE, LIT, MAIN, ON, PRESS, TEXT

user32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
SMOKE, RIM, GOLD = 0xAD1B1613, 0x625F5C, 0x459AC7  # how Windows wants them: strength, blue, green, red
GAP = 10
SHOW = True  # the checks keep them off the screen
STYLE = f"""
QWidget{{background:transparent;color:{TEXT};font:{look.BODY}px 'Segoe UI'}}
QLabel#title{{font:600 {look.TITLE}px 'Segoe UI'}} QLabel#more{{color:{DIM}}}
QPushButton{{border:1px solid {LINE};border-radius:8px;padding:6px 13px;min-height:20px}} QPushButton:hover{{background:{PRESS}}} QPushButton:pressed{{background:{DOWN}}} QPushButton:disabled{{color:{DIM};border-color:{PRESS}}}
QPushButton#main{{background:{MAIN};border-color:{MAIN};color:{ON};font-weight:600}} QPushButton#main:hover{{background:{LIT};border-color:{LIT}}} QPushButton#main:pressed{{background:{HELD};border-color:{HELD}}}
QPushButton#x{{border:0;padding:0;min-height:0}}
QLineEdit{{border:1px solid {LINE};border-radius:8px;padding:0 10px;min-height:32px;selection-background-color:#8a7238;placeholder-text-color:{DIM}}} QLineEdit:focus{{border-color:{FOCUS}}}
QScrollArea{{border:0}} QScrollBar:vertical{{width:8px;background:transparent;margin:0}} QScrollBar::handle:vertical{{background:{LINE};border-radius:4px;min-height:28px}}
QScrollBar::add-line,QScrollBar::sub-line{{height:0}} QScrollBar::add-page,QScrollBar::sub-page{{background:transparent}}"""


def clamp(v, a, b):
    return min(b, max(a, v))


def mix(a: float, b: float, q: float) -> float:
    return a + (b - a) * q


def font(size: float, weight=QFont.Weight.Normal) -> QFont:
    one = QFont("Segoe UI", weight=weight)
    one.setPixelSize(int(size)) if size == int(size) else one.setPointSizeF(size * .75)
    return one


STEP = 120.0  # the slowest a size changes in a second: one step of two in each picture


class Spring:
    """A number with a goal."""

    def __init__(self, x: float, k: float = 150, z: float = .82, least: float = 0) -> None:
        """least: it never goes slower than this in a second, but arrives. A size is seen in whole steps, and a soft end would be hops with pauses between them."""
        self.x, self.to, self.v, self.k, self.z, self.least = x, x, 0.0, k, z, least

    def step(self, dt: float) -> float:
        n, was = max(1, math.ceil(dt / .008)), self.x
        for _ in range(n):
            self.v += ((self.to - self.x) * self.k - self.v * 2 * self.z * math.sqrt(self.k)) * dt / n
            self.x += self.v * dt / n
        if self.least and (self.to - was) * self.v >= 0 and abs(self.x - was) < self.least * dt and abs(self.to - was) < 30:  # the end of its way
            far = self.to - was
            self.x = was + math.copysign(min(abs(far), self.least * dt), far)
        if abs(self.to - self.x) < .001 and (abs(self.v) < .01 or self.least):
            self.x, self.v = self.to, 0.0
        return self.x

    def jump(self, x: float) -> None:
        self.x, self.to, self.v = x, x, 0.0

    @property
    def still(self) -> bool:
        return self.x == self.to and not self.v


class Turning:
    """Words that make place for others on the same spot: the old ones go, and then the new ones come."""

    def __init__(self, now) -> None:
        self.now, self.was, self.t = now, now, 1.0

    def to(self, new) -> None:
        if new != self.now:
            self.was, self.now, self.t = self.shown, new, 0.0

    def step(self, dt: float) -> bool:
        """Does it look different now?"""
        moving, self.t = self.t < 1, min(1.0, self.t + dt / .2)
        return moving

    @property
    def shown(self):
        return self.now if self.t >= .5 else self.was

    @property
    def see(self) -> float:
        return abs(2 * self.t - 1)


def plate(p: QPainter, box: QRectF, r: float, line: str = LINE, deep: int = 3) -> None:
    """A small dark see-through plate, drawn, for the names round his head. Its shadow stays outside it."""
    path, around = QPainterPath(), QPainterPath()
    path.addRoundedRect(box, r, r)
    around.addRect(box.adjusted(-20, -20, 20, 20))
    p.save()
    p.setClipPath(around.subtracted(path))
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(deep, 0, -1):
        p.setBrush(QColor(6, 9, 13, 20))
        p.drawRoundedRect(box.adjusted(-i, -i + deep * .5, i, i + deep * .5), r + i, r + i)
    p.restore()
    p.setPen(QPen(QColor(line), 1))
    p.setBrush(QColor(CARD))
    p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), r, r)


def fade(p: QPainter, box: QRectF, over: float, under: float) -> None:
    """What scrolls goes out softly at the ends of its place, instead of through the middle of a line. over, under: how much there is beyond each end."""
    p.save()
    p.setOpacity(1)
    p.setPen(Qt.PenStyle.NoPen)
    for rest, y, far in ((over, box.top(), look.SCROLL), (under, box.bottom(), -look.SCROLL)):
        if rest > .5:
            go = QLinearGradient(0, y, 0, y + far)
            go.setColorAt(0, QColor(0, 0, 0, round(255 * min(1, rest / look.SCROLL))))
            go.setColorAt(1, QColor(0, 0, 0, 0))
            part = QRectF(box.left(), min(y, y + far), box.width(), look.SCROLL)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
            p.fillRect(part, go)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOver)
            p.fillRect(part, QColor(0, 0, 0, 1))  # or a click there would fall through the glass
    p.restore()


class Ends(QWidget):
    """The same for a list with real buttons in it: lies over it, and lets every click through."""

    def __init__(self, area) -> None:
        super().__init__(area)
        self.area, self.bar = area, area.verticalScrollBar()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.bar.valueChanged.connect(lambda _: self.update())
        self.bar.rangeChanged.connect(lambda *_: self.update())
        area.viewport().installEventFilter(self)

    def eventFilter(self, one, e) -> bool:
        if e.type() in (e.Type.Resize, e.Type.Show):
            self.setGeometry(self.area.viewport().geometry())
            self.raise_()
        return False

    def paintEvent(self, e) -> None:
        fade(QPainter(self), QRectF(self.rect()), self.bar.value(), self.bar.maximum() - self.bar.value())


def cross(p: QPainter, x: float, y: float, near: bool, down: bool = False) -> None:
    """The mark that puts something away, 28 by 28."""
    if near:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(DOWN if down else PRESS))
        p.drawRoundedRect(QRectF(x, y, 28, 28), 7, 7)
    p.setPen(QPen(QColor(TEXT if near else DIM), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(x + 10, y + 10), QPointF(x + 18, y + 18))
    p.drawLine(QPointF(x + 18, y + 10), QPointF(x + 10, y + 18))


class Cross(QPushButton):
    def __init__(self, up) -> None:
        super().__init__(up)
        self.setObjectName("x")
        self.setAccessibleName("Put this away")
        self.setFixedSize(28, 28)

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cross(p, 0, 0, self.underMouse() or self.keyed and self.hasFocus(), self.isDown())

    keyed = False

    def focusInEvent(self, e) -> None:
        self.keyed = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)  # you came to it with the keyboard
        super().focusInEvent(e)


class Veil(QWidget):
    """What a card with real buttons looked like a moment ago, over it, while it goes. The buttons under it work meanwhile."""

    def __init__(self, body: QWidget, was: QImage, top: int = 0) -> None:
        super().__init__(body)
        self.was, self.left, self.top = was, 1.0, top
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(body.rect().adjusted(0, top, 0, 0))
        self.raise_()
        self.show()

    def step(self, dt: float) -> bool:
        """Is it gone?"""
        self.left -= dt / .16
        if self.left <= 0:
            self.stop()
        self.update()
        return self.left <= 0

    def stop(self) -> None:
        self.hide()
        self.deleteLater()

    def paintEvent(self, e) -> None:
        p, see = QPainter(self), clamp(self.left, 0, 1)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        p.fillRect(self.rect(), QColor(0, 0, 0, round(255 * see)))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOver)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)  # what is the same in both doesn't change at all
        p.setOpacity(see)
        p.drawImage(0, -self.top, self.was)


def between(text: str, face: QFont, room: float) -> str:
    """A name that is too long keeps its beginning and its end, in whole words where that leaves enough of it."""
    f = QFontMetricsF(face)
    short = f.elidedText(text, Qt.TextElideMode.ElideMiddle, room)
    if short == text or short.count("…") != 1:
        return short
    a, b = short.split("…")
    split = text[len(a) - 1] == " " or text[len(a)] == " " or text[-len(b) - 1:][:1] == " " or b[:1] == " "
    if (whole := a.rpartition(" ")[0]) and len(whole) > .4 * len(a) and text[len(a):len(a) + 1] != " ":
        a, split = whole, True
    if (whole := b.partition(" ")[2]) and len(whole) > .4 * len(b) and text[-len(b) - 1:][:1] != " ":
        b, split = whole, True
    airy = f"{a.rstrip()} … {b.lstrip()}"
    return airy if split and f.horizontalAdvance(airy) <= room else f"{a.rstrip()}…{b.lstrip()}"


class Hand:
    """Do you point at something of his? Only when your pointer moved onto it, or moves on it. A card that comes out under a pointer that stands still, while you
    read or scroll, is not pointed at; and one that went away from under it isn't any more, whatever Windows has told by then."""

    FAR = 6  # turning the wheel shakes the mouse a little: that is not pointing yet

    def __init__(self) -> None:
        self.on, self.at, self.came = -1, None, None  # on: which of the boxes you point at, -1 for none. came: where the pointer stood when one came out under it

    def feel(self, at: tuple | None, boxes: list) -> int:
        """Every picture: where the pointer is, and where those things of his are now."""
        def lies(p) -> int:
            return next((i for i, b in enumerate(boxes) if b[0] <= p[0] < b[2] and b[1] <= p[1] < b[3]), -1) if p else -1
        was, self.at, i = self.at, at, lies(at)
        if i < 0:
            self.on, self.came = -1, None
        elif self.on >= 0 or was and lies(was) < 0:  # you went onto it
            self.on = i
        else:
            self.came = self.came or at
            if math.dist(at, self.came) > self.FAR:
                self.on = i
        return self.on

    def takes(self) -> None:
        """You pressed something on it, or turned the wheel for it."""
        self.on = max(self.on, 0)


class Glass(QWidget):
    """A plate of smoked glass. draw(painter) works in its full size, whatever size it has now."""

    def __init__(self, keys: bool = False, smoke: int = SMOKE) -> None:
        super().__init__()
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint
        self.setWindowFlags(flags if keys else flags | Qt.WindowType.WindowDoesNotAcceptFocus)
        for what in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating):
            self.setAttribute(what)
        if not SHOW:
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.setWindowTitle("Scout")
        self.resize(8, 8)  # else Windows first shows it at a size of its own, a flash
        self.face = None  # what is on it as one picture, only while it grows or shrinks
        self.next = None  # what is on it at the size it gets now
        self.full, self.spot, self.strong, self.rim_, self.box = (10.0, 10.0), None, 1.0, None, (0.0, 0.0, 0.0, 0.0)  # box: where it is now, left, top, right, bottom
        self.given = 0, 0  # the size it was last told to have
        self.bare, self.smoke, self.dressed = not smoke, smoke, False  # bare: only what is drawn on it, without the glass
        self.rim(RIM)

    def dress(self) -> None:
        """Windows makes the window and gives it its glass. That takes milliseconds, so it happens when it is first seen: the choices of a card
        come one after another, and so do these."""
        self.dressed = True
        self.rim(self.want)
        if SHOW and self.smoke:
            class Accent(ctypes.Structure):
                _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("colour", ctypes.c_uint), ("animation", ctypes.c_int)]

            class Data(ctypes.Structure):
                _fields_ = [("what", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]
            hwnd, accent = wintypes.HWND(int(self.winId())), Accent(4, 0, self.smoke, 0)
            dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)  # round corners and a soft shadow
            user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(Data(19, ctypes.addressof(accent), ctypes.sizeof(accent))))

    def rim(self, colour: int, moving: bool = False) -> None:
        """The thin line round it. Windows draws it one picture late, so while it grows or shrinks there is none."""
        if not moving:
            self.want = colour
        if self.dressed and colour != self.rim_ and not self.bare:
            self.rim_ = colour
            dwm.DwmSetWindowAttribute(wintypes.HWND(int(self.winId())), 34, ctypes.byref(ctypes.c_uint(colour)), 4)

    def stand(self, cx: float, cy: float, w: float, h: float, size: float = 1.0, strong: float = 1.0) -> None:
        """Its middle there, this large, at this scale and strength. In real screen dots, or it would move in steps of one and a half."""
        size = min(size, 1.0)  # it may swing past its place, but never past its size: a hair larger and back looks like a stutter, and makes every letter anew
        strong = clamp(strong, 0.0, 1.0) * clamp((size - .1) / .25, 0.0, 1.0)  # small and near his pot it is only a breath, never a blob on him
        if strong < .02:
            if self.isVisible():
                self.hide()
            self.box = cx, cy, cx, cy
            return
        if not self.dressed:
            self.dress()
        k, wide, high = self.devicePixelRatioF(), max(6, 2 * round(w * size / 2)), max(6, 2 * round(h * size / 2))  # even, so whole dots on a 150 % screen too
        pw, ph = round(wide * k), round(high * k)
        spot = round((cx - wide / 2) * k), round((cy - high / 2) * k)
        self.box, full = (spot[0] / k, spot[1] / k, (spot[0] + pw) / k, (spot[1] + ph) / k), (w, h)
        resized = (pw, ph) != self.given or abs(wide - self.width()) > 1 or abs(high - self.height()) > 1
        if full != self.full:
            self.full = full
            self.face = None
            if not resized:
                self.update()
        if resized:
            self.given = pw, ph
            if SHOW:
                if self.isVisible() and size == 1 and self.veil() == 1:  # drawn before the window changes: its edges and its words then go in one, however long the drawing takes
                    self.next = self.drawn()
                user32.SetWindowPos(int(self.winId()), None, *spot, pw, ph, 0x0114)  # SWP_NOCOPYBITS: don't shift old pixels before Qt paints
                if self.isVisible():
                    self.repaint()
                self.next = None
            else:
                self.resize(wide, high)
                self.again()
        elif spot != self.spot and SHOW:
            user32.SetWindowPos(int(self.winId()), None, *spot, 0, 0, 0x15)
        self.spot = spot
        self.rim(self.want if size > .97 else 0xFFFFFFFE, size <= .97)
        if abs(strong - self.strong) > .01 or strong == 1 != self.strong:
            self.strong = strong
            self.setWindowOpacity(strong)
        if not self.isVisible():
            if SHOW:  # both sides have to know the place, or it shows up somewhere else first
                self.setGeometry(round(spot[0] / k), round(spot[1] / k), wide, high)
            self.show()
            if SHOW:
                user32.SetWindowPos(int(self.winId()), None, *spot, pw, ph, 0x0114)

    def inside(self, at) -> QPointF:
        """Where the pointer is on it, in its full size."""
        return QPointF(at.x() * self.full[0] / max(1, self.width()), at.y() * self.full[1] / max(1, self.height()))

    def update(self, *where) -> None:
        """Something on it is different."""
        self.face = None
        super().update(*where)

    def again(self) -> None:
        """The same things on it, at another size or strength."""
        super().update()

    def veil(self) -> float:
        """How strongly what is on it shows."""
        return 1.0

    def drawn(self) -> QImage:
        """All that is on it, as a picture."""
        (w, h), k = self.full, self.devicePixelRatioF()
        image = QImage(max(1, math.ceil(w * k)), max(1, math.ceil(h * k)), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        q = QPainter(image)
        q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        q.scale(k, k)
        self.draw(q)
        q.end()
        return image

    def paintEvent(self, e) -> None:
        p, (w, h) = QPainter(self), self.full
        if self.next:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillRect(self.rect(), QColor(0, 0, 0, 1))
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            k = self.devicePixelRatioF()
            p.scale(1 / k, 1 / k)
            p.drawImage(0, 0, self.next)
            return
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))  # clicks fall through wherever nothing at all is drawn
        if (see := self.veil()) < .02:
            return
        p.setOpacity(see)
        if abs(self.width() - w) < 2.5 and abs(self.height() - h) < 2.5:
            self.face = None
            return self.draw(p)  # never a hair smaller or larger: each odd size makes every letter anew
        if not self.face:  # letters are slow to draw at a size they never had, and while it grows every picture has another size
            self.face = self.drawn()
        p.drawImage(QRectF(self.rect()), self.face, QRectF(0, 0, w * self.devicePixelRatioF(), h * self.devicePixelRatioF()))

    def draw(self, p: QPainter) -> None:
        pass


LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def code(size: float = look.SMALL) -> QFont:
    """The letters of code, all equally wide. Only one name: with a second one Windows opens every font of the PC (0.3 s, 16 MB)."""
    face = QFont("Cascadia Code" if "Cascadia Code" in QFontDatabase.families() else "Consolas")
    face.setStyleHint(QFont.StyleHint.Monospace)
    face.setPixelSize(round(size))
    return face


def warm() -> None:
    """Draws every letter once where nobody sees it: the first time takes long, and would be in the middle of a movement."""
    image = QImage(900, 60, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(QGuiApplication.primaryScreen().devicePixelRatio())
    p = QPainter(image)
    for size, weight in ((look.SMALL, QFont.Weight.Normal), (look.BODY, QFont.Weight.Normal), (look.TINY, QFont.Weight.DemiBold), (look.SMALL, QFont.Weight.DemiBold), (look.BODY, QFont.Weight.DemiBold), (look.TITLE, QFont.Weight.DemiBold), (look.TINY, QFont.Weight.Normal)):
        p.setFont(font(size, weight))
        p.drawText(QPointF(0, 20), LETTERS)
        p.drawText(QPointF(0, 40), ".,:;!?'\"()-/&%€$+=@#“”‘’…–•é")
    p.setFont(code())
    p.drawText(QPointF(0, 20), LETTERS)
    p.end()


class Card(Glass):
    """A plate with real buttons and fields. While it moves you see a picture of them."""
    back = None

    def __init__(self, deck, title: str, acts=(), wide: int = 316, sort: str = "", fill=None) -> None:
        super().__init__(sort == "list")
        self.setStyleSheet(STYLE)
        self.deck, self.wide, self.sort, self.hand = deck, wide, sort, Hand()
        self.p, self.x_, self.y_, self.h = Spring(0, *look.COME), Spring(0, *look.SLIDE), Spring(0, *look.SLIDE), Spring(0, *look.OPEN, STEP)
        self.out, self.loose, self.held, self.laid, self.dead, self.grip = True, False, False, False, False, None
        self.body, self.pic, self.old, self.blend, self.veil_ = None, None, None, 1.0, None
        self.say(title, acts, fill)
        self.h.jump(self.h.to)
        self.picture()

    # --- what is on it ---------------------------------------------------------------------
    def say(self, title: str, acts=(), fill=None) -> None:
        """New words on the same card: it fades over and grows or shrinks to fit."""
        if self.body:
            self.old, self.blend = self.painted(), 0.0
            self.body.hide()
            self.body.setParent(None)
            self.body.deleteLater()
        self.title = title
        self.body = b = QFrame(self)
        rows = QVBoxLayout(b)
        tight = self.sort == "list"
        rows.setContentsMargins(*((8, look.TOP, 8, 8) if tight else (look.EDGE, look.TOP, look.EDGE, 14)))
        rows.setSpacing(0)
        head = self.label(title, "title")
        head.setContentsMargins(8 if tight else 0, 0, 26, 8 if tight else 0)
        rows.addWidget(head)
        if fill:
            fill(self, rows)
        if acts:
            rows.addSpacing(12)
            self.buttons(rows, acts)
        away = Cross(b)
        away.move(self.wide - look.CROSS[0], look.CROSS[1])
        away.clicked.connect(self.put)
        b.setFixedWidth(self.wide)
        self.fit()
        self.setAccessibleName(title)
        if self.old:
            self.picture()
        elif self.isVisible():
            b.show()

    def label(self, text: str, name: str) -> QLabel:
        one = QLabel(text)
        one.setObjectName(name)
        one.setTextFormat(Qt.TextFormat.PlainText)
        one.setWordWrap(True)
        return one

    def buttons(self, rows, acts) -> None:
        line, used = None, 0
        for i, (name, do, *_) in enumerate(acts):
            b = QPushButton(name, self.body)  # its letters come from the style of the card, and its width from its letters
            if i == 0:
                b.setObjectName("main")
            b.setStyleSheet("")
            b.clicked.connect(lambda _=False, do=do: do(self))
            b.ensurePolished()
            w = b.sizeHint().width()
            if line is None or used + w > self.wide - 32:
                if line is not None:
                    rows.addSpacing(7)
                line, used = QHBoxLayout(), 0
                line.setSpacing(7)
                line.setAlignment(Qt.AlignmentFlag.AlignLeft)
                rows.addLayout(line)
            line.addWidget(b)
            used += w + 7

    def fit(self) -> None:
        rows = self.body.layout()
        self.body.ensurePolished()
        for one in self.body.findChildren(QWidget):
            one.ensurePolished()
        rows.invalidate()
        rows.activate()
        high = rows.totalHeightForWidth(self.wide) if rows.hasHeightForWidth() else rows.totalSizeHint().height()
        high += high % 2
        self.h.to = float(high)
        self.body.setGeometry(0, 0, self.wide, high)
        if self.pic:  # it is still moving: what you see is this picture
            self.pic = self.painted()

    # --- how it moves --------------------------------------------------------------------------
    def painted(self) -> QImage:
        """Its words and buttons as a picture."""
        k, size = self.devicePixelRatioF(), self.body.size()
        image = QImage(size * k, QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(k)
        image.fill(0)
        self.body.render(image, flags=QWidget.RenderFlag.DrawChildren)
        return image

    def picture(self) -> None:
        if not self.pic or self.old and not self.blend:
            self.pic = self.painted()
        self.body.hide()
        self.update()

    def leave(self) -> None:
        """Something else is going to be on it in a moment: what is there now goes over into that."""
        if not self.pic and self.isVisible():
            was = self.painted()
            if self.veil_:
                self.veil_.stop()
            self.veil_ = Veil(self.body, was)

    def put(self, *_) -> None:
        """Back into his pot."""
        if not self.out:
            return
        if self.veil_:
            self.veil_.hide()
        self.out, self.p.k, self.p.z = False, 210, .95
        self.picture()
        self.deck.gone(self)

    def pause(self) -> bool:
        return self.held or self.hand.on >= 0 or self.isActiveWindow()

    def step(self, dt: float) -> None:
        if not self.held:
            self.x_.to, self.y_.to = round(self.x_.to), round(self.y_.to)
        self.x_.k = self.y_.k = 900 if self.held else look.SLIDE[0]
        if not self.held and not self.h.still:  # it gets longer or shorter and moves to keep its place: both in one, or its edge trembles
            (self.y_.k, self.y_.z), self.y_.least = look.OPEN, STEP
        else:
            self.y_.z, self.y_.least = look.SLIDE[1], 0
        self.p.to = 1.0 if self.out and not self.deck.hush() else 0.0  # hushed: it waits in his pot until he has said what he wants to say
        for one in (self.x_, self.y_, self.h, self.p):
            one.step(dt)
        self.blend = min(1.0, self.blend + dt / .2)
        if self.veil_ and self.veil_.step(dt):
            self.veil_ = None
        q, (fx, fy) = self.p.x, self.deck.mouth()
        moving = not (self.p.still and self.blend >= 1 and self.h.still)
        if moving and not self.pic:
            self.picture()
        elif not moving and self.pic and self.out and q == 1:
            self.pic = self.old = None
            self.body.show()
            self.update()
        if self.blend < 1:
            self.update()
        self.rim(GOLD if self.isActiveWindow() and self.sort == "list" else RIM)
        h = 2.0 * round(max(20, self.h.x) / 2)
        top = self.y_.x if abs(self.y_.v) < abs(self.y_.v + self.h.v) else self.y_.x + self.h.x - h  # its height goes in steps of two: the edge that hardly moves stays exact
        self.stand(mix(fx, self.x_.x + self.wide / 2, q), mix(fy, top + h / 2, 1 - (1 - min(q, 1)) ** 2), self.wide, h, max(.05, mix(.08, 1, q)), 0 if q < .03 else q * 7)
        if not self.out and q < .07:
            self.dead = True
            self.hide()
            self.deleteLater()

    def draw(self, p: QPainter) -> None:
        if self.pic:
            if self.old and self.blend < 1:
                p.setOpacity(1 - self.blend)
                p.drawImage(0, 0, self.old)
                p.setOpacity(self.blend)
            p.drawImage(0, 0, self.pic)

    # --- you take it ---------------------------------------------------------------------------------
    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.out:
            at = e.globalPosition()
            self.grip = at, at.x() - self.x_.x, at.y() - self.y_.x

    def mouseMoveEvent(self, e) -> None:
        if not self.grip:
            return
        at = e.globalPosition()
        if not self.held and (at - self.grip[0]).manhattanLength() > 5:
            self.held = self.loose = True
            self.grabMouse()
            self.raise_()
        if self.held:
            a = self.deck.room()
            self.x_.to, self.y_.to = clamp(at.x() - self.grip[1], a[0] + 40 - self.wide, a[2] - 40), clamp(at.y() - self.grip[2], a[1], a[3] - 40)

    def mouseReleaseEvent(self, e) -> None:
        if self.held:
            self.held = False
            self.releaseMouse()
            if self.deck.over_him(e.globalPosition()):  # dropped on him: it goes back in
                self.put()
        self.grip = None

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            if not (self.back and self.back()):  # one step back first, if there is one
                self.put()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e) -> None:
        e.ignore()
        self.put()


class Deck:
    """The cards that are out. mouth() says where his pot is, room() the edges of the screen, girth() how much space he and his things take, hush() whether they wait in his pot."""

    def __init__(self, mouth, room, girth, over_him, gone, hush) -> None:
        self.mouth, self.room, self.girth, self.over_him, self.gone, self.hush, self.cards, self.side = mouth, room, girth, over_him, gone, hush, [], 1

    def add(self, title: str, acts=(), **more) -> Card:
        card = Card(self, title, acts, **more)
        self.cards.append(card)
        return card

    def all_in(self) -> None:
        for c in list(self.cards):
            c.put()

    def step(self, dt: float, height: float) -> None:
        if not self.cards:
            return
        self.lay(height)
        for c in self.cards:
            c.step(dt)
        self.cards = [c for c in self.cards if not c.dead]

    def lay(self, height: float) -> None:
        """Beside him, one above the other, never off the screen, never on him."""
        cards = [c for c in reversed(self.cards) if c.out and not c.loose]
        if not cards:
            return
        a, (mx, my), girth = self.room(), self.mouth(), self.girth()
        feet, top, low = my + height * .62, a[1] + 8, a[3] - 8
        free = lambda d: a[2] - mx if d > 0 else mx - a[0]
        need, high = girth + 12 + max(c.wide for c in cards) + 8, sum(c.h.to + GAP for c in cards)
        if free(self.side) < need and free(-self.side) > free(self.side) + 40:
            self.side = -self.side
        if free(self.side) < need:  # no room on either side: under him, or over him
            y = feet + 14 if feet + 14 + high < low else max(top, my - height * .6 - self.girth(True) - high)
            for c in cards:
                self.to(c, clamp(mx - c.wide / 2, a[0] + 8, a[2] - c.wide - 8), y)
                y += c.h.to + GAP
            return
        y = clamp(feet - height * .2, min(top + high - GAP, low), low)
        for c in cards:
            x = mx + self.side * (girth + 12) - (c.wide if self.side < 0 else 0)
            self.to(c, clamp(x, a[0] + 8, a[2] - c.wide - 8), y - c.h.to)
            y -= c.h.to + GAP

    @staticmethod
    def to(card: Card, x: float, y: float) -> None:
        card.x_.to, card.y_.to = x, y
        if not card.laid:
            card.laid = True
            card.x_.jump(x)
            card.y_.jump(y)
