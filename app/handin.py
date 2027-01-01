"""Is this ready to hand in? What was left behind in a document, and whether it keeps to the limits you name. All of it on this PC, nobody is asked.

look() reads a Word file, a PDF, slides or a plain text and gives a Paper; rows() makes the checklist of it. A row knows the words it is about,
so a click shows them in the document. It is about the form only: whether the content is right, he says himself that he didn't look at that."""

from __future__ import annotations

import os
import re
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import document
import files
import shapes
import when
import windows
from follow import Want
from jobs import Trouble
from parts import Part

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A, P = "{http://schemas.openxmlformats.org/drawingml/2006/main}", "{http://schemas.openxmlformats.org/presentationml/2006/main}"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
SEEN = tuple(W + t for t in ("drawing", "pict", "object")) + ("{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath",)
WRITTEN = {".docx", ".pdf", ".pptx", ".txt", ".md", ".tex", ".html", ".htm"}
KIND = {".docx": "Word", ".doc": "Word", ".pdf": "PDF", ".pptx": "PowerPoint", ".ppt": "PowerPoint", ".xlsx": "Excel", ".txt": "text", ".md": "Markdown", ".zip": "ZIP"}
REFERENCES = re.compile(r"(?:\d+\.?\s*)?(?:references?|bibliography|works cited|reference list|list of references|literature(?: list)?|sources|literatuur(?:lijst)?|bronnen(?:lijst)?)\s*:?", re.I)

# what nobody means to hand in: (what it is called, how it looks, is it sure)
LEFT = [(name, re.compile(rule, flags), sure) for name, rule, flags, sure in (
    ("TODO", r"\b(?:TO-?DO|TO DO|FIXME|TBD|TBC|XXX+)\b|\b[Tt]odo:", 0, True),
    ("Lorem ipsum", r"\blorem ipsum(?: dolor sit amet)?\b|(?<!ipsum )\bdolor sit amet\b", re.I, True),
    ("Text of a template", r"\b(?:click|tap)(?: or tap)?(?: here)? to (?:enter|add) (?:text|a date|title|subtitle|notes)\b|\btype your text here\b", re.I, True),
    ("Broken reference", r"\bError! (?:Reference source|Bookmark|No text of)[^.]*\.?", re.I, True),
    ("Missing source", r"\bcitation needed\b|\((?:ref|source|cite|citation)s?\s*\??\)", re.I, True),
    ("Empty line to fill in", r"_{4,}|\.{8,}(?!\s*\d)", 0, False),
    ("Question marks", r"\?\?+", 0, False))]
BRACKETS = re.compile(r"\[([^\[\]\n]{1,80})\]|<((?:insert|your|add|name|title|date)\b[^<>\n]{0,60})>", re.I)
TO_FILL = re.compile(r"\b(?:insert|add|your|name|date|to ?do|tbd|fill|write|enter|choose|select|title|figure|fig|image|picture|photo|table|link|url|ref|reference|source|citation|cite|check|number|amount|xx+|company|student|teacher|address|city|phone|email|course|describe|example|text|here|placeholder|client|position|university|supervisor|something|more)\b", re.I)
FINE = re.compile(r"[\d\s,;.:–-]+|.*\b(?:1[5-9]|20)\d\d[a-z]?\b.*|sic|\.{3}|…|online|n\.? ?d\.?|emphasis (?:added|mine)|.*\bet al\b.*|x|", re.I)  # sources and what belongs in a quote
ODD_NAME = ((re.compile(r"(?:document|untitled|new|doc|presentation|scan|book|naamloos|new microsoft word document)[ _-]*\d*", re.I), "It still has the name the program gave it."),
            (re.compile(r".*(?:\(\d+\)|[ _-]copy(?: ?\d+)?|^copy of .*)", re.I), "It looks like a copy."),
            (re.compile(r"(?:.*[ _-])?(?:draft|concept|old|test|temp|asdf\w*)(?:[ _-].*)?", re.I), "It says it isn't the last version."),
            (re.compile(r".*final.*(?:final|v\d|\d).*|.*v\d.*final.*", re.I), "Is this really the last one?"))
DRAWS = re.compile(rb"(?:^|\s)(?:Do|BI|sh|S|s|f\*?|F|B\*?|b\*?)(?=\s|$)")  # what puts something on a page of a PDF
MANY = 3  # so many of the same are named in one row


@dataclass
class Row:
    state: str  # met, unsure or missing
    what: str
    why: str = ""
    places: list = field(default_factory=list)  # the words it is about, as they stand there


@dataclass
class Paper:
    """What there is to know of one document."""
    path: str
    size: int = 0
    kind: str = ""
    text: str = ""
    words: int = -1          # -1: he can't count them
    apart: dict = field(default_factory=dict)  # of those: in the list of sources, in the table of contents
    notes: int = 0           # words in footnotes, which are not in `words`
    pages: int = 0
    unit: str = ""           # pages or slides
    parts: list = field(default_factory=list)  # its paragraphs
    found: list = field(default_factory=list)  # rows that only that kind of file can give
    clean: list = field(default_factory=list)  # what he looked for in it and didn't find
    saved: float = 0.0
    open: bool = False       # it is open in Word at this moment, so what you see can be newer


# --- the limits you name ----------------------------------------------------------------------------------------------
@dataclass
class Limits:
    counts: list = field(default_factory=list)  # (words, pages or slides; at least; at most; is it only "about"?)
    bytes: float = 0
    kinds: tuple = ()
    name: str = ""

    def __bool__(self) -> bool:
        return bool(self.counts or self.bytes or self.kinds or self.name)


N = r"(\d+(?:[.,  ]\d{3})+|\d+(?:[.,]\d+)?) ?(k\b|thousand\b|hundred\b)?"
UNIT = r"[ -]?(words?|pages?|slides?)\b"
MOST = r"(?<!no )(?<!not )(?:max(?:imum|imal)?|at most|no more than|up to|under|less than|fewer than|below|within|not (?:be )?(?:over|more than|longer than|above)|(?:can't|cannot|may not|must not|mustn't) (?:be |have |go )?(?:over|more than|longer than|above)|shorter than|limit(?: is| of|:)?|stay under)"
LEAST = r"(?:min(?:imum|imal)?|at least|no less than|no fewer than|more than|over|longer than|not (?:be )?(?:under|less than|shorter than))"


def value(digits: str, times: str = "") -> float:
    whole = re.fullmatch(r"\d{1,3}(?:[.,  ]\d{3})+", digits)
    return float(re.sub(r"\D", "", digits) if whole else digits.replace(",", ".")) * {"k": 1000, "thousand": 1000, "hundred": 100}.get((times or "").strip().lower(), 1)


def limits(said: str) -> Limits:
    """Max 2000 words, PDF, under 10 MB, between 5 and 8 pages, called report_group4."""
    out, text = Limits(), when.figures(said)
    if m := re.search(r"\b(?:called|named)\s+[\"“']?([^\"”',]+?)[\"”']?\s*(?:,|$)", text, re.I):
        out.name, text = m[1].strip(), text[:m.start()] + text[m.end():]
    if m := re.search(r"(\d+(?:[.,]\d+)?) ?(kb|mb|gb|kilobytes?|megabytes?|megs?|gigabytes?)\b", text, re.I):
        out.bytes = float(m[1].replace(",", ".")) * {"k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}[m[2][0].lower()]
        text = text[:m.start()] + text[m.end():]
    if m := re.search(r"\b(pdf|docx?|word(?! ?(?:limit|count|max))|powerpoint|pptx?|excel|xlsx|zip)\b", text, re.I):
        out.kinds = {"pdf": (".pdf",), "doc": (".docx", ".doc"), "wor": (".docx", ".doc"), "pow": (".pptx", ".ppt"), "ppt": (".pptx", ".ppt"), "exc": (".xlsx",), "xls": (".xlsx",), "zip": (".zip",)}[m[1][:3].lower()]
    name = lambda unit: unit.lower().rstrip("s") + "s"
    def take(rule: str, low, high, about: bool = False) -> None:
        nonlocal text
        for m in re.finditer(rule, text, re.I):
            g = m.groups()  # the number, thousand, and the unit
            unit, a, b = name(g[-1]), low(g), high(g)
            was = next((c for c in out.counts if c[0] == unit), None)
            if was and not about and bool(was[1]) != bool(a) and bool(was[2]) != bool(b):  # at least this and at most that
                out.counts[out.counts.index(was)] = unit, was[1] or a, was[2] or b, False
            elif not was:
                out.counts.append((unit, a, b, about))
        text = re.sub(rule, " ; ", text, flags=re.I)
    one = lambda g: value(g[0], g[1])
    if m := re.search(rf"{N} ?(?:-|–|to|and) ?{N}{UNIT}", text, re.I):
        a, b = value(m[1], m[2] or m[4]), value(m[3], m[4])
        out.counts.append((name(m[5]), min(a, b), max(a, b), False))
        text = text[:m.start()] + " ; " + text[m.end():]
    none = lambda g: 0
    take(rf"{MOST} (?:of )?{N}{UNIT}", none, one)  # before the least: "not more than" has "more than" in it
    take(rf"{LEAST} (?:of )?{N}{UNIT}", one, none)
    take(rf"{N}{UNIT},? (?:min(?:imum)?|or more|at least)\b", one, none)
    take(rf"{N}{UNIT},? (?:max(?:imum)?|or less|or fewer|at most|limit)\b", none, one)
    take(rf"exactly {N}{UNIT}", one, one)
    take(rf"{N}{UNIT}", one, one, True)
    return out


# --- reading it ---------------------------------------------------------------------------------------------------------
def look(path: str, going=lambda: True) -> Paper:
    at = Path(path)
    try:
        st = at.stat()
    except OSError:
        raise document.UnreadableFile(f"{at.name} is not there any more.") from None
    one = Paper(path, st.st_size, at.suffix.casefold(), saved=st.st_mtime)
    one.open = any((at.parent / f"~${at.name[n:]}").exists() for n in (0, 1, 2))
    try:
        if one.kind == ".docx":
            word(one)
        elif one.kind == ".pptx":
            slides(one)
        elif one.kind == ".pdf":
            pdf(one, going)
        elif one.kind in document.PLAIN:
            one.text = document.read_document(at).text
            one.parts = [p.strip() for p in one.text.split("\n") if p.strip()]
            one.words = len(one.text.split()) if one.kind in WRITTEN else -1
    except (zipfile.BadZipFile, KeyError, SyntaxError):
        raise document.UnreadableFile(f"{at.name} looks damaged or locked with a password, so I couldn't read it.") from None
    if one.words >= 0:
        sources(one)
    return one


def parse(raw: bytes):
    from lxml import etree
    return etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False))


def styles(z: zipfile.ZipFile) -> dict:
    """Each style of the document: is it a heading (1 to 9), or a line of the table of contents (-1 and lower)?"""
    out, based = {}, {}
    if "word/styles.xml" not in z.namelist():
        return out
    for s in parse(document._parts(z, ["word/styles.xml"])[0]).iter(W + "style"):
        key, name, up, level = s.get(W + "styleId"), s.find(W + "name"), s.find(W + "basedOn"), s.find(f"{W}pPr/{W}outlineLvl")
        name = (name.get(W + "val") or "").casefold() if name is not None else ""
        if m := re.fullmatch(r"(heading|toc) (\d)", name):
            out[key] = int(m[2]) * (1 if m[1] == "heading" else -1)
        elif level is not None and (level.get(W + "val") or "9").isdigit() and int(level.get(W + "val")) < 9:
            out[key] = int(level.get(W + "val")) + 1
        elif up is not None:
            based[key] = up.get(W + "val")
    for key in based:
        at, seen = key, set()
        while at in based and at not in seen:
            seen.add(at)
            at = based[at]
        if out.get(at, 0) > 0:
            out[key] = out[at]
    return out


def words_of(p) -> str:
    """The words of one paragraph as you see them: without what was taken out, and without those of a box that hangs on it."""
    out = []
    for n in p.iter(W + "t", W + "tab", W + "br", W + "noBreakHyphen"):
        up = n.getparent()
        while up is not None and up.tag not in (W + "p", W + "moveFrom", W + "del", FALLBACK):
            up = up.getparent()
        if up is p:
            out.append(n.text or "" if n.tag == W + "t" else "-" if n.tag == W + "noBreakHyphen" else "\t" if n.tag == W + "tab" else "\n")
    return "".join(out).strip()


def word(one: Paper) -> None:
    with zipfile.ZipFile(one.path) as z:
        names, looks = z.namelist(), styles(z)
        root = parse(document._parts(z, ["word/document.xml"])[0])
        foot = [parse(x) for x in document._parts(z, [n for n in ("word/footnotes.xml", "word/endnotes.xml") if n in names])]
        said = parse(document._parts(z, ["word/comments.xml"])[0]) if "word/comments.xml" in names else None
    one.notes = sum(len(words_of(p).split()) for f in foot for p in f.iter(W + "p"))
    lines = []  # (its level, its words, is there something to see in it, the paragraph itself)
    for p in root.iter(W + "p"):
        if next(p.iterancestors(FALLBACK), None) is not None:
            continue
        style, own = p.find(f"{W}pPr/{W}pStyle"), p.find(f"{W}pPr/{W}outlineLvl")
        level = looks.get(style.get(W + "val"), 0) if style is not None else 0
        if own is not None and (own.get(W + "val") or "").isdigit():
            level = int(own.get(W + "val")) + 1 if int(own.get(W + "val")) < 9 else 0
        lines.append((level, words_of(p), next(p.iter(*SEEN), None) is not None, p))
    one.parts = [words for _, words, _, _ in lines if words]
    one.text = "\n".join(one.parts)
    one.words = sum(len(words.split()) for _, words, _, _ in lines)
    if n := sum(len(words.split()) for level, words, _, _ in lines if level < 0):
        one.apart["the table of contents"] = n
    comments(one, said, root, lines)
    tracked(one, root)
    headings(one, lines)
    contents(one, root, lines)
    yellow = []
    for r in root.iter(W + "r"):
        if (h := r.find(f"{W}rPr/{W}highlight")) is not None and h.get(W + "val") != "none" and (words := "".join(t.text or "" for t in r.iter(W + "t")).strip()):
            if yellow and yellow[-1][0] is r.getparent() and r.getprevious() is yellow[-1][2]:
                yellow[-1] = (yellow[-1][0], f"{yellow[-1][1]} {words}", r)
            else:
                yellow.append((r.getparent(), words, r))
    if yellow:
        one.found.append(Row("unsure", f"{len(yellow)} highlighted part{'s' * (len(yellow) > 1)}", "Marked in colour. Is that on purpose? " + named([y[1] for y in yellow]), [y[1] for y in yellow]))


def named(words: list, most: int = MANY) -> str:
    some = [f"“{cut(w)}”" for w in words[:most]]
    return ", ".join(some) + (f" and {len(words) - most} more" if len(words) > most else "") + "."


def cut(words: str, most: int = 70) -> str:
    words = " ".join(words.split())
    return words if len(words) <= most else words[:most - 1].rsplit(" ", 1)[0] + "…"


def comments(one: Paper, said, root, lines) -> None:
    all_ = list(said.iter(W + "comment")) if said is not None else []
    there = {r.get(W + "id") for r in root.iter(W + "commentReference")}
    all_ = [c for c in all_ if c.get(W + "id") in there]
    if not all_:
        return one.clean.append("comments")
    on: dict = {}
    busy: set = set()
    for n in root.iter(W + "commentRangeStart", W + "commentRangeEnd", W + "t"):
        if n.tag == W + "t":
            for key in busy:
                on[key] = on.get(key, "") + (n.text or "")
        else:
            (busy.add if n.tag.endswith("Start") else busy.discard)(n.get(W + "id"))
    texts = [cut(" ".join(words_of(p) for p in c.iter(W + "p")), 90) for c in all_]
    who = list(dict.fromkeys(filter(None, (c.get(W + "author") for c in all_))))
    one.found.append(Row("missing", f"{len(all_)} comment{'s' * (len(all_) > 1)} still in it", (f"From {', '.join(who[:3])}: " if who else "") + named(texts), [w for c in all_ if (w := on.get(c.get(W + "id"), "").strip())]))


def tracked(one: Paper, root) -> None:
    put_in, out, places = 0, 0, []
    for n in root.iter(W + "ins", W + "del", W + "moveTo", W + "moveFrom"):
        words = "".join(t.text or "" for t in n.iter(W + "t", W + "delText")).strip()
        if n.getparent().tag == W + "rPr" or not words:
            continue
        new = n.tag in (W + "ins", W + "moveTo")
        put_in, out = put_in + new, out + (not new)
        if new and n.tag == W + "ins":
            places.append(words)
    if not (put_in or out):
        return one.clean.append("tracked changes")
    parts = [f"{put_in} put in" if put_in else "", f"{out} taken out" if out else ""]
    one.found.append(Row("missing", f"{put_in + out} tracked change{'s' * (put_in + out > 1)} still in it", f"{' and '.join(filter(None, parts))}. Accept or refuse them in Word, under Review.", places))


def headings(one: Paper, lines) -> None:
    bare, empty = [], 0
    for i, (level, words, seen, p) in enumerate(lines):
        if level < 1:
            continue
        if not words:
            empty += not seen
            continue
        nothing = next_table(p) is None
        for deeper, more, pic, q in lines[i + 1:]:
            if deeper > 0 and more:
                nothing = nothing and deeper <= level
                break
            if more or pic:
                nothing = False
                break
        if nothing:
            bare.append(words)
    if bare:
        one.found.append(Row("missing", f"{len(bare)} heading{'s' * (len(bare) > 1)} with nothing under {'them' if len(bare) > 1 else 'it'}", named(bare), bare))
    if empty:
        one.found.append(Row("unsure", f"{empty} empty line{'s' * (empty > 1)} that count{'s' * (empty == 1)} as a heading", "You don't see them, but they can turn up as a gap in the table of contents. Give those lines the style Normal."))
    if not bare and not empty and any(level > 0 for level, *_ in lines):
        one.clean.append("empty headings")


def next_table(p):
    """A table right under a heading counts as something, also when it has no words."""
    n = p.getnext()
    return n if n is not None and n.tag == W + "tbl" else None


def contents(one: Paper, root, lines) -> None:
    """Does the table of contents say what the headings say? Its page numbers only Word itself knows."""
    code = next((t.text for t in root.iter(W + "instrText") if re.match(r"\s*TOC\b", t.text or "")), "")
    told = [(level, words) for level, words, _, _ in lines if level < 0 and words]
    if not told:
        if code:
            one.found.append(Row("missing", "The table of contents is empty", "Click in it in Word and press F9."))
        return
    low, high = map(int, m.groups()) if (m := re.search(r'\\o\s*"(\d)-(\d)"', code)) else (1, max(-level for level, _ in told))
    if re.search(r"\\[cft]\b", code):  # a list of figures, or one with styles of its own
        return
    flat = lambda words: re.sub(r"\W+", "", re.sub(r"^(?:\d+(?:\.\d+)*\.?|[IVX]+\.|Chapter \d+:?)\s+", "", words)).casefold()
    bare = lambda words: re.sub(r"[\s.…]*\d+$", "", words) if "\t" not in words else "\t".join(p for i, p in enumerate(parts) if not (i == len(parts) - 1 and re.fullmatch(r"[\divxlc]+", p, re.I)) and not (i == 0 and len(parts) > 2 and re.fullmatch(r"[\dA-Z]+(?:\.\d+)*\.?", p))) if (parts := words.split("\t")) else words
    listed = [bare(words) for _, words in told]
    real = [words for level, words, _, _ in lines if low <= level <= high and words]
    has, is_ = {flat(w) for w in listed}, {flat(w) for w in real}
    lost, old = [w for w in real if flat(w) not in has], [w for w in listed if flat(w) not in is_ and flat(w)]
    if not lost and not old:
        return one.clean.append("the table of contents")
    why = "\n".join(filter(None, (lost and f"Not in it: {named(lost)}", old and f"In it, but no heading any more: {named(old)}", "Click in it in Word and press F9.")))
    one.found.append(Row("missing", "The table of contents is out of date", why, lost + old))


def slides(one: Paper) -> None:
    with zipfile.ZipFile(one.path) as z:
        names = z.namelist()
        found = sorted((int(m[1]), n) for n in names if (m := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", n)))
        roots = [parse(x) for x in document._parts(z, [n for _, n in found])]
        spoken = [parse(x) for x in document._parts(z, [n for n in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)])]
        said = [n for n in names if re.fullmatch(r"ppt/comments/[^/]+\.xml", n)]
        remarks = sum(len([c for c in parse(x) if isinstance(c.tag, str)]) for x in document._parts(z, said))
        order = parse(document._parts(z, ["ppt/presentation.xml"])[0]) if "ppt/presentation.xml" in names else None
        ties = parse(document._parts(z, ["ppt/_rels/presentation.xml.rels"])[0]) if "ppt/_rels/presentation.xml.rels" in names else None
    if order is not None and ties is not None:  # the number of the file is not the number of the slide
        to = {t.get("Id"): "ppt/" + (t.get("Target") or "").lstrip("/").removeprefix("ppt/") for t in ties}
        want = [to.get(s.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")) for s in order.iter(P + "sldId")]
        by = {n: r for (_, n), r in zip(found, roots)}
        roots = [by[n] for n in want if n in by] or roots
    lines = lambda root: ["".join(t.text or "" for t in p.iter(A + "t")).strip() for p in root.iter(A + "p")]
    one.parts = [w for r in roots for w in lines(r) if w]
    one.text, one.pages, one.unit = "\n".join(one.parts), len(roots), "slides"
    one.words = sum(len(w.split()) for w in one.parts)
    empty = [n for n, r in enumerate(roots, 1) if any(s.find(f"{P}nvSpPr/{P}nvPr/{P}ph") is not None and (s.find(f"{P}nvSpPr/{P}nvPr/{P}ph").get("type") or "body") in ("title", "ctrTitle", "subTitle", "body") and not "".join(t.text or "" for t in s.iter(A + "t")).strip() for s in r.iter(P + "sp"))]
    hidden = [n for n, r in enumerate(roots, 1) if r.get("show") == "0"]
    talk = sum(bool("".join(t.text or "" for s in r.iter(P + "sp") if (ph := s.find(f"{P}nvSpPr/{P}nvPr/{P}ph")) is not None and ph.get("type") == "body" for t in s.iter(A + "t")).strip()) for r in spoken)
    on = lambda all_: f"On slide {', '.join(map(str, all_[:8]))}{' and more' if len(all_) > 8 else ''}."
    if remarks:
        one.found.append(Row("missing", f"{remarks} comment{'s' * (remarks > 1)} still in it", "Under Review in PowerPoint."))
    else:
        one.clean.append("comments")
    if empty:
        one.found.append(Row("unsure", f"{len(empty)} slide{'s' * (len(empty) > 1)} with an empty text box", f"{on(empty)} You only see it while you edit."))
    if hidden:
        one.found.append(Row("unsure", f"{len(hidden)} hidden slide{'s' * (len(hidden) > 1)}", f"{on(hidden)} Whoever gets the file can see them."))
    if talk:
        one.found.append(Row("unsure", f"Speaker notes on {talk} slide{'s' * (talk > 1)}", "They go along with the file. Fine, if you know that."))


def pdf(one: Paper, going) -> None:
    from pypdf.errors import PyPdfError
    reader = files.open_pdf(one.path)
    one.pages, one.unit, one.words = len(reader.pages), "pages", 0
    remarks, empty, seen = [], [], 0
    for n, page in enumerate(reader.pages, 1):
        if not going() or n > 400:
            break
        try:
            words = (page.extract_text() or "").strip()
            drawn = page.get_contents() if not words else None
            pictures = drawn is not None and bool(DRAWS.search(drawn.get_data()))
            for a in page.get("/Annots") or []:
                a = a.get_object()
                if a.get("/Subtype") in ("/Text", "/Highlight", "/FreeText", "/Ink", "/Underline", "/StrikeOut", "/Squiggly", "/Stamp"):
                    remarks.append((n, str(a.get("/Contents") or "").strip()))
        except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError):  # one page that pypdf can't take apart
            continue
        one.parts += [w.strip() for w in words.split("\n") if w.strip()]
        one.words += len(words.split())
        seen += bool(words)
        if not words and not pictures:
            empty.append(n)
    one.text = "\n".join(one.parts)
    if not seen:
        one.words = -1
        one.found.append(Row("unsure", "There are no words in it, only pictures", "It looks like a scan. I can't count or search it, and nor can whoever gets it."))
    if remarks:
        texts = [w for _, w in remarks if w]
        one.found.append(Row("missing", f"{len(remarks)} note{'s' * (len(remarks) > 1)} or mark{'s' * (len(remarks) > 1)} still in it", f"On page {', '.join(map(str, list(dict.fromkeys(n for n, _ in remarks))[:8]))}." + (f" {named(texts)}" if texts else "")))
    else:
        one.clean.append("notes or marks")
    if empty and seen:
        one.found.append(Row("unsure", f"{len(empty)} empty page{'s' * (len(empty) > 1)}", f"Page {', '.join(map(str, empty[:8]))}."))


def sources(one: Paper) -> None:
    """How many of the words are in the list of sources: most limits don't count those."""
    at = next((i for i in range(len(one.parts) - 1, -1, -1) if REFERENCES.fullmatch(one.parts[i])), -1)
    if at < max(1, len(one.parts) * .3):
        return
    end = next((i for i in range(at + 1, len(one.parts)) if re.match(r"(?:appendix|appendices|annex|bijlagen?)\b", one.parts[i], re.I) and len(one.parts[i].split()) < 9), len(one.parts))
    if n := sum(len(p.split()) for p in one.parts[at:end]):
        one.apart["the list of sources"] = n


# --- the checklist ------------------------------------------------------------------------------------------------------------
def left_over(one: Paper) -> list[Row]:
    """What stands in the text that nobody means to hand in."""
    out, code = [], one.kind in document.PLAIN and one.kind not in WRITTEN
    for name, rule, sure in LEFT:
        hits = [(p, m) for p in one.parts for m in rule.finditer(p)]
        if code and name != "TODO":
            continue
        if hits:
            places = [round_it(p, m) for p, m in hits]
            out.append(Row("missing" if sure else "unsure", f"{name}{f', {len(hits)} times' if len(hits) > 1 else ' still in it' if sure else ''}", named(places), places))
    if code or one.kind == ".tex":
        return out
    fill, odd = [], []
    for p in one.parts:
        for m in BRACKETS.finditer(p):
            words = (m[1] or m[2]).strip()
            if m[2]:
                fill.append(round_it(p, m))
            elif p[m.end():m.end() + 1] == "(" or m.start() and p[m.start() - 1].isalpha() or p[m.end():m.end() + 1].isalpha() or FINE.fullmatch(words):  # a link, a letter put right in a quote, a source
                continue
            elif TO_FILL.search(words):
                fill.append(round_it(p, m))
            elif len(words.split()) > 1 or words[0].isupper():
                odd.append(round_it(p, m))
    if fill:
        out.append(Row("missing", f"{len(fill)} place{'s' * (len(fill) > 1)} still to fill in", named(fill), fill))
    if odd:
        out.append(Row("unsure", f"Words between [brackets]{f', {len(odd)} times' if len(odd) > 1 else ''}", f"{named(odd)} Do they belong there?", odd))
    return out


def round_it(part: str, m, each: int = 6) -> str:
    """The found words with some of those round them, out of one line: enough to find them again."""
    before, after = part[:m.start()].split(" "), part[m.end():].split(" ")
    return " ".join((" ".join(before[-each:]) + m[0] + " ".join(after[:each])).split())


def number(n: float) -> str:
    return f"{n:,.0f}"


def by_limits(one: Paper, want: Limits) -> list[Row]:
    out = []
    for unit, low, high, about in want.counts:
        have = one.words if unit == "words" else one.pages if one.unit == unit else -1
        asks = f"About {number(low)} {unit}" if about else f"{number(low)} to {number(high)} {unit}" if low and high and low != high else f"Exactly {number(low)} {unit}" if low == high else f"At most {number(high)} {unit}" if high else f"At least {number(low)} {unit}"
        if have < 0:
            out.append(Row("unsure", asks, "I can't count them in this file." if unit == "words" or one.kind != ".docx" else "Only Word itself knows how many pages it takes: it stands at the bottom left there."))
            continue
        fits = lambda n: (low * .9 <= n <= high * 1.1) if about else (not low or n >= low) and (not high or n <= high)
        less = {n: have - k for n, k in one.apart.items()} if unit == "words" else {}
        bare = have - sum(one.apart.values()) if unit == "words" else have
        why = "" if fits(have) else f"That is {number(have - high)} too many." if high and have > high else f"That is {number(low - have)} too few."
        state = "met" if fits(have) else "missing"
        if unit == "words" and bare != have and fits(bare) != fits(have) and not (about and fits(have)):
            state, why = "unsure", f"{why} Without {' and '.join(less)} it has {number(bare)}. Do those count?".strip()
        elif unit == "words" and one.notes and state == "met" and not fits(have + one.notes):
            state, why = "unsure", f"{why} With the footnotes it has {number(have + one.notes)}. Do those count?".strip()
        out.append(Row(state, f"{asks}: it has {number(have)}", why))
    if want.bytes:
        out.append(Row("met" if one.size <= want.bytes else "missing", f"At most {files.size(want.bytes)}: it is {files.size(one.size)}"))
    if want.kinds:
        ok = one.kind in want.kinds
        out.append(Row("met" if ok else "missing", f"A {KIND[want.kinds[0]]} file" + ("" if ok else f": this is {KIND.get(one.kind, one.kind.lstrip('.').upper() or 'something else')}"), "" if ok or want.kinds[0] != ".pdf" or one.kind not in (".docx", ".pptx") else "Say “make a PDF of this” when the rest is right."))
    if want.name:
        plain = lambda n: re.sub(r"\W|_", "", os.path.splitext(n)[0] if n.casefold().endswith(one.kind) else n).casefold()
        ok = plain(want.name) == plain(os.path.basename(one.path))
        out.append(Row("met" if ok else "missing", f"Called “{want.name}”", "" if ok else f"It is called “{os.path.basename(one.path)}”."))
    return out


def rows(one: Paper, want: Limits) -> list[Row]:
    """All of it, what needs you first."""
    stem = os.path.splitext(os.path.basename(one.path))[0]
    asked = by_limits(one, want)
    left, clean = left_over(one), [c for c in one.clean if c != "the table of contents"]
    out = [*asked, *left, *one.found]
    if not want.name:
        why = next((why for rule, why in ODD_NAME if rule.fullmatch(stem)), "")
        if why:
            out.append(Row("unsure", f"Its name: “{os.path.basename(one.path)}”", why))
    if not left and one.parts:
        clean.insert(0, "TODO or places to fill in")
    if clean:
        out.append(Row("met", f"No {', '.join(clean[:-1])}{' and no ' if len(clean) > 1 else ''}{clean[-1]}"))
    if "the table of contents" in one.clean:
        out.append(Row("met", "The table of contents has all the headings", "Its page numbers I can't check: press F9 in it to be sure."))
    if not any(c[0] == "words" for c in want.counts) and one.words >= 0:
        less = [f"{number(n)} of them in {name}" for name, n in one.apart.items()] + ([f"{number(one.notes)} more in footnotes"] if one.notes else [])
        out.append(Row("met", f"{number(one.words)} words", ", ".join(less).capitalize() + "." if less else ""))
    facts = [KIND.get(one.kind, one.kind.lstrip(".").upper()) + " file", files.size(one.size)] + ([f"{one.pages} {one.unit if one.pages != 1 else one.unit[:-1]}"] if one.unit else [])
    out.append(Row("met", ", ".join(facts), ""))
    order = {"missing": 0, "unsure": 1, "met": 2}
    return sorted(out, key=lambda r: order[r.state])


def title(all_: list[Row]) -> str:
    bad, odd = sum(r.state == "missing" for r in all_), sum(r.state == "unsure" for r in all_)
    if bad:
        return f"Not yet: {bad} thing{'s' * (bad > 1)} to fix"
    return f"{odd} thing{'s' * (odd > 1)} to look at first" if odd else "I found nothing in the way"


class HandIn(Part):
    """Part of Skills."""

    def do_handin(self, ask, said: str) -> None:
        want = limits(ask.what or "")

        def go(things):
            it = things[0]

            def work(job):
                if it.get("folder"):
                    raise Trouble("That is a folder", "Give me the file itself.")
                one = look(it["path"], lambda: job.going)
                return one, rows(one, want)
            self.jobs.go(f"Checking {it['name']}", work, lambda m, got: self.tell_handin(m, it, *got, want, said), said, pic=it)
        self.skills.meant.meant(ask, said, go, files=True, title="Which file shall I check?")

    def tell_handin(self, m, it: dict, one: Paper, all_: list, want: Limits, said: str) -> None:
        self.talk.this = it
        note = [f"What you see in Word can be newer: I checked it as it was saved at {time.strftime('%H:%M', time.localtime(one.saved))}." if one.open else "",
                "I can't look inside this kind of file." if not one.parts and one.kind not in (".pdf", ".docx", ".pptx") else "I looked at the form, not at what it says."]
        shape = shapes.Check(title(all_), [(r.state, r.what, r.why) for r in all_], " ".join(filter(None, note)))
        shape.LOOK = {"missing": (shapes.NO, "to fix"), "unsure": (shapes.WARN, "to look at"), "met": (shapes.OK, "fine")}
        shape.pick = lambda i: self.show_in_file(m, it, all_[i].places if i is not None else [])
        self.skills.recall.had(self.skills.recall.dealt(), said or f"Is {it['name']} ready to hand in?", f"{shape.title}. {shape.words()}", on=it)
        acts = [("Check it against the brief", lambda m: self.skills.against.hold_against(it, said))] if one.parts else []
        first = next((r for r in all_ if r.places), None)
        if first and self.skills.spot.opens(it) and not self.is_shown(it):
            acts.insert(0, ("Show me in the file", lambda m: self.skills.spot.open_and_mark(it, m, wants(next((all_[i].places for i in [shape.open] if i >= 0 and all_[i].places), first.places)))))
        acts += [("Look again", lambda m: (m.put(), self.handin_again(it, want, said)))] if any(r.state != "met" for r in all_) else []
        m.say(shape.title, "", acts, said=said, reply=True, mood="done" if all(r.state == "met" for r in all_) else "read", seconds=1.6, shape=shape)

    def handin_again(self, it: dict, want: Limits, said: str) -> None:
        def work(job):
            one = look(it["path"], lambda: job.going)
            return one, rows(one, want)
        self.jobs.go(f"Checking {it['name']}", work, lambda m, got: self.tell_handin(m, it, *got, want, said), said, pic=it)

    def is_shown(self, it: dict) -> bool:
        """Is that file what you see in the window in front?"""
        from spot import plain
        hwnd, stem = self.skills.in_front(), plain(os.path.splitext(it["name"])[0])
        return bool(hwnd and stem and stem in plain(windows.about(hwnd, False)["title"]))

    def show_in_file(self, m, it: dict, places: list) -> None:
        """You clicked a row: the words it is about stand out in the document, when that is in front of you."""
        if places and self.is_shown(it):
            self.skills.spot.point_at(m, self.skills.in_front(), wants(places), go=0)
            self.talk.act("point", 1)
        elif self.skills.spot.pointing and self.skills.spot.pointing.m is m:
            self.skills.spot.stop_pointing()


def wants(places: list) -> dict:
    return {i: Want("words", p) for i, p in enumerate(dict.fromkeys(cut(p, 300).rstrip("…") for p in places[:12]))}
