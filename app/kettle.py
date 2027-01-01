"""Kettle on your desktop: the first working window.

    kettle.py              he goes with the window you use: on its top edge, or floating inside it when there is no room above.
                           Put him down anywhere: on a button, a tab, a file, an edge, or in the air. Throw him and he falls.
                           Click him, right-click for his menu. Win+Alt+S sends him home and calls him back.
    kettle.py --measure    what he costs, in a window parked outside the screen, then closes

He reads no text and sends nothing. He asks Windows where the window in front is and whether it still answers, where the pointer
is, when you last touched the PC (never which key), the outlines and kinds of the things around him (things.py), how busy the PC
is, and how loud it is playing, to dance to music (senses.py; never the sound itself). How he behaves is in life.py.
His size and his favourite floating place are kept in local/settings.json.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import math
import os
import random
import sys
import threading
import time
import traceback
from array import array
from ctypes import wintypes
from pathlib import Path

MINE = "OPENBLAS_NUM_THREADS" not in os.environ
if MINE:  # numpy keeps 30 MB ready for each core, for sums with large tables that he never does: 670 MB of your memory promised for nothing
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy  # noqa: E402, F401
if MINE:  # programs that he opens for you don't get this
    del os.environ["OPENBLAS_NUM_THREADS"]

from PyQt6.QtCore import QAbstractNativeEventFilter, QEvent, QPointF, QRect, QRectF, QSize, Qt, QThread, QTimer, QWinEventNotifier, pyqtSignal
from PyQt6.QtGui import QBackingStore, QColor, QFont, QGuiApplication, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient, QRegion, QSurface, QTransform, QWindow
from PyQt6.QtQml import QJSEngine
from PyQt6.QtWidgets import QApplication

import atwork
import bag
import claude
import later
import life
import steam
import store
import talk
import windows
from things import Finder

ROOT = Path(__file__).resolve().parent.parent
PREVIEW, LOCAL = ROOT / "preview", ROOT / "local"
WIDE, FOOT, SPAN, REACH = 1.5, .13, 3.3, .42
PASSING = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "#32768", "ForegroundStaging", "XamlExplorerHostIslandWindow", "MultitaskingViewFrame", "TaskListThumbnailWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland", "Windows.UI.Core.CoreWindow", "tooltips_class32"}  # taskbar, menus, Alt+Tab, Start: he does not run after those
SNIPS = {"snippingtool", "screenclippinghost", "sharex", "greenshot", "lightshot", "flameshot", "picpick", "snagit32", "snagiteditor"}  # they lay a sheet over the whole screen while you choose what goes in the picture
FAVOURITE = 1.0, .72  # where he floats in a window until you put him somewhere yourself
NAP_AFTER = 180  # seconds without mouse or keyboard
user32, dwm, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi"), ctypes.WinDLL("kernel32")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetShellWindow.restype = user32.WindowFromPoint.restype = user32.GetAncestor.restype = user32.FindWindowW.restype = wintypes.HWND
user32.WindowFromPoint.argtypes, user32.GetAncestor.argtypes = [wintypes.POINT], [wintypes.HWND, wintypes.UINT]
lock = ctypes.WinDLL("user32", use_last_error=True)
lock.OpenInputDesktop.argtypes, lock.OpenInputDesktop.restype, lock.CloseDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE, [wintypes.HANDLE]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]


def clamp(v, a, b):
    return min(b, max(a, v))


class Figure:
    """The preview's springs, acting and drawing, run in Qt's own small JavaScript engine."""

    def __init__(self, app, kind: str, look: str) -> None:
        os.environ["QV4_GC_TIMELIMIT"] = "0"  # Qt 6.12 clears up its memory in slices, and loses what a play (a generator) still holds: he then stops dead. All at once it doesn't
        self.js = QJSEngine(app)
        self.js.installExtensions(QJSEngine.Extension.ConsoleExtension)
        files = ROOT / "app" / "stage.js", PREVIEW / "three" / "atlas.js", PREVIEW / "crew.js", PREVIEW / "three.js", PREVIEW / "three-acts.js", PREVIEW / "life-acts.js", PREVIEW / "hands.js", PREVIEW / "tips.js", PREVIEW / "moves-acts.js", PREVIEW / "moves-holo.js", PREVIEW / "light-cards.js", PREVIEW / "light-scenes.js", ROOT / "app" / "work.js", PREVIEW / "bag-portal.js", PREVIEW / "bag-things.js"
        # one script, because this engine keeps each file's own names to itself
        self.check(self.js.evaluate("\n".join(f.read_text(encoding="utf-8") for f in files) + "\nthis.Trio = Trio; this.Sheet = Sheet; this.POOL = POOL; this.BAG = BAG; this.HANDS = HANDS; this.TIPS = TIPS; this.WORK = WORK;", "all"))
        self.check(self.js.evaluate(f"""Trio.look['{kind}'] = '{look}'; var a = new Trio.Actor('{kind}', {{}}), g = new Sheet(), easel = new Trio.Painter({{ getContext: () => g }});
            a.heat = .4; a.force = .3; a.knocks = 2; a.beat = 0; a.beats = 0; var hover = 0; function step(dt, vx, vy, air, lx, ly, prog, voice, up) {{ hover += ((up || 0) - hover) * (1 - Math.exp(-dt * 5)); const w = Math.sin(a.t * 1.7), o = Math.sin(a.t * 1.7 - 1.1); a.extra = hover < .01 ? {{}} : {{ y: hover * (8 + 6 * w), LFY: hover * (-4 + 1.5 * o), RFY: hover * (-4 + 1.5 * w), LFA: hover * (.2 + .1 * o), RFA: hover * (.2 + .1 * w), rot: hover * .02 * o }}; // in the air he bobs and his feet hang
                a.vx = vx; a.vy = vy; a.air = air; a.prog = prog; a.voice = voice; a.look = lx > 5 ? null : [lx, ly, 1]; a.beat *= Math.exp(-dt * 9); work.step(dt); a.step(dt); work.along(); HANDS.follow(a, dt); return work.mood() + (work.busy() ? '!' : '') + (work.any ? '*' : ''); }}
            TIPS.wear(); function draw(height, k) {{ used = 0; TIPS.sheet(height * k / 220); easel.k = k; work.draw(g, height * k, () => easel.draw(a, height, [0, 0])); return OUT.buffer.slice(0, used * 4); }}
            var trip = null, pose = '', work = new WORK(a);
            function journey(h, go, come) {{ trip = new POOL.Trip(h, go > 0, come > 0); }}
            function onward(dt) {{ trip.step(dt); if (trip.fresh) a.sw = {{}}; pose = trip.pose; return [trip.t, trip.at, trip.on ? 1 : 0, trip.deep, trip.seen ? 1 : 0, trip.over ? 1 : 0, trip.way(), trip.warm(), trip.fresh ? 1 : 0].join(); }}
            function pool(i, x, y, room) {{ used = 0; g.setTransform(1, 0, 0, 1, x, y); trip.pools[i].draw(g, room); return OUT.buffer.slice(0, used * 4); }}
            function water(x, y) {{ used = 0; g.setTransform(1, 0, 0, 1, x, y); trip.water(g); return OUT.buffer.slice(0, used * 4); }}
            function sheet(kind, word) {{ used = 0; g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; BAG.paint(g, kind, word); return OUT.buffer.slice(0, used * 4); }}"""))
        look_up = self.js.globalObject().property
        self.next, self.draw, self.colours, self.pictures, self.texts = look_up("step"), look_up("draw"), look_up("colours"), look_up("pictures"), look_up("texts")
        self.tints, self.images, self.mood, self.busy, self.wide = [], {}, "idle", False, False
        self.kept = {}  # his screens of light, see work.js
        self.read = []  # pictures that were read in the background since the last picture of him
        self.times = json.loads(self.js.evaluate("JSON.stringify(POOL.TIME)").toString())

    @staticmethod
    def check(got):
        if got.isError():
            raise RuntimeError(f"{got.property('fileName').toString()}:{got.property('lineNumber').toInt()} {got.toString()}")
        return got

    def feel(self, mood: str, seconds: float = 0, then: str = "idle") -> None:
        self.check(self.js.evaluate(f"work.feel('{mood}', {seconds}, '{then}')"))
        self.mood = mood

    def step(self, *numbers: float) -> None:
        if self.read:
            got, self.read[:] = self.read[:], []
            self.told(got)
        mood = self.check(self.next.call([self.js.toScriptValue(float(n)) for n in numbers])).toString()
        self.mood, self.busy, self.wide = mood.rstrip("!*"), "!" in mood, "*" in mood  # busy: he is at work, see atwork.py. wide: his light reaches beyond his own place

    def order(self, i: int) -> tuple:
        p = self.pictures.property(i)
        return i, str(PREVIEW / p.property("src").toString()), p.property("w").toInt(), p.property("h").toInt()

    def fetch(self, i: int, name: str, w: int, h: int) -> None:
        read = QImageReader(name)
        read.setScaledSize(QSize(w, h))
        got = read.read()
        if got.isNull():
            raise RuntimeError(f"{name}: {read.errorString()}")
        self.images[i] = got.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

    def image(self, i: int) -> QImage:
        if i not in self.images:
            self.fetch(*self.order(i))
        return self.images[i]

    def soon(self, height: float, k: float) -> None:
        """He will be this large in a moment: read those pictures in the background, so he doesn't stutter when he is."""
        self.check(self.draw.call([self.js.toScriptValue(float(height)), self.js.toScriptValue(float(k))]))
        orders = sorted((self.order(i) for i in range(self.pictures.property("length").toInt()) if i not in self.images), key=lambda o: o[1].endswith("tips.webp"))  # the large one with his fingertips last: he can do without for a moment
        if orders:
            waits = [i for i in range(self.pictures.property("length").toInt()) if i not in self.images]
            self.told([(i, False) for i in waits])
            threading.Thread(target=lambda: ([self.fetch(*o) for o in orders], self.read.extend((i, True) for i in waits)), daemon=True).start()

    def told(self, which: list) -> None:
        """Whether a picture has been read. His fingertips wait for theirs, the others are read at once when they are needed (see tips.js)."""
        for i, yes in which:
            self.pictures.property(i).setProperty("ready", self.js.toScriptValue(yes))

    def tint(self, i: int) -> QColor:
        while len(self.tints) <= i:
            self.tints.append(QColor(self.colours.property(len(self.tints)).toString()))
        return self.tints[i]

    def paint(self, p: QPainter, height: float, k: float, ratio: float = 1) -> None:
        """k: dots on screen for one unit of height. ratio: what the painter already scales by itself."""
        self.trace(p, self.ask("draw", height, k), ratio)

    def ask(self, name: str, *values):
        """One of the functions above, called with numbers or words."""
        return self.check(self.js.globalObject().property(name).call([self.js.toScriptValue(v if isinstance(v, str) else float(v)) for v in values]))

    def trace(self, p: QPainter, drawing, ratio: float = 1) -> None:
        """Paint what the preview's own files wrote down, from where the painter is now."""
        n, base = array("f", bytes(drawing.toVariant())), p.transform()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        i, end, path, outer = 0, len(n), QPainterPath(), None
        while i < end:
            op = int(n[i])
            if op == 1:
                p.setTransform(QTransform(*(v / ratio for v in n[i + 1:i + 7])) * base)
                i += 7
            elif op == 2:
                p.setOpacity(n[i + 1])
                p.drawImage(QRectF(*n[i + 7:i + 11]), self.image(int(n[i + 2])), QRectF(*n[i + 3:i + 7]))
                i += 11
            elif op == 3:
                p.setOpacity(n[i + 1])
                p.fillPath(path, self.tint(int(n[i + 2])))
                i += 3
            elif op == 4:
                p.setOpacity(n[i + 1])
                p.strokePath(path, QPen(self.tint(int(n[i + 2])), n[i + 3], Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap if n[i + 4] else Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                i += 5
            elif op == 5:
                p.setClipPath(path, Qt.ClipOperation.IntersectClip)
                i += 1
            elif op == 8:
                x, y, w, h = n[i + 3:i + 7]
                shade, stops = QRadialGradient(x, y, max(w, .01)) if n[i + 2] else QLinearGradient(x, y, w, h), int(n[i + 7])
                for j in range(i + 8, i + 8 + stops, 2):
                    shade.setColorAt(clamp(n[j], 0, 1), self.tint(int(n[j + 1])))
                p.setOpacity(n[i + 1])
                p.fillPath(path, shade)
                i += 8 + stops
            elif op == 9:
                font = QFont("Georgia" if n[i + 4] else "Segoe UI", weight=QFont.Weight.Bold)
                font.setPixelSize(max(1, round(n[i + 3] * 8)))  # letters are placed in whole dots, so large and then smaller
                p.save()
                p.setOpacity(n[i + 1])
                p.translate(n[i + 5], n[i + 6])
                p.scale(.125, .125)
                p.setFont(font)
                p.setPen(self.tint(int(n[i + 2])))
                p.drawText(0, 0, self.texts.property(int(n[i + 7])).toString())
                p.restore()
                i += 8
            elif op == 6:
                p.save()
                i += 1
            elif op == 7:
                p.restore()
                i += 1
            elif op == 10:
                path = QPainterPath()
                path.setFillRule(Qt.FillRule.WindingFill)
                i += 1
            elif op == 11:
                path.moveTo(n[i + 1], n[i + 2])
                i += 3
            elif op == 12:
                (path.lineTo if path.elementCount() else path.moveTo)(n[i + 1], n[i + 2])  # as a page does it
                i += 3
            elif op == 13:
                path.quadTo(*n[i + 1:i + 5])
                i += 5
            elif op == 14:
                self.oval(path, *n[i + 1:i + 8])
                i += 8
            elif op == 15:
                path.addRect(QRectF(*n[i + 1:i + 5]))
                i += 5
            elif op == 17:
                path.addRoundedRect(QRectF(*n[i + 1:i + 5]), n[i + 5], n[i + 5])
                i += 6
            elif op == 20:  # one of the two sheets with his screens, as it was in the picture before
                self.lay(p, int(n[i + 1]))
                i += 2
            elif op == 23:  # that sheet on its way into his pot
                self.lay(p, int(n[i + 1]), n[i + 2], n[i + 3], base.map(QPointF(n[i + 4] / ratio, n[i + 5] / ratio)))
                i += 6
            elif op == 21:
                on, outer = p.device(), p
                size = QSize(round(on.width() * on.devicePixelRatio()), round(on.height() * on.devicePixelRatio())) if not isinstance(on, QImage) else on.size()
                kept = self.kept.get(int(n[i + 1]))
                if kept is None or kept.size() != size:
                    kept = self.kept[int(n[i + 1])] = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
                kept.setDevicePixelRatio(on.devicePixelRatio())
                kept.fill(0)
                p = QPainter(kept)
                p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
                p.setTransform(base)
                i += 2
            elif op == 22:
                p.end()
                p = outer
                self.lay(p, int(n[i + 1]))
                i += 2
            elif op == 18:
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen if n[i + 1] else QPainter.CompositionMode.CompositionMode_SourceOver)
                i += 2
            elif op == 19:
                path.cubicTo(*n[i + 1:i + 7])
                i += 7
            elif op == 16:
                path.closeSubpath()
                i += 1
            else:
                raise RuntimeError(f"unknown drawing step {op}")

    def lay(self, p: QPainter, which: int, see: float = 1, size: float = 1, to: QPointF = QPointF()) -> None:
        p.save()
        p.resetTransform()
        p.setOpacity(clamp(see, 0, 1))
        if size != 1:
            p.translate(to)
            p.scale(size, size)
            p.translate(-to)
        p.drawImage(0, 0, self.kept[which])
        p.restore()

    @staticmethod
    def oval(path: QPainterPath, x, y, w, h, turn, a, b) -> None:
        box, sweep = QRectF(-w, -h, 2 * w, 2 * h), clamp(b - a, -2 * math.pi, 2 * math.pi)
        part = QPainterPath()
        part.arcMoveTo(box, -math.degrees(a))
        part.arcTo(box, -math.degrees(a), -math.degrees(sweep))
        part = QTransform().translate(x, y).rotateRadians(turn).map(part)
        if not path.elementCount() or path.elementAt(path.elementCount() - 1).isMoveTo():  # it starts a new shape
            path.addPath(part)
        else:
            path.connectPath(part)


class Pulse(QThread):
    """One tick each time the screen refreshes. A plain timer drifts against the screen and drops a picture now and then."""

    tick = pyqtSignal()

    def __init__(self, hz: float) -> None:
        super().__init__()
        self.each, self.skip, self.busy, self.alive, self.go = max(1, round(hz / 60)), 1, False, True, threading.Event()

    def run(self) -> None:
        n = 0
        while self.alive:
            self.go.wait()
            if dwm.DwmFlush():
                time.sleep(1 / 60)
            n += 1
            if n % (self.each * self.skip) == 0 and not self.busy:
                self.busy = True
                self.tick.emit()

    def end(self) -> None:
        self.alive = False
        self.go.set()
        self.wait(1000)


class Window(life.Life, QWindow):
    def __init__(self, app, kind: str, look: str, size: int, away: bool = False) -> None:
        super().__init__()
        self.setSurfaceType(QSurface.SurfaceType.RasterSurface)
        form = self.format()
        form.setAlphaBufferSize(8)
        self.setFormat(form)
        self.setFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        self.setTitle("Scout")
        self.fig, self.away, self.store = Figure(app, kind, look), away, QBackingStore(self)
        self.x_, self.y_, self.vy, self.throw, self.air, self.v, self.was = 0.0, 0.0, 0.0, 0.0, 0.0, [0.0, 0.0], None
        self.mode, self.hop, self.checked, self.grip, self.home, self.napping = "stand", None, 0.0, None, False, False
        self.key, self.next_, self.spot, self.spots, self.fresh, self.last_box, self.box_moved = None, (None, 0.0), {"how": "floor", "host": 0, "x": 1e9}, {}, False, None, 0.0
        self.liked, self.late, self.known, self.asked, self.number, self.favourite, self.lift = None, None, (0, None), 0.0, 0, list(FAVOURITE), 0.0
        self.shared, self.known_front = None, (0, None)  # the one floating place for the desktop and every window that fills the screen
        self.sure, self.rest = True, None  # is it certain what is in front; the last place he floated or stood at the bottom
        self.warmed, self.finder = 0.0, Finder()
        self.finder.found.connect(self.found)
        self.finder.moved.connect(self.moved)
        self.solid, self.prog, self.voice, self.frames, self.last, self.menu, self.gaps = None, 0.0, .5, 0, time.perf_counter(), None, []
        self.resize_to(size)
        hz = QGuiApplication.primaryScreen().refreshRate() or 60
        self.pulse = Pulse(hz)
        self.period = self.pulse.each / hz
        self.pulse.tick.connect(self.beat, Qt.ConnectionType.QueuedConnection)
        self.born()
        self.bag = bag.Bag(self, LOCAL / "bag")
        self.talk = talk.Talk(self, LOCAL)
        self.at_work = atwork.AtWork(self)

    def resize_to(self, size: int) -> None:
        self.size_, self.side = size, round(size * WIDE)
        self.reach = round(self.side * REACH / 2) * 2  # see-through room on both sides for his light: one window, so it can never lag behind him
        self.resize(self.side + 2 * self.reach, self.side)

    def start(self) -> None:
        if self.away:
            self.setPosition(-6000, -6000)
        else:
            self.settle(self.front())
            self.ears.start()
            self.talk.start()
            self.ghost = True
        self.show()
        self.place()
        self.fig.soon(self.size_, self.devicePixelRatio())
        bag.cards.warm()
        for sheet in (self.talk.skills.marks.air, self.talk.skills.marks.keys, self.bag.arch, self.bag.gulps):
            sheet.ready()
        steam.ready()
        self.pulse.start()
        self.pulse.go.set()
        if not self.away:
            self.run(self.coming(("wave", 1.8)), unseen=True)

    snip = 0, False  # the last window that was looked at for this, and whether it was one

    def snipping(self, hwnd: int) -> bool:
        """You are taking a picture of the screen: he stands still for it. The window in which you then see the picture is a window like any other."""
        if self.snip[0] != hwnd:
            self.snip = hwnd, windows.short(windows.program(hwnd)) in SNIPS
        return self.snip[1] and bool(box := self.edges(hwnd)) and self.whole(box)

    def place(self) -> None:
        """In real screen dots: whole Qt units would be steps of one and a half dots on this screen."""
        if not self.away:
            k = self.devicePixelRatio()
            user32.SetWindowPos(int(self.winId()), None, round((self.x_ - self.side / 2 - self.reach) * k), round((self.y_ + self.low * .6 * self.size_ - self.side * (1 - FOOT)) * k), 0, 0, 0x15)

    # --- where he stands ---------------------------------------------------------------------
    def front(self) -> tuple:
        """The window in use, as (handle, edges). The desktop has no edges. Menus, the taskbar, Start and his own menu don't count."""
        hwnd, new = user32.GetForegroundWindow() or 0, False
        if hwnd != self.known[0] or not hwnd:
            pid, name = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
            user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
            user32.GetClassNameW(wintypes.HWND(hwnd), name, 64)
            if name.value in ("Progman", "WorkerW"):
                self.known, self.sure = (0, None), True
                return self.known
            new = bool(hwnd) and pid.value != kernel32.GetCurrentProcessId() and name.value not in PASSING and not self.snipping(hwnd)
        box = self.edges(hwnd) if new else None
        if new and box and box[2] - box[0] >= 120 and box[3] - box[1] >= 60:  # else it is a tooltip, or on its way to the taskbar
            user32.SetWindowPos(int(self.winId()), wintypes.HWND(-1), 0, 0, 0, 0, 0x13)  # a full-screen window may have climbed over him
            self.known = hwnd, box
        elif self.known[0]:  # still the same window, or the last real one
            box = self.edges(self.known[0])
            self.known = (self.known[0], box) if box else (0, None)
        self.sure = bool(self.known[0])  # a window has just gone and Windows has not said what comes next
        return self.known

    def edges(self, hwnd) -> tuple | None:
        """Where a window is now, or None if it is closed, hidden or minimised."""
        box = wintypes.RECT()
        if not user32.IsWindowVisible(wintypes.HWND(hwnd)) or user32.IsIconic(wintypes.HWND(hwnd)) or dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(box), ctypes.sizeof(box)):
            return None
        k = self.devicePixelRatio()
        return box.left / k, box.top / k, box.right / k, box.bottom / k

    def under(self, x: float, y: float) -> tuple:
        """The window at a point, like front()."""
        k = self.devicePixelRatio()
        hwnd = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(round(x * k), round(y * k))), 2)
        return (hwnd, self.edges(hwnd)) if hwnd and hwnd != user32.GetShellWindow() else (0, None)

    def ground(self) -> float:
        """The top of the taskbar, also when it slides in and out, or the bottom of the screen."""
        box, k, low = wintypes.RECT(), self.devicePixelRatio(), float(self.area().bottom() + 1)
        bar = user32.FindWindowW("Shell_TrayWnd", None)
        if bar and user32.GetWindowRect(wintypes.HWND(bar), ctypes.byref(box)) and box.right - box.left > box.bottom - box.top and box.top / k > self.area().center().y():
            low = min(low, box.top / k)
        return low

    @staticmethod
    def area() -> QRect:
        return QGuiApplication.primaryScreen().availableGeometry()

    def roomy(self, box) -> bool:
        """Is there room to stand on top of it?"""
        a = self.area()
        return bool(box) and box[1] >= a.top() + self.size_ and box[1] < a.bottom() - 30 and min(box[2], a.right()) - max(box[0], a.left()) >= self.size_ * 1.2

    def whole(self, box) -> bool:
        """The desktop, or a window that fills the screen: these share one floating place."""
        a = self.screen_()
        return not box or box[0] <= a[0] + 2 and box[1] <= a[1] + 2 and box[2] >= a[2] - 2 and box[3] >= a[3] - 2

    def share(self, x: float, y: float) -> None:
        """You put him in the air there: that is his place in all of them."""
        if self.whole(self.known_front[1]):
            b = self.screen_()
            self.shared = {"how": "float", "host": 0, "x": (x - b[0]) / (b[2] - b[0]), "y": (y - b[1]) / (b[3] - b[1]), "hand": True}
            self.spots = {k: s for k, s in self.spots.items() if k != self.key and (k[0] or s["how"] != "floor") and (k[1] or not s.get("aside"))}

    def where(self, spot, box) -> tuple[float, float]:
        """The point under his feet. Spots are kept relative to their window, so he goes wherever it goes."""
        a, s = self.area(), self.size_
        if spot["how"] == "top" and box:
            return clamp(box[2] - spot["x"], max(box[0], a.left()) + s * .4, max(box[0] + s * .4, min(box[2], a.right()) - s * .4)), box[1]
        if spot["how"] == "thing":
            left, top = box[:2] if box else (0, 0)
            return left + spot["x"], top + spot["y"]
        if spot["how"] == "float":
            box = box or (a.left(), a.top(), a.right() + 1, a.bottom() + 1)
            x, y = box[0] + spot["x"] * (box[2] - box[0]), box[1] + spot["y"] * (box[3] - box[1])
            if spot.get("inside"):
                x, y = clamp(x, box[0] + s * .6, max(box[0] + s * .6, box[2] - s * .6)), clamp(y, box[1] + s * 1.1, max(box[1] + s * 1.1, box[3] - s * .2))
            return clamp(x, a.left() + s * .4, a.right() - s * .4), clamp(y, a.top() + s * .95, a.bottom() - 2)
        return clamp(spot["x"], a.left() + s * .5, a.right() - max(s * .5, 60)), self.ground()

    def usual(self, front) -> dict:
        """Where he goes in a window when you haven't said."""
        hwnd, box = front
        if self.shared and self.whole(box):
            return self.shared
        if not box:
            return self.rest or {"how": "floor", "host": 0, "x": self.area().right() - 230.0}
        if self.roomy(box):
            return {"how": "top", "host": hwnd, "x": self.size_ * .7 + 120}
        return {"how": "float", "host": hwnd, "x": self.favourite[0], "y": self.favourite[1], "inside": True}

    def go(self, spot) -> None:
        self.spot, self.last_box, self.in_words, self.marked, self.finder.words = spot, None, False, False, []
        self.asks, self.pending_at = {}, 0.0  # what he asked was about the place he leaves
        self.finder.watch(spot.get("number", 0))

    def arrive(self, front) -> None:
        """Take his place in the window now in use: the one he had there, else the usual one. The desktop keeps the place he had before you opened anything."""
        if self.key and (self.spot["how"] == "floor" or self.spot["how"] == "float" and tuple(self.favourite) != FAVOURITE):  # a float you never chose doesn't count
            b = self.screen_()
            self.rest = {"how": "floor", "host": 0, "x": self.x_} if self.spot["how"] == "floor" else {"how": "float", "host": 0, "x": (self.x_ - b[0]) / (b[2] - b[0]), "y": (self.y_ - b[1]) / (b[3] - b[1])}
        self.key, self.pending = (front[0], self.roomy(front[1])), None
        floats = self.mode == "stand" and self.spot["how"] == "float"
        self.number, self.asked = self.number + 1, 0.0  # a button found in the window he leaves is no longer meant
        if self.low_at or self.low:
            self.stand_up()
            self.low = 0.0
            self.behind(0)
        spot = self.spots.get(self.key)
        if not spot or spot["host"] and spot["host"] != front[0] and not self.edges(spot["host"]):
            spot = self.usual(front)
            if not front[0] and spot is not self.shared:
                self.spots.setdefault(self.key, spot)
        if floats and front[1] and spot["how"] == "float" and not spot.get("hand") and tuple(self.favourite) == FAVOURITE and front[1][0] < self.x_ < front[1][2] and front[1][1] < self.y_ < front[1][3]:  # he is in the air there already: no reason to go
            b = front[1]
            spot = {"how": "float", "host": front[0], "x": (self.x_ - b[0]) / (b[2] - b[0]), "y": (self.y_ - b[1]) / (b[3] - b[1])}
        self.go(spot)
        self.to_check = False  # stands.py looks whether he is in the way there

    def settle(self, front) -> None:
        """Be there at once: when he starts, or comes back from home."""
        self.known_front = front
        self.arrive(front)
        self.next_ = self.key, 0.0
        self.x_, self.y_ = self.where(self.spot, self.host(front))
        self.fresh = False

    def host(self, front):
        return front[1] if self.spot["host"] == front[0] else self.edges(self.spot["host"]) if self.spot["host"] else None

    def travel(self, dt: float, now: float) -> None:
        f, front = self.fig, self.front()
        self.known_front = front
        if self.mode == "stand" and not self.home and not self.ghost:
            key, box = (front[0], self.roomy(front[1])), self.host(front)
            gone = self.spot["host"] and not box  # its window is closed or minimised
            if key != self.next_[0] or key == self.key and not gone:
                self.next_ = key, now
            elif now - self.next_[1] > (.16 if self.sure else .6) and (gone or not self.talk.stays()):  # it is not just passing by
                if gone and not user32.IsWindow(wintypes.HWND(self.spot["host"])):
                    self.spots = {k: s for k, s in self.spots.items() if self.spot["host"] not in (k[0], s["host"])}
                self.arrive(front)
                self.fresh, gone, box = True, False, self.host(front)
            if gone and self.spot["how"] in ("top", "thing") and f.mood in life.RESTING | {"grip", "drum", "startle"}:
                f.feel("drop")  # the ground is gone and he has not noticed yet
            elif not gone and f.mood == "drop":
                f.feel("idle")
            if box != self.last_box:
                self.hold_on(dt, now, box, self.last_box)
                self.last_box, self.box_moved = box, now
            elif self.late and now - self.box_moved > .3:
                late, self.late = self.late, None
                self.moved(*late)
                box = self.host(front)
            x, y = (self.x_, self.y_) if gone else self.where(self.spot, box)  # wait right there until it is clear where to go: one hop, never two
            far = math.hypot(x - self.x_, y - self.y_)
            if self.fresh and far > life.FAR and not self.play:
                self.run(self.journey(self.there))
            elif self.fresh and far > 6 or far > 300:
                high = min(20 + far * .16, max(12, min(self.y_, y) - self.area().top() - self.size_ * 1.1))
                self.hop, self.mode, self.was = ((self.x_, self.y_), (x, y), now, clamp(.34 + far / 1500, .36, .85), high), "hop", None
                f.feel("crouch")
            else:  # he rides along with the window; on a thing that scrolls he glides after it
                ease = 1 - math.exp(-dt * 22) if self.spot["how"] == "thing" and now - self.box_moved > .3 else 1
                self.x_, self.y_ = self.x_ + (x - self.x_) * ease, self.y_ + (y - self.y_) * ease
            self.fresh = False
        if self.mode == "hop":
            (x0, y0), (x1, y1), at, long, high = self.hop
            p = (now - at - .16) / long
            if 0 <= p < 1:
                if f.mood != "leap":
                    f.feel("leap")
                self.x_, self.y_ = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p - high * 4 * p * (1 - p)
            elif p >= 1:
                self.x_, self.y_, self.mode = x1, y1, "stand"
                f.feel("idle" if self.spot["how"] == "float" else "land", 0 if self.spot["how"] == "float" else .34)
        elif self.mode == "fall":
            self.vy += 3000 * dt
            before, self.y_, area = self.y_, self.y_ + self.vy * dt, self.area()
            self.x_ = clamp(self.x_ + self.throw * dt, area.left() + self.size_ * .5, area.right() - self.size_ * .5)
            box, floor = front[1], self.ground()
            on = self.roomy(box) and box[0] <= self.x_ <= box[2] and before <= box[1] + 12 and self.y_ >= box[1]
            if on or self.y_ >= floor:
                self.y_, self.mode, self.vy = box[1] if on else floor, "stand", 0.0
                self.keep({"how": "top", "host": front[0], "x": box[2] - self.x_} if on else {"how": "floor", "host": 0, "x": self.x_}, front)
                f.feel("land", .4)
        up = self.mode == "held" or self.mode in ("hop", "fall", "trip") or self.spot["how"] == "float"
        self.air += ((1.0 if up else 0.0) - self.air) * min(1, dt * 12)
        self.lift = 1.0 if self.mode == "stand" and self.spot["how"] == "float" else 0.0

    # --- putting him down ---------------------------------------------------------------------
    def keep(self, spot, front) -> None:
        """This is his place in this window from now on."""
        self.key = front[0], self.roomy(front[1])
        self.next_, self.fresh = (self.key, 0.0), False
        while len(self.spots) > 60:
            self.spots.pop(next(iter(self.spots)))
        self.spots[self.key] = spot
        self.go(spot)

    def put_down(self) -> None:
        """You let go of him gently: on an edge if one is near, else exactly there. If there is a button under his feet he then steps onto it."""
        front, near = self.front(), self.near()
        x, y = self.x_, self.y_
        self.solid = None
        self.touchable(False)  # so that Windows looks through him
        hwnd, box = self.under(x, y + near)
        self.mode = "stand"
        if box and abs(box[1] - y) <= near and self.roomy(box) and box[0] <= x <= box[2]:
            self.keep({"how": "top", "host": hwnd, "x": box[2] - x}, front)
        elif abs(self.ground() - y) <= near:
            self.keep({"how": "floor", "host": 0, "x": x}, front)
        else:
            self.to_check = False
            b = front[1] or self.screen_()
            at = (x - b[0]) / (b[2] - b[0]), (y - b[1]) / (b[3] - b[1])
            self.keep({"how": "float", "host": front[0] if front[1] else 0, "x": at[0], "y": at[1], "hand": True}, front)
            self.asked, self.liked, self.put_here = time.perf_counter(), None, (x, y)
            self.look_for()
            if front[1] and 0 <= at[0] <= 1 and 0 <= at[1] <= 1:
                self.liked = list(at)
            return
        self.fig.feel("land", .34)

    def found(self, number: int, box) -> None:
        """The answer to put_down: the outline of what is under his feet."""
        self.asked = 0.0
        if number != self.number or self.mode != "stand" or self.spot["how"] != "float":
            return
        if not box and "thing" in self.spot:  # still waiting right here for a button that went away
            return
        self.pending, self.pending_number = box, number
        self.ask_round("down")

    def stay_here(self) -> None:
        """Nothing in his way, so this is a floating place: remember it for windows without room on top."""
        self.share(self.x_, self.y_)
        if self.liked:
            self.favourite, self.liked = self.liked, None
            self.save()

    def stand_on_thing(self, x: float, box: tuple, dots: tuple) -> None:
        front = self.front()
        hwnd, host = self.under(x, box[1] + 4)
        if hwnd == int(self.winId()):
            hwnd, host = front
        base = host[:2] if host else (0, 0)
        self.keep({"how": "thing", "like": (dots[2] - dots[0], dots[3] - dots[1]), "host": hwnd if host else 0, "x": x - base[0], "y": box[1] - base[1], "in": x - box[0], "number": self.pending_number}, front)
        self.fresh = True

    def moved(self, number: int, box) -> None:
        """The thing he stands on has moved inside its window, is gone, or is back."""
        spot = self.spot
        if number != spot.get("number"):
            return
        if box and time.perf_counter() - self.box_moved < .3:  # the window itself is moving: look again when it rests
            self.late = number, box
            return
        k, front = self.devicePixelRatio(), self.front()
        thing, host = spot.get("thing", spot), self.host(front)
        inside = box and (not host or host[0] - 2 <= box[0] / k + thing["in"] <= host[2] + 2 and host[1] - 2 <= box[1] / k <= host[3] + 2) and box[1] / k >= self.area().top() + self.size_ * .9
        if inside:
            base = host[:2] if host else (0, 0)
            thing["x"], thing["y"], thing["like"] = box[0] / k + thing["in"] - base[0], box[1] / k - base[1], (box[2] - box[0], box[3] - box[1])
            if thing is not spot:  # scrolled back, or its tab is open again: back onto it
                self.keep(thing, front)
                self.fresh = True
        elif thing is spot:  # scrolled away, or its page changed: he stays where he is, in the air, and waits for it
            b = host or self.screen_()
            self.keep({"how": "float", "host": spot["host"], "x": (self.x_ - b[0]) / (b[2] - b[0]), "y": (self.y_ - b[1]) / (b[3] - b[1]), "inside": True, "number": number, "thing": spot}, front)
            if not box:  # some pages rebuild their buttons all the time: is there a new one just like it?
                self.look_for(spot["like"])

    room = None  # what screen_() gives as long as he weighs places, see blank.py

    def screen_(self) -> tuple:
        if self.room:
            return self.room
        a = self.area()
        return a.left(), a.top(), a.right() + 1, a.bottom() + 1

    def near(self) -> float:
        return clamp(self.size_ * .45, 24, 40)

    def look_for(self, like=None) -> None:
        k, s = self.devicePixelRatio(), self.size_
        self.number += 1
        self.finder.find(self.number, round(self.x_ * k), round(self.y_ * k), {"near": round(self.near() * k), "tall": round(max(80, s * 1.5) * k), "side": round(s * .25 * k), "wide": round(12 * k), "top": round((self.area().top() + s * .9) * k)}, like)

    # --- the mouse ------------------------------------------------------------------------------
    def mousePressEvent(self, e) -> None:
        self.touched = time.perf_counter()
        self.disturb(self.touched)
        if self.closing:
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.grip = e.globalPosition(), False
        elif e.button() == Qt.MouseButton.RightButton:
            self.talk.panel.ask(e.globalPosition().x(), e.globalPosition().y())

    def mouseMoveEvent(self, e) -> None:
        if self.grip is None:
            return
        by = e.globalPosition() - self.grip[0]
        if self.grip[1] or by.manhattanLength() > 5:
            self.grip = e.globalPosition(), True
            self.x_, self.y_ = self.x_ + by.x(), self.y_ + by.y()
            now, k = time.perf_counter(), self.devicePixelRatio()
            if now - self.warmed > .4:
                self.warmed = now
                self.finder.warm(round(self.x_ * k), round((self.y_ + self.side * FOOT) * k) + 2)
            if self.mode != "held":
                self.stop()
                self.mode, self.napping, self.pending, self.pending_at = "held", False, None, 0.0
                self.fig.feel("held")

    def wheelEvent(self, e) -> None:
        if not self.talk.wheel(e):
            self.wheel_past(e)

    def wheel_past(self, e) -> None:
        """This turn of the wheel is for what lies behind him, or behind his card."""
        e.accept()
        held = e.modifiers()
        self.scroll_on_him(e.angleDelta().y(), 8 * bool(held & Qt.KeyboardModifier.ControlModifier) + 4 * bool(held & Qt.KeyboardModifier.ShiftModifier), e.angleDelta().x())

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton or not self.grip:
            return
        if self.grip[1]:
            px, a = self.side / SPAN, self.area()
            across, up = self.v[0] * px, self.v[1] * px
            self.x_, self.y_ = clamp(self.x_, a.left() + self.size_ * .4, a.right() - self.size_ * .4), clamp(self.y_, a.top() + self.size_ * .95, a.bottom() + 1)
            if math.hypot(across, up) > 850:  # thrown, not put down
                self.mode, self.throw, self.vy = "fall", clamp(across, -900, 900), clamp(-up, -900, 500)
                self.fig.feel("fall")
            else:
                self.fig.feel("idle")
                self.put_down()
        else:
            if self.napping:
                self.napping = False
                self.fright(.3)
            else:
                self.fig.feel("squish", .8)
        self.grip = None

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.bag.toggle()

    def event(self, e) -> bool:
        """Something is dragged over him from another program, or let go."""
        kind = e.type()
        if kind in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            x, y = self.x_ - self.side / 2 - self.reach + e.position().x(), self.y_ - self.side * (1 - FOOT) + e.position().y()
            good = self.bag.drop(e.mimeData(), x, y) if kind == QEvent.Type.Drop else self.bag.coming(x, y)
            if good:  # always a copy: with "move" the other program would delete its own
                e.setDropAction(Qt.DropAction.CopyAction)
                e.accept()
            else:
                e.ignore()
            return True
        if kind == QEvent.Type.DragLeave:
            self.bag.going()
            return True
        return super().event(e)

    def act(self, mood: str, seconds: float = 7) -> None:
        self.stop()
        self.disturb(time.perf_counter())
        self.prog = 0.0
        self.fig.feel(mood, seconds, "done" if mood == "work" else "idle")
        if mood == "work":
            QTimer.singleShot(9000, lambda: self.fig.mood == "done" and self.fig.feel("idle"))

    def choose(self, size: int) -> None:
        """He grows or shrinks about his feet, and his window is as large as the largest of the two until he is there."""
        if size == self.size_:
            return
        self.stop()
        was = (self.drawn or self.size_) * self.grow.x
        self.fig.soon(size, self.devicePixelRatio())
        self.resize_to(max(size, math.ceil(was)))
        self.drawn, self.size_ = self.size_, size
        self.grow.jump(was / self.drawn)
        self.grow.to = size / self.drawn
        self.place()
        self.save()

    grow, drawn = bag.cards.Spring(1, 150, .86), 0  # how large he is now, as part of the size he is drawn at

    def growing(self, dt: float) -> None:
        if self.drawn:
            self.grow.step(dt)
            if self.grow.still:
                self.drawn = 0
                self.grow.jump(1)
                self.resize_to(self.size_)
                self.place()

    def save(self) -> None:
        store.soon(LOCAL / "settings.json", {"size": self.size_, "float": [round(v, 4) for v in self.favourite]})

    def call(self) -> None:
        """Win+Alt+S: he goes and comes through his portal. During a film he comes for a moment and asks what you need."""
        if self.closing:  # called while he says goodbye: then he stays
            self.closing, self.home = None, False
            self.appear()
            return self.run(self.returning())
        if self.absent:
            self.return_(True)
        elif self.visit:
            self.run(self.leave_film())
        else:
            self.home = not self.home
            if self.home:
                self.bag.all_in()
                self.run(self.leaving())
            else:
                self.settle(self.front())
                self.come(("wave", 1.6))

    def again(self) -> None:
        """Started a second time while he is running: come out if he is hidden, else wave."""
        if self.home or self.absent:
            self.call()
        else:
            self.fig.feel("wave", 1.6)

    hidden = False  # his window is away. A picture painted in it now would be the first thing you see when it comes back

    def vanish(self) -> None:
        self.hidden = True
        self.hide()
        self.pulse.go.clear()
        self.ears.rest.clear()

    def appear(self) -> None:
        self.last, self.was, self.mode, self.hidden = time.perf_counter(), None, "stand", False
        self.show()
        self.place()
        self.pulse.go.set()
        self.ears.rest.set()

    closing = None  # his goodbye, while he says it

    def leave(self) -> None:
        """Close him: he puts everything away, salutes, and takes off. Letting go of his helpers takes a moment, so that waits until you don't see him any more."""
        if self.closing or self.home or self.absent:
            return self.end()
        self.closing, self.home = (this := object()), True
        self.talk.stop()
        self.talk.panel.shut()
        self.bag.all_in()
        self.run(self.parting())
        QTimer.singleShot(6000, lambda: self.closing is this and self.end())  # whatever holds him up, closed is closed

    def end(self) -> None:
        self.closing = True
        self.vanish()
        self.talk.end()
        self.ears.end()
        self.finder.end()
        self.pulse.end()
        QGuiApplication.exit(0)

    def touchable(self, yes: bool) -> None:
        """Clicks go through to your windows unless the pointer is on him."""
        if yes != self.solid:
            self.solid, hwnd = yes, wintypes.HWND(int(self.winId()))
            style = user32.GetWindowLongW(hwnd, -20)
            user32.SetWindowLongW(hwnd, -20, style & ~0x20 if yes else style | 0x20)

    # --- one picture ----------------------------------------------------------------------------
    def around(self, now: float) -> None:
        """Falling asleep, checked a few times a second."""
        if now - self.checked < .5:
            return
        self.checked, self.unseen = now, self.locked()
        if self.home:
            return
        quiet = self.quiet()
        if not self.napping and quiet > NAP_AFTER and self.fig.mood in life.RESTING - {"heat"} and self.mode == "stand":
            self.napping = True
            self.fig.feel("sleep")
        elif self.napping and quiet < 2:
            self.napping = False
            self.fig.feel("wave", 1.5)

    unseen = False  # the PC is locked, so nobody can see him: his clocks go on, but he isn't drawn

    @staticmethod
    def locked() -> bool:
        """The lock screen is on a desktop of its own that no program may touch, and so is Windows' question whether a program may change the PC."""
        if desk := lock.OpenInputDesktop(0, False, 1):
            lock.CloseDesktop(desk)
        return not desk and ctypes.get_last_error() == 5

    @staticmethod
    def quiet() -> float:
        """Seconds since you last touched the mouse or the keyboard. Windows gives only that time, never what you typed."""
        last = (ctypes.c_uint * 2)(8, 0)
        return ((kernel32.GetTickCount() - last[1]) & 0xFFFFFFFF) / 1000 if user32.GetLastInputInfo(ctypes.byref(last)) else 0.0

    def beat(self) -> None:
        try:
            self.one_picture()
        finally:  # a fault in one picture must not stop all the next ones
            self.pulse.busy = False

    def one_picture(self) -> None:
        now = time.perf_counter()
        gone, self.last = now - self.last, now
        self.gaps.append(gone)
        del self.gaps[:-600]
        dt = min(.1, max(1, round(gone / self.period)) * self.period)  # whole screen refreshes: the clock's own wobble would show as a shake
        look, low = (9.0, 0.0), self.low
        if not self.away:
            self.quick(self.mode != "stand" or self.talk.talking or bool(self.talk.state) or self.bag.open or self.fig.wide)
            self.around(now)
            at = self.pointer()
            self.live(dt, now, at)
            dx, dy = at[0] - self.x_, at[1] - (self.y_ - self.size_ * .45)
            free = now - self.asked > .3 and not self.pending_at and not self.low_at and not self.ghost
            self.touchable(self.grip is not None or free and (dx / (self.size_ * .5)) ** 2 + (dy / (self.size_ * .55)) ** 2 < 1 or self.catching(dx, dy))
            self.travel(dt, now)
            far = math.hypot(dx, dy) or 1
            if far < 330:
                near = min(1.0, far / 70)
                look = dx / far * near, dy / far * near
        self.growing(dt)
        px, was = self.side / SPAN, self.was or (self.x_, self.y_)
        for i, d in enumerate((self.x_ - was[0], was[1] - self.y_)):
            self.v[i] += ((d + self.sway[i]) / max(dt, .004) / px - self.v[i]) * min(1, dt * 22)
        if was != (self.x_, self.y_) or low != self.low:
            self.place()
        self.was = self.x_, self.y_
        if not self.away:
            self.bag.step(dt)
            self.talk.step(dt)
            self.at_work.brake(now, gone)
            self.at_work.step(now)
        self.voice += ((self.talk.loud if self.talk.state == "listening" else random.random()) - self.voice) * min(1, dt * 12)
        self.prog = min(1.0, self.prog + dt / 6)
        self.fig.step(dt, *self.v, self.air, *look, self.prog, self.voice, self.lift)
        if self.away or self.isExposed() and not self.unseen:
            self.paint()
        self.pulse.skip = 6 if self.unseen else 2 if self.fig.mood == "sleep" else 1

    quick_ = False

    def quick(self, yes: bool) -> None:
        """Windows runs a program that is not in front slowly, to save power: the same picture then takes two to three times as long.
        While he shows or does something his drawing thread asks for full speed, at rest it gives that back."""
        if yes != self.quick_:
            self.quick_ = yes
            kernel32.GetCurrentThread.restype = wintypes.HANDLE
            kernel32.SetThreadInformation(wintypes.HANDLE(kernel32.GetCurrentThread()), 3, (wintypes.DWORD * 3)(1, int(yes), 0), 12)

    def catching(self, dx: float, dy: float) -> bool:
        """You come with the button down, perhaps carrying something: then his whole window can catch it, not only his body."""
        self.net = not self.ghost and self.mode == "stand" and self.grip is None and self.pressing() and max(abs(dx), abs(dy)) < self.side * .5
        return self.net

    net = False

    lit = False  # his last picture was a wide one
    glow = None  # the light from his eyes, see light.py

    def paint(self) -> None:
        if self.hidden:
            return
        k, whole = self.devicePixelRatio(), QRect(0, 0, self.side + 2 * self.reach, self.side)
        wide, self.lit = self.fig.wide or self.lit or self.store.size() != self.size(), self.fig.wide
        all_ = QRegion(whole if wide else QRect(self.reach, 0, self.side, self.side))  # without light only his own place, which costs what it always did
        if self.store.size() != self.size():
            self.store.resize(self.size())
        self.store.beginPaint(all_)
        p = QPainter(self.store.paintDevice())
        p.setClipRegion(all_)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(whole, QColor(0, 0, 0, 0))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.translate(self.reach, 0)
        if not self.ghost:
            if self.hot > .02:
                p.drawImage(0, 0, self.picture(self.size_))
            else:
                p.save()
                if self.drawn:
                    p.translate(self.side / 2, self.side * (1 - FOOT))
                    p.scale(self.grow.x, self.grow.x)
                    p.translate(-self.side / 2, -self.side * (1 - FOOT))
                self.fig.paint(p, self.drawn or self.size_, k, k)
                p.restore()
            if self.glow:
                self.glow.on_him(p, self.side, self.side * (1 - FOOT))
            if self.alpha < 1:  # see-through
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
                p.fillRect(whole.translated(-self.reach, 0), QColor(0, 0, 0, round(255 * self.alpha)))
        if self.net:  # Windows lets a drop fall through wherever nothing at all is drawn
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOver)
            p.fillRect(QRect(0, 0, self.side, self.side), QColor(0, 0, 0, 1))
        p.end()
        self.store.endPaint()
        self.store.flush(all_)
        self.frames += 1

    def exposeEvent(self, e) -> None:
        if self.isExposed():
            self.paint()


class Keys(QAbstractNativeEventFilter):
    def __init__(self, pressed) -> None:
        super().__init__()
        self.pressed = pressed

    def nativeEventFilter(self, kind, message):
        if bytes(kind) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            m = wintypes.MSG.from_address(int(message))
            if m.message == 0x0312 and m.wParam == 0x5C0:
                self.pressed()
        return False, 0


# --- what he costs ----------------------------------------------------------------------------------
class _Counters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in ("peak_ws", "ws", "a", "b", "c", "d", "pagefile", "peak_page", "private", "private_ws")] + [("shared", ctypes.c_uint64)]


def memory_mb() -> float:
    """What Task Manager shows."""
    c = _Counters(cb=ctypes.sizeof(_Counters))
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    kernel32.K32GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.private_ws / 1048576


def cycles() -> int:
    """Processor cycles used so far. Windows' ordinary clock counts in 15 ms lumps and misses short bursts."""
    n = ctypes.c_uint64()
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.QueryProcessCycleTime(wintypes.HANDLE(kernel32.GetCurrentProcess()), ctypes.byref(n))
    return n.value


def full_core() -> float:
    """Cycles in one second of a core that does nothing else."""
    best = 0.0
    for _ in range(5):
        at, used = time.perf_counter(), cycles()
        while time.perf_counter() - at < .06:
            pass
        best = max(best, (cycles() - used) / (time.perf_counter() - at))
    return best


def measure(win: Window) -> None:
    core, rows = full_core(), []
    acts = [("Settling in", "idle", 1), ("Standing", "idle", 10), ("Working", "work", 6), ("Dancing", "love", 6), ("Asleep", "sleep", 5)]

    def begin(i: int) -> None:
        if i == len(acts):
            print(json.dumps({"size": win.size_, "memory_mb": round(memory_mb()), "screen_hz": round(1 / win.period * win.pulse.each), "acts": rows[1:]}), flush=True)
            win.end()
            return
        win.fig.feel(acts[i][1])

        def count() -> None:
            frames, used, at = win.frames, cycles(), time.perf_counter()
            win.gaps.clear()

            def end() -> None:
                long, gaps = time.perf_counter() - at, sorted(win.gaps)
                rows.append({"act": acts[i][0], "fps": round((win.frames - frames) / long, 1), "cpu_percent_of_one_core": round((cycles() - used) / core / long * 100, 1), "slowest_ms": round(gaps[-1] * 1000, 1), "late": sum(g > win.period * win.pulse.skip * 1.6 for g in gaps)})
                begin(i + 1)

            QTimer.singleShot(acts[i][2] * 1000, end)

        QTimer.singleShot(1200, count)

    begin(0)


told = set()


def fault(kind, error, trace) -> None:
    """Written down once, and he goes on. Without this Qt ends him on the spot and nothing is kept."""
    text = "".join(traceback.format_exception(kind, error, trace))
    if text not in told and len(told) < 50:
        told.add(text)
        print(time.strftime("%H:%M:%S"), text, file=sys.stderr, flush=True)


def main() -> None:
    sys.excepthook = fault
    argv = sys.argv[1:]
    pick = lambda name, other: argv[argv.index(name) + 1] if name in argv else other
    test = "--measure" in argv
    if not test:
        kernel32.CreateMutexW(None, False, "Scout.Kettle")
        running = kernel32.GetLastError() == 183
        knock, answer = (wintypes.HANDLE(kernel32.CreateEventW(None, False, False, name)) for name in ("Scout.Kettle.Knock", "Scout.Kettle.Answer"))
        if running:  # he is already running, perhaps hidden: call him out. If he doesn't answer he is stuck, so start a new one
            kernel32.SetEvent(knock)
            if kernel32.WaitForSingleObject(answer, 3000) == 0:
                return
            kernel32.ResetEvent(knock)
    if sys.stderr is None:  # started without a console
        LOCAL.mkdir(exist_ok=True)
        with contextlib.suppress(OSError):  # should he have stopped by a fault, that is where it says why
            os.replace(LOCAL / "kettle.log", LOCAL / "kettle-before.log")
        sys.stdout = sys.stderr = open(LOCAL / "kettle.log", "w", encoding="utf-8", buffering=1)
    size, liked = store.read(LOCAL / "settings.json", (60, list(FAVOURITE)), lambda kept: (int(kept["size"]), [clamp(float(v), 0, 1) for v in kept.get("float", FAVOURITE)][:2]))
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    win = Window(app, pick("--who", "kettle"), pick("--look", "3"), clamp(int(pick("--size", 120 if test else size)), 50, 240), test)
    win.favourite = liked if len(liked) == 2 else list(FAVOURITE)
    if test:
        win.start()
        measure(win)
    else:
        keys = Keys(win.call)
        app.installNativeEventFilter(keys)
        call = wintypes.HANDLE(kernel32.CreateEventW(None, False, False, "Scout.Kettle.Call"))
        if not user32.RegisterHotKey(None, 0x5C0, 0x4009, ord("S")):  # call_key.py has the keys and passes them on
            helper = wintypes.HANDLE(kernel32.OpenMutexW(0x100000, False, "Scout.CallKey"))
            if helper.value:
                kernel32.CloseHandle(helper)
            else:
                print("Another program already uses Win+Alt+S.")
        bell = QWinEventNotifier(call.value)
        since = time.monotonic()
        bell.activated.connect(lambda *_: (kernel32.SetEvent(answer), time.monotonic() - since > 2.5 and win.call()))  # pressed twice while he was starting: he stays
        door = QWinEventNotifier(knock.value)
        door.activated.connect(lambda *_: (kernel32.SetEvent(answer), win.again()))
        claude.ahead.on = True
        win.start()
    app.exec()
    win.hide()
    win.talk.end()
    win.finder.end()
    win.pulse.end()
    if not test:
        for out in (sys.stdout, sys.stderr):
            out and out.flush()
        leave()


def leave(code: int = 0) -> None:
    """Gone at once: everything is written and let go of. The usual way tidies up each library in turn, and one of them trips over a thread that has gone already."""
    later.done()
    kernel32.TerminateProcess(wintypes.HANDLE(-1), code)


if __name__ == "__main__":
    main()
