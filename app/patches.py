"""Another text over a paragraph, as if the page had it itself: the colours, the size, the weight and the side of the words that were there.

How it is made to belong to the page: the paper is the colour that lies most behind the words, the ink is the colour of the letters, both
from the picture itself, so a dark page or a coloured button stays what it is. The letters get the size of the old ones and the lines
their width; headings stay bold, a price stays at the right of its cell, what stood in the middle stays there. Sinhala is written in
Nirmala UI, which Windows has and which joins its letters rightly. A text that needs more room first gets the empty paper beside or
under it, then smaller letters, down to three quarters. What still doesn't fit goes beside it on a small sheet, never over other words."""

from __future__ import annotations

import math
import time
import unicodedata
from dataclasses import dataclass, field, replace

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPainter, QPen, QRawFont, QTextLayout, QTextOption

LEAST, LAST, SMALL = .76, .68, 11.0  # how much smaller the letters may become; those of a single line, such as a cell; and the size under which they are not made smaller at all, in screen units
SIZES = (1.0, .95, .9, .86, .82, .79, LEAST)
COMES_S = .24  # a translation comes, and goes, in so many seconds
ROOM = 6  # dots that stay free between it and whatever is next to it, at 100 %
FACES = {"SINHALA": "Nirmala UI", "TAMIL": "Nirmala UI", "DEVANAGARI": "Nirmala UI", "BENGALI": "Nirmala UI", "TELUGU": "Nirmala UI", "KANNADA": "Nirmala UI", "MALAYALAM": "Nirmala UI", "GUJARATI": "Nirmala UI", "GURMUKHI": "Nirmala UI",
         "ORIYA": "Nirmala UI", "THAI": "Leelawadee UI", "LAO": "Leelawadee UI", "KHMER": "Leelawadee UI", "HANGUL": "Malgun Gothic", "HIRAGANA": "Yu Gothic UI", "KATAKANA": "Yu Gothic UI", "CJK": "Microsoft YaHei UI", "ETHIOPIC": "Ebrima", "MYANMAR": "Myanmar Text"}


def script(text: str) -> str:
    """Which letters most of it is written in: LATIN, SINHALA, CYRILLIC and so on. Japanese has letters of its own between the Chinese ones."""
    many: dict = {}
    for c in text[:600]:
        if c.isalpha():
            name = unicodedata.name(c, "?").split()[0].split("-")[0]
            many[name] = many.get(name, 0) + 1
    if many.get("HIRAGANA", 0) + many.get("KATAKANA", 0) > .1 * sum(many.values()):
        return "HIRAGANA"
    return max(many, key=many.get) if many else ""


def tight(text: str) -> bool:
    """A language that puts no spaces between its sentences."""
    return script(text) in ("CJK", "HIRAGANA", "THAI", "LAO", "KHMER", "MYANMAR")


def light(c: tuple) -> float:
    r, g, b = ((v / 255) ** 2.2 for v in c)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: tuple, b: tuple) -> float:
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + .05) / (lo + .05)


@dataclass
class Look:
    paper: tuple
    ink: tuple
    size: float  # of the letters, in real dots
    bold: bool = False
    face: str = ""
    align: str = "left"
    even: bool = True  # is the paper one colour?
    mark: tuple | None = None  # the colour that your selection puts behind the words


class Picture:
    """The window as it was when its paragraphs were read. In real dots of the desktop."""

    def __init__(self, pixels: np.ndarray, left: int, top: int) -> None:
        self.dots, self.left, self.top = pixels[:, :, :3][:, :, ::-1], left, top

    def part(self, x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
        h, w = self.dots.shape[:2]
        a, b, c, d = max(0, round(x0) - self.left), max(0, round(y0) - self.top), min(w, round(x1) - self.left), min(h, round(y1) - self.top)
        return self.dots[b:d, a:c] if c > a and d > b else self.dots[:0, :0]

    @staticmethod
    def common(dots: np.ndarray) -> tuple:
        """The colour that is there most, and how much of it there is."""
        flat = dots.reshape(-1, 3)
        rough = (flat[:, 0].astype(np.uint32) >> 3) << 10 | (flat[:, 1].astype(np.uint32) >> 3) << 5 | flat[:, 2] >> 3
        most = np.bincount(rough).argmax()
        those = flat[rough == most]
        colour = tuple(int(v) for v in np.median(those, axis=0))
        return colour, float((np.abs(flat.astype(np.int16) - colour) < 14).all(1).mean())

    def free(self, x0: float, y0: float, x1: float, y1: float, paper: tuple) -> bool:
        """Is there nothing but paper?"""
        dots = self.part(x0, y0, x1, y1)
        if dots.shape[0] < max(1, round(y1) - round(y0)) or dots.shape[1] < max(1, round(x1) - round(x0)):
            return False  # outside the window
        return bool((np.abs(dots.astype(np.int16) - paper) < 10).all())


def look_of(block, picture: Picture, k: float) -> Look | None:
    """How the words of this paragraph look. None when nothing of it can be seen."""
    how, rows = block.how, [block.lines[i] for i in block.seen]
    parts = [p for x, y, w, h in rows if (p := picture.part(x, y, x + w, y + h)).size]
    if not parts:
        return None
    mark = None
    if block.partly or block.marked:  # selected words have the colour of a selection behind them: the paper is what lies round them
        mark, _ = picture.common(np.concatenate([p.reshape(-1, 3) for p in parts]))
        rim = [p for x, y, w, h in rows for p in (picture.part(x - 9 * k, y, x - 2 * k, y + h), picture.part(x + w + 2 * k, y, x + w + 9 * k, y + h), picture.part(x, y - 5 * k, x + w, y - 2 * k), picture.part(x, y + h + 2 * k, x + w, y + h + 5 * k)) if p.size]
        paper, much = paper_round(np.concatenate([p.reshape(-1, 3) for p in rim]), mark, how.get("paper"), picture) if rim else (mark, .5)
        mark = mark if max(abs(a - b) for a, b in zip(mark, paper)) > 10 else None
    else:
        paper, much = picture.common(np.concatenate([p.reshape(-1, 3) for p in parts]))
    dots = np.concatenate([p.reshape(-1, 3) for p in parts])
    far = np.abs(dots.astype(np.int32) - paper).sum(1)
    ink = how.get("ink")
    if not block.partly and not mark and far.max(initial=0) > 60:
        core = dots[far > .72 * np.percentile(far, 99.7)]
        seen, _ = picture.common(core) if len(core) else (ink, 0)
        if not ink or seen and max(abs(a - b) for a, b in zip(ink, seen)) > 70 and contrast(paper, seen) > contrast(paper, ink):
            ink = seen  # its first word is a link, or the program does not know
    if not ink or contrast(paper, ink) < 1.8:
        ink = (24, 25, 28) if light(paper) > .25 else (240, 240, 236)
    high = float(np.median([r[3] for r in rows]))
    size = how.get("size", 0) * 96 / 72 * k
    if not size or not 1.0 < high / size < 1.75:  # it does not say, or the page is shown larger than it is
        size = how.get("px") or high / 1.3
    bold = how["bold"] if how.get("bold") is not None else heavy(parts, paper, size)
    return Look(paper, ink, size, bold, how.get("font", ""), how.get("align") or side(block.lines), much > .32, mark)


def paper_round(rim: np.ndarray, mark: tuple, told: tuple | None, picture: Picture) -> tuple:
    """The paper round selected words, and how much of it there is. The line above or under them can be selected too: then most of what lies round them is the selection again."""
    like = lambda c: (np.abs(rim.astype(np.int16) - c) < 14).all(1)
    if told and like(told).mean() > .1:
        return told, max(.5, float(like(told).mean()))
    paper, much = picture.common(rim)
    if max(abs(a - b) for a, b in zip(paper, mark)) < 14 and len(rest := rim[~like(mark)]) > .15 * len(rim):
        other, most = picture.common(rest)
        paper = other if most > .5 else paper
    if told and contrast(paper, told) < 1.12:
        paper = told
    return paper, max(much, .5)


def heavy(parts: list, paper: tuple, size: float) -> bool:
    """Is it bold? From how thick its strokes are, when the program doesn't say."""
    thick, many = 0, 0
    for part in parts:
        far = np.abs(part.astype(np.int32) - paper).sum(2)
        ink = far > .5 * far.max(initial=1)
        edge = np.diff(np.pad(ink, ((0, 0), (1, 1))).astype(np.int8), axis=1)
        runs = np.flatnonzero(edge.ravel() == -1) - np.flatnonzero(edge.ravel() == 1)
        runs = runs[runs < .3 * size]  # not the bars of an E
        thick, many = thick + int(runs.sum()), many + len(runs)
    return many > 8 and thick / many > .135 * size


def side(lines: list) -> str:
    from paragraphs import Paragraphs
    return Paragraphs.side_of(None, lines) if len(lines) > 1 else "left"


LETTERS: dict = {}  # of each face, bold or not: which letters it was found to have; None when this PC doesn't have it


def has_all(face: str, bold: bool, text: str) -> bool:
    """Are all of these letters in that face?"""
    if (face, bold) not in LETTERS:
        LETTERS[face, bold] = {} if face in QFontDatabase.families() else None
    known, new = LETTERS[face, bold], set(text)
    if known is None:
        return False
    if new - known.keys():
        font = QFont(face)
        font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        raw = QRawFont.fromFont(font)  # not kept: it belongs to the thread that made it
        known.update({c: c.isspace() or ord(c) < 0x10000 and raw.supportsCharacter(c) for c in new - known.keys()})
    return all(known[c] for c in new)


def face_of(text: str, look: Look, size: float) -> QFont:
    names = list(dict.fromkeys(n for n in (FACES.get(script(text)), look.face, "Segoe UI", "Nirmala UI") if n))
    font = QFont()
    if has_all(names[0], look.bold, text):  # with a second name Qt opens every font of the PC to look for letters: he stood still for a quarter of a second, and kept 15 MB more
        font.setFamilies(names[:1])
        font.setStyleStrategy(QFont.StyleStrategy.NoFontMerging)
    else:
        font.setFamilies(names)
    font.setPixelSize(max(6, round(size)))
    font.setWeight(QFont.Weight.Bold if look.bold else QFont.Weight.Normal)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


@dataclass
class Patch:
    """One translated paragraph, painted: where it lies and what it covers, in real dots. It moves with the line of the page that it was made for."""
    key: int
    form: int
    picture: QImage
    left: float
    top: float
    lines: list
    text: str
    size: float  # how large its letters are, against the old ones
    beside: bool = False
    look: Look | None = None
    raw: tuple = ()  # the same for the graphics card
    since: float = 0.0
    ink: list = field(default_factory=list)  # the boxes that its words take

    @property
    def box(self) -> tuple:
        return self.left, self.top, self.left + self.picture.width(), self.top + self.picture.height()

    @property
    def old(self) -> tuple:
        return min(r[0] for r in self.lines), min(r[1] for r in self.lines), max(r[0] + r[2] for r in self.lines), max(r[1] + r[3] for r in self.lines)


def cross(a: tuple, b: tuple, more: float = 0) -> bool:
    return a[0] - more < b[2] and b[0] - more < a[2] and a[1] - more < b[3] and b[1] - more < a[3]


def flow(text: str, font: QFont, slots, align: str) -> tuple | None:
    """The text laid out in these places for a line: (left, top, width, height) each. None when they are not enough. Gives the layout, how many of them it takes, and the boxes of its words."""
    option = QTextOption()
    rtl = text and script(text) in ("ARABIC", "HEBREW", "SYRIAC", "THAANA")
    option.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight)
    option.setWrapMode(QTextOption.WrapMode.WordWrap)
    option.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute)
    layout = QTextLayout(text, font)
    layout.setTextOption(option)
    align = {"left": "right", "right": "left"}.get(align, align) if rtl else align
    boxes = []
    layout.beginLayout()
    for x, y, w, h in slots:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(w)
        wide = line.naturalTextWidth()
        if wide > w + .5:  # one word that is wider than the line
            layout.endLayout()
            return None
        x += 0 if align == "left" else w - wide if align == "right" else (w - wide) / 2
        line.setPosition(QPointF(x, y + (h - line.height()) / 2))
        inner = 0 if not rtl else line.naturalTextRect().x() - line.x()
        if inner:
            line.setPosition(QPointF(x - inner, line.y()))
        boxes.append((x, line.y(), x + wide, line.y() + line.height()))
    else:
        if layout.createLine().isValid():
            layout.endLayout()
            return None
    layout.endLayout()
    return layout, len(boxes), boxes


def slots_in(block, pitch: float, natural: float, left: float = 0, right: float = 0, low: float = 0, up: float = 0, lines: int = 1) -> list:
    """Where lines can lie in the place of the old ones, so far apart. left, right, low, up: how much more room there is on that side. lines: so many instead of a single one, with their middle where it was."""
    rows = block.lines
    a, b, c, d = block.box
    a, c = a - left, c + right
    if lines > 1:
        high = lines * natural
        top = min(max((b + d - high) / 2, b - up), d + low - high)
        return [(a, top + i * natural, c - a, natural) for i in range(lines)] if top > b - up - 1 else []
    end = d + low + .22 * natural
    first, last, many = rows[0], rows[-1], len(rows) > 1
    top, out = b + (max(0.0, d - b - natural) / 2 if not many else max(0.0, first[3] - natural) / 2), []
    while not out or top + natural * .95 <= end:
        x0, x1 = a, c
        if many and top < first[1] + .6 * first[3] and first[0] - block.box[0] > 3:  # the first line goes in, or your selection begins there
            x0 = first[0]
        if many and block.partly and top + natural > last[1] + .4 * last[3]:  # and there it ends: the words after it are not to be covered
            x1 = last[0] + last[2]
        if x1 - x0 > natural:
            out.append((x0, top, x1 - x0, natural))
        top += pitch
        if len(out) > 400:
            break
    return out


def lay(text: str, font: QFont, block, size: float, align: str, **room) -> tuple | None:
    """The best way to put it there: with the space between its lines that the page has, or closer when it needs that."""
    natural, rows = max(QFontMetricsF(font).height(), font.pixelSize() * 1.22), block.lines
    old = (rows[-1][1] - rows[0][1]) / (len(rows) - 1) * max(size, .9) if len(rows) > 1 else natural
    for pitch in ((old, (old + natural) / 2, natural) if old > natural * 1.04 else (natural,)):
        if got := flow(text, font, slots_in(block, pitch, natural, **room), align):
            return got
    return None


def grow(block, look: Look, picture: Picture, taken: list, view: tuple, k: float) -> tuple:
    """How much empty paper there is to the left, to the right, under and over it, up to the next thing. taken: what lies there already, as boxes."""
    a, b, c, d = block.box
    seen = [block.lines[i] for i in block.seen]
    if not seen or not look.even:
        return 0, 0, 0, 0
    top, low, room, one, wide = min(r[1] for r in seen), max(r[1] + r[3] for r in seen), ROOM * k, len(block.lines) == 1, c - a

    def far(box: tuple, side: int, most: float) -> float:
        """box: the strip in which it would grow, as long as it may become; side: 0 to the left, 1 to the right, 2 down, 3 up."""
        if most < 2 or box[2] - box[0] < 2 or box[3] - box[1] < 2:
            return 0.0
        dots = picture.part(*box)
        if not dots.size:
            return 0.0
        busy = (np.abs(dots.astype(np.int16) - look.paper) > 10).any(2)
        if look.mark:  # the end of a line that you selected too is no thing that stands there
            busy &= (np.abs(dots.astype(np.int16) - look.mark) > 14).any(2)
        busy = busy.any(0 if side < 2 else 1)
        if side in (0, 3):
            busy = busy[::-1]
        clear = float(busy.argmax() if busy.any() else len(busy))
        words = min((max(0.0, (box[2] - t[2], t[0] - box[0], t[1] - box[1], box[3] - t[3])[side]) for t in taken if cross(box, t)), default=1e9)
        if side < 2:  # the edge of a button can come nearer than other words
            return max(0.0, min(most, clear - room * .6, words - room))
        if one:  # and the edge of a cell too
            return max(0.0, min(most, clear - room * .3, words - room * .5))
        return max(0.0, min(most, min(clear, words) - .35 * block.lines[0][3]))
    most = max(wide * .8, 150 * k if look.align == "right" else 0)
    left = far((max(view[0], a - most - room), top, a - 2, low), 0, most) if look.align != "left" else 0.0
    most = max(wide * 1.4, 260 * k)
    right = far((c + 2, top, min(view[2], c + most + room), low), 1, most) if one and look.align != "right" else 0.0
    line = block.lines[0][3]
    down = far((a, d + 1, c, min(view[3], d + 1.6 * line + room)), 2, 1.6 * line) if low >= d - 2 else 0.0
    up = far((a, max(view[1], b - .8 * line - room), c, b - 1), 3, .8 * line) if one else 0.0
    return left, right, down, up


def make(block, text: str, picture: Picture, taken: list, view: tuple, k: float, before: Patch | None = None) -> Patch | None:
    """The translation of a paragraph, painted for its place. taken: the boxes of all other words and translations. None: there is no room for it anywhere near.
    before: how it was painted last time; when that size still fits, it keeps it."""
    look = look_of(block, picture, k)
    if not look:
        return None
    if len(block.lines) == 1 and block.how.get("align") == "":  # nobody knows to which side it stands: a price at the right end of its cell has its room on the left
        right, left = (grow(block, replace(look, align=side), picture, taken, view, k)[i] for side, i in (("left", 1), ("right", 0)))
        look.align = "right" if right < look.size and left > 1.6 * look.size else "left"
    left, right, low, up = grow(block, look, picture, taken, view, k)
    if look.align == "middle":
        left = right = min(left, right)
    one, rooms = len(block.lines) == 1, [{}]
    if block.partly:  # there are other words right behind it
        rooms += [{"right": right}] if one and right else []
        rooms += [{"low": low}] if low > look.size * .9 and one else []
    elif one:
        rooms += [{"left": left, "right": right}] if left or right else []
        rooms += [{"left": left, "right": right, "low": low, "up": up, "lines": n} for n in (2, 3) if low + up > look.size * .4]
    elif low > look.size * .9:
        rooms += [{"low": low}]
    sizes = [s for s in (*SIZES, *((.72, LAST) if one else ())) if s == 1 or look.size * s >= min(SMALL * k, look.size)]
    if before and before.size in sizes and not before.beside:
        sizes = [before.size, *(s for s in sizes if s < before.size)]
    for s in sizes:
        font = face_of(text, look, look.size * s)
        for i, room in enumerate(rooms):
            if room.get("lines", 1) > 1 and s > .87:  # a menu stays in one line if it can
                continue
            if i and not one and s > .9:  # a paragraph becomes a little smaller before it takes the space under it
                continue
            if got := lay(text, font, block, s, look.align, **room):
                return paint(block, text, look, got, s, k, rims(block, look, picture))
    return beside(block, text, look, picture, taken, view, k)


def rims(block, look: Look, picture: Picture) -> list:
    """What sticks out over and under each line, in dots: the edge of a grey box behind some of its words, or the colour of your selection. Not a border as wide as the line: that one stays."""
    out = []
    for i, (x, y, w, h) in enumerate(block.lines):
        found, deep = [], int(.18 * h) + 2
        for up in (True, False):
            dots = picture.part(x, y - deep, x + w, y) if up else picture.part(x, y + h, x + w, y + h + deep)
            busy = (np.abs(dots.astype(np.int16) - look.paper) > 5).any(2).mean(1) if look.even and i in block.seen and dots.size else np.zeros(0)
            busy = busy[::-1] if up else busy
            n = next((j for j, much in enumerate(busy) if much == 0), 0)
            n = n if n and busy[:n].max() < .85 else 0
            if look.mark and len(busy):
                same = (np.abs(dots.astype(np.int16) - look.mark) < 14).all(2).mean(1) > .9
                same = same[::-1] if up else same
                n = max(n, int(same.argmin()) if not same.all() else len(same))
            found.append(n)
        out.append(found)
    return out


def paint(block, text: str, look: Look, got: tuple, size: float, k: float, rim: list) -> Patch:
    layout, _, boxes = got
    more = max(1.0, 1.5 * k)
    covers = [(x - more, y - max(up, 1 if look.even else 0), x + w + more + (.35 * h if look.mark and not block.partly else 0), y + h + max(low, 1)) for (x, y, w, h), (up, low) in zip(block.lines, rim)]  # .35: the end of the line, that you selected too
    a, b = math.floor(min(r[0] for r in (*covers, *boxes))), math.floor(min(r[1] for r in (*covers, *boxes)))
    c, d = math.ceil(max(r[2] for r in (*covers, *boxes))), math.ceil(max(r[3] for r in (*covers, *boxes)))
    picture = QImage(max(1, c - a), max(1, d - b), QImage.Format.Format_ARGB32_Premultiplied)
    picture.fill(0)
    p = QPainter(picture)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.translate(-a, -b)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(*look.paper))
    if look.even:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for x0, y0, x1, y1 in covers:
            p.drawRect(QRectF(math.floor(x0), math.floor(y0), math.ceil(x1) - math.floor(x0), math.ceil(y1) - math.floor(y0)))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    else:  # words on a picture: one quiet piece of paper under all of them
        p.drawRoundedRect(QRectF(a, b, c - a, d - b), 4 * k, 4 * k)
    p.setPen(QColor(*look.ink))
    layout.draw(p, QPointF(0, 0))
    p.end()
    return done(block, picture, a, b, text, size, look, boxes)


def done(block, picture: QImage, a: float, b: float, text: str, size: float, look: Look, boxes: list, beside: bool = False) -> Patch:
    raw = bytes(picture.constBits().asarray(picture.sizeInBytes())), picture.width(), picture.height(), picture.bytesPerLine()
    return Patch(block.key, block.form, picture, a, b, list(block.lines), text, size, beside, look, raw, time.monotonic(), boxes)


def beside(block, text: str, look: Look, picture: Picture, taken: list, view: tuple, k: float) -> Patch | None:
    """No room in its own place: on a small sheet next to it, where the page is empty. Words of one or two letters are left as they are."""
    a, b, c, d = block.box
    size = max(look.size * .86, SMALL * k)
    font = face_of(text, Look(look.paper, look.ink, size, False, look.face), size)
    metrics = QFontMetricsF(font)
    pad, best = 7 * k, None
    for wide in (180 * k, 260 * k, 380 * k, 120 * k):
        natural = max(metrics.height(), size * 1.22)
        got = flow(text, font, [(pad, pad + i * natural, wide - 2 * pad, natural) for i in range(14)], "left")
        if not got:
            continue
        w, h = max(r[2] for r in got[2]) + pad, got[1] * natural + 2 * pad
        for x, y in ((c + 10 * k, b), (a - w - 10 * k, b), (a, d + 5 * k), (a, b - h - 5 * k), (c - w, d + 5 * k)):
            box = x, y, x + w, y + h
            if x < view[0] + 2 or y < view[1] + 2 or box[2] > view[2] - 2 or box[3] > view[3] - 2 or any(cross(box, t, 3) for t in taken) or not picture.free(x - 2, y - 2, box[2] + 2, box[3] + 2, picture.common(picture.part(*box))[0]):
                continue
            far = abs(x + w / 2 - (a + c) / 2) + abs(y + h / 2 - (b + d) / 2)
            if not best or far < best[0]:
                best = far, x, y, w, h, got
    if not best:
        return None
    _, x, y, w, h, (layout, _, boxes) = best
    sheet = QImage(math.ceil(w), math.ceil(h), QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(0)
    p = QPainter(sheet)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.setPen(QPen(QColor(226, 178, 84), max(1.0, 1.2 * k)))
    p.setBrush(QColor(*look.paper))
    p.drawRoundedRect(QRectF(k, k, sheet.width() - 2 * k, sheet.height() - 2 * k), 5 * k, 5 * k)
    p.setPen(QColor(*look.ink))
    layout.draw(p, QPointF(0, 0))
    p.end()
    return done(block, sheet, round(x), round(y), text, size / look.size, look, [(r[0] + x, r[1] + y, r[2] + x, r[3] + y) for r in boxes], True)


class Patches:
    """All translations of one page: at rest on a sheet over it that clicks go through, while it moves on the graphics card, together with the page's own picture."""

    def __init__(self, air) -> None:
        self.air, self.keys = air, type(air)(self.press)  # keys: not to be seen; there the translation of what you selected can be clicked
        self.all: dict = {}
        self.fade: dict = {}  # key: (how strong it was, how strong it becomes, since when)
        self.view = self.shot = self.last = self.drawn = self.spots = self.pressed = None
        self.clicks, self.lies, self.leaving = False, False, False
        self.tapped = lambda: None

    # --- how strong each of them is now. Only the clock tells, so that two threads see the same --------------------
    def strength(self, key, now: float | None = None) -> float:
        a, b, at = self.fade.get(key, (0.0, 0.0, 0.0))
        q = min(1.0, max(0.0, ((time.monotonic() if now is None else now) - at) / COMES_S))
        q = q * q * (3 - 2 * q)
        return a + (b - a) * q

    def turn(self, key, to: float) -> None:
        was = self.fade.get(key, (0.0, 0.0, 0.0))
        if was[1] != to:
            self.fade = {**self.fade, key: (self.strength(key), to, time.monotonic())}

    @staticmethod
    def places(all_: dict, spots: dict) -> dict:
        """Where each lies now, in real dots, from the lines the eyes keep in sight. Nothing when something lies over one of them."""
        out: dict = {}
        for (key, form, i), rows in spots.items():
            one = all_.get(key)
            if not one or one.form != form or i >= len(one.lines) or out.get(key, 0) is None:
                continue
            out[key] = (rows[0][0] - one.lines[i][0], rows[0][1] - one.lines[i][1]) if rows else None
        return {key: at for key, at in out.items() if at}

    @staticmethod
    def hidden_by(all_: dict, spots: dict) -> set:
        """Something has come over these: a menu of the page, for example."""
        return {key for (key, form, i), rows in spots.items() if not rows and key in all_ and all_[key].form == form}

    # --- drawn by himself --------------------------------------------------------------------------------------
    def pin(self, all_: dict, spots: dict, view: tuple, k: float, on: bool, shot=None, moving: bool = False) -> None:
        """all_: the patches; spots: Now.spots; view: the page in real dots."""
        self.all, self.k, self.shot, self.leaving = all_, k, shot, False
        self.view = view
        self.at = self.places(all_, spots)
        gone = self.hidden_by(all_, spots)
        for key in all_:
            self.turn(key, float(on and not moving and key in self.at and key not in gone))
        for key in [key for key in self.fade if key not in all_]:
            self.fade = {q: v for q, v in self.fade.items() if q != key}

    at: dict = {}
    k = 1.0

    def for_card(self, bars=lambda: (0, 0, 0, 0), fixed=lambda: ()):
        """For the graphics card, in a thread of its own: gives look(view, rows). bars: how much of the page at its edges stays where it is."""
        all_, k = self.all, self.k

        def look(view, rows):
            now, places, gone = time.monotonic(), self.places(all_, rows), self.hidden_by(all_, rows)
            stay, (l, t, r, b), out = fixed(), bars(), []
            inner = view[0] + l, view[1] + t, view[0] + view[2] - r, view[1] + view[3] - b
            for key, (dx, dy) in places.items():
                one = all_[key]
                strong = self.strength(key, now) if key not in gone else 0.0
                x, y = one.left + dx, one.top + dy
                if strong > 0 and y < view[1] + view[3] and y + one.picture.height() > view[1]:
                    out.append((("patch", key), one.raw, round(x), round(y), strong, None if key in stay else inner))
            return [], [], k, out
        return look

    def boxes(self) -> dict:
        """Of each that can be seen its place in screen units."""
        k, out = self.k, {}
        for key, (dx, dy) in self.at.items():
            one = self.all[key]
            if self.strength(key) > 0:
                a, b, c, d = one.box
                out[key] = (a + dx) / k, (b + dy) / k, (c + dx) / k, (d + dy) / k
        return out

    bars, fixed = (0, 0, 0, 0), frozenset()

    def step(self, dt: float) -> None:
        if self.view is None:
            return
        k, now = self.k, self.boxes()
        if not now and not any(v[1] for v in self.fade.values()):
            if self.leaving or not self.all:
                return self.gone()
        state = {key: (round(self.strength(key), 2), box, id(self.all[key].picture)) for key, box in now.items()}, id(self.shot[0]) if self.shot else 0, self.view
        if state != self.last:
            was, self.last = self.last, state
            v = [n / k for n in (self.view[0], self.view[1], self.view[0] + self.view[2], self.view[1] + self.view[3])]
            parts = None
            if was and not self.shot and not was[1] and was[2] == state[2]:
                parts = [one[1] for a, b in ((was[0], state[0]), (state[0], was[0])) for key, one in a.items() if b.get(key) != one]
            if now or self.lies:
                self.air.spread(*v, self.draw, parts)
                if not self.lies:
                    self.lies = True
                    self.air.behind()
        old = {key: tuple((n + m) / k for n, m in zip(self.all[key].old, (dx, dy, dx, dy))) for key, (dx, dy) in self.at.items()} if self.clicks and not self.shot else {}
        if old != self.spots:
            self.spots = old
            if old:
                self.keys.spread(min(r[0] for r in old.values()), min(r[1] for r in old.values()), max(r[2] for r in old.values()), max(r[3] for r in old.values()), self.draw_keys)
                self.keys.behind()
            else:
                self.keys.fold()

    def draw(self, p) -> None:
        k, v = self.k, self.view
        page = QRectF(v[0] / k, v[1] / k, v[2] / k, v[3] / k)
        p.save()
        p.setClipRect(page, Qt.ClipOperation.IntersectClip)
        if self.shot:  # no graphics card: the page's picture, dot for dot
            shot, left, top = self.shot
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawImage(page, shot, QRectF(v[0] - left, v[1] - top, v[2], v[3]))
        l, t, r, b = self.bars
        for loose in (True, False):
            if loose:
                p.save()
                p.setClipRect(QRectF((v[0] + l) / k, (v[1] + t) / k, (v[2] - l - r) / k, (v[3] - t - b) / k), Qt.ClipOperation.IntersectClip)
            for key, (dx, dy) in self.at.items():
                strong = self.strength(key)
                if strong > 0 and (key not in self.fixed) == loose:
                    one = self.all[key]
                    p.setOpacity(strong)
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                    p.drawImage(QRectF(round(one.left + dx) / k, round(one.top + dy) / k, one.picture.width() / k, one.picture.height() / k), one.picture, QRectF(one.picture.rect()))
            if loose:
                p.restore()
        p.restore()
        p.setOpacity(1)

    def draw_keys(self, p) -> None:
        for a, b, c, d in (self.spots or {}).values():
            p.fillRect(QRectF(a, b, c - a, d - b), QColor(0, 0, 0, 1))

    def press(self, what: str, x: float, y: float) -> None:
        hit = any(a <= x <= c and b <= y <= d for a, b, c, d in (self.spots or {}).values())
        if what == "press":
            self.pressed = hit
        elif what == "release" and hit and self.pressed:
            self.pressed = False
            self.tapped()

    @property
    def on(self) -> bool:
        return any(self.strength(key) > 0 or v[1] > 0 for key, v in self.fade.items())

    def leave(self) -> None:
        """All of it goes, quietly."""
        for key in self.fade:
            self.turn(key, 0.0)
        self.clicks, self.leaving = False, True

    def gone(self) -> None:
        self.view = self.shot = self.last = self.spots = None
        self.all, self.fade, self.at, self.lies = {}, {}, {}, False
        self.keys.fold()
        self.air.fold()
