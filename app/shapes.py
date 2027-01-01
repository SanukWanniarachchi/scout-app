"""The shapes an answer can have besides words: a table, bars, a line, the parts of one whole, a day, dates, a checklist and steps,
and a list of files in which you choose before he does something with them.

They look and work as in preview/shapes.html. A shape draws itself on a message (talk.Message) in three pieces: the top, which stays,
the middle, which scrolls when the screen is too low for all of it, and the foot. Every chart can also be seen as a table.
made() turns what Claude gives into a shape. Anything that is not exactly right gives nothing, and then the words are shown as before."""

from __future__ import annotations

import math
import re
import time
from datetime import date

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QTextLayout, QTextOption

import look
from cards import Spring, Turning, clamp, code, cross, font
from look import BIG, BODY, COLOURS, DIM, GOLD, GRID, INK, LINE, LIT, MAIN, NO, OK, ON, PRESS, REST, RING, ROW, SMALL, SOFT, TEXT, TINY, TITLE, WARN

BOLD, PLAIN = QFont.Weight.DemiBold, QFont.Weight.Normal
LEFT, RIGHT, MID = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignHCenter


class Words:
    """Some words in lines of a fixed height. room: how wide they may be; as wide as they are without it."""

    def __init__(self, text: str, size: float = BODY, weight=PLAIN, room: float = 1e5, high: float = 0, face: QFont | None = None, even: bool = False, most: int = 0) -> None:
        """even: lines of about the same length, for a title. most: never more lines than that, the rest is "…"."""
        self.text, self.font, self.line = text, face or font(size, weight), high or look.line(size)
        self.set(room)
        if most and self.n > most:
            self.text = text = shortened(text, self.font, room, most)
            self.set(room)
        if even and self.n > 1:  # lines of about the same length look better in a title
            low, top, n = room * .4, room, self.n
            while top - low > 4:
                mid = (low + top) / 2
                self.set(mid)
                low, top = (mid, top) if self.n > n else (low, mid)
            self.set(top)
        elif self.n > 1 and not face:
            self.set(company(self.lay, room))

    def set(self, room: float) -> None:
        self.lay, how, self.n, self.wide = QTextLayout(self.text.replace("\n", "\u2028"), self.font), QTextOption(), 0, 0.0
        how.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.lay.setTextOption(how)
        self.lay.beginLayout()
        while (line := self.lay.createLine()).isValid():
            line.setLineWidth(max(8, room))
            line.setPosition(QPointF(0, self.n * self.line + (self.line - line.height()) / 2))
            self.n, self.wide = self.n + 1, max(self.wide, line.naturalTextWidth())
        self.lay.endLayout()
        self.wide, self.high = math.ceil(self.wide), max(1, self.n) * self.line

    def draw(self, p: QPainter, x: float, y: float, colour=TEXT, align=LEFT, room: float = 0) -> None:
        p.setPen(QColor(colour))
        self.lay.draw(p, QPointF(x + (room - self.wide if align == RIGHT else (room - self.wide) / 2 if align == MID else 0), y))


def shortened(text: str, face: QFont, room: float, most: int) -> str:
    """As much of it as goes in that many lines, whole words, with "…" for the rest. Words that are quoted stay quoted."""
    end, low, high = "…”" if text.endswith("”") else "…", 0, len(text)
    while high - low > 1:
        mid = (low + high) // 2
        lay, n = QTextLayout(text[:mid].rstrip() + end, face), 0
        how = QTextOption()
        how.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        lay.setTextOption(how)
        lay.beginLayout()
        while (line := lay.createLine()).isValid():
            line.setLineWidth(max(8, room))
            n += 1
        lay.endLayout()
        low, high = (mid, high) if n <= most else (low, mid)
    short = text[:low].rstrip()
    whole = short.rsplit(" ", 1)[0] if low < len(text) and text[low] != " " and " " in short else short
    return (whole if len(whole) > len(short) * .7 else short).rstrip(" ,;:.") + end


def company(lay: QTextLayout, room: float) -> float:
    """The last word of a text never stands on a line of its own: a little less room for all of them, if that gives it company without a line more."""
    n, text = lay.lineCount(), lay.text()
    alone = lambda: (last := lay.lineAt(lay.lineCount() - 1)).naturalTextWidth() < .3 * room and " " not in text[last.textStart():].strip()
    before = lay.lineAt(n - 2)
    if n > 12 or not alone() or before.naturalTextWidth() < .55 * room or text[before.textStart() + before.textLength() - 1:][:1] == "\u2028":
        return room  # it stands there because a new line begins
    lay, how = QTextLayout(text, lay.font()), lay.textOption()
    lay.setTextOption(how)
    for less in (.96, .92, .88, .84, .8, .76):
        lay.beginLayout()
        while (line := lay.createLine()).isValid():
            line.setLineWidth(max(8, room * less))
        lay.endLayout()
        if lay.lineCount() > n:
            break
        if not alone():
            return room * less
    return room


def figure(text: str, room: float) -> Words:
    """One figure as the answer, as large as goes on one line: a number is never broken."""
    size = next((s for s in (BIG, 28, 24, 20) if wide(text, s, BOLD) <= room), TITLE)
    return Words(text, size, BOLD, room, high=look.line(size) if size == TITLE else round(size * 1.25))


def cut(text: str, size: float, weight, room: float) -> str:
    return QFontMetricsF(font(size, weight)).elidedText(text, Qt.TextElideMode.ElideRight, room)


def wide(text: str, size: float = BODY, weight=PLAIN) -> float:
    return math.ceil(QFontMetricsF(font(size, weight)).horizontalAdvance(text))


def fill(p: QPainter, box: QRectF, colour, r: float = 0) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(colour))
    p.drawRoundedRect(box, r, r) if r else p.drawRect(box)


def stroke(p: QPainter, colour, size: float) -> None:
    p.setPen(QPen(QColor(colour), size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)


def sign(p: QPainter, kind: str, x: float, y: float, colour, size: float = 16, thick: float = 2) -> None:
    """A tick, a cross or a question mark, drawn on 16 by 16."""
    p.save()
    p.translate(x, y)
    p.scale(size / 16, size / 16)
    stroke(p, colour, thick)
    if kind == "met":
        p.drawPolyline([QPointF(3.5, 8.5), QPointF(6.5, 11.5), QPointF(12.5, 4.5)])
    elif kind == "missing":
        p.drawLine(QPointF(4, 4), QPointF(12, 12))
        p.drawLine(QPointF(12, 4), QPointF(4, 12))
    else:
        path = QPainterPath(QPointF(5.5, 6))
        path.arcTo(QRectF(5.5, 3.5, 5, 5), 180, -245)
        path.cubicTo(QPointF(8.3, 8.6), QPointF(8, 9), QPointF(8, 9.8))
        p.drawPath(path)
        p.drawLine(QPointF(8, 12.6), QPointF(8.01, 12.6))
    p.restore()


# --- numbers in words ---------------------------------------------------------------------------------------------------
def number(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 1000 or v == int(v) else f"{v:,.2f}".rstrip("0").rstrip(".")


def amount(v: float, unit: str = "") -> str:
    """An amount as you would write it: 2 h 44 min, Rs 28,000, €12.50, 34%, 12 GB."""
    if unit.casefold() in ("min", "minutes", "minute"):
        m = round(v)
        return " ".join(filter(None, (m >= 60 and f"{m // 60} h", (m % 60 or m < 60) and f"{m % 60} min")))
    if unit in ("€", "$", "£", "¥", "₹"):
        text = f"{abs(v):,.0f}" if v == int(v) else f"{abs(v):,.2f}"
        return f"{'-' * (v < 0)}{unit}{text}"
    if re.fullmatch(r"Rs\.?|රු\.?|[A-Z]{3}", unit):
        return f"{unit} {number(v)}"
    return number(v) + (unit if unit in ("%", "°") else f" {unit}" if unit else "")


def amounts(v: float | None, unit: str = "") -> str:
    """The same for what comes out of a sum: that can be endless, or nothing."""
    if v is None:
        return "no answer"
    if math.isinf(v):
        return "never"
    v = 0.0 if abs(v) < 1e-9 else round(v) if abs(v) >= 10000 else round(v, 2)
    if v == 1 and re.fullmatch(r"[a-z]{3,}s", unit):
        unit = unit[:-1]
    return amount(v, unit)


def ticks(low: float, high: float) -> list[float]:
    """Three to five round numbers that hold all of it. From nothing, unless the line would be flat then."""
    low = 0.0 if 0 <= low <= high * .7 else low
    if high <= low:
        high = low + 1
    raw = (high - low) / 3
    unit = 10 ** math.floor(math.log10(raw))
    step = next(unit * k for k in (1, 2, 2.5, 5, 10) if unit * k >= raw * .999)
    first = math.floor(low / step + 1e-9)
    out = [first * step]
    while out[-1] < high - step * 1e-6:
        out.append((first + len(out)) * step)
    return [round(v, 6) for v in out]


def free(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    if not h:
        return "Half an hour free" if m == 30 else f"{m} minutes free"
    hours = "An hour" if h == 1 else f"{h} hours"
    return f"{hours}{' and a half' if m == 30 else f' and {m} minutes' if m else ''} free"


def clock(text) -> int | None:
    """09:30 in minutes."""
    got = re.fullmatch(r"([01]?\d|2[0-4])[:.]([0-5]\d)", str(text or "").strip())
    return int(got[1]) * 60 + int(got[2]) if got else None


def hm(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"


# --- the shapes ------------------------------------------------------------------------------------------------------------
class Shape:
    """title: what stands over it. most: how wide it may be. pick(row or None): you clicked one of its rows; the one who shows it says what happens then."""
    most, snug, about = 400, False, ""
    note_wide, tall = 1e9, 1e9  # how wide the small line may make it, and how high its middle may be before it scrolls
    rolls = False  # your wheel on him or on this card goes through its parts, with roll(1) or roll(-1)

    def __init__(self, title: str, note: str = "") -> None:
        self.title, self.note, self.near, self.pick, self.act, self.zones, self.other = title, note, None, None, None, [], None
        self.top = self.body = self.foot = 0.0

    # what it says to the message
    def lay(self, room: float) -> None:
        """Where everything goes, in this room. Sets top, body and foot: how high each piece is."""
        self.zones = []  # (piece, where, key): what can be pointed at and clicked
        self.set(room)
        self.src = Words(self.note, SMALL, room=room) if self.note else None
        self.foot = self.src.high + 10 if self.src else 0.0

    def natural(self, room: float) -> float:
        """How wide it wants to be, for one that is snug."""
        return room

    def set(self, room: float) -> None: pass
    def draw_top(self, p: QPainter) -> None: pass
    def draw_body(self, p: QPainter) -> None: pass

    def draw_foot(self, p: QPainter) -> None:
        if self.src:
            self.src.draw(p, 0, 10, DIM)

    def step(self, dt: float) -> str:
        """Every picture while you see it. "": nothing is different, "look": drawn anew, "size": it needs another size."""
        return ""

    def point(self, key, at: QPointF) -> bool:
        """The pointer is on this zone, or on none. True: it looks different now."""
        was, self.near = self.near, key
        return was != key

    def click(self, key) -> None: pass

    def swaps(self, key) -> bool:
        """Does a click there put something else in the place of all of it?"""
        return False

    def words(self) -> str:
        """All of it, for who can't see it."""
        return self.note

    def rows(self) -> list: return []

    def choices(self, m) -> list:
        """The choices that belong to this shape."""
        if self.other:
            return [("As a table" if isinstance(self.other, Table) else "As a chart", lambda m: m.turn_to(self.other))]
        return []

    def in_words(self) -> str:
        """For Copy, when there are no other words for it."""
        return "\n".join([self.title, *("\t".join(map(str, r)) for r in self.rows())])


class Table(Shape):
    """best: for each row the column that is best in it, 0 for none. value: what a column is sorted by. sort: a click on a heading sorts."""
    most, snug, gap = 600, True, 14

    def __init__(self, title: str, head: list, rows: list, best=None, nums=(), values=None, note: str = "", most: float = 600, snug: bool = True) -> None:
        super().__init__(title, note)
        self.head, self.all, self.best, self.nums, self.values = head, rows, best, set(nums), values
        self.by, self.up, self.diff, self.most, self.snug = -1, False, False, most, snug

    def rows(self) -> list:
        return [self.head, *self.all]

    def words(self) -> str:
        return "\n".join(", ".join(filter(None, (f"{h} {c}".strip() for h, c in zip(self.head, r)))) for r in self.all) + (f"\n{self.note}" if self.note else "")

    def same(self, row: list) -> bool:
        return len({str(c).casefold() for c in row[1:]}) < 2

    def choices(self, m) -> list:
        if self.best and len(self.head) > 2 and 0 < sum(map(self.same, self.all)) < len(self.all):
            def flip(m):
                self.diff = not self.diff
                m.turn_to(self)
            return [("Show everything" if self.diff else "Only what differs", flip)]
        return super().choices(m)

    def order(self) -> list:
        those = [i for i, r in enumerate(self.all) if not (self.diff and self.same(r))]
        if self.by >= 0:
            those.sort(key=lambda i: self.values[i][self.by], reverse=not self.up)
        return those

    def columns(self, room: float) -> list:
        """How wide each column is: as its words want it, and the widest give way when there is too little room."""
        n, step = len(self.head), 14 if self.best else 0
        self.lead = [step if i else 0 for i in range(n)]
        want = [max(wide(self.head[i], BODY, BOLD) + (12 if self.values else 0), *(wide(str(r[i]), BODY, BOLD if self.best and self.best[k] == i else PLAIN) for k, r in enumerate(self.all))) + self.lead[i] + (14 if i < n - 1 else 0) + 1 for i in range(n)]
        if sum(want) > room:
            low, high = 0.0, max(want)
            while high - low > .5:
                mid = (low + high) / 2
                low, high = (mid, high) if sum(min(w, mid) for w in want) <= room else (low, mid)
            want = [min(w, low) for w in want]
        return want

    def natural(self, room: float) -> float:
        return min(room, sum(self.columns(room)))

    def set(self, room: float) -> None:
        cols = self.columns(room)
        if (left := room - sum(cols)) > 0:
            total = sum(cols)
            cols = [c + left * c / total for c in cols]
        self.at, x = [], 0.0
        for c in cols:
            self.at.append((x, c))
            x += c
        self.wide, last = room, len(cols) - 1
        cell = lambda text, i, weight: Words(str(text), BODY, weight, max(20, cols[i] - self.lead[i] - (14 if i < last else 0) - (12 if self.values and weight == BOLD and not self.best else 0) + 1))
        self.heads = [cell(h, i, BOLD) for i, h in enumerate(self.head)]
        self.top = 9 + max(w.high for w in self.heads) + 15
        self.lines, y = [], 0.0
        for k in self.order():
            best = self.best[k] if self.best else 0
            cells = [cell(c, i, BOLD if best == i and i else PLAIN) for i, c in enumerate(self.all[k])]
            high = max(w.high for w in cells) + self.gap
            self.lines.append((y, high, cells, best))
            y += high + 1
        self.body = max(0.0, y - 1)
        if self.values:
            for i, w in enumerate(self.heads):
                x, c = self.at[i]
                x = x + c - (14 if i < last else 0) - w.wide - 11 if i in self.nums else x + self.lead[i]  # the arrow is before the name of a column with numbers: that stands right above them
                self.zones.append(("top", QRectF(x - 6, 9 + 4, w.wide + 23, w.high + 6), i))

    def put(self, p: QPainter, w: Words, i: int, y: float, colour) -> None:
        x, c = self.at[i]
        c -= 14 if i < len(self.at) - 1 else 0
        if i in self.nums:
            w.draw(p, x, y, colour, RIGHT, c)
        else:
            w.draw(p, x + self.lead[i], y, colour)

    def draw_top(self, p: QPainter) -> None:
        for (_, box, i) in self.zones:
            if self.near == i:
                fill(p, box, PRESS, 8)
        for i, w in enumerate(self.heads):
            self.put(p, w, i, 9 + 7, TEXT)
            if self.values and self.by == i:
                x, c = self.at[i]
                c -= 14 if i < len(self.at) - 1 else 0
                x = x + c - w.wide - 12 if i in self.nums else x + self.lead[i] + w.wide + 3
                y = 9 + 7 + ROW / 2
                stroke(p, DIM, 1.4)
                d = -1 if self.up else 1
                p.drawLine(QPointF(x + 4, y - 4), QPointF(x + 4, y + 4))
                p.drawPolyline([QPointF(x + 1, y + d), QPointF(x + 4, y + 4 * d), QPointF(x + 7, y + d)])

    def draw_body(self, p: QPainter) -> None:
        for n, (y, high, cells, best) in enumerate(self.lines):
            for i, w in enumerate(cells):
                self.put(p, w, i, y + self.gap / 2, TEXT if i else DIM)
                if best == i and i:
                    x = self.at[i][0]
                    if i in self.nums:
                        x += self.at[i][1] - (14 if i < len(cells) - 1 else 0) - w.wide - 14
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(MAIN))
                    p.drawEllipse(QPointF(x + 3.5, y + 7 + ROW / 2 + .5), 3.5, 3.5)
            if n < len(self.lines) - 1:
                fill(p, QRectF(0, y + high, self.wide, 1), GRID)

    def swaps(self, i) -> bool:
        return bool(self.values)

    def click(self, i) -> None:
        self.up, self.by = (not self.up if self.by == i else i == 0), i


class Sheet(Table):
    """A table that he took off your screen, before it becomes a file. What he isn't sure of has a question mark, and can be clicked. A long one shows its first rows and those with a mark."""
    ROWS, COLUMNS = 40, 7
    gap, note_wide, tall = 6, 380, 345  # close together, like a sheet, and never over all of what you look at

    def __init__(self, grid, title: str, note: str = "") -> None:
        self.grid, n, wide_ = grid, len(grid.rows), grid.wide
        odd = sorted(grid.marks)
        self.r = list(range(n)) if n <= self.ROWS else sorted({*range(25), *[r for r, _ in odd if r >= 0][:20]})
        self.c = list(range(wide_)) if wide_ <= self.COLUMNS else sorted({*range(self.COLUMNS - 2), *dict.fromkeys([c for _, c in odd if c >= self.COLUMNS - 2][:2])})
        hidden = "; ".join(filter(None, (f"{n - len(self.r)} more rows" if len(self.r) < n else "", f"{wide_ - len(self.c)} more columns" if len(self.c) < wide_ else "")))
        self.count = f"{n} {'row' if n == 1 else 'rows'}, {wide_} {'column' if wide_ == 1 else 'columns'}" + (f". Not shown here: {hidden}" if hidden else "")
        cell = lambda r, c: f"{grid.rows[r][c][:70]} ?".strip() if (r, c) in grid.marks else grid.rows[r][c][:70]
        letters = [chr(65 + c) if c < 26 else str(c + 1) for c in self.c]
        super().__init__(title, [grid.head[c][:40] if grid.head else letters[i] for i, c in enumerate(self.c)], [[cell(r, c) for c in self.c] for r in self.r],
                         nums=[i for i, c in enumerate(self.c) if i and grid.right(c)], note="\n".join(filter(None, (f"{self.count}.", note))), most=640)

    def rows(self) -> list:
        return [*([self.grid.head] if self.grid.head else []), *self.grid.rows]

    def set(self, room: float) -> None:
        super().set(room)
        for n, (y, high, *_) in enumerate(self.lines):
            for i, c in enumerate(self.c):
                if (self.r[n], c) in self.grid.marks:
                    x, w = self.at[i]
                    self.zones.append(("body", QRectF(x - 5, y + 2, w - (4 if i < len(self.c) - 1 else -5), high - 4), (self.r[n], c)))

    def draw_top(self, p: QPainter) -> None:
        for i, w in enumerate(self.heads):
            self.put(p, w, i, 9 + 7, TEXT)

    def draw_body(self, p: QPainter) -> None:
        for _, box, key in self.zones:
            fill(p, box, "#59f0b95a" if self.near == key else "#2af0b95a", 6)
        super().draw_body(p)

    def click(self, key) -> None:
        if self.pick:
            self.pick(key)


class Form(Shape):
    """A form before he fills it in, in the order of the page: the name of each field, and in its box what he would put there. A click on the tick leaves one out, a click in a box changes it.

    rows: see Row in forms.py. What he isn't sure of has an amber edge; a box with nothing has a dashed one."""
    most, snug, note_wide, tall = 560, True, 420, 430

    def __init__(self, rows: list, title: str, note: str = "") -> None:
        super().__init__(title, note)
        self.all = rows

    def on(self) -> list:
        return [r for r in self.all if r.on and r.value]

    def said(self) -> str:
        """The line over it."""
        some, unsure, empty = self.on(), sum(bool(r.why) for r in self.on()), sum(not r.value and not r.field.now for r in self.all)
        return ", ".join(filter(None, (f"{len(some)} of {len(self.all)} fields", unsure and f"look at {unsure} of them", empty and f"{empty} stay{'s' if empty == 1 else ''} empty"))) + ". I send nothing."

    def small(self, r) -> str:
        if r.value and r.field.now:
            return f"In place of “{r.field.now[:50]}”" if r.on else f"This stays. Ticked: “{r.value[:60]}”"
        if r.value:
            return r.why or (r.source if len({x.source for x in self.all if x.source}) > 1 else "")
        return "Is there already" if r.field.now else "It has to be filled in" if r.field.need else ""

    def shown(self, r) -> str:
        return (r.value if r.on or not r.field.now else r.field.now) or r.field.now

    def rows(self) -> list:
        return [(r.field.label, self.shown(r), self.small(r)) for r in self.all]

    def words(self) -> str:
        return self.said() + "\n" + "\n".join(f"{'goes in' if r.on and r.value else 'stays'}: {r.field.label}: {self.shown(r) or 'nothing'}" + (f" ({s})" if (s := self.small(r)) else "") for r in self.all) + (f"\n{self.note}" if self.note else "")

    def natural(self, room: float) -> float:
        return min(room, max(440, wide(self.said(), SMALL)))

    def set(self, room: float) -> None:
        self.wide, self.top = room, 5 + 18.9 + 11
        left = min(max((wide(r.field.label) for r in self.all), default=60), .36 * room)
        self.x = 26 + left + 14
        self.lines, y = [], 0.0
        for i, r in enumerate(self.all):
            name = Words(r.field.label, room=left)
            under = Words(cut(r.field.group, TINY, PLAIN, left), TINY) if r.field.group else None
            value = Words(cut(self.shown(r).replace("\n", " "), BODY, PLAIN, 2.7 * (room - self.x - 24)) or "Click to type", BODY, room=room - self.x - 24)
            small = Words(self.small(r), TINY, room=room - self.x) if self.small(r) else None
            box = value.high + 9
            high = max(name.high + (under.high if under else 0) + 5, box + (small.high + 2 if small else 0)) + 9
            self.lines.append((y, high, box, name, under, value, small))
            if r.value:
                self.zones.append(("body", QRectF(-8, y, self.x, high), ("tick", i)))
            self.zones.append(("body", QRectF(self.x, y, room - self.x, box), ("box", i)))
            y += high
        self.body = y

    def draw_top(self, p: QPainter) -> None:
        Words(self.said(), SMALL).draw(p, 0, 5, DIM)

    def draw_body(self, p: QPainter) -> None:
        for i, (r, (y, high, box, name, under, value, small)) in enumerate(zip(self.all, self.lines)):
            goes, unsure = r.on and bool(r.value), bool(r.why) and bool(r.value)
            if r.value:
                edge = QRectF(.5, y + 6.5, 15, 15)
                if goes:
                    fill(p, edge, MAIN, 4)
                    sign(p, "met", 1, y + 7, RING, 14, 2.2)
                else:
                    stroke(p, TEXT if self.near == ("tick", i) else REST, 1.3)
                    p.drawRoundedRect(edge, 4, 4)
            name.draw(p, 26, y + 4.5, TEXT if goes or r.field.now else DIM)
            if under:
                under.draw(p, 26, y + 4.5 + name.high, DIM)
            room = QRectF(self.x + .5, y + .5, self.wide - self.x - 1, box - 1)
            full = bool(self.shown(r))
            if full:
                fill(p, room, "#26ffffff" if self.near == ("box", i) else "#17ffffff", 6)
            pen = QPen(QColor(WARN if unsure else TEXT if self.near == ("box", i) else REST if not full else "#3cffffff"), 1.3 if unsure else 1)
            if not full:
                pen.setDashPattern([4, 3])
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(room, 6, 6)
            value.draw(p, self.x + 10, y + 4.5, TEXT if goes else SOFT)
            if unsure:
                sign(p, "unclear", self.wide - 20, y + box / 2 - 7, WARN, 14, 2)
            if small:
                small.draw(p, self.x, y + box + 1, WARN if unsure and not r.field.now else DIM)

    def click(self, key) -> None:
        how, i = key
        if how == "tick":
            self.all[i].on = not self.all[i].on
        elif self.pick:
            self.pick(i)


class Opening(Shape):
    """Rows under each other, and one of them can be open."""

    def __init__(self, title: str, note: str = "", n: int = 0) -> None:
        super().__init__(title, note)
        self.open, self.q, self.gap = -1, [Spring(0, *look.OPEN) for _ in range(n)], 0.0

    def head(self, i: int, room: float) -> float:
        """Prepares that row, and gives how high it is."""
        return 0.0

    def inner(self, i: int, room: float) -> float:
        return 0.0

    def draw_head(self, p: QPainter, i: int, high: float) -> None: pass
    def draw_inner(self, p: QPainter, i: int) -> None: pass
    def buttons(self, i: int) -> list: return []  # (where, seen from the open part, key)

    def set(self, room: float) -> None:
        self.wide = room
        self.shut = [(self.head(i, room), self.inner(i, room)) for i in range(len(self.q))]
        self.put()

    def put(self) -> None:
        """The height it is going to have, and where each row is now."""
        self.zones, y = [z for z in self.zones if z[0] != "body"], 0.0
        self.places = []
        for i, (high, more) in enumerate(self.shut):
            self.places.append(y)
            self.zones.append(("body", QRectF(-8, y, self.wide + 16, high), i))
            if self.open == i:
                self.zones += [("body", box.translated(0, y + high), key) for box, key in self.buttons(i)]
            y += high + more * clamp(self.q[i].x, 0, 1) + self.gap
        self.body = sum(high + more * self.q[i].to + self.gap for i, (high, more) in enumerate(self.shut)) - self.gap

    def draw_body(self, p: QPainter) -> None:
        for i, (high, more) in enumerate(self.shut):
            y, q = self.places[i], clamp(self.q[i].x, 0, 1)
            if self.near == i or q > .02:
                shade = QColor(PRESS)
                shade.setAlphaF(shade.alphaF() * (1 if self.near == i else q))
                fill(p, QRectF(-8, y, self.wide + 16, high), shade, 9)
            p.save()
            p.translate(0, y)
            self.draw_head(p, i, high)
            if q > .02:
                p.setClipRect(QRectF(-10, high, self.wide + 20, more * q), Qt.ClipOperation.IntersectClip)
                p.setOpacity(p.opacity() * q)
                p.translate(0, high)
                self.draw_inner(p, i)
            p.restore()

    def step(self, dt: float) -> str:
        moving = [one for one in self.q if not one.still]
        for one in moving:
            one.step(dt)
        if moving:
            self.put()
        return "look" if moving else ""

    def unfold(self, i: int) -> None:
        """That one open, the others shut. -1: none."""
        self.open = i
        for j, one in enumerate(self.q):
            one.to = float(i == j and self.shut[j][1] > 0)

    def click(self, i) -> None:
        if isinstance(i, int):
            self.unfold(-1 if self.open == i else i)
            if self.pick:
                self.pick(self.open if self.open >= 0 else None)

    def shown(self) -> tuple | None:
        """The open row, from where to where in the middle, so that it can be brought in sight."""
        if self.open < 0:
            return None
        y = sum(high + more * self.q[i].to + self.gap for i, (high, more) in enumerate(self.shut[:self.open]))
        return y, y + sum(self.shut[self.open])


class Bars(Opening):
    """rows: (name, amount, its parts: (name, amount))."""
    most = 430

    def __init__(self, title: str, rows: list, unit: str = "", note: str = "") -> None:
        super().__init__(title, note, len(rows))
        self.all, self.unit, self.gap = rows, unit, 1.0
        self.hi = max(max(r[1] for r in rows), 1e-9)

    def rows(self) -> list:
        return [(r[0], amount(r[1], self.unit)) for r in self.all]

    def words(self) -> str:
        return "\n".join(f"{a}: {b}" for a, b in self.rows()) + (f"\n{self.note}" if self.note else "")

    def set(self, room: float) -> None:
        self.left = clamp(max(wide(r[0]) for r in self.all), 96, 150)
        self.end = max(80.0, *(wide(amount(r[1], self.unit)) for r in self.all))
        self.top = 9.0
        super().set(room)

    def head(self, i: int, room: float) -> float:
        return ROW + 12

    def inner(self, i: int, room: float) -> float:
        n = len(self.all[i][2])
        return 2 + n * 18.9 + (n - 1) * 3 + 8 if n else 0.0

    def draw_head(self, p: QPainter, i: int, high: float) -> None:
        name, v, _ = self.all[i]
        Words(cut(name, BODY, PLAIN, self.left)).draw(p, 0, 6)
        x, room = self.left + 10, self.wide - self.left - self.end - 20
        w, y = max(3.0, room * v / self.hi), high / 2 - 7
        r = min(4.0, w / 2)
        path = QPainterPath(QPointF(x, y))  # round at the end where the amount is, straight where it begins
        path.arcTo(x + w - 2 * r, y, 2 * r, 2 * r, 90, -90)
        path.arcTo(x + w - 2 * r, y + 14 - 2 * r, 2 * r, 2 * r, 0, -90)
        path.lineTo(x, y + 14)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(COLOURS[0]))
        p.drawPath(path)
        Words(amount(v, self.unit)).draw(p, self.wide - self.end, 6, TEXT, RIGHT, self.end)

    def draw_inner(self, p: QPainter, i: int) -> None:
        y, x = 2.0, self.left + 10
        for name, v in self.all[i][2]:
            value = Words(amount(v, self.unit), SMALL)
            Words(cut(name, SMALL, PLAIN, self.wide - x - value.wide - 12), SMALL).draw(p, x, y, DIM)
            value.draw(p, x, y, DIM, RIGHT, self.wide - x)
            y += 21.9


class Line(Shape):
    """x: what stands under it. sets: (name, amounts), at most three. long: the full names of x."""
    most, H, LOW = 466, 190.0, 22.0

    def __init__(self, title: str, x: list, sets: list, unit: str = "", note: str = "", long=None) -> None:
        super().__init__(title, note)
        self.x, self.sets, self.unit, self.long, self.at, self.tip = x, sets, unit, long or x, -1, Spring(0, 900, 1)
        values = [v for _, vs in sets for v in vs]
        self.marks = ticks(min(values), max(values))
        self.last = 0

    def rows(self) -> list:
        return [("", *(n for n, _ in self.sets)), *((x, *(amount(vs[i], self.unit) for _, vs in self.sets)) for i, x in enumerate(self.long))]

    def words(self) -> str:
        return "\n".join(", ".join(map(str, r)) for r in self.rows()[1:]) + (f"\n{self.note}" if self.note else "")

    def set(self, room: float) -> None:
        self.wide, self.top = room, 10 + self.H
        self.L = max(44.0, max(wide(number(v), TINY) for v in self.marks) + 12)
        self.R = clamp(max(wide(n, TINY, BOLD) for n, _ in self.sets) + 18 + 12 * (len(self.sets) > 1), 24, 140) if len(self.sets) > 1 or self.sets[0][0] else 16.0
        self.zones = [("top", QRectF(0, 0, room, self.top), "plot")]

    def X(self, i: float) -> float:
        return self.L + (self.wide - self.L - self.R) * i / (len(self.x) - 1)

    def Y(self, v: float) -> float:
        low, high = self.marks[0], self.marks[-1]
        return 10 + 6 + (self.H - self.LOW - 6) * (1 - (v - low) / (high - low))

    def dot(self, p: QPainter, x: float, y: float, colour: str) -> None:
        p.setPen(QPen(QColor(RING), 2))
        p.setBrush(QColor(colour))
        p.drawEllipse(QPointF(x, y), 4.5, 4.5)

    def draw_top(self, p: QPainter) -> None:
        end, low = self.wide - self.R, 10 + self.H - self.LOW
        for v in self.marks:
            fill(p, QRectF(self.L, round(self.Y(v)) - .5, end - self.L, 1), GRID)
            Words(number(v), TINY).draw(p, 0, self.Y(v) - 9, DIM, RIGHT, self.L - 8)
        widest, each = max(wide(x, TINY) for x in self.x), (end - self.L) / (len(self.x) - 1)
        skip = max(1, math.ceil((widest + 8) / each))
        for i, x in enumerate(self.x):
            if i % skip == 0:
                one = Words(x, TINY)
                one.draw(p, clamp(self.X(i) - one.wide / 2, 0, self.wide - one.wide), low + 6, DIM)
        see = clamp(self.tip.x, 0, 1)
        if see > .02 and self.last < len(self.x):
            shade = QColor(255, 255, 255, round(102 * see))
            fill(p, QRectF(self.X(self.last) - .5, 16, 1, low - 16), shade)
        for n, (_, vs) in enumerate(self.sets):
            stroke(p, COLOURS[n], 2)
            p.drawPolyline([QPointF(self.X(i), self.Y(v)) for i, v in enumerate(vs)])
        ends = sorted((self.Y(vs[-1]), n, name) for n, (name, vs) in enumerate(self.sets))
        spots: list = []
        for y, *_ in ends:  # two names never on each other
            spots.append(max(y, spots[-1] + 15) if spots else y)
        over = spots[-1] - low
        spots = [y - max(0, over) for y in spots]
        for n, (_, vs) in enumerate(self.sets):
            self.dot(p, end, self.Y(vs[-1]), COLOURS[n])
        mark = 12 if any(abs(y - at) > 4 for (at, *_), y in zip(ends, spots)) else 0  # a name that doesn't stand beside its own dot has its colour before it
        for (_, n, name), y in zip(ends, spots):
            if mark:
                fill(p, QRectF(end + 11, y - 4, 8, 8), COLOURS[n], 2.5)
            Words(cut(name, TINY, BOLD, self.R - 11 - mark), TINY, BOLD).draw(p, end + 11 + mark, y - 8.7)
        if see > .02 and self.last < len(self.x):
            self.draw_tip(p, see)

    def draw_tip(self, p: QPainter, see: float) -> None:
        i, x = self.last, self.X(self.last)
        for n, (_, vs) in enumerate(self.sets):
            self.dot(p, x, self.Y(vs[i]), COLOURS[n])
        head = Words(self.long[i], SMALL, BOLD)
        lines = [(Words(name or "Value", SMALL), Words(amount(vs[i], self.unit), SMALL)) for name, vs in self.sets]
        w = max(head.wide, *(a.wide + b.wide + 31 for a, b in lines)) + 22
        high = 12 + 18.9 * (1 + len(lines)) + 2
        left = x - 12 - w if x + 12 + w > self.wide else x + 12
        left, y = clamp(left, 0, self.wide - w), 10 + min(self.H * .52, self.H - high)
        p.save()
        p.setOpacity(p.opacity() * see)
        p.setPen(QPen(QColor(LINE), 1))
        p.setBrush(QColor("#0f1215"))
        p.drawRoundedRect(QRectF(left + .5, y + .5, w - 1, high - 1), 9, 9)
        head.draw(p, left + 11, y + 7)
        for n, (a, b) in enumerate(lines):
            top = y + 7 + 18.9 * (n + 1)
            fill(p, QRectF(left + 11, top + 4.5, 10, 10), COLOURS[n], 3)
            a.draw(p, left + 28, top)
            b.draw(p, left, top, TEXT, RIGHT, w - 11)
        p.restore()

    def point(self, key, at: QPointF) -> bool:
        was = self.at
        self.at = round(clamp((at.x() - self.L) / (self.wide - self.L - self.R) * (len(self.x) - 1), 0, len(self.x) - 1)) if key else -1
        if self.at >= 0:
            self.last = self.at
        self.tip.to = float(self.at >= 0)
        return was != self.at

    def step(self, dt: float) -> str:
        if self.tip.still:
            return ""
        self.tip.step(dt)
        return "look"


class Parts(Shape):
    """What one whole is made of: one bar, and the names under it. rows: (name, amount)."""
    most = 390

    def __init__(self, title: str, rows: list, unit: str = "", note: str = "") -> None:
        super().__init__(title, note)
        self.all, self.unit = rows, unit
        big = sorted(rows, key=lambda r: -r[1])
        self.show = big if len(big) <= 4 else [*big[:4], big[4] if len(big) == 5 else ("Everything else", sum(r[1] for r in big[4:]))]  # never a fifth colour: the small ones go together, and the table has them all
        self.sum = sum(r[1] for r in rows)
        self.dim = [Spring(1, 700, 1) for _ in self.show]

    def share(self, v: float) -> str:
        much = v / self.sum * 100
        return "< 1%" if 0 < much < .5 else f"{round(much)}%"

    def rows(self) -> list:
        return [(n, amount(v, self.unit), self.share(v)) for n, v in self.all]

    def words(self) -> str:
        return "\n".join(f"{a}: {b}, {c}" for a, b, c in self.rows()) + (f"\n{self.note}" if self.note else "")

    def set(self, room: float) -> None:
        self.wide, self.top = room, 12 + 28 + 10.0
        x, usable = 0.0, room - 2 * (len(self.show) - 1)
        self.bits = []
        for i, (_, v) in enumerate(self.show):
            w = max(3.0, usable * v / self.sum)
            self.bits.append(QRectF(x, 12, w, 28))
            self.zones.append(("top", QRectF(x, 12, w + 2, 28), i))
            x += w + 2
        self.body = len(self.show) * (ROW + 10)
        self.zones += [("body", QRectF(-8, i * (ROW + 10), room + 16, ROW + 10), i) for i in range(len(self.show))]

    @staticmethod
    def colour(i: int) -> str:
        return COLOURS[i] if i < 4 else REST

    def draw_top(self, p: QPainter) -> None:
        for i, box in enumerate(self.bits):
            p.save()
            p.setOpacity(p.opacity() * clamp(self.dim[i].x, 0, 1))
            fill(p, box, self.colour(i), 4)
            v = self.show[i][1]
            if v / self.sum > .1:
                p.setOpacity(p.opacity() * clamp((self.dim[i].x - .5) * 2, 0, 1))  # it goes when you point at another part
                Words(self.share(v), SMALL, BOLD).draw(p, box.x() + 8, box.y() + 4.5, INK)
            p.restore()

    def draw_body(self, p: QPainter) -> None:
        less = max(wide(self.share(v)) for _, v in self.show) + 18
        for i, (name, v) in enumerate(self.show):
            y = i * (ROW + 10)
            if self.near == i:
                fill(p, QRectF(-8, y, self.wide + 16, ROW + 10), PRESS, 8)
            fill(p, QRectF(0, y + (ROW + 10) / 2 - 5, 10, 10), self.colour(i), 3)
            value = Words(amount(v, self.unit))
            value.draw(p, 0, y + 5, TEXT, RIGHT, self.wide - less)
            Words(cut(name, BODY, PLAIN, self.wide - less - value.wide - 32)).draw(p, 20, y + 5)
            Words(self.share(v)).draw(p, 0, y + 5, look.SOFT if self.near == i else DIM, RIGHT, self.wide)

    def point(self, key, at: QPointF) -> bool:
        if not super().point(key, at):
            return False
        for i, one in enumerate(self.dim):
            one.to = 1.0 if key is None or key == i else .35
        return True

    def step(self, dt: float) -> str:
        moving = [one for one in self.dim if not one.still]
        for one in moving:
            one.step(dt)
        return "look" if moving else ""


class Rail(Shape):
    """What comes after each other in time. lines: (when, what, more, kind). kind: past, next, now, free or nothing. A click on one that stands on the page shows it there."""
    most = 390

    def __init__(self, title: str, lines: list, note: str = "", at: float = 52, clicks=()) -> None:
        super().__init__(title, note)
        self.lines, self.min, self.clicks, self.on = lines, at, set(clicks), None

    def rows(self) -> list:
        return [(w, t, s) for w, t, s, _ in self.lines]

    def words(self) -> str:
        return "\n".join(" ".join(filter(None, r)) for r in self.rows()) + (f"\n{self.note}" if self.note else "")

    def set(self, room: float) -> None:
        self.wide, self.top = room, 9.0
        self.at = min(room * .4, max(self.min, *(wide(w) for w, *_ in self.lines)))
        self.rail(0.0)

    def rail(self, y: float) -> None:
        self.puts, x = [], self.at + 35
        for i, (when, what, more, kind) in enumerate(self.lines):
            pad, small = {"free": 3, "now": 2}.get(kind, 7), SMALL
            a = Words(what, BODY, PLAIN if kind == "past" else BOLD, self.wide - x) if what else None
            b = Words(more, small, BOLD if kind == "now" else PLAIN, self.wide - x) if more else None
            high = (a.high if a else 0) + (b.high if b else 0) + 2 * pad
            high = max(high, ROW + 2 * pad)
            self.puts.append((y, high, pad, a, b))
            if i in self.clicks:
                self.zones.append(("body", QRectF(-8, y, self.wide + 16, high), i))
            y += high
        self.body = y

    def draw_body(self, p: QPainter) -> None:
        last, x = len(self.puts) - 1, self.at + 17.5  # the middle of the rail
        for i, (y, high, pad, a, b) in enumerate(self.puts):
            when, _, _, kind = self.lines[i]
            if i == self.near or i == self.on:
                fill(p, QRectF(-8, y, self.wide + 16, high), PRESS, 9)
            top, low = y + (17 if not i else 0), y + (17 if i == last else high)
            if low > top:
                fill(p, QRectF(x - .5, top, 1, low - top), LINE)
            mid = QPointF(x, y + pad + 10.5)
            if kind == "now":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(MAIN))
                p.drawEllipse(mid, 3.5, 3.5)
            elif kind != "free":
                if kind == "next":
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(226, 180, 92, 64))
                    p.drawEllipse(mid, 9.5, 9.5)
                p.setPen(QPen(QColor(MAIN if kind == "next" else REST if kind == "past" else DIM), 2))
                p.setBrush(QColor(MAIN if kind == "next" else REST if kind == "past" else RING))
                p.drawEllipse(mid, 4.5, 4.5)
            gold = kind == "now"
            Words(when, BODY, BOLD if gold else PLAIN).draw(p, 0, y + pad, GOLD if gold else DIM)
            top = y + pad
            if a:
                a.draw(p, self.at + 35, top, DIM if kind == "past" else TEXT)
                top += a.high
            if b:
                b.draw(p, self.at + 35, top + (0 if a else 1), GOLD if gold else DIM)

    def click(self, i) -> None:
        self.on = None if self.on == i else i
        if self.pick:
            self.pick(self.on)


class Day(Rail):
    """One or more days with what is on them. days: (name, its date or nothing, title, [(from, to, what, where)]) with the times in minutes.
    What is over, what comes next and what is free follow from the clock, and go along with it."""
    most = 370

    def __init__(self, title: str, days: list, note: str = "", now=None) -> None:
        self.days, self.day, self.now = days, 0, now or (lambda: time.localtime())
        super().__init__(title, [], note)
        self.plain, self.minute = title, None
        self.fill()

    def today(self, day) -> bool:
        t = self.now()
        return day[1] == date(t.tm_year, t.tm_mon, t.tm_mday)

    def fill(self) -> None:
        name, _, title, events = self.days[self.day]
        self.title, t = title or self.plain, self.now()
        at = t.tm_hour * 60 + t.tm_min if self.today(self.days[self.day]) else None
        self.minute, self.lines, told, end = t.tm_min, [], at is None, None
        ahead = False
        for a, b, what, where in sorted(events, key=lambda e: e[0]):
            until = b if b is not None else a
            if not told and a > at:
                self.lines.append((hm(at), "", f"Now. Free until {hm(a)}", "now"))
                told = True
            elif told and end is not None and a - end >= 15:
                self.lines.append(("", "", free(a - end), "free"))
            busy = at is not None and a <= at < until
            kind = "past" if at is not None and until <= at and not busy else "next" if at is not None and not ahead else ""
            ahead, told = ahead or kind == "next", told or busy
            self.lines.append((hm(a), what, ", ".join(filter(None, (where, b is not None and f"until {hm(b)}"))), kind))
            end = max(end or 0, until)
        if not told:
            self.lines.append((hm(at), "", "Now. Nothing more today", "now"))

    def set(self, room: float) -> None:
        self.wide, self.top, x = room, 9.0, -8.0
        if len(self.days) > 1:
            self.tabs = []
            for i, (name, *_) in enumerate(self.days):
                w = wide(name, BODY, BOLD if i == self.day else PLAIN) + 20
                self.tabs.append((QRectF(x, 8, w, 30.3), name))
                self.zones.append(("top", self.tabs[-1][0], ("day", i)))
                x += w + 4
            self.top += 38.3
        self.at = max(self.min, *(wide(w) for w, *_ in self.lines)) if self.lines else self.min
        self.rail(0.0)

    def draw_top(self, p: QPainter) -> None:
        for i, (box, name) in enumerate(self.tabs if len(self.days) > 1 else ()):
            on = i == self.day
            if on or self.near == ("day", i):
                fill(p, box, PRESS, 8)
            Words(name, BODY, BOLD if on else PLAIN).draw(p, box.x(), box.y() + 5, TEXT if on else DIM, MID, box.width())

    def swaps(self, key) -> bool:
        return isinstance(key, tuple) and key[1] != self.day

    def click(self, key) -> None:
        if isinstance(key, tuple):
            self.day = key[1]
            self.fill()

    def step(self, dt: float) -> str:
        if self.now().tm_min == self.minute:
            return ""
        self.fill()
        return "size"

    def words(self) -> str:
        return "\n".join(f"{name}: " + "; ".join(" ".join(filter(None, (hm(a), what, where))) for a, _, what, where in events) for name, _, _, events in self.days) + (f"\n{self.note}" if self.note else "")


class Walk(Shape):
    """One thing part by part, one at a time. parts: (its name, a short note). went(number): you went to that one. A click on the words or the wheel goes on, a click on a dash goes straight there."""
    most, rolls = 372, True

    def __init__(self, title: str, parts: list) -> None:
        super().__init__(title)
        self.all, self.at, self.was, self.way = parts, 0, None, 1
        self.q, self.bar, self.went = Spring(1, 120, 1.0), Spring(0, 190, .9), lambda i: None

    def rows(self) -> list:
        return [(n, a, b) for n, (a, b) in enumerate(self.all, 1)]

    def words(self) -> str:
        a, b = self.all[self.at]
        return f"Part {self.at + 1} of {len(self.all)}. {a}. {b}" + (f"\n{self.note}" if self.note else "")

    def in_words(self) -> str:
        return "\n".join([self.title, *(f"{n}. {a}. {b}" for n, a, b in self.rows())])

    def set(self, room: float) -> None:
        self.wide, self.top = room, 8.0
        self.texts = [(Words(a, BODY, BOLD, room), Words(b, BODY, PLAIN, room)) for a, b in self.all]
        self.text = max(a.high + 2 + b.high for a, b in self.texts)  # as high as the longest, so that nothing jumps while you go through them
        self.body = self.text + 12 + 26
        y, n = self.text + 12, len(self.all)
        self.zones.append(("body", QRectF(-8, 0, room + 16, self.text + 6), "on"))
        each = (room - 2 * 30) / n
        self.dashes = [QRectF(30 + i * each + 2.5, y + 11, each - 5, 4) for i in range(n)]
        self.zones += [("body", QRectF(30 + i * each, y, each, 26), i) for i in range(n)]
        self.zones += [("body", QRectF(-8, y, 34, 26), "back"), ("body", QRectF(room - 26, y, 34, 26), "next")]

    def draw_body(self, p: QPainter) -> None:
        q = clamp(self.q.x, 0, 1)
        for i, much, off in ((self.was, 1 - 2.2 * q, -9 * q), (self.at, 1.8 * q - .8, 12 * (1 - q))):
            if i is None or much <= 0:
                continue
            a, b = self.texts[i]
            p.save()
            p.setOpacity(p.opacity() * min(1, much))
            a.draw(p, off * self.way, 0)
            b.draw(p, off * self.way, a.high + 2, SOFT)
            p.restore()
        for i, box in enumerate(self.dashes):
            fill(p, box if self.near != i else box.adjusted(0, -1, 0, 1), "#6bffffff" if self.near == i else "#2effffff", 2)
        x, first, step = self.bar.x, self.dashes[0], (self.dashes[1].left() - self.dashes[0].left() if len(self.dashes) > 1 else 0)
        fill(p, QRectF(first.left() + x * step, first.top() - .5, first.width(), 5), MAIN, 2.5)
        y = first.center().y()
        for key, x, way, ends in (("back", 8, -1, self.at == 0), ("next", self.wide - 8, 1, self.at == len(self.all) - 1)):
            hot = self.near == key or key == "next" and self.near == "on"
            stroke(p, LINE if ends else TEXT if hot else DIM, 2)
            p.drawPolyline([QPointF(x - 3 * way, y - 5.5), QPointF(x + 2.5 * way, y), QPointF(x - 3 * way, y + 5.5)])

    def step(self, dt: float) -> str:
        moving = not self.q.still or not self.bar.still
        self.q.step(dt)
        self.bar.step(dt)
        return "look" if moving else ""

    def go(self, i: int) -> None:
        i = clamp(i, 0, len(self.all) - 1)
        if i == self.at:
            self.bar.v += 5 if i else -5  # there is nothing further that way: you see him try
            return
        self.was, self.way, self.at = self.at, 1 if i > self.at else -1, i
        self.q.jump(0)
        self.q.to, self.bar.to = 1.0, float(i)
        self.went(i)

    def roll(self, way: int) -> None:
        self.go(self.at + way)

    def click(self, key) -> None:
        self.go(key if isinstance(key, int) else self.at + (-1 if key == "back" else 1))


class Mend(Shape):
    """What went wrong and what to change. code: (the number of the line or nothing, its words, "", "old" or "new"). where: which file and line that is.
    A click on the code gives pick("code")."""
    most = 440

    def __init__(self, title: str, what: str, code: list, where: str = "", run: str = "", steps=(), note: str = "") -> None:
        super().__init__(title, note)
        self.what, self.code, self.where, self.run, self.steps = what, code, where, run, list(steps)

    def rows(self) -> list:
        return [(n or "", {"old": "now", "new": "should be"}.get(kind, ""), line.strip()) for n, line, kind in self.code]

    def words(self) -> str:
        now, then = (" ".join(line.strip() for _, line, kind in self.code if kind == k) for k in ("old", "new"))
        return "\n".join(filter(None, [self.what, now and f"{self.where}. Now: {now}. " + (f"It should be: {then}" if then else "Take that out."), self.run and f"Type this: {self.run}", *(f"{n}. {s}" for n, s in enumerate(self.steps, 1)), self.note]))

    def in_words(self) -> str:
        return f"{self.title}\n{self.words()}"

    def set(self, room: float) -> None:
        self.wide, face = room, code()
        self.said = Words(self.what, BODY, PLAIN, room) if self.what else None
        y = 4 + (self.said.high if self.said else 0)
        self.name, self.lines, self.box = None, [], None
        if self.code:
            lines = [(n, line.expandtabs(4).rstrip(), kind) for n, line, kind in self.code]
            in_ = min((len(line) - len(line.lstrip()) for _, line, _ in lines if line.strip()), default=0)
            one, self.gutter = QFontMetricsF(face).horizontalAdvance("0"), 0.0
            self.gutter = 12 + one * max(len(str(n or "")) for n, *_ in lines) + 12
            self.name = Words(cut(self.where, SMALL, PLAIN, room), SMALL)
            y += 11
            self.name_at, top = y, y + self.name.high + 5
            at = top + 7
            for n, line, kind in lines:
                deep = min(16, len(line) - len(line.lstrip()) - in_) * one
                words = Words(line.strip(), SMALL, PLAIN, room - self.gutter - 10 - deep, 0, face)
                self.lines.append((at, n, words, kind, self.gutter + deep))
                at += words.high + 1
            self.box = QRectF(0, top, room, at + 6 - top)
            self.zones.append(("body", self.box, "code"))
            y = self.box.bottom()
        self.command = None
        if self.run:
            words = Words(self.run, SMALL, PLAIN, room - 38, 0, face)
            self.command = QRectF(0, y + 11, room, words.high + 16), words
            y = self.command[0].bottom()
        self.todo = []
        if self.steps:
            y += 10
            for n, step in enumerate(self.steps, 1):
                words = Words(step, BODY, PLAIN, room - (24 if len(self.steps) > 1 else 0))
                self.todo.append((y, words))
                y += words.high + 5
        self.body = y + 2

    def draw_body(self, p: QPainter) -> None:
        if self.said:
            self.said.draw(p, 0, 4, SOFT)
        if self.box:
            self.name.draw(p, 0, self.name_at, DIM)
            fill(p, self.box, look.WELL, 9)
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(self.box, 9, 9)
            p.setClipPath(clip, Qt.ClipOperation.IntersectClip)
            for y, n, words, kind, x in self.lines:
                if kind:
                    shade = QColor(NO if kind == "old" else OK)
                    shade.setAlphaF(.2 if self.near == "code" else .14)
                    fill(p, QRectF(0, y - .5, self.wide, words.high + 1), shade)
                colour = {"old": NO, "new": OK}.get(kind, DIM)
                if n:
                    Words(str(n), TINY, high=19.5).draw(p, 0, y, colour, RIGHT, self.gutter - 12)
                elif kind == "new":
                    mid = QPointF(self.gutter - 17, y + 9.75)
                    stroke(p, OK, 1.8)
                    p.drawLine(mid - QPointF(4, 0), mid + QPointF(4, 0))
                    p.drawLine(mid - QPointF(0, 4), mid + QPointF(0, 4))
                words.draw(p, x, y, SOFT if kind else DIM)
            p.restore()
        if self.command:
            box, words = self.command
            fill(p, box, look.WELL, 9)
            stroke(p, MAIN, 1.8)
            p.drawPolyline([QPointF(11, box.y() + 13), QPointF(16, box.y() + 17.8), QPointF(11, box.y() + 22.6)])
            words.draw(p, 27, box.y() + 8, SOFT)
        for n, (y, words) in enumerate(self.todo, 1):
            if len(self.todo) > 1:
                Words(str(n), SMALL, BOLD, high=20.3).draw(p, 0, y, DIM)
            words.draw(p, 24 if len(self.todo) > 1 else 0, y, TEXT)

    def click(self, key) -> None:
        if key == "code" and self.pick:
            self.pick(key)


class Try(Shape):
    """A few sliders, what comes out, and a line that moves along. model: see whatif.py, that works it all out."""
    most, H, EACH = 420, 128.0, 47.0
    drags = True  # it wants to know where your mouse goes while you hold it down

    def __init__(self, model) -> None:
        super().__init__(model.title, model.note)
        self.model, self.held, self.sure = model, None, set()  # sure: the ones you chose yourself, so nothing about them is assumed any more
        self.far = {i.key: Spring(i.high, 170, 1.0) for i in model.inputs}
        self.q = {i.key: Spring(i.value, 170, 1.0) for i in model.inputs}
        self.low, self.high, self.end = Spring(0, 150, 1.0), Spring(1, 150, 1.0), Spring(1, 150, 1.0)
        self.work()
        for one in (self.low, self.high, self.end):
            one.jump(one.to)

    @property
    def rolls(self) -> bool:
        """The wheel is for a slider only while your mouse is on it."""
        return any(i.key == self.near for i in self.model.inputs)

    def values(self) -> dict:
        return {i.key: i.near(self.q[i.key].x) for i in self.model.inputs}

    def work(self) -> None:
        """Everything anew for where the sliders are."""
        self.now = self.values()
        self.got = self.model.of(self.now)
        self.name, self.dots, self.unit, self.x, end = self.model.line(self.now)
        if len(self.dots) > 1:
            ys = [y for _, y in self.dots]
            self.marks = ticks(min(ys), max(ys))[:7]
            self.low.to, self.high.to = self.marks[0], max(self.marks[-1], max(ys))
            self.end.to = float(end)
        self.begin = self.dots[0][0] if self.dots else 0.0

    def move(self, key: str, v: float) -> None:
        """That slider goes there by itself, further than it went if it has to."""
        i = next(i for i in self.model.inputs if i.key == key)
        i.high, i.step = max(i.high, v), min(i.step, 10 ** math.floor(math.log10(abs(v)))) if v and abs(i.near(v) - v) > 1e-9 else i.step
        self.q[key].to, self.far[key].to = v, i.high
        self.sure.add(key)

    def again(self) -> None:
        for i in self.model.inputs:
            self.q[i.key].to = i.value
        self.sure.clear()

    def rows(self) -> list:
        return [*((r.name, amounts(v, r.unit)) for r, v in zip(self.model.results, self.got)), *((i.name, amounts(self.now[i.key], i.unit)) for i in self.model.inputs)]

    def words(self) -> str:
        return self.model.in_words(self.now) + (f"\n{self.note}" if self.note else "")

    def in_words(self) -> str:
        return f"{self.title}\n{self.words()}"

    def set(self, room: float) -> None:
        self.wide, more = room, len(self.got) - 1
        self.top = 4 + 38 + 19 + (12 + 38 if more else 0) + 10
        self.chart = self.top + 20
        self.top += 20 + self.H + 8 if len(self.dots) > 1 else 0
        self.L, self.track = 52.0, (9.0, room - 9)
        self.body = 6 + self.EACH * len(self.model.inputs) - 6
        for n, i in enumerate(self.model.inputs):
            self.zones.append(("body", QRectF(-8, 6 + n * self.EACH + 18, room + 16, 25), i.key))

    # --- where things are ------------------------------------------------------------------------------------------------------------
    def X(self, x: float) -> float:
        return self.L + (self.wide - self.L - 10) * clamp((x - self.begin) / max(1e-9, self.end.x - self.begin), 0, 1)

    def Y(self, y: float) -> float:
        return self.chart + 6 + (self.H - 26) * (1 - (y - self.low.x) / max(1e-9, self.high.x - self.low.x))

    def knob(self, i) -> float:
        a, b = self.track
        return a + (b - a) * clamp((self.q[i.key].x - i.low) / (self.far[i.key].x - i.low), 0, 1)

    # --- drawing ------------------------------------------------------------------------------------------------------------------------
    def draw_top(self, p: QPainter) -> None:
        said = [(r.name, amounts(v, r.unit)) for r, v in zip(self.model.results, self.got)]
        one = figure(said[0][1], self.wide)
        one.draw(p, 0, 42 - one.high)
        Words(cut(said[0][0], SMALL, PLAIN, self.wide), SMALL, high=19).draw(p, 0, 42, DIM)
        if len(said) > 1:
            each = self.wide / (len(said) - 1)
            for n, (name, value) in enumerate(said[1:]):
                Words(cut(value, TITLE, BOLD, each - 10), TITLE, BOLD, high=20).draw(p, n * each, 73)
                Words(cut(name, SMALL, PLAIN, each - 10), SMALL, high=18).draw(p, n * each, 93, DIM)
        if len(self.dots) < 2:
            return
        over = self.model.over
        Words(cut(self.name if over else f"{self.name}, as you move “{self.model.inputs[0].name}”", SMALL, PLAIN, self.wide), SMALL, high=18).draw(p, 0, self.chart - 20, DIM)
        floor, right = self.chart + self.H - 20, self.wide - 10
        p.save()
        for v in self.marks:
            y = self.Y(v)
            if self.chart <= y <= floor + 1:
                fill(p, QRectF(self.L, round(y) - .5, right - self.L, 1), GRID)
                Words(self.tick(v), TINY, high=16).draw(p, 0, y - 8, DIM, RIGHT, self.L - 8)
        line = QPainterPath()
        for n, (x, y) in enumerate(self.dots):
            at = QPointF(self.X(x), clamp(self.Y(y), self.chart - 2, floor + 2))
            line.lineTo(at) if n else line.moveTo(at)
        under = QPainterPath(line)
        under.lineTo(self.X(self.dots[-1][0]), floor)
        under.lineTo(self.X(self.dots[0][0]), floor)
        shade = QColor(COLOURS[0])
        shade.setAlphaF(.16)
        p.fillPath(under, shade)
        stroke(p, COLOURS[0], 2)
        p.drawPath(line)
        first = self.model.inputs[0]
        here = None if over else self.now[first.key]
        ends = (number(round(self.begin, 2)), amounts(self.end.x, self.x if self.x.endswith("s") else f"{self.x}s")) if over else (amounts(self.begin, self.x), amounts(self.end.x, self.x))
        for text, x in zip(ends, (self.L, right)):
            one = Words(text, TINY, high=16)
            one.draw(p, clamp(x - one.wide / 2, self.L, self.wide - one.wide), floor + 4, DIM)
        if here is not None and self.got[0] is not None and math.isfinite(self.got[0]):
            x, y = self.X(self.q[first.key].x), clamp(self.Y(self.got[0]), self.chart, floor)
            fill(p, QRectF(x - .5, y, 1, floor - y), "#66ffffff")
            p.setPen(QPen(QColor(RING), 2))
            p.setBrush(QColor(MAIN))
            p.drawEllipse(QPointF(x, y), 5, 5)
        p.restore()

    def tick(self, v: float) -> str:
        most = max(map(abs, self.marks))  # all of them the same way
        return "0" if not v else f"{number(v / 1e6)}M" if most >= 1e6 else f"{number(v / 1000)}k" if most >= 10000 else number(v)

    def draw_body(self, p: QPainter) -> None:
        for n, i in enumerate(self.model.inputs):
            y, hot = 6 + n * self.EACH, self.held == i.key or self.near == i.key
            value = Words(amounts(self.now[i.key], i.unit), BODY, BOLD, high=20)
            value.draw(p, 0, y, TEXT, RIGHT, self.wide)
            name = Words(cut(i.name, BODY, PLAIN, self.wide - value.wide - 12), BODY, high=20)
            name.draw(p, 0, y, TEXT)
            if i.assumed and i.key not in self.sure and (room := self.wide - value.wide - name.wide - 24) > 60:
                Words(cut(f"assumed{': ' + i.why if i.why else ''}", SMALL, PLAIN, room), SMALL, high=20).draw(p, name.wide + 9, y + .5, WARN)
            x, mid, (a, b) = self.knob(i), y + 31, self.track
            fill(p, QRectF(a - 2, mid - 2, b - a + 4, 4), "#2effffff", 2)
            fill(p, QRectF(a - 2, mid - 2, x - a + 2, 4), MAIN, 2)
            r = 8.5 if self.held == i.key else 8 if hot else 7
            p.setPen(QPen(QColor(RING), 2))
            p.setBrush(QColor("#fff3d6" if hot else "#f2ede2"))
            p.drawEllipse(QPointF(x, mid), r, r)

    # --- your hand on it ------------------------------------------------------------------------------------------------------------------
    def drag(self, key, at: QPointF, begin: bool = False) -> bool:
        """You hold that slider, and your mouse is there. True: it is one that you can hold."""
        i = next((i for i in self.model.inputs if i.key == key), None)
        if not i:
            return False
        a, b = self.track
        self.q[key].to = i.near(i.low + (i.high - i.low) * clamp((at.x() - a) / (b - a), 0, 1))
        self.held = key
        self.sure.add(key)
        return True

    def drop(self) -> None:
        self.held = None

    def roll(self, way: int) -> None:
        """A step of the wheel, for the slider your mouse is on: up is more."""
        if i := next((i for i in self.model.inputs if i.key == self.near), None):
            self.q[i.key].to = i.near(self.q[i.key].to - way * max(i.step, (i.high - i.low) / 60 // i.step * i.step))
            self.sure.add(i.key)

    def step(self, dt: float) -> str:
        moving = [q for q in self.q.values() if not q.still]
        for q, i in zip(self.q.values(), self.model.inputs):
            if not q.still:
                q.step(dt)
                if abs(q.x - q.to) < (i.high - i.low) * 2e-4 and abs(q.v) < (i.high - i.low) * 2e-3:
                    q.jump(q.to)
        if moving:
            self.work()
        others = [one for one in (self.low, self.high, self.end, *self.far.values()) if not one.still]
        for one in others:
            one.step(dt)
            if abs(one.x - one.to) < 1e-4 * max(1, abs(self.high.to - self.low.to)) and abs(one.v) < 1e-3 * max(1, abs(self.high.to - self.low.to)):
                one.jump(one.to)
        return "look" if moving or others else ""


class Check(Opening):
    """Whether one thing is as another asks for. rows: (missing, unsure or met; what; why)."""
    most = 400
    LOOK = {"missing": (NO, "missing"), "unsure": (WARN, "not sure"), "met": (OK, "met")}

    def __init__(self, title: str, rows: list, note: str = "") -> None:
        super().__init__(title, note, len(rows))
        self.all = rows

    def rows(self) -> list:
        return [(self.LOOK[k][1], what, why) for k, what, why in self.all]

    def words(self) -> str:
        return "\n".join(f"{b}: {a}. {c}" for a, b, c in self.rows()) + (f"\n{self.note}" if self.note else "")

    def set(self, room: float) -> None:
        self.top = 5 + 18.9 + 9
        super().set(room)

    def draw_top(self, p: QPainter) -> None:
        x = 0.0
        for kind, (colour, name) in self.LOOK.items():
            if n := sum(r[0] == kind for r in self.all):
                sign(p, kind, x, 5 + 1.5, colour)
                one = Words(f"{n} {name}", SMALL)
                one.draw(p, x + 22, 5, DIM)
                x += 22 + one.wide + 14

    def head(self, i: int, room: float) -> float:
        if not hasattr(self, "names") or self.names[0] != room:
            self.names = room, [Words(what, BODY, PLAIN if kind == "met" else BOLD, room - 30) for kind, what, _ in self.all], [Words(why, SMALL, PLAIN, room - 30) if why else None for _, _, why in self.all]
        return self.names[1][i].high + 14

    def inner(self, i: int, room: float) -> float:
        why = self.names[2][i]
        return why.high + 9 if why else 0.0

    def draw_head(self, p: QPainter, i: int, high: float) -> None:
        kind = self.all[i][0]
        sign(p, kind, 0, 9, self.LOOK[kind][0])
        self.names[1][i].draw(p, 30, 7, SOFT if kind == "met" else TEXT)

    def draw_inner(self, p: QPainter, i: int) -> None:
        self.names[2][i].draw(p, 30, 1, SOFT)


class Against(Check):
    """The same for two texts. rows: (missing, unsure or met; what; why; the words that ask it; the words that show it). names: what the two are called.
    A click on one of those sentences gives pick((row, "asked" or "shown"))."""
    most = 440

    def __init__(self, title: str, rows: list, names: tuple, note: str = "") -> None:
        super().__init__(title, [r[:3] for r in rows], note)
        self.quotes, self.called = [r[3:5] for r in rows], names

    def rows(self) -> list:
        return [(*r, *(f"{name}: “{q}”" for name, q in zip(self.called, two) if q)) for r, two in zip(super().rows(), self.quotes)]

    def words(self) -> str:
        return "\n".join(f"{b}: {a}. {' '.join(c)}" for a, b, *c in self.rows()) + (f"\n{self.note}" if self.note else "")

    def in_words(self) -> str:
        return "\n\n".join([self.title, *("\n".join([f"{b}: {a}", *filter(None, c)]) for a, b, *c in self.rows())])

    def inner(self, i: int, room: float) -> float:
        if not hasattr(self, "said") or self.said[0] != room:
            self.said = room, {}
        high, mine = super().inner(i, room), []
        for side, name, quote in zip(("asked", "shown"), self.called, self.quotes[i]):
            if quote:
                a, b = Words(cut(f"In {name}", SMALL, PLAIN, room - 46), SMALL), Words(f"“{quote}”", SMALL, PLAIN, room - 46)
                mine.append((QRectF(22, high, room - 14, a.high + b.high + 11), (i, side), a, b))
                high += a.high + b.high + 13
        self.said[1][i] = mine
        return high + (6 if mine else 0)

    def buttons(self, i: int) -> list:
        return [(box, key) for box, key, *_ in self.said[1][i]]

    def draw_inner(self, p: QPainter, i: int) -> None:
        if self.names[2][i]:
            super().draw_inner(p, i)
        for box, key, a, b in self.said[1][i]:
            if self.near == key:
                fill(p, box, PRESS, 8)
            a.draw(p, 30, box.y() + 5, DIM)
            b.draw(p, 30, box.y() + 5 + a.high, TEXT if self.near == key else SOFT)

    def click(self, key) -> None:
        if isinstance(key, tuple):
            if self.pick:
                self.pick(key)
        else:
            super().click(key)


class Steps(Opening):
    """What to do, one after the other. rows: (what, how, what to type or nothing). You tick them off."""
    most = 420

    def __init__(self, title: str, rows: list, note: str = "") -> None:
        super().__init__(title, note, len(rows))
        self.all, self.plain, self.done, self.told, self.until, self.age = rows, title, set(), "", 0.0, 0.0
        self.open, self.q[0].x, self.q[0].to = 0, 1.0, 1.0
        self.code = code()
        self.ticked, self.copied, self.lit = [Turning(False) for _ in rows], Turning("Copy"), [float(i == 0) for i in range(len(rows))]  # lit: how gold its number is
        self.names_ = [Turning(self.name_of(i)) for i in range(len(rows))]

    def name_of(self, i: int) -> str:
        return "Not done yet" if i in self.done else "Done" if len(self.all) - len(self.done) == 1 else "Done, next"

    def rows(self) -> list:
        return [(n, *filter(None, r)) for n, r in enumerate(self.all, 1)]

    def words(self) -> str:
        return "\n".join(f"{n}. {a}. {b}" + (f"\n{c}" if c else "") for n, (a, b, c) in enumerate(self.all, 1)) + (f"\n{self.note}" if self.note else "")

    in_words = words

    @property
    def at(self) -> int:
        """The first that is still to be done, -1 when all are."""
        return next((i for i in range(len(self.all)) if i not in self.done), -1)

    def set(self, room: float) -> None:
        self.top = 9.0
        self.names = [(Words(a, BODY, PLAIN if i in self.done else BOLD, room - 30), Words(b, SMALL, PLAIN, room - 30) if b else None, Words(c, SMALL, PLAIN, room - 30 - 22, 0, self.code) if c else None) for i, (a, b, c) in enumerate(self.all)]
        super().set(room)

    def head(self, i: int, room: float) -> float:
        return self.names[i][0].high + 14

    def inner(self, i: int, room: float) -> float:
        _, how, code = self.names[i]
        self.button_at = getattr(self, "button_at", {})
        y = 1 + (how.high if how else 0) + (7 + code.high + 16 if code else 0) + 9
        self.button_at[i] = y
        return y + 30 + 2 + 8

    def buttons(self, i: int) -> list:
        x, y, out = 30.0, self.button_at[i], []
        for key, text in (("done", self.names_[i].shown), *([("copy", self.copied.shown)] if self.all[i][2] else [])):
            w = wide(text if key == "done" else "Copied", BODY, BOLD if key == "done" else PLAIN) + 24
            out.append((QRectF(x, y, w, 30), (key, i, text)))
            x += w + 7
        return out

    def draw_head(self, p: QPainter, i: int, high: float) -> None:
        done, now, see = self.ticked[i].shown, self.lit[i], p.opacity()
        if now < 1:
            p.setPen(QPen(QColor(OK if done else DIM), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(10, 18), 9.25, 9.25)
        if now:
            p.setOpacity(see * now)
            fill(p, QRectF(0, 8, 20, 20), MAIN, 10)
        p.setOpacity(see * self.ticked[i].see)
        if done:
            sign(p, "met", 4, 12, OK, 12)
        else:
            Words(str(i + 1), TINY, BOLD, high=20).draw(p, 0, 7.5, ON if now > .5 else TEXT, MID, 20)
        p.setOpacity(see)
        self.names[i][0].draw(p, 30, 7, DIM if done else TEXT)

    def draw_inner(self, p: QPainter, i: int) -> None:
        _, how, code = self.names[i]
        y = 1.0
        if how:
            how.draw(p, 30, y, SOFT)
            y += how.high
        if code:
            fill(p, QRectF(30, y + 7, self.wide - 30, code.high + 16), look.WELL, 9)
            code.draw(p, 41, y + 15, SOFT)
        for box, (key, _, text) in self.buttons(i):
            near = isinstance(self.near, tuple) and self.near[0] == key
            if key == "done":
                fill(p, box, LIT if near else MAIN, 8)
            else:
                if near:
                    fill(p, box, PRESS, 8)
                p.setPen(QPen(QColor(LINE), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 8, 8)
            see, one = p.opacity(), self.names_[i] if key == "done" else self.copied
            p.setOpacity(see * one.see)
            Words(text, BODY, BOLD if key == "done" else PLAIN, high=30).draw(p, box.x(), box.y() - .5, ON if key == "done" else TEXT, MID, box.width())
            p.setOpacity(see)

    def click(self, key) -> None:
        if isinstance(key, int):
            return super().click(key)
        what, i, _ = key
        if what == "copy":
            self.told, self.until = "Copied", self.age + 1.6
            if self.act:
                self.act("copy", self.all[i][2])
            return
        self.done ^= {i}
        self.told = ""
        self.unfold(self.at)
        n, all_ = len(self.done), len(self.all)
        self.title = "All done" if n == all_ else f"{n} of {all_} done" if n else self.plain
        if self.act:
            self.act("done", n == all_)

    def step(self, dt: float) -> str:
        self.age += dt
        if self.told and self.age > self.until:
            self.told = ""
        self.copied.to(self.told or "Copy")
        moving = self.copied.step(dt)
        for i, (tick, name) in enumerate(zip(self.ticked, self.names_)):
            tick.to(i in self.done)
            if i == self.open or not self.q[i].x:  # while it folds up its button says what it said
                name.to(self.name_of(i))
            goal = float(i == self.at)
            if self.lit[i] != goal:
                self.lit[i], moving = goal if abs(goal - self.lit[i]) < .02 else self.lit[i] + (goal - self.lit[i]) * (1 - math.exp(-dt * 16)), True
            moving |= tick.step(dt) | name.step(dt)
        if moving:
            self.put()
        return super().step(dt) or ("look" if moving else "")


# --- the same as a table ---------------------------------------------------------------------------------------------------
class Choose(Shape):
    """What he is about to do with some files, before he does it: you take out what you don't want.

    rows: (which head it stands under, its name, what it becomes or nothing, a small line or nothing). heads: (name, a small word); one of no name is not drawn.
    single: under each head one of them stays and the others go; a click makes another the one that stays, and a click on the head leaves all of those alone."""
    most, snug = 620, True

    def __init__(self, title: str, rows: list, heads: list, note: str = "", said=None, single: bool = False, off=(), stays: dict | None = None) -> None:
        super().__init__(title, note)
        self.all, self.heads, self.single, self.said = rows, heads, single, said or (lambda one: f"{len(one.on)} of {len(rows)}")
        self.off = set(off)  # single: heads; else rows
        self.stays = stays or {}

    @property
    def on(self) -> list[int]:
        """Those that he does it with."""
        return [i for i, r in enumerate(self.all) if (r[0] not in self.off and self.stays.get(r[0]) != i if self.single else i not in self.off)]

    def of(self, g: int) -> list[int]:
        return [i for i, r in enumerate(self.all) if r[0] == g]

    def rows(self) -> list:
        on = set(self.on)
        return [("goes" if i in on else "stays", self.heads[r[0]][0], *filter(None, r[1:4])) for i, r in enumerate(self.all)]

    def words(self) -> str:
        return self.said(self) + "\n" + "\n".join(", ".join(filter(None, map(str, r))) for r in self.rows()) + (f"\n{self.note}" if self.note else "")

    def natural(self, room: float) -> float:
        left = max((wide(r[1]) for r in self.all), default=0)
        right = max((wide(r[2]) for r in self.all if r[2]), default=0)
        more = max((wide(r[3], SMALL) for r in self.all if r[3]), default=0)
        return min(room, max(26 + max(left, more) + (right + 40 if right else 0) + (56 if self.single else 0), *(26 + wide(a, BODY, BOLD) + wide(b, SMALL) + 24 for a, b in self.heads), wide(self.said(self), SMALL), 200))

    def set(self, room: float) -> None:
        self.wide = room
        self.top = 5 + 18.9 + 9
        left, right = max((wide(r[1]) for r in self.all), default=0), max((wide(r[2]) for r in self.all if r[2]), default=0)
        free = room - 26 - (56 if self.single else 0) - (40 if right else 0)
        if left + right > free and right:  # both give way, the longer one first
            half = free / 2
            left, right = (left, free - left) if left < half else (free - right, right) if right < half else (half, half)
        self.cols = min(left, free) if right else free, right
        self.lines, y, was = [], 0.0, None
        for i, (g, a, b, small) in enumerate(self.all):
            if g != was:
                was = g
                if self.heads[g][0]:
                    y += 8 if self.lines else 0
                    self.lines.append(("head", g, y, 32.0, Words(cut(self.heads[g][0], BODY, BOLD, room - 30 - wide(self.heads[g][1], SMALL) - 12), BODY, BOLD), Words(self.heads[g][1], SMALL) if self.heads[g][1] else None, None))
                    self.zones.append(("body", QRectF(-8, y, room + 16, 32), ("head", g)))
                    y += 32
            one, two = Words(a, BODY, room=self.cols[0]), Words(b, BODY, room=self.cols[1]) if b else None
            three = Words(small, SMALL, room=room - 26 - (56 if self.single else 0), high=17) if small else None
            high = max(one.high, two.high if two else 0) + (three.high if three else 0) + 10
            self.lines.append(("row", i, y, high, one, two, three))
            self.zones.append(("body", QRectF(-8, y, room + 16, high), i))
            y += high
        self.body = y

    def draw_top(self, p: QPainter) -> None:
        Words(self.said(self), SMALL).draw(p, 0, 5, DIM)

    def tick(self, p: QPainter, y: float, how: str) -> None:
        """A box on 16 by 16, with a tick, with a line when only some are chosen, or empty."""
        box = QRectF(.5, y + .5, 15, 15)
        if how == "none":
            stroke(p, REST, 1.3)
            return p.drawRoundedRect(box, 4, 4)
        fill(p, box, MAIN, 4)
        if how == "all":
            sign(p, "met", 1, y + 1, RING, 14, 2.2)
        else:
            stroke(p, RING, 2.2)
            p.drawLine(QPointF(4.5, y + 8), QPointF(11.5, y + 8))

    def draw_body(self, p: QPainter) -> None:
        on = set(self.on)
        for kind, n, y, high, one, two, three in self.lines:
            if self.near == (("head", n) if kind == "head" else n):
                fill(p, QRectF(-8, y, self.wide + 16, high), PRESS, 9)
            if kind == "head":
                mine = self.of(n)
                some = n not in self.off if self.single else sum(i in on for i in mine)
                self.tick(p, y + 8, ("all" if some else "none") if self.single else "none" if not some else "all" if some == len(mine) else "some")
                one.draw(p, 26, y + 6, TEXT)
                if two:
                    two.draw(p, 26 + one.wide + 9, y + 7.5, DIM)
                continue
            goes, g, x = n in on, self.all[n][0], 26
            if self.single:
                stays = self.stays.get(g) == n and g not in self.off
                p.setPen(QPen(QColor(OK if stays else REST), 1.4))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(8, y + 5 + ROW / 2), 6.2, 6.2)
                if stays:
                    fill(p, QRectF(8 - 3.2, y + 5 + ROW / 2 - 3.2, 6.4, 6.4), OK, 3.2)
                word = Words("stays" if not goes else "goes", SMALL)
                word.draw(p, self.wide - word.wide, y + 6, OK if stays else DIM)
            else:
                self.tick(p, y + 5 + ROW / 2 - 8, "all" if goes else "none")
            one.draw(p, x, y + 5, TEXT if goes or self.single else DIM)
            if three:
                three.draw(p, x, y + high - 5 - three.high, DIM)
            if two:
                at, mid = x + self.cols[0] + 12, y + 5 + ROW / 2
                stroke(p, REST, 1.4)
                p.drawLine(QPointF(at, mid), QPointF(at + 14, mid))
                p.drawPolyline([QPointF(at + 10, mid - 3.5), QPointF(at + 14, mid), QPointF(at + 10, mid + 3.5)])
                two.draw(p, at + 28, y + 5, TEXT if goes else DIM)

    def click(self, key) -> None:
        if isinstance(key, tuple):
            g = key[1]
            if self.single:
                self.off ^= {g}
            else:
                mine = set(self.of(g))
                self.off = self.off - mine if mine & self.off else self.off | mine
        elif self.single:
            g = self.all[key][0]
            self.off.discard(g)
            self.stays[g] = key
        else:
            self.off ^= {key}
        if self.pick:
            self.pick(key)


class Eyes(Shape):
    """What he keeps an eye on. get: gives (its number, its name, how it stands) of each, asked again all the time, so that it is always what is true now.
    A click on the mark at the end of a row takes that one off; the ones below it move up."""
    most, snug, OUT = 460, True, 10  # OUT: how far those marks stand out, so that they are right under the one of the card itself

    def __init__(self, title: str, get, note: str = "") -> None:
        super().__init__(title, note)
        self.get, self.all, self.at, self.next = get, list(get()), {}, 0.0

    def rows(self) -> list:
        return [(name, state) for _, name, state in self.all]

    def words(self) -> str:
        return "\n".join(", ".join(r) for r in self.rows()) + (f"\n{self.note}" if self.note else "")

    def natural(self, room: float) -> float:
        return min(room, max([240, *(48 + max(wide(a), wide(b, SMALL) + 60) for _, a, b in self.all)]))  # room to spare: how it stands changes while you look

    def set(self, room: float) -> None:
        self.wide, self.top, y, self.puts = room, 6.0, 0.0, []
        for n, name, state in self.all:
            one = Words(name, BODY, room=room - 44)
            high = one.high + 18 + 14
            self.at.setdefault(n, Spring(y, *look.OPEN)).to = y
            self.puts.append((n, high, one, cut(state, SMALL, PLAIN, room - 44)))
            self.zones.append(("body", QRectF(room - 28 + self.OUT, y + high / 2 - 14, 28, 28), n))
            y += high
        self.body = y

    def step(self, dt: float) -> str:
        self.next -= dt
        if self.next <= 0:
            self.next = .5
            now = list(self.get())
            if now != self.all:
                same = [r[:2] for r in now] == [r[:2] for r in self.all]
                self.all = now
                if not same:
                    return "size"
                self.puts = [(n, high, one, cut(r[2], SMALL, PLAIN, self.wide - 44)) for (n, high, one, _), r in zip(self.puts, now)]
                return "look"
        moving = [s for s in self.at.values() if not s.still]
        for s in moving:
            s.step(dt)
        return "look" if moving else ""

    def draw_body(self, p: QPainter) -> None:
        for n, high, one, state in self.puts:
            y = self.at[n].x
            one.draw(p, 0, y + 7, TEXT)
            Words(state, SMALL).draw(p, 0, y + 7 + one.high, DIM)
            cross(p, self.wide - 28 + self.OUT, y + high / 2 - 14, self.near == n)

    def click(self, key) -> None:
        if self.pick:
            self.pick(key)
            self.next = 0.0


class Flow:
    """A text over some lines, in which the words that were looked for stand out."""

    def __init__(self, text: str, size: float, room: float, mark: set, high: float = 17.5, most: int = 4) -> None:
        import facts
        f = QFontMetricsF(font(size))
        self.size, self.bits, self.mark = size, [], mark
        x, y, space = 0.0, 0.0, f.horizontalAdvance(" ")
        for word in text.split():
            w = f.horizontalAdvance(word)
            if x and x + w > room:
                if y + high >= most * high:
                    self.bits.append((x - space, y, "…", False))
                    break
                x, y = 0.0, y + high
            word = word if w <= room else cut(word, size, PLAIN, room)
            self.bits.append((x, y, word, bool(mark) and bool(facts.alike(facts.stems(word), mark))))
            x += w + space
        self.up, self.high = f.ascent() + (high - f.height()) / 2, y + high if self.bits else 0

    def draw(self, p: QPainter, x: float, y: float, colour=DIM, bright=TEXT) -> None:
        p.setFont(font(self.size))
        for a, b, word, hit in self.bits:
            p.setPen(QColor(bright if hit else colour))
            p.drawText(QPointF(x + a, y + b + self.up), word)


class Places(Shape):
    """Things that were found, each with the words that show it. A click on one opens it there.

    rows: (what it is, a small word at the right, a line or two). mark: the words that stand out in those lines. source: the small line says where the row comes from.
    intro: what stands over them."""
    most, snug = 460, True

    def __init__(self, title: str, rows: list, note: str = "", mark: str = "", intro: str = "", source: bool = False) -> None:
        import facts
        super().__init__(title, note)
        self.all, self.mark, self.intro, self.source, self.on = rows, facts.stems(mark), intro, source, None

    def rows(self) -> list:
        return [tuple(filter(None, r)) for r in self.all]

    def words(self) -> str:
        return "\n".join(filter(None, (self.intro, *(" (".join((r[0], r[2])) + ")" if self.source else ", ".join(filter(None, r)) for r in self.all), "" if self.source else self.note)))

    def natural(self, room: float) -> float:
        return min(room, max(260, *(wide(a, BODY, BOLD) + (wide(b, SMALL) + 24 if b else 0) for a, b, _ in self.all), *(min(400, wide(c, SMALL)) for *_, c in self.all), min(430, wide(self.intro))))

    def set(self, room: float) -> None:
        self.wide = room
        self.head = Words(self.intro, BODY, room=room) if self.intro else None
        self.top = self.head.high + 14 if self.head else 7.0
        self.lines, y = [], 0.0
        for i, (a, b, c) in enumerate(self.all):
            right = Words(b, SMALL) if b else None
            one = Words(a, BODY, PLAIN if self.source else BOLD, room) if self.source else Words(cut(a, BODY, BOLD, room - (right.wide + 14 if right else 0)), BODY, BOLD)
            two = Flow(c, SMALL, room, self.mark) if c else None
            high = one.high + (two.high + 1 if two else 0) + 12
            self.lines.append((y, high, one, right, two))
            self.zones.append(("body", QRectF(-8, y, room + 16, high), i))
            y += high
        self.body = y

    def draw_top(self, p: QPainter) -> None:
        if self.head:
            self.head.draw(p, 0, 4, TEXT)

    def draw_body(self, p: QPainter) -> None:
        for i, (y, high, one, right, two) in enumerate(self.lines):
            if i in (self.near, self.on):
                fill(p, QRectF(-8, y, self.wide + 16, high), PRESS, 9)
            one.draw(p, 0, y + 6, TEXT)
            if right:
                right.draw(p, self.wide - right.wide, y + 7.5, DIM)
            if two:
                two.draw(p, 0, y + 7 + one.high)

    def click(self, i) -> None:
        self.on = None if self.on == i else i
        if self.pick:
            self.pick(self.on)


def both(chart: Shape, head: str = "") -> Shape:
    """Gives the chart its table, and the table its chart."""
    if isinstance(chart, Bars):
        total = sum(r[1] for r in chart.all)
        t = Table(chart.title, [head or "What", "How much", "Share"], [[r[0], amount(r[1], chart.unit), f"{round(r[1] / total * 100)}%" if total else ""] for r in chart.all], nums=(1, 2), values=[(r[0].casefold(), r[1], r[1]) for r in chart.all], note=chart.note, most=400, snug=False)
    elif isinstance(chart, Parts):
        t = Table(chart.title, [head or "What", "Amount", "Share"], [list(r) for r in chart.rows()], nums=(1, 2), values=[(n.casefold(), v, v) for n, v in chart.all], note=chart.note, most=390, snug=False)
    else:
        t = Table(chart.title, [head or "When", *(n or "Value" for n, _ in chart.sets)], [list(r) for r in chart.rows()[1:]], nums=range(1, 1 + len(chart.sets)), values=[(i, *(vs[i] for _, vs in chart.sets)) for i in range(len(chart.x))], note=chart.note, most=400 if len(chart.sets) < 3 else 466, snug=False)
    chart.other, t.other = t, chart
    return chart


# --- what Claude gives -------------------------------------------------------------------------------------------------------
ASKED = (
    " Give \"card\" as well when the answer is clearer seen than read, and leave it out for everything else. \"answer\" stays complete without it, and \"head\" then says what the card shows. A card is one of these:\n"
    "{\"kind\":\"figure\",\"big\":\"16 days\",\"sub\":\"what it is, max 12 words\"}: one number, date or time is the whole answer. big: max 14 letters. How long until or since something, from two days on: the calendar days between the dates, no hours\n"
    "{\"kind\":\"table\",\"head\":[\"\",\"A\",\"B\"],\"rows\":[[\"Price\",\"Rs 5\",\"Rs 7\"]],\"best\":[1]}: two or more things compared on several points, or a list with several facts each. At most 6 columns and 20 rows, a cell max 6 words. best: for each row the number of the column that is best, 0 for none; leave it out when nothing is better or worse\n"
    "{\"kind\":\"bars\",\"unit\":\"min\",\"rows\":[[\"name\",164,[[\"a part of it\",121]]]]}: amounts beside each other, the largest first, 2 to 12. The parts can be left out\n"
    "{\"kind\":\"line\",\"unit\":\"Rs\",\"x\":[\"Jul\",\"Aug\",\"Sep\"],\"lines\":[[\"This year\",[4100,4300,4200]]]}: how something changes with time, 3 to 36 points, at most 3 lines, all of the same length\n"
    "{\"kind\":\"parts\",\"unit\":\"Rs\",\"rows\":[[\"Rent\",28000]]}: what one whole is made of, 2 to 10, together all of it\n"
    "{\"kind\":\"dates\",\"rows\":[[\"4 January\",\"what happens\",\"more, max 6 words\",\"2027-01-04\",\"quote\"]]}: two or more dates or deadlines, in their order\n"
    "{\"kind\":\"day\",\"days\":[{\"name\":\"Today\",\"date\":\"2027-01-04\",\"title\":\"what matters on it, max 8 words\",\"rows\":[[\"09:00\",\"10:00\",\"what\",\"where\"]]}]}: what is on at which time, of a timetable or calendar, at most 5 days, the one asked for first. A title never says now, next or later: the card shows that itself, and it stays there while time goes on\n"
    "{\"kind\":\"checklist\",\"rows\":[[\"missing\",\"what is asked for, max 8 words\",\"why, max 25 words\",\"quote\"]]}: whether something meets a list of demands. First word: missing, unsure or met\n"
    "{\"kind\":\"steps\",\"rows\":[[\"max 7 words\",\"how, max 25 words\",\"what to type exactly, or empty\"]]}: how to do something, 2 to 10 steps\n"
    "Any card can have \"note\": the unit, or where it comes from, max 14 words. Amounts are bare numbers, with the unit apart. Every number, date and name in it stands in the material, or follows from it by plain counting: never fill a gap or guess one. quote: the words in the text that say it, copied EXACTLY out of one sentence, or empty.")


class No(ValueError):
    """This is no card he can trust."""


def text(value, most: int, need: bool = False) -> str:
    out = " ".join(str(value).replace("—", ",").split()) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""
    if need and not out:
        raise No("a name is missing")
    return out if len(out) <= most else out[:most - 1].rstrip() + "…"


def many(value, low: int, high: int) -> list:
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise No(f"not {low} to {high} of them")
    return value


def plain(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value) > 1e15:
        raise No("not a number")
    return float(value)


def cells(row, n: int) -> list:
    if not isinstance(row, list):
        raise No("not a row")
    return [*row, *[""] * n][:max(n, len(row))]


def day_of(value) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def away(days: int) -> str:
    return "Today" if not days else "Tomorrow" if days == 1 else "Yesterday" if days == -1 else f"In {days} days" if days > 0 else f"{-days} days ago"


def made(card, title: str, today: date | None = None) -> tuple:
    """The shape, and the sentence that goes with each of its rows. (None, []) when it is none. A figure is no shape: (big, sub) comes back in its place."""
    try:
        return _made(card, title, today or date.today())
    except (No, TypeError, KeyError, IndexError, AttributeError, OverflowError) as e:
        if card:
            print("No card:", repr(e)[:160], flush=True)
        return None, []


def _made(card, title: str, today: date) -> tuple:
    if not isinstance(card, dict):
        return None, []
    kind, note, unit = card.get("kind"), text(card.get("note"), 110), text(card.get("unit"), 12)
    if kind == "figure":
        big = text(card.get("big"), 40, True)
        if len(big) > 18:
            raise No("too long for one figure")
        return (big, text(card.get("sub"), 110)), []
    title = text(title, 110, True)
    if kind == "table":
        head = [text(h, 40) for h in many(card.get("head"), 2, 6)]
        rows = [[text(c, 70) for c in cells(r, 0)] for r in many(card.get("rows"), 1, 20)]
        if any(len(r) != len(head) for r in rows) or not all(head[1:]):
            raise No("the rows don't fit the headings")
        best = card.get("best")
        if best is not None:
            best = [b if isinstance(b, int) and not isinstance(b, bool) and 0 < b < len(head) else 0 for b in best] if isinstance(best, list) and len(best) == len(rows) else None
        numeric = re.compile(r"[-+]?(?:[€$£¥₹]|Rs\.? ?|[A-Z]{3} )?[\d.,]+ ?(?:%|[a-zA-Z]{1,4})?")
        nums = [] if best else [i for i in range(1, len(head)) if all(not r[i] or numeric.fullmatch(r[i]) for r in rows)]
        return Table(title, head, rows, best if best and any(best) else None, nums, note=note), []
    if kind == "bars":
        rows = []
        for r in many(card.get("rows"), 2, 12):
            name, v, inner = cells(r, 3)[:3]
            v, inner = plain(v), [(text(a, 60, True), plain(b)) for a, b in (cells(x, 2)[:2] for x in inner)] if isinstance(inner, list) else []
            if v < 0 or any(b < 0 for _, b in inner):
                raise No("a bar can't be less than nothing")
            rows.append((text(name, 60, True), v, inner[:8]))
        if not any(r[1] for r in rows):
            raise No("nothing in it")
        return both(Bars(title, rows, unit, note)), []
    if kind == "line":
        x = [text(v, 24, True) for v in many(card.get("x"), 3, 36)]
        sets = []
        for r in many(card.get("lines"), 1, 3):
            name, vs = cells(r, 2)[:2]
            sets.append((text(name, 30), [plain(v) for v in many(vs, len(x), len(x))]))
        return both(Line(title, x, sets, unit, note)), []
    if kind == "parts":
        rows = [(text(a, 60, True), plain(b)) for a, b in (cells(r, 2)[:2] for r in many(card.get("rows"), 2, 10))]
        if any(v <= 0 for _, v in rows):
            raise No("a part can't be nothing or less")
        return both(Parts(title, rows, unit, note)), []
    if kind == "dates":
        rows = [cells(r, 5)[:5] for r in many(card.get("rows"), 2, 14)]
        days = [day_of(r[3]) for r in rows]
        if all(days):  # in the order of time, whatever order they came in
            rows, days = (list(z) for z in zip(*sorted(zip(rows, days), key=lambda one: one[1])))
        lines, ahead = [], False
        for (when, what, more, _, _), d in zip(rows, days):
            left = (d - today).days if d else None
            next_ = left is not None and left >= 0 and not ahead
            ahead = ahead or next_
            lines.append((text(when, 24, True), text(what, 90, True), ". ".join(filter(None, (text(more, 70), away(left) if next_ and not re.search(r"\bdays?\b|today|tomorrow", str(more), re.I) else ""))), "past" if left is not None and left < 0 else "next" if next_ else ""))
        return Rail(title, lines, note, 60), [text(r[4], 400) for r in rows]
    if kind == "day":
        days = []
        for d in many(card.get("days"), 1, 5):
            rows = []
            for r in many(d.get("rows"), 0, 20):
                a, b, what, where = cells(r, 4)[:4]
                a, b = clock(a), clock(b)
                if a is None or b is not None and b < a:
                    raise No("no time")
                rows.append((a, b, text(what, 80, True), text(where, 60)))
            days.append((text(d.get("name"), 14, True), day_of(d.get("date")), text(d.get("title"), 90), rows))
        if not any(d[3] for d in days):
            raise No("nothing on it")
        return Day(title, days, note), []
    if kind == "checklist":
        rows = [cells(r, 4)[:4] for r in many(card.get("rows"), 2, 24)]
        if any(r[0] not in Check.LOOK for r in rows):
            raise No("not missing, unsure or met")
        rows.sort(key=lambda r: list(Check.LOOK).index(r[0]))
        return Check(title, [(r[0], text(r[1], 110, True), text(r[2], 260)) for r in rows], note), [text(r[3], 400) for r in rows]
    if kind == "steps":
        rows = []
        for r in many(card.get("rows"), 2, 10):
            what, how, code = cells(r, 3)[:3]
            rows.append((text(what, 90, True), text(how, 260), str(code or "").strip()[:600]))
        return Steps(title, rows, note), []
    raise No(f"no such kind: {str(kind)[:20]}")
