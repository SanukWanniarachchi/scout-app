"""Working on files: another kind, another name, pieces of a PDF. The file itself is never changed: what he makes goes into his own folder. Only a new name is given on the spot."""

from __future__ import annotations

import os
import re
import time
import threading
from pathlib import Path

import made
import windows
from jobs import Final, Trouble

PICTURES = {"png", "jpg", "jpeg", "webp", "bmp", "gif", "tif", "tiff", "jfif", "avif", "ico"}
WORDY, SLIDES, SHEETS = {"docx", "doc", "odt", "rtf"}, {"pptx", "ppt"}, {"xlsx", "xls", "xlsm", "xlsb", "ods"}
PLAIN = {"txt", "md", "csv", "html", "htm", "log"}
FILMS, SOUNDS = {"mp4", "mkv", "mov", "avi", "webm", "wmv", "m4v"}, {"wav", "flac", "ogg", "wma", "m4a", "aac", "mp3"}
SAID = {"word": "docx", "word file": "docx", "word document": "docx", "doc": "docx", "text": "txt", "text file": "txt", "plain text": "txt", "words": "txt", "picture": "png", "pictures": "png", "image": "png", "images": "png", "photo": "jpg",
        "jpeg": "jpg", "jpg": "jpg", "sound": "mp3", "audio": "mp3", "music": "mp3", "spreadsheet": "xlsx", "powerpoint": "pptx", "excel": "xlsx"}


def end_of(path: str) -> str:
    return os.path.splitext(path)[1][1:].casefold()


def ways(path: str) -> list[str]:
    """What this file can become."""
    end = end_of(path)
    if end in PICTURES:
        return [e for e in ("pdf", "jpg", "png", "webp") if e != ("jpg" if end == "jpeg" else end)]
    out = {"pdf": ["docx", "txt", "png"], **dict.fromkeys(WORDY, ["pdf", "txt"]), **dict.fromkeys(SLIDES, ["pdf", "txt"]), **dict.fromkeys(SHEETS, ["pdf", "csv"]), **dict.fromkeys(FILMS, ["mp3"]), **dict.fromkeys(SOUNDS - {"mp3"}, ["mp3"]),
           **dict.fromkeys(PLAIN - {"csv"}, ["pdf", "docx"])}.get(end, [])[:]
    if end in WORDY - {"docx"}:
        out.append("docx")
    if end in SHEETS - {"xlsx"} or end in ("csv", "tsv"):
        out = ["xlsx", *out]
    return out


def wanted(said: str) -> str:
    said = said.casefold().strip(" .")
    said = re.sub(r"^(?:an?|the|some) ", "", said)
    return SAID.get(said) or SAID.get(said.removesuffix(" file")) or said.removesuffix(" file").strip(". ")


def convert(path: str, to: str, job=None) -> list[Path]:
    """Makes the new files and tells which. A PDF with more pages gives one picture for each page."""
    end, name = end_of(path), Path(path).stem
    if not os.path.isfile(path):
        raise Trouble("That file is not there any more")
    if to == end or {to, end} == {"jpg", "jpeg"}:
        raise Final(f"It is a {to.upper()} already")
    if to not in ways(path):
        can = ways(path)
        raise Trouble(f"I can't make a {to.upper()} of that", f"I can make {' or '.join(w.upper() for w in can)}." if can else f"I don't know how to work on {end or 'this kind of'} files.")
    if end in PICTURES:
        return [picture(path, to)]
    if end == "pdf" and to == "png":
        return pdf_pictures(path, job)
    if to == "txt":
        import document
        if end in ("doc", "odt", "rtf", "ppt"):
            return [by_office(path, made.room(f"{name}.txt"))]
        got = document.read_document(path, lambda: not job or job.going)
        if not got.text.strip():
            raise Trouble("There are no words in it to take out", "It is a scan or a picture. Ask me to summarize it instead.")
        out = made.room(f"{name}.txt")
        out.write_text(got.text, encoding="utf-8-sig")
        return [out]
    if to == "mp3":
        return [sound(path, job)]
    if to == "xlsx" and end in ("csv", "tsv"):
        import tables
        import totable
        grid, _ = totable.off_file(path, "", job)
        if not grid or not grid.rows and not grid.head:
            raise Trouble("There is no table in it")
        grid.title, grid.source = grid.title or name, grid.source or os.path.basename(path)
        return [tables.write(grid)]
    return [by_office(path, made.room(f"{name}.{to}"))]


def picture(path: str, to: str) -> Path:
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened)
            if to in ("jpg", "pdf") and image.mode != "RGB":
                layered = image.convert("RGBA")
                image = Image.new("RGB", layered.size, "white")
                image.paste(layered, mask=layered.getchannel("A"))
            out = made.room(f"{Path(path).stem}.{to}")
            if to == "pdf":
                image.save(out, "PDF", resolution=max(72, image.width / 8.27))
            else:
                image.save(out, "JPEG" if to == "jpg" else to.upper(), quality=92)
            return out
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise Trouble("I couldn't open that picture", "It may be damaged.") from None


def pdf_pictures(path: str, job=None, most: int = 60) -> list[Path]:
    from pypdfium2 import PdfDocument, PdfiumError
    out = []
    try:
        with PdfDocument(path) as pages:
            if len(pages) > most:
                raise Trouble(f"It has {len(pages)} pages", f"I make up to {most} pictures in one go. Take the pages you need out first: “take pages 1 to 10 out of this”.")
            for i in range(len(pages)):
                if job and not job.going:
                    break
                if job:
                    job.tell(f"Page {i + 1} of {len(pages)}")
                to = made.room(f"{Path(path).stem} page {i + 1}.png" if len(pages) > 1 else f"{Path(path).stem}.png")
                pages[i].render(scale=2).to_pil().save(to)
                out.append(to)
    except PdfiumError:
        raise Trouble("I couldn't open that PDF", "It is damaged or locked with a password.") from None
    return out


def sound(path: str, job=None) -> Path:
    import av
    out = made.room(f"{Path(path).stem}.mp3")
    half = out.with_suffix(".part")
    try:
        with av.open(path) as source, av.open(str(half), "w", format="mp3") as target:
            if not source.streams.audio:
                raise Trouble("There is no sound in it")
            stream = target.add_stream("libmp3lame", rate=44100)
            stream.bit_rate = 192_000
            for frame in source.decode(audio=0):
                if job and not job.going:
                    raise Final("Stopped")
                if job and frame.time and int(frame.time) % 60 == 0:
                    job.tell(f"{int(frame.time) // 60} minutes done")
                frame.pts = None
                target.mux(stream.encode(frame))
            target.mux(stream.encode(None))
        half.replace(out)
        return out
    except av.error.FFmpegError:
        raise Trouble("I couldn't read that file", "It may be damaged, or protected.") from None
    finally:
        half.unlink(missing_ok=True)


# --- with the Office on this PC ---------------------------------------------------------------------------------------
class Watchdog:
    """Ends the Office program that was started here if it hangs on something nobody can see. Never one that was open already."""

    def __init__(self, hwnd: int, seconds: float = 80) -> None:
        import win32process
        self.pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        self.timer = threading.Timer(seconds, self.end)
        self.timer.daemon = True
        self.timer.start()

    def end(self) -> None:
        import win32api
        try:
            door = win32api.OpenProcess(1, False, self.pid)
            win32api.TerminateProcess(door, 1)
        except Exception as e:
            print("Office would not end:", repr(e), flush=True)

    def off(self) -> None:
        self.timer.cancel()


def by_office(path: str, to: Path) -> Path:
    windows.load(False)
    import pythoncom
    import pywintypes
    from win32com.client import DispatchEx
    end, kind = end_of(path), end_of(str(to))
    pythoncom.CoInitialize()
    try:
        if end in SLIDES:
            app = DispatchEx("PowerPoint.Application")  # there is only ever one PowerPoint: it may be your own
            used, before = int(app.Presentations.Count) > 0 or bool(app.Visible), app.AutomationSecurity
            try:
                app.AutomationSecurity = 3  # no macros
                deck = app.Presentations.Open(path, ReadOnly=True, Untitled=False, WithWindow=False)
                try:
                    if kind == "txt":
                        to.write_text("\n\n".join(f"[Slide {i}]\n" + "\n".join(s.TextFrame.TextRange.Text.replace("\r", "\n") for s in slide.Shapes if s.HasTextFrame) for i, slide in enumerate(deck.Slides, 1)), encoding="utf-8-sig")
                    else:
                        deck.SaveAs(str(to), 32)
                finally:
                    deck.Close()
            finally:
                app.AutomationSecurity = before
                if not used:
                    app.Quit()
        elif end in SHEETS:
            app = DispatchEx("Excel.Application")
            app.Visible, app.DisplayAlerts, app.AutomationSecurity = False, False, 3
            dog = Watchdog(int(app.Hwnd))
            try:
                book = app.Workbooks.Open(path, UpdateLinks=0, ReadOnly=True, Password="\x01")
                if kind == "xlsx":
                    book.SaveAs(str(to), 51)
                elif kind == "csv":
                    book.ActiveSheet.Copy()
                    app.ActiveWorkbook.SaveAs(str(to), 62)
                    app.ActiveWorkbook.Close(False)
                else:
                    book.ExportAsFixedFormat(0, str(to))
                book.Close(False)
            finally:
                dog.off()
                app.Quit()
        else:
            app = DispatchEx("Word.Application")  # always a Word of its own, so nothing that is open is touched
            app.Visible, app.DisplayAlerts, app.AutomationSecurity = False, 0, 3
            try:  # a password that is never right: a locked file fails instead of asking where nobody can see it
                paper = app.Documents.Open(path, ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False, PasswordDocument="\x01", Visible=False, NoEncodingDialog=True)
                dog = Watchdog(int(paper.Windows(1).Hwnd))
                try:
                    if kind == "pdf":
                        paper.ExportAsFixedFormat(str(to), 17, OpenAfterExport=False)
                    else:
                        paper.SaveAs2(str(to), 16 if kind == "docx" else 7, Encoding=65001)
                    paper.Close(0)
                finally:
                    dog.off()
            finally:
                app.Quit(0)
    except pywintypes.com_error as e:
        print("Office:", repr(e), flush=True)
        if e.hresult in (-2147221005, -2147221164, -2146959355):
            raise Final("I need Microsoft Office for that", "It is not on this PC, or it won't start.") from None
        raise Trouble("Office couldn't do that", "The file may be locked with a password, damaged, or open somewhere else.") from None
    finally:
        pythoncom.CoUninitialize()
    if not to.is_file():
        raise Trouble("Office made nothing", "Try it once more.")
    return to


# --- pieces of a PDF, and pictures --------------------------------------------------------------------------------------
def open_pdf(path: str):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise Final("That PDF is locked with a password", "Unlock it first.")
        len(reader.pages)
        return reader
    except (PyPdfError, OSError, ValueError, KeyError, TypeError):
        raise Trouble("I couldn't open that PDF", "It may be damaged.") from None


def pages_said(said: str, total: int) -> list[int]:
    """"3, 5 to 8 and the last one" -> [2, 4, 5, 6, 7, total - 1]"""
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "first": 1, "second": 2, "third": 3, "last": total, "end": total}
    text = re.sub(r"\b(" + "|".join(words) + r")\b", lambda m: str(words[m[1]]), said.casefold())
    if m := re.search(r"(\d+) (\d+) pages", text):  # "the first 3 pages", "the last 2 pages"
        n = int(m[2])
        return list(range(min(n, total))) if int(m[1]) == 1 and "last" not in said.casefold() else list(range(max(0, total - n), total))
    out = []
    for a, b in re.findall(r"(\d+)(?:\s*(?:-|–|to|until|till|through)\s*(\d+))?", text):
        a, b = int(a), int(b or a)
        out += range(a, b + 1) if b - a < 5000 else []
    bad = [n for n in out if not 1 <= n <= total]
    if bad or not out:
        raise Trouble(f"It has {total} page{'s' * (total != 1)}", "Say which ones, like “pages 2 to 4”.")
    return [n - 1 for n in dict.fromkeys(out)]


def take_pages(path: str, said: str, but: bool = False) -> Path:
    """Those pages as a new PDF. but: everything except those."""
    from pypdf import PdfWriter
    reader = open_pdf(path)
    chosen = pages_said(said, len(reader.pages))
    if but:
        chosen = [i for i in range(len(reader.pages)) if i not in chosen]
        if not chosen:
            raise Trouble("Then nothing is left of it", "Leave at least one page in.")
    writer = PdfWriter()
    for i in chosen:
        writer.add_page(reader.pages[i])
    return written(writer, f"{Path(path).stem} {'without some pages' if but else 'page ' + str(chosen[0] + 1) if len(chosen) == 1 else 'some pages'}.pdf")


def turn(path: str, by: int) -> Path:
    if end_of(path) == "pdf":
        from pypdf import PdfWriter
        writer = PdfWriter()
        for one in open_pdf(path).pages:
            writer.add_page(one).rotate(by)
        return written(writer, f"{Path(path).stem} turned.pdf")
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened).rotate(-by, expand=True)
            out = made.room(f"{Path(path).stem} turned{Path(path).suffix}")
            image.save(out, **({"quality": 95} if end_of(path) in ("jpg", "jpeg") else {}))
            return out
    except (UnidentifiedImageError, OSError, ValueError):
        raise Trouble("I couldn't open that picture") from None


def join(paths: list[str], job=None) -> Path:
    """One after the other, as one PDF. What isn't a PDF yet, and can be one, is made one on the way."""
    from pypdf import PdfReader, PdfWriter
    writer, extra = PdfWriter(), []
    try:
        for path in paths:
            if end_of(path) in PICTURES:
                extra.append(picture(path, "pdf"))
                path = str(extra[-1])
            elif end_of(path) != "pdf":
                if "pdf" not in ways(path):
                    raise Trouble(f"I can't join “{os.path.basename(path)}”", "I can join PDFs, pictures, documents, slides and sheets." if not os.path.isdir(path) else "It is a folder. I can join the files in it, or move them into one folder.")
                if job:
                    job.tell(f"Making a PDF of {os.path.basename(path)[:50]}")
                extra += convert(path, "pdf", job)
                path = str(extra[-1])
            for one in (open_pdf(path) if path not in map(str, extra) else PdfReader(path)).pages:
                writer.add_page(one)
        return written(writer, f"{Path(paths[0]).stem} and {len(paths) - 1} more.pdf")
    finally:
        for one in extra:  # his own half-way files
            one.unlink(missing_ok=True)


def written(writer, name: str) -> Path:
    out = made.room(name)
    with out.open("wb") as f:
        writer.write(f)
    return out


def smaller(path: str) -> Path:
    """The same with fewer bytes."""
    was = os.path.getsize(path)
    if end_of(path) in PICTURES:
        from PIL import Image, ImageOps, UnidentifiedImageError
        try:
            with Image.open(path) as opened:
                image = ImageOps.exif_transpose(opened)
                clear = image.mode in ("RGBA", "LA", "P") and image.convert("RGBA").getchannel("A").getextrema()[0] < 255
                image = image.convert("RGBA" if clear else "RGB")
                image.thumbnail((2000, 2000))
                out = made.room(f"{Path(path).stem} smaller.{'webp' if clear else 'jpg'}")
                image.save(out, "WEBP" if clear else "JPEG", quality=78)
        except (UnidentifiedImageError, OSError, ValueError):
            raise Trouble("I couldn't open that picture") from None
    elif end_of(path) == "pdf":
        from pypdf import PdfWriter
        writer = PdfWriter(clone_from=open_pdf(path))
        for one in writer.pages:
            for image in one.images:
                try:
                    if image.image and max(image.image.size) > 400:
                        small = image.image.convert("RGB")
                        small.thumbnail((1500, 1500))
                        image.replace(small, quality=60)
                except Exception:  # some pictures in a PDF can't be replaced; they stay as they are
                    continue
            one.compress_content_streams()
        writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
        out = written(writer, f"{Path(path).stem} smaller.pdf")
    else:
        raise Trouble("I can only make pictures and PDFs smaller")
    if out.stat().st_size > was * .95:
        out.unlink()
        raise Final("It is as small as I can get it", f"It has {size(was)}.")
    return out


def size(n: float) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, n / 1e3):.0f} KB"


def size_of(paths: list[str]) -> int:
    """How big one of them is, the first that is still there: they are the same."""
    for path in paths:
        try:
            return os.path.getsize(path)
        except OSError:
            continue
    return 0


def inside(folder: str, most: int = 500, seconds: float = 2) -> str:
    """What lies in a folder and in the folders in it, in words: names, kinds, sizes and days. No file is opened."""
    rows, more, count, until, waiting = [], 0, 0, time.monotonic() + seconds, [(folder, "")]
    while waiting:
        where, way = waiting.pop(0)
        mine = []
        try:
            with os.scandir(where) as all_:
                for f in all_:
                    if f.name.startswith((".", "~$")) or f.name.casefold() == "desktop.ini":
                        continue
                    count += not way
                    there, is_folder = f.stat(), f.is_dir(follow_symlinks=False)
                    mine.append((-there.st_mtime, f"{'folder' if is_folder else size(there.st_size)}  {time.strftime('%Y-%m-%d %H:%M', time.localtime(there.st_mtime))}  {way}{f.name}"))
                    if is_folder and way.count("/") < 3 and f.name.casefold() not in ("node_modules", "appdata", "__pycache__") and not f.is_junction():
                        waiting.append((f.path, f"{way}{f.name}/"))
        except OSError:
            if not way:
                raise Trouble("I can't look in that folder", "It is closed to me, or not there any more.") from None
            continue
        mine.sort()
        room = most - len(rows)
        rows += [r for _, r in mine[:room]]
        more += max(0, len(mine) - room)
        if len(rows) >= most or time.monotonic() > until:
            more += len(waiting)
            break
    return f"The folder {os.path.basename(folder)}: {count} things, the newest first, then what is in its folders.\n" + "\n".join(rows) + (f"\nand {more} more or not looked at" if more else "")


def rename(path: str, name: str) -> str:
    """Another name in the same folder. The ending stays, and nothing is written over."""
    end = os.path.splitext(path)[1]
    name = name.strip().strip("\"“”'").strip()
    if end and name.casefold().endswith(end.casefold()):
        name = name[:-len(end)]
    name = name.strip().rstrip(". ")
    if not name or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name) or len(name) > 180:
        raise Final("Windows won't take that name", "Leave out signs like / \\ : * ? < > |")
    to = os.path.join(os.path.dirname(path), name + end)
    if os.path.exists(to) and os.path.normcase(to) != os.path.normcase(path):
        raise Final("There is one of that name already", f"{name + end} is in the same folder.")
    try:
        os.rename(path, to)
    except OSError as e:
        raise Final("Windows won't let me rename it", "It is open in a program, or the folder is closed to me." if isinstance(e, PermissionError) else "It is not there any more.") from None
    return to
