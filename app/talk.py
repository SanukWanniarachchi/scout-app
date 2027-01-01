"""What Kettle says to you and what you say to him: his card with its choices in a row under it, listening, and typing.

The look is that of preview/together.html, the way through his cards that of preview/cycle.html. One rule keeps it tidy: only one
thing stands round him at a time, his bag, his words or the typing box. The others wait in his pot, and nothing is lost.
- There is one card, the frame. Every message is drawn in it. Going to another one, the frame grows or shrinks to its size and only
  the words change. The corner next to him stays where it is, so a large and a small one stand on the same spot.
- What you ask for or do gets its answer in front. What he says by himself waits behind it.
- Scroll on him to go through the messages.
- He listens only after you press the Copilot key (talk_key.py). The words are made on this PC (voice.py) and are not kept."""

from __future__ import annotations

import ctypes
import math
import os
import re
import shutil
import threading
import time
import traceback
from ctypes import wintypes
from dataclasses import replace

from PyQt6.QtCore import QObject, QPointF, QRectF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QTextLayout, QTextOption
from PyQt6.QtWidgets import QLineEdit, QPushButton, QWidget

import apps
import cards
import claude
import find
import keep
import look
import mind
import selection
import shapes
from cards import GOLD, RIM, Glass, Spring, clamp, font, mix
from look import BODY, CARD, DIM, DOWN, EDGE, HELD, LINE, LIT, MAIN, ON, PRESS, SMALL, TEXT, TINY, TITLE
from hearing import Hearing
from light import in_the_beam
from meant import called, fitting, name_words
from memory import Memory, tidy
from skills import Skills
from talk_key import TalkKey
from settings import Panel
from words import Ask, understood

WIDE, ROOMY, LONG = 320, (356, 396, 436, 476), 164  # how wide a message is; what it may grow to when its words are higher than LONG
POINTS, CHIP = 380, 236  # how wide a card with points that unfold is, and at most a choice
NEAR, SIDE, OVER = 46, 54, 30  # from his middle to his card; that and a little air on the other side; what the edges of waiting cards take above it
OUT, IN = .085, .15  # how long the words of one card take to go, and then those of the next to come; the same when only what is on it changes
POSE = {"listening": "listen", "typing": "read", "thinking": "think"}
CALM = {"idle", "ledge", "polish", "doze", "heat", "rack", "present", "land"}
user32 = ctypes.WinDLL("user32")
BOLD = QFont.Weight.DemiBold


def flow(text: str, f: QFont, room: float) -> tuple[QTextLayout, float, float]:
    """Words in lines, how wide they really are, and how high."""
    lay, how, high, wide = QTextLayout(text.replace("\n", "\u2028"), f), QTextOption(), 0.0, 0.0
    how.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    lay.setTextOption(how)
    lay.beginLayout()
    while (line := lay.createLine()).isValid():
        line.setLineWidth(room)
        line.setPosition(QPointF(0, high))
        high, wide = high + line.height() + 1, max(wide, line.naturalTextWidth())
    lay.endLayout()
    if lay.lineCount() > 1 and (less := shapes.company(lay, room)) < room:  # the last word is not alone
        return flow(text, f, less)
    return lay, math.ceil(wide) + 1, math.ceil(high)


def chip_wide(name: str, main: bool, pic: bool) -> int:
    """How wide a choice is when none of its words are cut."""
    wide = QFontMetricsF(font(BODY, BOLD if main else QFont.Weight.Normal)).horizontalAdvance
    return math.ceil(max(wide(name), wide("Copied") if name == "Copy" else 0)) + 28 + (27 if pic else 0)


ASK_FIRST = {"undo", "open", "name", "forget", "away", "shut", "back", "unpast", "closetab", "click", "tick", "pick", "type", "rewrite", "choosefile", "openall", "nameset"}  # what he never does on words he is not sure of


TOO_SOON = .15  # the second click of a double click never lands on the choice that comes up there next; a quick hand that knows what comes is not held back


class Chip(Glass):
    """One choice under his card. With the card it comes out of his pot and goes back in; when only the words change it comes and goes on the spot."""

    def __init__(self, talk, owner, name: str, do, thing=None, main: bool = False) -> None:
        super().__init__()
        self.talk, self.owner, self.name, self.do, self.main, self.p, self.off, self.born = talk, owner, name, do, main, Spring(0, *look.POP), False, talk.now
        self.sheet, self.said = thing and talk.bag.sheet(thing), cards.Turning("")  # said: what it says in place of its own words
        self.x_ = self.y_ = None
        self.gx, self.gy, self.placed, self.side, self.wide, self.most, self.down, self.near = Spring(0, *look.SLIDE), Spring(0, *look.SLIDE), False, 1, 0, 0, False, False  # gx, gy: where it is; it goes along with its card
        self.w = Spring(0, *look.GROW, cards.STEP)  # how wide it is now
        self.at, self.stays = 0, False  # the side it is on now; does it come or go on the spot?
        self.out, self.strong_, self.since = 0.0, 0.0, (0.0, 0.0, 0.0)  # how far it is out of his pot, how clearly you see it, and how that was when it last set out
        self.setAccessibleName(name)
        self.setToolTip(name)

    def natural(self) -> int:
        """How wide it is when none of its words are cut."""
        self.whole = self.whole or chip_wide(self.name, self.main, bool(self.sheet))
        return self.whole

    def become(self, name: str, do) -> None:
        """The same choice the other way round: "As a table" is "As a chart" now. It stays where it is, and its words make place."""
        self.said.was, self.said.now, self.said.t = self.words, "", 0.0
        self.name, self.do, self.whole, self.most, self.told = name, do, 0, 0, ""
        self.setAccessibleName(name)
        self.setToolTip(name)

    def tell(self, words: str, seconds: float = 1.8) -> None:
        """For a moment it says something else, such as Copied. It keeps its place and its width."""
        self.told, self.until = words, self.talk.now + seconds
        self.said.to(words)
        self.setAccessibleName(words)
        self.update()

    told, until = "", 0.0
    whole = 0
    up_at = -9.0  # when it began to come up

    def step(self, dt: float) -> None:
        if self.told and self.talk.now > self.until:
            self.told = ""
            self.said.to("")
            self.setAccessibleName(self.name)
        if self.said.step(dt):
            self.update()

    def measure(self, most: float) -> None:
        if most != self.most:
            self.most, f = most, font(BODY, BOLD if self.main else QFont.Weight.Normal)
            pic = 27 if self.sheet else 0
            self.wide = min(most, self.natural())
            self.wide = 2 * math.floor(self.wide / 2) if self.wide == most else self.wide + self.wide % 2
            self.words = cards.between(self.name, f, self.wide - 27 - pic)
            self.update()

    def draw(self, p: QPainter) -> None:
        w, h = self.full
        if self.main or self.near:
            p.fillRect(QRectF(0, 0, w, h), QColor((HELD if self.down else LIT if self.near else MAIN) if self.main else DOWN if self.down else PRESS))
        x = 0
        if self.sheet:
            p.drawImage(QRectF(12, 5.5, 19, 23), self.sheet)
            x = 39
        p.setFont(font(BODY, BOLD if self.main else QFont.Weight.Normal))
        p.setPen(QColor(ON if self.main else TEXT))
        p.setOpacity(p.opacity() * self.said.see)
        p.drawText(QRectF(x, 0, w - x, h - 1), Qt.AlignmentFlag.AlignVCenter if x else Qt.AlignmentFlag.AlignCenter, self.said.shown or self.words)

    def enterEvent(self, e) -> None:
        self.near = True
        self.update()

    def leaveEvent(self, e) -> None:
        self.near = self.down = False
        self.update()

    def mousePressEvent(self, e) -> None:
        self.down = e.button() == Qt.MouseButton.LeftButton and self.talk.now - self.up_at > TOO_SOON
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        self.update()
        if self.down and not self.off and self.p.to and self.rect().contains(e.position().toPoint()):
            self.down = False
            self.talk.safely(lambda: self.talk.skills.jobs.press(lambda: self.do(self.owner)), self.owner.said)

    def wheelEvent(self, e) -> None:
        self.talk.scroll(e)


class Point:
    """One line of a card that unfolds: its number, a few words, and what there is to say about it."""

    def __init__(self, head: str, say: str, room: float, n: int) -> None:
        self.head, self.n, self.q, self.on = head, n, Spring(0, *look.OPEN), None  # on: can it be seen on the page? None: he doesn't know yet, or there is no page
        self.top = flow(head, font(BODY, BOLD), room - 58)
        self.set_body(say, room)

    def set_body(self, say: str, room: float) -> None:
        self.say = say
        self.body = flow(say, font(BODY), room - 40) if say else None
        self.shut = max(32.0, self.top[2] + 12)
        self.more = self.body[2] + 9 if self.body else 0.0

    def high(self, now: bool = False) -> float:
        return self.shut + self.more * (clamp(self.q.x, 0, 1) if now else self.q.to)


class Message:
    """Something he says. say() gives the same message new words, put() sends it away. You see it in his one card, see Frame.

    It is as large as its words need. With points, each of them unfolds when you press it."""

    def __init__(self, talk, title: str, text: str = "", acts=(), life: float = 0, **more) -> None:
        self.talk, self.out, self.chips, self.pic, self.reply, self.at = talk, True, [], None, False, 0.0
        self.w, self.h, self.see = Spring(WIDE, *look.GROW, cards.STEP), Spring(40, *look.GROW, cards.STEP), 0.0  # see: how strongly its words are in the frame now
        self.fade, self.left, self.scroll, self.down, self.shown, self.t = 1.0, 0.0, 0.0, False, None, 0.0
        self.wide_, self.wide, self.high = POINTS, 0, 0
        self.points, self.open, self.over, self.pick, self.slide = [], -1, -1, None, None
        self.shape, self.big, self.own, self.seat, self.tail, self.top_at, self.taken, self.holds = None, False, [], None, 0.0, 0.0, None, None
        self.small, self.up, self.head, self.open_size = False, Spring(0, *look.GROW), (8.0, 40.0, 20.0), (0, 0, 0.0, 0.0)  # small: folded up, only its title is left. head: where that is, how wide and how high. open_size: how large it is when open
        self.held_open = 0, 0  # how large it has been while he works
        self.dots, self.waits, self.job = None, False, None  # job: the work it tells about. waits: he asked for a thing, and the next one you drop is the answer
        self.past, self.past_see, self.past_full = None, 0.0, (0, 0)  # what was on it a moment ago, as a picture that goes
        self.named, self.was_named, self.renamed = None, None, 1.0  # its shape and title, the title it had, and how far the one has taken the place of the other
        self.say(title, text, acts, life, **more)
        self.w.jump(self.wide)
        self.h.jump(self.high)

    # --- the card it is on -----------------------------------------------------------------------------
    @property
    def full(self) -> tuple[float, float]:
        """How large it is now. Whole and even, so that its words stay sharp while the frame moves."""
        return 2.0 * round(self.w.x / 2), 2.0 * round(self.h.x / 2)

    @property
    def box(self) -> tuple:
        """Where it is now: left, top, right, bottom."""
        f = self.talk.frame
        return f.box if self is self.talk.cur or self.see > .5 else (f.box[0], f.box[1], f.box[0], f.box[1])

    def isVisible(self) -> bool:
        return self.see > .02 and self.talk.frame.isVisible()

    def underMouse(self) -> bool:
        """Do you point at it, by moving the pointer onto it? See Hand in cards.py."""
        return self is self.talk.cur and self.talk.hand.on == 0

    def update(self) -> None:
        if self.see > 0 or self is self.talk.cur:
            self.talk.frame.update()

    def setAccessibleName(self, words: str) -> None:
        self.called = words
        if self is self.talk.cur:
            self.talk.frame.setAccessibleName(words)

    def say(self, title: str, text: str = "", acts=(), life: float = 0, bar: bool = False, pic=None, said: str = "", reply: bool = False, mood: str = "", seconds: float = 1.4, points=(), pick=None, shape=None, big: bool = False) -> None:
        """points: (a few words, what there is to say) for each; pick(number or None): you unfolded that one.
        shape: a table, a chart and so on, see shapes.py. big: the title is one figure, drawn large."""
        if not self.out:
            return
        self.leave()
        self.small, self.held_open = False, (0, 0)
        tells = bool(reply and title and not bar)
        if tells:
            self.talk.skills.log.note("said", f"{title}{'. ' + text if mood == 'fail' else ''}")
            self.talk.skills.steps.noted(title, text, mood)
        self.title, self.text, self.acts, self.life, self.bar, self.said, self.mood, self.seconds = title, text, list(acts), life, bar, said, mood, seconds
        self.shape, self.big, self.own, self.seat = shape, big, list(acts), None  # own: its choices without those of the shape. seat: the room for which it was measured
        if shape:
            shape.near, self.acts, self.pic = None, [*shape.choices(self), *self.own], None
        if tells:
            self.talk.skills.offers.offered(self)
        self.pic, self.reply, self.scroll, self.fade = pic and self.talk.bag.sheet(pic), self.reply or reply, 0.0, 0.0
        self.fade = -OUT / .18 if self.past_see >= 1 else 0.0
        self.points = [Point(head, say, self.wide_ - 2 * EDGE, i + 1) for i, (head, say) in enumerate(points)]
        self.open, self.over, self.pick, self.slide = -1, -1, pick, None
        self.setAccessibleName(f"{title}. {self.all_words}")
        self.measure()
        here = [c for c in self.chips if not c.off]
        if here and [c.name for c in here] == [a[0] for a in self.acts]:
            for c, a in zip(here, self.acts):
                c.do = a[1]
        elif self.turning and len(here) == len(self.acts) and not any(c.sheet or a[2:] for c, a in zip(here, self.acts)):
            for c, a in zip(here, self.acts):
                if c.name == a[0]:
                    c.do = a[1]
                else:
                    c.become(a[0], a[1])
        else:
            self.fold()
        if reply:
            self.talk.front(self)
        if self is self.talk.cur:
            self.talk.act(mood, seconds)

    @property
    def all_words(self) -> str:
        return "\n".join(filter(None, (self.text, self.shape and self.shape.words(), *(f"{p.n}. {p.head}\n{p.say}" for p in self.points))))

    def line(self, text: str) -> None:
        """Only the small words change, without a new beginning."""
        if text != self.text:
            self.text = text
            self.measure()

    def both(self, title: str, text: str) -> None:
        """The same for all of its words: a clock that runs."""
        if (title, text) != (self.title, self.text):
            self.title, self.text = title, text
            self.measure()

    def roomy(self, left: float) -> float:
        """How wide: as narrow as looks good, and wider the more there is to read."""
        if self.points:
            return self.wide_
        most = min(ROOMY[-1], self.talk.space()[0])
        if not self.text or most <= WIDE or flow(self.text, font(BODY), WIDE - EDGE - left)[2] <= LONG:
            return WIDE
        for wide in ROOMY:
            if wide > most:
                break
            if flow(self.text, font(BODY), wide - EDGE - left)[2] <= wide * .6:
                return wide
        return most

    def measure(self) -> None:
        self.lay_out()
        self.open_size = self.wide, self.high, self.tail, self.span
        self.up.to = float(self.small)
        if self.small:
            _, wide, high = self.head
            self.wide, self.high, self.tail, self.span = min(self.wide, 2 * math.ceil((wide + 34) / 2)), max(46 if self.pic else 36, 2 * math.ceil((high + 19) / 2)), 0.0, 0.0
            self.update()

    # --- folded up, while you read and something came under it ------------------------------------------------
    def fold_up(self) -> None:
        """Only its title stays. What is on it stays as it is: how far it was scrolled, and which point was open."""
        self.small = True
        self.fold()
        self.unhover()
        self.measure()

    def open_up(self) -> None:
        self.small = False
        self.measure()

    def lay_out(self) -> None:
        """Where everything on it goes."""
        self.seat, self.head = self.talk.space(), None
        if self.shape:
            return self.measure_shape()
        left = EDGE + 35 if self.pic else EDGE
        room = self.roomy(left) - left - EDGE
        y, wide = self.top(left, room)
        self.wide, self.long = 0, None
        self.tail = self.row(self.chip_wides())[1]
        if self.text or self.points:
            lay, w, h = flow(self.text, font(BODY), room) if self.text else (None, 0, 0)
            self.gist = h + 6 if self.points and h else 0
            if self.points:
                w, h = room, self.gist + sum(p.high() for p in self.points)
            y, high = y + 3, min(h, max(60, 20 * math.floor((self.seat[1] - y - 14 - self.tail - (12 if self.bar else 0) - (14 if self.dots else 0)) / 20)))  # what doesn't fit on the screen scrolls
            self.long = lay, left, y, h, high
            self.head = self.head or (y, left + w, 20.0)  # without a title its first line is left
            self.scroll, y, wide = clamp(self.scroll, 0, h - high), y + high, max(wide, w + (8 if h > high else 0))
        if self.pic:
            y = max(y, 42.0)
        self.head = self.head or (8.0, left + wide, y)
        self.bar_at = y + 8
        if self.bar:
            y, wide = y + 12, max(wide, 170)
        self.dots_at = y + 9
        if self.dots:
            y += 14
        self.wide, self.high = 2 * math.ceil((min(wide, room) + left + EDGE) / 2), 2 * math.ceil((y + 12) / 2)
        if self.bar:  # he is at work and tells how far he is: his card may get larger for that, but it doesn't shrink and grow with every line
            self.held_open = self.wide, self.high = max(self.wide, min(self.held_open[0], 2 * int(self.seat[0] / 2))), max(self.high, self.held_open[1])
            self.bar_at, self.dots_at = self.high - 16 - (14 if self.dots else 0), self.high - 17
        _, self.tail, self.span = self.row(self.chip_wides())
        self.update()

    def top(self, left: float, room: float) -> tuple[float, float]:
        """Your question and the title, the same on every card. Gives where the rest begins, and how wide they are."""
        y, wide, self.parts = float(look.TOP), 0.0, []
        for text, title in ((self.said and f"“{self.said}”", False), (self.title, True)):
            if text:
                one = shapes.figure(text, room - 24) if title and self.big else shapes.Words(text, TITLE if title else SMALL, BOLD if title else shapes.PLAIN, room - 24, even=title, most=0 if title else 2)
                self.parts.append((one, left, y, TEXT if title else DIM))
                if title:
                    self.head = y, left + one.wide, one.high
                    if self.named and self.shape and self.named[0] is self.shape and self.named[1].text != text and self.see > .9 and not self.past:
                        self.was_named, self.renamed = self.named[1:], 0.0
                    self.named = self.shape, one, left, y
                y, wide = y + one.high + (0 if title else 1), max(wide, one.wide + 24)
        return y, wide

    # --- a table, a chart and so on --------------------------------------------------------------------------
    def measure_shape(self) -> None:
        """As large as what is on it, and never larger than the screen: then its middle scrolls."""
        one = self.shape
        most = max(240, min(one.most, self.seat[0]))
        self.title, said = one.title, self.said and f"“{self.said}”"
        self.wide = most
        if one.snug:
            natural = max(one.natural(most - 2 * EDGE), shapes.wide(self.title, TITLE, BOLD) + 25, shapes.wide(said, SMALL) + 25 if said else 0, min(one.note_wide, shapes.wide(one.note, SMALL)) if one.note else 0)
            self.wide = clamp(natural + 2 * EDGE + 1, 240, most)
        self.wide = 2 * math.floor(self.wide / 2)
        room, self.bar_at, self.dots_at, self.gist = self.wide - 2 * EDGE, 0, 0, 0
        y, _ = self.top(EDGE, room)
        self.head = self.head or (float(look.TOP), 60.0, 20.0)
        one.lay(room)
        self.top_at, body = y, y + one.top
        _, self.tail, self.span = self.row(self.chip_wides())
        self.dots_at = body + one.body + one.foot + 9
        rest = one.top + one.foot + y + 16 + (14 if self.dots else 0)
        high = min(one.body, one.tall, max(90, self.seat[1] - self.tail - rest))
        self.long = None, EDGE, body, one.body, high
        self.scroll = clamp(self.scroll, 0, max(0, one.body - high))
        self.dots_at -= one.body - high
        self.high = 2 * math.ceil((rest + high) / 2)
        self.setAccessibleName(f"{self.title}. {self.all_words}")
        self.update()

    def first(self, i: int) -> bool:
        """Is that the main choice?"""
        return not i and len(self.acts) > 1 and len(self.acts[0]) < 3 and not self.shape and not self.big  # on those the answer itself is what matters

    def chip_wides(self) -> list:
        return [min(CHIP, chip_wide(name, self.first(i), bool(thing and thing[0]))) for i, (name, _, *thing) in enumerate(self.acts)]

    def row(self, wides: list) -> tuple[list, float, float]:
        """Its choices beside each other under it, on a second line when there are too many: how far from the corner next to him each begins, how much room they take, and how wide the row is."""
        out, x, y, most = [], 0.0, 0.0, max(self.wide, min(WIDE, self.seat[0]))
        whole = sum(wides) + 7 * (len(wides) - 1)
        if whole > most and whole <= min(self.seat[0], most * 1.3):  # a little wider than the card is better than one that stands alone under the others
            most = whole
        alone = len(wides) - 2 if whole > most and len(wides) > 3 and whole - wides[-1] - 7 <= most else -1  # else it takes the one before it along
        for i, w in enumerate(wides):
            if x and (x + w > most or i == alone):
                x, y = 0.0, y + 42
            out.append((x, y))
            x += w + 7
        return out, y + 44 if out else 0.0, max((x + w for (x, _), w in zip(out, wides)), default=0.0)

    def draw_shape(self, p: QPainter, w: float) -> None:
        one, (_, x, y, h, high) = self.shape, self.long
        p.save()
        p.translate(x, self.top_at)
        one.draw_top(p)
        p.restore()
        p.save()
        end = self.full[1] - one.foot - 16 - (14 if self.dots else 0)  # while the card grows the last line goes along
        p.setClipRect(QRectF(0, y, w, max(0, end - y + (0 if h > high + .5 else 2))))
        p.translate(x, y - self.scroll)
        one.draw_body(p)
        p.restore()
        p.save()
        p.translate(x, end)
        one.draw_foot(p)
        p.restore()
        if h > high + .5:
            cards.fade(p, QRectF(0, y, w - 10, high), self.scroll, h - high - self.scroll)
            fill = QRectF(w - 9, y + self.scroll / h * high, 4, high * high / h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(LINE))
            p.drawRoundedRect(fill, 2, 2)

    def zone(self, at: QPointF) -> tuple:
        """What of its shape is there: its key, and the place in the shape."""
        if self.small or not self.shape or not self.long or at.y() < 36 and at.x() > self.full[0] - 36:
            return None, at
        _, x, y, _, high = self.long
        spots = {"top": QPointF(at.x() - x, at.y() - self.top_at), "body": QPointF(at.x() - x, at.y() - y + self.scroll)}
        for piece, box, key in reversed(self.shape.zones):
            if (piece == "top" or y <= at.y() <= y + high) and box.contains(spots[piece]):
                return key, spots[piece]
        return None, at

    def press_shape(self, key) -> None:
        """You clicked something in it: it changes, and the card grows or shrinks to fit."""
        one = self.shape
        if one.swaps(key):
            self.leave()
        one.click(key)
        if one is not self.shape:
            return
        self.measure()
        if self.long[3] > self.long[4] and (seen := getattr(one, "shown", lambda: None)()):  # all of what you opened in sight
            self.slide = clamp(clamp(self.scroll, seen[1] - self.long[4], seen[0]), 0, self.long[3] - self.long[4])
        self.update()

    def leave(self) -> None:
        """What is on it now goes, and what comes next takes its place: as when one card follows another."""
        if self is not self.talk.cur or self.see < .9 or self.small or not self.talk.frame.isVisible() or self.up.x > .02:
            return
        (w, h), k = self.full, self.talk.frame.devicePixelRatioF()
        self.past = QImage(math.ceil(w * k), math.ceil(h * k), QImage.Format.Format_ARGB32_Premultiplied)
        self.past.setDevicePixelRatio(k)
        self.past.fill(0)
        p = QPainter(self.past)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(clamp(self.fade, 0, 1))
        self.draw(p)
        p.end()
        self.past_see, self.past_full, self.fade = 1.0, (w, h), -OUT / .18

    def turn_to(self, shape) -> None:
        """The same in another shape: a chart as a table, and back."""
        self.turning = True
        try:
            self.say(shape.title, self.text, self.own, said=self.said, shape=shape)
        finally:
            self.turning = False

    turning = False

    def draw(self, p: QPainter) -> None:
        w, up = self.full[0], clamp(self.up.x, 0, 1)
        if self.pic:
            p.drawImage(QRectF(EDGE, 12, 25, 31), self.pic)
        see = p.opacity()
        if up > .002:  # it folds: its title goes to the top, and the rest fades
            p.translate(0, -(self.head[0] - 8) * up)
        for lay, x, y, colour in self.parts:
            title = y == self.head[0]
            if title and self.renamed < .5:
                lay, x, y = self.was_named
            p.setOpacity(see * abs(2 * self.renamed - 1) if title else see * (1 - up))
            lay.draw(p, x, y, colour)
        if up > .98:
            return
        p.setOpacity(see * (1 - up))
        if self.shape:
            self.draw_shape(p, w)
        if self.long and not self.shape:
            lay, x, y, h, high = self.long
            p.save()
            if h > high or self.points:
                p.setClipRect(QRectF(0, y, w, max(high, self.full[1] - y - 9)))
            p.setPen(QColor(DIM))
            if lay:
                lay.draw(p, QPointF(x, y - self.scroll))
            if self.points:
                self.draw_points(p, x, y - self.scroll, w)
            p.restore()
            if h > high:
                cards.fade(p, QRectF(0, y, w - 10, high), self.scroll, h - high - self.scroll)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(LINE))
                p.drawRoundedRect(QRectF(w - 9, y + self.scroll / h * high, 4, high * high / h), 2, 2)
        p.setPen(Qt.PenStyle.NoPen)
        if self.bar:  # nobody can know how long it takes: a light that runs along
            room = w - 2 * EDGE
            p.setBrush(QColor(PRESS))
            p.drawRoundedRect(QRectF(EDGE, self.bar_at, room, 4), 2, 2)
            p.setBrush(QColor(MAIN))
            p.drawRoundedRect(QRectF(EDGE + (room - 56) * (.5 - .5 * math.cos(self.t * 2.4)), self.bar_at, 56, 4), 2, 2)
        if self.dots:
            n, i = self.dots
            x = EDGE + 35 if self.pic else EDGE
            for j in range(min(n, 12)):
                on = j == min(i, 11)
                p.setBrush(QColor(MAIN) if on else QColor(255, 255, 255, 76))
                p.drawRoundedRect(QRectF(x, self.dots_at, 15 if on else 5, 5), 2.5, 2.5)
                x += 21 if on else 11

    # --- points that unfold ------------------------------------------------------------------------------
    def draw_points(self, p: QPainter, x: float, y: float, w: float) -> None:
        y += self.gist
        for i, one in enumerate(self.points):
            q, high = clamp(one.q.x, 0, 1), one.high(True)
            if i == self.over or q > .02:
                p.setPen(Qt.PenStyle.NoPen)
                shade = QColor(PRESS)
                shade.setAlphaF(shade.alphaF() * (1 if i == self.over else q))
                p.setBrush(shade)
                p.drawRoundedRect(QRectF(x - 7, y + 1, w - x - 5, one.shut - 2), 8, 8)
            mid = QPointF(x + 9.5, y + min(one.shut / 2, 16.5))
            p.setPen(QPen(QColor(255, 255, 255, 45 if one.on is False else 90), 1))
            p.setBrush(QColor(MAIN) if q > .5 else QColor(255, 255, 255, 26))
            p.drawEllipse(mid, 9.5, 9.5)
            p.setFont(font(TINY, BOLD))
            p.setPen(QColor(ON if q > .5 else DIM if one.on is False else TEXT))
            p.drawText(QRectF(mid.x() - 12, mid.y() - 10.5, 24, 20), Qt.AlignmentFlag.AlignCenter, str(one.n))
            p.setPen(QColor(TEXT))
            one.top[0].draw(p, QPointF(x + 28, y + (one.shut - one.top[2]) / 2))
            if one.body:
                p.save()
                p.translate(w - 24, y + one.shut / 2)
                p.rotate(90 * q)
                p.setPen(QPen(QColor(DIM), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPolyline([QPointF(-2, -4), QPointF(2, 0), QPointF(-2, 4)])
                p.restore()
                if q > .02:
                    p.save()
                    p.setClipRect(QRectF(0, y + one.shut, w, max(0, high - one.shut)), Qt.ClipOperation.IntersectClip)
                    p.setOpacity(p.opacity() * q)
                    p.setPen(QColor(DIM))
                    one.body[0].draw(p, QPointF(x + 28, y + one.shut + 2))
                    p.restore()
            y += high

    def point_at(self, at: QPointF) -> int:
        if self.small or not self.points or not self.long or not self.long[2] <= at.y() <= self.long[2] + self.long[4] or at.y() < 36 and at.x() > self.full[0] - 36:
            return -1
        y = self.long[2] - self.scroll + self.gist
        for i, one in enumerate(self.points):
            if y <= at.y() < y + one.shut:
                return i
            y += one.high(True)
        return -1

    def choose_point(self, i: int, tell: bool = True) -> None:
        """Unfold that one and shut the others. The same one again: shut it."""
        self.open = -1 if i == self.open else i
        for j, one in enumerate(self.points):
            one.q.to = float(j == self.open)
        self.measure()
        if self.open >= 0 and self.long and self.long[3] > self.long[4]:  # all of it in sight
            top = self.gist + sum(one.high() for one in self.points[:self.open])
            low = top + self.points[self.open].high()
            self.slide = clamp(clamp(self.scroll, low - self.long[4], top), 0, self.long[3] - self.long[4])
        if tell and self.pick:
            self.pick(self.open if self.open >= 0 else None)

    def step_points(self, dt: float) -> None:
        moving = not self.up.still or self.renamed < 1
        self.up.step(dt)
        self.renamed = min(1.0, self.renamed + dt / .2)
        if self.shape and self is self.talk.cur and (what := self.shape.step(dt)):
            if what == "size":
                self.measure()
            moving = True
        for one in self.points:
            if not one.q.still:
                one.q.step(dt)
                moving = True
        if self.slide is not None:
            self.scroll += (self.slide - self.scroll) * (1 - math.exp(-dt * 16))
            if abs(self.slide - self.scroll) < .4:
                self.scroll, self.slide = self.slide, None
            moving = True
        if moving:
            self.update()

    # --- its choices ---------------------------------------------------------------------------------
    def fold(self) -> None:
        for c in self.chips:
            c.off = True

    def unfold(self) -> None:
        if self.acts and all(c.off for c in self.chips):
            for i, (name, do, *thing) in enumerate(self.acts):
                self.chips.append(Chip(self.talk, self, name, do, thing[0] if thing else None, self.first(i)))

    def pause(self) -> bool:
        return self is self.talk.cur and self.talk.hand.on >= 0  # on the card, or on one of its choices

    def put(self, *_) -> None:
        self.talk.drop(self)

    # --- the mouse on it: at is a place on the card ----------------------------------------------------------
    def hover(self, at: QPointF) -> None:
        over, frame = self.point_at(at), self.talk.frame
        if self.holds is not None:
            self.shape.drag(self.holds, self.spot(at))
            return self.update()
        if self.shape:
            key, spot = self.zone(at)
            if self.shape.point(key, spot):
                frame.setCursor(Qt.CursorShape.PointingHandCursor if key is not None and not isinstance(self.shape, (shapes.Line, shapes.Parts)) else Qt.CursorShape.ArrowCursor)
                self.update()
        if over != self.over:
            self.over = over
            frame.setCursor(Qt.CursorShape.PointingHandCursor if over >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def unhover(self) -> None:
        if self.shape and self.shape.point(None, QPointF()):
            self.update()
        if self.over >= 0:
            self.over = -1
            self.update()

    def press(self, at: QPointF) -> None:
        if self.small:
            self.open_up()
            self.down, self.taken = 1, None
            return
        self.down = self.point_at(at) + 2  # 2 and more: a point
        self.taken = self.zone(at)[0]
        if self.taken is not None and getattr(self.shape, "drags", False) and self.shape.drag(self.taken, self.spot(at)):
            self.holds = self.taken
            self.update()

    def spot(self, at: QPointF) -> QPointF:
        """That place seen from the middle of its shape, also when it is outside it."""
        return QPointF(at.x() - self.long[1], at.y() - self.long[2] + self.scroll)

    def let_go(self) -> None:
        if self.holds is not None:
            self.holds = None
            self.shape.drop()
            self.update()

    def release(self, at: QPointF) -> None:
        down, self.down = self.down, 0
        if self.holds is not None:
            return self.let_go()
        if self.shape:
            if down and self.taken is not None and self.zone(at)[0] == self.taken:
                self.press_shape(self.taken)
        elif down > 1 and self.point_at(at) == down - 2:
            self.choose_point(down - 2)

    def roll(self, by: float) -> bool:
        """A long text scrolls first. Was this for the text?"""
        now = time.perf_counter()
        if self.long and self.long[3] > self.long[4] and by and not self.small:
            most = self.long[3] - self.long[4]
            if 0 < self.scroll < most or self.scroll == 0 and by < 0 or self.scroll == most and by > 0:
                self.scroll, self.slide = clamp(self.scroll - by * .4, 0, most), None
                self.at = now
                self.update()
                return True
            if now - self.at < .35:
                self.at = now
                return True
        return False


class Frame(Glass):
    """The one card he has. It comes out of his pot whole and goes back in whole; while it is out only its size changes, never what is on it."""

    def __init__(self, talk) -> None:
        super().__init__()
        self.talk, self.near, self.down = talk, False, False
        self.p, self.w, self.h = Spring(0, *look.COME), Spring(WIDE, *look.GROW, cards.STEP), Spring(40, *look.GROW, cards.STEP)  # p: 0 in his pot, 1 out
        self.x_, self.y_, self.side, self.low = Spring(0, *look.SLIDE), Spring(0, *look.SLIDE), Spring(1, 150, 1), Spring(1, 150, 1)  # its corner next to him; side: 1 on his right, -1 on his left; low: 1 the lower corner, 0 the upper one
        self.setMouseTracking(True)

    def words(self) -> list:
        """What is on it now, the ones that go first."""
        t = self.talk
        return [m for m in (*t.gone, *t.list) if m.see > 0 and m is not t.cur] + ([t.cur] if t.cur and t.cur.see > 0 else [])

    def begin(self, m: Message, size: tuple | None = None) -> tuple[float, float]:
        """Where the words of that one begin: they hang on the corner next to him, whatever size the frame has."""
        (w, h), (a, b) = self.full, size or m.full
        return 2 * round((w - a) * (1 - self.side.x) / 4), 2 * round((h - b) * self.low.x / 2)

    def draw(self, p: QPainter) -> None:
        for m in self.words():
            if (see := m.see * m.fade) > .01:
                p.save()
                p.setOpacity(p.opacity() * see)
                p.translate(*self.begin(m))
                m.draw(p)
                p.restore()
            if m.past:
                p.save()
                p.setOpacity(p.opacity() * m.see * m.past_see)
                p.translate(*self.begin(m, m.past_full))
                p.drawImage(0, 0, m.past)
                p.restore()
        cards.cross(p, self.full[0] - look.CROSS[0], look.CROSS[1], self.near, bool(self.down and self.down[1]))

    def step(self, dt: float) -> None:
        one_way = not self.h.still  # it changes its size and its place at once: then both go in the same way, or its edges tremble
        (self.y_.k, self.y_.z), self.y_.least = look.GROW if one_way else look.SLIDE, cards.STEP if one_way else 0
        for one in (self.p, self.w, self.h, self.x_, self.y_, self.side, self.low):
            one.step(dt)
        q, (px, py) = self.p.x, self.talk.mouth()
        w, h = 2.0 * round(max(20, self.w.x) / 2), 2.0 * round(max(20, self.h.x) / 2)
        top, low = self.y_.x - self.low.x * self.h.x, self.y_.x + (1 - self.low.x) * self.h.x
        speeds = abs(self.y_.v - self.low.x * self.h.v), abs(self.y_.v + (1 - self.low.x) * self.h.v)
        x, y, size = self.x_.x + self.side.x * w / 2, top + h / 2 if speeds[0] < speeds[1] else low - h / 2, mix(.05, 1, q)  # its size goes in steps of two: the edge that hardly moves stays exact, the other one takes the rest
        self.stand(mix(px, x, q), mix(py, y, q), w, h, max(.05, size), 0 if q < .04 else q * 3.5)

    def settled(self) -> bool:
        """Has it nearly the size it is going to?"""
        return self.p.x > .9 and abs(self.w.x - self.w.to) < 14 and abs(self.h.x - self.h.to) < 14

    # --- the mouse on it -----------------------------------------------------------------------------
    def on_cross(self, e) -> bool:
        at = self.inside(e.position())
        return at.x() > self.full[0] - 36 and at.y() < 36

    def there(self, e) -> tuple:
        """The message you point at, and where on it."""
        m = self.talk.cur
        return (m, self.inside(e.position()) - QPointF(*self.begin(m))) if m and m.see > .5 else (None, None)

    def mouseMoveEvent(self, e) -> None:
        near = self.on_cross(e)
        if near != self.near:
            self.near = near
            self.update()
        m, at = self.there(e)
        if m:
            m.hover(at)

    def leaveEvent(self, e) -> None:
        if self.near:
            self.near = False
            self.update()
        for m in self.talk.list:
            m.unhover()

    def mousePressEvent(self, e) -> None:
        m, at = self.there(e)
        self.down = (m, self.on_cross(e)) if m and e.button() == Qt.MouseButton.LeftButton else None
        self.talk.hand.takes()
        if self.down and not self.down[1]:
            m.press(at)
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        (was, cross), self.down = self.down or (None, False), None
        self.update()
        m, at = self.there(e)
        if was and m is not was:
            was.let_go()
        if was and m is was:  # another card may have come meanwhile
            if not cross:
                self.talk.safely(lambda: self.talk.skills.jobs.press(lambda: m.release(at)), m.said)
            elif self.on_cross(e):
                m.put()

    def wheelEvent(self, e) -> None:
        self.talk.scroll(e, self.talk.cur)


class Pile(Glass):
    """The edges of the cards that wait, above the one you see."""

    def __init__(self, talk) -> None:
        super().__init__(smoke=0)
        self.talk, self.o = talk, [Spring(0, 200, 1), Spring(0, 200, 1)]

    def draw(self, p: QPainter) -> None:
        w = self.full[0]
        for i in (1, 0):
            if (see := self.o[i].x) > .02:
                inset, top, path = 13 * (i + 1), 9 - 8 * i, QPainterPath()  # round above, straight where the next one begins
                path.moveTo(inset + .5, top + 9)
                path.lineTo(inset + .5, top + 8.5)
                path.quadTo(inset + .5, top + .5, inset + 8.5, top + .5)
                path.lineTo(w - inset - 8.5, top + .5)
                path.quadTo(w - inset - .5, top + .5, w - inset - .5, top + 8.5)
                path.lineTo(w - inset - .5, top + 9)
                p.save()
                p.setClipRect(QRectF(0, top, w, 9 if not i else 8))
                p.setOpacity(p.opacity() * see * (.5 if i else .82))
                p.setPen(QPen(QColor("#5c5f62"), 1))
                p.setBrush(QColor(CARD))
                p.drawPath(path)
                p.restore()

    def step(self, dt: float) -> None:
        t, f = self.talk, self.talk.frame
        moved = False
        for i, o in enumerate(self.o):
            o.to, o.k = (1.0, 200) if t.talking and f.p.x > .96 and len(t.list) > i + 1 else (0.0, 620)  # they are gone before the card goes
            was = o.x
            moved = o.step(dt) != was or moved
        if moved:
            self.update()
        a, b, c, _ = f.box
        self.stand((a + c) / 2, b - 9, 2 * round((c - a) / 2), 18, 1, float(max(o.x for o in self.o) > .02 and f.isVisible() and f.p.x > .6))

    def wheelEvent(self, e) -> None:
        self.talk.scroll(e)


class Mic(QPushButton):
    """In the typing window: say it instead."""

    def __init__(self, up) -> None:
        super().__init__(up)
        self.setObjectName("x")
        self.setAccessibleName("Say it instead")
        self.setToolTip("Say it instead")

    def paintEvent(self, e) -> None:
        p, x, y = QPainter(self), self.width() / 2, self.height() / 2
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse() or self.hasFocus():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(PRESS))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 7, 7)
        p.setPen(QPen(QColor(TEXT), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(x - 2.75, y - 8, 5.5, 10), 2.75, 2.75)
        p.drawArc(QRectF(x - 5.5, y - 6.5, 11, 11), 180 * 16, 180 * 16)
        p.drawLine(QPointF(x, y + 4.5), QPointF(x, y + 7.5))


class Box(Glass):
    """The Type button, which grows into the typing window."""

    def __init__(self, talk) -> None:
        super().__init__(True)
        self.talk, self.small = talk, 2 * math.ceil((QFontMetricsF(font(BODY, BOLD)).horizontalAdvance("Type") + 50) / 2)
        self.p, self.w, self.h, self.q, self.side, self.near = Spring(0, *look.POP), Spring(self.small, 200, 1.0, cards.STEP), Spring(34, 200, 1.0, cards.STEP), Spring(0, 200, 1), 0, False
        self.dx = self.dy = None  # where it stands, seen from him
        self.pic = None  # its field and buttons as a picture, while it grows and shrinks
        self.setStyleSheet(cards.STYLE + "QLineEdit{border:0;padding:0 6px;min-height:34px} QPushButton#main{padding:0 13px;min-height:34px}")
        self.inside_ = QWidget(self)
        self.inside_.setGeometry(0, 0, 302, 52)
        self.field, self.go = QLineEdit(self.inside_), QPushButton("Go", self.inside_)
        self.go.setObjectName("main")
        self.mic = Mic(self.inside_)
        self.mic.setGeometry(205, 9, 34, 34)
        self.mic.clicked.connect(talk.say_instead)
        self.field.setGeometry(9, 9, 193, 34)
        self.go.setGeometry(242, 9, 50, 34)
        self.field.setAccessibleName("Type to Kettle")
        self.setAccessibleName("Type instead")
        self.go.clicked.connect(talk.send)
        self.field.returnPressed.connect(talk.send)
        self.inside_.hide()

    def draw(self, p: QPainter) -> None:
        if self.pic and (come := clamp(self.q.x * 2 - 1, 0, 1)) > .02:
            p.setOpacity(come)
            p.drawImage(QPointF(0 if self.side > 0 else self.full[0] - 302, (self.full[1] - 52) / 2), self.pic)
        see = clamp(1 - self.q.x * 2.5, 0, 1)
        if see > .02:
            p.setOpacity(see)
            if self.near:
                p.fillRect(QRectF(0, 0, *self.full), QColor(PRESS))
            p.setPen(QPen(QColor(TEXT), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(12, 11, 16, 12), 2.5, 2.5)
            for x in (15.5, 18.5, 21.5, 24.5):
                p.drawPoint(QPointF(x, 14.8))
            p.drawLine(QPointF(16.5, 19.3), QPointF(23.5, 19.3))
            p.setFont(font(BODY, BOLD))
            p.drawText(QRectF(36, 0, 60, 33), Qt.AlignmentFlag.AlignVCenter, "Type")

    def step(self, dt: float) -> None:
        t = self.talk
        him, open_ = t.him, t.state == "typing"
        on = (open_ or t.state == "listening") and not t.vis() and not t.bag.tiles and not any(c.p.x > .1 for c in t.bag.deck.cards)
        x0, y0, x1, y1 = him.screen_()
        me, feet, u = him.x_, him.y_, him.size_ / 60
        if self.p.x < .03 and not on:
            self.w.jump(self.small)
            self.h.jump(34)
            self.q.jump(0)
            self.p.jump(0)
            self.inside_.hide()
            self.side, self.dx = 0, None
            return self.stand(me, feet, self.small, 34, .05, 0)
        self.p.to = 1.0 if on else 0.0
        if on:
            self.w.to, self.h.to, self.q.to = (min(302, x1 - x0 - 16), 52, 1) if open_ else (self.small, 34, 0)
            self.side = self.side or (1 if x1 - me > 350 or x1 - me > me - x0 else -1)
        for one in (self.p, self.w, self.h, self.q):
            one.step(dt)
        p, w, h, off = self.p.x, 2.0 * round(max(20, self.w.x) / 2), 2.0 * round(max(20, self.h.x) / 2), 42 * u
        low = w > (x1 - me if self.side > 0 else me - x0) - off - 8
        x = clamp(me + off if self.side > 0 else me - off - w, x0 + 8, x1 - w - 8)
        over = feet - 92 * u - h
        y = (over if over > y0 + 8 else feet + 10) if low else max(y0 + 8, feet - 31 * u - h / 2)
        y = min(y, y1 - h - 4)
        edge, dy = (x if self.side > 0 else x + w) - me, y + h / 2 - feet  # the end that is near him
        if self.dx is None:
            self.dx, self.dy = edge, dy
        g = 1 - math.exp(-dt * 16)
        self.dx, self.dy = self.dx + (edge - self.dx) * g, self.dy + (dy - self.dy) * g
        x, y = clamp(me + self.dx - (0 if self.side > 0 else w), x0 + 4, x1 - w - 4), feet + self.dy - h / 2
        fx, fy = t.mouth()
        self.rim(GOLD if open_ and self.isActiveWindow() else RIM)
        self.stand(mix(fx, x + w / 2, p), mix(fy, y + h / 2, p), w, h, max(.05, p), p * 5)
        real = open_ and self.q.x > .6 and p > .97
        if real != self.inside_.isVisibleTo(self):
            if not real:
                self.shoot()
            self.inside_.setVisible(real)
            if real:
                self.pic = None
                self.field.setFocus()
            self.update()
        elif open_ and not real and not self.pic:
            self.shoot()
        if self.q.x not in (0, 1):
            self.update()

    def shoot(self) -> None:
        k = self.devicePixelRatioF()
        self.pic = QImage(self.inside_.size() * k, QImage.Format.Format_ARGB32_Premultiplied)
        self.pic.setDevicePixelRatio(k)
        self.pic.fill(0)
        self.inside_.render(self.pic, flags=QWidget.RenderFlag.DrawChildren)

    def enterEvent(self, e) -> None:
        self.near = True
        self.update()

    def leaveEvent(self, e) -> None:
        self.near = False
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.talk.state == "listening" and self.rect().contains(e.position().toPoint()):
            self.talk.type("", self.talk.then, self.talk.hint)  # what you say or type goes to the same place

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.talk.stop()

    def closeEvent(self, e) -> None:
        e.ignore()
        self.talk.stop()


class Sign(Glass):
    """How many messages wait while his bag is open."""

    def __init__(self, talk) -> None:
        super().__init__()
        self.talk, self.p, self.n, self.side = talk, Spring(0, *look.POP), 0, 1

    def draw(self, p: QPainter) -> None:
        p.fillRect(QRectF(0, 0, *self.full), QColor(MAIN))
        p.setFont(font(SMALL, BOLD))
        p.setPen(QColor(ON))
        p.drawText(QRectF(0, 0, self.full[0], self.full[1] - 1), Qt.AlignmentFlag.AlignCenter, str(self.n))

    def step(self, dt: float) -> None:
        t, him = self.talk, self.talk.him
        n, on = len(t.list), bool(t.list) and t.bag.open and not t.bag.hush and him.mode != "trip"
        card = next((c for c in t.bag.deck.cards if c.out), None)
        d = -1 if card and card.x_.x > him.x_ else 1
        if self.p.x < .05:
            self.side = d
        self.p.to = 1.0 if on and d == self.side else 0.0  # to the other side: in, and out again there
        self.p.step(dt)
        if on and n != self.n:
            self.n = n
            self.setToolTip("One message waits. Click to read it" if n == 1 else f"{n} messages wait. Click to read them")
            self.setAccessibleName(self.toolTip())
            self.update()
        x0, y0, x1, _ = him.screen_()
        u = him.size_ / 60
        wide = 24 if n < 10 else 32
        self.stand(clamp(him.x_ + self.side * 39 * u, x0 + 16, x1 - 18), max(y0 + 16, him.y_ - 67 * u), wide, 24, max(.05, self.p.x), 0 if self.p.x < .04 else self.p.x * 4)

    def mouseReleaseEvent(self, e) -> None:
        self.talk.bag.toggle(False)


class Talk(QObject):
    key, type_key, looked, named = pyqtSignal(), pyqtSignal(), pyqtSignal(int, object, bool, object), pyqtSignal(int, str, object, object)

    def __init__(self, him, folder) -> None:
        super().__init__(him)
        self.him, self.folder, self.memory, self.ears, self.watch = him, folder, Memory(folder), None, None
        self.now, self.list, self.gone, self.cur, self.later = 0.0, [], [], None, []
        self.talking, self.state, self.eat, self.was_open = False, "", False, False
        self.meant = None  # where he is going with his card: x, y, and the corner it has there
        self.corner, self.corner_for, self.hid, self.turned_for, self.sizes = None, None, 0.0, 0.0, {}  # which corner of his card is next to him, see stand_card()
        self.frame, self.pile = Frame(self), Pile(self)
        self.run, self.voice, self.spoke, self.loud, self.queued, self.soon, self.then = 0, False, False, 0.0, False, False, None
        self.sum, self.last_at, self.low, self.lock, self.flipped = 0.0, -9.0, 0.0, False, -9.0
        self.hand, self.rolled = cards.Hand(), -9.0  # rolled: when you last turned the wheel for the page behind his card
        self.picked, self.last_in = ([], -999.0), 0  # what was chosen in his bag when you called him, and when; the window you were in when you last had a thing
        self.pointed = None  # where your pointer was when you called him: x, y, when
        self.last, self.last_seen, self.wants, self.box, self.sign = None, 0.0, None, None, None  # the last thing it was about, and when; the name that waits for a thing, or what to do with the next things you drop
        self.skills, self.panel = Skills(self, folder), Panel(self)
        self.key.connect(self.press, Qt.ConnectionType.QueuedConnection)
        self.type_key.connect(self.type_press, Qt.ConnectionType.QueuedConnection)
        self.looked.connect(self.found)
        self.named.connect(self.have)

    @property
    def bag(self):
        return self.him.bag

    def mouth(self) -> tuple[float, float]:
        return self.him.mouth_now()

    def type_key_on(self) -> bool:
        return self.skills.likes.get("type_key", True) is not False

    def start(self) -> None:
        """From now on the Copilot key and Win+Alt+T are his."""
        self.watch = TalkKey(self.key.emit, self.type_key.emit, self.type_key_on)
        self.watch.start()
        self.skills.start()
        QTimer.singleShot(3000, self.wake_ears)  # after his arrival, which it would slow down

    def wake_ears(self) -> None:
        if not self.him.closing:
            self.hearing().awake()

    def end(self) -> None:
        self.skills.end()
        if self.watch:
            self.watch.end()
        if self.ears:
            self.ears.end()
        claude.ahead.end()

    # --- messages ------------------------------------------------------------------------------------
    @property
    def this(self) -> dict | None:
        """What "this" means: the last thing the two of you had, for ten minutes."""
        return self.last if self.last and self.now - self.last_seen < 600 else None

    @this.setter
    def this(self, it: dict) -> None:
        self.last, self.last_seen, self.last_in = it, self.now, self.him.known_front[0] or 0

    def words(self, title: str, text: str = "", acts=(), **more) -> Message:
        if more.get("reply"):
            self.panel.shut()
        m = Message(self, title, text, acts, **more)
        self.list.append(m)
        if not self.cur:
            self.cur = m
            self.frame.setAccessibleName(m.called)
            self.act(m.mood, m.seconds)
        elif m.reply:
            self.front(m)
        elif self.talking:
            self.act("present", .5)
        return m

    def act(self, mood: str, seconds: float = 1.4) -> None:
        him = self.him
        if mood and him.mode == "stand" and not him.play and not self.state and not him.at_work.holds(mood, seconds):
            him.disturb(time.perf_counter())
            him.napping = False
            him.fig.feel(mood, seconds)

    def choose(self, m: Message, way: int = 0) -> None:
        if m is self.cur or m not in self.list:
            return
        was, self.cur = self.cur, m
        if was:
            was.fold()
        self.frame.setAccessibleName(m.called)
        if way:
            self.skills.stands.stay()
        self.act(m.mood, m.seconds)

    def turn(self, way: int) -> None:
        if self.talking and len(self.list) > 1:
            self.choose(self.list[(self.list.index(self.cur) + way) % len(self.list)], way)

    def front(self, m: Message) -> None:
        if m is self.cur or m not in self.list:
            return
        self.list.remove(m)
        self.list.insert(self.list.index(self.cur) if self.cur else 0, m)
        self.choose(m)

    def drop(self, m: Message) -> None:
        if m not in self.list:
            return
        i = self.list.index(m)
        self.list.remove(m)
        m.out, m.left = False, self.now
        if passed := getattr(m, "passed", None):  # he wants to know whether you did anything with it
            passed()
        if m.waits:  # put away without an answer: the next thing you drop is an ordinary one again
            self.wants = None
        m.fold()
        self.gone.append(m)
        if m is self.cur:
            self.cur = self.list[i % len(self.list)] if self.list else None
            if self.cur:
                self.frame.setAccessibleName(self.cur.called)
                self.act(self.cur.mood, self.cur.seconds)
        self.bag.put_away(m)

    def clear(self) -> None:
        self.stop()
        self.soon, self.later, self.wants = False, [], None
        for m in list(self.list):
            self.drop(m)

    def vis(self) -> bool:
        """Can any of his words still be seen?"""
        return self.frame.p.x > .06 or any(c.p.x > .08 for m in (*self.list, *self.gone) for c in m.chips)

    def busy(self) -> bool:
        """Does something of his still stand there? Asked when he wants to travel: it goes in first."""
        return self.vis() or bool(self.box and self.box.p.x > .06)

    def stays(self) -> bool:
        """He does not run after your windows while you talk to him or have typed something."""
        return bool(self.skills.leads.lead) or self.panel.on or self.state in ("listening", "thinking") or self.state == "typing" and bool(self.box.field.text().strip())

    def in_use(self) -> bool:
        return bool(self.state) or self.panel.on or self.talking and self.cur.pause()

    # --- who may stand round him now ---------------------------------------------------------------------
    def turns(self) -> None:
        him, bag = self.him, self.bag
        if bag.open and not self.was_open:  # opening the bag sends older messages to wait
            if self.state:
                self.stop()
            self.panel.shut()
            for m in self.list:
                if m.t > 0:
                    m.reply = False
        self.was_open = bag.open
        away = him.home or him.absent or him.ghost or him.mode == "trip" or him.play and him.leaves
        box = bool(self.box and self.box.p.x > .1)
        want = not self.panel.on and not self.state and not away and bool(self.list) and (not bag.open or any(m.reply for m in self.list))
        self.talking = want and not bag.tiles and not any(c.p.x > .1 for c in bag.deck.cards) and not (self.box and self.box.p.x > .1)
        hush = bag.open and (want or self.vis() or bool(self.state) or box)
        if bag.hush and not hush and bag.open and bag.look == "arch":
            bag.release(True)
        bag.hush = hush
        if bag.open and not bag.store.items and not want and not self.vis() and not bag.swallows:
            bag.toggle(False)

    # --- where everything stands ---------------------------------------------------------------------------
    def space(self) -> tuple[float, float]:
        """How wide a card may be where he stands now, and how high with its choices. In steps, or it would be measured anew all the time."""
        him, (x0, y0, x1, y1) = self.him, self.him.screen_()
        room = max(x1 - him.x_, him.x_ - x0) - (SIDE + 8) * him.size_ / 60
        return max(240.0, min(8.0 * math.floor(room / 8), x1 - x0 - 16)), y1 - y0 - 10 - OVER

    def goals(self) -> None:
        c, f = self.cur, self.frame
        self.eat = bool(self.bag.near or self.bag.swallows)
        if not self.talking or not c:
            for m in self.list:
                m.fold()
            f.p.to = 0.0
            return
        if c.seat != self.space():
            c.measure()
        d, low, x, y = self.stand_card()
        f.x_.to, f.y_.to, f.side.to, f.low.to, f.w.to, f.h.to = x, y, d, low, c.wide, c.high
        if f.p.x < .05:  # it comes out of his pot, at its own size and in its own place
            for one in (f.x_, f.y_, f.side, f.low, f.w, f.h):
                one.jump(one.to)
            c.w.jump(c.wide)
            c.h.jump(c.high)
            for m in (*self.gone, *self.list):
                m.see = float(m is c)
        f.p.to = 1.0
        live = [k for k in c.chips if not k.off]
        for k in live:
            k.measure(CHIP)
        for k, (a, b) in zip(live, c.row([k.wide for k in live])[0]):  # the first one next to him
            k.side, k.x_, k.y_ = d, x + d * a, y + (0 if low else c.high) + 8 + b
        if not self.eat and not c.small and (f.settled() or c.see == 1 and f.p.x < .9):  # out of his pot together with their card
            c.unfold()

    def stand_card(self) -> tuple:
        """Which corner of his card is next to him, and where: chosen once for all that wait, so it stays while you go through them. It is chosen
        again when he stands elsewhere, when a new one comes, when one grew too wide for that side, and when the page has changed and there is now writing under it."""
        him, c, blank = self.him, self.cur, self.skills.stands.blank()
        why = round(him.x_), round(him.y_), him.size_, him.screen_(), him.known_front[0], blank is None
        new = why != self.corner_for or any(id(m) not in self.sizes for m in self.list)
        if why != self.corner_for or self.frame.p.x < .05:
            self.sizes = {}
        self.sizes.update({id(m): m.open_size for m in self.list})  # one that you put away still counts, or the others would shift
        sizes = [self.sizes[id(c)], *(size for i, size in self.sizes.items() if i != id(c))]
        if self.meant and self.corner and him.mode == "hop" and self.frame.p.x > .5:  # on his way with his card: it turns at most once, to how it is going to stand there
            self.corner_for = why
            if self.fits(him.x_, self.meant[2][0], sizes):
                self.corner = self.meant[2]
            self.hid = self.hidden(self.places(him.x_, him.y_, *self.corner, sizes)[0])
        elif new or not self.fits(him.x_, self.corner[0], sizes) or blank and self.hidden(self.places(him.x_, him.y_, *self.corner, sizes)[0]) > self.hid + 400:
            self.corner_for = why
            there = self.meant and math.hypot(him.x_ - self.meant[0], him.y_ - self.meant[1]) < 120  # he chose this place for the way his card would stand there
            self.corner = self.best_corner(him.x_, him.y_, sizes, self.meant[2] if there else self.corner if self.frame.p.x > .5 else None)
            self.hid = self.hidden(self.places(him.x_, him.y_, *self.corner, sizes)[0])
        elif blank and self.skills.stands.seen_blank[2] != self.turned_for:  # he has looked again: is his card much better off on another side? That spares him a move
            other = self.best_corner(him.x_, him.y_, sizes, self.corner)
            hides = self.hidden(self.places(him.x_, him.y_, *other, sizes)[0])
            if hides < self.hid - .5 * c.wide * c.high:  # a third of the card
                self.corner, self.hid = other, hides
        self.turned_for = self.skills.stands.seen_blank[2]
        if c.small:  # folded up it is beside him, wherever it has to go when it opens
            sizes[0] = c.wide, c.high, 0.0, 0.0
        return *self.corner, *self.places(him.x_, him.y_, *self.corner, sizes)[1]

    def fits(self, me: float, d: int, sizes: list) -> bool:
        """Is there room for all of these on that side of him? A row of choices can be wider than its card."""
        x0, _, x1, _ = self.him.screen_()
        return (x1 - me if d > 0 else me - x0) >= SIDE * self.him.size_ / 60 + max(max(w, s) for w, _, _, s in sizes)

    def places(self, me: float, feet: float, d: int, low: int, sizes: list) -> tuple:
        """What the first of these cards and its choices cover when that corner is next to him, where the corner is, and how far it had to go to fit on the
        screen. All of them share one corner, so it stays while you go through them, but a small one never ends up away from him because a large one waits."""
        (x0, y0, x1, y1), u, (wide, high, tail, span) = self.him.screen_(), self.him.size_ / 60, sizes[0]
        over = OVER if len(sizes) > 1 else 8
        want = feet + 2 if low else feet - 64 * u
        def room(those: list) -> tuple:
            return (y0 + over + max(h for _, h, _, _ in those), y1 - 8 - max(t for *_, t, _ in those)) if low else (y0 + over, y1 - 8 - max(h + t for _, h, t, _ in those))
        mine, all_ = room(sizes[:1]), room(sizes)
        if all_[0] > all_[1]:  # there is no place where all of them fit
            all_ = mine
        y = clamp(want, all_[0], max(all_))
        off, free = abs(y - want), max(0.0, high - 64 * u)  # it always reaches along all of him
        y = clamp(clamp(y, want - free, want + free), mine[0], max(mine))
        wider = max(wide, span)
        x = clamp(me + d * NEAR * u, x0 + 8 + (wider if d < 0 else 0), x1 - 8 - (wider if d > 0 else 0))
        a, b = (x, x + wide) if d > 0 else (x - wide, x)
        card = a, (y - high if low else y), b, (y if low else y + high)
        return [card, *([(x if d > 0 else x - span, card[3] + 8, x + span if d > 0 else x, card[3] + tail)] if tail else [])], (x, y), off

    def hidden(self, zones: list) -> float:
        """How much of what you read lies under them: of the writing, when he has seen where it is, else of the window."""
        box, blank = self.him.known_front[1], self.skills.stands.blank()
        hides = sum(max(0, min(z[2], box[2]) - max(z[0], box[0])) * max(0, min(z[3], box[3]) - max(z[1], box[1])) for z in zones) if box else 0
        return .15 * hides + 1.5 * sum(map(blank.ink, zones)) if blank else hides

    def best_corner(self, me: float, feet: float, sizes: list, was: tuple | None = None) -> tuple:
        """Beside him, on the side and with the corner where it hides least. was: how it stands now, which it only leaves for something clearly better."""
        x0, _, x1, _ = self.him.screen_()
        wider, best = 1 if x1 - me > me - x0 else -1, None
        for d in (wider, -wider):
            if d != wider and not self.fits(me, d, sizes):
                continue
            for low in (1, 0):
                zones, _, off = self.places(me, feet, d, low, sizes)
                bad = self.hidden(zones) / 300 + off * .2 + 12 * (not low) + 15 * (d != wider) - 30 * ((d, low) == was)
                if to := self.skills.glow.toward:  # his light goes that way
                    bad += 160 * any(in_the_beam(z, (me, feet - .47 * self.him.size_), to) for z in zones)
                if best is None or bad < best[0]:
                    best = bad, d, low
        return best[1:]

    def zones_at(self, me: float, feet: float, folded: bool = False) -> list:
        """What his card and its choices would cover if he stood there: open, or folded up as it is now."""
        m = self.cur
        sizes = [m.open_size] if m else [(240, 70, 0, 0)]
        d, low = self.best_corner(me, feet, sizes)
        return self.places(me, feet, d, low, [(m.wide, m.high, 0.0, 0.0)] if folded and m else sizes)[0]

    def place(self, m: Message, dt: float) -> None:
        f, front = self.frame, m is self.cur
        m.step_points(dt)
        was = m.w.x, m.h.x, m.see, m.fade, m.past_see
        m.w.to, m.h.to = m.wide, m.high
        if m.see <= 0:  # nobody sees it: it has its size at once
            m.w.jump(m.wide)
            m.h.jump(m.high)
        m.w.step(dt)
        m.h.step(dt)
        if front:  # first the other words go, then these come
            if m.see < 1 and all(o.see < .12 for o in (*self.list, *self.gone) if o is not m):
                m.see = min(1.0, m.see + dt / IN)
        elif m.see > 0 and self.cur:  # with nothing else to show it goes into his pot as it is
            m.see = max(0.0, m.see - dt / OUT)
        m.fade, m.past_see = min(1.0, m.fade + dt / .18), max(0.0, m.past_see - dt / OUT)
        if not m.past_see:
            m.past = None
        if m.bar and front or was != (m.w.x, m.h.x, m.see, m.fade, m.past_see):
            f.update()
        fx, fy = self.mouth()
        for i, c in enumerate(m.chips):
            if c.at != c.side and c.p.x < .05:
                c.at, c.placed = c.side, False
            on = not c.off and c.at == c.side and not self.eat and self.talking and front and self.now - c.born > i * .04 and c.x_ is not None
            if on != bool(c.p.to):  # it sets out: does the card stay meanwhile?
                c.stays = f.p.x > .9 if on else f.p.to == 1
                c.up_at = self.now if on else c.up_at
                c.since = (c.p.x, c.out, c.strong_) if c.p.x > .05 else (0.0, float(c.stays), 0.0)  # halfway it goes on from where it is
            c.p.to, c.p.k, c.p.z = (1.0, look.POP[0], look.POP[1] if not c.stays else 1.0) if on else (0.0, 900 if c.stays else 300, 1.0)
            c.p.step(dt)
            c.step(dt)
            if c.x_ is None:
                continue
            x, y, v = (c.x_ + c.side * c.wide / 2, c.y_, c.p.x) if c.at == c.side else (c.gx.x, c.gy.x, c.p.x)
            for one, to in ((c.gx, x), (c.gy, y), (c.w, c.wide)):
                if not c.placed:
                    one.jump(to)
                one.to = to
                one.step(dt)
            c.placed = True
            v0, far, strong = c.since
            if c.p.to:
                c.out, c.strong_ = mix(far, 1, (v - v0) / (1 - v0)) if v0 < .99 else max(far, v), mix(strong, 1, (v - v0) / (1 - v0) if v0 < .99 else 1) if c.stays else min(1.0, strong + 4 * (v - v0))
            else:
                left = v / v0 if v0 else 0.0
                c.out, c.strong_ = far if c.stays else far * left, strong * (left if c.stays else min(1.0, 4 * left))
            c.stand(mix(fx, c.gx.x, c.out), mix(fy, c.gy.x + 17, c.out) + 6 * (1 - v) * c.stays, 2 * round(c.w.x / 2), 34, max(.05, c.out), 0 if v < .04 else c.strong_)
        dead = [c for c in m.chips if c.off and c.p.x < .05]
        m.chips = [c for c in m.chips if c not in dead]
        for c in dead:
            c.hide()
            c.deleteLater()

    # --- scrolling: one notch or one swipe is one message -----------------------------------------------------
    def scroll(self, e, m=None) -> None:
        """The wheel turns over something of his. While you scroll a page and his card comes out right under your pointer, it stays for the page."""
        now = time.perf_counter()
        if self.hand.on >= 0 or now - self.rolled > 1:
            if m and m.roll(e.angleDelta().y()) or self.wheel(e):
                self.hand.takes()
                return e.accept()
        self.rolled = now
        self.him.wheel_past(e)

    def wheel(self, e) -> bool:
        """Is this scroll for his messages? With one message there is nothing to go through, so the page gets it."""
        d = -(e.angleDelta().y() or e.angleDelta().x())
        go = self.cur.shape.roll if self.cur and self.cur.shape and self.cur.shape.rolls else self.turn  # or what is on this card has parts of its own to go through
        if not self.talking or len(self.list) < 2 and go == self.turn or not d:
            return False
        e.accept()
        now, much = time.perf_counter(), abs(d)
        if now - self.last_at > .16:
            self.sum, self.lock, self.low = 0.0, False, much
        if much >= 120 and much % 120 == 0:  # a real wheel
            if now - self.flipped > .07:
                self.flipped = now
                go(1 if d > 0 else -1)
        else:  # a touchpad keeps rolling after your fingers stop: that is still one swipe
            self.low = min(self.low, much)
            if self.lock and much > self.low * 2.2 + 8 and now - self.flipped > .15:
                self.lock, self.sum = False, 0.0
            if not self.lock:
                self.sum += d
                if abs(self.sum) >= 40:
                    go(1 if self.sum > 0 else -1)
                    self.lock, self.flipped, self.sum, self.low = True, now, 0.0, much
        self.last_at = now
        return True

    # --- listening and typing ----------------------------------------------------------------------------------
    def press(self) -> None:
        """The Copilot key: he listens. Again: you are done, or you changed your mind."""
        him = self.him
        self.pointed = (*him.pointer(), time.perf_counter())
        self.picked = list(self.bag.chosen), time.perf_counter()  # his bag closes while you talk, but what you chose in it is what you mean
        if not self.state:
            self.then = None  # a new question, not the rest of an older one
        him.hurry = True  # whatever he is showing off, he brings it to an end now
        if him.home or him.absent:
            him.call()
            self.soon = True
        elif self.state == "listening" and self.spoke:
            self.ears.enough()
        elif self.state:
            self.stop()
        else:
            self.listen()

    def type_press(self) -> None:
        """Win+Alt+T: open the typing box directly without starting the microphone, or close it."""
        if not self.type_key_on():
            return
        him = self.him
        self.pointed = (*him.pointer(), time.perf_counter())
        self.picked = list(self.bag.chosen), time.perf_counter()
        if not self.state:
            self.then = None
        him.hurry = True
        if him.home or him.absent:
            him.call()
            self.soon = "type"
        elif self.state == "typing":
            self.stop()
        elif self.state == "listening":
            self.type("", self.then, self.hint)
        elif self.state:
            self.stop()
        elif not self.ready():
            self.soon = "type"
        else:
            self.type()

    def ready(self) -> bool:
        him = self.him
        return him.mode in ("stand", "held") and not him.ghost and not him.play and not him.home and not him.absent

    def hearing(self) -> Hearing:
        if not self.ears:
            self.ears = Hearing()
            self.ears.on.connect(self.hears)
            self.ears.loud.connect(self.hear)
            self.ears.writing.connect(self.writing)
            self.ears.heard.connect(self.heard)
            self.ears.nothing.connect(self.nothing)
        return self.ears

    def boxed(self) -> Box:
        if not self.box:
            self.box = Box(self)
        return self.box

    def pose(self, state: str) -> None:
        self.state = state
        self.him.disturb(time.perf_counter())
        self.him.napping = False
        if self.him.mode == "stand" and not self.him.play:
            self.posture()

    opening = False  # you pressed the key, and the microphone doesn't hear you yet

    def posture(self) -> None:
        """What he does shows in how he stands. He never looks as if he listens before he hears you: you would begin, and your first words would be lost."""
        if self.state != "listening" or not self.opening:
            self.him.fig.feel(POSE[self.state])
        elif self.him.fig.mood in POSE.values():
            self.him.fig.feel("idle")

    def hears(self) -> None:
        """Sound is coming in."""
        if self.state == "listening" and self.voice and not self.queued:  # queued: that was still the sentence before
            self.opening = False
            if self.him.mode == "stand" and not self.him.play:
                self.posture()

    hint = "What can I do?"
    hopping = None

    def say_instead(self) -> None:
        """You were about to type it."""
        then = self.then
        self.give_back()
        self.listen(then)

    def listen(self, then=None) -> None:
        """then(words) gets what you say instead of him answering it."""
        self.then, self.hint = then, self.hint if then else Talk.hint
        self.panel.shut()
        if not self.ready():
            self.soon = True
            return
        self.soon = False
        if self.bag.open:
            self.bag.toggle(False)
        self.run += 1
        self.boxed()
        self.voice, self.spoke, self.loud, self.opening = True, False, 0.0, True
        self.pose("listening")
        ears = self.hearing()
        if ears.busy:  # it still finishes the sentence before
            self.queued = True
            ears.never_mind()
        else:
            ears.listen(self.memory.hints(self.bag.store.items[:10]))

    def quiet(self) -> None:
        """The microphone goes off."""
        self.queued, self.voice, self.loud, self.opening = False, False, 0.0, False
        if self.ears and self.ears.busy:
            self.ears.never_mind()

    def stop(self) -> None:
        self.soon, self.pondering = False, None
        if not self.state:
            return
        self.run += 1
        self.quiet()
        typed, self.state, self.then = self.state == "typing", "", None
        if self.him.fig.mood in POSE.values():
            self.him.fig.feel("held" if self.him.mode == "held" else "idle")
        if typed:
            self.give_back()

    def give_back(self) -> None:
        """The window you were in gets the keyboard again."""
        self.box.field.clearFocus()
        hwnd = self.him.known_front[0]
        if hwnd and self.box.isActiveWindow():
            user32.SetForegroundWindow(wintypes.HWND(hwnd))

    def type(self, text: str = "", then=None, hint: str = "What can I do?") -> None:
        """then(words) gets what you type instead of him answering it."""
        self.panel.shut()
        self.soon = False
        if self.bag.chosen:
            self.picked = list(self.bag.chosen), time.perf_counter()
        if self.bag.open:
            self.bag.toggle(False)
        self.run += 1
        self.quiet()
        box = self.boxed()
        self.then, self.hint, self.hopping = then, hint, self.him.hop  # one that he is making already doesn't end it
        box.field.setText(text)
        box.field.setPlaceholderText(hint)
        self.pose("typing")
        box.activateWindow()
        box.field.setFocus()

    def send(self) -> None:
        text, then = self.box.field.text().strip(), self.then
        if self.state != "typing" or not text:
            return
        self.give_back()
        self.then = None
        if then:
            self.state = ""
            self.him.fig.feel("idle")
            then(text)
        else:
            self.think(text)

    def hear(self, loud: float) -> None:
        if self.state == "listening" and self.voice:
            self.loud, before, self.spoke = loud, self.spoke, self.spoke or loud > .3
            if self.spoke and not before and not self.then:  # not at the key: often you say nothing, and the microphone goes first
                mind.get_ready()

    def writing(self) -> None:
        if self.state == "listening" and self.voice:
            self.loud = 0.0
            self.pose("thinking")
            self.pondering = self.now
            if not self.then:  # you spoke softly
                mind.get_ready()

    spare = 0.0  # how long a Claude has been waiting since you stopped speaking

    def let_go(self, dt: float) -> None:
        """The Claude that was started while you spoke ends when a rule did it, or when you said nothing. A rule that leads to nothing still asks him, so it has a moment."""
        self.spare = 0.0 if self.state == "listening" else self.spare + dt
        if self.spare > (8 if self.state or self.skills.jobs.all else 1):
            self.spare = 0.0
            claude.ahead.let_go()

    pondering = None  # since when he has been seen thinking about what you said, while the words were still being written down

    def over(self) -> bool:
        """A sentence has ended. False when it is not wanted any more."""
        if self.queued:
            self.queued = False
            self.ears.listen(self.memory.hints(self.bag.store.items[:10]))
            return False
        return self.voice and self.state in ("listening", "thinking")

    def heard(self, words: str, sure: bool) -> None:
        if self.over():
            then, self.then = self.then, None
            if not then:
                return self.think(words, words, sure)
            self.skills.log.note("heard", f"{words}{'' if sure else '  (not sure)'}  (the rest of a question)")
            self.stop()
            if len(words.split()) < 5:  # a name or a language, not a sentence
                words = words.rstrip(" .")
            if sure:
                then(words)
            else:  # you see what he heard before anything is done with it
                self.type(words, then, self.hint)

    def nothing(self, why: str) -> None:
        if not self.over():
            return
        then, hint = self.then, self.hint
        self.stop()
        if why:
            self.words(why, "", [("Try again", lambda m: (m.put(), self.listen(then))), ("Type it", lambda m: (m.put(), self.type("", then, hint)))], life=8, reply=True, mood="fail", seconds=1.8)

    def think(self, text: str, said: str = "", sure: bool = True) -> None:
        self.voice, self.loud, self.spare = False, 0.0, 0.0
        self.run += 1
        since = self.pondering if self.state == "thinking" and self.pondering is not None else self.now
        self.pondering = None
        self.pose("thinking")
        self.skills.new_sentence()
        mine = self.run
        self.later.append((since + .45, lambda: mine == self.run and self.safely(lambda: self.answer(text, said, sure), said)))

    def safely(self, do, said: str = "") -> object:
        """What you say, press or drop. Should something in it go wrong, he tells you, and he doesn't stand there as if he were still busy."""
        try:
            return do()
        except Exception:
            traceback.print_exc()
            if self.state == "thinking":
                self.done()
            self.words("That went wrong", "Something unexpected happened, so I stopped.", said=said, reply=True, mood="fail", seconds=2)

    def done(self) -> None:
        self.state = ""
        if self.him.fig.mood in POSE.values():
            self.him.fig.feel("idle")

    # --- what he does with it -------------------------------------------------------------------------------------
    def answer(self, text: str, said: str, sure: bool = True) -> None:
        self.skills.log.note("heard", f"{text}{'' if sure else '  (not sure)'}")
        if self.skills.reach.yes_or_no(text, sure) or self.skills.meant.which_said(text) or self.skills.looks.takes(text) or self.skills.offers.card_said(text, said, sure):
            return
        self.skills.steps.chain = None  # you ask for something new
        ask = understood(text, self.memory.names)
        if self.skills.recall.unclear(ask, text):  # he knows what to do, but it can be with something that you talked about before
            ask = Ask("other", text)
        if ask.do == "other" and self.skills.whatif.move_it(text, said):  # "and in 3 years?", while a card with sliders is there
            return self.done()
        if ask.do in ("find", "open") and self.skills.reach.file_wanted():  # "my cv", while a window asks you for a file
            ask = Ask("other", text)
        if ask.do != "other":
            self.skills.log.note("rule", f"{ask.do} what={ask.what} on={ask.on} who={ask.who}")
        if not sure and (ask.open or ask.do in ASK_FIRST):  # never on a guess
            self.done()
            self.words("Did I hear that right?", "", [("Yes", lambda m: (m.put(), self.think(text, said))), ("Say it again", lambda m: (m.put(), self.listen())), ("Type it", lambda m: (m.put(), self.type(text))), ("No", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=2.4)
            return
        self.carry(ask, text, said, ask.do != "other")

    def carry(self, ask, text: str, said: str, rule: bool = False, step=None) -> None:
        """He does it. ask comes from a rule, or from Claude who read your words. When a rule leads to nothing, Claude reads them too.
        step: the step of your sentence that this is, see steps.py."""
        with self.skills.steps.during(step or self.skills.steps.first(ask, text, said)):
            self.do_it(ask, text, said, rule)

    def do_it(self, ask, text: str, said: str, rule: bool) -> None:
        self.skills.rule = text if rule else ""
        if ask.do != "other":
            self.skills.mind.did(ask, text)
        if ask.do == "open" and (ask.things or ask.on):
            self.done()
            told = lambda things: self.open_all(things, said)
            if rule and self.skills.offers.on_card_more():  # "open it" can be what his card is about, such as the table he shows
                return self.skills.meant.meant(ask, said, lambda things: told(things) if things else self.skills.mind.astray(said, "that is no file or thing to open. It may be about what Kettle shows on his card.", lambda: told(things), text), several=True, raw=True)
            return self.skills.meant.meant(ask, said, told, several=True, raw=True)
        look = lambda: self.look(ask, said, text if rule else "")
        if ask.do == "find" and ask.open and rule:  # "open file explorer" is no file
            return self.skills.doing.open_named(ask, said, look, exact=True)
        if ask.do == "find":
            return look()
        if ask.do == "open" and ask.what not in self.memory.names:
            return self.skills.doing.open_named(ask, said, look)
        if ask.do == "open":
            mine = self.run
            self.at_step = self.skills.steps.now_step
            threading.Thread(target=lambda: self.named.emit(mine, ask.what, self.memory.find(ask.what), said), daemon=True).start()
            return
        self.done()
        if ask.do in ("bag", "inside"):
            self.bag.toggle(True)
        elif ask.do == "away":
            self.him.call()
        elif ask.do == "stop":
            self.stop_it(text, said)
        elif ask.do == "name":
            self.name(ask.what, said, ask)
        elif ask.do == "forget":
            facts = [i["fact"] for i in ask.things or [] if isinstance(i, dict) and i.get("kind") == "fact"]
            if mine := [one for one in facts if one.get("profile")]:
                self.skills.recall.forget_mine(mine, said)
            elif facts:
                self.skills.recall.forget_fact(facts[0], said)
            else:
                self.forget(ask.what, said)
        elif ask.do == "list":
            self.names(said)
        elif not self.skills.do(ask, said):
            self.pose("thinking")
            self.skills.mind.work_it_out(text, said)

    def stop_it(self, text: str, said: str) -> None:
        """What he is busy with goes first, also when another card is in front of it. With nothing going on "stop" puts his card away, and "stop that" can be the music, a timer or a video: Claude knows which."""
        busy = max((j for j in self.skills.jobs.all if j.message and j.going), key=lambda j: j.number, default=None)
        put = lambda: self.cur and self.cur.put()
        if self.skills.leads.lead:
            self.skills.leads.end_lead(True)
        elif job := self.cur and self.cur.job or busy:
            self.skills.jobs.stop(job)
        elif re.search(r"\b(?:stop|cancel|abort|halt|quit)\b", text, re.I) and (not self.cur or re.search(r"\b(?:it|that|this)\b", text, re.I)):
            self.skills.mind.astray(said, "Kettle is busy with nothing at the moment. It can be about a timer, music, a video, something he watches for them, or the card he shows.", put)
        else:
            put()

    def open_all(self, things: list, said: str) -> None:
        if not things:
            self.skills.undo.nothing_done()
            return self.words("It is open in front of you", life=4, said=said, reply=True, mood="present")
        for it in things[:8]:
            self.open(it, self.words(f"Opening {it['name']}", said=said, reply=True))
        if len(things) > 8:
            self.words(f"I opened the first 8 of the {len(things)}", "More at once would fill your screen.", life=9, reply=False, mood="ask")

    def look(self, ask, said: str, text: str = "") -> None:
        """text: the words a rule took this from. If there is no such file, Claude reads them."""
        mine, self.at_step = self.run, self.skills.steps.now_step
        mine_, words = [i for i in self.bag.store.items if i["kind"] == "file"], name_words(ask.what)
        got = called(words, fitting(mine_, ask.what)) if words else []
        if got and all(any(p.startswith(w) or w.startswith(p) and len(p) > 3 for p in find.every(got[0]["name"])) for w in words):  # it is in his bag
            self.done()
            return self.found(mine, [{**i, "when": i.get("changed") or i.get("kept") or 0} for i in got[:3]], True, (ask, said, text))

        def go():
            open_ = ask
            try:
                files, whole = find.newest(find.wish(ask.what), most=3, stop=lambda: mine != self.run)
                if not files and (where := apps.folder_called(ask.what, stop=lambda: mine != self.run, exact=True)):  # no file, but a folder, perhaps on another drive
                    files = [{**keep.Store.of_file(where), "when": os.path.getmtime(where)}]
                    open_ = replace(ask, open=ask.open or ask.do == "open")
            except Exception as e:  # said as what it is, not as "there is none"
                print(repr(e), flush=True)
                files, whole = None, False
            self.looked.emit(mine, files, whole, (open_, said, text))
        threading.Thread(target=go, daemon=True).start()

    def found(self, mine: int, files, whole: bool, what) -> None:
        if mine != self.run:
            return
        with self.skills.steps.during(self.at_step):
            self.tell_found(mine, files, whole, what)

    def tell_found(self, mine: int, files, whole: bool, what) -> None:
        ask, said, text = what
        self.done()
        if files == [] and text and ask.do == "find" and re.search(r"\babout\b", ask.what) and not self.skills.finding.library_off() and (words := find.wish(ask.what).words):  # not in a name: then in what they say
            return self.skills.finding.do_findin(replace(ask, do="findin", what=" ".join(w for w in re.findall(r"\w+", ask.what.casefold()) if w in words), who=ask.what), said)
        if files == [] and text:
            self.pose("thinking")
            return self.skills.mind.work_it_out(text, said, wrong=f"A simple rule took it for: {ask.do} {ask.what!r}. No program, website, folder, drive or file of that name was found{'' if whole else ', though not every folder could be searched'}.",
                                           instead=lambda why: self.tell_found(mine, files, whole, (ask, said, "")))
        if not files:
            name = tidy(ask.what)
            title, text = ("I couldn't look through your folders", "Something went wrong while searching. Try it once more.") if files is None else (f"I can't find {name}", "I looked in all your own folders." if whole else "I couldn't look everywhere: it took too long, or a folder was closed to me.")
            self.words(title, text, [("Say it again", lambda m: (m.put(), self.listen())), ("Type it", lambda m: (m.put(), self.type(ask.what)))], said=said, reply=True, mood="fail", seconds=2, life=10)
            return
        self.this = files[0]
        if ask.open and (len(files) == 1 or re.search(r"\b(?:latest|last|newest|most recent)\b", ask.what)):
            return self.open(files[0], self.words(f"Opening {files[0]['name']}", said=said, reply=True))

        def pick(it):
            return it["name"], lambda m: self.open(it, m), it
        m = self.words("I found these. The first is the newest" if len(files) > 1 else "I found it", "" if len(files) > 1 else f"{self.whereabouts(files[0])}, changed {keep.ago(files[0]['when'])}.", [*(pick(it) for it in files), ("Show the folder", lambda m: self.folder_of(files[0], m))], said=said, reply=True, mood="found", seconds=1.8)
        self.skills.spot.point_out(m, " | ".join(os.path.basename(it["path"]) for it in files if it.get("path")))  # in the folder in front of you: ringed

    @staticmethod
    def whereabouts(it: dict) -> str:
        return {"link": it.get("url", "").split("//")[-1].split("/")[0], "text": "Words", "set": "They open together", "shell": "A part of Windows"}.get(it["kind"]) or os.path.basename(os.path.dirname(it["path"])) or it["path"]

    def open(self, it: dict, m: Message) -> None:
        self.this = it
        if it["kind"] == "set":
            m.put()
            return self.skills.reach.open_these(it["things"], m.said)
        if selection.apart(it) and (it.get("lent") or it["where"] and not (it["where"] == "zip" and it["holds"])):  # in the bin, on a phone, still in a zip
            m.put()
            return self.skills.meant.cannot([it], m.said)
        if selection.is_odd(it):  # a place of Windows, as if you had pressed it
            m.say(f"Opening {it['name']}", life=3, pic=it, said=m.said, reply=True, mood="point", seconds=1.5)
            return self.skills.steps.sees_open(it, m.said, lambda: apps.start(it))
        m.say(f"Opening {it['name']}", life=3, pic=it, said=m.said, reply=True, mood="point", seconds=1.5)
        self.skills.steps.sees_open(it, m.said, lambda: self.bag.launch(it, m))

    def folder_of(self, it: dict, m: Message) -> None:
        m.say("Opening the folder", life=3, pic={"kind": "file", "folder": True, "name": ""}, reply=True, mood="point", seconds=1.5)
        self.bag.explorer(it["path"])

    # --- your own names ----------------------------------------------------------------------------------------------
    def have(self, mine: int, name: str, it, said) -> None:
        """What a name stands for, after asking the disk."""
        if mine != self.run:
            return
        with self.skills.steps.during(self.at_step):
            self.tell_have(name, it, said)

    def tell_have(self, name: str, it, said) -> None:
        self.done()
        if not it:
            return
        if it.get("state") == "lost":
            self.words(f"I can't find “{name}” any more", f"It was {it['name']}. {it.get('why', '')}", [("Forget the name", lambda m: (m.put(), self.forget(name))), ("Leave it", lambda m: m.put())], said=said, reply=True, mood="fail", seconds=2)
        elif it["kind"] == "set":
            self.skills.reach.open_these(it["things"], said, f"“{name}” is open")
        elif it["kind"] == "text":
            self.words(f"“{name}”", it["text"], [("Copy", lambda m: self.bag.copy(it, m)), ("Close", lambda m: m.put())], said=said, reply=True, pic=it)
        else:
            self.open(it, self.words(f"Opening {it['name']}", said=said, reply=True))

    def name(self, name: str, said: str = "", ask=None) -> None:
        """What is "this"? What you chose in his bag, or the last thing the two of you had. Else he asks for it."""
        self.skills.meant.meant(ask or Ask("name", name), said, lambda things: self.call_it(name, things[0], said) if things else self.name_what(name, said), title="Which one shall I call that?", any_=True, raw=True)

    def name_what(self, name: str, said: str) -> None:
        for m in [m for m in self.list if m.waits]:
            m.put()
        self.wants = name
        self.words(f"Which one is “{name}”?", "Drop it on me: a file, a link or some text.", [("Never mind", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=3).waits = True

    def wants_all(self, n: int) -> bool:
        """Is what you drop the answer to his question? A name is for one thing: several he keeps, and still wants to know."""
        return bool(self.wants) and (n == 1 or callable(self.wants))

    def given(self, items: list) -> None:
        """You dropped what he asked for."""
        it, name, self.wants = items[0], self.wants, None
        for m in [m for m in self.list if m.waits]:
            m.put()
        if callable(name):
            return self.safely(lambda: name([it for it in items if it["kind"] == "file"] or items))
        self.call_it(name, it)

    def call_it(self, name: str, it: dict, said: str = "") -> None:
        if it.get("copy"):  # it has no file of its own: the bag throws its copies away one day, so keep one for the name
            try:
                (self.folder / "named").mkdir(parents=True, exist_ok=True)
                to = self.folder / "named" / f"{int(time.time() * 1000)}{os.path.splitext(it['path'])[1]}"
                shutil.copyfile(it["path"], to)
                it = {**keep.Store.of_file(str(to)), "name": it["name"]}
            except OSError as e:
                print(repr(e), flush=True)
                self.words("I couldn't keep that", "The picture is not there any more, or the disk is full.", reply=True, mood="fail", life=6)
                return
        if selection.is_odd(it):
            it = selection.plain(it)
        try:
            was = self.memory.keep(name, it)
        except ValueError as e:
            self.words(str(e), reply=True, mood="fail", life=6)
            return
        self.this = it
        self.words(f"This is “{tidy(name)}” now", it["name"] + (f"\nIt was {was['name']} before." if was and was["name"] != it["name"] else ""), [self.skills.undo.undoable(f"the name “{tidy(name)}”", kind="name", data=[name, was])], said=said, reply=True, pic=it, life=9, mood="love", seconds=1.6)

    def forget(self, name: str, said: str = "") -> None:
        try:
            was = self.memory.forget(name)
        except ValueError as e:
            self.words(str(e), said=said, reply=True, mood="fail", life=6)
            return
        if not was:
            self.words(f"I don't know “{name}”", said=said, reply=True, life=5)
            return
        self.words(f"I forgot “{name}”", "Only the name. The thing itself is untouched.", [self.skills.undo.undoable(f"forgetting the name “{name}”", kind="name", data=[name, was])], said=said, reply=True, life=7, mood="present", seconds=.8)

    def names(self, said: str = "") -> None:
        self.skills.recall.remembered(said)

    def one_name(self, name: str, m: Message) -> None:
        it = self.memory.names.get(name)
        if not it:
            return m.put()

        def open_(m):
            m.put()
            self.think(f"open {name}")
        m.say(f"“{name}”", f"{it['name']}\n{self.whereabouts(it)}", [("Open it", open_), ("Rename", lambda m: (m.put(), self.type(name, lambda new: self.rename(name, new), "New name"))), ("Forget it", lambda m: (m.put(), self.forget(name))), ("Back", lambda m: (m.put(), self.names()))], pic=it)

    def rename(self, old: str, new: str) -> None:
        new, it, there = tidy(new), self.memory.names.get(old), self.memory.names.get(tidy(new))
        if not it or not new or new == old:
            return self.names()
        if there:
            self.words(f"“{new}” is already {there['name']}", "", [("Other name", lambda m: (m.put(), self.type(new, lambda n: self.rename(old, n), "New name"))), ("Leave it", lambda m: m.put())], reply=True, mood="warn", seconds=2)
            return
        try:
            self.memory.keep(new, it)
            self.memory.forget(old)
        except ValueError as e:
            self.words(str(e), reply=True, mood="fail", life=6)
            return
        self.words(f"“{old}” is “{new}” now", it["name"], reply=True, pic=it, life=5, mood="love", seconds=1.2)

    # --- every picture -----------------------------------------------------------------------------------------------
    def feel_pointer(self) -> None:
        """Are you pointing at his card or one of its choices?"""
        came, nothing = self.hand.came, (0.0, 0.0, 0.0, 0.0)
        boxes = [self.frame.box if self.frame.p.x > .3 else nothing, *(c.box if not c.off else nothing for c in self.cur.chips)] if self.cur else []
        self.hand.feel(self.him.pointer_was, boxes)
        if self.hand.came and not came:  # it has just come out there: were you scrolling?
            self.rolled = self.him.wheel_at

    def step(self, dt: float) -> None:
        self.now += dt
        self.feel_pointer()
        due, self.later = [f for at, f in self.later if at <= self.now], [one for one in self.later if one[0] > self.now]
        for f in due:
            f()
        self.skills.step(dt)
        self.panel.step(dt)
        if claude.ahead.waiting:
            self.let_go(dt)
        him = self.him
        if self.soon and self.ready():
            if self.soon == "type":
                self.type("", self.then, self.hint if self.then else Talk.hint)
            else:
                self.listen(self.then)
        if self.state:
            if him.home or him.absent or self.state != "thinking" and (him.mode == "trip" or him.play and him.leaves):  # he can think on his way: a window that he opened himself makes him walk
                self.stop()
            elif self.state == "typing" and (him.quiet() > 170 or him.mode == "hop" and him.hop is not self.hopping) and not self.box.field.text().strip():  # you went on with something else
                self.stop()
            elif him.mode == "stand" and not him.play and him.fig.mood in CALM:
                self.posture()
        if not (self.list or self.gone or self.state or self.box or self.sign):
            self.was_open = self.bag.open
            self.bag.hush = False
            return
        self.turns()
        self.goals()
        for m in list(self.list):
            m.t += dt
            on = self.talking and m is self.cur
            dots = (len(self.list), self.list.index(m)) if len(self.list) > 1 else None if on else m.dots
            if dots != m.dots:
                m.dots = dots
                m.measure()
            if on and m.life and m.see > .5 and self.frame.p.x > .5 and not m.pause():
                m.life -= dt
                if m.life <= 0:
                    self.drop(m)
            self.place(m, dt)
        for m in list(self.gone):
            self.place(m, dt)
            if m.see <= 0 and not m.chips or self.frame.p.x < .04 or self.now - m.left > 1.2:
                self.gone.remove(m)
                for one in m.chips:
                    one.hide()
                    one.deleteLater()
        self.frame.step(dt)
        self.pile.step(dt)
        if self.box:
            self.box.step(dt)
        if self.list and self.bag.open and not self.sign:
            self.sign = Sign(self)
        if self.sign:
            self.sign.step(dt)
