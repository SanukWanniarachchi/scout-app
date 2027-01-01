"""“Put this in a spreadsheet”: a table, a list or figures on your screen, in a PDF, a picture or a program become a real table.

He shows it on his card first, with a question mark at every figure he isn't sure of; a click on one lets you put it right. A file is only made when you ask for it,
always a new one, and it can be undone. Copying gives a table too, not loose words, and he can paste it where your cursor stands.

Where the program tells its own cells nobody is asked anything. Claude only helps when there is no table to find by place, or to read a picture a second time,
and every value it gives is held against what really stands there. How a table is found and written: tables.py."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, replace

from PyQt6.QtCore import QMimeData
from PyQt6.QtGui import QGuiApplication

import ask as claude_asks
import claude
import document
import files
import hands
import made
import page
import shapes
import tables
import windows
from jobs import Trouble
from meant import settled
from privacy import HIDDEN
from tables import Grid
from parts import Part

ASKS = ('{"found":true,"title":"max 7 words","head":["short names of the columns"],"rows":[["one value for each column"]],"rest":"what of it is not in rows, and why, max 16 words, or empty"}\n'
        "The user wants something they look at as a table, for a spreadsheet. WANTED says which facts, when they named them; else take every kind of fact that comes back for each thing. One row for each thing, one column for each kind of fact, in the order in which they stand. "
        "Copy every value EXACTLY as it stands there, letter for letter, with its sign and its unit: no sums, no rounding, nothing put in another form, nothing you know yourself. A value that isn't there, or that you can't read, is an empty string. Never guess a figure. "
        "head: the names that the table has itself, else short ones of yours. Leave out menus, buttons and advertisements. At most 12 columns and 150 rows. "
        "found: false when nothing in it comes back in rows; then title says what you see instead.")
WHICH = ('{"columns":[0]}\nThe user wants only some columns of a table. You get its headings with their numbers, two rows of it, and their words. Give the numbers of the columns they mean, in the order they name them, or all of them when their words name no column.')
PLAIN = re.compile(r"(?i)\b(?:this|that|these|those|it|the|my|all|whole|entire|table|tables|list|lists|data|figures?|numbers?|page|web ?page|site|screen|window|picture|photo|image|pdf|file|document|text|selection|part|rows?|here|everything|overview|on|in|of|from|for|me|selected|results?|information|info|stuff|column|columns|and|with|a|an|to|as)\b")
FACTS = re.compile(r"(?i)^(?:all |just |only )*(?:the |all the |these |those |my )?(?P<what>.+?)(?: (?:in|on|of|from) (?P<on>(?:this|that|the|my|these|here)\b.*|here))?$")


@dataclass
class Taken:
    """The table he has now, and how he came by it."""
    grid: Grid
    hwnd: int = 0
    way: str = ""             # how he read that window: cells, words, picture or text
    others: list = field(default_factory=list)  # other tables that stand there
    seen: object = None
    partly: bool = False      # there can be more of it when you scroll
    clip: int = 0             # how often the clipboard had changed when he read it


# --- which of them, and which columns ------------------------------------------------------------------------------------------
def best_of(all_: list, words: str = "", chosen: str = "", spot=None, frame=None) -> list:
    """The tables, the one you mean first. What you selected wins, then what your words name, then where he stands, then what is the most in view."""
    letters = tables.near(chosen)
    want = set(re.findall(r"\w{3,}", PLAIN.sub(" ", words).casefold()))

    def good(g: Grid) -> tuple:
        picked = sum(bool(letters) and len(tables.near(c)) > 1 and tables.near(c) in letters for r in g.rows for c in r) if letters else 0
        named = len(want & set(re.findall(r"\w{3,}", " ".join([g.title, *g.head]).casefold())))
        a, b, c, d = g.box
        on = bool(spot) and a - 10 <= spot[0] <= c + 10 and b - 10 <= spot[1] <= d + 10
        seen = 1.0
        if frame:
            seen = max(0, min(c, frame[2]) - max(a, frame[0])) * max(0, min(d, frame[3]) - max(b, frame[1])) / max(1.0, (frame[2] - frame[0]) * (frame[3] - frame[1]))
        return picked, named, on, round(seen, 2) > .01, seen * (.3 + max(0, tables.worth(g)))
    return sorted(all_, key=good, reverse=True)


def cut_to(grid: Grid, chosen: str) -> Grid:
    """Only the rows you selected, when that is a part of them."""
    letters = tables.near(chosen)
    if len(letters) < 3:
        return grid
    inside = [bool(some := [c for c in r if c]) and all(tables.near(c) in letters for c in some) for r in grid.rows]
    n = sum(inside)
    if not n or n == len(grid.rows):
        return grid
    first, last = inside.index(True), len(inside) - inside[::-1].index(True)
    if n < .8 * (last - first):  # the same words can stand anywhere
        return grid
    grid.marks = {(r - first if r >= 0 else r, c): v for (r, c), v in grid.marks.items() if r < 0 or first <= r < last}
    grid.rows, grid.more, grid.total = grid.rows[first:last], "Only the rows you selected.", 0
    return grid


def columns_named(grid: Grid, what: str) -> list | None:
    """The columns you named, when each of your words is the name of one. None: that takes more than comparing."""
    import facts
    if not grid.head:
        return None
    out = []
    for part in re.split(r"\s*(?:,|&|\band\b|\bwith\b|\bplus\b)\s*", what):
        want = facts.stems(part)
        if not want:
            continue
        hits = [((names := facts.stems(h)) and len(want & names) / len(want | names) + (.5 if want <= names else 0) or 0, i) for i, h in enumerate(grid.head)]
        top = max(hits, default=(0, 0))
        if top[0] < .5 or sum(n == top[0] for n, _ in hits) > 1:
            return None
        out.append(top[1])
    return list(dict.fromkeys(out)) or None


def asked_for(on: str, what: str) -> tuple[str, str]:
    """(where it is, which facts of it): "the names and prices on this page" is this page, and names and prices."""
    if what:
        return on, what
    m = FACTS.match(on.strip())
    if m and not re.search(r"(?i)\b(?:tables?|lists?|overview|schedule|timetable|grid|sheet)$", m["what"]) and re.sub(r"\W+", "", PLAIN.sub("", m["what"])):
        return m["on"] or "this", m["what"]
    return on, ""


# --- Claude lays it out ----------------------------------------------------------------------------------------------------------
def by_claude(text: str, what: str, name: str, job, picture: bytes | None = None, local: Grid | None = None) -> Grid | None:
    """A text or a picture in rows, each value held against what stands there. None: there are no rows in it."""
    words = "\n".join(filter(None, [f"WANTED: {what}" if what else "", f"WHERE: {name}", "\nPICTURE: the picture is what counts. This is what Windows read in it, which can be wrong:" if picture else "\nTHE TEXT:", text[:14_000]]))
    got = claude.shaped(claude_asks.RULES + ASKS, words, "Lay it out as a table", job, [picture] if picture else (), seconds=150)
    rows = [[tables.bare(c) for c in r] for r in got.get("rows") or [] if isinstance(r, list)][:300]
    head = [tables.bare(h) for h in got.get("head") or []] if isinstance(got.get("head"), list) else []
    if got.get("found") is False or not rows:
        return None
    n = max(map(len, rows))
    rows = [[*r, *[""] * (n - len(r))] for r in rows]
    head = [*head, *[""] * n][:n] if head else []
    grid = Grid(claude_asks.words(got.get("title"), 80), head, rows, how="picture" if picture else "text")
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            if HIDDEN in cell:  # a password or card number never went along
                row[c] = ""
    if picture and local and local.wide == n and len(local.rows) == len(rows):  # read twice, by two who don't know of each other
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                mine, (_, other) = local.rows[r][c], local.marks.get((r, c), ("", ""))
                if tables.near(cell) in (tables.near(mine), tables.near(other)) and (cell or not mine) and (r, c) not in local.marks or cell and tables.near(cell) in (tables.near(mine), tables.near(other)):
                    continue
                grid.marks[r, c] = ("Windows reads something else here.", mine) if mine else ("Windows couldn't read this one.", "")
    else:
        grid.marks = tables.held(head, rows, text, bool(picture))
    if text and len(text) > 14_000:
        grid.more = "I read the first part only: it is a long one."
    elif rest := claude_asks.words(got.get("rest"), 140):
        grid.more = rest[:1].upper() + rest[1:].rstrip(".") + "."
    return grid.tidy()


# --- where it is read from ---------------------------------------------------------------------------------------------------------
def off_picture(image, what: str, name: str, job, may: bool, crop: bytes | None = None) -> tuple[Grid | None, list]:
    """may: the picture may go to Claude, for a second look."""
    all_, text = tables.in_picture(image)
    all_ = [g for g in sorted(all_, key=tables.worth, reverse=True) if tables.worth(g) > .3]
    local = all_[0] if all_ else None
    if may and text.strip():
        try:
            if grid := by_claude(text, what, name, job, crop or page.jpeg(image, 1568), local):
                return grid, []
            if not local:
                return None, []
        except Trouble as e:
            if not local or not job.going:
                raise
            print("Read by Windows alone:", e.title, flush=True)
    if local:
        local.more = "It was read by Windows alone, from a picture."
    return local, all_[1:]


def off_file(path: str, what: str, job, near: str = "") -> tuple[Grid | None, list]:
    end, name = os.path.splitext(path)[1].casefold(), os.path.basename(path)
    if end == ".pdf":
        all_, total = tables.in_pdf(path, near, lambda: job.going)
        good = [g for g in all_ if tables.worth(g) >= .45]
        for g in good:
            g.more, g.total = "" if total <= 60 else "I looked at the first 60 pages.", 0
        if good:
            return (good[0], good[1:]) if near else (max(good, key=lambda g: tables.worth(g) + min(1, len(g.rows) / 20)), [g for g in good if g is not max(good, key=lambda g: tables.worth(g) + min(1, len(g.rows) / 20))])
    elif end in (".csv", ".tsv"):
        import csv
        import io
        text = document._plain(document.Path(path))
        try:
            kind = csv.Sniffer().sniff(text[:4000], ",;\t|")
        except csv.Error:
            kind = csv.excel
        head, rows = tables.parted([[tables.bare(c) for c in r] for r in csv.reader(io.StringIO(text), kind) if any(r)])
        return Grid("", head, rows).tidy(), []
    elif end in document.PICTURES:
        from PIL import Image, ImageOps
        with Image.open(path) as one:
            return off_picture(ImageOps.exif_transpose(one).convert("RGB"), what, name, job, claude.ON)
    elif end in document.SHEETS or end == ".ods":
        if all_ := sorted((Grid(sheet, *tables.parted([[tables.bare(c) for c in r] + [""] * (max(map(len, rows)) - len(r)) for r in rows])).tidy() for sheet, rows in document.sheets_of(path)), key=lambda g: -len(g.rows)):
            return all_[0], all_[1:]
    elif end == ".docx" and (all_ := in_word(path)):
        return all_[0], all_[1:]
    got = document.read_document(path, lambda: job.going)
    if not got.text.strip() and got.pictures:  # a scan
        import io
        from PIL import Image
        return off_picture(Image.open(io.BytesIO(got.pictures[0])).convert("RGB"), what, name, job, claude.ON, got.pictures[0])
    return by_claude(got.text, what, name, job), []


def in_word(path: str) -> list[Grid]:
    """The tables of a Word file, the largest first."""
    import docx
    out = []
    try:
        for one in docx.Document(path).tables:
            body = [[tables.bare(c.text) for c in r.cells] for r in one.rows]
            head, rows = tables.parted(body)
            out.append(Grid("", head, rows).tidy())
    except (KeyError, ValueError, OSError) as e:
        print("No tables from that file:", repr(e)[:120], flush=True)
    return sorted((g for g in out if g.rows and g.wide > 1), key=lambda g: -len(g.rows))


def inner_part(hwnd: int, main, frame: tuple) -> tuple:
    """What a window shows, without its own bars: the page in a browser, also when that is a picture."""
    some = [main[0]] if main else []
    if windows.short(windows.program(hwnd)) in windows.BROWSERS:
        auto, _ = windows.uia()
        found = auto.ElementFromHandle(hwnd).FindAll(4, auto.CreatePropertyCondition(tables.KIND, 50030))
        some += [found.GetElement(i) for i in range(min(found.Length, 12))]
    boxes = [(r.left, r.top, r.right, r.bottom) for r in (one.CurrentBoundingRectangle for one in some)]
    boxes = [b for b in (page.within([frame, b]) for b in boxes) if b[2] - b[0] > 200 and b[3] - b[1] > 150]
    return max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), default=frame)


def off_window(hwnd: int, what: str, on: str, said: str, spot, job, way: str = "") -> Taken:
    """way: read it as he did before, for the next part of it."""
    got = settled(page.read(hwnd, job, point=spot, picture=True, whole=True), said)
    frame, name = page.frame(hwnd), got.subject or got.title
    job.tell(name[:60])
    chosen = got.chosen if len(got.chosen.strip()) > 2 else ""
    if (mark := got.marked) and mark.kind in ("cells", "rows") and mark.n > 1 and chosen and way in ("", "chosen") and not re.search(r"(?i)\b(?:table|sheet|whole|all|everything)\b", f"{on} {what}"):  # those cells, and not the sheet round them
        grid = from_text(chosen, what, job)
        grid.source, grid.more = name, "The program only told me the part that is on the screen." if mark.partly else ""
        return Taken(grid, hwnd, "chosen", partly=mark.partly)
    others, grid, partly = [], None, False
    main = page.main_part(hwnd)
    browser = windows.short(got.exe) in windows.BROWSERS
    if got.file and got.file.casefold().endswith(".pdf") and os.path.isfile(got.file) and way in ("", "words"):
        here = page.pdf_words(main[0], job, 2500)[0] if main and main[3] else ""
        grid, others = off_file(got.file, what, job, chosen or here or got.text[:2000]) if not chosen or len(chosen) > 20 else (None, [])
        way = "words"
    elif not (main and main[3]) and way in ("", "cells", "words"):
        root = main[0] if main and browser else None
        all_ = tables.in_program(hwnd, root) if way != "words" else []
        way = "cells" if all_ else "words"
        if not all_:
            told = tables.words_told(hwnd, root)
            all_ = [g for g in tables.by_place(told, .6) if tables.worth(g) >= .45] if not got.pictured else []
            if not all_ and not browser:
                all_ = [g for g in tables.by_place(tables.cells_told(hwnd), 0) if tables.worth(g) >= .45]
        all_ = best_of(all_, f"{on} {what}", chosen, spot, frame)
        if all_:
            grid, others = all_[0], all_[1:6]
            if chosen and not any(tables.near(c) in tables.near(chosen) for r in grid.rows for c in r if len(c) > 2):
                grid = None  # you selected something else than this table
        if grid:
            partly = bool(grid.total and grid.total > len(grid.rows)) or way == "words" and not browser
            of = re.search(tables.OF_ALL, got.body[:200_000])
            if grid.total:
                grid.more = f"The program shows {len(grid.rows)} of its {grid.total} rows. Scroll on, and I add the rest."
            elif of and (a := int(re.sub(r"\D", "", of[3]) or 0)) > len(grid.rows) and int(re.sub(r"\D", "", of[2]) or 0) <= a:
                grid.more = f"The page says there are {a}. What is on its other pages is not in it."
            elif way == "words" and not browser:
                grid.more = "What you still have to scroll to may not be in it."
            elif grid.box[3] > frame[3] or grid.box[1] < frame[1]:
                grid.more = "All of its rows, also the ones out of sight."
    if grid is None and not got.pictured and way != "picture" and (len(got.body.strip()) > 60 or chosen):  # a list, or loose facts
        text = chosen or got.text
        if not (main and main[3]) or chosen:
            grid, way = by_claude(text, what or (on if on and not re.fullmatch(r"(?i)(?:this|that|it|these|those)", on) else ""), name, job), "text"
            if grid and got.partly and not chosen and not grid.more:
                grid.more = "I read the part round what you see, not all of the page."
            partly = bool(grid and not chosen and got.partly)
    if grid is None:
        box = inner_part(hwnd, main, frame)
        shot = page.photo(hwnd, tuple(int(v) for v in box))
        if shot is not None:
            grid, others = off_picture(shot, what, name, job, page.SEND and claude.ON)
            way, partly = "picture", True
            if grid and not (got.pictured or grid.more):
                grid.more = "Only what you see on the screen now."
    if grid is None or not grid.rows:
        raise Trouble("I see no table here", "Nothing on it comes back in rows. Select the part you mean, and ask me again.")
    if chosen and way != "text":
        cut_to(grid, chosen)
    for g in (grid, *others):
        g.source, g.place = g.source or name, g.place or got.place
    return Taken(grid, hwnd, way, others, got, partly and not chosen)


def cf_html(text: str) -> bytes:
    """As Windows wants a piece of a page on the clipboard."""
    head = "Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\nStartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"
    before, after = b"<html><body><!--StartFragment-->", b"<!--EndFragment--></body></html>"
    n, body = len(head.format(0, 0, 0, 0)), text.encode("utf-8")
    return head.format(n, n + len(before) + len(body) + len(after), n + len(before), n + len(before) + len(body)).encode() + before + body + after


class ToTable(Part):
    """Part of Skills."""

    taken: Taken | None = None  # the last table

    # --- asked for ----------------------------------------------------------------------------------------------------------------------
    def do_table(self, ask, said: str) -> None:
        on, what = asked_for(ask.on, ask.what)
        end = "csv" if re.search(r"(?i)\bcsv\b", said) else "xlsx"
        copy = bool(re.search(r"(?i)\bcop(?:y|ied)\b", said))
        if on and not re.search(r"(?i)\b(?:files?|documents?|pdfs?|sheets?|spreadsheets?|bag|excel|csv)\b", on):
            ask = replace(ask, on="this" if not ask.things else on)  # "this list", "the figures here": what you see, no file of that name

        def go(things):
            it = things[0] if things else None
            if it and it["kind"] == "file" and it.get("folder"):
                it = None
            if it and it["kind"] == "file" and files.end_of(it["path"]) in files.SHEETS:
                return self.skills.handy.convert_to(it, None, said, "csv" if end == "csv" else "pdf" if files.wanted(what) == "pdf" else "csv")
            if not it and not self.skills.meant.meant_front():
                return self.skills.looks.nothing_here(said)
            self.take_table(it, what, on, said, copy, end)
        self.skills.meant.meant(ask, said, go)

    def take_table(self, it, what: str, on: str, said: str, copy: bool = False, end: str = "xlsx") -> None:
        hwnd, spot, clip = self.skills.meant.meant_front(), next(iter(self.skills.handy.places()), None), self.clip_number()

        def work(job):
            if it and it["kind"] == "file":
                job.tell(it["name"][:60])
                grid, others = off_file(it["path"], what, job)
                if not grid or not grid.rows:
                    raise Trouble("I see no table in it", f"Nothing in {it['name'][:60]} comes back in rows.")
                for g in (grid, *others):
                    g.source = it["name"]
                taken = Taken(grid, 0, "file", others[:5], clip=clip)
            elif it:
                grid = from_text(it["text"], what, job)
                grid.source = "what you selected"
                taken = Taken(grid, 0, "text", clip=clip)
            else:
                taken = off_window(hwnd, what, on, said, spot, job)
                taken.clip = clip
            if what:
                self.only_those(taken.grid, what, job, said)
            for g in (taken.grid, *taken.others):  # here, and not when his card is made: that would hold up his picture
                for c in range(g.wide):
                    g.right(c)
            return taken

        def done(m, taken):
            self.taken = taken
            grid = taken.grid
            self.skills.recall.had(self.skills.recall.dealt(), said, f"A table of {len(grid.rows)} rows, with {', '.join(filter(None, grid.head)) or f'{grid.wide} columns'}", taken.seen and None)
            if self.skills.steps.now_step:
                self.skills.steps.now_step[1].seen = f"The table is on Kettle's card: {len(grid.rows)} rows, {grid.wide} columns. No file was made yet"
            if copy:
                self.copy_table(taken, None)
            self.table_card(m, taken, said, end, "It is copied. Paste it where you want it." if copy else "")
        self.jobs.go("Looking for the table", work, done, said, pic=it)

    @staticmethod
    def only_those(grid: Grid, what: str, job, said: str = "") -> None:
        """Which columns you named: by their names, and Claude only sees the headings and two rows."""
        if grid.how == "text" or not re.sub(r"\W+", "", PLAIN.sub("", what)):
            return
        cols = columns_named(grid, what)
        if cols is None and grid.wide > 1:
            try:
                got = claude.shaped(claude_asks.RULES + WHICH, "\n".join([f"THEIR WORDS: {what}", *(f"{c}: {grid.head[c] if grid.head else '(no name)'}: {' / '.join(r[c][:40] for r in grid.rows[:2])}" for c in range(grid.wide))]), "Which columns", job, seconds=60)
                cols = [c for c in got.get("columns") or [] if isinstance(c, int) and not isinstance(c, bool) and 0 <= c < grid.wide]
            except Trouble as e:
                print("All the columns:", e.title, flush=True)
        if cols and 0 not in cols and not grid.right(0) and not re.search(r"(?i)\b(?:only|just)\b", said):
            cols = [0, *cols]  # figures without what they are of say nothing
        if cols and len(set(cols)) < grid.wide:
            left = [h for i, h in enumerate(grid.head) if i not in cols and h]
            grid.only(list(dict.fromkeys(cols)))
            grid.more = " ".join(filter(None, (grid.more, f"Left out: {', '.join(left)[:120]}." if left else "")))

    # --- his card ---------------------------------------------------------------------------------------------------------------------------
    def table_card(self, m, taken: Taken, said: str = "", end: str = "xlsx", line: str = "") -> None:
        grid = taken.grid
        off = tables.off_total(grid) if grid.how in ("picture", "text") else ""
        many = len(grid.marks)
        note = " ".join(filter(None, (line, grid.more, many and f"{'One cell has' if many == 1 else f'{many} cells have'} a question mark: I'm not sure of {'it' if many == 1 else 'them'}. Click {'it' if many == 1 else 'one'} to put it right.",
                                      off and f"The total of {off} isn't the sum of what stands above it, so look whether a figure was misread.")))
        shape = shapes.Sheet(grid, title_of(grid), note)
        shape.pick = lambda key: self.which_value(m, taken, key, said, end)
        acts = [("Make the file" if end == "csv" else "Make the spreadsheet", lambda m: self.make_table(taken, m, end)), ("Copy it", lambda m: self.copy_table(taken, m))]
        if taken.partly:
            acts.append(("Add what I see now", lambda m: self.add_more(taken, m, said, end)))
        if taken.others:
            acts.append(("Another table", lambda m: self.next_table(taken, m, said, end)))
        m = m if m and m.out else self.talk.words("", said=said, reply=True)
        m.say(title_of(grid), "", acts, said=said, reply=True, mood="present", seconds=1.4, shape=shape)

    def next_table(self, taken: Taken, m, said: str, end: str) -> None:
        taken.others.append(taken.grid)
        taken.grid = taken.others.pop(0)
        self.table_card(m, taken, said, end)

    def which_value(self, m, taken: Taken, key, said: str, end: str) -> None:
        """You clicked a cell he isn't sure of."""
        grid, (r, c) = taken.grid, key
        if key not in grid.marks:
            return
        (why, other), now = grid.marks[key], grid.rows[r][c]
        back = lambda m: self.table_card(m, taken, said, end)

        def put(m, words):
            if words is not None:
                grid.rows[r][c] = tables.bare(words)
                grid.marks.pop(key, None)
            back(m if m and m.out else None)
        name = (grid.head[c] if grid.head else "") or f"column {tables.letter(c)}"
        row = next((x for i, x in enumerate(grid.rows[r]) if x and i != c), f"row {r + 1}")
        m.say(f"{name[:40]}, {row[:40]}", f"{why}\n{f'I read: {now}' if now else ''}".strip(), [
            *([(f"“{now[:18]}” is right", lambda m: put(m, now))] if now else []), *([(f"It is “{other[:18]}”", lambda m: put(m, other))] if other and other != now else []),
            ("Type it", lambda m: self.talk.type("", lambda words: put(m, words), f"{name[:20]}, {row[:16]}")), ("Leave the mark", back)], said=said, reply=True, mood="ask", seconds=1.4)

    # --- a file, or the clipboard ---------------------------------------------------------------------------------------------------------------
    def make_table(self, taken: Taken, m=None, end: str = "xlsx") -> None:
        grid = taken.grid
        many = len(grid.marks)

        def work(job):
            if end != "csv":
                return tables.write(grid)
            path = made.room(f"{title_of(grid)}.csv")
            import csv
            with open(path, "x", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows([[tables.harmless(c) for c in r] for r in ([grid.head] if grid.head else []) + grid.rows])
            return path

        def done(m, path):
            text = f"{len(grid.rows)} rows, {grid.wide} columns." + (f" {'One cell is' if many == 1 else f'{many} cells are'} yellow: I'm not sure of {'it' if many == 1 else 'them'}." if many and end != "csv" else f" I'm not sure of {many} of its cells: {', '.join(f'{tables.letter(c)}{r + 1 + bool(grid.head)}' for r, c in sorted(grid.marks)[:8])}." if many else "")
            self.skills.handy.here_it_is([path], m, "The spreadsheet", text=text)
        self.jobs.go("Making the spreadsheet", work, done, "", m)

    @staticmethod
    def clip_number() -> int:
        return int(windows.user32.GetClipboardSequenceNumber())

    def copy_table(self, taken: Taken, m=None) -> None:
        """As a table for Word, Excel, a mail or a page, and as words with tabs for the rest."""
        grid = taken.grid

        def put(_, both) -> None:
            mime = QMimeData()
            mime.setText(both[0])
            mime.setHtml(both[1])
            QGuiApplication.clipboard().setMimeData(mime)
            taken.clip = self.clip_number()
            if m and (chip := next((c for c in m.chips if c.name == "Copy it" and not c.off), None)):
                chip.tell("Copied")
            self.talk.act("done", 1)
        both = lambda _: (tables.tabbed(grid), tables.as_html(grid))
        if len(grid.rows) * grid.wide < 10_000:
            put(None, both(None))
        else:  # a large one takes a fifth of a second, and he would stand still for it
            self.jobs.go("Copying", both, put, quiet=True)

    # --- the next part of it --------------------------------------------------------------------------------------------------------------------------
    def do_moretable(self, ask, said: str) -> None:
        if not self.taken:
            return self.do_table(replace(ask, on="this", what=""), said)  # there is none yet, so this is the first part
        self.add_more(self.taken, None, said)

    def add_more(self, taken: Taken, m, said: str = "", end: str = "xlsx") -> None:
        """You have scrolled on, or gone to the next page: what you see now goes behind what he has."""
        hwnd = self.skills.in_front()

        def work(job):
            new = off_window(hwnd, "", "this", "", None, job, taken.way if hwnd == taken.hwnd and taken.way != "file" else "")
            for one in (new.grid, *new.others):  # the one that has the same columns
                if one.wide == taken.grid.wide:
                    return one
            if new.grid.head and taken.grid.head and all(any(tables.near(h) == tables.near(n) for n in new.grid.head) for h in taken.grid.head):  # you wanted only some of them
                return new.grid.only([next(i for i, n in enumerate(new.grid.head) if tables.near(n) == tables.near(h)) for h in taken.grid.head])
            raise Trouble("That is another table", f"It has {new.grid.wide} columns, and the one I have {taken.grid.wide}. Ask me for this one by itself.")

        def done(m, new):
            many, touch = tables.add(taken.grid, new)
            grid, self.taken = taken.grid, taken
            grid.more = new.more
            line = "There was nothing new in it." if not many else f"{many} more {'row' if many == 1 else 'rows'}, {len(grid.rows)} now." + ("" if touch else " This part doesn't touch the last one, so rows in between may be missing.")
            self.table_card(m, taken, said, end, line)
        self.jobs.go("Adding what you see now", work, done, said, m)

    # --- pasting it ------------------------------------------------------------------------------------------------------------------------------------------
    def do_pastetable(self, ask, said: str) -> None:
        """Where your cursor stands: the last table he took, or what you copied since as a table."""
        mine = self.taken and self.taken.clip == self.clip_number() or self.taken and re.search(r"(?i)\b(?:the|that|your|my) table\b", said)
        text = ""
        if not mine:
            mime = QGuiApplication.clipboard().mimeData()
            if any(re.search(r"ExcludeClipboardContent|Clipboard Viewer Ignore", f) for f in mime.formats()):
                return self.talk.words("I leave that alone", "What you copied comes from a program that keeps it secret, such as a password program.", said=said, reply=True, mood="fail", life=9)
            text = mime.text()
            if not text.strip():
                return self.talk.words("There is nothing to paste", "Copy the words first, or let me take a table: “put this in a spreadsheet”.", said=said, reply=True, mood="ask", life=9)
        taken = self.taken

        def read(job):
            return taken.grid if mine else from_text(text, "", job)

        def ready(m, grid):
            if m:
                m.put()

            def work(job, hold, hwnd):
                return hands.paste_rich(hwnd, tables.tabbed(grid), cf_html(tables.as_html(grid)), hold)

            def done(m, seen):
                if self.skills.steps.now_step:
                    self.skills.steps.now_step[1].seen = "The table was pasted at the cursor" if seen else "Pasted, but Kettle can't see it there"
                self.skills.reach.show(m, "The table is in" if seen else "I pasted it, but I can't see it there", f"{len(grid.rows)} rows, {grid.wide} columns. Ctrl+Z takes it out again.", said=said, reply=True, mood="done" if seen else "warn", life=7)
            self.skills.reach.use("", said, work, done, lambda: self.do_pastetable(ask, said), hwnd=self.skills.reach.in_window())
        if mine:
            return ready(None, taken.grid)
        self.jobs.go("Making a table of it", read, ready, said)


def from_text(text: str, what: str, job) -> Grid:
    """Words with tabs or with the same sign between them are a table already; the rest Claude lays out."""
    lines = [l for l in text.replace("\r", "").split("\n") if l.strip()]
    for sign in ("\t", "|", ";"):
        many = [l.strip().strip("|" if sign == "|" else "").count(sign) for l in lines]
        if len(lines) > 1 and many[0] and sum(n == many[0] for n in many) >= .9 * len(lines):
            body = [[tables.bare(c) for c in l.strip().strip("|" if sign == "|" else "").split(sign)] for l in lines if not re.fullmatch(r"[\s|:+-]+", l)]
            head, rows = tables.parted(body)
            return Grid("", head, rows, how="cells").tidy()
    grid = by_claude(text, what, "words they selected or copied", job)
    if not grid:
        raise Trouble("I see no rows in it", "Nothing in those words comes back in rows.")
    return grid


def title_of(grid: Grid) -> str:
    return grid.title or re.sub(r"\.\w{2,5}$", "", grid.source)[:80] or "The table"
