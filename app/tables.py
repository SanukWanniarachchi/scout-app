"""Tables: finding one in a window, a PDF or a picture, and making a real spreadsheet of it.

Three ways, the surest first. The program tells its table itself, cell by cell, also the rows you don't see. Or it only tells where its words stand:
then what stands under each other is a column. Or there is only a picture: Windows reads the words on this PC, and where they stand does the rest.

Nothing is made up. A cell he isn't sure of is marked, with why and with what else it could be; a cell he can't read stays empty.
Reads only. The spreadsheet is written by hand here (it is a zip with a few small files in it), and nothing in it can run: what looks like a formula is kept as words."""

from __future__ import annotations

import difflib
import html
import io
import re
import zipfile
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

GRID, GRID_ITEM, KIND, NAME, ROLE = 30030, 30029, 30003, 30005, 30101
ROWS, COLUMNS, ROW, COLUMN, DOWN, ACROSS = 30062, 30063, 30064, 30065, 30066, 30067
MOST_ROWS, MOST_COLUMNS = 20_000, 200
OF_ALL = re.compile(r"(?i)\b(\d[\d.,]*)\s*(?:-|–|—|to|t/m|through)\s*(\d[\d.,]*)\s+(?:of|out of|van|sur|von)\s+(?:about |over )?(\d[\d.,]*)\b")
TOTAL = re.compile(r"(?i)^(?:grand |sub)?-?totals?\b|^(?:sum|totaal|summe|somme)\b")


@dataclass
class Grid:
    """A table. marks: (row, column) of what he isn't sure of: (why, what else it could be). Row -1 is the heading."""
    title: str = ""
    head: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    marks: dict = field(default_factory=dict)
    how: str = "cells"      # cells: the program told them; words: by where they stand; picture: read off a picture; text: Claude laid out a text
    total: int = 0          # how many rows the program says there are, when it told fewer
    more: str = ""          # what is not in it, in a sentence
    box: tuple = (0, 0, 0, 0)
    down: list = field(default_factory=list)    # where each row stands: (top, bottom)
    across: list = field(default_factory=list)  # where each column stands: (left, right)
    source: str = ""        # the name of the page, file or window
    place: str = ""         # its address, without what only belongs to you
    figures: dict = field(default_factory=dict, repr=False, compare=False)  # which columns hold figures, as far as he looked

    @property
    def wide(self) -> int:
        return max([len(self.head), *map(len, self.rows)], default=0)

    def right(self, c: int) -> bool:
        """Figures: they stand at the right side of their column."""
        if c in self.figures and len(self.rows) > 500:  # in a long table one cell more or less makes no difference, and all of them take 10 ms a column
            return self.figures[c]
        some = [r[c] for r in self.rows if r[c]]
        self.figures[c] = bool(some) and sum(map(figure, some)) >= .6 * len(some)
        return self.figures[c]

    def tidy(self) -> Grid:
        """Every row as wide as the others; rows and columns with nothing in them are left out."""
        n = self.wide
        self.figures = {}
        self.head = [*self.head, *[""] * (n - len(self.head))] if any(self.head) else []
        self.rows = [[*r, *[""] * (n - len(r))] for r in self.rows]
        keep = [r for r in range(len(self.rows)) if any(self.rows[r]) or any(k[0] == r for k in self.marks)]
        cols = [c for c in range(n) if any(r[c] for r in self.rows) or any(k[1] == c and k[0] >= 0 for k in self.marks)]
        new_r, new_c = {r: i for i, r in enumerate(keep)} | {-1: -1}, {c: i for i, c in enumerate(cols)}
        self.marks = {(new_r[r], new_c[c]): v for (r, c), v in self.marks.items() if r in new_r and c in new_c}
        self.head = [self.head[c] for c in cols] if self.head else []
        self.down = [self.down[r] for r in keep] if len(self.down) == len(self.rows) else []
        self.across = [self.across[c] for c in cols] if len(self.across) == n else []
        self.rows = [[self.rows[r][c] for c in cols] for r in keep]
        return self

    def only(self, cols: list) -> Grid:
        """Those columns, in that order."""
        self.figures = {}
        self.marks = {(r, cols.index(c)): v for (r, c), v in self.marks.items() if c in cols}
        self.head = [self.head[c] for c in cols] if self.head else []
        self.rows = [[r[c] for c in cols] for r in self.rows]
        self.across = [self.across[c] for c in cols] if self.across else []
        return self


def bare(text) -> str:
    return " ".join(str(text or "").replace("\ufffc", " ").replace("\u00ad", "").replace("\u200b", "").split())


# --- the program tells its table ------------------------------------------------------------------------------------------
def placed(cells: list) -> tuple[dict, int, int]:
    """cells: (row, column, down, across, words, ...) as they were told. Where each really stands: a browser doesn't count what a cell of the row above still takes. Gives ({(row, column): cell}, rows, columns)."""
    first = min((c[0] for c in cells), default=0)  # headings that were found beside it stand at -1
    cells = [(c[0] - first, *c[1:]) for c in cells] if first < 0 else cells
    taken, out, rows, cols = set(), {}, 0, 0
    for one in sorted(cells, key=lambda c: (c[0], c[1])):
        r, _, down, across = one[:4]
        down, across, c = max(1, min(down, 500)), max(1, min(across, MOST_COLUMNS)), 0
        while (r, c) in taken:
            c += 1
        for i in range(down):
            for j in range(across):
                taken.add((r + i, c + j))
        out[r, c] = one
        rows, cols = max(rows, r + 1), max(cols, c + across)
    return out, rows, cols


def from_cells(cells: list, rows_told: int = 0, title: str = "", heads: set | None = None) -> Grid:
    """cells: (row, column, down, across, words, is it a heading)."""
    where, rows, cols = placed(cells)
    body = [[""] * cols for _ in range(rows)]
    titled = [0] * rows
    for (r, c), one in where.items():
        words, is_head = bare(one[4]), one[5]
        titled[r] += bool(is_head)
        for i in range(max(1, min(one[2], rows - r))):
            for j in range(max(1, min(one[3], cols - c))):
                body[r + i][c + j] = words if is_head or i == 0 and j == 0 else ""
    many = [sum(1 for (r, _) in where if r == n) for n in range(rows)]
    top = 0
    while top < min(rows - 1, 4) and many[top] and titled[top] >= max(1, many[top] * .6):
        top += 1
    grid = Grid(title, how="cells", total=rows_told)
    if top:
        grid.head, grid.rows = [joined([body[r][c] for r in range(top)]) for c in range(cols)], body[top:]
    else:
        grid.head, grid.rows = parted(body)
    return grid.tidy()


def joined(names: list) -> str:
    """Headings of more than one line: "Stock" over "Count" is "Stock Count"."""
    out = []
    for n in names:
        if n and n not in out:
            out.append(n)
    return " ".join(out)


def parted(body: list) -> tuple[list, list]:
    """Is the first row a heading? When it holds no figure and what stands under it does, or when each of its names is there and is nowhere else."""
    if len(body) < 2:
        return [], body
    first, rest = body[0], body[1:]
    if any(figure(c) for c in first) or sum(map(bool, first)) < max(2, .5 * len(first)):
        return [], body
    under = any(first[c] and sum(figure(r[c]) for r in rest) >= .5 * max(1, sum(bool(r[c]) for r in rest)) and any(r[c] for r in rest) for c in range(len(first)))
    short = all(len(c) < 40 for c in first)
    return (first, rest) if under or short and len(rest) > 1 and all(first) and len(set(first)) == len(first) and not any(first[c] == r[c] for r in rest for c in range(len(first))) and any(len(r[c]) > 1.6 * len(first[c]) for r in rest for c in range(len(first))) else ([], body)


def in_program(hwnd: int, root=None) -> list[Grid]:
    """The tables that this window tells itself, whole, also what is out of sight."""
    import page
    import windows
    auto, ui = windows.uia()
    root = root or auto.ElementFromHandle(hwnd)
    ask, out = auto.CreateCacheRequest(), []
    for p in (NAME, 30001, KIND, ROW, COLUMN, DOWN, ACROSS, ROLE, 30022):
        ask.AddProperty(p)
    found = root.FindAll(4, auto.CreatePropertyCondition(GRID, True))
    for one in map(found.GetElement, range(min(found.Length, 60))):
        try:
            r = one.CurrentBoundingRectangle
            rows, cols = int(one.GetCurrentPropertyValue(ROWS) or 0), int(one.GetCurrentPropertyValue(COLUMNS) or 0)
            if r.right - r.left < 30 or r.bottom - r.top < 12 or rows < 2 or cols < 2:
                continue
            got = one.FindAllBuildCache(4, auto.CreatePropertyCondition(GRID_ITEM, True), ask)
            cells = []
            for c in map(got.GetElement, range(min(got.Length, MOST_ROWS * 10))):
                numbers = [c.GetCachedPropertyValue(p) for p in (ROW, COLUMN, DOWN, ACROSS)]
                if all(isinstance(n, int) for n in numbers):
                    cells.append((*numbers, c.CachedName or "", c.CachedControlType == 50035 or c.GetCachedPropertyValue(ROLE) in ("columnheader", "gridcolumnheader")))
            if len(cells) < 4:
                continue
            if not any(c[4].strip() for c in cells):  # they have their words in parts of their own
                continue
            if not any(c[5] for c in cells):  # an older list keeps its headings beside its cells
                cells = [*headings(one, got, auto), *cells]
            grid = from_cells(cells, rows, bare(one.CurrentName)[:120])
            told = len({c[0] for c in cells})
            grid.total = rows - (told - len(grid.rows)) if told + 1 < rows < 100_000 else 0  # an empty sheet has a million
            grid.box = (r.left, r.top, r.right, r.bottom)
            if len(grid.rows) >= 1 and grid.wide >= 2:
                out.append(grid)
        except (page.ui_error(), OSError, ValueError):
            continue
    return out


def headings(one, got, auto) -> list[tuple]:
    """The names over the columns, for a list that doesn't count them as cells: by which column each stands over."""
    found = one.FindAll(4, auto.CreatePropertyCondition(KIND, 50035))
    names = [(r.left, r.right, bare(h.CurrentName)) for h in map(found.GetElement, range(min(found.Length, MOST_COLUMNS))) if (r := h.CurrentBoundingRectangle).right > r.left]
    out = []
    for c in map(got.GetElement, range(min(got.Length, MOST_COLUMNS))):
        if c.GetCachedPropertyValue(ROW) != 0:
            continue
        r = c.CachedBoundingRectangle
        x = (r.left + r.right) / 2
        if name := next((n for a, b, n in names if a <= x <= b), ""):
            out.append((-1, c.GetCachedPropertyValue(COLUMN), 1, 1, name, True))
    return out


# --- by where the words stand ----------------------------------------------------------------------------------------------
def words_told(hwnd: int, root=None) -> list[tuple]:
    """(words, box) of each piece of text that a window tells, also below what you see."""
    import windows
    auto, _ = windows.uia()
    root = root or auto.ElementFromHandle(hwnd)
    ask = auto.CreateCacheRequest()
    ask.AddProperty(NAME), ask.AddProperty(30001)
    found, out = root.FindAllBuildCache(4, auto.CreatePropertyCondition(KIND, 50020), ask), []
    for one in map(found.GetElement, range(min(found.Length, 30_000))):
        r, words = one.CachedBoundingRectangle, bare(one.CachedName)
        if words and r.right > r.left and r.bottom > r.top:
            out.append((words, (r.left, r.top, r.right, r.bottom)))
    return out


def cells_told(hwnd: int, root=None) -> list[tuple]:
    """(words, box) of the cells of a program that has them as things of their own, without telling which row and column. Their words are in their value, or else in their name."""
    import windows
    auto, _ = windows.uia()
    root = root or auto.ElementFromHandle(hwnd)
    ask, some = auto.CreateCacheRequest(), []
    for p in (NAME, 30001, 30045):
        ask.AddProperty(p)
    for kind in (50029, 50034, 50035):
        found = root.FindAllBuildCache(4, auto.CreatePropertyCondition(KIND, kind), ask)
        for one in map(found.GetElement, range(min(found.Length, 30_000))):
            r = one.CachedBoundingRectangle
            if r.right - r.left > 8 and r.bottom - r.top > 6:
                some.append((bare(one.CachedName), bare(one.GetCachedPropertyValue(30045)), (r.left + 3, r.top + 2, r.right - 3, r.bottom - 2)))
    valued = sum(bool(v) for _, v, _ in some) > .4 * len(some)
    return [(w, b) for n, v, b in some if (w := v if valued else n)]


def middle(values: list) -> float:
    return sorted(values)[len(values) // 2] if values else 0.0


def in_lines(words: list, join: float = .75) -> list[list]:
    """Pieces of text in lines from top to bottom, each a list of (words, box) from left to right. What stands as near as the words of one sentence is one piece. join: how near, against how high the letters are."""
    if not words:
        return []
    high = middle([b[3] - b[1] for _, b in words])
    low = sorted((w for w in words if w[1][3] - w[1][1] <= 1.7 * high), key=lambda w: (w[1][1] + w[1][3]) / 2)
    lines: list = []  # (top, bottom, pieces)
    for w in low:
        a, b = w[1][1], w[1][3]
        near = next((l for l in reversed(lines[-3:]) if min(b, l[1]) - max(a, l[0]) > .55 * min(b - a, l[1] - l[0])), None)
        if near:
            near[2].append(w)
            n = len(near[2])
            near[0], near[1] = near[0] + (a - near[0]) / n, near[1] + (b - near[1]) / n
        else:
            lines.append([a, b, [w]])
    for w in words:  # a cell of several lines stands beside one row; what stands beside many is no cell
        a, b = w[1][1], w[1][3]
        if b - a <= 1.7 * high:
            continue
        inside = [l for l in lines if a - 2 <= (l[0] + l[1]) / 2 <= b + 2]
        if len(inside) == 1:
            inside[0][2].append(w)
        elif not inside:
            lines.append([a, b, [w]])
    out = []
    for _, _, some in sorted(lines, key=lambda l: l[0]):
        some.sort(key=lambda w: w[1][0])
        line = [some[0]]
        for words_, box in some[1:]:
            was, at = line[-1]
            if box[0] - at[2] < join * min(high, box[3] - box[1]):
                line[-1] = f"{was} {words_}", (min(at[0], box[0]), min(at[1], box[1]), max(at[2], box[2]), max(at[3], box[3]))
            else:
                line.append((words_, box))
        out.append(line)
    return out


def columns_of(lines: list) -> list[tuple]:
    """Where the columns are: (left, right) of each. A place that next to no line covers lies between two of them."""
    many = [l for l in lines if len(l) > 1]
    edges = sorted({v for l in many for _, b in l for v in (b[0], b[2])})
    out, open_ = [], None
    for a, b in zip(edges, edges[1:]):
        x = (a + b) / 2
        full = sum(any(p[1][0] < x < p[1][2] for p in l) for l in many)
        if full > .08 * len(many):
            open_ = (open_[0], b) if open_ else (a, b)
        elif open_:
            out.append(open_)
            open_ = None
    return [*out, open_] if open_ else out


def runs(lines: list) -> list[list]:
    """The parts of a page where line after line falls apart into pieces that stand under each other."""
    out, now = [], []
    steps = [b[0][1][1] - a[0][1][1] for a, b in zip(lines, lines[1:])]
    pitch = middle([s for s, a in zip(steps, lines) if len(a) > 1 and s > 0]) or 1e9

    def fits(line: list) -> bool:
        """Does it stand in the same columns as what is there?"""
        cols = columns_of(now[-12:])
        if len(cols) < 2:
            return True
        across = sum(sum(min(p[1][2], c[1]) - max(p[1][0], c[0]) > 2 for c in cols) > 1 for p in line)
        return across == 0 or len(now) < 3 and across < len(line)
    for line in lines:
        gap = line[0][1][1] - max(p[1][3] for p in now[-1]) if now else 0
        if now and (gap > max(2.2 * pitch, 60) or not fits(line)):
            out.append(now)
            now = []
        if len(line) > 1 or now:
            now.append(line)
    out.append(now)
    done = []
    for one in out:
        while one and len(one[-1]) < 2:  # what comes after it is a sentence of its own
            one.pop()
        if sum(len(l) > 1 for l in one) >= 2:
            done.append(one)
    return done


def by_place(words: list, join: float = .75, how: str = "words") -> list[Grid]:
    """The tables among these words, by how they stand."""
    out = []
    for some in runs(in_lines(words, join)):
        cols = columns_of(some)
        if len(cols) < 2 or len(cols) > MOST_COLUMNS:
            continue
        tops = [min(p[1][1] for p in l) for l in some]
        ends = [max(p[1][3] for p in l) for l in some]
        gaps = [max(0.0, b - a) for a, b in zip(ends, tops[1:])]
        full_gaps = [g for g, l in zip(gaps, some[1:]) if len(l) >= max(2, .6 * len(cols))]
        usual, body, spans = middle(full_gaps), [], []
        marks: dict = {}
        down: list = []
        for n, line in enumerate(some):
            cells, wide = [""] * len(cols), []
            for text, b in line:
                hit = [i for i, (x0, x1) in enumerate(cols) if min(b[2], x1) - max(b[0], x0) > 2] or [min(range(len(cols)), key=lambda i: abs(cols[i][0] - b[0]))]
                cells[hit[0]] = f"{cells[hit[0]]} {text}".strip()
                if len(hit) > 1:
                    wide.append((hit, text))
            part = [i for i, c in enumerate(cells) if c]
            goes_on = n and body and len(part) < .6 * len(cols) and gaps[n - 1] < .5 * usual  # the next line of a cell above it
            if goes_on:
                for i in part:
                    body[-1][i] = f"{body[-1][i]} {cells[i]}".strip()
                down[-1] = down[-1][0], ends[n]
                continue
            body.append(cells)
            down.append((tops[n], ends[n]))
            spans.append(wide)
        for hit, text in spans[0] if spans else ():  # a heading over several columns
            for i in hit:
                body[0][i] = body[0][i] or text
        if spans and spans[0] and len(body) > 2 and not any(map(figure, body[1])):
            body = [[joined([a, b]) for a, b in zip(body[0], body[1])], *body[2:]]
        head, rows = parted(body)
        grid = Grid("", head, rows, marks, how, box=(cols[0][0], min(tops), cols[-1][1], max(ends)), down=down[len(down) - len(rows):], across=cols).tidy()
        if len(grid.rows) >= 2 and grid.wide >= 2 or grid.head and grid.rows and grid.wide >= 2:
            out.append(grid)
    return out


def worth(grid: Grid) -> float:
    """How much it looks like a table, and not like columns of a newspaper or a menu beside a text. Under .45: he doesn't trust it."""
    cells = [c for r in grid.rows for c in r]
    if not cells or grid.wide < 2:
        return 0.0
    full = sum(map(bool, cells)) / len(cells)
    long = sum(len(c) > 70 for c in cells) / len(cells)
    numbers = sum(sum(figure(r[c]) for r in grid.rows) >= .6 * max(1, sum(bool(r[c]) for r in grid.rows)) for c in range(grid.wide)) / grid.wide
    rows = min(1.0, len(grid.rows) / 4)
    return full * .5 + numbers * .35 + bool(grid.head) * .15 + rows * .15 - long * 1.2 - (.2 if grid.wide > 12 and full < .5 else 0)


# --- off a picture -----------------------------------------------------------------------------------------------------------
def in_picture(image) -> tuple[list[Grid], str]:
    """The tables in a picture, read by Windows on this PC, and all its words with a tab between what stands apart. It is read twice, in two sizes: where the two don't agree he isn't sure."""
    import page
    words = page.places_in(image)
    k = 2 if max(image.size) < 2600 else .7
    again = [(t, tuple(v / k for v in b)) for t, b in page.places_in(image.convert("RGB").resize((round(image.width * k), round(image.height * k)), 3))]
    if len(again) > len(words) or words and k == 2 and middle([b[3] - b[1] for _, b in words]) < 14:  # it reads small letters far better when they are larger
        words, again = again, words
    out = by_place(words, .8, "picture")
    for grid in out:
        unread(grid, image)
        compare(grid, again)
        doubts(grid)
    return out, "\n".join("\t".join(t for t, _ in l) for l in in_lines(words, .8))


def compare(grid: Grid, again: list) -> None:
    """Held against a second reading."""
    if len(grid.down) != len(grid.rows) or len(grid.across) != grid.wide:
        return
    cells: dict = {}
    for text, b in sorted(again, key=lambda w: w[1][0]):
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        r = next((i for i, (a, z) in enumerate(grid.down) if a - 1 <= y <= z + 1), None)
        c = next((i for i, (a, z) in enumerate(grid.across) if a - 2 <= x <= z + 2), None)
        if r is not None and c is not None:
            cells[r, c] = f"{cells.get((r, c), '')} {text}".strip()
    for r, row in enumerate(grid.rows):
        for c, text in enumerate(row):
            other = cells.get((r, c), "")
            if other and near(other) != near(text):
                grid.marks[r, c] = "I read it twice, and not the same both times.", other if text else ""
                row[c] = text or other


def unread(grid: Grid, image) -> None:
    """Cells where something stands that was not read."""
    import numpy as np
    if len(grid.down) != len(grid.rows) or len(grid.across) != grid.wide:
        return
    dots = np.asarray(image.convert("L")).astype(np.int16)
    for r, (a, b) in enumerate(grid.down):
        for c, (x0, x1) in enumerate(grid.across):
            if grid.rows[r][c]:
                continue
            part = dots[int(a):int(b) + 1, int(x0):int(x1) + 1]
            if part.size and (np.abs(part - np.median(part)) > 60).mean() > .004:
                grid.marks[r, c] = "Something stands here that I can't read.", ""


# --- a PDF from the file itself ----------------------------------------------------------------------------------------------
def pdf_words(path, only=None, most: int = 60, going=lambda: True) -> tuple[dict, int]:
    """({page number: its words with their places}, how many pages there are). only: which pages."""
    import pypdfium2
    out: dict = {}
    book = pypdfium2.PdfDocument(str(path))
    try:
        total = len(book)
        for n in only if only is not None else range(min(total, most)):
            if not going() or not 0 <= n < total:
                break
            one = book[n]
            high, text = one.get_height(), one.get_textpage()
            words, now, box = [], "", None
            whole = text.get_text_range() if text.count_chars() else ""
            for i in range(text.count_chars()):
                c = whole[i] if len(whole) == text.count_chars() else text.get_text_range(i, 1)
                l, b, r, t = text.get_charbox(i, loose=True) if c.strip() else (0, 0, 0, 0)
                here = (l, high - t, r, high - b)
                gap = box and c.strip() and (here[0] - box[2] > .28 * (box[3] - box[1]) or here[0] < box[0] - 1 or min(here[3], box[3]) - max(here[1], box[1]) < .3 * (box[3] - box[1]))
                if (not c.strip() or gap) and now:
                    words.append((now, box))
                    now, box = "", None
                if c.strip() and r > l:
                    now, box = now + c, here if box is None else (min(box[0], here[0]), min(box[1], here[1]), max(box[2], here[2]), max(box[3], here[3]))
            if now:
                words.append((now, box))
            out[n] = words
        return out, total
    finally:
        book.close()


def in_pdf(path, near: str = "", going=lambda: True) -> tuple[list[Grid], int]:
    """The tables of a PDF, each with what goes on on the next page. near: words of the page you see. Gives them with the page they begin on in `total`, and how many pages there are."""
    pages, total = pdf_words(path, going=going)
    out: list[Grid] = []
    first = None
    if near:
        want = set(re.findall(r"\w{3,}", near.casefold()))
        good = {n: len(want & {w for t, _ in some for w in re.findall(r"\w{3,}", t.casefold())}) for n, some in pages.items()}
        first = max(good, key=good.get, default=None)
    last, last_page = None, -9
    for n, some in pages.items():
        for i, grid in enumerate(by_place(some, .45)):
            grid.total = n
            if i == 0 and last is not None and n == last_page + 1 and grid.wide == last.wide and abs(grid.box[0] - last.box[0]) < 12 and abs(grid.box[2] - last.box[2]) < 40 and (not grid.head or same_row(grid.head, last.head) or not last.head):
                if grid.head and not same_row(grid.head, last.head):
                    last.rows.append(grid.head)
                last.rows += grid.rows  # the same table, on the next page
                last.box, last_page = grid.box, n
                continue
            out.append(grid)
            last, last_page = grid, n
    if first is not None:  # what you look at comes first
        out.sort(key=lambda g: (abs(g.total - first), -worth(g)))
    return out, total


# --- reading a value --------------------------------------------------------------------------------------------------------
MONEY = r"(?:[€$£¥₹₩₽]|(?:Rs|LKR|EUR|USD|GBP|INR|AUD|CAD|CHF|JPY|kr|zł)\b\.?)"
FIGURE = re.compile(rf"(?P<a>[-−–+(]?)\s*(?P<money>{MONEY})?\s*(?P<b>[-−–]?)\s*(?P<n>\d[\d.,'’\u00a0\u202f ]*\d|\d)\s*(?P<unit>%|{MONEY})?\s*(?P<c>\)?)", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def figure(text: str) -> bool:
    """Is it a number, an amount or a percentage?"""
    return bool(FIGURE.fullmatch(text.strip())) if text else False


def comma_for_tenths(cells) -> bool | None:
    """Does this table write 1.250,50 (True) or 1,250.50 (False)? None: nothing in it tells."""
    for c in cells:
        m = FIGURE.fullmatch(c.strip()) if c else None
        n = m["n"] if m else ""
        if "," in n and "." in n:
            return n.rfind(",") > n.rfind(".")
        if re.search(r",\d{1,2}$", n) or re.search(r"\.\d{3}\.\d{3}$", n):
            return True
        if re.search(r"\.(?:\d{1,2}|\d{4,})$", n) or re.search(r",\d{3},\d{3}$", n):
            return False
    return None


def value(text: str, comma: bool | None) -> tuple:
    """(the number, how Excel shows it, whether it can be read two ways), or (None, "", False) when it stays words."""
    m = FIGURE.fullmatch(text.strip())
    if not m or m["a"] == "(" and not m["c"] or m["c"] and m["a"] != "(":
        return None, "", False
    raw = re.sub(r"[\u00a0\u202f '’]", "", m["n"])
    if len(re.sub(r"\D", "", raw)) > 15 or re.match(r"0\d", raw) or m["a"] == "+":  # a phone number, an article number
        return None, "", False
    if re.search(r"[ \u00a0\u202f'’]", m["n"]) and not re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f'’]\d{3})+(?:[.,]\d+)?", m["n"]):
        return None, "", False
    unsure = False
    if "," in raw and "." in raw:
        comma = raw.rfind(",") > raw.rfind(".")
    elif raw.count(".") > 1 or re.search(r",(?:\d{1,2}|\d{4,})$", raw):
        comma = True
    elif raw.count(",") > 1:
        comma = False
    elif comma is None and re.fullmatch(r"\d{1,3}\.\d{3}", raw):  # 1.250: one and a quarter, or twelve hundred and fifty?
        unsure, comma = True, False
    elif comma is None and re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw):
        comma = False
    big, small = (".", ",") if comma else (",", ".")
    if raw.count(small) > 1 or big in raw and not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(big)}\d{{3}})+(?:{re.escape(small)}\d+)?", raw):
        return None, "", False
    whole = raw.replace(big, "").replace(small, ".")
    try:
        number = float(whole)
    except ValueError:
        return None, "", False
    tenths = len(whole.partition(".")[2])
    if m["a"] in ("-", "−", "–", "(") or m["b"]:
        number = -number
    shows = ("#,##0" if big in raw or re.search(r"\d[ \u00a0\u202f'’]\d", m["n"]) or number >= 1e4 and m["money"] else "0") + ("." + "0" * tenths if tenths else "")
    if m["unit"] == "%":
        return round(number / 100, tenths + 4), ("0." + "0" * tenths if tenths else "0") + "%", unsure
    money = (m["money"] or m["unit"] or "").strip()
    if money:
        shows = f'"{money}{" " if money[-1].isalpha() or money[-1] == "." else ""}"{shows}' if m["money"] else f'{shows}" {money}"'
    return number, shows, unsure


def day(text: str) -> date | None:
    """A date that can be read in one way only."""
    t = text.strip()
    try:
        if m := re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", t):
            return date(*map(int, m.groups()))
        if m := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?[ -]([A-Za-z]{3,9})\.?,?[ -](\d{4})", t):
            return date(int(m[3]), MONTHS.index(m[2][:3].casefold()) + 1, int(m[1]))
        if m := re.fullmatch(r"([A-Za-z]{3,9})\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})", t):
            return date(int(m[3]), MONTHS.index(m[1][:3].casefold()) + 1, int(m[2]))
        if m := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t):
            a, b, y = map(int, m.groups())
            if a > 12 or b > 12 or a == b:
                return date(y, b, a) if a > 12 or a == b else date(y, a, b)
    except ValueError:
        pass
    return None


# --- held against what really stands there ------------------------------------------------------------------------------------
def near(text: str) -> str:
    """For comparing: without spaces and capitals, and every sign for a dash the same."""
    return re.sub(r"\s+", "", str(text)).casefold().replace("−", "-").replace("–", "-").replace("’", "'")


def same_row(a: list, b: list) -> bool:
    return len(a) == len(b) and [near(x) for x in a] == [near(x) for x in b]


def tight(text) -> str:
    """The same, but where a space keeps two figures apart they stay apart: "€ 12.50, 14 places" has no 12.50,14 in it."""
    return near(re.sub(r"(?<=[\d.,])\s+(?=\d)", "¦", str(text)))


def held(head: list, rows: list, text: str, picture: bool) -> dict:
    """The marks for a table that Claude laid out: each cell has to stand in the text, by the row it belongs to. picture: the text was read off a picture, so it can be wrong itself: then the cell stays, marked, with what Windows read there.
    From a real text a cell that isn't there is emptied: he makes nothing up."""
    lines, starts, whole, marks = [tight(l) for l in text.split("\n")], [], "", {}
    raw = text.split("\n")
    for l in lines:
        starts.append(len(whole))
        whole += l + "\n"

    def places(cell: str) -> list[int]:
        want, out, at = tight(cell), [], 0
        if not want:
            return []
        while (at := whole.find(want, at)) >= 0:
            before, after = whole[at - 1:at], whole[at + len(want):at + len(want) + 1]
            digit = lambda x: x.isdigit()
            if not (digit(want[0]) and digit(before) or digit(want[-1]) and digit(after) or digit(want[0]) and before in ".," and whole[at - 2:at - 1].isdigit() or digit(want[-1]) and after in ".," and whole[at + len(want) + 1:at + len(want) + 2].isdigit()):
                out.append(at)
            at += 1
        return out
    found = [[places(c) for c in r] for r in rows]
    anchors, last = [], 0
    for some in found:  # where each row is: at the cell that is there least often, after the row before it
        best = min((sorted(p for p in ps if p >= last) for ps in some if ps), key=lambda ps: (len(ps) or 99, ps[:1]), default=[])
        anchors.append(best[0] if best else None)
        last = best[0] if best else last
    for r, some in enumerate(found):
        here = anchors[r]
        lo = next((a for a in reversed(anchors[:r]) if a is not None), 0)
        hi = next((a for a in anchors[r + 1:] if a is not None), len(whole))
        line = bisect_right(starts, here) - 1 if here is not None else -1
        for c, ps in enumerate(some):
            cell = rows[r][c]
            if not near(cell) or here is not None and any(lo <= p <= hi for p in ps):
                continue
            if ps and (r and near(rows[r - 1][c]) == near(cell) or picture and not figure(cell)):  # it goes for several rows, or stands over them
                continue
            other = ""
            if not ps and line >= 0 and picture:
                parts = [p for l in raw[max(0, line - 1):line + 2] for p in re.split(r"\t+", l) if p.strip()]
                close = [(difflib.SequenceMatcher(None, near(cell), near(p)).ratio(), p) for p in parts]
                other = max(close)[1].strip() if close and max(close)[0] > .5 else ""
            if ps:
                marks[r, c] = "It stands there, but not beside the rest of this row.", ""
            elif picture:
                marks[r, c] = "It is hard to read in the picture.", other
            else:
                rows[r][c] = ""
                marks[r, c] = "I couldn't find it in the text, so I left it empty.", ""
    for c, h in enumerate(head):
        if h and not picture and not places(h) and not any(near(w) in whole for w in h.split()):
            head[c] = h  # a name that Claude gave a column: that is no value
    return marks


def doubts(grid: Grid) -> None:
    """What can be a slip of who read a picture: a letter in a figure, a figure that has lost its point, a total that isn't the sum."""
    for c in range(grid.wide):
        cells = [r[c] for r in grid.rows]
        figures = [x for x in cells if figure(x)]
        if len(figures) < max(2, .5 * sum(map(bool, cells))):
            continue
        tenths = [len(m[1]) if (m := re.search(r"[.,](\d{1,2})\D*$", x)) else 0 for x in figures]
        usual = max(set(tenths), key=tenths.count)
        signs = [m[0] for x in figures if (m := re.match(MONEY, x, re.I))]
        sign = max(set(signs), key=signs.count) if len(signs) >= max(2, .7 * len(figures)) else ""
        for r, x in enumerate(cells):
            if (r, c) in grid.marks or not x:
                continue
            if not figure(x) and re.search(r"\d", x) and re.fullmatch(r"[\dOoIlSBZ|.,€$£% -]+", x):
                grid.marks[r, c] = "There is a letter in this figure.", x.translate(str.maketrans("OoIl|SBZ", "00111582"))
            elif not figure(x) and re.search(r"\d", x):
                again = re.sub(r"(?<=\d)[-–](?=\d\d$)", ".", re.sub(r"^[eEc€C](?=\s*\d)", sign, x) if sign else x)
                grid.marks[r, c] = "The rest of this column is figures, and this isn't one.", again if figure(again) else ""
            elif sign and figure(x) and not re.search(MONEY, x, re.I):
                grid.marks[r, c] = f"The others in this column have {sign} before them.", f"{sign} {x}"
            elif figure(x) and usual and tenths.count(usual) >= .75 * len(tenths) and not re.search(rf"[.,]\d{{{usual}}}\D*$", x):
                digits = re.sub(r"\D", "", x)
                grid.marks[r, c] = "The others in this column have a decimal point.", x.replace(digits, f"{digits[:-usual]}.{digits[-usual:]}") if len(digits) > usual and digits in x else ""


def off_total(grid: Grid) -> str:
    """The names of the columns whose total isn't their sum, or nothing."""
    rows = grid.rows
    if len(rows) < 3 or not TOTAL.match(next((x for x in rows[-1] if x), "")):
        return ""
    out = []
    comma = comma_for_tenths(x for r in rows for x in r)
    for c in range(grid.wide):
        got = [value(r[c], comma)[0] if r[c] else 0.0 for r in rows]
        if got[-1] is None or not rows[-1][c] or None in got[:-1] or sum(bool(r[c]) for r in rows) < 3:
            continue
        if any(TOTAL.match(next((x for x in r if x), "")) for r in rows[:-1]):  # there are totals in between
            continue
        if abs(sum(got[:-1]) - got[-1]) > .006 * len(rows) and "%" not in rows[-1][c]:
            out.append((grid.head[c] if grid.head else "") or f"column {letter(c)}")
    return ", ".join(out)


# --- the next part of it --------------------------------------------------------------------------------------------------------
def add(old: Grid, new: Grid) -> tuple[int, bool]:
    """What you scrolled to, behind what he had. (how many rows are new, whether the two parts touch.) Rows that are in both are in it once."""
    rows = new.rows if not new.head or not old.head or same_row(new.head, old.head) else [new.head, *new.rows]
    shift = len(new.rows) - len(rows)  # -1: its first row was taken for a heading
    if new.wide != old.wide:
        raise ValueError("another table")
    alike = lambda a, b: sum(near(x) == near(y) for x, y in zip(a, b)) >= .7 * len(a)
    best = 0
    for n in range(1, min(len(old.rows), len(rows)) + 1):
        if all(alike(a, b) for a, b in zip(old.rows[-n:], rows[:n])):
            best = n
    if not best and all(any(alike(r, o) for o in old.rows) for r in rows):
        return 0, True
    begin = len(old.rows)
    old.rows += rows[best:]
    old.marks |= {(begin + r - shift - best, c): v for (r, c), v in new.marks.items() if r - shift >= best}
    return len(rows) - best, bool(best)


# --- the spreadsheet ------------------------------------------------------------------------------------------------------------
def letter(c: int) -> str:
    out = ""
    c += 1
    while c:
        c, n = divmod(c - 1, 26)
        out = chr(65 + n) + out
    return out


def safe(text: str) -> str:
    """Words for in a file of that kind, without signs that it can't hold."""
    return html.escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(text))[:32_000], quote=False)


def about(grid: Grid) -> list[tuple[str, str]]:
    """Where it comes from, what is in it and what he isn't sure of: the second page of the file."""
    out = [("From", grid.source), ("Address", grid.place), ("How it was read", {"cells": "The program told every cell itself.", "words": "By where the words stand on the page.", "picture": "Off a picture: compare the figures that matter.", "text": "Claude laid the text out in columns; every value was found again in the text."}.get(grid.how, "")),
           ("Rows", str(len(grid.rows))), ("Not in it", grid.more)]
    for (r, c), (why, other) in sorted(grid.marks.items()):
        out.append((f"Not sure: {letter(c)}{r + 1 + bool(grid.head)}", f"{why}{f' It could also be: {other}' if other else ''}"))
    return [(a, b) for a, b in out if b]


def book(grid: Grid) -> bytes:
    """The file. Numbers are numbers, days are days, and what looks like a formula stays words. Yellow is what he isn't sure of."""
    formats: list[str] = []
    styles: list[tuple] = [(0, 0, 0), (0, 1, 1), (0, 0, 2)]  # (number format, font, fill): plain, heading, unsure

    def style(shows: str, unsure: bool) -> int:
        if shows and shows not in formats:
            formats.append(shows)
        one = (164 + formats.index(shows) if shows else 0, 0, 2 if unsure else 0)
        if one not in styles:
            styles.append(one)
        return styles.index(one)
    comma = comma_for_tenths(x for r in grid.rows for x in r)
    body, line, wide = [], 0, [len(h) for h in grid.head] or [0] * grid.wide
    if grid.head:
        line = 1
        body.append('<row r="1">' + "".join(f'<c r="{letter(c)}1" t="inlineStr" s="{2 if (-1, c) in grid.marks else 1}"><is><t xml:space="preserve">{safe(h)}</t></is></c>' for c, h in enumerate(grid.head) if h) + "</row>")
    plain = [all(day(r[c]) for r in grid.rows if r[c]) and any(r[c] for r in grid.rows) for c in range(grid.wide)]
    for r, row in enumerate(grid.rows):
        line += 1
        cells = []
        for c, text in enumerate(row):
            odd, at = (r, c) in grid.marks, f"{letter(c)}{line}"
            wide[c] = max(wide[c], min(60, len(text)))
            if not text:
                cells.append(f'<c r="{at}" s="2"/>' if odd else "")
                continue
            number, shows, two = value(text, comma)
            if number is not None and not two:
                cells.append(f'<c r="{at}" s="{style("" if shows == "0" else shows, odd)}"><v>{number!r}</v></c>')
            elif plain[c] and (d := day(text)) and d.year > 1900:
                cells.append(f'<c r="{at}" s="{style("d mmm yyyy", odd)}"><v>{(d - date(1899, 12, 30)).days}</v></c>')
            else:
                cells.append(f'<c r="{at}" t="inlineStr" s="{2 if odd else 0}"><is><t xml:space="preserve">{safe(text)}</t></is></c>')
        body.append(f'<row r="{line}">{"".join(cells)}</row>')
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    main, rel = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    sheet = lambda cols, rows, freeze, more="": f'{head}<worksheet xmlns="{main}"><sheetViews><sheetView workbookViewId="0">{"<pane ySplit=" + chr(34) + "1" + chr(34) + " topLeftCell=" + chr(34) + "A2" + chr(34) + " activePane=" + chr(34) + "bottomLeft" + chr(34) + " state=" + chr(34) + "frozen" + chr(34) + "/>" if freeze else ""}</sheetView></sheetViews><cols>{cols}</cols><sheetData>{rows}</sheetData>{more}</worksheet>'
    cols = "".join(f'<col min="{c + 1}" max="{c + 1}" width="{min(62, w + 3)}" customWidth="1"/>' for c, w in enumerate(wide))
    filter_ = f'<autoFilter ref="A1:{letter(grid.wide - 1)}{line}"/>' if grid.head and len(grid.rows) > 1 else ""
    tell = "".join(f'<row r="{n}"><c r="A{n}" t="inlineStr" s="1"><is><t>{safe(a)}</t></is></c><c r="B{n}" t="inlineStr"><is><t xml:space="preserve">{safe(b)}</t></is></c></row>' for n, (a, b) in enumerate(about(grid), 1))
    kinds = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    fonts = '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    fills = '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFE9A8"/><bgColor indexed="64"/></patternFill></fill></fills>'
    xf = lambda one: f'<xf numFmtId="{one[0]}" fontId="{one[1]}" fillId="{2 if one[2] == 2 else 0}" borderId="{1 if one[1] else 0}" xfId="0"{" applyNumberFormat=" + chr(34) + "1" + chr(34) if one[0] else ""}{" applyFont=" + chr(34) + "1" + chr(34) if one[1] else ""}{" applyFill=" + chr(34) + "1" + chr(34) if one[2] == 2 else ""}/>'
    files = {
        "[Content_Types].xml": f'{head}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{kinds}.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="{kinds}.worksheet+xml"/><Override PartName="/xl/worksheets/sheet2.xml" ContentType="{kinds}.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="{kinds}.styles+xml"/></Types>',
        "_rels/.rels": f'{head}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'{head}<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="Table" sheetId="1" r:id="rId1"/><sheet name="Where it comes from" sheetId="2" r:id="rId2"/></sheets>' + (f'<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">Table!$A$1:${letter(grid.wide - 1)}${line}</definedName></definedNames>' if filter_ else "") + "</workbook>",
        "xl/_rels/workbook.xml.rels": f'{head}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{rel}/worksheet" Target="worksheets/sheet2.xml"/><Relationship Id="rId3" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'{head}<styleSheet xmlns="{main}">' + (f'<numFmts count="{len(formats)}">' + "".join(f'<numFmt numFmtId="{164 + i}" formatCode="{html.escape(f)}"/>' for i, f in enumerate(formats)) + "</numFmts>" if formats else "") + f'{fonts}{fills}<borders count="2"><border/><border><left/><right/><top/><bottom style="thin"><color rgb="FF8A8A8A"/></bottom><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="{len(styles)}">{"".join(map(xf, styles))}</cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": sheet(cols, "".join(body), bool(grid.head), filter_),
        "xl/worksheets/sheet2.xml": sheet('<col min="1" max="1" width="22" customWidth="1"/><col min="2" max="2" width="90" customWidth="1"/>', tell, False)}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, words in files.items():
            z.writestr(name, words)
    return out.getvalue()


def write(grid: Grid) -> Path:
    """In his own folder, under a name that is still free."""
    import made
    name = re.sub(r"(?i)\.(?:csv|tsv|xls[xmb]?|ods|pdf|docx?|png|jpe?g|webp|txt|html?)$", "", grid.title or grid.source or "Table")  # "Prices.csv" becomes Prices.xlsx
    path = made.room(f"{name or 'Table'}.xlsx")
    with open(path, "xb") as f:
        f.write(book(grid))
    return path


# --- for pasting ----------------------------------------------------------------------------------------------------------------
def harmless(text: str) -> str:
    """Pasted in a spreadsheet, a cell that begins like a formula would be worked out: it gets the sign that keeps it words."""
    return f"'{text}" if re.match(r"[=@+]|-(?!\s*[\d€$£.,])", text) and not figure(text) and len(text) > 1 else text


def tabbed(grid: Grid) -> str:
    return "\r\n".join("\t".join(harmless(c) for c in r) for r in ([grid.head] if grid.head else []) + grid.rows)


def as_html(grid: Grid) -> str:
    cell = lambda t, text, odd=False: f"<{t}{' style=' + chr(34) + 'background:#ffe9a8' + chr(34) if odd else ''}>{html.escape(harmless(text))}</{t}>"
    head = "<tr>" + "".join(cell("th", h) for h in grid.head) + "</tr>" if grid.head else ""
    rows = "".join("<tr>" + "".join(cell("td", c, (r, i) in grid.marks) for i, c in enumerate(row)) + "</tr>" for r, row in enumerate(grid.rows))
    return f'<table border="1" style="border-collapse:collapse">{head}{rows}</table>'
