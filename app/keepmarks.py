"""Keep these highlights: what he marked on a PDF goes into a copy of it, as highlights of the PDF itself. Every reader shows them, and each has his words as its note.

The PDF you have is only read. A copy with a lock on it would be one without, so of a PDF that doesn't allow changes he makes none."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import files
import find
import keep
import page
import windows
from jobs import Final, Trouble
from parts import Part

YELLOW = (1.0, .84, .36)
LATE = 900  # seconds after which he no longer knows which marks you mean


def allowed(reader) -> None:
    """Says so when whoever made the PDF doesn't want it changed."""
    from pypdf.constants import UserAccessPermissions as May
    if reader.is_encrypted:
        may = reader.user_access_permissions
        need = May.PRINT | May.MODIFY | May.EXTRACT | May.ADD_OR_MODIFY
        if may is None or may & need != need:
            raise Final("This PDF doesn't allow it", "Whoever made it locked it against changes. I can keep them as a text instead: say “save that”.")


def letters(text) -> str:
    """The letters of a page, one for each place pdfium knows, so that a place in this text is a place on the page."""
    import pypdfium2.raw as raw
    out = []
    for i in range(text.count_chars()):
        code = raw.FPDFText_GetUnicode(text, i)
        out.append(chr(code) if code and code not in (0xFFFE, 0xFFFF, 2) and not 0xD800 <= code < 0xE000 else " " if not code else "-" if code in (2, 0xFFFE) else "\ufffd")
    return "".join(out)


def rows_of(text, first: int, last: int, all_: str) -> list[tuple]:
    """The lines those letters stand on: left, bottom, right, top, in the measure of the page."""
    rows: list[list] = []
    for i in range(first, last):
        if all_[i].isspace():
            continue
        a, b, c, d = text.get_charbox(i, loose=True)
        if c - a <= 0 or d - b <= 0:
            continue
        if rows and min(d, rows[-1][3]) - max(b, rows[-1][1]) > .5 * min(d - b, rows[-1][3] - rows[-1][1]) and a >= rows[-1][2] - 2 * (d - b):
            r = rows[-1]
            rows[-1] = [min(r[0], a), min(r[1], b), max(r[2], c), max(r[3], d)]
        else:
            rows.append([a, b, c, d])
    return [tuple(r) for r in rows]


def places(path: str, quotes: list, going=lambda: True) -> dict:
    """Of each sentence: (which page, its lines) for each page it is on. What isn't there is left out."""
    from pypdfium2 import PdfDocument, PdfiumError
    out: dict = {}
    try:
        with PdfDocument(path) as pdf:
            before = None  # the end of the page before, for a sentence that goes on over the edge
            for n in range(len(pdf)):
                left = [q for q in quotes if q not in out]
                if not left or not going():
                    break
                one = pdf[n]
                one.set_rotation(0)  # only here in his memory: on a page that is turned round it gives the letters in another order
                text = one.get_textpage()
                quick = text.get_text_range()
                if hits := [q for q in left if page.stands(quick, q)]:
                    all_ = letters(text)
                    for q in hits:
                        if (hit := page.stands(all_, q)) and (rows := rows_of(text, *hit, all_)):
                            out[q] = [(n, rows)]
                if before and (over := [q for q in left if q not in out and page.stands(before[1][-1500:] + "\n" + quick[:1500], q)]):
                    was, all_ = before[2], letters(text)
                    tail = letters(was)
                    for q in over:
                        if hit := page.stands(tail + "\n" + all_, q):
                            cut = len(tail) + 1
                            some = [(n - 1, rows_of(was, hit[0], min(hit[1], cut - 1), tail)), (n, rows_of(text, 0, max(0, hit[1] - cut), all_))]
                            if all(rows for _, rows in some):
                                out[q] = some
                if before:
                    before[2].close()
                    before[3].close()
                before = n, quick, text, one
            if before:
                before[2].close()
                before[3].close()
    except PdfiumError:
        raise Trouble("I couldn't open that PDF", "It may be damaged or locked with a password.") from None
    return out


def highlight(writer, rows: list, note: str):
    """One highlight of the PDF, with a picture of itself for readers that don't draw one."""
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject, NumberObject, TextStringObject
    num = lambda all_: ArrayObject([FloatObject(round(v, 2)) for v in all_])
    box = min(r[0] for r in rows), min(r[1] for r in rows), max(r[2] for r in rows), max(r[3] for r in rows)
    look = DecodedStreamObject()
    look.set_data(("/G gs {} {} {} rg\n".format(*YELLOW) + "\n".join(f"{a:.2f} {b:.2f} {c - a:.2f} {d - b:.2f} re f" for a, b, c, d in rows)).encode())
    look.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"), NameObject("/BBox"): num(box),
                 NameObject("/Group"): DictionaryObject({NameObject("/S"): NameObject("/Transparency")}),
                 NameObject("/Resources"): DictionaryObject({NameObject("/ExtGState"): DictionaryObject({NameObject("/G"): DictionaryObject({NameObject("/BM"): NameObject("/Multiply")})})})})
    return DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Highlight"), NameObject("/Rect"): num(box), NameObject("/F"): NumberObject(4),
        NameObject("/QuadPoints"): num(v for a, b, c, d in rows for v in (a, d, c, d, a, b, c, b)), NameObject("/C"): num(YELLOW), NameObject("/T"): TextStringObject("Kettle"),
        NameObject("/Contents"): TextStringObject(note), NameObject("/M"): TextStringObject(time.strftime("D:%Y%m%d%H%M%S")), NameObject("/AP"): DictionaryObject({NameObject("/N"): writer._add_object(look)})})


def signed(reader) -> bool:
    try:
        return any(f.get("/FT") == "/Sig" and f.get("/V") for f in (reader.get_fields() or {}).values())
    except Exception:  # a form that pypdf can't read
        return False


def kept(path: str, marks: list, going=lambda: True) -> tuple[Path, int, bool]:
    """marks: (the sentence, the note with it or nothing). Gives the copy, how many are in it, and whether the one it was made of is signed."""
    from pypdf import PdfWriter
    from pypdf.errors import PyPdfError
    from pypdf.generic import ArrayObject, NameObject
    reader = files.open_pdf(path)
    allowed(reader)
    found = places(path, list(dict.fromkeys(q for q, _ in marks)), going)
    there = len(found)
    if not going():
        raise Trouble("Stopped")
    if not found:
        words = any((p.extract_text() or "").strip() for p in list(reader.pages)[:3])
        raise Final("I can't find those words in the file", "It may be another version of what you see." if words else "It is a scan: a picture has no words I can highlight.")
    try:
        writer = PdfWriter(clone_from=reader)
        for quote, note in marks:
            for n, rows in found.pop(quote, ()):
                one = writer.pages[n]
                annots = one.get("/Annots")
                annots = annots.get_object() if annots is not None else None
                if annots is None:
                    annots = one[NameObject("/Annots")] = ArrayObject()
                annots.append(writer._add_object(highlight(writer, rows, note)))
        stem = re.sub(r" marked(?: \d+)?$", "", Path(path).stem)
        return files.written(writer, f"{stem} marked.pdf"), there, signed(reader)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        print("The copy went wrong:", repr(e)[:200], flush=True)
        raise Trouble("I couldn't make the copy", "This PDF is built in a way I can't handle.") from None


class KeepMarks(Part):
    """Part of Skills."""


    def marks_now(self) -> tuple:
        """(the sentences he marked, what they were read from, the window they are in)."""
        s, (when, seen, quotes, _) = self.skills.spot.pointing, self.skills.spot.basis
        now = [w.name for w in s.want.values() if w.kind == "words"] if s and s.m.out else []
        if now:
            return now, seen if set(now) <= set(quotes) else None, s.hwnd
        if quotes and seen and self.talk.now - when < LATE:
            return list(quotes), seen, seen.hwnd
        return [], None, 0

    @staticmethod
    def is_pdf(seen) -> bool:
        """Can what he read hold highlights of its own?"""
        at = getattr(seen, "page", seen)  # what he read, or the page itself
        name = seen.file.get("path", "") if isinstance(seen.file, dict) else (at.file or "") if at else ""
        return name.casefold().endswith(".pdf")

    def do_keepmarks(self, ask, said: str) -> None:
        self.keep_marks(None, said)

    def keep_marks(self, m, said: str = "") -> None:
        quotes, seen, hwnd = self.marks_now()
        if not quotes:
            return self.talk.words("There is nothing marked", "Ask me to highlight something in a PDF first, like all the dates or what matters in it.", said=said, reply=True, mood="ask", life=10)
        marks = [(q, self.skills.spot.said_of.get(q, "")) for q in quotes]

        def work(job):
            it = seen.file if seen and seen.file else None
            if not it:
                w = windows.about(hwnd, True)
                if windows.private(w["title"], w["exe"]):
                    raise Final("I leave this window alone", "It is a private window or a password program.")
                if not w["file"] and (w["url"] or "").startswith("http"):
                    raise Final("This one is on the web", "A page can't keep them. If it is a PDF, download it first and open that one.")
                it = self.file_shown(w, lambda: not job.going)
                if not it:
                    raise Trouble("I don't know which file this is", "Select the PDF in its folder, and ask me again.")
            path = it["path"]
            if not path.casefold().endswith(".pdf"):
                if files.end_of(path) not in ("docx", "pptx"):
                    raise Final("Only a PDF can keep them", f"{it['name']} is another kind of file. Say “save that” and I keep them as a text.")
                job.tell("Making a PDF of it first")
                made_ = files.convert(path, "pdf", job)
                first = Path(made_[0] if isinstance(made_, list) else made_)
                try:
                    return (it, *kept(str(first), marks, lambda: job.going))
                finally:
                    first.unlink(missing_ok=True)  # his own half-way file
            job.tell(it["name"])
            return (it, *kept(path, marks, lambda: job.going))

        def done(m, got):
            it, path, n, was_signed = got
            text = [f"{'There are' if n > 1 else 'There is'} {n} highlight{'s' * (n > 1)}{' in it, each with my note' if n > 1 and any(note for _, note in marks) else ' in it'}. {it['name']} itself is as it was.", "The copy is not signed any more, only the original is." if was_signed else ""]
            if (lost := len(set(quotes)) - n) > 0:
                text.append(f"{lost} I couldn't find in the file.")
            self.skills.handy.here_it_is([path], m, said=said, text="\n".join(filter(None, text)))
        self.jobs.go("Putting them in a copy", work, done, said, m)

    @staticmethod
    def file_shown(w: dict, stop=lambda: False) -> dict | None:
        """The file that a window shows. Many programs only tell its name: then he looks for it."""
        name = w.get("file") or ""
        if os.path.isabs(name):
            return keep.Store.of_file(name) if os.path.isfile(name) else None
        hits, _ = find.newest(find.wish(name), most=8, stop=stop) if name else ([], True)
        return next((h for h in hits if h["name"].casefold() == name.casefold()), None)
