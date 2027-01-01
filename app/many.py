"""Many pictures at once: which of these is the best looking, which ones show the sea. He looks at all that you mean, small ones together on a few sheets, and says how many
he has seen. A sheet of thirty costs as much as one large picture. Never on the thread that draws him."""

from __future__ import annotations

import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import document
import files
import selection
from jobs import Trouble

ALONE = 3                  # so many go along one by one, as large as he can see them
TILES, SHEETS = 30, 5      # on one sheet, and how many sheets for one question
MOST = TILES * SHEETS
WIDE, HIGH = 1440, 900     # dots of a sheet; it costs about as many tokens as wide x high / 750
ENDS = document.PICTURES | {".bmp", ".gif", ".tif", ".tiff", ".ico", ".jfif"}
JUDGED = re.compile(r"\b(?:which|what|best|better|nicest|prettiest|most|least|looks?|looking|show|shows|with|like|favou?rite|choose|pick|compare|colou?rs?|dark\w*|light\w*|suits?|fits?|same|similar|sharp\w*|blurr\w*)\b", re.I)
PICTURES = re.compile(r"\b(?:pictures?|photos?|images?|wallpapers?|screenshots?|backgrounds?)\b", re.I)


@dataclass
class Many:
    """The pictures he looked at, in their order: number 1 is the first."""
    things: list = field(default_factory=list)
    lost: list = field(default_factory=list)   # the names of those that he couldn't open
    count: int = 0                             # how many were meant
    sheets: list = field(default_factory=list)  # JPEG
    lines: list = field(default_factory=list)  # what he knows of each

    @property
    def told(self) -> str:
        """How many he really saw: under every answer."""
        n = len(self.things)
        seen = f"I looked at {'both' if n == 2 else f'all {n}'} pictures." if n == self.count else f"I looked at {n} of the {self.count} pictures" + (f", the first {n + len(self.lost)}." if n + len(self.lost) < self.count else ".")
        return seen + (f" I couldn't open {', '.join(self.lost[:3])}{f' and {len(self.lost) - 3} more' if len(self.lost) > 3 else ''}." if self.lost else "")

    @property
    def names(self) -> str:
        """For Claude: what goes with each number. No folder is ever named."""
        return "THE PICTURES, by the number at the top left of each:\n" + "\n".join(self.lines)

    def picked(self, numbers) -> list:
        return [self.things[n - 1] for n in dict.fromkeys(numbers) if 0 < n <= len(self.things)]


def is_picture(it) -> bool:
    if not isinstance(it, dict) or it.get("folder") or it.get("holds") or it["kind"] not in ("file", "shell"):
        return False
    return os.path.splitext(it.get("path") or it.get("id") or it["name"])[1].casefold() in ENDS


def in_folder(it: dict) -> list:
    """The pictures that lie right in that folder."""
    import filing
    import keep
    return [one for p in filing.lying_in(it["path"]) if is_picture(one := keep.Store.of_file(p))]


def about_pictures(asked: str) -> bool:
    """Is it a question for which he has to see them, not only their names?"""
    return bool(PICTURES.search(asked) and JUDGED.search(asked))


def small(it: dict, wide: int, high: int):
    """(the picture, that small, what he knows of it); None when it can't be opened."""
    from PIL import Image, ImageOps
    try:
        path = it["path"] if it.get("path") else selection.lend(it)["path"]
        with Image.open(path) as one:
            full = one.size
            one.draft("RGB", (wide * 2, high * 2))  # a large photo is read at an eighth of its size, which is many times faster
            image = ImageOps.exif_transpose(one)
            if full[0] < full[1] and image.size[0] > image.size[1] or full[0] > full[1] and image.size[0] < image.size[1]:
                full = full[1], full[0]
            image.thumbnail((wide, high), Image.Resampling.LANCZOS)
            if image.mode not in ("RGB", "L"):
                layer = image.convert("RGBA")
                image = Image.new("RGB", layer.size, "white")
                image.paste(layer, mask=layer.getchannel("A"))
            there = os.stat(path)
            return image.convert("RGB"), f"{json.dumps(it['name'][:80], ensure_ascii=False)}, {full[0]} x {full[1]}, {files.size(there.st_size)}, {time.strftime('%Y-%m-%d', time.localtime(there.st_mtime))}"
    except (Trouble, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as e:
        print("A picture that can't be opened:", os.path.splitext(it["name"])[1], repr(e)[:80], flush=True)
        return None


def shape(n: int) -> tuple[int, int]:
    """(columns, rows) for so many on one sheet, so that each is as large as can be."""
    return max(((c, math.ceil(n / c)) for c in range(1, n + 1)), key=lambda s: min(WIDE / s[0] / 1.5, HIGH / s[1]))


def look(things: list, job=None) -> Many:
    """In a job: all of them on sheets, each with its number."""
    from PIL import Image, ImageDraw, ImageFont
    some, out = things[:MOST], Many(count=len(things))
    sheets = math.ceil(len(some) / TILES)
    each = math.ceil(len(some) / sheets)
    cols, rows = shape(each)
    wide, high = WIDE // cols, HIGH // rows
    got = []
    with ThreadPoolExecutor(4) as pool:
        for n, one in enumerate(pool.map(lambda it: small(it, wide - 6, high - 6) if not job or job.going else None, some), 1):
            got.append(one)
            if job and (n % 5 == 0 or n == len(some)):
                job.tell(f"{n} of {len(some)}")
    if job and not job.going:
        raise Trouble("Stopped")
    good = [(it, *one) for it, one in zip(some, got) if one]
    out.lost = [it["name"] for it, one in zip(some, got) if not one]
    if not good:
        raise Trouble("I couldn't open any of these pictures", f"{', '.join(out.lost[:3])}: they may be damaged, or of a kind that I can't read.")
    font = ImageFont.load_default(max(14, min(26, high // 8)))
    for at in range(0, len(good), each):
        part = good[at:at + each]
        used = math.ceil(len(part) / cols)
        sheet = Image.new("RGB", (cols * wide if len(part) >= cols else len(part) * wide, used * high), "#808080")
        draw = ImageDraw.Draw(sheet)
        for i, (it, image, line) in enumerate(part):
            x, y, n = i % cols * wide, i // cols * high, at + i + 1
            sheet.paste(image, (x + (wide - image.width) // 2, y + (high - image.height) // 2))
            box = draw.textbbox((x + 8, y + 5), str(n), font=font)
            draw.rectangle((box[0] - 5, box[1] - 4, box[2] + 5, box[3] + 4), fill="black")
            draw.text((x + 8, y + 5), str(n), font=font, fill="white")
            out.things.append(it)
            out.lines.append(f"{n}. {line}")
        out.sheets.append(document._jpeg(sheet))
    return out
