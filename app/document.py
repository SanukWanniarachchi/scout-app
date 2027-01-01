"""Read one checked local file for a question about it: its words, or its pages as pictures.

Reads only. Nothing inside a file is ever run, followed or opened from here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import io
from pathlib import Path
import re
import zipfile

from jobs import Trouble

PICTURES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".jfif", ".avif", ".ico"})
SHEETS, OPEN_OFFICE = frozenset({".xlsx", ".xlsm"}), frozenset({".ods", ".odt", ".odp"})
OFFICE = {".docx": "Word", ".pptx": "PowerPoint"}
PLAIN = frozenset({
    ".txt", ".md", ".csv", ".tsv", ".log", ".json", ".xml", ".html", ".htm", ".css", ".yaml", ".yml", ".srt",
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".cs", ".go", ".rs", ".php", ".rb",
    ".kt", ".swift", ".sql", ".sh", ".ps1", ".bat", ".tex",
})
OLD_OFFICE = {".doc": ".docx", ".ppt": ".pptx", ".xls": ".xlsx", ".xlsb": ".xlsx", ".rtf": ".docx"}
READABLE = frozenset({".pdf", ".ipynb", *PICTURES, *OFFICE, *SHEETS, *OPEN_OFFICE, *OLD_OFFICE, *PLAIN})
KEYS = re.compile(r"(?i)^(?:\.env.*|id_(?:rsa|dsa|ecdsa|ed25519).*|\.netrc|\.git-credentials|.*\.(?:env|pem|key|ppk|pfx|p12|kdbx?|ovpn|keystore|jks))$")  # files that hold keys or passwords

MAX_PICTURE_PAGES = 10
PICTURE_SIDE = 1568  # larger is shrunk by the model anyway, and only costs time
MAX_PLAIN_BYTES = 5_000_000
MAX_XML_BYTES = 60_000_000


class UnreadableFile(Trouble):
    """The message is plain words for the user."""


@dataclass
class DocumentContent:
    text: str = ""
    pictures: list[bytes] = field(default_factory=list)  # JPEG
    read: int = 1
    total: int = 1
    unit: str = ""  # "pages" or "slides", when parts were counted
    scanned: bool = False


def read_document(path: str | Path, active: Callable[[], bool] = lambda: True) -> DocumentContent:
    path = Path(path)
    if not path.is_file():
        raise UnreadableFile(f"{path.name} is not there any more.")
    kind = path.suffix.casefold()
    if KEYS.match(path.name):
        raise UnreadableFile(f"I leave {path.name} alone. Files like that hold keys or passwords.")
    _reach(path)
    if kind == ".pdf":
        return _pdf(path, active)
    if kind in PICTURES:
        return DocumentContent(pictures=[_picture(path)])
    try:
        if kind == ".docx":
            content = _word(path)
        elif kind == ".pptx":
            content = _slides(path)
        elif kind in SHEETS or kind in OPEN_OFFICE:
            content = _sheets(path)
        elif kind in OLD_OFFICE:
            content = _old_office(path, kind, active)
        elif kind == ".ipynb":
            content = _notebook(path)
        else:
            content = _any(path, kind)
    except (zipfile.BadZipFile, KeyError, SyntaxError):
        raise UnreadableFile(f"{path.name} looks damaged or locked with a password, so I couldn't read it.") from None
    if not content.text.strip():
        raise UnreadableFile(f"I found no words in {path.name}.")
    return content


def _reach(path: Path) -> None:
    """Can it be opened at all? A file that is only in the cloud comes down now, which can fail."""
    import moves
    try:
        with path.open("rb") as stream:
            stream.read(1)
    except OSError as e:
        if moves.in_cloud(str(path)):
            raise UnreadableFile(f"{path.name} is only in the cloud, and it doesn't come down now. Check your internet, or open it once yourself.") from None
        if isinstance(e, PermissionError):
            raise UnreadableFile(f"Windows won't let me open {path.name}. Another program holds it, or the folder is closed to me.") from None
        raise UnreadableFile(f"I couldn't open {path.name}. The disk or the network it is on doesn't answer.") from None


def _any(path: Path, kind: str) -> DocumentContent:
    """All that is text inside, whatever its ending: there are more endings than anybody can list."""
    if kind in (".gdoc", ".gsheet", ".gslides"):  # only the address of it is on this PC
        raise UnreadableFile(f"{path.name} itself is at Google. Open it, and ask me about the page.")
    try:
        return DocumentContent(text=_plain(path))
    except UnreadableFile:
        if kind in PLAIN:
            raise
        raise UnreadableFile(f"I can't read {kind or 'this kind of'} files. There are no plain words in it.") from None


def sheets_of(path: str | Path) -> list[tuple[str, list[list[str]]]]:
    """(its name, its rows) of each sheet with something in it."""
    import sheets
    with zipfile.ZipFile(path) as archive:
        read = lambda names: _parts(archive, names)
        got = sheets.of_excel(archive, read) if Path(path).suffix.casefold() in SHEETS else sheets.of_open(archive, read)[0]
    return [(name, rows) for name, rows in got if rows]


def _sheets(path: Path) -> DocumentContent:
    import sheets
    if path.suffix.casefold() not in SHEETS:
        with zipfile.ZipFile(path) as archive:
            if lines := sheets.of_open(archive, lambda names: _parts(archive, names))[1]:
                return DocumentContent(text="\n".join(lines))
    all_ = sheets_of(path)
    text = "\n\n".join(f"[Sheet {name}]\n" + "\n".join("\t".join(" ".join(c.split()) for c in row) for row in rows) for name, rows in all_)
    return DocumentContent(text=text, read=len(all_), total=len(all_), unit="sheets")


def _old_office(path: Path, kind: str, active: Callable[[], bool]) -> DocumentContent:
    """The Office on this PC makes a new one of it, only to read it."""
    import tempfile

    import files
    with tempfile.TemporaryDirectory(prefix="kettle-", ignore_cleanup_errors=True) as room:
        new = Path(room) / f"{path.stem}{OLD_OFFICE[kind] if kind != '.ppt' else '.pdf'}"
        try:
            files.by_office(str(path), new)
        except Trouble as e:
            raise UnreadableFile(f"{path.name} is in an old Office format, and Office couldn't open it for me. Save it as {OLD_OFFICE[kind]} first.") from e
        return read_document(new, active)


def _notebook(path: Path) -> DocumentContent:
    import json
    try:
        cells = json.loads(_plain(path))["cells"]
        parts = []
        for n, cell in enumerate(cells, 1):
            out = "".join("".join(o.get("text") or (o.get("data") or {}).get("text/plain") or "") for o in cell.get("outputs") or [])
            parts.append(f"[Cell {n}, {cell.get('cell_type')}]\n{''.join(cell.get('source') or '')}" + (f"\n[What it gave]\n{out[:3000]}" if out else ""))
    except (ValueError, TypeError, AttributeError):
        raise UnreadableFile(f"{path.name} looks damaged, so I couldn't read it.") from None
    return DocumentContent(text="\n\n".join(parts), read=len(parts), total=len(parts), unit="cells")


def _pdf(path: Path, active: Callable[[], bool]) -> DocumentContent:
    text, read, total, status = pdf_text(path, active)
    if status == "encrypted":
        raise UnreadableFile(f"{path.name} is locked with a password. Unlock it first.")
    if status == "ok" and text.strip():
        return DocumentContent(text=text, read=read, total=total, unit="pages")
    if status == "error":
        raise UnreadableFile(f"{path.name} has no pages I can read.")
    pictures, total = _pdf_pictures(path, active)
    return DocumentContent(pictures=pictures, read=len(pictures), total=total, unit="pages", scanned=True)


def pdf_text(path: Path, active: Callable[[], bool] = lambda: True, most: int = 400) -> tuple[str, int, int, str]:
    """The words of its first pages: (words, pages read, pages in all, "ok", "no words", "encrypted" or "error")."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            return "", 0, 0, "encrypted"
        total, parts = len(reader.pages), []
        for number in range(min(total, most)):
            if not active():
                raise InterruptedError("Cancelled")
            words = (reader.pages[number].extract_text() or "").strip()
            if words:
                parts.append(f"[Page {number + 1}]\n{words}")
    except InterruptedError:
        raise
    except (PyPdfError, OSError, ValueError, KeyError, TypeError, RecursionError, AttributeError):  # pypdf breaks on some files in many ways
        return "", 0, 0, "damaged"
    if not total:
        return "", 0, 0, "error"
    return "\n\n".join(parts), min(total, most), total, "ok" if parts else "no words"


def _pdf_pictures(path: Path, active: Callable[[], bool]) -> tuple[list[bytes], int]:
    """A scan has no words inside, so its first pages are drawn and sent as pictures."""
    from contextlib import closing

    from pypdfium2 import PdfDocument, PdfiumError

    pictures: list[bytes] = []
    try:
        with PdfDocument(path) as document:
            total = len(document)
            for index in range(min(total, MAX_PICTURE_PAGES)):
                if not active():
                    raise InterruptedError("Cancelled")
                with closing(document[index]) as page:
                    longest = max(page.get_size())
                    if longest <= 0:
                        continue
                    bitmap = page.render(scale=min(3.0, PICTURE_SIDE / longest), fill_color=(255, 255, 255, 255))
                    try:
                        with bitmap.to_pil() as image:
                            pictures.append(_jpeg(image))
                    finally:
                        bitmap.close()
    except PdfiumError:
        raise UnreadableFile(f"I couldn't open {path.name}. Check that it isn't damaged.") from None
    if not pictures:
        raise UnreadableFile(f"{path.name} has no pages I can read.")
    return pictures, total


def _picture(path: Path) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with Image.open(path) as opened, ImageOps.exif_transpose(opened) as image:
            image.thumbnail((PICTURE_SIDE, PICTURE_SIDE))
            return _jpeg(image)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError):
        raise UnreadableFile(f"I couldn't open the picture {path.name}.") from None


def _jpeg(image) -> bytes:
    from PIL import Image

    if image.mode in {"RGBA", "LA", "P"}:
        layered = image.convert("RGBA")
        image = Image.new("RGB", layered.size, "white")
        image.paste(layered, mask=layered.getchannel("A"))
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue()


def _plain(path: Path) -> str:
    with path.open("rb") as stream:
        raw = stream.read(MAX_PLAIN_BYTES)
    if raw[:2] in {b"\xff\xfe", b"\xfe\xff"}:
        return raw.decode("utf-16", errors="replace")
    if b"\0" in raw[:4096]:
        raise UnreadableFile(f"{path.name} isn't a text file inside, so I left it alone.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        # A very long file is cut, perhaps inside its last letter; that is not another encoding.
        if len(raw) == MAX_PLAIN_BYTES and exc.start >= len(raw) - 3:
            return raw[: exc.start].decode("utf-8-sig")
        return raw.decode("cp1252", errors="replace")


def _parts(archive: zipfile.ZipFile, names: list[str]) -> list[bytes]:
    if sum(archive.getinfo(name).file_size for name in names) > MAX_XML_BYTES:
        raise UnreadableFile("That file is too large inside for me to read safely.")
    return [archive.read(name) for name in names]


def _paragraphs(xml: bytes, space: str) -> list[str]:
    from lxml import etree

    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    root = etree.fromstring(xml, parser)
    lines = []
    for paragraph in root.iter(f"{{{space}}}p"):
        words = []
        for node in paragraph.iter(f"{{{space}}}t", f"{{{space}}}tab", f"{{{space}}}br"):
            words.append((node.text or "") if node.tag.endswith("}t") else "\t" if node.tag.endswith("}tab") else "\n")
        line = "".join(words).strip()
        if line:
            lines.append(line)
    return lines


def _word(path: Path) -> DocumentContent:
    space = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with zipfile.ZipFile(path) as archive:
        notes = [name for name in ("word/footnotes.xml", "word/endnotes.xml") if name in archive.namelist()]
        body = _parts(archive, ["word/document.xml", *notes])
    return DocumentContent(text="\n".join(line for part in body for line in _paragraphs(part, space)))


def _slides(path: Path) -> DocumentContent:
    space = "http://schemas.openxmlformats.org/drawingml/2006/main"
    with zipfile.ZipFile(path) as archive:
        found = [
            (int(match[1]), name) for name in archive.namelist()
            if (match := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name))
        ]
        found.sort()
        slides = _parts(archive, [name for _number, name in found])
    text = "\n\n".join(
        f"[Slide {number}]\n" + "\n".join(lines)
        for number, part in enumerate(slides, 1) if (lines := _paragraphs(part, space))
    )
    return DocumentContent(text=text, read=len(slides), total=len(slides), unit="slides")
