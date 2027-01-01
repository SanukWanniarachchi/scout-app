"""A small program of its own that reads files for library.py, one at a time, when Windows has nothing better to do.

Apart from Kettle, so that a damaged file can't take him down, what it needs is free again as soon as it ends, and Windows lets
everything else go first: the processor, the disk and the memory. A line in: {"path": …}. A line out: {"state": …, "pages": [[1, "words"], …], "of": 3}."""

from __future__ import annotations

import ctypes
import json
import re
import sys
from pathlib import Path

PAGES, OCR_PAGES, OCR_SIDE = 800, 15, 1600
IMAGE_EXTS = frozenset(".png .jpg .jpeg .webp .bmp .tif .tiff".split())


def read(path: str, only: int | None = None, ocr: bool = False) -> dict:
    """state: ok, scan (pages without words), scan_none, image, image_none, locked, bad or none. only: just that page."""
    end = Path(path).suffix.casefold()
    if end == ".pdf":
        return pdf(path, only, ocr)
    if end in IMAGE_EXTS:
        return image_ocr(path) if ocr else {"state": "image", "pages": [], "of": 0}
    import document
    try:
        text = document.read_document(path).text
    except document.Trouble as e:
        return {"state": "none" if "no words" in f"{e.title}{e.text}" else "bad", "pages": [], "of": 0}
    if end in (".html", ".htm"):
        import html
        text = html.unescape(re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", " ", text))))
    if end == ".pptx":
        parts = re.split(r"(?m)^\[Slide (\d+)\]\n", text)
        pages = [[int(n), words.strip()] for n, words in zip(parts[1::2], parts[2::2])]
    else:
        pages = [[0, text]]
    return {"state": "ok" if any(w.strip() for _, w in pages) else "none", "pages": [p for p in pages if only is None or p[0] == only], "of": len(pages) if end == ".pptx" else 0}


def image_ocr(path: str) -> dict:
    """Local Windows OCR on one screenshot or picture."""
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
        import page
        with Image.open(path) as opened, ImageOps.exif_transpose(opened) as img:
            img.thumbnail((OCR_SIDE, OCR_SIDE))
            text = page.words_in(img).strip()
    except (OSError, ValueError, UnidentifiedImageError):
        return {"state": "bad", "pages": [], "of": 0}
    if len(text) >= 12:
        return {"state": "ok", "pages": [[0, text]], "of": 0}
    return {"state": "image_none", "pages": [], "of": 0}


def pdf(path: str, only: int | None, ocr: bool = False) -> dict:
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(path)
    except pdfium.PdfiumError as e:
        return {"state": "locked" if "assword" in str(e) else "bad", "pages": [], "of": 0}
    try:
        out, much = [], len(doc)
        if not ocr:
            for n in [only - 1] if only and only <= much else range(min(much, PAGES)):
                try:
                    p = doc[n]
                    words = p.get_textpage()
                    text = words.get_text_bounded(errors="ignore").replace("\r\n", "\n").replace("\ufffe", "-").strip()
                    words.close(), p.close()
                except pdfium.PdfiumError:
                    continue
                if text:
                    out.append([n + 1, text])
            return {"state": "ok" if sum(len(t) for _, t in out) > 20 * max(1, min(3, much)) or only else "scan", "pages": out, "of": much}
        import page as ocr_page
        indices = [only - 1] if only and 1 <= only <= much else range(min(much, OCR_PAGES))
        for n in indices:
            try:
                p = doc[n]
                longest = max(p.get_size())
                if longest <= 0:
                    p.close()
                    continue
                bitmap = p.render(scale=min(2.5, OCR_SIDE / longest), fill_color=(255, 255, 255, 255))
                try:
                    with bitmap.to_pil() as img:
                        text = ocr_page.words_in(img).strip()
                finally:
                    bitmap.close()
                    p.close()
            except (pdfium.PdfiumError, OSError, ValueError):
                continue
            if text:
                out.append([n + 1, text])
        ok = sum(len(t) for _, t in out) >= (1 if only else 12)
        return {"state": "ok" if ok else "scan_none", "pages": out if ok else [], "of": much}
    finally:
        doc.close()


def main() -> None:
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    slow = "slow" in sys.argv
    kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x100000 if slow else 0x4000)  # everything else goes first; or a little less than usual, when you are waiting
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stdin.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        try:
            ask = json.loads(line)
            got = read(ask["path"], ask.get("page"), bool(ask.get("ocr", False)))
        except Exception as e:  # one file that can't be read is not the end
            got = {"state": "bad", "pages": [], "of": 0, "why": repr(e)[:200]}
        sys.stdout.write(json.dumps(got) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
