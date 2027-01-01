"""What stands in a spreadsheet (.xlsx, .xlsm) or a file of LibreOffice, straight from the file: nothing is run, and no Excel is needed. The answer of a formula is the one that was saved last."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime, timedelta

MOST_ROWS, MOST_CELLS = 20_000, 400_000
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
DAYS = {14, 15, 16, 17, 22, 27, 28, 29, 30, 31, 36, 50, 51, 52, 53, 54, 55, 56, 57, 58}
TIMES = {18, 19, 20, 21, 45, 46, 47}


def tree(xml: bytes):
    from lxml import etree
    return etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False))


def one_by_one(xml: bytes, tag: str):
    """The same, but only one row at a time is in memory: all of a large sheet took 190 MB."""
    from lxml import etree
    for _, one in etree.iterparse(io.BytesIO(xml), tag=tag, resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False):
        yield one
        one.clear()
        while one.getprevious() is not None:
            del one.getparent()[0]


def of_excel(archive: zipfile.ZipFile, read) -> list[tuple[str, list[list[str]]]]:
    """(the name of the sheet, its rows) for each. read(names) gives those parts, and refuses what is too large."""
    names = set(archive.namelist())
    book = tree(read(["xl/workbook.xml"])[0])
    links = {r.get("Id"): r.get("Target") for r in tree(read(["xl/_rels/workbook.xml.rels"])[0])}
    words = [part(si) for si in tree(read(["xl/sharedStrings.xml"])[0]).iter(MAIN + "si")] if "xl/sharedStrings.xml" in names else []
    looks = styles(tree(read(["xl/styles.xml"])[0])) if "xl/styles.xml" in names else []
    from_1904 = next((p.get("date1904") in ("1", "true") for p in book.iter(MAIN + "workbookPr")), False)
    out, left = [], MOST_CELLS
    for one in book.iter(MAIN + "sheet"):
        target = (links.get(one.get(LINK)) or "").lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        if path not in names or "worksheets/" not in path:  # a sheet that is only a chart
            continue
        rows = []
        for row in one_by_one(read([path])[0], MAIN + "row"):
            cells: list[str] = []
            for c in row.iter(MAIN + "c"):
                n = column(c.get("r") or "", len(cells))
                if n > 700:
                    break
                cells += [""] * (n - len(cells)) + [value(c, words, looks, from_1904)]
            while cells and not cells[-1]:
                cells.pop()
            left -= len(cells)
            if len(rows) >= MOST_ROWS or left < 0:
                break
            if cells:
                rows.append(cells)
        out.append((one.get("name") or "Sheet", rows))
    return out


def part(si) -> str:
    return "".join(t.text or "" for t in si.iter(MAIN + "t") if t.getparent().tag != MAIN + "rPh").strip()  # not how a Japanese word is said


def column(ref: str, otherwise: int) -> int:
    letters = re.match(r"[A-Z]+", ref)
    if not letters:
        return otherwise
    n = 0
    for x in letters[0]:
        n = n * 26 + ord(x) - 64
    return max(otherwise, n - 1)


def styles(root) -> list[str]:
    """For each look of a cell whether its number is a day, a time or a part of a hundred."""
    own = {int(f.get("numFmtId")): f.get("formatCode") or "" for f in root.iter(MAIN + "numFmt")}
    out = []
    for xf in next(root.iter(MAIN + "cellXfs"), ()):
        n = int(xf.get("numFmtId") or 0)
        code = re.sub(r'"[^"]*"|\\.|\[(?!h|m|s)[^\]]*\]', "", own.get(n, ""), flags=re.I).lower().split(";")[0]
        day = n in DAYS or bool(re.search(r"[yd]", code)) or "mmm" in code
        time_ = n in TIMES or n == 22 or bool(re.search(r"[hs]", code))
        out.append("day time" if day and time_ else "day" if day else "time" if time_ else "%" if n in (9, 10) or "%" in code else "")
    return out


def value(c, words: list, looks: list, from_1904: bool) -> str:
    kind, v = c.get("t"), c.find(MAIN + "v")
    if kind == "inlineStr":
        return part(c)
    raw = (v.text or "").strip() if v is not None else ""
    if kind == "s":
        return words[int(raw)] if raw.isdigit() and int(raw) < len(words) else ""
    if kind == "b":
        return {"1": "TRUE", "0": "FALSE"}.get(raw, raw)
    if kind in ("str", "e", "d") or not raw:
        return raw
    try:
        number, look = float(raw), looks[int(c.get("s") or 0)] if int(c.get("s") or 0) < len(looks) else ""
    except ValueError:
        return raw
    try:
        if "day" in look or look == "time":
            at = (datetime(1904, 1, 1) if from_1904 else datetime(1899, 12, 30)) + timedelta(seconds=round(number * 86400))
            if look == "time":
                hours = number * 24
                return f"{int(hours)}:{round(hours % 1 * 60):02}" if hours >= 24 else f"{at:%H:%M}"
            return f"{at:%Y-%m-%d %H:%M}" if look == "day time" and number % 1 else f"{at:%Y-%m-%d}"
    except OverflowError:
        return raw
    if look == "%":
        return f"{number * 100:.10g}%"
    return f"{number:.12g}" if abs(number) < 1e15 else raw


def of_open(archive: zipfile.ZipFile, read) -> tuple[list, list]:
    """A file of LibreOffice or Google: (its sheets, its lines)."""
    root = tree(read(["content.xml"])[0])
    text, table = ("{urn:oasis:names:tc:opendocument:xmlns:%s:1.0}" % n for n in ("text", "table"))
    say = lambda el: "".join(el.itertext()).strip()
    if next(root.iter("{urn:oasis:names:tc:opendocument:xmlns:office:1.0}spreadsheet"), None) is None:
        return [], [line for p in root.iter(text + "p", text + "h") if (line := say(p))]
    out = []
    for one in root.iter(table + "table"):
        rows = []
        for row in one.iter(table + "table-row"):
            cells = []
            for c in row.iter(table + "table-cell", table + "covered-table-cell"):
                words = " ".join(filter(None, map(say, c.iter(text + "p"))))
                cells += [words] * min(int(c.get(table + "number-columns-repeated") or 1), 1 if not words and len(cells) > 60 else 60)
            while cells and not cells[-1]:
                cells.pop()
            if cells:
                rows.append(cells)
            if len(rows) >= MOST_ROWS:
                break
        out.append((one.get(table + "name") or "Sheet", rows))
    return out, []
