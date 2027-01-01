"""The light from his eyes: the screen goes quiet, and only the one part he talks about stays bright. It glides from part to part.

It lies on a sheet of its own, over the pages and under him and his cards, and clicks fall through it. Where it shines is told in his own
screen units. While the page under it moves it goes out, and it comes back when the page rests: a light that lags behind points at the wrong thing."""

from __future__ import annotations


from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QRegion

import air
from life import clamp, mix

IN, OUT, HUSH = .34, .26, .1  # seconds: it comes on, it goes off, it is gone because the page moves
ROOM = 9  # the edge that gets softer round the bright part


def in_the_beam(box: tuple, a: tuple, b: tuple) -> bool:
    """Does the line from a to b go through this box?"""
    low, top = 0.0, 1.0
    for i in (0, 1):
        way = b[i] - a[i]
        if abs(way) < 1e-6:
            if not box[i] <= a[i] <= box[i + 2]:
                return False
            continue
        one, two = sorted(((box[i] - a[i]) / way, (box[i + 2] - a[i]) / way))
        low, top = max(low, one), min(top, two)
    return low < top


def glide(q: float) -> float:
    """Sets out softly and arrives softly."""
    return q * q * q * (q * (6 * q - 15) + 10)


class Light:
    def __init__(self, him) -> None:
        self.him, self.sheet = him, type(him.sheet)()
        self.a, self.want, self.fast = 0.0, 0.0, OUT  # how bright it is now, and how bright it should be
        self.hole, self.to = None, None  # the bright part now, and where it goes
        self.start, self.q, self.long = None, 1.0, .4
        self.toward = None  # the middle of all he is going to show: his card keeps out of the way to it
        self.eye, self.last, self.lies, self.was = (0.0, 0.0), None, False, None

    @property
    def on(self) -> bool:
        return self.a > 0 or self.want > 0

    def shine(self, box: tuple) -> None:
        """On this place: left, top, right, bottom."""
        box = self.within(box)
        if not self.on or self.hole is None:  # it comes out of his eyes
            x, y = self.from_()
            mid = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            near = mix(x, mid[0], .45), mix(y, mid[1], .45)
            self.hole = near[0] - 12, near[1] - 8, near[0] + 12, near[1] + 8
            self.to = None
        self.want = 1.0
        if self.to and self.a > 0 and max(abs(a - b) for a, b in zip(self.to, box)) < 1.5:
            return
        far = max(abs(a - b) for a, b in zip(self.hole, box))
        self.start, self.to, self.q, self.long = self.hole, box, 0.0, clamp(.26 + far / 1500, .3, .7)

    def off(self, fast: bool = False) -> None:
        self.want, self.fast = 0.0, HUSH if fast else OUT

    def within(self, box: tuple) -> tuple:
        a = self.him.screen_()
        left, top = clamp(box[0], a[0] + 4, a[2] - 24), clamp(box[1], a[1] + 4, a[3] - 20)
        return left, top, clamp(box[2], left + 20, a[2] - 4), clamp(box[3], top + 16, a[3] - 4)

    def from_(self) -> tuple:
        return self.him.x_, self.him.y_ - .47 * self.him.size_

    def step(self, dt: float) -> None:
        """Every picture."""
        if not self.on:
            if self.lies:
                self.gone()
            return
        self.a = clamp(self.a + (dt / IN if self.want else -dt / self.fast), 0.0, 1.0)
        if not self.a and not self.want:
            return self.gone()
        if self.q < 1:
            self.q = min(1.0, self.q + dt / self.long)
            e = glide(self.q)
            self.hole = tuple(mix(a, b, e) for a, b in zip(self.start, self.to))
        self.eye = self.from_()
        state = round(self.a, 3), self.cards(), tuple(round(v, 1) for v in self.hole), tuple(round(v, 1) for v in self.eye)
        if state == self.last:
            return
        now, some = self.touched(), None
        if self.last and self.last[:2] == state[:2] and self.was:  # only the light has moved: the quiet part stays as it is
            some = [self.was, now]
            some = [(min(b[0] for b in some), min(b[1] for b in some), max(b[2] for b in some), max(b[3] for b in some))]
        self.last, self.was = state, now
        self.sheet.spread(*self.him.screen_(), self.draw, some)
        if not self.lies:
            self.lies = True
            self.sheet.behind()

    def touched(self) -> tuple:
        """All that the light and its bright part cover."""
        (x, y), h, s = self.eye, self.hole, self.him.size_ * .1
        return min(x - s, h[0]) - ROOM - 3, min(y, h[1]) - ROOM - 3, max(x + s, h[2]) + ROOM + 3, max(y, h[3]) + ROOM + 3

    def draw(self, p) -> None:
        a = self.him.screen_()
        air.dim(p, QRectF(a[0], a[1], a[2] - a[0], a[3] - a[1]), self.box(), self.a)
        if cards := self.cards():  # you would see it through their glass, across the words
            free = QRegion(*(int(v) for v in (a[0], a[1], a[2] - a[0], a[3] - a[1])))
            for b in cards:
                free -= QRegion(b[0] + 3, b[1] + 3, b[2] - b[0] - 6, b[3] - b[1] - 6)
            p.setClipRegion(free, Qt.ClipOperation.IntersectClip)
        air.beams(p, self.box(), self.eye, self.him.size_, self.a)

    def cards(self) -> tuple:
        """Where his card and its choices are now."""
        m = getattr(self.him, "talk", None) and self.him.talk.cur
        if not m or not m.out or self.him.talk.frame.p.x < .5:
            return ()
        return tuple(tuple(round(v) for v in b) for b in (m.box, *(c.box for c in m.chips if not c.off and c.p.x > .5)))

    def box(self) -> QRectF:
        return QRectF(QPointF(*self.hole[:2]), QPointF(*self.hole[2:]))

    def on_him(self, p, side: float, feet: float) -> None:
        """The part of the light that lies over his own helmet: it is drawn in his window, only where he is. feet: how far down in it he stands."""
        if self.a <= 0 or not self.hole:
            return
        p.save()
        p.setCompositionMode(p.CompositionMode.CompositionMode_SourceAtop)
        p.translate(side / 2 - self.him.x_, feet - self.him.y_)
        air.beams(p, self.box(), self.from_(), self.him.size_, self.a)
        p.restore()

    def gone(self) -> None:
        self.a, self.want, self.hole, self.to, self.last, self.lies, self.was, self.q = 0.0, 0.0, None, None, None, False, None, 1.0
        self.sheet.fold()
