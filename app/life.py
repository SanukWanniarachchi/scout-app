"""How Kettle behaves: what makes him move aside, hold on, take fright, warm up, settle in, keep you company or leave through his portal.

Mixed into the window in kettle.py. Anything that takes several steps is a small script that hands back one picture at a time (`run`).
What he knows: outlines and kinds of things (things.py), where the pointer is, that a key was pressed (never which one), that music is
playing (senses.py), how busy the PC is, and whether the window in front still answers."""

from __future__ import annotations

import ctypes
import math
import random
import time
from ctypes import wintypes

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QImage, QLinearGradient, QPainter, QPainterPath

import air
import windows
from senses import Ears
from steam import Steam

user32, kernel32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("dwmapi")
user32.GetForegroundWindow.restype = user32.WindowFromPoint.restype = wintypes.HWND
user32.WindowFromPoint.argtypes = [wintypes.POINT]
FOOT, NAP_AFTER = .13, 180
RESTING = {"idle", "ledge", "polish", "doze", "heat"}  # acts he may leave at any moment
FAR = 620  # further than this he takes the portal
NEW = (("portal", "Portal: goes and comes back"), ("small", "A small fright"), ("big", "A big fright"), ("hot", "Getting hot"), ("knock", "Knocks on the glass"), ("card", "Tells you something"), ("guard", "Stands guard"), ("light", "Shines a light"), ("ledge", "Settles in"), ("gape", "Opens his pot for something"))


def ease(q: float) -> float:
    q = min(1.0, max(0.0, q))
    return q * q * (3 - 2 * q)


def mix(a: float, b: float, q: float) -> float:
    return a + (b - a) * q


def clamp(v, a, b):
    return min(b, max(a, v))


def wait(seconds: float):
    while seconds > 0:
        seconds -= yield


def over(seconds: float, do):
    t = 0.0
    while t < seconds:
        t += yield
        do(min(1.0, t / seconds))


def crosses(a, b, by: float = 0) -> bool:
    return a[0] < b[2] - by and a[2] > b[0] + by and a[1] < b[3] - by and a[3] > b[1] + by


LETS_MS = 100  # so long his cards let a turn of the wheel through: Chrome drops it when it finds a window there that isn't its own


def behind_all(at, lets: int = 0) -> int:
    """The window at that place of the screen, in dots, behind everything of his: he and his cards let themselves be looked through for a moment, or for `lets` milliseconds."""
    seen_through, below = [], 0
    try:
        for _ in range(12):
            hwnd, pid = user32.WindowFromPoint(at), wintypes.DWORD()
            user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
            if not hwnd or pid.value != kernel32.GetCurrentProcessId():
                below = hwnd or 0
                break
            style = user32.GetWindowLongW(wintypes.HWND(hwnd), -20)
            if style & 0x20:
                break
            seen_through.append((hwnd, style))
            user32.SetWindowLongW(wintypes.HWND(hwnd), -20, style | 0x20)
    finally:
        if lets and below:
            QTimer.singleShot(lets, lambda: touchable_again(seen_through))
        else:
            touchable_again(seen_through)
    return below


def touchable_again(all_: list) -> None:
    for hwnd, _ in all_:
        user32.SetWindowLongW(wintypes.HWND(hwnd), -20, user32.GetWindowLongW(wintypes.HWND(hwnd), -20) & ~0x20)


class Life:
    def born(self) -> None:
        self.play, self.ghost, self.me, self.trip, self.sway, self.knocks = None, False, None, None, (0.0, 0.0), []
        self.sheet, self.far_sheet, self.beam, self.leaves, self.hurry = air.Air(), air.Air(), None, False, False
        self.calm_at = time.perf_counter()  # the last time something happened to him
        self.polish_at, self.long_quiet, self.touched = 60.0, 0.0, 0.0
        self.input_was, self.pointer_was, self.pointer_at, self.keys, self.writing, self.writing_at, self.drum_after = None, None, -9.0, [], None, -9.0, 0.0
        self.strokes, self.way, self.way_far, self.dance_after, self.drum_from = [], 0, 0.0, 0.0, 0.0
        self.put_here = None
        self.asks, self.pending, self.pending_at, self.point_at, self.alpha, self.aside_at = {}, None, 0.0, 0.0, 1.0, -9.0
        self.low, self.low_at = 0.0, 0.0
        self.held_on, self.wide = -9.0, None
        self.hot, self.load, self.load_at, self.load_was, self.heating = 0.0, 0.0, 0.0, None, False
        self.hung_at, self.hung_was, self.film_from, self.absent, self.visit, self.film_seen = 0.0, 0, None, False, 0.0, 0
        self.ears = Ears()
        self.peek = QTimer(self)
        self.peek.setInterval(400)
        self.peek.timeout.connect(self.film_over)
        self.finder.sensed.connect(self.sensed)
        self.finder.typing.connect(self.typing_there)
        self.finder.scrolled.connect(self.text_moved)

    # --- small helpers ------------------------------------------------------------------------
    def run(self, script, unseen: bool = False) -> None:
        """unseen: he isn't there yet, and the script brings him. His own window stays empty until then, else you see him for a moment before his portal opens."""
        self.stop(unseen)
        self.hurry = False
        self.play = script
        next(self.play)

    def stop(self, unseen: bool = False) -> None:
        if self.play:
            self.play.close()
            self.play = None
        self.leaves = False
        if self.mode == "trip":
            self.mode = "stand"
        if self.ghost and not unseen:  # back in his own window before the sheet goes, so he is never missing for a moment
            self.ghost = False
            if self.isExposed():
                self.paint()
        self.ghost, self.me, self.trip, self.sway, self.knocks, self.beam = unseen, None, None, (0.0, 0.0), [], None
        self.sheet.fold()
        self.far_sheet.fold()

    def unhurried(self, seconds: float, do=lambda q: None):
        """Like over(), but it ends at once when you want something else of him."""
        t = 0.0
        while t < seconds and not self.hurry:
            t += yield
            do(min(1.0, t / seconds))

    def tell(self, **values) -> None:
        """Set a few numbers his acting looks at."""
        self.fig.check(self.fig.js.evaluate(";".join(f"a.{k} = {list(v) if isinstance(v, (tuple, list)) else v}" for k, v in values.items())))

    def aim(self, x: float, y: float) -> None:
        dx, dy = x - self.x_, y - self.y_ + self.size_ * .5
        far = math.hypot(dx, dy) or 1
        self.tell(aim=(dx / far, dy / far))

    def body(self, x=None, y=None) -> tuple:
        """The part of the screen he covers with his feet at (x, y)."""
        x, y, s = self.x_ if x is None else x, self.y_ if y is None else y, self.size_
        return x - .36 * s, y - .86 * s, x + .36 * s, y - .02 * s

    def rest_act(self) -> str:
        """He sits on an edge, but in the air he just hangs about."""
        return "idle" if self.spot["how"] == "float" else "ledge"

    def disturb(self, now: float) -> None:
        self.calm_at, self.polish_at = now, 60 + random.random() * 40

    # what Windows says; the checks replace these
    def pointer(self) -> tuple:
        at = QCursor.pos()
        return at.x(), at.y()

    @staticmethod
    def pressing() -> bool:
        return any(user32.GetAsyncKeyState(k) & 0x8000 for k in (1, 2, 4))  # mouse buttons only

    @staticmethod
    def input_tick() -> int:
        """When the mouse or keyboard was last touched. Nothing about what was done."""
        last = (ctypes.c_uint * 2)(8, 0)
        user32.GetLastInputInfo(ctypes.byref(last))
        return last[1]

    def busy(self) -> float:
        """How hard the processor has worked since the last question, 0 to 1."""
        idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
        kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        now, was = (idle.value, kernel.value + user.value), self.load_was
        self.load_was = now
        return 1 - (now[0] - was[0]) / max(1, now[1] - was[1]) if was else 0.0

    @staticmethod
    def hung(hwnd: int) -> bool:
        """Has this window stopped answering? Windows then puts a pale copy in its place."""
        name = ctypes.create_unicode_buffer(16)
        user32.GetClassNameW(wintypes.HWND(hwnd), name, 16)
        return name.value == "Ghost" or bool(user32.IsHungAppWindow(wintypes.HWND(hwnd)))

    def film(self, front) -> bool:
        """A real full screen, like a film or a game. A maximised window still has its frame, and Windows calls it zoomed."""
        hwnd, box = front
        if not box or not hwnd:
            return False
        k = self.devicePixelRatio()
        if box[0] > .5 or box[1] > .5 or box[2] * k < user32.GetSystemMetrics(0) - 1 or box[3] * k < user32.GetSystemMetrics(1) - 1:
            return False
        style, extra = (user32.GetWindowLongW(wintypes.HWND(hwnd), n) for n in (-16, -20))
        hidden, says = wintypes.DWORD(), ctypes.c_int()
        dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(hidden), 4)
        if hidden.value or extra & 0x80000A0 or style & 0xC00000 == 0xC00000:  # not really there, or a see-through sheet or a tool of some other program
            return False
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(says))
        return not user32.IsZoomed(wintypes.HWND(hwnd)) or says.value in (2, 3, 4)  # Windows says too that something fills the screen

    # --- what is behind him ---------------------------------------------------------------------
    def ask_round(self, why: str) -> None:
        """Feel what is behind him, and around him in case he has to go somewhere else."""
        s, k = self.size_, self.devicePixelRatio()
        x, y = self.x_, self.y_
        area = (x - 2.8 * s, y - 2.9 * s, x + 2.8 * s, y + 2.2 * s)
        a = self.screen_()
        area = max(area[0], a[0]), max(area[1], a[1]), min(area[2], a[2]), min(area[3], a[3])
        self.sense_no += 1
        self.asks[self.sense_no] = why
        self.pending_at = time.perf_counter()
        self.solid = None
        self.touchable(False)  # so that Windows looks through him
        self.finder.sense(self.sense_no, tuple(round(v * k) for v in area), round(max(26, s * .28) * k), round(max(80, s * 1.5) * k))

    sense_no = 0

    def sensed(self, number: int, items) -> None:
        why, k = self.asks.pop(number, None), self.devicePixelRatio()
        items = [(sort, tuple(v / k for v in box)) for sort, box in items]
        if not why:  # he has gone somewhere else meanwhile
            return
        if why == "point":
            return self.pointed(items)
        self.pending_at = 0.0
        self.in_words, self.marked, self.mark_at = self.in_text(items), True, time.perf_counter()
        items = [("words" if sort == "link" and self.in_words else "click" if sort == "link" else sort, box) for sort, box in items]
        if why == "mark":
            return
        if self.mode != "stand" or self.play:
            self.pending = None
            return
        if why == "down":
            box, self.pending = self.pending, None
            if self.put_here:  # what is it that you put him on? The middle of the thing under his feet, or the words right there
                (x, y), self.put_here = self.put_here, None
                self.talk.skills.handy.put_on(*((clamp(x, box[0] / k + 3, box[2] / k - 3), (box[1] + box[3]) / 2 / k) if box else (x, y - 3)))
            on = box and tuple(v / k for v in box)
            if on and ("words", on) in items and box[3] - box[1] <= max(80, self.size_ * 1.5) * k:  # a link in the middle of a text
                on = None
            if on and self.step_on(on, box, items):
                pass
            elif self.move_aside(items):  # you chose about here, so this is his place now
                self.spot["hand"] = True
                self.share(*self.where(self.spot, self.host(self.known_front)))
            elif not (on and self.step_on(on, box, [])):  # buttons everywhere: then at least on top of this one
                self.stay_here()
        else:
            self.move_aside(items, why == "arrived")

    def covered(self, items, x: float, y: float, but=None) -> float:
        """How bad it is to be here: a button counts most, a row of a list a little, words hardly."""
        me = self.body(x, y)
        return sum({"click": 9000, "row": 160, "words": 30}[sort] for sort, box in items if box != but and crosses(me, box, 1.5))

    def clear_place(self, items) -> tuple | None:
        """The nearest place where he covers no button and no box."""
        s, a, best = self.size_, self.screen_(), None
        host = self.host(self.known_front) or a
        left, top, right, bottom = max(a[0], host[0]) + s * .45, max(a[1], host[1]) + s * .95, min(a[2], host[2]) - s * .45, min(a[3], host[3]) - 2
        step = s / 6
        for i in range(-14, 15):
            for j in range(-11, 12):
                x, y = self.x_ + i * step, self.y_ + j * step
                if left <= x <= right and top <= y <= bottom:
                    bad = self.covered(items, x, y)
                    score = bad + math.hypot(x - self.x_, y - self.y_)
                    if bad < 9000 and (best is None or score < best[0]):
                        best = score, x, y
        return best and best[1:]

    def step_on(self, box: tuple, dots: tuple, items) -> bool:
        """Onto the button you put him down on, at the nearest place along its top where he covers nothing else."""
        s, (left, top, right, _) = self.size_, box
        rim = min(s * .3, (right - left) / 2)
        want, a = clamp(self.x_, left + rim, right - rim), self.screen_()
        places = sorted({want, *(left + rim + (right - left - 2 * rim) * i / 12 for i in range(13))}, key=lambda x: abs(x - want))
        x = next((x for x in places if a[0] + s * .4 <= x <= a[2] - s * .4 and self.covered(items, x, top, box) < 9000), None)
        if x is None:
            return False
        self.stand_on_thing(x, box, dots)
        return True

    def move_aside(self, items, keep: bool = True) -> bool:
        if self.covered(items, self.x_, self.y_) < 9000:
            return False
        place, front = self.clear_place(items), self.known_front
        if not place:  # buttons everywhere: he stays, and goes by your pointer
            return False
        b = front[1] or self.screen_()
        self.disturb(time.perf_counter())
        spot = {"how": "float", "host": front[0] if front[1] else 0, "x": (place[0] - b[0]) / (b[2] - b[0]), "y": (place[1] - b[1]) / (b[3] - b[1]), "aside": True}
        if keep or self.spots.get(self.key, {}).get("aside"):  # a place you chose yourself is not forgotten
            self.spots[self.key] = spot
        self.go(spot)
        self.fresh, self.liked, self.aside_at = True, None, time.perf_counter()
        return True

    def in_text(self, items) -> bool:
        return any(sort in ("words", "row") and crosses(self.body(), box, -self.size_) for sort, box in items)

    def in_the_way(self, now: float, at: tuple) -> None:
        """You come near with the pointer: a lone button behind him gets room. In anything else he stays, so you can grab him."""
        s, k = self.size_, self.devicePixelRatio()
        x0, y0, x1, y1 = self.body()
        far = math.hypot(max(x0 - at[0], 0, at[0] - x1), max(y0 - at[1], 0, at[1] - y1))
        if self.low_at and far > s * .7:
            self.stand_up()
        if 0 < far < s * 1.3 and now - self.pointer_at < .35 and now - self.point_at > .15 and not self.pending_at and now - self.aside_at > 1:
            self.point_at, self.asks = now, {n: w for n, w in self.asks.items() if w != "point"}
            self.sense_no += 1
            self.asks[self.sense_no] = "point"
            px, py = round(at[0] * k), round(at[1] * k)
            self.finder.sense(self.sense_no, (px - 1, py - 1, px + 1, py + 1), 2, round(max(80, s * 1.5) * k))
        self.reading(now, far)

    # --- you scroll -------------------------------------------------------------------------------
    in_words = marked = False
    wheel_at = scroll_at = mark_at = -9.0

    def reading(self, now: float, far: float) -> None:
        """Keeps an eye on the text around him, and once the scrolling has stopped, makes sure he covers none of it."""
        floats = self.spot["how"] == "float"
        self.finder.follow = 0.0 if not floats else .12 if now - self.wheel_at < 1 or self.pressed_was else .3
        if not floats or self.pending_at:
            return
        if not self.marked and now - self.mark_at > 1.5 and far:
            self.ask_round("mark")
        elif self.marked and not self.finder.words and now - self.mark_at > 10 and far > self.size_ * 1.5 and self.quiet() < 5:
            self.marked = False  # a page that was still loading, or one that has text now

    def text_moved(self, moved: bool) -> None:
        """From things.py: the text near him moves, or is gone."""
        now = time.perf_counter()
        if self.mode != "stand" or self.play or self.grip or self.home or self.spot["how"] != "float" or now - self.box_moved < .5:
            self.marked, self.scroll_at = False, now if moved and self.mode == "hop" else self.scroll_at
        elif moved or now - self.wheel_at < .6:
            self.scrolling(now)
        else:
            self.marked = False

    def scrolling(self, now: float) -> None:
        """You are reading: he stays where he is. Once it rests, stands.py sees whether he is in the way."""
        self.scroll_at = now

    def reach_for(self, now: float) -> None:
        """You go for him while he feels around, and clicks go through him then: never mind the question, be there to be grabbed."""
        if self.pending_at and self.over_him() and now - self.pointer_at < .15 and now - self.wheel_at > .5 and set(self.asks.values()) <= {"mark", "point"}:
            self.asks, self.pending_at, self.marked, self.mark_at = {}, 0.0, False, now

    def step_aside(self, x: float, y: float, **how) -> None:
        front, now = self.known_front, time.perf_counter()
        b = front[1] or self.screen_()
        self.disturb(now)
        self.talk.skills.stands.is_moving_him(x, y)
        waits = {n: self.spot[n] for n in ("number", "thing") if "thing" in self.spot}  # for a button that scrolled away
        self.go({"how": "float", "host": front[0] if front[1] else 0, "x": (x - b[0]) / (b[2] - b[0]), "y": (y - b[1]) / (b[3] - b[1]), "aside": True, **waits, **how})
        self.spots[self.key] = self.spot
        self.fresh, self.liked, self.aside_at, self.marked = True, None, now, False

    def scroll_on_him(self, turn: int, keys: int = 0, sideways: int = 0) -> None:
        """You scroll with the pointer on him: that is meant for the page behind him, so it gets it."""
        now = time.perf_counter()
        self.wheel_at = now
        self.solid = None
        self.touchable(False)
        self.page_gets(turn, keys, sideways)
        if turn and self.mode == "stand" and not self.play and self.spot["how"] == "float":
            self.scrolling(now)

    @staticmethod
    def page_gets(turn: int, keys: int = 0, sideways: int = 0) -> None:
        """The window behind everything of his gets this turn of the wheel, where the pointer is. The checks replace this."""
        at = wintypes.POINT()
        if user32.GetCursorPos(ctypes.byref(at)) and (below := behind_all(at, LETS_MS)):
            user32.PostMessageW(wintypes.HWND(below), 0x20A if turn else 0x20E, wintypes.WPARAM(((turn or -sideways) & 0xFFFF) << 16 | keys), wintypes.LPARAM((at.y & 0xFFFF) << 16 | at.x & 0xFFFF))

    def pointed(self, items) -> None:
        now, me = time.perf_counter(), self.body()
        if self.mode != "stand" or self.play or self.grip or not items:
            return
        sort, box = items[0]
        if not crosses(me, box, 1) or sort != "click" and (sort != "link" or self.in_words):
            return
        if self.spot["how"] == "top":
            self.duck(now)
        elif self.spot["how"] == "float" and now - self.aside_at > 1:
            self.aside_at = now
            self.ask_round("aside")

    def duck(self, now: float) -> None:
        """Down behind the edge he stands on, and only the top of him peeks over."""
        if not self.low_at and self.spot["host"]:
            self.low_at = now
            self.behind(self.spot["host"])
            self.fig.feel("duck")

    def stand_up(self) -> None:
        self.low_at = 0.0
        if self.fig.mood == "duck":
            self.fig.feel("idle")

    def behind(self, hwnd: int) -> None:
        """Just behind this window, or with 0 on top of everything again."""
        me = wintypes.HWND(int(self.winId()))
        if hwnd:
            user32.SetWindowPos(me, wintypes.HWND(-2), 0, 0, 0, 0, 0x13)
        user32.SetWindowPos(me, wintypes.HWND(hwnd or -1), 0, 0, 0, 0, 0x13)

    # --- typing, stroking, music ------------------------------------------------------------------
    def notice(self, now: float, at: tuple) -> None:
        tick, pressed = self.input_tick(), self.pressing()
        moved = self.pointer_was is not None and at != self.pointer_was
        if moved:
            self.pointer_at = now
        elif windows.by_him(tick):  # he put a window in front, or pressed keys for you
            self.input_was = tick
        if self.input_was is not None and tick != self.input_was and not moved and not pressed and now - self.pointer_at > .05:  # the end of a mouse move can be told a picture later
            self.wheel_at = now  # the wheel, a touchpad or a key
        if self.input_was is not None and tick != self.input_was and not moved and not pressed and not self.pressed_was and now - self.pointer_at > .12:
            if not self.keys or now - self.writing_at > 1.2:  # which box is it? also tells typing from scrolling
                self.writing_at = now
                self.finder.where_typing()
            self.keys.append(now)
            if self.fig.mood == "drum" and self.writing:
                self.fig.js.evaluate("a.beat = 1; a.beats = (a.beats || 0) + 1")
        self.keys = [t for t in self.keys if now - t < 8]
        self.input_was, self.pressed_was = tick, pressed
        # stroking: back and forth over him without a button down
        if moved and not pressed:
            x0, y0, x1, y1 = self.body()
            if x0 - 6 <= at[0] <= x1 + 6 and y0 - 14 <= at[1] <= y1:
                step = at[0] - self.pointer_was[0]
                way = (step > 0) - (step < 0)
                if way and way != self.way:
                    if self.way_far > self.size_ * .12:
                        self.strokes.append(now)
                    self.way, self.way_far = way, 0.0
                self.way_far += abs(step)
                if self.fig.mood == "purr":
                    self.tell(aim=(clamp((at[0] - self.x_) / (self.size_ * .34), -1, 1), 0))
        self.strokes = [t for t in self.strokes if now - t < 1.4]
        self.pointer_was = at

    pressed_was = False

    def typing_there(self, box, free: bool) -> None:
        k = self.devicePixelRatio()
        self.writing = tuple(v / k for v in box) if box and free else None

    def company(self, now: float) -> None:
        mood, near = self.fig.mood, self.known_front
        if len(self.strokes) >= 3 and mood in RESTING | {"squish", "drum"}:
            self.fig.feel("purr")
        elif mood == "purr" and now - max([*self.strokes, self.pointer_at if self.over_him() else -9]) > .8:
            self.fig.feel("idle")
            self.disturb(now)
        typing = bool(self.writing and self.keys and now - self.keys[-1] < 1.6)
        if typing:
            self.room_to_write(now)
            if mood in RESTING and not self.talk.skills.clocks.focused and len(self.keys) > 24 and now > self.drum_after and near[1]:
                self.drum_from = now
                self.aim((self.writing[0] + self.writing[2]) / 2, (self.writing[1] + self.writing[3]) / 2)
                self.tell(beat=0, beats=0)
                self.fig.feel("drum")
        if mood == "drum" and (not typing or now - self.drum_from > 22):
            self.drum_after = now + (90 if typing else 12)
            self.fig.feel(self.rest_act())
        if self.ears.music and not self.talk.skills.clocks.focused and mood in RESTING and now > self.dance_after and self.quiet() < NAP_AFTER:
            self.dance_after = now + 150
            self.fig.feel("love", 8, self.rest_act())

    def over_him(self) -> bool:
        x0, y0, x1, y1 = self.body()
        return bool(self.pointer_was) and x0 - 6 <= self.pointer_was[0] <= x1 + 6 and y0 - 14 <= self.pointer_was[1] <= y1

    def room_to_write(self, now: float) -> None:
        """You type in a small box where he is: out of it. On a big page he waits until you pause."""
        me, box = self.body(), self.writing
        if self.spot["how"] != "float" or not crosses(me, box, 1) or now - self.aside_at < 2 or self.pending_at:
            return
        if box[3] - box[1] <= max(80, self.size_ * 1.5):
            self.aside_at = now
            self.ask_round("aside")

    # --- quiet times, warmth and frights ------------------------------------------------------------
    def settle_in(self, now: float) -> None:
        mood, calm, quiet = self.fig.mood, now - self.calm_at, self.quiet()
        if mood in ("doze", "polish") and quiet < .6 and self.long_quiet > 20:
            self.fig.feel("scramble", 1.7)  # he was on guard all along
            self.disturb(now)
        elif mood == "idle" and calm > 18 and not self.napping and self.rest_act() == "ledge":
            self.fig.feel("ledge")
        elif mood == "ledge" and quiet > 120 and quiet < NAP_AFTER:
            self.fig.feel("doze")
        elif mood == "ledge" and calm > self.polish_at and quiet > 6:
            self.polish_at = calm + 90 + random.random() * 90
            self.fig.feel("polish", 4.4, "ledge")
        self.long_quiet = quiet

    def warmth(self, now: float) -> None:
        """He gets hot when the PC works hard for a while."""
        if now - self.load_at > 1:
            self.load_at = now
            self.load += (self.busy() - self.load) * .1
            if not self.heating and self.load > .85 or self.heating and self.load < .6:
                self.heating = not self.heating
                if not self.heating and self.fig.mood == "heat":
                    self.fig.feel("idle")
                    self.disturb(now)
            if self.heating:
                self.tell(heat=clamp(.45 + (self.load - .6) * .9, .45, .75))
                if self.fig.mood in RESTING - {"heat"} and self.quiet() < NAP_AFTER:
                    self.fig.feel("heat")

    def fright(self, much: float, then: str = "idle", seconds: float = 0) -> None:
        self.tell(force=much)
        self.fig.feel("startle", seconds or (3.6 if much > .7 else .5 + much * 1.6), then)
        self.disturb(time.perf_counter())

    def watch_over(self, now: float) -> None:
        """Has the window in front stopped answering?"""
        if now - self.hung_at < .5:
            return
        self.hung_at, hwnd = now, self.known_front[0]
        bad = hwnd if hwnd and self.hung(hwnd) else 0
        if not bad:
            self.hung_was = 0
        elif bad != self.hung_was and self.fig.mood in RESTING | {"drum", "love"}:
            self.hung_was = bad
            self.fright(1.0, "warn")
            QTimer.singleShot(7600, lambda: self.fig.mood == "warn" and self.fig.feel("idle"))

    # --- holding on ----------------------------------------------------------------------------------
    def hold_on(self, dt: float, now: float, box, was) -> None:
        """The window he stands on moved: is it fast, or is it running out under him?"""
        if not box or not was or self.spot["how"] not in ("top", "thing"):
            return
        fast = math.hypot(box[0] + box[2] - was[0] - was[2], (box[1] - was[1]) * 2) / 2 / max(dt, .004)
        if fast > 420:
            self.held_on = now
            if self.fig.mood in RESTING | {"startle", "drum", "land"}:
                self.fig.feel("grip")
        elif self.spot["how"] == "top" and abs(box[2] - box[0] - was[2] + was[0]) > 1 and box[2] - self.spot["x"] < box[0] + self.size_ * .4 and self.fig.mood in RESTING | {"grip"}:
            self.tell(aim=(-1, .2))
            self.fig.feel("teeter", 1.5)
            self.disturb(now)

    def let_go(self, now: float) -> None:
        if self.fig.mood == "grip" and now - self.held_on > .3:
            self.fright(.05, seconds=.6)

    # --- one moment of it all ---------------------------------------------------------------------------
    def live(self, dt: float, now: float, at: tuple) -> None:
        self.notice(now, at)
        if self.play:
            try:
                self.play.send(dt)
            except StopIteration:
                self.stop()
        if self.pending_at and now - self.pending_at > 1.4:  # that program doesn't answer
            for number in list(self.asks):
                self.sensed(number, [])
            self.pending_at = 0.0
        self.let_go(now)
        still = self.mode == "stand" and not self.play and not self.grip and not self.home
        if still and self.to_check and not self.pending_at:  # he floats somewhere you did not choose: does he cover anything there?
            self.to_check = False
            self.ask_round("arrived")
        if still:
            if not self.talk.state:  # he stays with you while you talk to him
                self.reach_for(now)
                self.in_the_way(now, at)
            self.company(now)
            self.watch_over(now)
            self.warmth(now)
            self.settle_in(now)
            self.cinema(now)
        elif self.mode != "stand":
            self.disturb(now)
        self.low += ((1.0 if self.low_at else 0.0) - self.low) * min(1, dt * 14)
        if not self.low_at and 0 < self.low < .06:
            self.low = 0.0
            self.behind(0)
        hot = clamp((self.load - .6) * 2.25, 0, 1) if self.heating else 0.0
        self.hot += (max(hot, self.show_hot) - self.hot) * min(1, dt * 1.5)

    show_hot, to_check = 0.0, False

    def glowing(self, image: QImage) -> QImage:
        """Red-hot metal, hottest at the bottom. The colour is multiplied in, so silver turns red and not pink."""
        cold, h = image.copy(), image.height() / image.devicePixelRatio()
        feet = h * (1 - FOOT)
        red = QLinearGradient(0, feet, 0, feet - h / 1.5 * .95)
        for where, colour, much in ((0, (255, 74, 14), 1), (.4, (255, 92, 40), .8), (.8, (255, 170, 140), .3), (1, (255, 255, 255), 0)):
            red.setColorAt(where, QColor(*(round(mix(255, c, min(1, self.hot * 1.15) * much)) for c in colour)))
        p, box = QPainter(image), QRectF(0, 0, image.width() / image.devicePixelRatio(), h)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        p.fillRect(box, red)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.drawImage(box, cold, QRectF(0, 0, cold.width(), cold.height()))
        p.end()
        return image

    def picture(self, height: float) -> QImage:
        """He himself on a sheet of paper, for when he needs more than plain drawing."""
        k = self.devicePixelRatio()
        side = math.ceil(height * 1.5)
        image = QImage(math.ceil(side * k), math.ceil(side * k), QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(k)
        image.fill(0)
        p = QPainter(image)
        self.fig.paint(p, height, k, k)
        p.end()
        return self.glowing(image) if self.hot > .02 else image

    # --- his portal ------------------------------------------------------------------------------------------
    def draw_me(self, p: QPainter) -> None:
        """He himself on the sheet, any size."""
        m = self.me
        if m:
            h = self.size_ * m["s"]
            self.stamp(p, self.picture(h), m["x"], m["y"], h)

    @staticmethod
    def stamp(p: QPainter, image: QImage, x: float, y: float, h: float) -> None:
        side = math.ceil(h * 1.5)
        p.drawImage(QRectF(x - h * .75, y - h * 1.5 * (1 - FOOT), side, side), image, QRectF(0, 0, image.width(), image.height()))

    def draw_trip(self, p: QPainter, i: int) -> None:
        """Pool 0 or 1 (preview/bag-portal.js), and him in it: what is under the water is not seen, and the water closes round him."""
        j, s, a = self.trip, self.size_, self.screen_()
        if not j or not j["ends"][i]:
            return
        x, y = j["ends"][i]
        y -= self.pool_up(y) + .05 * s
        p.save()
        self.fig.trace(p, self.fig.ask("pool", i, x, y, max(4, min(x - a[0], a[2] - x) - 3)))
        p.restore()
        if not j["on"] or j["at"] != i:
            return
        p.setOpacity(1)
        if j["seen"]:
            image, side, line = self.picture(s), math.ceil(s * 1.5), s * 1.5 * (1 - FOOT) - (j["feet"] - y)
            if j["deep"] > -.1:  # the fire below lights him
                q, light = QPainter(image), QLinearGradient(0, line + 4, 0, line - .42 * s)
                light.setColorAt(0, QColor(255, 170, 76, round(127 * j["warm"])))
                light.setColorAt(1, QColor(255, 150, 60, 0))
                q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
                q.fillRect(QRectF(0, line - .45 * s, side, .6 * s), light)
                q.end()
            dry, belly = QPainterPath(), .37 * s
            dry.setFillRule(Qt.FillRule.WindingFill)
            dry.addRect(QRectF(x - 3 * s, y - 5 * s, 6 * s, 5 * s))
            dry.addEllipse(QPointF(x, y), belly, belly * .175)
            p.save()
            if j["deep"] > 0:
                p.setClipPath(dry)
            self.stamp(p, image, x, j["feet"], s)
            p.restore()
        p.save()
        self.fig.trace(p, self.fig.ask("water", x, y))
        p.restore()

    def pool_up(self, y: float) -> float:
        """At the very bottom of the screen the pool would be cut off: it opens a little higher."""
        return max(0.0, y + .17 * self.size_ - self.screen_()[3])

    def journey(self, goal=None, go: bool = True):
        """Down through a pool under his feet and up out of another one. goal() says where, also when that place moves; without it he only goes."""
        s, sheets, boxes = self.size_, (self.sheet, self.far_sheet), [None, None]
        ends = [(self.x_, self.y_) if go else None, goal() if goal else None]
        yield
        self.leaves = True
        while self.bag.full():  # his things go back in first
            yield
        if go:
            ends[0] = self.x_, self.y_
        times = self.fig.times
        self.fig.ask("journey", s, go, bool(goal))
        self.tell(aim=(-1 if goal and goal()[0] < self.x_ else 1, 0))
        j = self.trip = {"ends": ends, "at": 0 if go else 1, "on": go, "deep": 0.0, "seen": go, "warm": 0.0, "way": 0.0, "feet": self.y_}
        self.mode, shown = "trip", False
        while True:
            dt = yield
            t, at, on, deep, seen, over, way, warm, fresh = (float(v) for v in self.fig.ask("onward", dt).toString().split(","))
            if goal:
                ends[1] = goal()
            at, pose = int(at), self.fig.js.globalObject().property("pose").toString()
            x, y = ends[at]
            # near the bottom edge he hops up into the middle of his pool, and lands beside it
            up = self.pool_up(y) * (ease((t - times["OUT"]) / (times["LAND"] - times["OUT"])) * -1 + 1 if at else ease(t / times["TOUCH"]))
            feet = y - up + deep * s
            self.sway = (0.0, 0.0 if fresh or not on or not j["on"] else j["feet"] - feet)
            j.update(at=at, on=bool(on), deep=deep, seen=bool(seen), warm=warm, way=way, feet=feet)
            if pose == "land" and self.spot["how"] == "float":
                pose = "idle"
            if on and self.fig.mood != pose and not (pose == "land" and self.fig.mood == "idle"):
                self.fig.feel(pose, .34 if pose == "land" else 0)
            for i in (0, 1):
                if ends[i]:
                    ex, ey = ends[i]
                    box = ex - 1.4 * s, ey - 2.1 * s, ex + 1.4 * s, ey + .5 * s
                    if box != boxes[i]:
                        boxes[i] = box
                        sheets[i].spread(*box, lambda p, i=i: self.draw_trip(p, i))
                    else:
                        sheets[i].paint()
            self.ghost, shown = self.ghost or shown, True  # his own window goes once the sheet is really there
            if over:
                break
        if goal:
            self.x_, self.y_ = goal()
        self.mode, self.was, self.fresh, self.sway = "stand", None, False, (0.0, 0.0)
        self.place()
        if goal:
            self.ghost = False
            self.paint()
        self.trip = None

    def trip_out(self):
        yield from self.journey()

    def mouth_now(self) -> tuple:
        """The top of his pot. While he travels it is on its way to his new place, and his cards go with it."""
        x, y, j = self.x_, self.y_, self.trip
        if j and j["ends"][1]:
            (x1, y1), (x0, y0) = j["ends"][1], j["ends"][0] or j["ends"][1]
            x, y = mix(x0, x1, j["way"]), mix(y0, y1, j["way"])
        return x, y - .62 * self.size_

    def there(self) -> tuple:
        """Where his place is now, also when its window moves meanwhile."""
        box = self.host(self.front())
        return self.where(self.spot, box) if box or not self.spot["host"] else (self.x_, self.y_)

    # --- films and calling him ----------------------------------------------------------------------------------
    def cinema(self, now: float) -> None:
        """A film or a game fills the screen: he leaves. Called back, he stays until you are done with him."""
        if not self.film(self.known_front):
            self.film_from, self.visit = None, 0.0
            return
        self.film_from = self.film_from or now
        if self.visit:
            if now - max(self.visit, self.touched) > 20 and not self.bag.in_use():
                self.run(self.leave_film())
        elif now - self.film_from > 1.5 and self.fig.mood in RESTING | {"land", "rack"}:
            self.run(self.leave_film())

    def leave_film(self):
        self.visit = 0.0
        self.bag.all_in()
        yield from self.trip_out()
        self.absent, self.film_seen = True, 0
        self.vanish()
        self.peek.start()

    def film_over(self) -> None:
        """While he is away: is the film still on?"""
        self.film_seen = 0 if self.film(self.front()) else self.film_seen + 1
        if self.film_seen >= 2:
            self.return_()

    def return_(self, visit: bool = False) -> None:
        self.peek.stop()
        self.absent, self.film_from = False, None
        self.known_front = self.front()
        self.settle(self.known_front)
        self.visit = time.perf_counter() if visit else 0.0
        self.come(("ask", 3) if visit else None)

    def come(self, then=None) -> None:
        """Out of the portal to where he belongs."""
        self.ghost = True
        self.appear()
        self.run(self.coming(then), unseen=True)

    def coming(self, then):
        yield from self.journey(self.there, go=False)
        self.disturb(time.perf_counter())
        self.to_check = self.spot["how"] == "float"
        if then:
            self.fig.feel(*then)

    def leaving(self):
        yield from self.trip_out()
        if self.home:
            self.vanish()

    def parting(self):
        """You close him: a salute, hands and feet in, steam, and off the top of the screen. Only when the last of it has gone does the program end."""
        yield
        s, u, a, shake = self.size_, self.size_ / 60, self.screen_(), lambda: random.random() - .5
        steam = Steam()
        self.fig.feel("salute", .9)
        yield from self.unhurried(.75)
        while self.bag.full():  # his things go back in first
            yield
        x, y = self.x_, self.y_
        floor = y + 2  # the steam spreads along what he stands on, and in the air as if there were something
        self.mode, self.leaves = "trip", True
        self.sheet.spread(max(a[0], x - 270 * u), a[1], min(a[2], x + 270 * u), min(a[3], y + 60 * u), steam.draw)
        self.sheet.behind()

        def side() -> int:
            return random.choice((-1, 1))

        def simmer(q: float) -> None:
            d = side()
            steam.puff(x + d * 9 * u, y - 4 * u, d * (50 + 120 * q * random.random()) * u, 30 * u, (5 + 5 * q) * u, 34 * u, .5 + .5 * random.random(), .5 + .4 * q, 1.6, 34 * u, floor)

        def jet(moved: float) -> None:
            steam.puff(self.x_ + shake() * 7 * u, min(floor, self.y_ + 2 + random.random() * moved), shake() * 34 * u, (60 + 60 * random.random()) * u, (7 + 4 * random.random()) * u, 30 * u, .8 + .7 * random.random(), .85, 2.4, 12 * u, floor)

        def blast() -> None:
            d = side()
            steam.puff(x + d * 10 * u, y, d * (150 + 190 * random.random()) * u, -10 * u, 9 * u, 44 * u, .7 + .6 * random.random(), .8, 2.6, 16 * u, floor)

        t = 0.0
        self.fig.feel("pot", 3)
        while t < .95:
            dt = yield
            t += dt
            q = min(1.0, t / .95)
            self.x_, self.y_ = x + shake() * 2.4 * q * u, y + shake() * 1.4 * q * u
            steam.every(mix(.05, .014, q), dt, lambda: simmer(q))
            steam.step(dt)
            self.sheet.paint()
        t = v = 0.0
        while self.y_ > a[1] - 1.5 * s:
            dt = yield
            t += dt
            v += dt * (900 + 3200 * t) * u
            self.x_, self.y_ = x + 1.4 * math.sin(t * 60) * (1 - min(1, t * 2)), self.y_ - v * dt
            steam.every(.0075, dt, lambda: jet(v * dt))
            if t < .22:
                for _ in range(round(dt / .006)):
                    blast()
            steam.step(dt)
            self.sheet.paint()
        while steam.puffs:
            steam.step((yield))
            self.sheet.paint()
        self.vanish()
        QTimer.singleShot(0, lambda: self.closing and self.end())

    def returning(self):
        """Called back while he leaves: he drops down to his place from wherever he is, and waves."""
        yield
        (x, y), s, (x1, y1) = (self.x_, self.y_), self.size_, self.there()
        y = max(y, self.screen_()[1] - 1.5 * s)
        far = math.hypot(x1 - x, y1 - y)
        if far > 6:
            self.mode = "trip"
            self.fig.feel("fall")
            t, long = 0.0, clamp(.2 + far / 1500, .25, .8)
            while t < long:
                t += yield
                x1, y1 = self.there()
                q = min(1.0, t / long)
                self.x_, self.y_ = mix(x, x1, ease(q)), mix(y, y1, q * q if self.spot["how"] != "float" else ease(q))
            self.mode = "stand"
            if self.spot["how"] != "float":
                self.fig.feel("land", .34)
                yield from wait(.34)
        self.x_, self.y_ = self.there()
        self.fig.feel("wave", 1.6)

    # --- knocking, cards, light -------------------------------------------------------------------------------------
    def draw_big(self, p: QPainter) -> None:
        if self.beam:
            air.dim(p, QRectF(*self.beam["screen"]), QRectF(*self.beam["hole"]), self.beam["a"])
        self.draw_me(p)
        if self.beam:
            air.beams(p, QRectF(*self.beam["hole"]), (self.x_, self.y_ - .47 * self.size_), self.size_, self.beam["a"])
        for x, y, size, t in self.knocks:
            air.rings(p, x, y, size, t / .6)

    def knock(self, level: int = 2):
        """1 holds up his hand, 2 knocks softly, 3 comes closer."""
        s, x, y = self.size_, self.x_, self.y_
        small = set(self.fig.images)
        for size in (1.3, 2.1)[:max(0, level - 1)]:
            self.fig.soon(s * size, self.devicePixelRatio())
        yield
        self.aim(x, y)
        self.fig.feel("raise")
        yield from self.unhurried(1.8)
        for size, times in ((1.3, 2), (2.1, 3))[:max(0, level - 1)]:
            if self.hurry:
                break
            a = self.screen_()
            self.sheet.spread(max(a[0], x - 2.4 * s), max(a[1] - 40, y - 3.4 * s), min(a[2], x + 2.4 * s), min(a[3] + 40, y + s), self.draw_big)
            yield
            was = self.me["s"] if self.me else 1.0
            self.me = {"x": x, "y": y, "s": was}
            self.sheet.paint()
            self.ghost = True
            yield from over(.3, lambda q: (self.me.update(s=mix(was, size, ease(q)), y=y - .3 * s * math.sin(q * math.pi)), self.sheet.paint()))
            self.tell(knocks=times)
            self.fig.feel("knock")
            hits, t = [.07 + i * .192 for i in range(times)], 0.0
            while t < 1.7 and not self.hurry:
                dt = yield
                t += dt
                self.knocks = [(*n[:3], n[3] + dt) for n in self.knocks if n[3] + dt < .6]
                while hits and t > hits[0]:
                    hits.pop(0)
                    self.knocks.append((x + .21 * s * size, y - .35 * s * size, s * size, 0.0))
                self.sheet.paint()
        if self.me:
            was = self.me["s"]
            self.fig.feel("idle")
            yield from over(.25, lambda q: (self.me.update(s=mix(was, 1, ease(q))), self.sheet.paint()))
        for i in set(self.fig.images) - small:  # the large pictures are 20 MB and seldom needed
            del self.fig.images[i]
        self.fig.feel("idle")

    def shine(self, seconds: float = 10):
        """A strip of light that follows your pointer; the rest of the screen goes quiet."""
        a = self.screen_()
        self.beam = {"screen": (a[0], a[1], a[2] - a[0], a[3] - a[1]), "hole": (0, 0, 10, 10), "a": 0.0}
        yield
        at = [*self.pointer()]
        self.fig.feel("shine")
        t, last = 0.0, None
        while t < seconds:
            dt = yield
            t = max(t + dt, seconds - .4 if self.hurry else 0)
            to = self.pointer()
            for i in (0, 1):
                at[i] += (to[i] - at[i]) * min(1, dt * 14)
            self.aim(*at)
            wide = 560
            self.beam.update(hole=(clamp(at[0] - wide / 2, a[0] + 8, a[2] - wide - 8), clamp(at[1] - 21, a[1] + 8, a[3] - 50), wide, 42), a=min(1, t / .5, (seconds - t) / .4))
            if self.sheet.draw is None:
                self.me = {"x": self.x_, "y": self.y_, "s": 1.0}
                self.sheet.spread(*a, self.draw_big)
                self.ghost = True
            now = tuple(round(v * 2) for v in (*at, self.beam["a"] * 40))
            self.me.update(x=self.x_, y=self.y_)
            if now != last or int(t * 60) % 4 == 0:
                last = now
                self.sheet.paint()
        self.fig.feel("idle")

    # --- to look at from his menu ----------------------------------------------------------------------------------------
    def show_off(self, what: str) -> None:
        self.stop()
        self.disturb(time.perf_counter())
        if what == "portal":
            def both_ways():
                yield from self.trip_out()
                self.sheet.fold()
                yield from wait(.7)
                yield from self.journey(self.there, go=False)
            self.run(both_ways())
        elif what in ("small", "big"):
            self.fright(.22 if what == "small" else 1.0)
        elif what == "hot":
            def warm_up():
                yield
                self.tell(heat=.35)
                self.fig.feel("heat")
                def up(q):
                    self.tell(heat=mix(.35, .8, q))
                    self.show_hot = .5 * q
                yield from self.unhurried(5, up)
                yield from self.unhurried(1.5)
                self.show_hot = 0.0
                self.fig.feel("done", 2)
            self.run(warm_up())
        elif what == "knock":
            self.run(self.knock(3))
        elif what == "card":
            self.bag.say("This is how I tell you something", "When there is more than one, scroll on me to go through them.", [("Got it", lambda m: m.put())], reply=True)
        elif what == "light":
            self.run(self.shine())
        else:
            self.tell(aim=(-1, .1))
            self.fig.feel(what, 5)
