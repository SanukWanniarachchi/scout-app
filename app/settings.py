"""His right-click menu, and the settings that grow out of him. They look and move as in preview/settings.js.

One window for everything you can set or see about him, in three parts: Connections, Memory and Kettle. Everything works at once: there is no Save.
While it is open his messages wait. The menu and the window are the same smoked glass as his cards, a little darker."""

from __future__ import annotations

import json
import math
import subprocess
import threading
import time
import traceback

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

import cards
import look
import claude
import keep
import media
import profile
import windows
from cards import GOLD, RIM, Glass, Spring, clamp, mix
from jobs import Trouble
from look import DIM, FOCUS, GRID, LINE, OK, PRESS, SMALL, TEXT, WARN
from shapes import BOLD, MID, PLAIN, RIGHT, Words, cut, fill, stroke, wide

WIDE, SIDE, ROOM = 480, 13, 438  # the window; where its rows begin; how wide the words in them can be
MENU, PANEL = 0xD11B1613, 0xD61B1613  # how dark their glass is
LANGUAGES = ("Sinhala", "English", "Tamil", "Dutch", "French", "German")
SIZES = (("Small", 60), ("Medium", 90), ("Large", 120), ("Extra large", 160))
MOODS = (("Listening", "listen"), ("Thinking", "think"), ("Reading", "read"), ("Found it", "found"), ("Done", "done"), ("Trouble", "fail"))
KEY = Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason
STYLE = cards.STYLE + f"""
QPushButton#pill{{padding:5px 10px;min-height:20px}} QPushButton#pill:focus[key="1"]{{border-color:{FOCUS}}}
QPushButton#plain{{border:1px solid transparent;color:{DIM};padding:4px 9px;min-height:19px}} QPushButton#plain:hover{{color:{TEXT}}} QPushButton#plain:focus[key="1"]{{border-color:{FOCUS}}}
QFrame#pick{{background:#12ffffff;border-radius:9px}} QFrame#pick QPushButton{{border:1px solid transparent;border-radius:7px;padding:3px 9px;min-height:20px;color:{DIM}}}
QFrame#pick QPushButton:hover{{background:transparent;color:{TEXT}}} QFrame#pick QPushButton:checked{{background:#26ffffff;color:{TEXT};font-weight:600}} QFrame#pick QPushButton:focus[key="1"]{{border-color:{FOCUS}}}
QPushButton#head{{border:0;padding:0;min-height:57px;max-height:57px}} QPushButton#tabs{{border:0;padding:0;min-height:38px;max-height:38px}} QPushButton#switch{{border:0;padding:0;min-height:27px;max-height:27px;min-width:44px;max-width:44px}}
QComboBox{{background:#262a30;border:1px solid {LINE};border-radius:8px;padding:4px 10px;min-height:22px}} QComboBox:focus{{border-color:{FOCUS}}} QComboBox::drop-down{{border:0;width:22px}} QComboBox::down-arrow{{image:none}}
QComboBox QAbstractItemView{{background:#262a30;border:1px solid {LINE};selection-background-color:#3a3f46;outline:0;padding:4px}}
QLineEdit#prof{{background:#16ffffff;border:1px solid {LINE};border-radius:7px;padding:4px 8px;color:{TEXT};min-height:22px}} QLineEdit#prof:focus{{border-color:{FOCUS}}}"""


# --- his menu -----------------------------------------------------------------------------------------------------------
class Menu(Glass):
    """rows: (name, the key for it, what it does), or None for a line."""

    def __init__(self, rows: list) -> None:
        super().__init__(True, MENU)
        self.rows, self.at, self.down, self.before, self.since = rows, -1, -1, 0, 0.0
        self.places, y = [], 7.0
        self.wide = max(228, *(wide(r[0]) + wide(r[1], SMALL) + 22 + 22 + 14 for r in rows if r))
        for r in rows:
            high = 34.0 if r else 11.0
            self.places.append((y, high))
            y += high
        self.high = 2 * round((y + 7) / 2)
        self.setAccessibleName("Kettle's menu")

    def names(self) -> list:
        return [r[0] for r in self.rows if r]

    def open(self, x: float, y: float, screen: tuple, before: int = 0) -> None:
        """At the pointer, on its left, and always on the screen."""
        x0, y0, x1, y1 = screen
        self.at, self.down, self.before, self.since = -1, -1, before, time.monotonic()
        left, top = clamp(x - self.wide, x0 + 6, x1 - self.wide - 6), clamp(y - self.high / 2, y0 + 6, y1 - self.high - 6)
        self.stand(left + self.wide / 2, top + self.high / 2, self.wide, self.high)
        self.raise_()
        self.activateWindow()

    def shut(self) -> None:
        if self.isVisible():
            mine = self.isActiveWindow()
            self.stand(self.box[0], self.box[1], self.wide, self.high, 1, 0)
            if mine and self.before:  # back to the window you were in
                windows.user32.SetForegroundWindow(self.before)

    def over(self, at) -> int:
        y = at.y()
        return next((i for i, (top, high) in enumerate(self.places) if self.rows[i] and top <= y < top + high and 0 <= at.x() < self.wide), -1)

    def draw(self, p: QPainter) -> None:
        for i, ((y, high), r) in enumerate(zip(self.places, self.rows)):
            if not r:
                fill(p, QRectF(17, y + 5, self.wide - 34, 1), GRID)
                continue
            if i == self.at:
                fill(p, QRectF(7, y, self.wide - 14, high), PRESS, 8)
            Words(r[0]).draw(p, 18, y + 6.5)
            Words(r[1], SMALL).draw(p, 0, y + 8, DIM, RIGHT, self.wide - 18)

    def mark(self, i: int) -> None:
        if i != self.at:
            self.at = i
            self.update()

    def pick(self, i: int) -> None:
        self.shut()
        self.rows[i][2]()

    def mouseMoveEvent(self, e) -> None:
        self.mark(self.over(e.position()))

    def enterEvent(self, e) -> None:
        self.setMouseTracking(True)

    def leaveEvent(self, e) -> None:
        self.mark(-1)

    def mousePressEvent(self, e) -> None:
        self.down = self.over(e.position())

    def mouseReleaseEvent(self, e) -> None:
        i, self.down = self.over(e.position()), -1
        if i >= 0:
            self.pick(i)

    def keyPressEvent(self, e) -> None:
        real, key = [i for i, r in enumerate(self.rows) if r], e.key()
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            d = 1 if key in (Qt.Key.Key_Down, Qt.Key.Key_Tab) else -1
            self.mark(real[(real.index(self.at) + d) % len(real)] if self.at in real else real[0 if d > 0 else -1])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.at >= 0:
            self.pick(self.at)
        elif key == Qt.Key.Key_Escape:
            self.shut()

    def event(self, e) -> bool:
        if e.type() == e.Type.WindowDeactivate:
            self.before = 0  # you clicked another window: that one stays in front
            self.shut()
        return super().event(e)


# --- small things in the window ---------------------------------------------------------------------------------------------
class Keyed:
    """Shows that it has the keyboard, but only when you came to it with the keyboard."""

    def focusInEvent(self, e) -> None:
        self.setProperty("key", "1" if e.reason() in KEY else "0")
        self.style().polish(self)
        super().focusInEvent(e)

    def focusOutEvent(self, e) -> None:
        self.setProperty("key", "0")
        self.style().polish(self)
        super().focusOutEvent(e)

    @property
    def keyed(self) -> bool:
        return self.hasFocus() and self.property("key") == "1"


class Button(Keyed, QPushButton):
    def __init__(self, name: str, do, kind: str = "pill", tell: str = "") -> None:
        super().__init__(name)
        self.setObjectName(kind)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(tell or name)
        self.clicked.connect(lambda *_: do())


class Text(QWidget):
    """Words that never move, in lines as high as in the preview."""

    def __init__(self, text: str, size: float = SMALL, weight=PLAIN, colour: str = DIM, room: float = ROOM, over: float = 0, under: float = 0, left: float = 8, high: float = 0) -> None:
        super().__init__()
        self.words, self.colour, self.over, self.left = Words(text, size, weight, room, high), colour, over, left
        self.setFixedHeight(round(over + self.words.high + under))
        self.setAccessibleName(text)

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        self.words.draw(p, self.left, self.over, self.colour)


class Two(QWidget):
    """A line, and a small one under it."""

    def __init__(self, text: str, small: str = "", room: float = 280) -> None:
        super().__init__()
        self.a, self.b = Words(text, room=room), Words(small, SMALL, room=room) if small else None
        self.setMinimumWidth(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(round(self.a.high + (self.b.high if self.b else 0)))
        self.setAccessibleName(f"{text}. {small}".strip(". "))

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        self.a.draw(p, 0, 0)
        if self.b:
            self.b.draw(p, 0, self.a.high, DIM)


class Key(QWidget):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.words = Words(text, 13)
        self.setFixedSize(self.words.wide + 18, 25)
        self.setAccessibleName(text)

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(LINE), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 6, 6)
        self.words.draw(p, 9, 3)


class Choice(QComboBox):
    """A list to choose from, with an arrow of its own."""

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        p, x, y = QPainter(self), self.width() - 15.0, self.height() / 2
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        stroke(p, TEXT, 1.5)
        p.drawPolyline([QPointF(x - 3.5, y - 2), QPointF(x, y + 2), QPointF(x + 3.5, y - 2)])


class Moving:
    """A small thing with a spring of its own. The window steps it."""
    q: Spring

    def step(self, dt: float) -> None:
        if not self.q.still:
            self.q.step(dt)
            self.update()


class Switch(Moving, Keyed, QPushButton):
    def __init__(self, name: str, on: bool, do) -> None:
        super().__init__()
        self.setObjectName("switch")  # the sizes of these three are in STYLE: one that is set here would be lost to it
        self.setFixedSize(44, 27)  # 40 by 23, with room for the line when it has the keyboard
        self.setCheckable(True)
        self.setChecked(on)
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.q = Spring(float(on), *look.SWAP)
        self.toggled.connect(lambda yes: (setattr(self.q, "to", float(yes)), do(yes)))

    def paintEvent(self, e) -> None:
        p, q = QPainter(self), clamp(self.q.x, 0, 1)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill(p, QRectF(2, 2, 40, 23), "#33ffffff", 11.5)
        p.setOpacity(q)
        fill(p, QRectF(2, 2, 40, 23), "#b5842f", 11.5)
        p.setOpacity(1)
        fill(p, QRectF(5 + 17 * q, 5, 17, 17), TEXT, 8.5)
        if self.keyed:
            stroke(p, FOCUS, 1)
            p.drawRoundedRect(QRectF(.5, .5, 43, 26), 13, 13)


class Tabs(Moving, Keyed, QPushButton):
    """The three parts. The light place slides to the one you choose."""

    def __init__(self, names: tuple, at: int, do) -> None:
        super().__init__()
        self.names, self.at, self.do, self.near, self.q = names, at, do, -1, Spring(float(at), *look.SWAP)
        self.setObjectName("tabs")
        self.setFixedHeight(38)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tell()

    def tell(self) -> None:
        self.setAccessibleName(f"{self.names[self.at]}, part {self.at + 1} of {len(self.names)}. Arrow left and right for the others")

    def paintEvent(self, e) -> None:
        p, w = QPainter(self), (self.width() - 6) / len(self.names)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill(p, QRectF(self.rect()), "#12ffffff", 11)
        fill(p, QRectF(3 + w * self.q.x, 3, w, 32), "#26ffffff", 8)
        for i, name in enumerate(self.names):
            Words(name, look.BODY, BOLD if i == self.at else PLAIN).draw(p, 3 + w * i, 8.5, TEXT if i in (self.at, self.near) else DIM, MID, w)
        if self.keyed:
            stroke(p, FOCUS, 1)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 11, 11)

    def go(self, i: int) -> None:
        if i != self.at:
            self.at, self.q.to = i, float(i)
            self.tell()
            self.do(i)
            self.update()

    def over(self, e) -> int:
        return int(clamp((e.position().x() - 3) / ((self.width() - 6) / len(self.names)), 0, len(self.names) - 1))

    def mouseMoveEvent(self, e) -> None:
        self.near = self.over(e)
        self.update()

    def leaveEvent(self, e) -> None:
        self.near = -1
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        if self.rect().contains(e.position().toPoint()):
            self.go(self.over(e))

    def keyPressEvent(self, e) -> None:
        d = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(e.key())
        self.go((self.at + d) % len(self.names)) if d else super().keyPressEvent(e)


class Head(Keyed, QPushButton):
    """The line of a connection: its name, how it is, and the mark that it opens."""

    def __init__(self, con) -> None:
        super().__init__()
        self.con = con
        self.setObjectName("head")
        self.setFixedHeight(57)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda *_: con.panel.unfold(con.key))
        self.tell()

    def tell(self) -> None:
        self.setAccessibleName(f"{self.con.name}, {self.con.small}: {self.con.state[1]}. {'Close' if self.con.q.to else 'Open'}")

    def paintEvent(self, e) -> None:
        p, w, (kind, word) = QPainter(self), self.width(), self.con.state
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse() or self.keyed:
            fill(p, QRectF(0, 0, w, 57), PRESS, 8)
        state = Words(word, 13)
        x = w - 8 - 24 - state.wide
        room = x - 15 - 12 - 8
        Words(cut(self.con.name, look.BODY, BOLD, room), look.BODY, BOLD).draw(p, 8, 9)
        Words(cut(self.con.small, SMALL, PLAIN, room), SMALL).draw(p, 8, 29.3, DIM)
        state.draw(p, x, 19)
        if kind == "off":
            p.setPen(QPen(QColor(DIM), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(x - 11, 28.5), 3.25, 3.25)
        else:
            fill(p, QRectF(x - 15, 24.5, 8, 8), WARN if kind == "need" else OK, 4)
        p.translate(w - 14, 28.5)
        p.rotate(90 * clamp(self.con.q.x, 0, 1))
        stroke(p, TEXT, 1.7)
        p.drawPolyline([QPointF(-2, -4), QPointF(2, 0), QPointF(-2, 4)])


class Con(QWidget):
    """A connection. Under its line is what there is to say and to set, which unfolds."""

    def __init__(self, panel, key: str, name: str, small: str, state: tuple, deep: list, last: bool = False) -> None:
        super().__init__()
        self.panel, self.key, self.name, self.small, self.state, self.last = panel, key, name, small, state, last
        self.q = Spring(float(panel.open_ == key), *look.OPEN)
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 1)
        rows.setSpacing(0)
        self.head, self.clip = Head(self), QWidget()
        rows.addWidget(self.head)
        rows.addWidget(self.clip)
        self.deep = QWidget(self.clip)
        inner = QVBoxLayout(self.deep)
        inner.setContentsMargins(0, 0, 0, 11)
        inner.setSpacing(0)
        for one in deep:
            inner.addWidget(one)
        self.lay()

    def lay(self) -> None:
        self.deep.ensurePolished()
        self.deep.layout().activate()
        self.full = self.deep.sizeHint().height()
        self.deep.setGeometry(0, 0, WIDE - 2 * SIDE, self.full)
        self.clip.setFixedHeight(round(self.full * clamp(self.q.x, 0, 1)))
        self.clip.setVisible(self.q.x > 0 or self.q.to > 0)

    def paintEvent(self, e) -> None:
        if not self.last:
            fill(QPainter(self), QRectF(8, self.height() - 1, self.width() - 16, 1), GRID)

    def step(self, dt: float) -> bool:
        if self.q.still:
            return False
        self.q.step(dt)
        self.clip.setFixedHeight(round(self.full * clamp(self.q.x, 0, 1)))
        self.clip.setVisible(self.q.x > 0 or self.q.to > 0)
        self.head.update()
        return True


def beside(left: QWidget, right: QWidget, over: int = 6, under: int = 6) -> QWidget:
    """Something with what you can do about it at its right."""
    one = QWidget()
    row = QHBoxLayout(one)
    row.setContentsMargins(8, over, 8, under)
    row.setSpacing(14)
    row.addWidget(left, 1)
    row.addWidget(right, 0, Qt.AlignmentFlag.AlignVCenter)
    return one


def buttons(*all_) -> QWidget:
    one = QWidget()
    rows, line, used = QVBoxLayout(one), None, 0
    rows.setContentsMargins(8, 7, 8, 0)
    rows.setSpacing(7)
    wides = [wide(b.text()) + 22 for b in all_]
    row, whole = 1, 0
    for w in wides:
        row, whole = (row + 1, w + 7) if whole and whole + w > ROOM else (row, whole + w + 7)
    each = math.ceil(len(all_) / row) if row > 1 else len(all_)  # as many on each row, so none stands there alone
    for i, (b, w) in enumerate(zip(all_, wides)):
        if line is None or used + w > ROOM or i % each == 0:
            line, used = QHBoxLayout(), 0
            line.setSpacing(7)
            line.setAlignment(Qt.AlignmentFlag.AlignLeft)
            rows.addLayout(line)
        line.addWidget(b)
        used += w + 7
    return one


class Kept(QWidget):
    """Something he remembers, with a line under it."""

    def __init__(self, text: str, small: str, name: str, do, tell: str = "", kind: str = "plain", line: bool = True) -> None:
        super().__init__()
        self.line = line
        b = Button(name, do, kind, tell)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 5, 8, 6)
        row.setSpacing(10)
        row.addWidget(Two(text, small, ROOM - wide(name) - 40), 1)
        row.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setMinimumHeight(41)

    def paintEvent(self, e) -> None:
        if self.line:
            fill(QPainter(self), QRectF(8, self.height() - 1, self.width() - 16, 1), GRID)


# --- the window ----------------------------------------------------------------------------------------------------------------
class Window(Glass):
    def __init__(self, panel) -> None:
        super().__init__(True, PANEL)
        self.panel, self.grip = panel, None
        self.setStyleSheet(STYLE)
        self.setAccessibleName("Kettle's settings")
        self.body, self.pic, self.veil_ = QFrame(self), None, None
        rows = QVBoxLayout(self.body)
        rows.setContentsMargins(SIDE, 15, SIDE, 19)
        rows.setSpacing(0)
        rows.addWidget(Text("Settings", look.TITLE, BOLD, TEXT, under=10, high=24.7))
        self.tabs = Tabs(("Connections", "Memory", "Kettle"), 0, panel.turn)
        line = QHBoxLayout()
        line.setContentsMargins(8, 0, 8, 6)
        line.addWidget(self.tabs)
        rows.addLayout(line)
        self.scroll = QScrollArea()
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        rows.addWidget(self.scroll)
        self.ends = cards.Ends(self.scroll)
        self.away = cards.Cross(self.body)
        self.away.setAccessibleName("Close settings")
        self.away.move(WIDE - SIDE - 8 - look.CROSS[0] + look.EDGE, 13)  # as on his cards: it ends where the words end, beside the title
        self.away.clicked.connect(lambda *_: panel.shut())
        self.pane = None

    def draw(self, p: QPainter) -> None:
        if self.pic:
            p.drawImage(0, 0, self.pic)

    def picture(self):
        """All that is on it as a picture, for while it grows or shrinks."""
        from PyQt6.QtGui import QImage
        k, size = self.devicePixelRatioF(), self.body.size()
        image = QImage(size * k, QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(k)
        image.fill(0)
        self.body.render(image, flags=QWidget.RenderFlag.DrawChildren)
        return image

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 48:  # you take it by its title
            at, (x, y) = e.globalPosition(), (self.panel.x_.x, self.panel.y_.x)
            self.grip = at.x() - x, at.y() - y
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e) -> None:
        if self.grip:
            self.panel.carry(e.globalPosition().x() - self.grip[0], e.globalPosition().y() - self.grip[1])

    def mouseReleaseEvent(self, e) -> None:
        self.grip = None
        self.unsetCursor()

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.panel.shut()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e) -> None:
        e.ignore()
        self.panel.shut()


class Panel(QObject):
    """What stands in the settings, and how the window moves."""
    came = pyqtSignal(object)  # something to do back here, from a thread

    def __init__(self, talk) -> None:
        super().__init__(talk)
        self.talk, self.him, self.on, self.window, self.loose, self.tab, self.open_, self.high, self.stood = talk, talk.him, False, None, None, 0, "", 300.0, 0.0
        self.p, self.x_, self.y_, self.h = Spring(0, *look.COME), Spring(0, look.SLIDE[0], 1.0), Spring(0, look.SLIDE[0], 1.0), Spring(300, *look.OPEN, cards.STEP)
        self.gone, self.adding, self.found, self.busy, self.trouble, self.checked, self.mic, self.room, self.menu, self.menu_type_key, self.profile_err = None, False, None, set(), {}, "", None, 0.0, None, None, ""
        self.came.connect(lambda do: do())

    @property
    def skills(self):
        return self.talk.skills

    # --- his menu --------------------------------------------------------------------------------------------------
    def ask(self, x: float, y: float) -> None:
        """You right-clicked him."""
        him = self.him
        type_key = "Win+Alt+T" if self.talk.type_key_on() else ""
        if not self.menu or self.menu_type_key != type_key:
            self.menu_type_key = type_key
            self.menu = Menu([("Open his bag", "Double-click", lambda: him.bag.toggle(True)), ("Talk to him", "Copilot key", self.talk.press), ("Type to him", type_key, self.talk.type), None,
                              ("Settings", "", self.open), None, ("Hide him", "Win+Alt+S", him.call), ("Close him", "", him.leave)])
        self.menu.open(x, y, him.screen_(), self.skills.in_front() if cards.SHOW else 0)

    # --- opening and shutting ------------------------------------------------------------------------------------------
    def open(self, tab: int | None = None) -> None:
        if self.on:
            return
        if self.him.bag.open:
            self.him.bag.toggle(False)
        self.talk.stop()
        if not self.window:
            self.window = Window(self)
        self.on, self.loose, self.open_, self.gone, self.adding, self.trouble, self.checked, self.profile_err = True, None, "", None, False, {}, "", ""
        if tab is not None:
            self.window.tabs.at = tab
        self.tab = self.window.tabs.at
        self.window.tabs.q.jump(self.tab)
        self.fill()
        self.h.jump(self.high)
        self.goal(True)
        self.x_.jump(self.x_.to)
        self.y_.jump(self.y_.to)
        self.window.tabs.setFocus(Qt.FocusReason.PopupFocusReason)
        self.talk.act("present", .8)
        self.listen_for()

    def shut(self) -> None:
        if not self.on:
            return
        self.on = False
        w = self.window
        w.pic = w.picture()
        w.body.hide()
        w.update()
        if w.isActiveWindow() and cards.SHOW and (front := self.skills.in_front()):  # back to the window you were in
            windows.user32.SetForegroundWindow(front)

    def turn(self, tab: int) -> None:
        self.tab, self.open_, self.gone, self.adding, self.profile_err = tab, "", None, False, ""
        self.fill(True)

    def carry(self, x: float, y: float) -> None:
        x0, y0, x1, y1 = self.him.screen_()
        self.loose = clamp(x, x0 + 60 - WIDE, x1 - 60), clamp(y, y0, y1 - 50)
        self.x_.jump(self.loose[0])
        self.y_.jump(self.loose[1])

    def goal(self, fresh: bool = False) -> None:
        x0, y0, x1, y1 = self.him.screen_()
        if self.loose:
            self.x_.to, self.y_.to = self.loose[0], clamp(self.loose[1], y0, max(y0, y1 - 8 - self.high))
            return
        me, feet, u = self.him.x_, self.him.y_, self.him.size_ / 60
        self.x_.to = clamp(me - 46 * u - WIDE if me > (x0 + x1) / 2 else me + 46 * u, x0 + 8, max(x0 + 8, x1 - WIDE - 8))
        if fresh:
            self.stood = feet - self.high * .6  # where it belongs: a high row pushes it up, and folded it comes back here
        self.y_.to = clamp(self.stood, y0 + 8, max(y0 + 8, y1 - 8 - self.high))

    def step(self, dt: float) -> None:
        """Every picture."""
        him, w = self.him, self.window
        if self.menu and self.menu.isVisible() and time.monotonic() - self.menu.since > .3 and cards.SHOW and him.pressing():  # a click anywhere else puts it away
            x, y = him.pointer()
            a, b, c, d = self.menu.box
            if not (a <= x < c and b <= y < d):
                self.menu.before = 0
                self.menu.shut()
        if not w or not self.on and self.p.x < .03 and not w.isVisible():
            return
        if self.on:
            if (him.home or him.absent) and not him.play:
                self.shut()
            x0, y0, x1, y1 = him.screen_()
            if y1 - y0 != self.room:
                self.fit()
            self.goal()
        self.p.to = 1.0 if self.on and him.mode != "trip" else 0.0
        self.p.k, self.p.z = look.COME if self.on else (240, 1.0)
        self.h.to = self.high
        inside = self.y_.x + self.h.x <= self.him.screen_()[3] - 7  # dragged over the edge it glides back
        cons = w.body.findChildren(Con)
        way = sum(math.copysign(con.full, con.q.to - con.q.x) for con in cons if not con.q.still)  # one row folds while another unfolds: the window changes by the difference
        for con in cons:
            con.q.least = min(2.0, cards.STEP / max(1, abs(way)))
        moved = [con.step(dt) for con in cons]
        for one in (*w.body.findChildren(Switch), w.tabs) if self.on else ():
            one.step(dt)
        if w.veil_ and w.veil_.step(dt):
            w.veil_ = None
        if any(moved):
            whole = 0.0  # rounded together, not each on its own: else the window steps back while one row folds and another unfolds
            for con in w.pane.findChildren(Con):
                part = con.full * clamp(con.q.x, 0, 1)
                con.clip.setFixedHeight(round(whole + part) - round(whole))
                whole += part
                con.layout().invalidate()  # else its height is the one of the picture before
                con.layout().activate()
            self.fit(False)
            self.h.jump(2.0 * math.ceil((15 + 35 + 44 + 19 + w.scroll.height()) / 2))  # always up: round() takes 225.5 and 226.5 both to 226, and that is a pause and a hop
            self.goal()
        alike = self.on and not self.h.still  # another height and another place at once: both in the same way, or its edge trembles
        (self.y_.k, self.y_.z), self.y_.least = look.OPEN if alike else (look.SLIDE[0], 1.0), cards.STEP if alike else 0
        for one in (self.p, self.x_, self.y_, self.h):
            one.step(dt)
        if self.on and inside:  # it grows and moves up at its own speed each: never below the edge on the way
            _, y0, _, y1 = self.him.screen_()
            if self.y_.x > (low := max(y0 + 8, y1 - 8 - self.h.x)) and self.y_.to <= low:
                self.y_.x, self.y_.v = low, min(0.0, self.y_.v)
        q, (fx, fy) = self.p.x, self.talk.mouth()
        still = self.on and self.p.still and q == 1
        if still and w.pic:
            w.pic = None
            w.body.show()
            w.update()
            if self.late:
                self.late = False
                self.fill()
        elif not still and not w.pic:
            w.pic = w.picture()
            w.body.hide()
            w.update()
        w.rim(GOLD if w.isActiveWindow() and w.tabs.keyed else RIM)
        was = w.isVisible()
        h = 2.0 * round(max(60, self.h.x) / 2)
        top = self.y_.x if abs(self.y_.v) < abs(self.y_.v + self.h.v) else self.y_.x + self.h.x - h  # the edge that hardly moves stays exact
        w.stand(mix(fx, self.x_.x + WIDE / 2, q), mix(fy, top + h / 2, q), WIDE, h, max(.05, q), 0 if q < .03 else q * 5)
        if w.isVisible() and not was:
            w.raise_()
            w.activateWindow()

    # --- what stands in it --------------------------------------------------------------------------------------------------
    def fill(self, fresh: bool = False) -> None:
        """Everything in this part, as it is now."""
        w = self.window
        had, focus = 0 if fresh or not w.pane else w.scroll.verticalScrollBar().value(), w.focusWidget()
        name = focus.accessibleName() if focus and w.pane and w.pane.isAncestorOf(focus) else ""
        was = w.picture() if w.pane and w.isVisible() and not w.pic else None
        pane = QWidget()
        rows = QVBoxLayout(pane)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        for one in (self.connections, self.memory, self.kettle)[self.tab]():
            rows.addWidget(one)
        pane.setFixedWidth(WIDE - 2 * SIDE)
        w.scroll.takeWidget()
        old, w.pane = w.pane, pane
        w.scroll.setWidget(pane)
        if old:
            old.deleteLater()
        self.fit()
        w.scroll.verticalScrollBar().setValue(had)
        if name:
            if same := next((b for b in pane.findChildren(QWidget) if b.accessibleName() == name and b.focusPolicy() != Qt.FocusPolicy.NoFocus), None):
                same.setFocus(focus.property("key") == "1" and KEY[0] or Qt.FocusReason.OtherFocusReason)
        if was:  # one page goes over into the other
            if w.veil_:
                w.veil_.stop()
            w.veil_ = cards.Veil(w.body, was, w.scroll.y())
        if w.pic:
            w.pic = w.picture()
            w.update()

    def fit(self, all_: bool = True) -> None:
        """As high as what is in it, and never higher than the screen."""
        w, (_, y0, _, y1) = self.window, self.him.screen_()
        self.room = y1 - y0
        pane = w.pane
        if all_:
            for one in pane.findChildren(QWidget):
                one.ensurePolished()
            for con in pane.findChildren(Con):
                con.lay()
        pane.layout().invalidate()
        pane.layout().activate()
        now = pane.layout().sizeHint().height()
        pane.resize(WIDE - 2 * SIDE, now)
        end = now + sum(round(c.full * c.q.to) - c.clip.height() for c in pane.findChildren(Con))  # how high it is going to be
        most = self.room - 16 - (15 + 35 + 44 + 19)
        most = max(120, most)
        cons = pane.findChildren(Con)
        shut = now - sum(c.clip.height() for c in cons)
        # a row higher than the screen: the window takes its whole time for the part you see, else it is there at once and waits before it folds
        shown = min(shut, most) + sum(clamp(c.q.x, 0, 1) * (min(shut + c.full, most) - min(shut, most)) for c in cons)
        w.scroll.setFixedHeight(round(min(max(now, end), most) if all_ else min(shown, now, most)))
        high = 15 + 35 + 44 + 19 + min(end, most)
        self.high = 2.0 * math.ceil(high / 2)
        w.body.setGeometry(0, 0, WIDE, 15 + 35 + 44 + 19 + w.scroll.height())

    def unfold(self, key: str) -> None:
        self.open_ = "" if self.open_ == key else key
        for con in self.window.pane.findChildren(Con):
            con.q.to = float(con.key == self.open_)
            con.head.tell()
        self.fit(False)

    def later(self, work, then) -> None:
        """work() in a thread, then(what it gave, or the Trouble) back here."""
        def run():
            try:
                got = work()
            except Trouble as e:
                got = e
            except Exception:
                traceback.print_exc()
                got = Trouble("That went wrong", "Try it once more.")
            finally:
                windows.let_go()
            self.came.emit(lambda: then(got))
        threading.Thread(target=run, daemon=True, name="Kettle settings").start()

    def again(self, tab: int) -> None:
        """Something in that part is different: shown at once if you are looking at it."""
        if self.on and self.tab == tab:
            self.late = bool(self.window.pic)  # not while it still grows
            self.late or self.fill()

    late = False

    # --- connections ------------------------------------------------------------------------------------------------------------
    def switch(self, like: str, name: str, small: str, do=None, default: bool = True) -> QWidget:
        def set_(yes):
            self.skills.like(like, yes)
            self.skills.obey()
            if do:
                do()
        on = self.skills.likes.get(like, True) is not False if default else self.skills.likes.get(like) is True
        return beside(Two(name, small, 350), Switch(name, on, set_))

    def clipboard_state(self) -> tuple:
        return ("", "Watching") if self.skills.likes.get("clipboard") is True else ("off", "Off")

    def claude_state(self) -> tuple:
        if self.skills.likes.get("claude", True) is False:
            return "off", "Off"
        if self.checked:
            return "need", self.checked
        if claude.limit.until > time.time():
            return "need", f"Used up until {time.strftime('%H:%M', time.localtime(claude.limit.until))}"
        return ("", "Working") if claude.find_claude() else ("need", "Not installed")

    @staticmethod
    def used_today() -> str:
        """From the notes that are kept of every question: only how many, how long and how much."""
        import re
        try:
            lines = [one for one in (claude.LOCAL / "asked.txt").read_text(encoding="utf-8", errors="replace").splitlines() if one.startswith(time.strftime("%Y-%m-%d"))]
        except OSError:
            lines = []
        used = sum(int(a) + int(b) for a, b in re.findall(r", (\d+) tokens in, (\d+) out", "\n".join(lines)))
        if not lines:
            return "Today: nothing asked yet."
        return f"Today: {len(lines)} question{'s' * (len(lines) != 1)}, about {round(used, -3):,} tokens." if used >= 1000 else f"Today: {len(lines)} question{'s' * (len(lines) != 1)}."

    def check_claude(self) -> None:
        """Is the program there and are you signed in? Nothing is asked of Claude, so it costs nothing."""
        self.busy.add("claude")
        self.again(0)
        self.talk.act("think", 1)

        def work():
            program = claude.find_claude()
            if not program:
                return "Not installed"
            try:
                got = json.loads(subprocess.run([str(program), "auth", "status", "--json"], capture_output=True, timeout=25, env=claude.clean_environment(), creationflags=subprocess.CREATE_NO_WINDOW).stdout)
            except (OSError, ValueError, subprocess.SubprocessError):
                return "No answer"
            return "" if got.get("loggedIn") and got.get("authMethod") == "claude.ai" else "Not your own plan" if got.get("loggedIn") else "Not signed in"

        def then(got):
            self.busy.discard("claude")
            self.checked = "No answer" if isinstance(got, Trouble) else got
            self.said_ok = not self.checked
            self.again(0)
            self.talk.act("fail" if self.checked else "done", 1)
            if not self.checked:
                self.talk.later.append((self.talk.now + 2.5, lambda: (setattr(self, "said_ok", False), self.again(0))))
        self.later(work, then)

    said_ok = False

    def listen_for(self) -> None:
        """Which microphone Windows gives him, and whether it lets him."""
        def then(got):
            self.mic = ("", "need", "None found") if isinstance(got, Trouble) else got
            self.again(0)
        self.later(media.microphone, then)

    def connections(self) -> list:
        kept, c = self.skills.connected, self.claude_state()
        need = {"Not signed in": "Type claude in a terminal and sign in once.", "Not installed": "Install Claude Code from claude.com/claude-code and sign in once.", "Not your own plan": "Claude Code is set to a paid key. I only use your own plan, so I ask nothing now."}.get(c[1], "")
        check = Button("Checking" if "claude" in self.busy else "It works" if self.said_ok else "Check now", self.check_claude)
        check.setEnabled("claude" not in self.busy)
        out = [Con(self, "claude", "Claude", "Your own Claude plan", c, [Text(" ".join(filter(None, (need, self.used_today(), "Passwords and card numbers are taken out of the words before they are sent."))), over=2, under=6), self.switch("claude", "Ask Claude", "Off: he only does what he can do by himself", lambda: self.states()), buttons(check)])]
        out.append(Con(self, "front", "The window in front", "What you are looking at", ("", "Working"), [Text("He reads it when you ask about it. Never private windows, never password programs.", over=2, under=6), self.switch("picture", "Send Claude a picture", "Of what you see, with a question about it")]))
        name, kind, word = self.mic or ("", "off", "Looking")
        out.append(Con(self, "mic", "Microphone", name or "The one Windows uses", (kind, word), [Text("On only while he listens. Your voice is turned into words on this PC and never sent." if word != "Blocked" else "Windows keeps it from him. Allow it in Settings, Privacy and security, Microphone.", over=2, under=6)]))
        out.append(Con(self, "clipboard", "Clipboard", "Errors, foreign text, tables, shady links", self.clipboard_state(), [Text("Stays on this PC unless you choose an action. Never changes your clipboard, and skips private windows, password programs and hidden formats.", over=2, under=6), self.switch("clipboard", "Notice what I copy", "Quietly offers help; off by default", lambda: self.states(), default=False)], True))
        out.append(self.head("Pages and files he keeps up with"))
        for one in kept.all:
            busy, bad, key = one["id"] in self.busy, self.trouble.get(one["id"]), f"c{one['id']}"
            state = ("need", "Reading") if busy else ("need", bad.title) if bad else ("", f"Read {keep.ago(one['when'])}")
            words = f"{bad.title}. {bad.text}" if bad else "He reads the newest version when you ask something about it." if one["kind"] == "file" else "He reads it again when you ask something about it while it is open. Else he goes by what he read last."
            out.append(Con(self, key, one["name"], one["where"], state, [Text(words, over=2, under=6), buttons(Button("Read again", lambda n=one["id"]: self.read_again(n), tell=f"Read again: {one['name']}"), Button("Disconnect", lambda n=one["id"]: self.cut(n), tell=f"Disconnect: {one['name']}"))], one is kept.all[-1]))
        if not self.adding:
            return [*out, buttons(Button("Add a page or file", self.add))]
        out.append(Text("Open it the way you always do, then choose it here.", over=9, under=6))
        if self.found is None:
            out.append(Text("Looking at what is open", under=6))
        elif not self.found:
            out.append(Text("I see no other page or file that is open now.", under=6))
        for one in self.found or ():
            busy = one["name"] in self.busy
            row = Kept(one["name"], self.trouble[one["name"]].title if one["name"] in self.trouble else one["where"], "Reading" if busy else "Connect", lambda one=one: self.connect(one), f"Connect: {one['name']}", "pill", one is not self.found[-1])
            row.setEnabled(not busy)
            out.append(row)
        return [*out, buttons(Button("Cancel", self.no_more), *([Button("Look again", self.add)] if self.found is not None else []))]

    def states(self) -> None:
        """How Claude and clipboard watching are now, without a new beginning for what you just pressed."""
        for key, fn in (("claude", self.claude_state), ("clipboard", self.clipboard_state)):
            con = next((c for c in self.window.pane.findChildren(Con) if c.key == key), None)
            if con:
                con.state = fn()
                con.head.tell()
                con.head.update()

    @staticmethod
    def head(text: str) -> Text:
        return Text(text, SMALL, BOLD, over=14, under=3)

    def add(self) -> None:
        self.adding, self.found = True, None
        self.again(0)

        def then(got):
            self.found = [] if isinstance(got, Trouble) else got
            self.again(0)
        self.later(self.skills.connected.open_now, then)

    def no_more(self) -> None:
        self.adding = False
        self.again(0)

    def connect(self, one: dict) -> None:
        self.busy.add(one["name"])
        self.trouble.pop(one["name"], None)
        self.again(0)
        self.talk.act("read", 1.2)

        def then(got):
            self.busy.discard(one["name"])
            if isinstance(got, Trouble):
                self.trouble[one["name"]] = got
            else:
                self.adding = False
            self.talk.act("fail" if isinstance(got, Trouble) else "done", 1)
            self.again(0)
        self.later(lambda: self.skills.connected.connect(one), then)

    def read_again(self, number: int) -> None:
        self.busy.add(number)
        self.trouble.pop(number, None)
        self.again(0)
        self.talk.act("read", 1.2)

        def then(got):
            self.busy.discard(number)
            if isinstance(got, Trouble):
                self.trouble[number] = got
            self.talk.act("fail" if isinstance(got, Trouble) else "done", 1)
            self.again(0)
        self.later(lambda: self.skills.connected.again(number), then)

    def cut(self, number: int) -> None:
        self.skills.connected.cut(number)
        self.open_ = ""
        self.again(0)

    # --- memory --------------------------------------------------------------------------------------------------------------------
    def drop(self, name: str, do) -> None:
        """do() forgets it, and gives what brings it back."""
        try:
            self.gone = name, do()
        except ValueError as e:
            self.gone = str(e), None
        self.again(1)

    def bring_back(self) -> None:
        self.gone[1]()
        self.gone = None
        self.again(1)

    def profile_state(self) -> tuple[str, tuple]:
        filled = self.skills.profile.filled()
        if not filled:
            return "Name, contact and preferences", ("off", "Empty")
        n = len(filled)
        return f"{n} detail{'s' if n != 1 else ''} saved on this PC", ("", "Saved")

    def save_profile(self, key: str, field: QLineEdit) -> None:
        had_err, was_empty = bool(self.profile_err), not self.skills.profile.filled()
        try:
            self.skills.profile.set(key, field.text())
            self.profile_err = ""
        except ValueError as e:
            self.profile_err = str(e)
            field.setText(self.skills.profile.get(key))
        if self.on and self.tab == 1:
            if self.profile_err or had_err or (not self.skills.profile.filled()) != was_empty:
                self.again(1)
            elif con := next((c for c in self.window.pane.findChildren(Con) if c.key == "profile"), None):
                con.small, con.state = self.profile_state()
                con.head.tell()
                con.head.update()

    def memory(self) -> list:
        facts, talks, names, prof = self.skills.facts, self.skills.subjects, self.talk.memory, self.skills.profile

        def fact(one):
            old = facts.forget(one["id"])
            return lambda: facts.put_back(old)

        def name(n):
            old = names.forget(n)
            return lambda: names.put_back(n, old)

        def talk(one):
            was = talks.forget(one)
            return lambda: talks.put_back(was)

        def clear_profile():
            old = prof.clear_all()
            return lambda: prof.put_back(old)

        prof_rows = [Text("Kept on this PC, and forms are filled in here. When you ask about one of these, only that one goes to Claude with your question. Passwords and card numbers are refused.", over=2, under=6)]
        if self.profile_err:
            prof_rows.append(Text(self.profile_err, SMALL, PLAIN, WARN, over=0, under=6))
        for key, label, hint in profile.FIELDS:
            edit = QLineEdit(prof.get(key))
            edit.setObjectName("prof")
            edit.setPlaceholderText(hint)
            edit.setAccessibleName(f"Profile: {label}")
            edit.setFixedWidth(285)
            edit.editingFinished.connect(lambda k=key, e=edit: self.save_profile(k, e))
            prof_rows.append(beside(Two(label, room=115), edit, 3, 3))
        if prof.filled():
            prof_rows.append(buttons(Button("Clear profile", lambda: self.drop("your profile", clear_profile))))
        small_p, state_p = self.profile_state()
        out = [Con(self, "profile", "Your profile", small_p, state_p, prof_rows, True)]

        told = [(one["text"], "", lambda one=one: self.drop(one["text"], lambda: fact(one))) for one in facts.all] + [(f"“{n}”", it["name"], lambda n=n: self.drop(n, lambda: name(n))) for n, it in sorted(names.names.items())]
        out += [self.head("What you told him"), *(Kept(text, small, "Forget", do, f"Forget: {text}", line=i < len(told) - 1) for i, (text, small, do) in enumerate(told))]
        if not told:
            out.append(Text("Nothing yet. Say “remember that …” and it stands here.", over=2, under=6))
        out.append(self.head("What you talked about, the last week"))
        for i, one in enumerate(talks.all):
            on = one.on["name"] if one.on and one.on["name"] != one.name else ""
            out.append(Kept(one.name, ", ".join(filter(None, (self.day(one.last), on))), "Forget", lambda one=one: self.drop(one.name, lambda: talk(one)), f"Forget: {one.name}", line=i < len(talks.all) - 1))
        if not talks.all:
            out.append(Text("Nothing yet.", over=2, under=6))
        if self.gone:
            words, back = self.gone
            words = words if len(words) < 60 else words[:58].rstrip() + "…"
            out.append(beside(Two(f"Forgot “{words}”", room=330), Button("Undo", self.bring_back)) if back else Text(words, over=6, under=6))
        out += [self.head("Your files"), self.switch("landing", "Offer a folder for new downloads", "Learned from where you put them. Off also forgets it.", lambda: self.skills.likes.get("landing", True) is False and self.skills.landed.forget())]
        has = self.skills.library.told() if self.skills.likes.get("library", True) is not False else {"files": 0, "size": 0, "scans": 0}
        small = f"{has['files']:,} file{'s' * (has['files'] != 1)}, {max(1, round(has['size'] / 1e6))} MB on this PC. Never private or password files. Off empties it." if has["files"] else "He reads them while you are away. Only on this PC, never private or password files. Off empties it."
        out += [self.switch("library", "Know what is in my files", small, lambda: self.skills.likes.get("library", True) is False and self.later(self.empty_library, lambda _: self.again(1)))]
        out += [self.head("What you worked on"), self.switch("past", "Remember which windows I used", "For a week, titles only. For “where was I?” and “where did my day go?”"), self.switch("back", "Offer my windows again after a restart", "Once, with a list first. Never private windows."), Text("All of this stays on this PC. He never keeps passwords.", over=2, under=6)]
        return out

    @staticmethod
    def day(when: float) -> str:
        """Today, Yesterday or the name of the day."""
        then, now = time.localtime(when), time.localtime()
        days = round((time.mktime((*now[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*then[:3], 12, 0, 0, 0, 0, -1))) / 86400)
        return "Today" if days < 1 else "Yesterday" if days == 1 else time.strftime("%A", then)

    def empty_library(self) -> None:
        self.skills.library.empty()
        self.skills.library.shut()

    # --- Kettle himself ----------------------------------------------------------------------------------------------------------------
    def kettle(self) -> list:
        him, likes = self.him, self.skills.likes
        pick = QFrame()
        pick.setObjectName("pick")
        row, group = QHBoxLayout(pick), QButtonGroup(pick)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        for name, size in SIZES:
            b = Button(name, lambda size=size: him.choose(size), "size", f"Size: {name}")
            b.setCheckable(True)
            b.setChecked(size == him.size_)
            group.addButton(b)
            row.addWidget(b)
        choose, mine = Choice(), likes.get("language", "")
        choose.addItems([*([] if mine else ["Ask me"]), *dict.fromkeys([*LANGUAGES, *([mine] if mine else [])])])
        choose.setCurrentText(mine or "Ask me")
        choose.setAccessibleName("Translate into")
        choose.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        choose.textActivated.connect(lambda name: name != "Ask me" and self.skills.like("language", name))
        first = beside(Two("Size", room=60), pick, 14)
        type_right = QWidget()
        type_row = QHBoxLayout(type_right)
        type_row.setContentsMargins(0, 0, 0, 0)
        type_row.setSpacing(10)
        type_row.addWidget(Key("Win + Alt + T"), 0, Qt.AlignmentFlag.AlignVCenter)
        type_row.addWidget(Switch("Type to him", likes.get("type_key", True) is not False, lambda yes: (self.skills.like("type_key", yes), self.skills.obey())), 0, Qt.AlignmentFlag.AlignVCenter)
        return [first, beside(Two("Translate into", "When you don’t name a language"), choose), self.head("Keys"),
                beside(Two("Talk to him"), Key("Copilot key")),
                beside(Two("Type to him", "Open the typing box without the mic", 250), type_right),
                beside(Two("Call or hide him"), Key("Win + Alt + S")),
                self.head("Show me"), buttons(*(Button(name, lambda mood=mood: him.act(mood, 2)) for name, mood in MOODS))]
