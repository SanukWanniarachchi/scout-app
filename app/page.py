"""The words of one window, read only when you ask for something about it: a web page, a PDF, a Word file, a video, a picture.

Call it from a job, never from the thread that draws him. Windows' own reader for other programs does the reading, on this PC."""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import windows
from jobs import Final, Trouble

SENT, LONGEST = 14_000, 400_000  # letters of a long page that are worked on at once, and the most that is read of it
VIDEO = re.compile(r"^https?://(?:www\.|m\.)?youtube\.com/watch\b", re.I)
PDF_VIEWER = "mhjfbmdgcfjbbpaeojofohoefgiehjai"  # the page Chrome and Edge show every PDF in
KIND, DOCUMENT, EDIT, TEXT, LINK, BOX, CHOICE, COMBO, BUTTON = 30003, 50030, 50004, 50020, 50005, 50002, 50013, 50003, 50000
NAME, PLACE, VALUE, TEXT_PATTERN = 30005, 30001, 30045, 10014
PLAIN = {"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-"}
PRIVATE_HOST = re.compile(r"(?:^|\.)(?:localhost|local|internal|lan|home\.arpa|corp|intranet)$|^[\d.:\[\]]+$", re.I)
user32, gdi32, dwmapi = windows.user32, ctypes.WinDLL("gdi32"), ctypes.WinDLL("dwmapi")
for lib, name, args, back in ((user32, "PrintWindow", [wintypes.HWND, wintypes.HDC, wintypes.UINT], wintypes.BOOL), (user32, "GetDC", [wintypes.HWND], wintypes.HDC),
                              (user32, "ReleaseDC", [wintypes.HWND, wintypes.HDC], ctypes.c_int), (user32, "GetWindowRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
                              (gdi32, "CreateCompatibleDC", [wintypes.HDC], wintypes.HDC), (gdi32, "CreateCompatibleBitmap", [wintypes.HDC, ctypes.c_int, ctypes.c_int], wintypes.HBITMAP),
                              (gdi32, "SelectObject", [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ), (gdi32, "DeleteObject", [wintypes.HGDIOBJ], wintypes.BOOL),
                              (gdi32, "DeleteDC", [wintypes.HDC], wintypes.BOOL), (gdi32, "GetDIBits", [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT], ctypes.c_int),
                              (dwmapi, "DwmGetWindowAttribute", [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD], ctypes.c_long)):
    call = getattr(lib, name)
    call.argtypes, call.restype = args, back


def flat(text: str) -> tuple[str, list[int]]:
    """The text without spaces, case or fancy quotes, and where every kept letter came from."""
    out, spot = [], []
    for i, letter in enumerate(text):
        letter = PLAIN.get(letter, letter)
        if letter.isspace() or letter in "\u00ad\u200b\ufffc":
            continue
        for part in letter.casefold():
            out.append(part)
            spot.append(i)
    return "".join(out), spot


def public(url: str) -> str:
    """An address as it may be told to Claude: only the site and the path, and nothing at all for a private place."""
    try:
        at = urlsplit(url)
    except ValueError:
        return ""
    host = (at.hostname or "").rstrip(".").lower()
    if at.scheme not in ("http", "https") or "." not in host or PRIVATE_HOST.search(host):
        return ""
    return (host + re.sub(r"/+", "/", at.path or "").rstrip("/"))[:160]


@dataclass
class Page:
    hwnd: int
    title: str = ""
    exe: str = ""
    url: str = ""       # as the browser gives it: only for this PC
    body: str = ""      # all of it
    text: str = ""      # the part to work on: what is on the screen and round it
    partly: bool = False
    begins: bool = True  # body has its beginning too; not when a PDF in a browser was read from the page you see on
    chosen: str = ""    # what you had selected, in words
    marked: object = None  # the same with its kind: words, a picture, cells or rows, see selection.Marked
    cut: list = field(default_factory=list)  # the pictures in what you selected
    pointed: str = ""   # the paragraph at the place that was asked for
    file: str = ""      # the file it comes from, when that is known
    pictured: bool = False  # read off a picture of the window
    spoken: str = ""    # what is said in a video, round the place where it stands
    transcript: str = ""  # all that is said in it
    links: list = field(default_factory=list)   # (words, address, box)
    ticked: list = field(default_factory=list)  # the words beside each ticked box
    fields: list = field(default_factory=list)  # (name, what is typed in it, whether the keyboard is in it)

    @property
    def place(self) -> str:
        return public(self.url)

    @property
    def subject(self) -> str:
        return windows.subject(self.title, self.exe)


def frame(hwnd: int) -> tuple:
    """The edge you see, in screen dots: left, top, right, bottom."""
    r = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)):
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _blank(image) -> bool:
    """True when a captured window image is a single flat colour (e.g. a GPU surface PrintWindow couldn't read)."""
    if image is None:
        return True
    return all(lo == hi for lo, hi in image.convert("RGB").getextrema())


def grab(hwnd: int, box=None):
    """Capture the visible screen region of the foreground window when PrintWindow returns nothing or a blank GPU frame."""
    if not hwnd or user32.GetForegroundWindow() != hwnd:
        return None
    a, b, c, d = box or frame(hwnd)
    if c - a <= 4 or d - b <= 4:
        return None
    try:
        from PIL import ImageGrab
        return ImageGrab.grab(bbox=(int(a), int(b), int(c), int(d)), all_screens=True).convert("RGB")
    except Exception:
        return None


def photo(hwnd: int, box=None):
    """What the window looks like, even when another one covers it, as a Pillow picture. box: only that part, in screen dots."""
    from PIL import Image
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return grab(hwnd, box)
    screen = user32.GetDC(None)
    memory, bitmap = gdi32.CreateCompatibleDC(screen), gdi32.CreateCompatibleBitmap(screen, w, h)
    before = gdi32.SelectObject(memory, bitmap)
    image = None
    try:
        if user32.PrintWindow(hwnd, memory, 2):
            head = (ctypes.c_uint32 * 10)()
            head[0], head[1], head[2], head[3] = 40, w, ctypes.c_uint32(-h).value, 1 | (32 << 16)
            data = ctypes.create_string_buffer(w * h * 4)
            gdi32.SelectObject(memory, before)
            if gdi32.GetDIBits(memory, bitmap, 0, h, data, head, 0):
                image = Image.frombuffer("RGB", (w, h), data.raw, "raw", "BGRX", 0, 1)
    finally:
        gdi32.SelectObject(memory, before)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)
    if image is not None:
        a, b, c, d = box or frame(hwnd)
        a, b, c, d = max(0, int(a - r.left)), max(0, int(b - r.top)), min(w, int(c - r.left)), min(h, int(d - r.top))
        image = image.crop((a, b, c, d)) if c - a > 4 and d - b > 4 else None
    if _blank(image):
        alt = grab(hwnd, box)
        if alt is not None and not _blank(alt):
            return alt
    return image


SEND = True  # may a picture of a window go to Claude? You can switch that off in the settings


def shown(hwnd: int, box=None):
    """What the window looks like, to send along with a question. Nothing when you don't want that."""
    return photo(hwnd, box) if SEND else None


def wallpaper_path() -> str:
    """The path Windows keeps for the current desktop wallpaper, or empty."""
    buf = ctypes.create_unicode_buffer(520)
    if user32.SystemParametersInfoW(0x0073, len(buf), buf, 0) and buf.value:
        path = buf.value.strip()
        if Path(path).is_file():
            return path
    return ""


def wallpaper():
    """The current desktop wallpaper as a Pillow picture. Nothing when pictures may not go out or Windows keeps no file."""
    if not SEND:
        return None
    path = wallpaper_path()
    if not path:
        return None
    try:
        from PIL import Image
        with Image.open(path) as img:
            return img.convert("RGB")
    except Exception:
        return None


def desktop():
    """What the bare desktop looks like on the main screen, as a Pillow picture. Nothing when pictures may not go out."""
    if not SEND:
        return None
    try:
        from PIL import ImageGrab
        return ImageGrab.grab().convert("RGB")
    except Exception:
        return None


def jpeg(image, side: int = 1400) -> bytes:
    import io
    image = image.convert("RGB")
    image.thumbnail((side, side))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def words_in(image) -> str:
    """The words in a picture, read by Windows itself, on this PC."""
    return "\n".join(line.text for line in lines_in(image)[0])


def places_in(image) -> list[tuple]:
    """Each word in a picture with its place there: left, top, right, bottom."""
    lines, k = lines_in(image)
    return [(w.text, (r.x * k, r.y * k, (r.x + r.width) * k, (r.y + r.height) * k)) for line in lines for w in line.words for r in [w.bounding_rect]]


def view(hwnd: int) -> tuple:
    """(where it begins on the screen, a picture of the page in that window without the bars round it). Nothing for a picture when it may not go along."""
    box, main = frame(hwnd), main_part(hwnd)
    if main:
        r = main[0].CurrentBoundingRectangle
        inner = within([box, (r.left, r.top, r.right, r.bottom)])
        if inner[2] - inner[0] > 200 and inner[3] - inner[1] > 150:
            box = inner
    return tuple(int(v) for v in box[:2]), shown(hwnd, tuple(int(v) for v in box))


def lines_in(image) -> tuple:
    """(the lines Windows reads in it, how much larger the picture is than what it read)."""
    import asyncio

    async def go(img):
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            langs = list(OcrEngine.available_recognizer_languages)
            engine = OcrEngine.try_create_from_language(langs[0]) if langs else None
        if engine is None:
            return [], 1.0
        image_ = img.convert("RGBA")
        image_.thumbnail((OcrEngine.max_image_dimension,) * 2)
        r, g, b, a = image_.split()
        from PIL import Image
        writer = DataWriter()
        writer.write_bytes(Image.merge("RGBA", (b, g, r, a)).tobytes())
        result = await engine.recognize_async(SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, *image_.size))
        return list(result.lines), img.width / image_.width
    try:
        lines, k = asyncio.run(go(image))
        if not lines and max(image.size) < 900:
            up = image.convert("RGB").resize((image.width * 2, image.height * 2), 3)
            lines, k2 = asyncio.run(go(up))
            return lines, k2 / 2
        return lines, k
    except (OSError, ImportError, RuntimeError):
        return [], 1.0


# --- finding the page in a window ----------------------------------------------------------------------------------
def pattern_of(one, ui):
    got = one.GetCurrentPattern(TEXT_PATTERN)
    return got.QueryInterface(ui.IUIAutomationTextPattern) if got else None


def parts_of(hwnd: int) -> list:
    auto, _ = windows.uia()
    found = auto.ElementFromHandle(hwnd).FindAll(4, auto.CreateOrCondition(auto.CreatePropertyCondition(KIND, DOCUMENT), auto.CreatePropertyCondition(KIND, EDIT)))
    return [found.GetElement(i) for i in range(found.Length)]


def address_of(one) -> str:
    try:
        return str(one.GetCurrentPropertyValue(VALUE) or "")
    except Exception:
        return ""


def main_part(hwnd: int):
    """The part that holds the text: (element, its pattern, address, whether it is a PDF in a browser), or None."""
    auto, ui = windows.uia()
    parts, web = parts_of(hwnd), windows.short(windows.program(hwnd)) in windows.BROWSERS
    if web:
        urls = [address_of(one) for one in parts if one.CurrentControlType == DOCUMENT]
        outer = next((u for u in urls if u.startswith(("http", "file"))), "")
        if any(PDF_VIEWER in u or u.split("?")[0].casefold().endswith(".pdf") for u in urls):
            for one in parts:  # documents within documents; the innermost is the PDF
                if one.CurrentControlType == DOCUMENT and one.CurrentAutomationId != "RootWebArea" and not one.FindFirst(4, auto.CreatePropertyCondition(KIND, DOCUMENT)):
                    return one, pattern_of(one, ui), outer, True
            return None  # it is still being built
    best = None
    for one in parts:
        try:
            r, pattern = one.CurrentBoundingRectangle, pattern_of(one, ui)
            wide, high = r.right - r.left, r.bottom - r.top
            if not pattern or wide < 200 or high < 110 or len(pattern.DocumentRange.GetText(400).replace("\ufffc", "").strip()) < 20:
                continue  # a bar to type in is one line high: never the page
            if not best or wide * high > best[0]:
                best = wide * high, one, pattern
        except (OSError, ValueError, ui_error()):
            continue
    return (best[1], best[2], address_of(best[1]), False) if best else None


def ui_error():
    import comtypes
    return comtypes.COMError


def pdf_words(one, job, most: int = 60_000, whole: bool = False) -> tuple[str, int]:
    """The words of a PDF in a browser, from the page above the screen on, or whole; and the number of the page it begins with. It is built up while you look, so give it a moment."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    ask.AddProperty(NAME)
    text, end, before, empty, start = "", time.monotonic() + (20 if whole else 8), -1, 0, 0
    while time.monotonic() < end and (not job or job.going):
        pages = one.FindAll(2, auto.CreateTrueCondition())
        top, out, size = one.GetCurrentPropertyValue(PLACE)[1], [], 0
        view = max(top, frame_top(one))
        first = next((i for i in range(pages.Length) if pages.GetElement(i).CurrentBoundingRectangle.bottom > view), 0)
        start = 0 if whole else max(0, first - 1)
        for i in range(start, pages.Length):
            found = pages.GetElement(i).FindAllBuildCache(4, auto.CreatePropertyCondition(KIND, TEXT), ask)
            part = "\n".join(filter(None, ((found.GetElement(j).CachedName or "").strip() for j in range(found.Length))))
            out.append(part)
            size += len(part)
            if size > most or time.monotonic() > end:
                break
        text = "\n".join(filter(None, out))
        if len(text) == before and len(text) > 40 or size > most:
            break
        before, empty = len(text), empty + (not text)
        if empty > 3:
            break
        time.sleep(.4)
    return text, start


def frame_top(one) -> float:
    auto, _ = windows.uia()
    up = one
    for _ in range(12):
        up = auto.RawViewWalker.GetParentElement(up)
        if not up:
            break
        if up.GetCurrentPattern(10004):
            return up.CurrentBoundingRectangle.top
    return 0


def frames_of(one) -> list:
    """The documents that this one lies in. A PDF in a browser says that it is as tall as all its pages together; you see only what fits in these."""
    auto, _ = windows.uia()
    up, out = one, []
    for _ in range(20):
        up = auto.RawViewWalker.GetParentElement(up)
        if not up:
            break
        if up.CurrentControlType == DOCUMENT:
            out.append(up)
    return out


def within(boxes: list[tuple]) -> tuple:
    """What all of these (left, top, right, bottom) have in common. One without a size says nothing."""
    some = [b for b in boxes[1:] if b[2] - b[0] >= 40 and b[3] - b[1] >= 40]
    return tuple(pick(b[i] for b in [boxes[0], *some]) for i, pick in enumerate((max, max, min, min)))


def pieces(one) -> list[tuple]:
    """(the element, its words) of each paragraph of a PDF in a browser."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    ask.AddProperty(NAME)
    found = one.FindAllBuildCache(4, auto.CreatePropertyCondition(KIND, TEXT), ask)
    return [(found.GetElement(i), str(found.GetElement(i).CachedName or "")) for i in range(found.Length)]


def tells_places(pattern, some: list, area: tuple, full: str) -> bool:
    """Does this PDF say where its words are? Edge knows it of some PDFs. Of others it loses half of the lines, and only knows where the paragraphs are."""
    if len(flat(" ".join(name for _, name in some))[0]) > 1.03 * len(flat(full)[0]):
        return False
    for one, name in some:
        r = one.CurrentBoundingRectangle
        if len(name) > 3 and r.right > r.left and area[1] <= r.top and r.bottom <= area[1] + area[3] and not lines_of(pattern.RangeFromChild(one)):
            return False
    return True


def first_seen(one, pattern, full: str) -> int:
    """How far into the text the screen begins. A few points down the middle: asking for all that can be seen takes seconds."""
    r, found = one.CurrentBoundingRectangle, []
    left, top, right, bottom = max(r.left, 0), max(r.top, 0), r.right, min(r.bottom, r.top + 3000, user32.GetSystemMetrics(1))
    for q in (.12, .22, .34, .46, .6, .75):
        for x in (.5, .35):
            try:
                spot = pattern.RangeFromPoint(wintypes.POINT(int(left + (right - left) * x), int(top + (bottom - top) * q)))
                spot.ExpandToEnclosingUnit(4)
                words = spot.GetText(120).replace("\ufffc", "").strip()
            except Exception:
                continue
            at = full.find(words[:80]) if len(words) > 24 else -1
            if at >= 0:
                found.append(at)
                break
    if not found:
        return 0
    middle = sorted(found)[len(found) // 2]
    return min(at for at in found if abs(at - middle) < SENT / 2)  # a bar that stays at the top belongs to the beginning


def paragraph_at(one, pattern, x: float, y: float) -> str:
    """The paragraph at a place on the screen, if there is writing right there."""
    try:
        spot = pattern.RangeFromPoint(wintypes.POINT(int(x), int(y)))
        spot.ExpandToEnclosingUnit(3)
        a = spot.GetBoundingRectangles() or ()
        if not any(a[j] - 14 <= x <= a[j] + a[j + 2] + 14 and a[j + 1] - 14 <= y <= a[j + 1] + a[j + 3] + 14 for j in range(0, len(a) - 3, 4)):
            return ""
        spot.ExpandToEnclosingUnit(4)
        words = spot.GetText(4000).replace("\ufffc", " ").strip()
        return words if len(words) >= 12 else ""
    except Exception:
        return ""


def rest_of(hwnd: int, one, want: set) -> dict:
    """What a page holds besides its text: where its links lead, which boxes are ticked, what is typed in its fields. Never what is typed in one for a password."""
    auto, ui = windows.uia()

    def all_of(kinds, properties, most):
        ask = auto.CreateCacheRequest()
        for p in properties:
            ask.AddProperty(p)
        which = auto.CreatePropertyCondition(KIND, kinds[0])
        for kind in kinds[1:]:
            which = auto.CreateOrCondition(which, auto.CreatePropertyCondition(KIND, kind))
        found = one.FindAllBuildCache(4, which, ask)
        return [found.GetElement(i) for i in range(min(found.Length, most))]
    got: dict = {}
    if "links" in want:
        got["links"] = []
        for l in all_of((LINK,), (NAME, PLACE, VALUE), 1500):
            url, r = str(l.GetCachedPropertyValue(VALUE) or ""), l.CachedBoundingRectangle
            if url.startswith(("http://", "https://")):
                got["links"].append((" ".join((l.CachedName or "").split()), url, (r.left, r.top, r.right, r.bottom)))
    if "ticked" in want:
        got["ticked"] = []
        for b in all_of((BOX, CHOICE), (NAME, KIND, 30086, 30079), 300):
            on = b.GetCachedPropertyValue(30086) == 1 if b.CachedControlType == BOX else b.GetCachedPropertyValue(30079) is True
            name = " ".join((b.CachedName or "").split())
            if on and name:
                got["ticked"].append(name[:300])
    if "fields" in want:
        got["fields"] = []
        for f in all_of((EDIT, COMBO), (NAME, VALUE, 30019, 30008), 300):
            if f.GetCachedPropertyValue(30019) is not False:  # a password
                continue
            words, pattern = str(f.GetCachedPropertyValue(VALUE) or ""), pattern_of(f, ui)
            if pattern:  # it keeps the lines apart
                words = pattern.DocumentRange.GetText(SENT) or words
            words = words.replace("\ufffc", " ").strip()
            if words:
                got["fields"].append((" ".join((f.CachedName or "").split())[:120], words[:SENT], f.GetCachedPropertyValue(30008) is True))
    return got


def read(hwnd: int, job=None, want=(), point=None, whole: bool = False, picture: bool = False) -> Page:
    """want: any of links, ticked, fields. point: also the paragraph there. whole: `text` is all of it, up to 120,000 letters. picture: a window without words is fine too, its picture will do."""
    page = Page(hwnd, windows.title(hwnd), windows.program(hwnd))
    if not hwnd or not user32.IsWindow(hwnd):
        raise Final("That window is closed")
    if windows.private(page.title, page.exe):
        raise Final("I leave this window alone", "It is a private window or a password program.")
    web, found, error = windows.short(page.exe) in windows.BROWSERS, None, ui_error()
    end = time.monotonic() + (5 if web else 1.2)
    while (not job or job.going) and time.monotonic() < end:  # a browser builds its page only once somebody asks
        try:
            found = main_part(hwnd)
            if found and not (VIDEO.search(found[2]) and len(found[1].DocumentRange.GetText(600)) < 500 and time.monotonic() < end - 1):
                break
        except (error, OSError, ValueError):
            found = None
        time.sleep(.2)
    seen, uia_failed = 0, False
    try:
        if found:
            one, pattern, page.url, pdf = found
            if page.url.startswith("file:"):
                from PyQt6.QtCore import QUrl
                page.file = QUrl(page.url).toLocalFile().replace("/", "\\")
            if pdf and page.file and Path(page.file).is_file():
                import document
                got = document.pdf_text(Path(page.file), lambda: not job or job.going)
                page.body = got[0]
                here = flat(pdf_words(one, job, 2500)[0][:1500])[0][40:120]  # where you are in it
                letters, where = flat(page.body)
                at = letters.find(here) if len(here) > 30 else -1
                seen = where[at] if at > 0 else 0
            late = time.monotonic() + 9
            while pdf and not page.body and time.monotonic() < late and (not job or job.going):  # a browser builds it anew in its first seconds, so look for it again
                page.body, begins = pdf_words(one, job, LONGEST if whole else 60_000, whole)
                page.begins = not begins
                if len(page.body) < 40:
                    page.body = ""
                    time.sleep(.4)
                    one, pattern, _, pdf = main_part(hwnd) or found
            if not page.body:
                page.body = "" if pdf else pattern.DocumentRange.GetText(LONGEST).replace("\ufffc", " ")
                seen = 0 if pdf or len(page.body) <= SENT else first_seen(one, pattern, page.body)
            if pattern:
                try:
                    chosen = pattern.GetSelection()
                    page.chosen = "".join(chosen.GetElement(i).GetText(40_000) for i in range(chosen.Length)).strip() if chosen else ""
                except error:
                    pass
                if point:
                    page.pointed = paragraph_at(one, pattern, *point)
            if want:
                for name, got in rest_of(hwnd, one, set(want)).items():
                    setattr(page, name, got)
            if VIDEO.search(page.url):
                import video
                page.spoken, page.transcript = video.what_is_said(hwnd, job)
    except (error, OSError) as e:
        print("The page changed while it was read:", repr(e), flush=True)
        uia_failed = True
    try:
        import selection
        selection.put_on(page, hwnd, found)
    except (error, OSError, ValueError, AttributeError) as e:
        print("Could not see what is highlighted:", repr(e)[:160], flush=True)
    page.body = re.sub(r"^(?:Loading|Finished loading) PDF\s*", "", page.body)
    if len(page.body.strip()) < 20:  # a photo, a scan, a program that draws its own words, or UIA failed
        shot = photo(hwnd)
        lines, k = lines_in(shot) if shot is not None else ([], 1.0)
        body = "\n".join(line.text for line in lines)
        if len(body.strip()) < 8 and (alt := grab(hwnd)) is not None:
            alt_lines, alt_k = lines_in(alt)
            alt_body = "\n".join(line.text for line in alt_lines)
            if len(alt_body.strip()) > len(body.strip()):
                lines, k, body = alt_lines, alt_k, alt_body
        page.body, page.pictured = body, True
        if point and lines and not page.pointed:
            ox, oy = frame(hwnd)[:2]
            px, py = point[0] - ox, point[1] - oy
            near = [
                line.text for line in lines
                if any(
                    w.bounding_rect.y * k - 28 <= py <= (w.bounding_rect.y + w.bounding_rect.height) * k + 28
                    and w.bounding_rect.x * k - 40 <= px <= (w.bounding_rect.x + w.bounding_rect.width) * k + 40
                    for w in line.words
                )
            ]
            if near:
                page.pointed = "\n".join(near)
    if len(page.body.strip()) < 8 and not (picture and page.pictured):
        if uia_failed:
            raise Trouble("That window stopped answering", "Try it once more.") from None
        raise Trouble("I can't read any words here", "Try a web page, a PDF, a Word file or a clear picture with words.")
    most = 120_000 if whole else SENT
    at = max(0, seen - 1500) if len(page.body) > most else 0
    if at:  # from the beginning of a line
        at = page.body.find("\n", at, at + 600) + 1 or at
    page.text = page.body[at:at + most]
    page.partly = len(page.body) > most
    return page


def stands(full: str, quote: str) -> tuple[int, int] | None:
    """From where to where these words stand in the text, or None. A few letters only count as a word of their own: "3 May" is not in "13 May"."""
    letters, where = flat(full)
    want, at = flat(quote)[0], -1
    while len(want) > 1:
        at = letters.find(want, at + 1)
        if at < 0:
            return None
        begin, end = where[at], where[at + len(want) - 1] + 1
        if len(want) > 11 or not (full[begin - 1:begin].isalnum() or full[end:end + 1].isalnum()):
            return begin, end
    return None


def readable(hit, letters: int) -> bool | None:
    """Are these words there to be read? None: they are out of sight now. False: only a hidden name of a small picture or button has them."""
    rows = lines_of(hit)
    return sum(r[2] for r in rows) > .15 * letters * max(r[3] for r in rows) if rows else None


def place_of(pattern, full: str, quote: str):
    """The place of these words on the page, exact to the letter, or None. full: all of its text. If they stand there more than once: where you can read them."""
    at = stands(full, quote)
    if not at:
        return None
    exact = full[at[0]:at[1]]
    hit, last = put_right(pattern.DocumentRange.FindText(exact, False, False), full, at[0], exact), None
    if not hit:  # broken over lines or links: its longest part
        part = max(re.split(r"[\n\ufffc]", exact), key=len).strip()
        return put_right(pattern.DocumentRange.FindText(part, False, False), full, at[0] + exact.find(part), part) if len(part) > 4 else None
    for _ in range(12):
        good = readable(hit, len(exact))
        if good:
            return hit
        last = last or (hit if good is None else None)
        begin = full.find(exact, at[0] + 1) if len(exact) > 11 else -1
        if begin < 0:
            break
        rest, at = pattern.DocumentRange, (begin, 0)
        rest.MoveEndpointByRange(0, hit, 1)
        hit = put_right(rest.FindText(exact, False, False), full, begin, exact)
        if not hit:
            break
    return last


def put_right(hit, full: str, begin: int, exact: str):
    """A browser miscounts paragraphs, so its answer can sit some letters off: read it back and shift it until it is right."""
    for _ in range(8 if hit else 0):
        got = hit.GetText(-1)
        if got == exact or not got:
            break
        near = [i for i in (full.rfind(got, 0, begin + len(got)), full.find(got, begin)) if i >= 0]
        if not near:
            break
        i = min(near, key=lambda place: abs(place - begin))
        hit.MoveEndpointByUnit(0, 0, begin - i)
        hit.MoveEndpointByUnit(1, 0, begin + len(exact) - i - len(got))
    return hit


def lines_of(hit) -> list:
    """Where its lines are now, in screen dots: x, y, width, height. Nothing for what the page doesn't show."""
    a = hit.GetBoundingRectangles() or ()
    return [(a[j], a[j + 1], a[j + 2], a[j + 3]) for j in range(0, len(a) - 3, 4) if a[j + 2] > 3 and a[j + 3] > 5]  # of what is just outside a browser tells a line one dot high


def scroller_of(hit, main):
    """The part inside the page that these words scroll in, or None when the whole page does."""
    auto, _ = windows.uia()
    one = hit.GetEnclosingElement()
    for _ in range(40):
        if not one or auto.CompareElements(one, main):
            return None
        way = one.GetCurrentPattern(10004)
        if way and way.QueryInterface(windows.uia()[1].IUIAutomationScrollPattern).CurrentVerticallyScrollable:
            return one
        one = auto.RawViewWalker.GetParentElement(one)
    return None


def before_it(hit) -> float:
    """How far from the start of its line these words begin, in screen dots."""
    first, line = lines_of(hit), hit.Clone()
    if not first:
        return 0.0
    line.MoveEndpointByRange(1, hit, 0)  # only its beginning
    line.ExpandToEnclosingUnit(3)
    x, y, _, h = first[0]
    return max(0.0, x - min((r[0] for r in lines_of(line) if abs(r[1] + r[3] / 2 - y - h / 2) < h * .6), default=x))


def past_it(hit) -> float:
    """How much too far to the right the last line reaches. In some PDFs the last letter of a piece of text says it is a lot wider than it is."""
    less, rows = hit.Clone(), lines_of(hit)
    less.MoveEndpointByUnit(1, 0, -1)
    short = lines_of(less)
    if not rows or not short or abs(short[-1][1] - rows[-1][1]) > rows[-1][3] / 2:
        return 0.0
    letter = rows[-1][0] + rows[-1][2] - short[-1][0] - short[-1][2]
    return letter - .35 * rows[-1][3] if letter > 1.3 * rows[-1][3] else 0.0


def bring_into_view(hit) -> list:
    """The ways to scroll a page to that place. A web page moves only when its paragraph asks for it."""
    def item():
        way = hit.GetEnclosingElement().GetCurrentPattern(10017)
        if way:
            way.QueryInterface(windows.uia()[1].IUIAutomationScrollItemPattern).ScrollIntoView()
    return [item, lambda: hit.ScrollIntoView(True)]
