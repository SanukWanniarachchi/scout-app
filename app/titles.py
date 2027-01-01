"""The title that stands in a file: the large words on its first page, the heading of a document, the first slide. Found on this PC."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import document
import keep

LONGEST = 90
EMPTY = re.compile(r"^(?:untitled|document\d*|presentation\d*|slide \d+|title|powerpoint presentation|microsoft (?:word|powerpoint|excel)\b.*|.*\.(?:docx?|pptx?|xlsx?|pdf|indd|tex|dvi)|page \d+|contents|table of contents|abstract|\W*)$", re.I)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


def says(text: str) -> str:
    """As one line, or nothing when it says nothing."""
    text = " ".join(str(text or "").replace("\x00", "").replace("\ufffe", "-").split()).strip(" .,:;-–—_|*#")
    letters = sum(c.isalpha() for c in text)
    return "" if EMPTY.match(text) or letters < 4 or letters < len(text) / 2.5 else text


def short(text: str, most: int = LONGEST) -> str:
    """Not longer than a name should be, and cut between two words."""
    if len(text) <= most:
        return text
    first = re.split(r"(?<=\w)[:.?!] | [–—|] ", text)[0]
    return first if 12 < len(first) <= most else text[:most].rsplit(" ", 1)[0].rstrip(" ,;:-")


def title(path: str) -> str:
    """Empty: it has none that can be found. Trouble: it can't be read."""
    path, end = Path(path), Path(path).suffix.casefold()
    try:
        got = {".pdf": of_pdf, ".docx": of_word, ".pptx": of_slides}.get(end, of_text if end in document.PLAIN else lambda _: "")(path)
    except (zipfile.BadZipFile, KeyError, SyntaxError, ValueError):
        raise document.UnreadableFile(f"{path.name} looks damaged or locked with a password, so I couldn't read it.") from None
    return short(got)


def of_pdf(path: Path) -> str:
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError:
        raise document.UnreadableFile(f"{path.name} is locked or damaged.") from None
    try:
        for n in range(min(2, len(doc))):
            page = doc[n]
            words = page.get_textpage()
            try:
                if got := large(words, page.get_height()):
                    return got
            finally:
                words.close(), page.close()
        meta = says(doc.get_metadata_value("Title"))
        return meta if len(meta.split()) > 1 else ""
    finally:
        doc.close()


def large(words, high: float) -> str:
    """The largest lines on that page, when they stand out."""
    text = words.get_text_range(0, min(words.count_chars(), 3500), errors="ignore")
    lines, at = [], 0  # (the words, how high its letters are, how far from the top)
    count = words.count_chars()
    for line in re.split(r"(\r\n|\r|\n)", text):
        if line.strip():
            sizes, low = [], []
            for i in range(at, min(at + len(line), count)):
                if i < at + 60 and text[i:i + 1].strip():
                    a, b, c, d = words.get_charbox(i, loose=True)
                    sizes.append(d - b), low.append(b)
            if sizes:
                sizes.sort()
                lines.append((" ".join(line.split()), sizes[len(sizes) // 2], high - max(low)))
        at += len(line)
    good = [(i, l) for i, l in enumerate(lines) if says(l[0]) and l[2] < high * .75 and not re.match(r"arxiv:", l[0], re.I)]
    if not good:
        return ""
    every = sorted(size for words_, size, _ in lines for _ in range(1 + len(words_) // 10))
    usual, best = every[len(every) // 2], max(l[1] for _, l in good)
    if len(lines) > 4 and best < usual * 1.15:
        return ""
    first = next(i for i, l in good if l[1] > best * .93)
    out = [lines[first][0]]
    for l in lines[first + 1:first + 4]:
        if not best * .93 < l[1] < best * 1.08 or len(" ".join(out)) > 110:
            break
        out.append(l[0])
    return says(" ".join(out)) if len(lines) > 1 or len(out[0]) < 160 else ""


def xml(archive: zipfile.ZipFile, name: str):
    from lxml import etree
    if archive.getinfo(name).file_size > document.MAX_XML_BYTES:
        raise ValueError("too large")
    return etree.fromstring(archive.read(name), etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False))


def core(archive: zipfile.ZipFile) -> str:
    try:
        return says(next((e.text for e in xml(archive, "docProps/core.xml").iter("{http://purl.org/dc/elements/1.1/}title")), ""))
    except KeyError:
        return ""


def of_word(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        seen, n = "", 0
        for one in xml(archive, "word/document.xml").iter(f"{W}p"):
            words = says("".join(t.text or "" for t in one.iter(f"{W}t")))
            style = next((s.get(f"{W}val", "") for s in one.iter(f"{W}pStyle")), "").casefold()
            if words and re.match(r"title|heading1|kop1|titel", style):
                return words
            if words and not seen and len(words) < 110 and n < 3:
                sizes = [int(s.get(f"{W}val", "0")) for s in one.iter(f"{W}sz") if s.get(f"{W}val", "").isdigit()]
                bold = any(b.get(f"{W}val", "1") not in ("0", "false") for b in one.iter(f"{W}b"))
                seen = words if bold or sizes and max(sizes) >= 28 else ""
            n += bool(words)
            if n > 40:
                break
        return seen or core(archive)


def of_slides(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        numbers = sorted(int(m[1]) for name in archive.namelist() if (m := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name)))
        for n in numbers[:2]:
            for shape in xml(archive, f"ppt/slides/slide{n}.xml").iter(f"{P}sp"):
                kind = next((k.get("type", "") for k in shape.iter(f"{P}ph")), None)
                words = says(" ".join("".join(t.text or "" for t in one.iter(f"{A}t")) for one in shape.iter(f"{A}p")))
                if kind in ("title", "ctrTitle") and words:
                    return words
        return core(archive)


def of_text(path: Path) -> str:
    text, end = document._plain(path)[:20_000], path.suffix.casefold()
    if end in (".html", ".htm"):
        m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S) or re.search(r"<h1[^>]*>(.*?)</h1>", text, re.I | re.S)
        import html
        return says(html.unescape(re.sub(r"<[^>]+>", " ", m[1]))) if m else ""
    if end == ".ipynb":
        try:
            text = "".join(next(c["source"] for c in json.loads(document._plain(path))["cells"] if c["cell_type"] == "markdown"))
        except (ValueError, KeyError, StopIteration, TypeError):
            return ""
    if m := re.search(r"^#{1,2} +(.+)$", text, re.M):
        return says(m[1])
    if end not in (".txt", ".md", ".rst", ".log"):
        return ""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return says(lines[0]) if lines and len(lines[0]) < 90 and not lines[0].endswith((".", ",", ";")) and len(lines) > 1 else ""


def as_name(words: str) -> str:
    """As the name of a file: signs that Windows doesn't take become others."""
    words = re.sub(r"\s*[:|]\s+", " - ", words.replace("?", "").replace('"', "'"))
    return keep.clean(" ".join(re.sub(r"[/\\]", "-", words).split()))
