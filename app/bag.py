"""Kettle's bag as you see it: things you drop on him stretch into his pot, up to five stand round his head like a rainbow,
more become a list, and anything can be dragged out into another program.

The look and the motion are those of preview/bag.html; what is in the bag and where files went is in keep.py; the list is a card of
cards.py; what he says about it is a message of talk.py. While he talks, his things wait in his pot (hush)."""

from __future__ import annotations

import math
import os
import threading
import time

from PyQt6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QDrag, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

import air
import cards
import keep
import look
from cards import Spring, clamp, font, mix
from look import DIM, LINE, NO, PRESS, TEXT

MOST = 5
CALM = {"idle", "ledge", "polish", "doze", "heat", "held"}  # acts that make way for holding up his lid
TILE = (112, 92, 56, 40)  # a thing with its name: size of its picture, and where its middle is


def ease(q: float) -> float:
    q = clamp(q, 0.0, 1.0)
    return q * q * (3 - 2 * q)


def lines_of(name: str, metrics: QFontMetricsF, room: float, most: int = 2) -> list[str]:
    """The name is how you know a thing. A long one keeps its beginning, its end and its kind."""
    wide = metrics.horizontalAdvance
    stem, dot, end = name.rpartition(".")
    end = dot + end if stem and len(end) <= 5 and " " not in end else ""
    stem = stem if end else name
    if wide(name) <= room:
        return [name]
    words, line, out = stem.split(" "), "", []
    for i, word in enumerate(words):
        last = end if i == len(words) - 1 else ""
        if line and wide(line + " " + word + last) > room:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    out.append(line + end)
    if len(out) <= most and all(wide(one) <= room for one in out):
        return out
    if not end and len(out) > most and all(wide(one) <= room for one in out[:most]):  # words, not a file: how they begin is enough
        line = out[most - 1]
        while " " in line and wide(line.rstrip(" ,.;:…") + "…") > room:
            line = line.rpartition(" ")[0]
        if wide(line.rstrip(" ,.;:…") + "…") <= room:
            return [*out[:most - 1], line.rstrip(" ,.;:…") + "…"]
    first, tail = "", ""
    for letter in stem:
        if wide(first + letter) > room:
            break
        first += letter
    if " " in first and stem[len(first):][:1] not in ("", " ") and len(first.rpartition(" ")[0]) > 3:  # not in the middle of a word
        first = first.rpartition(" ")[0]
    for letter in reversed(stem[len(first):]):
        if wide("…" + letter + tail + end) > room:
            break
        tail = letter + tail
    if " " in tail and len(first) + len(tail) < len(stem) and stem[-len(tail) - 1] != " " and len(tail.partition(" ")[2]) > 3:
        tail = tail.partition(" ")[2]
    return [first.rstrip(), ("" if len(first) + len(tail) >= len(stem) else "…") + tail.lstrip() + end]


def tick(p: QPainter, x: float, y: float, on: bool) -> None:
    """The small round box you choose a thing with."""
    p.setPen(QPen(QColor(look.MAIN if on else DIM), 1.4))
    p.setBrush(QColor(look.MAIN if on else look.CARD))
    p.drawEllipse(QPointF(x, y), 7.5, 7.5)
    if on:
        p.setPen(QPen(QColor(cards.ON), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline([QPointF(x - 3.4, y + .2), QPointF(x - 1, y + 2.7), QPointF(x + 3.5, y - 2.5)])


class Tile:
    def __init__(self, it: dict) -> None:
        self.it, self.a, self.r, self.s, self.grow = it, Spring(-math.pi / 2, 95, .86), Spring(0, 120, .8), Spring(0, 170, .82), Spring(0, 300, .8)
        self.free, self.turn, self.spin, self.was, self.x, self.y, self.key, self.image = 0.0, 0.0, 0.0, None, 0.0, 0.0, None, None


class Row(QWidget):
    """One line of the list."""

    def __init__(self, bag, it: dict) -> None:
        super().__init__()
        self.bag, self.it, self.at, self.taken = bag, it, None, False
        self.setFixedHeight(46)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName(it["name"])

    def paintEvent(self, e) -> None:
        p, w, it = QPainter(self), self.width(), self.it
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if self.underMouse() or it in self.bag.chosen:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(PRESS))
            p.drawRoundedRect(self.rect(), 8, 8)
        p.setOpacity(.35 if self.taken or it["state"] in ("busy", "lost") else 1)
        p.drawImage(QRectF(9, 7, 26, 32), self.bag.sheet(it))
        p.setOpacity(.45 if self.taken else 1)
        for text, y, size, weight, colour in ((it["name"], 4, look.BODY, QFont.Weight.DemiBold, TEXT), (self.bag.where(it), 23, look.TINY, QFont.Weight.Normal, NO if it["state"] == "lost" else look.SOFT if self.underMouse() or it in self.bag.chosen else DIM)):
            f = font(size, weight)
            p.setFont(f)
            p.setPen(QColor(colour))
            p.drawText(QRectF(46, y, w - 78, 20), Qt.AlignmentFlag.AlignVCenter, cards.between(text, f, w - 78) if it["kind"] == "file" else QFontMetricsF(f).elidedText(text, Qt.TextElideMode.ElideRight, w - 78))
        p.setOpacity(1)
        if self.underMouse() or self.bag.chosen:
            tick(p, w - 19, 23, it in self.bag.chosen)

    def enterEvent(self, e) -> None:
        self.update()

    def leaveEvent(self, e) -> None:
        self.update()

    def mousePressEvent(self, e) -> None:
        self.at = e.globalPosition() if e.button() == Qt.MouseButton.LeftButton else None
        e.accept()

    def mouseMoveEvent(self, e) -> None:
        if self.at and (e.globalPosition() - self.at).manhattanLength() > 6:
            self.at, self.taken = None, True
            self.update()
            self.bag.drag_out(self.it, self)

    def mouseReleaseEvent(self, e) -> None:
        if self.at:
            self.at = None
            if self.bag.chosen or e.position().x() > self.width() - 36 or e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                return self.bag.choose(self.it)
            self.bag.detail(self.it)


class Bag(QObject):
    looked, tells, found = pyqtSignal(list, bool), pyqtSignal(int, str), pyqtSignal(int, object)

    def __init__(self, him, folder) -> None:
        super().__init__(him)
        self.him, self.store, self.now = him, keep.Store(folder), 0.0
        self.hush = False
        self.deck = cards.Deck(self.mouth, him.screen_, self.girth, self.over_him, self.card_gone, lambda: self.hush)
        self.arch, self.gulps = air.Air(self.mouse), air.Air()
        self.open, self.look, self.tiles, self.folded, self.hover, self.press, self.away, self.chosen, self.pick = False, "arch", {}, False, None, None, [], [], None
        self.near, self.gaze, self.swallows, self.later, self.sheets = None, None, [], [], {}
        self.list, self.card, self.note, self.box, self.hunt, self.checking, self.last = None, None, None, None, None, False, him.mouth_now()
        self.sheet({"kind": "text", "name": ""})  # the first one takes a moment: better now than when you drop something
        self.looked.connect(self.checked)
        self.tells.connect(self.searching)
        self.found.connect(self.searched)

    # --- where things are --------------------------------------------------------------------------
    def mouth(self) -> tuple[float, float]:
        return self.him.mouth_now()

    def size(self) -> tuple[float, float]:
        """How wide and how high the arch is: he may be larger than his usual 60."""
        more = max(0, self.him.size_ - 60)
        return 124 + more * .5, 106 + more * .8

    def girth(self, up: bool = False) -> float:
        wide, high = self.size()
        if self.open and self.look == "arch" and self.store.items:
            return high + 40 if up else wide + 46
        return self.him.size_ * .5

    def over_him(self, at) -> bool:
        x, y = self.mouth()
        return math.hypot(at.x() - x, at.y() - y) < self.him.size_ * .8

    def spots(self, n: int) -> list[float]:
        return [-math.pi / 2 + (i - (n - 1) / 2) * math.pi / 4 for i in range(n)]

    def fits(self) -> bool:
        n, (mx, my), (wide, high), a = len(self.store.items), self.mouth(), self.size(), self.him.screen_()
        return n <= MOST and all(a[0] + 48 < mx + wide * math.cos(t) < a[2] - 48 and my + high * math.sin(t) > a[1] + 42 for t in self.spots(n))

    # --- how a thing looks ---------------------------------------------------------------------------
    def sheet(self, it: dict) -> QImage:
        """Its small sheet of paper, 44 by 54, drawn by preview/bag-things.js."""
        key = keep.look_of(it)
        if key not in self.sheets:
            image = QImage(176, 216, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            p = QPainter(image)
            p.scale(4, 4)
            self.him.fig.trace(p, self.him.fig.ask("sheet", *key))
            p.end()
            self.sheets[key] = image.scaled(132, 162, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self.sheets[key]

    def where(self, it: dict) -> str:
        if it["state"] == "busy":
            return "Looking for it…"
        if it["state"] == "lost":
            return "Can't find it"
        if it["kind"] == "text":
            return "Words you kept"
        if it["kind"] == "link":
            return it["url"].split("//")[-1].split("/")[0]
        return "A copy I keep" if it.get("copy") else os.path.basename(os.path.dirname(it["path"])) or os.path.dirname(it["path"])

    def picture(self, t: Tile) -> QImage:
        """A thing with its name under it."""
        it, k = t.it, self.him.devicePixelRatio()
        on, near = it in self.chosen, t is self.hover
        key = it["name"], it["state"], it in self.away, k, near, on, bool(self.chosen)
        if t.key != key:
            t.key = key
            w, h, mx, my = TILE
            t.image = image = QImage(math.ceil(w * k), math.ceil(h * k), QImage.Format.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(k)
            image.fill(0)
            p = QPainter(image)
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            box = QRectF(mx - 14.5, my - 33, 29, 36)
            p.setPen(Qt.PenStyle.NoPen)
            for i in (3, 2, 1):
                p.setBrush(QColor(6, 9, 13, 26))
                p.drawRoundedRect(box.adjusted(2 - i * .5, 1, i * .5 - 1.5, i), 3, 3)
            p.setOpacity(.4 if it["state"] else 1)
            p.drawImage(box, self.sheet(it))
            p.setOpacity(1)
            f = font(look.TINY, QFont.Weight.DemiBold)
            m, lost = QFontMetricsF(f), it["state"] == "lost"
            text = ["Looking…"] if it["state"] == "busy" else (["Can't find"] if lost else []) + lines_of(it["name"], m, 74, 1 if lost else 2)[:1 if lost else 2]
            wide = max(m.horizontalAdvance(one) for one in text) + 12
            name = QRectF(mx - wide / 2, my, wide, 14 * len(text) + 5)
            cards.plate(p, name, 7, look.FOCUS if near or on else LINE, 3)
            p.setFont(f)
            p.setPen(QColor(NO if lost else TEXT))
            for i, one in enumerate(text):
                p.drawText(QRectF(0, name.top() + 2 + 14 * i, 2 * mx, 14), Qt.AlignmentFlag.AlignCenter, one)
            if near or self.chosen:
                tick(p, mx + 15, my - 31, on)
            p.end()
        return t.image

    # --- open and shut -----------------------------------------------------------------------------------
    def toggle(self, yes: bool | None = None) -> None:
        yes = not self.open if yes is None else yes
        him = self.him
        if yes == self.open or yes and (him.home or him.absent or him.ghost):
            return
        self.open = yes
        if not yes:
            self.choose(None)
            if self.list:
                self.list.put()
            if self.card:
                self.card.put()
            return
        him.disturb(time.perf_counter())
        him.talk.panel.shut()  # also when there is nothing in it: he has to be able to say so
        if self.note and self.note.reply:  # "Kept Brief.pdf": you see it for yourself now
            self.note.put()
        if not self.store.items:
            self.open = False
            self.toast("My bag is empty", "Drop a file, a link, a picture or some text on me.")
            return
        self.look = "arch" if self.fits() else "list"
        if self.look == "list":
            self.show_list()
        else:
            self.release(True)
        self.check()

    def all_in(self) -> None:
        """He leaves: everything back into his pot."""
        self.toggle(False)
        self.deck.all_in()
        self.him.talk.clear()

    @property
    def arched(self) -> bool:
        """Should his things stand round his head right now?"""
        return self.open and self.look == "arch" and not self.folded and not self.hush

    def full(self) -> bool:
        """Do things or words still stand round his head? Asked when he wants to travel; they go in first."""
        self.folded = True
        return bool(self.tiles) or self.him.talk.busy()

    def release(self, all_: bool = False) -> None:
        n = 0
        for it in self.store.items[:MOST]:
            t = self.tiles.get(it["id"])
            if not t:
                t = self.tiles[it["id"]] = Tile(it)
            elif not all_:
                n += 1
                continue
            t.free = self.now + (.16 + n * .05 if all_ else 0)
            n += 1

    def changed(self) -> None:
        if self.open and self.look == "arch" and not self.store.items:  # nothing left to hold up his lid for
            self.toggle(False)
        if any(it not in self.store.items for it in self.chosen):
            self.chosen = [it for it in self.chosen if it in self.store.items]
            self.show_chosen()
        if self.open and self.look == "arch":
            self.release()
        self.refill()

    # --- every picture --------------------------------------------------------------------------------------
    def step(self, dt: float) -> None:
        self.now += dt
        due, self.later = [f for at, f in self.later if at <= self.now], [one for one in self.later if one[0] > self.now]
        for f in due:
            f()
        him = self.him
        travels = him.mode == "trip"
        if self.folded and not travels and not (him.play and him.leaves):
            self.folded = False
            if self.open and self.look == "arch":
                self.release(True)
        if self.open and self.look == "arch" and him.mode == "stand" and not him.play and not self.away and not self.fits():
            self.choose(None)
            self.look = "list"
            self.show_list()
        if self.arched and him.mode in ("stand", "held") and not him.play and him.fig.mood in CALM:
            him.fig.feel("rack")
        elif him.fig.mood == "rack" and not self.arched and not self.tiles:
            him.fig.feel("held" if him.mode == "held" else "idle")
        if self.open and him.napping or him.quiet() > 170 and self.open:
            self.toggle(False)
        self.look_at()
        self.lay(dt)
        self.swallowing(dt)
        self.deck.step(dt, him.size_)
        for c in self.deck.cards:
            c.hand.feel(him.pointer_was, [c.box])

    def look_at(self) -> None:
        """His eyes follow what you bring, or the pointer while he shows his things."""
        him, to = self.him, self.near
        if not to and him.fig.mood == "rack" and him.pointer_was:
            to = him.pointer_was
        gaze = None
        if to:
            x, y = self.mouth()
            gaze = round(clamp((to[0] - x) / 170, -1, 1), 1), round(clamp((to[1] - y) / 130, -1, 1), 1)
        if gaze != self.gaze:
            self.gaze = gaze
            him.fig.check(him.fig.js.evaluate(f"a.gaze = {list(gaze) if gaze else 'null'}"))

    def lay(self, dt: float) -> None:
        if not self.tiles:
            if self.arch.draw:
                self.arch.fold()
                self.box = None
            self.last = self.mouth()
            return
        items, (mx, my), (wide, high) = self.store.items, self.mouth(), self.size()
        shown, out = items[:MOST], self.arched
        at, move = self.spots(len(shown)), (mx - self.last[0]) / max(dt, .004)
        self.last = mx, my
        for number, t in list(self.tiles.items()):
            i = next((n for n, it in enumerate(shown) if it is t.it), -1)
            on, was = out and i >= 0 and self.now > t.free, t.a.x * wide * t.r.x
            if on:
                t.r.to, t.a.to, t.s.to = 1.0, at[i], 1.0
            elif i < 0 and out:
                t.s.to = 0.0
            else:
                t.r.to, t.s.to = 0.0, clamp(t.r.x * 2.4 - .25, 0, 1)
            t.r.k, t.r.z = (120, .8) if on else (210, 1.0)
            t.grow.to = 1.0 if t is self.hover else 0.0
            for one in (t.a, t.r, t.s, t.grow):
                one.step(dt)
            v = (t.a.x * wide * t.r.x - was) / max(dt, .004) + clamp(move, -4000, 4000)  # pushed by its own movement and his
            t.spin -= clamp(v - (v if t.was is None else t.was), -120, 120) * .0022
            t.was, n = v, max(1, math.ceil(dt / .008))
            for _ in range(n):
                t.spin += (-t.turn * 90 - t.spin * 9) * dt / n
                t.turn += t.spin * dt / n
            t.turn, r = clamp(t.turn, -.3, .3), t.r.x
            t.x, t.y = mx + wide * math.cos(t.a.x) * r, my + high * math.sin(t.a.x) * r + 1.6 * math.sin(self.now * 1.5 + number) * clamp(r, 0, 1)
            if t.s.x < .03 and (i < 0 or not out and r < .15):
                del self.tiles[number]
                if self.hover is t:
                    self.hover = None
        box = mx - wide - 66, my - high - 52, mx + wide + 66, my + 66
        if box != self.box or not self.arch.draw:
            self.box = box
            self.arch.spread(*box, self.draw_arch)
        else:
            self.arch.paint()

    def draw_arch(self, p: QPainter) -> None:
        w, h, x, y = TILE
        for t in self.tiles.values():
            size = clamp(t.s.x, 0, 1.1) * (1 + .07 * t.grow.x)
            if size > .03:
                p.save()
                p.translate(t.x, t.y)
                p.rotate(math.degrees(t.turn))
                p.scale(size, size)
                p.setOpacity(clamp(t.s.x * 2, 0, 1) * (.4 if t.it in self.away else 1))
                p.drawImage(QPointF(-x, -y), self.picture(t))
                p.restore()

    def tile_at(self, x: float, y: float) -> Tile | None:
        return next((t for t in reversed(self.tiles.values()) if t.r.x > .5 and abs(x - t.x) < 43 and -41 < y - t.y < 34), None)

    def mouse(self, what: str, x: float, y: float) -> None:
        """The mouse on the arch."""
        t = self.tile_at(x, y)
        if what == "press":
            self.press = t and (t, x, y)
        elif what == "move" and self.press and math.hypot(x - self.press[1], y - self.press[2]) > 6:
            t, self.press = self.press[0], None
            self.drag_out(t.it, self.him)
        elif what == "release" and self.press:
            t, self.press = self.press[0], None
            if self.chosen or math.hypot(x - t.x - 15, y - t.y + 31) < 12 or QGuiApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier:
                return self.choose(t.it)
            self.detail(t.it)
        self.hover = t if what in ("move", "press") else None

    # --- onto him --------------------------------------------------------------------------------------------
    def coming(self, x: float, y: float) -> bool:
        """Something is dragged over him."""
        him = self.him
        if self.away or him.home or him.ghost or him.mode not in ("stand", "hop"):
            return False
        self.near = x, y
        if him.fig.mood in CALM | {"love", "drum", "squish", "land", "sleep", "purr", "gulp"} and not him.play:
            him.napping = False
            him.disturb(time.perf_counter())
            him.fig.feel("gape")
        return True

    def going(self) -> None:
        self.near = None
        if self.him.fig.mood == "gape" and not self.swallows:
            self.him.fig.feel("idle")

    def drop(self, mime, x: float, y: float) -> bool:
        """You let go over him. What it is must be read now, the rest can wait."""
        got = [] if self.away else self.store.read(mime)
        self.near = None
        if not got:
            self.going()
            return False
        if len(got) > 60:
            self.going()
            self.say(f"{len(got)} things at once is too much for me", "Up to 60 fit in one go. A folder counts as one thing.", life=7)
            return False
        # all of it goes in as one movement: a hand of up to five sheets spreads out and runs into his pot, one close behind the other
        n = min(len(got), MOST)
        sheets = []
        for i, new in enumerate(got[:n]):
            side = i - (n - 1) / 2
            sheets.append({"image": self.sheet(new), "x": x - 22 + side * 13, "y": y - 27 + side * side * 1.6, "turn": side * 7, "from": x - 22, "t": -(.16 + i * .08) / .62 if n > 1 else 0.0})
        self.swallows.append({"sheets": sheets, "age": 0.0, "got": got})
        return True

    def swallowing(self, dt: float) -> None:
        """Things stretch into his pot, strip by strip."""
        if not self.swallows:
            if self.gulps.draw:
                self.gulps.fold()
            return
        him = self.him
        if him.fig.mood in CALM and not him.play and not (self.open and self.look == "arch"):
            him.fig.feel("gape")
        for hand in self.swallows:
            hand["age"] += dt
            for n in hand["sheets"]:
                n["t"] += dt / .62
        done = [hand for hand in self.swallows if all(n["t"] >= 1 for n in hand["sheets"])]
        self.swallows = [hand for hand in self.swallows if hand not in done]
        for hand in done:
            self.kept(hand["got"])
        if self.swallows:
            mx, my = self.mouth()
            sheets = [n for hand in self.swallows for n in hand["sheets"]]
            xs, ys = [n["x"] for n in sheets], [n["y"] for n in sheets]
            self.gulps.spread(min(mx - 20, *xs) - 14, min(my - 20, *ys) - 14, max(mx + 20, *(x + 44 for x in xs)) + 14, max(my + 20, *(y + 54 for y in ys)) + 14, self.draw_gulps)

    def draw_gulps(self, p: QPainter) -> None:
        mx, my = self.mouth()
        for hand in self.swallows:
            out = ease(hand["age"] / .16)
            for n in reversed(hand["sheets"]):  # the first to go lies on top
                image, count, over = n["image"], 54, n["y"] + 27 < my
                deep, t = image.height() / count, max(0.0, n["t"])
                left = mix(n["from"], n["x"], out)
                turn = n["turn"] * out * (1 - ease(t / .4))

                def at(u):
                    q = ease((t - ((1 - u) if over else u) * .42) / .58)
                    return mix(left + 22, mx, 1 - (1 - q) ** 2), mix(n["y"] + u * 54, my, q * q), mix(44, .16 * self.him.size_, min(1, q * 1.25)), q
                if turn:
                    p.save()
                    p.translate(left + 22, n["y"] + 54)
                    p.rotate(turn)
                    p.translate(-left - 22, -n["y"] - 54)
                if t <= 0:
                    p.drawImage(QRectF(left, n["y"], 44, 54), image)
                else:
                    for i in range(count):
                        a, b = at(i / count), at((i + 1) / count)
                        if min(a[3], b[3]) < .995:
                            p.drawImage(QRectF((a[0] + b[0]) / 2 - a[2] / 2, min(a[1], b[1]), a[2], abs(b[1] - a[1]) + .8), image, QRectF(0, i * deep, image.width(), deep))
                if turn:
                    p.restore()

    def kept(self, got: list) -> None:
        """It is in. He says so once, and Undo is for exactly what was new."""
        if self.him.talk.wants_all(len(got)):  # he asked for it
            if self.him.fig.mood in ("gape", "idle"):
                self.him.fig.feel("gulp", 1)
            return self.him.talk.given(got)
        fresh = []
        for new in got:
            it, first = self.store.add(new)
            if first:
                fresh.append(it)
        if not self.swallows and self.him.fig.mood in ("gape", "idle"):
            self.him.fig.feel("gulp", 1.5)
        self.changed()
        self.him.talk.this = it
        if self.open and fresh:  # you see it take its place
            return
        if not fresh:
            return self.toast(f"I already have {it['name']}" if len(got) == 1 else f"I already have all {len(got)} of them", "I moved it to the front." if len(got) == 1 else "I moved them to the front.")
        many, it = len(fresh), fresh[0]
        line = {"text": "I kept a copy of the words.", "link": "I kept the address."}.get(it["kind"], "I kept a copy." if it.get("copy") else "It stays where it is. I only remember the place.")
        self.toast(f"Kept {many} things" if many > 1 else f"Kept {it['name']}", "They stay where they are." if many > 1 else line, [self.him.talk.skills.undo.undoable(f"bagging {it['name'][:40]}" if many == 1 else f"bagging {many} things", kind="bagin", data=[one["id"] for one in fresh])], pic=it if many == 1 else None)

    # --- out of the bag ------------------------------------------------------------------------------------------
    def ready(self, items: list) -> list:
        """Those that are really there, right before they are used: a file may have moved since he last looked."""
        self.settle([(it["id"], keep.check(it)) for it in items if it["kind"] == "file" and it["state"] != "busy" and keep.near(it["path"])])
        return [it for it in items if not it["state"]]

    def drag_out(self, it: dict, source) -> None:
        """Into any other program, with everything you chose. It only ever gets a copy: the files themselves are never moved, and the things stay in the bag."""
        lost, self.away = it["state"], self.chosen[:] if it in self.chosen else [it]
        try:
            self.away = items = self.ready(self.away)
            if not items:
                if lost:
                    self.toast(f"I can't find {it['name']} right now", "Click it, and I can search for it.")
                return
            drag, k = QDrag(source), self.him.devicePixelRatio()
            drag.setMimeData(keep.out(items))
            drag.setPixmap(self.handful(items, k))
            drag.setHotSpot(QPoint(22, 27))
            done = drag.exec(Qt.DropAction.CopyAction)
        finally:
            self.away, self.press, self.hover = [], None, None
            self.later.append((self.now, self.refill))  # not now: the line you dragged is still at work
        if done != Qt.DropAction.IgnoreAction:
            self.choose(None)
            if not (self.open and self.look == "arch") and self.him.fig.mood in CALM:
                self.him.fig.feel("done", 1.3)

    def handful(self, items: list, k: float) -> QPixmap:
        """What hangs on the pointer: the sheet, or a few with their number."""
        n = min(len(items), 3)
        image = QPixmap(round((58 + 5 * n) * k), round((62 + 4 * n) * k))
        image.setDevicePixelRatio(k)
        image.fill(Qt.GlobalColor.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        for i in reversed(range(n)):
            p.drawImage(QRectF(5 * i, 4 * i, 44, 54), self.sheet(items[i]))
        if len(items) > 1:
            f, text = font(look.TINY, QFont.Weight.Bold), str(len(items))
            wide = max(20, QFontMetricsF(f).horizontalAdvance(text) + 12)
            box = QRectF(36, 42, wide, 20)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.MAIN))
            p.drawRoundedRect(box, 10, 10)
            p.setFont(f)
            p.setPen(QColor(cards.ON))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.end()
        return image

    # --- several at once ---------------------------------------------------------------------------------------------
    def choose(self, it: dict | None) -> None:
        """Choose a thing, or not any more. None: nothing is chosen."""
        if it is None:
            if not self.chosen:
                return
            self.chosen = []
        elif it in self.chosen:
            self.chosen = [i for i in self.chosen if i is not it]
        else:
            self.chosen = [*self.chosen, it]
        self.show_chosen()

    def choose_all(self) -> None:
        want = self.wanted() if self.list else self.store.items
        self.chosen = [*self.chosen, *(it for it in want if it not in self.chosen)]
        self.show_chosen()

    def acts(self) -> list:
        """What you can do with what you chose."""
        n, want = len(self.chosen), self.wanted() if self.list else self.store.items
        return [("Take out", lambda *_: self.take_out(self.chosen)), ("Copy", lambda *_: self.copy_chosen()), *([("Open", lambda *_: self.open_chosen())] if n <= MOST else []),
                *([("All", lambda *_: self.choose_all())] if any(it not in self.chosen for it in want) else [])]

    def show_chosen(self) -> None:
        """In the list the buttons take the place of the search field, so that nothing moves under the pointer. Round his head they come on a card."""
        n, card = len(self.chosen), self.list
        if card and card.out:
            card.leave()
            card.body.findChild(QLabel, "title").setText(f"{n} chosen" if n else "In my bag")
            old = card.tools.layout()
            while old.count():
                one = old.takeAt(0).widget()
                if one:
                    one.hide()
                    one.deleteLater()
            for i, (name, do) in enumerate(self.acts() if n else []):
                b = QPushButton(name)
                if not i:
                    b.setObjectName("main")
                b.clicked.connect(do)
                old.addWidget(b)
            card.seek.setVisible(not n)
            card.tools.setVisible(bool(n))
            for row in card.scroll.widget().findChildren(Row):
                row.update()
            card.fit()
        elif n and self.pick and self.pick.out:
            self.pick.say(f"{n} chosen", self.acts())
        elif n:
            self.pick = self.deck.add(f"{n} chosen", self.acts())
        elif self.pick:
            self.pick.put()

    def copy_chosen(self) -> None:
        items = self.ready(self.chosen)
        if items:
            QGuiApplication.clipboard().setMimeData(keep.out(items))
            self.toast(f"Copied {len(items)} things" if len(items) > 1 else f"Copied {items[0]['name']}", "Paste it anywhere." if len(items) == 1 else "Paste them anywhere.", life=3)
        self.choose(None)

    def open_chosen(self) -> None:
        items = self.ready(self.chosen)
        self.choose(None)
        for it in items:
            self.launch(it)

    def in_use(self) -> bool:
        """Are you busy with the bag or a card right now?"""
        return bool(self.away or self.hover or self.near or self.him.talk.in_use() or any(c.out and c.pause() for c in self.deck.cards))

    # --- the list ---------------------------------------------------------------------------------------------------
    def show_list(self) -> None:
        def fill(card, rows) -> None:
            card.seek = QLineEdit()
            card.seek.setPlaceholderText("Search")
            card.seek.setAccessibleName("Search the bag")
            card.seek.textChanged.connect(lambda _: self.refill())
            line = QVBoxLayout()
            line.setContentsMargins(8, 0, 8, 6)
            card.tools = QWidget()
            card.tools.setFixedHeight(34)
            acts = QHBoxLayout(card.tools)
            acts.setContentsMargins(0, 0, 0, 0)
            acts.setSpacing(7)
            acts.setAlignment(Qt.AlignmentFlag.AlignLeft)
            card.tools.hide()
            card.seek.setFixedHeight(34)
            line.addWidget(card.seek)
            line.addWidget(card.tools)
            rows.addLayout(line)
            card.scroll = QScrollArea()
            card.scroll.setWidgetResizable(True)
            card.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            rows.addWidget(card.scroll)
            card.ends = cards.Ends(card.scroll)
            self.rows_into(card, self.store.items)
        self.list = self.deck.add("In my bag", sort="list", fill=fill)
        self.list.back = self.step_back

    def step_back(self) -> bool:
        """Escape: first what you chose, then what you searched for, then the list itself."""
        if self.chosen:
            self.choose(None)
        elif self.list and self.list.seek.text():
            self.list.seek.clear()
        else:
            return False
        return True

    def wanted(self) -> list:
        """What the search leaves over."""
        want = self.list.seek.text().strip().lower()
        return [i for i in self.store.items if want in f"{i['name']} {self.where(i)} {i['kind']}".lower()]

    def rows_into(self, card, items) -> None:
        inside = QWidget()
        rows = QVBoxLayout(inside)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(1)
        for it in items:
            rows.addWidget(Row(self, it))
        if not items:
            none = card.label("Nothing like that in here." if self.store.items else "Empty. Drop something on me.", "more")
            none.setContentsMargins(8, 12, 8, 12)
            rows.addWidget(none)
        rows.addStretch()
        was, old = card.scroll.verticalScrollBar().value(), card.scroll.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        card.scroll.setWidget(inside)
        card.scroll.setFixedHeight(max(46, min(304, 47 * len(items))))
        card.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn if 47 * len(items) > 304 else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # known before it is shown, so no name changes
        inside.show()
        card.scroll.verticalScrollBar().setValue(was)

    def refill(self) -> None:
        card = self.list
        if not card or not card.out or self.away:  # never while one of its lines is being dragged
            return
        self.rows_into(card, self.wanted())
        card.fit()

    def card_gone(self, card) -> None:
        if card is self.list:
            self.list, self.chosen, self.open = None, [], False if self.look == "list" else self.open
        if card is self.pick:
            self.pick = None
            self.choose(None)

    def put_away(self, card) -> None:
        """One of his messages went back in."""
        if card is self.card:
            self.card = None
        if card is self.note:
            self.note = None
        if self.hunt and self.hunt["card"] is card:
            self.hunt["stop"] = True

    # --- what he says about it --------------------------------------------------------------------------------------------
    def say(self, title: str, text: str = "", acts=(), **more):
        """A message out of his pot. While he is away there is none; what happened shows in the bag."""
        him = self.him
        if him.home or him.absent:
            return None
        if him.fig.mood in CALM - {"held"} and not him.play and not self.arched and not him.talk.state and "mood" not in more:
            him.tell(aim=(self.deck.side, -1))
            him.fig.feel("present", .9)
        return him.talk.words(title, text, acts, **more)

    def toast(self, title: str, text: str = "", acts=(), life: float = 5, own: bool = False, pic=None) -> None:
        """A short one about the bag; the next takes its place. own: he says it by himself, so it waits its turn."""
        if self.note and self.note.out:
            self.note.say(title, text, acts, life, reply=not own, pic=pic)
        else:
            self.note = self.say(title, text, acts, life=life, reply=not own, pic=pic)

    def detail(self, it: dict) -> None:
        """What he knows about a thing, and what you can do with it."""
        if self.card and self.card.out:
            same = self.card.it is it
            self.card.put()
            if same:
                return
        lost, link, words = it["state"] == "lost", it["kind"] == "link", it["kind"] == "text"
        take_out = "Take it out", lambda c: (c.put(), self.take_out(it))
        if it["state"] == "busy":
            return
        if lost:
            text, acts = f"It was in {self.short(os.path.dirname(it['path']))}. {it.get('why', '')}", [("Search this PC", lambda c: self.search(it, c)), take_out]
        elif words:
            text, acts = it["text"], [("Copy", lambda c: self.copy(it, c)), take_out]
        elif link:
            text, acts = it["url"], [("Open", lambda c: self.start(it, c)), ("Copy", lambda c: self.copy(it, c)), take_out]
        else:
            about = "I keep a copy, because it had no file of its own." if it.get("copy") else self.short(os.path.dirname(it["path"])) + (f"\nYou always get the newest version: changed {keep.ago(it['changed'])}." if it.get("changed") and not it.get("folder") else "")
            text, acts = about, [("Open", lambda c: self.start(it, c)), ("Show the folder", lambda c: self.reveal(it, c)), *([("Work on it", lambda c: self.work_on(it, c))] if self.him.talk.skills.handy.file_acts(it) else []), take_out]
        self.him.talk.this = it
        self.card = self.say(it["name"], text, acts, reply=True, pic=it)
        if self.card:
            self.card.it = it

    def work_on(self, it: dict, card) -> None:
        card.say(it["name"], "", self.him.talk.skills.handy.file_acts(it), reply=True, pic=it)

    @staticmethod
    def short(path: str) -> str:
        home = os.path.expanduser("~")
        path = path[len(home) + 1:] if path.lower().startswith(home.lower() + "\\") else path
        return path if len(path) < 60 else path[:24] + "…" + path[-32:]

    def start(self, it: dict, card) -> None:
        card.put()
        if self.ready([it]):
            self.launch(it)

    def launch(self, it: dict, card=None) -> bool:
        if not QDesktopServices.openUrl(QUrl(it["url"]) if it["kind"] == "link" else QUrl.fromLocalFile(it["path"])):
            what = f"I couldn't open {it['name']}", "Windows has no program for it, or the file is gone."
            card.say(*what, reply=True, mood="fail", seconds=2.4) if card else self.say(*what, reply=True, mood="fail", seconds=2.4)
            return False
        return True

    def reveal(self, it: dict, card) -> None:
        card.put()
        if self.ready([it]):
            self.explorer(it["path"])

    @staticmethod
    def explorer(path: str) -> None:
        threading.Thread(target=lambda: air.show_in_folder(path), daemon=True).start()

    def copy(self, it: dict, card) -> None:
        QGuiApplication.clipboard().setMimeData(keep.out(it))
        card.say("Copied", life=1.6)

    def take_out(self, items: dict | list) -> None:
        items = [it for it in ([items] if isinstance(items, dict) else items) if it in self.store.items]
        if not items:
            return
        gone = [(it, self.store.remove(it)) for it in items]
        self.changed()

        files = [it for it in items if it["kind"] == "file" and not it.get("copy")]
        self.toast(f"{len(items)} things are out of the bag" if len(items) > 1 else f"{items[0]['name']} is out of the bag", "" if not files else "The files themselves are untouched." if len(files) > 1 else "The file itself is untouched.", [self.him.talk.skills.undo.undoable(f"taking {items[0]['name'][:40]} out of my bag" if len(items) == 1 else f"taking {len(items)} things out of my bag", kind="bagout", data=[[{k: v for k, v in it.items() if k not in ("state", "why")}, at] for it, at in gone])], 7, pic=items[0] if len(items) == 1 else None)

    # --- files that moved -----------------------------------------------------------------------------------------------------
    def check(self) -> None:
        """Are they all still there? Asked in the background: a network disk may take a while."""
        files = [it for it in self.store.items if it["kind"] == "file" and it["state"] != "busy"]
        if files and not self.checking:
            self.checking = True
            asked = [(it["id"], dict(it)) for it in files]
            threading.Thread(target=lambda: self.looked.emit([(n, keep.check(it)) for n, it in asked], True), daemon=True).start()

    def checked(self, got: list, _) -> None:
        self.checking = False
        self.settle(got)

    def settle(self, got: list) -> None:
        """What he found out about where the files are."""
        moved, lost, news = [], [], False
        by = {it["id"]: it for it in self.store.items}
        for number, now in got:
            it = by.get(number)
            if not it or it["state"] == "busy":
                continue
            before, was = it["state"], it["name"]
            news = news or any(it.get(k) != v for k, v in now.items() if k != "why")
            it.update(now)
            if now.get("path"):
                moved.append((it, was))
            if it["state"] == "lost" and before != "lost":
                lost.append(it)
        if news:
            self.store.save()
            self.changed()
        if moved:
            it, was = moved[0]
            self.toast(f"{len(moved)} files had moved. I found them" if len(moved) > 1 else f"{was} is now called {it['name']}" if was != it["name"] else f"{was} had moved. I found it", "" if len(moved) > 1 else f"It is in {self.short(os.path.dirname(it['path']))}.", own=True)
        if lost and self.open:  # his things show it themselves; click one and he can search for it
            return
        if len(lost) == 1:
            it = lost[0]
            self.say(f"I can't find {it['name']}", f"It was in {self.short(os.path.dirname(it['path']))}. {it['why']}", [("Search this PC", lambda c: self.search(it, c)), ("Take it out", lambda c: (c.put(), self.take_out(it)))])
        elif lost:
            self.say(f"I can't find {len(lost)} files", "They are marked in the bag. Click one, and I can search for it.", life=9)

    def search(self, it: dict, card) -> None:
        if self.hunt or it not in self.store.items:
            return card.say("One search at a time", "I am still looking for something else.", life=4)
        it["state"] = "busy"
        self.hunt = hunt = {"it": it, "card": card, "stop": False}
        card.say(f"Looking for {it['name']}", "Starting", bar=True)
        self.changed()
        self.him.fig.js.evaluate("a.fire = i => .5 + .5 * Math.sin(a.t * 9 - i)")  # the holes in his pot run round while he looks
        name, path, number = it["name"], it["path"], it["id"]
        threading.Thread(target=lambda: self.found.emit(number, keep.search(name, path, lambda place: self.tells.emit(number, place), lambda: hunt["stop"])), daemon=True).start()

    def searching(self, number: int, place: str) -> None:
        if self.hunt and self.hunt["it"]["id"] == number and self.hunt["card"].out:
            self.hunt["card"].line(place)

    def searched(self, number: int, path) -> None:
        hunt, self.hunt = self.hunt, None
        self.him.fig.js.evaluate("a.fire = null")
        if not hunt:
            return
        it, card = hunt["it"], hunt["card"]
        if it["state"] != "busy":  # you gave it to him again meanwhile
            return card.put()
        it["state"] = "" if path else "lost"
        if path:
            it.update(keep.Store.of_file(path))
            self.store.save()
        self.changed()
        if it not in self.store.items or hunt["stop"] and not path:
            return
        if self.him.fig.mood in CALM and not self.him.talk.state:
            self.him.fig.feel("found" if path else "fail", 1.8)
        title, text = (f"Found {it['name']}", f"It is in {self.short(os.path.dirname(path))}.") if path else (f"No luck with {it['name']}", "It is not in your own folders under this name.")
        acts = () if path else [("Take it out", lambda c: (c.put(), self.take_out(it)))]
        if card.out:
            card.say(title, text, acts, 8 if path else 0)
        else:
            self.say(title, text, acts, life=8)
