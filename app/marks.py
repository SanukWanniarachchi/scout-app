"""What he points at: a thin line round a thing, or a plain marker over words, on the glass in front of everything. Clicks go straight through.

Several at once have numbers, the same as on his card, and a number can be clicked. While the page may be scrolled its own picture is
drawn along with the marks, in one and the same frame, so they can't lag behind the words. At rest nothing is drawn over the page."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen

from cards import font
from look import MAIN, ON, TINY

AMBER = QColor(226, 178, 84)
SMALL = 9.5  # half as wide as a number


def as_image(shot) -> QImage:
    """A live picture of a window, without copying it."""
    high, wide = shot.pixels.shape[:2]
    one = QImage(shot.pixels.data, wide, high, wide * 4, QImage.Format.Format_RGB32)
    one.keep = shot.pixels
    return one


class Marks:
    def __init__(self, air) -> None:
        self.air, self.boxes, self.now, self.words, self.op, self.want = air, [], [], False, 0.0, 0.0
        self.last, self.hush = None, False  # hush: out of sight for a moment, while the page moves
        self.pins, self.q, self.hot, self.warm, self.view, self.shot, self.picture, self.lies = {}, {}, None, {}, None, None, None, False
        self.tapped = lambda key: None
        self.before = {}  # how far from the start of its line each sentence begins: its number stands in front of the line, not on a word
        self.keys = type(air)(self.press)  # the numbers again, not to be seen: here they can be clicked
        self.pressed = self.spots = None
        self.edge = 0.0  # where the screen begins
        self.painted: dict = {}  # numbers, for the graphics card

    def ring(self, box: tuple | None) -> None:
        """Round one thing. It slides there from the one before."""
        if not box:
            return self.off()
        if self.view is not None:
            self.gone()
        self.boxes = [tuple(box)]
        if self.words or self.op < .05 or len(self.now) != 1:
            self.now = [tuple(box)]
        self.words, self.want = False, 1.0

    def mark(self, boxes: list) -> None:
        """Over these lines of words."""
        if not boxes:
            return self.off()
        self.boxes = self.now = [tuple(b) for b in boxes]
        self.words, self.want, self.op = True, 1.0, 0.0

    def off(self) -> None:
        self.want = 0.0
        self.pins = {}

    # --- several at once, wherever they are now -------------------------------------------------------------
    def pin(self, pins: dict, view: tuple, shot=None, moving: bool = False) -> None:
        """pins: key: (number or 0, is it words, its lines as left, top, right, bottom). view: the page. shot: the page's picture
        to draw with them, (the picture, where it lies). All in his own screen units. moving: nobody can say where they are now."""
        if self.view is None:
            self.q, self.op, self.boxes, self.now = {}, 0.0, [], []
        self.pins, self.view, self.shot, self.want = pins, view, shot, 0.0 if moving else 1.0
        self.boxes = [b for _, _, rows in pins.values() for b in rows]

    def for_card(self, k: float):
        """For the graphics card, which draws them while the page moves, in a thread of its own: gives look(view, rows), both in real dots."""
        kinds, before, edge = {key: (n, words) for key, (n, words, _) in self.pins.items()}, dict(self.before), self.edge
        warm, numbers = {key: round(self.warm.get(key, 0.0), 2) for key in kinds}, {}
        if self.op < .95 or any(self.q.get(key, 0) < 1 for key, (_, _, rows) in self.pins.items() if rows):
            return None  # they are only just appearing: that he draws himself
        for key, (n, _) in kinds.items():
            if n:
                how = n, warm[key] > .5, k
                if how not in self.painted:
                    self.painted[how] = self.number_picture(*how)
                numbers[key] = self.painted[how]

        def look(view, rows):
            if any(lines and key not in kinds for key, lines in rows.items()):
                return None
            pins = {key: (*kinds[key], [(a / k, b / k, (a + c) / k, (b + d) / k) for a, b, c, d in rows.get(key, ())]) for key in kinds}
            v = view[0] / k, view[1] / k, (view[0] + view[2]) / k, (view[1] + view[3]) / k
            at = {key: spot for key in numbers if (spot := self.number_at(key, pins, v, before, edge))}
            return [(kinds[key][1], [(a, b, a + c, b + d) for a, b, c, d in rows[key]], warm[key]) for key in kinds if rows.get(key)], [(key, numbers[key], x * k, y * k) for key, (x, y) in at.items()], k
        return look

    @staticmethod
    def number_picture(n: int, chosen: bool, k: float) -> tuple:
        side = 2 * math.ceil((SMALL + 2) * k)
        one = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
        one.fill(0)
        p = QPainter(one)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(side / 2, side / 2)
        p.scale(k, k)
        Marks.draw_number(p, (0, 0), n, chosen)
        p.end()
        return bytes(one.constBits().asarray(one.sizeInBytes())), side, side, one.bytesPerLine()

    @staticmethod
    def draw_number(p, at: tuple, n: int, chosen: bool) -> None:
        p.setPen(QPen(QColor(255, 255, 255, 150), 1))
        p.setBrush(QColor(MAIN) if chosen else QColor(27, 30, 35))
        p.drawEllipse(QPointF(*at), SMALL, SMALL)
        p.setFont(font(TINY, font(TINY).Weight.DemiBold))
        p.setPen(QColor(ON) if chosen else QColor(255, 255, 255))
        p.drawText(QRectF(at[0] - 12, at[1] - 10.5, 24, 20), Qt.AlignmentFlag.AlignCenter, str(n))

    def number_at(self, key, pins=None, view=None, before=None, edge=None) -> tuple | None:
        pins, v, before, edge = self.pins if pins is None else pins, view or self.view, self.before if before is None else before, self.edge if edge is None else edge
        n, words, rows = pins[key]
        if not n or not rows:
            return None
        a, b, c, d = rows[0]
        if not (a < v[2] and c > v[0] and v[1] <= (b + d) / 2 <= v[3]):  # outside the page: no number either
            return None
        if words:
            line = a - before.get(key, 0)
            low = v[0] + SMALL + 1
            if line - v[0] < 2 * SMALL + 3:  # the words begin at the very edge of the page: outside it, never on the first letters
                low = edge + SMALL + 1
            x, y = max(low, line - SMALL - 6), (b + d) / 2
            if x + SMALL > line + 2:  # and no room outside either: on the line above it
                return x, b - SMALL * .7
            for other, (m, _, lines) in pins.items():  # two in one line: side by side
                if other == key:
                    break
                if m and lines and abs((lines[0][1] + lines[0][3]) / 2 - y) < SMALL and abs(lines[0][0] - before.get(other, 0) - a + before.get(key, 0)) < 2 * SMALL:
                    x -= 2 * SMALL + 3
            return max(low, x), y
        return (max(v[0] + SMALL + 1, a), max(v[1] + SMALL + 1, b))

    def press(self, what: str, x: float, y: float) -> None:
        hit = next((k for k, (a, b) in (self.spots or {}).items() if math.hypot(a - x, b - y) < SMALL + 3), None)
        if what == "press":
            self.pressed = hit
        elif what == "release" and hit is not None and hit == self.pressed:
            self.tapped(hit)

    def draw_keys(self, p) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 1))
        for x, y in (self.spots or {}).values():
            p.drawEllipse(QPointF(x, y), SMALL + 1, SMALL + 1)

    def step_pins(self, dt: float) -> None:
        late = 0
        for key, (_, _, rows) in self.pins.items():
            if rows and self.want:
                q = self.q.get(key, -.1 * late)
                self.q[key] = min(1.0, q + dt / .3)
                late += q < 0 or key not in self.q
            to = float(key == self.hot)
            was = self.warm.get(key, 0.0)
            self.warm[key] = to if abs(to - was) < .02 else was + (to - was) * (1 - math.exp(-dt * 14))
        self.op = max(0.0, min(1.0, self.op + (1 if self.want else -1) * dt / (.14 if self.want else .1)))
        if self.op <= 0 and not self.want and not self.pins:
            return self.gone()
        if self.shot and self.shot[0] is not self.picture:
            self.picture = self.shot[0]
        state = (round(self.op, 2), repr(self.pins), repr(self.q), tuple(round(v, 2) for v in self.warm.values()), self.view, id(self.picture) if self.shot else 0)
        if state != self.last:
            self.last, v = state, self.view
            now = self.places()
            self.air.spread(max(self.edge, v[0] - 28), v[1] - 14, v[2] + 14, v[3] + 14, self.draw_pins, None if self.shot or self.drawn is None else dict.fromkeys([*self.drawn, *now]))
            self.drawn = None if self.shot else now
            if not self.lies:
                self.lies = True
                self.air.behind()
        at = {k: spot for k in self.pins if (spot := self.number_at(k))} if not self.shot and self.op > .9 else {}
        if at != self.spots:
            self.spots = at
            if at:
                self.keys.spread(min(x for x, _ in at.values()) - 14, min(y for _, y in at.values()) - 14, max(x for x, _ in at.values()) + 14, max(y for _, y in at.values()) + 14, self.draw_keys)
                self.keys.behind()
            else:
                self.keys.fold()

    def places(self) -> list:
        """Where the marks and their numbers are, with room for their edges."""
        out = [(a - 8, b - 8, c + 8, d + 8) for _, _, rows in self.pins.values() for a, b, c, d in rows or ()]
        return out + [(x - 14, y - 14, x + 14, y + 14) for x, y in filter(None, map(self.number_at, self.pins))]

    drawn = None  # where they were in the last picture; None: draw all of it

    def gone(self) -> None:
        self.drawn = None
        self.view = self.shot = self.picture = self.last = self.spots = None
        self.q, self.warm, self.hot, self.lies, self.now = {}, {}, None, False, []
        self.keys.fold()
        self.air.fold()

    def draw_pins(self, p) -> None:
        if self.shot:  # the picture is drawn dot for dot
            shot, left, top, k = self.shot
            v = self.view
            part = QRectF(v[0] * k - left, v[1] * k - top, (v[2] - v[0]) * k, (v[3] - v[1]) * k)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawImage(QRectF(*v[:2], v[2] - v[0], v[3] - v[1]), shot, part)
        p.save()
        p.setClipRect(QRectF(self.view[0], self.view[1], self.view[2] - self.view[0], self.view[3] - self.view[1]), Qt.ClipOperation.IntersectClip)
        for key, (_, words, rows) in self.pins.items():
            q, warm = max(0.0, self.q.get(key, 0.0)), self.warm.get(key, 0.0)
            if q <= 0 or not rows:
                continue
            p.setOpacity(self.op if words else self.op * q)
            if words:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(236, 178, 60, round(74 + 20 * warm)))
                far = q * sum(c - a for a, _, c, _ in rows)  # it runs along the words, line by line
                for a, b, c, d in rows:
                    if far > 0:
                        p.drawRoundedRect(QRectF(a - 1.5, b - 1, min(c - a, far) + 3, d - b + 2), 3, 3)
                        if warm > 0:  # the one you chose has a line under it; more colour would drown the words
                            p.fillRect(QRectF(a - 1.5, d + .5, (min(c - a, far) + 3) * warm, 2), QColor(214, 150, 30))
                    far -= c - a
            else:
                self.line_round(p, rows[0], 3, warm)
        p.restore()
        for key, (n, words, rows) in self.pins.items():
            if (at := self.number_at(key)) and (q := max(0.0, self.q.get(key, 0.0))) > 0:
                warm = self.warm.get(key, 0.0)
                p.setOpacity(self.op * q)
                self.draw_number(p, at, n, warm > .5)
        p.setOpacity(1)

    @staticmethod
    def line_round(p, box: tuple, more: float, warm: float = 0) -> None:
        a, b, c, d = box
        p.setBrush(QColor(236, 178, 60, round(26 + 34 * warm)) if more < 4 else Qt.BrushStyle.NoBrush)
        for colour, wide in ((QColor(20, 20, 24, 150), 4.0), (AMBER, 2.0)):  # the dark edge keeps it clear on a light page
            p.setPen(QPen(colour, wide))
            p.drawRoundedRect(QRectF(a - more, b - more, c - a + 2 * more, d - b + 2 * more), 6, 6)
            p.setBrush(Qt.BrushStyle.NoBrush)

    @property
    def on(self) -> bool:
        return self.op > 0 or self.want > 0

    def step(self, dt: float) -> None:
        if self.view is not None:
            return self.step_pins(dt)
        if not self.on:
            return
        ease = 1 - math.exp(-dt * 13)
        self.op = max(0.0, min(1.0, self.op + (1 if self.want and not self.hush else -1) * dt / (.1 if self.hush else .22)))
        self.now = [tuple(a + (b - a) * ease if abs(b - a) > .3 else b for a, b in zip(n, t)) for n, t in zip(self.now, self.boxes)]
        if self.op <= 0 and not self.want:
            self.now, self.last = [], None
            return self.air.fold()
        state = (round(self.op, 2), tuple(self.now))
        if state != self.last:  # nothing is drawn while nothing changes
            self.last = state
            self.air.spread(min(b[0] for b in self.now) - 8, min(b[1] for b in self.now) - 8, max(b[2] for b in self.now) + 8, max(b[3] for b in self.now) + 8, self.draw)

    def draw(self, p) -> None:
        p.setOpacity(self.op)
        for a, b, c, d in self.now:
            if self.words:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(226, 178, 84, 82))
                p.drawRoundedRect(QRectF(a - 1.5, b - 1, c - a + 3, d - b + 2), 3, 3)
            else:
                self.line_round(p, (a, b, c, d), 4)
        p.setOpacity(1)
