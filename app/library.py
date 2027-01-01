"""What is in your files, so that he can find one by what it says (54), and answer from a whole folder (55).

An index on this PC only, local/library.db: which words stand on which page of which file, not the text itself. What he shows or sends
along with a question he reads from the file again at that moment. It is built while you are away from the PC, by a program of its own
that lets everything else go first, and it follows what you change. Never: hidden folders, those of programs and projects, files that
are called after passwords, keys or codes, files that hold several of those, and files that are only in the cloud. A password or card
number in any other file is left out."""

from __future__ import annotations

import ctypes
import json
import math
import os
import re
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QThread

import facts
import keep
import landing
import moves
import passages
import privacy
import semantic

KINDS = frozenset(".pdf .docx .pptx .xlsx .txt .md .html .htm .rst".split())
IMAGES = frozenset(".png .webp .bmp .tif .tiff".split())
PHOTO_IMAGES = frozenset(".jpg .jpeg".split())
SCREENSHOT_NAME = re.compile(r"screen ?shot|snip|capture|scan|receipt|invoice|ticket|bill", re.I)
SCREENSHOT_DIR = frozenset({"screenshots", "scans", "snips"})
LARGEST, MOST, FULL = {".pdf": 150_000_000, ".docx": 80_000_000, ".pptx": 200_000_000, **{e: 25_000_000 for e in IMAGES | PHOTO_IMAGES}}, 20_000, 400_000_000
PRIVATE = re.compile(r"pass ?wor[dt]|passwd|passphrase|passcode|credential|\bsecrets?\b|private ?key|recovery ?(?:key|code|phrase)|backup ?codes?|seed ?phrase|\b2fa\b|\blog ?ins?\b|\bpins?\b ?codes?|\bwallet\b|keepass|bitwarden|1password|lastpass|id_rsa|api ?keys?|\bprivate\b|\bdiary\b", re.I)
SMALL = facts.SMALL | frozenset("""file files document documents pdf pdfs explained explains explain explaining says said saying talks talked talking tells told mention mentions mentioned mentioning describes described covers covered contains contained containing
contain inside named called title find found search look looking show open read reading somewhere anywhere thing things stuff something part parts page pages slide slides word excel powerpoint presentation picture lecture where which who whose had written wrote text topic subject
folder folders my""".split())


def words_of(said: str) -> list[str]:
    """What to look for, in the order it was said."""
    out = re.findall(r"[^\W_]+(?:[-'’][^\W_]+)*", said.casefold())
    return list(dict.fromkeys(w for w in out if w not in SMALL and facts.stem(w) not in SMALL and (len(w) > 1 or w.isdigit())))


def term(word: str) -> str:
    """One word as the index wants it: also the words that begin with it, when it is long enough to mean something."""
    parts = re.findall(r"[^\W_]+", word)
    return "(" + " AND ".join(f'"{p}"' + "*" * (len(p) > 3) for p in parts) + ")"


def private(path: str) -> bool:
    parts = re.split(r"[\\/]", path)[1:]
    return any(PRIVATE.search(re.sub(r"[_-]+", " ", p)) for p in parts)


def without_secrets(text: str) -> tuple[str, int]:
    """The text with stars in the place of each password, key or card number, as long as it was, and how many there were."""
    spans = privacy.secrets_in(text)
    for a, b in spans:
        text = text[:a] + "*" * (b - a) + text[b:]
    return text, len(spans)


def cut(text: str) -> list[tuple[int, int]]:
    """In pieces that say one thing, not smaller than a paragraph of some lines."""
    out = []
    for a, b in passages.blocks(text, 1400):
        if out and b - out[-1][0] < 900:
            out[-1] = out[-1][0], b
        else:
            out.append((a, b))
    return [(a, b) for a, b in out if text[a:b].strip()]


def walk(roots, stop=lambda: False):
    """(path, size, changed) of every file he may read."""
    from filing import PROJECT, of_a_program
    waiting, seen, tops = list(roots), set(), {os.path.normcase(r) for r in roots}
    while waiting and not stop():
        folder = waiting.pop()
        key = os.path.normcase(folder)
        if key in seen:
            continue
        seen.add(key)
        try:
            with os.scandir(folder) as all_:
                here = list(all_)
        except OSError:
            continue
        names = {e.name.casefold() for e in here}
        if names & PROJECT or key not in tops and of_a_program(names):
            continue
        folder_name = os.path.basename(folder).casefold()
        for e in here:
            name = e.name.casefold()
            if name.startswith((".", "~$", "$")):
                continue
            try:
                info = e.stat(follow_symlinks=False)
                if info.st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM) or private(os.path.join("x", e.name)):
                    continue
                if e.is_dir(follow_symlinks=False):
                    if name not in landing.SKIP and not name.startswith("program files") and not e.is_junction():
                        waiting.append(e.path)
                else:
                    ext = os.path.splitext(name)[1]
                    want_file = ext in KINDS or ext in IMAGES or ext in PHOTO_IMAGES and (folder_name in SCREENSHOT_DIR or bool(SCREENSHOT_NAME.search(name)))
                    if want_file and 0 < info.st_size < LARGEST.get(ext, 3_000_000) and not info.st_file_attributes & moves.CLOUDY:
                        yield e.path, info.st_size, info.st_mtime_ns
            except OSError:
                continue


class Reader:
    """The program that reads."""

    def __init__(self, slow: bool) -> None:
        self.slow, self.one, self.lock = slow, None, threading.Lock()

    def read(self, path: str, page: int | None = None, seconds: float = 90, ocr: bool = False) -> dict:
        with self.lock:
            if self.one is None or self.one.poll() is not None:
                self.one = subprocess.Popen([str(Path(sys.executable).with_name("python.exe")), "-X", "utf8", str(Path(__file__).with_name("reading.py")), *(["slow"] if self.slow else [])],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, cwd=Path(__file__).parent)
            one = self.one
            watch = threading.Timer(seconds, one.kill)  # a file that never ends
            watch.start()
            try:
                one.stdin.write((json.dumps({"path": path, "page": page, "ocr": ocr}) + "\n").encode())
                one.stdin.flush()
                line = one.stdout.readline()
                return json.loads(line) if line else {"state": "bad", "pages": [], "of": 0}
            except (OSError, ValueError):
                return {"state": "bad", "pages": [], "of": 0}
            finally:
                watch.cancel()

    def end(self) -> None:
        if one := self.one:
            self.one = None
            try:
                one.stdin.close()
                one.wait(2)
            except (OSError, subprocess.TimeoutExpired):
                one.kill()
            one.stdout.close()


class Library:
    def __init__(self, folder: Path) -> None:
        self.file, self.local, self.guard = folder / "library.db", threading.local(), threading.RLock()

    # --- the index itself -------------------------------------------------------------------------------------------------------
    def db(self) -> sqlite3.Connection:
        """One for each thread."""
        if getattr(self.local, "db", None) is None:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            db = self.local.db = sqlite3.connect(self.file, timeout=10)
            try:
                db.executescript("""PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA cache_size=-4000;
                    CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, path TEXT UNIQUE COLLATE NOCASE, size INTEGER, changed INTEGER, state TEXT, of_ INTEGER);
                    CREATE TABLE IF NOT EXISTS parts(id INTEGER PRIMARY KEY, file INTEGER, page INTEGER, begin INTEGER, end_ INTEGER);
                    CREATE INDEX IF NOT EXISTS of_file ON parts(file);
                    CREATE TABLE IF NOT EXISTS vecs(id INTEGER PRIMARY KEY, v BLOB);
                    CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY COLLATE NOCASE);
                    CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(t, content='', contentless_delete=1, detail=column, tokenize='porter unicode61 remove_diacritics 2');""")
            except sqlite3.DatabaseError:  # damaged: it is only an index, so it is built again
                db.close()
                self.local.db = None
                traceback.print_exc()
                self.file.replace(self.file.with_name(f"library-damaged-{int(time.time())}.db"))
                return self.db()
        return self.local.db

    def shut(self) -> None:
        """This thread is done with it."""
        if getattr(self.local, "db", None) is not None:
            self.local.db.close()
            self.local.db = None

    def roots(self) -> list[str]:
        """Your own folders, and those that you asked him about."""
        mine = [p for _, p in keep.places()] + [r for r, in self.db().execute("SELECT path FROM roots")]
        return [p for p in dict.fromkeys(mine) if keep.near(p) and os.path.isdir(p)]

    def add_root(self, folder: str) -> None:
        if not any(moves.within(folder, r) for r in self.roots()):
            with self.guard, self.db() as db:
                db.execute("INSERT OR IGNORE INTO roots VALUES(?)", (folder,))

    def drop(self, db, number: int) -> None:
        db.execute("DELETE FROM words WHERE rowid IN (SELECT id FROM parts WHERE file=?)", (number,))
        db.execute("DELETE FROM vecs WHERE id IN (SELECT id FROM parts WHERE file=?)", (number,))
        db.execute("DELETE FROM parts WHERE file=?", (number,))
        db.execute("DELETE FROM files WHERE id=?", (number,))

    def waiting(self, roots=None, stop=lambda: False) -> list[tuple]:
        """What has to be read, the newest first. What is gone goes out of the index."""
        have = {p.casefold(): (n, s, c) for n, p, s, c in self.db().execute("SELECT id, path, size, changed FROM files")}
        todo, there = [], set()
        where = self.roots() if roots is None else roots
        for path, size, changed in walk(where, stop):
            there.add(path.casefold())
            if have.get(path.casefold(), (0, 0, 0))[1:] != (size, changed):
                todo.append((path, size, changed))
        if not stop():
            under = [os.path.normcase(r).rstrip("\\") + "\\" for r in where] if roots is not None else None
            gone = [n for p, (n, _, _) in have.items() if p not in there and (under is None or any(os.path.normcase(p).startswith(u) for u in under))]
            if gone:
                with self.guard, self.db() as db:
                    for n in gone:
                        self.drop(db, n)
        return sorted(todo, key=lambda t: -t[2])[:MOST]

    def take_in(self, path: str, size: int, changed: int, got: dict) -> str:
        """What the reader found goes into the index."""
        pages, state, secrets = [], got["state"], 0
        for page, text in got["pages"]:
            text, n = without_secrets(text)
            secrets += n
            pages.append((page, text))
        if secrets > 2 and secrets * 400 > sum(len(t) for _, t in pages):  # a list of passwords, whatever it is called
            pages, state = [], "private"
        with self.guard, self.db() as db:
            if old := db.execute("SELECT id FROM files WHERE path=?", (path,)).fetchone():
                self.drop(db, old[0])
            number = db.execute("INSERT INTO files(path, size, changed, state, of_) VALUES(?,?,?,?,?)", (path, size, changed, state, got["of"])).lastrowid
            name = re.sub(r"[_\W]+", " ", os.path.splitext(os.path.basename(path))[0])
            if state != "private":
                for page, a, b, words in [(-1, 0, 0, name + " " + re.sub(r"([a-z])([A-Z])", r"\1 \2", name)), *((page, a, b, text[a:b]) for page, text in pages for a, b in cut(text))]:
                    one = db.execute("INSERT INTO parts(file, page, begin, end_) VALUES(?,?,?,?)", (number, page, a, b)).lastrowid
                    db.execute("INSERT INTO words(rowid, t) VALUES(?,?)", (one, words))
                    vec = semantic.embed(words)
                    db.execute("INSERT INTO vecs(id, v) VALUES(?,?)", (one, vec.tobytes()))  # also an empty one, else the file counts as not done
        return state

    def without_meaning(self) -> list[tuple]:
        """Files read before he could search by meaning, or with another size of vector, the newest first: [(path, size, changed)]. Their text isn't kept, so they have to be read again."""
        rows = self.db().execute("""SELECT path, size, changed FROM files WHERE state='ok' AND id IN
            (SELECT p.file FROM parts p LEFT JOIN vecs v ON v.id = p.id WHERE v.id IS NULL OR length(v.v) != ?) ORDER BY changed DESC""", (semantic.DIM * 2,)).fetchall()
        out = []
        for path, size, changed in rows:
            try:
                info = os.stat(path)
            except OSError:
                continue
            if (info.st_size, info.st_mtime_ns) == (size, changed) and not info.st_file_attributes & moves.CLOUDY:  # a changed one is read anyway
                out.append((path, size, changed))
        return out

    def pending_ocr(self, under: str = "", place: str = "", limit: int = 12) -> list[tuple]:
        """Scanned PDFs and screenshots not yet OCR'd, newest first: [(path, size, changed)]."""
        rows = self.db().execute("SELECT path, size, changed FROM files WHERE state IN ('scan', 'image') ORDER BY changed DESC").fetchall()
        out = []
        for path, size, changed in rows:
            if under and not moves.within(path, under) or place and not moves.within(path, place):
                continue
            if os.path.isfile(path):
                out.append((path, size, changed))
                if len(out) >= limit:
                    break
        return out

    def told(self) -> dict:
        """What is in it, and how large it is."""
        if not self.file.exists():
            return {"files": 0, "scans": 0, "size": 0}
        db = self.db()
        states = dict(db.execute("SELECT state, count(*) FROM files GROUP BY state"))
        size = sum(f.stat().st_size for f in self.file.parent.glob(self.file.name + "*") if f.is_file())
        return {"files": states.get("ok", 0), "scans": states.get("scan", 0) + states.get("scan_none", 0), "size": size}

    def empty(self) -> None:
        with self.guard:
            db = self.db()
            with db:
                for table in ("files", "parts", "vecs", "roots"):
                    db.execute(f"DELETE FROM {table}")
                db.execute("INSERT INTO words(words) VALUES('delete-all')")
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    # --- looking in it ------------------------------------------------------------------------------------------------------------
    def look(self, words: list[str], under: str = "", kinds=frozenset(), since: float = 0, until: float = float("inf"), place: str = "", hybrid: bool = True) -> list[dict]:
        """Hybrid BM25 + local semantic vector search: {path, score, hits, parts: [(id, page, begin, end, score)], semantic}.
        words: a word can be several with | between them, then one of those is enough."""
        db, files, ways = self.db(), {}, [w for w in words if w][:12]
        for number, path, state, changed in db.execute("SELECT id, path, state, changed FROM files"):
            if under and not moves.within(path, under) or kinds and keep.KIND.get(os.path.splitext(path)[1][1:].lower(), "other") not in kinds or not since <= changed / 1e9 < until or place and not moves.within(path, place):
                continue
            files[number] = {"path": path, "state": state, "score": 0.0, "hits": set(), "parts": {}, "changed": changed / 1e9, "semantic": False, "sim": 0.0}
        if not files or not ways:
            return []
        found: dict[int, dict] = {}
        for i, way in enumerate(ways):
            query = " OR ".join(term(w) for w in way.split("|") if re.search(r"\w", w))
            rows = db.execute("SELECT w.rowid, bm25(words), p.file, p.page, p.begin, p.end_ FROM words w JOIN parts p ON p.id = w.rowid WHERE words MATCH ? ORDER BY bm25(words) LIMIT 4000", (query,)).fetchall() if query else []
            rows = [r for r in rows if r[2] in files]
            rare = math.log(1 + len(files) / max(1, len({r[2] for r in rows})))
            for one, rank, number, page, a, b in rows:
                part = found.setdefault(one, {"file": number, "page": page, "at": (a, b), "hits": set(), "score": 0.0})
                part["hits"].add(i)
                part["score"] += rare * (1 + min(3, -rank) / 6) * (1.6 if page == -1 else 1)
        for one, part in found.items():
            file = files[part["file"]]
            file["hits"] |= part["hits"]
            file["parts"][one] = part

        if hybrid and (q := semantic.embed_query(ways)) is not None:
            q32 = q.astype(np.float32)
            rows = db.execute("SELECT p.id, p.file, p.page, p.begin, p.end_, v.v FROM vecs v JOIN parts p ON p.id = v.id").fetchall()
            metas, vecs = [], []
            for pid, fnum, page, a, b, blob in rows:
                if fnum in files and files[fnum]["state"] != "private" and (arr := semantic.from_blob(blob)) is not None:
                    metas.append((pid, fnum, page, a, b))
                    vecs.append(arr)
            if vecs:
                has_exact = any(f["hits"] for f in files.values())
                sims = np.vstack(vecs).astype(np.float32) @ q32
                for idx, sim in enumerate(sims):
                    sval = float(sim)
                    if sval < semantic.SEMANTIC_MIN:
                        continue
                    pid, fnum, page, a, b = metas[idx]
                    file = files[fnum]
                    if sval > file["sim"]:
                        file["sim"] = sval
                    if pid in file["parts"]:
                        file["parts"][pid]["score"] *= 1.0 + 0.35 * sval
                    elif not has_exact and not file["hits"]:
                        part = file["parts"].setdefault(pid, {"file": fnum, "page": page, "at": (a, b), "hits": set(), "score": 0.0})
                        part["score"] = max(part["score"], sval * (1.15 if page == -1 else 1.0))
                        file["semantic"] = True

        out = []
        for file in files.values():
            if not file["hits"] and not file["semantic"]:
                continue
            if file["hits"]:
                best = sorted((p["score"] * max(1, len(p["hits"])) for p in file["parts"].values()), reverse=True)
                file["score"] = (best[0] + .25 * sum(best[1:4])) * (len(file["hits"]) / len(ways)) ** 1.5 * (1.0 + 0.2 * file["sim"])
            else:
                best = sorted((p["score"] for p in file["parts"].values()), reverse=True)
                file["score"] = 0.65 * (best[0] + .15 * sum(best[1:3]))
            file["parts"] = sorted(((n, p["page"], *p["at"], p["score"] * max(1, len(p["hits"]))) for n, p in file["parts"].items() if p["page"] != -1), key=lambda p: -p[4])
            out.append(file)
        return sorted(out, key=lambda f: -f["score"])


class Shelf(QThread):
    """Builds it, a file at a time, while nobody needs the PC."""

    def __init__(self, library: Library, on, quiet) -> None:
        super().__init__()
        self.library, self.on, self.quiet, self.alive = library, on, quiet, True
        self.reader, self.todo, self.old, self.looked, self.pause, self.rest, self.done = Reader(True), None, None, 0.0, 5000, 90, 0
        self.stopped = threading.Event()

    def run(self) -> None:
        try:
            while not self.stopped.wait(self.pause / 1000):
                try:
                    if self.on() and self.quiet() > self.rest and not busy():
                        self.go()
                    elif self.reader.one:
                        self.reader.end()
                except Exception:
                    traceback.print_exc()
                    self.stopped.wait(60)
        finally:
            self.reader.end()
            self.library.shut()

    def free(self) -> bool:
        return self.alive and self.on() and self.quiet() > self.rest

    def go(self) -> None:
        if not self.todo:
            if time.monotonic() - self.looked < 1200 and self.looked:
                return self.extra()
            self.todo, self.looked = self.library.waiting(stop=lambda: not self.free()), time.monotonic()
        while self.todo and self.free():
            path, size, changed = self.todo.pop(0)
            began = time.monotonic()
            if self.library.told()["size"] > FULL:
                self.todo = []
                break
            got = self.reader.read(path)
            if not self.alive or not self.on():
                return
            self.library.take_in(path, size, changed, got)
            self.done += 1
            self.stopped.wait(min(10, max(.05, time.monotonic() - began)))  # at work no more than half of the time
            if self.done % 25 == 0 and busy():
                return
        if not self.todo and self.free():
            self.extra()

    def extra(self) -> None:
        """When all is read: first the files without meaning, then the scans."""
        if self.old is None:
            self.old = self.library.without_meaning()
        while self.old:
            if not self.free() or self.library.told()["size"] > FULL:
                return
            path, size, changed = self.old.pop(0)  # each once: one that can't be read now keeps what is known of it
            began = time.monotonic()
            got = self.reader.read(path)
            if not self.alive or not self.on():
                return
            if got["state"] == "ok":
                self.library.take_in(path, size, changed, got)
                self.done += 1
            self.stopped.wait(min(10, max(.05, time.monotonic() - began)))
            if self.done % 25 == 0 and busy():
                return
        self.ocr_idle()

    def ocr_idle(self) -> None:
        """Lazily OCR scanned PDFs and screenshots while the PC is idle, one at a time."""
        pending = self.library.pending_ocr(limit=20)
        if not pending:
            return self.reader.end()
        for path, size, changed in pending:
            if not self.free() or self.library.told()["size"] > FULL:
                return
            began = time.monotonic()
            got = self.reader.read(path, seconds=90, ocr=True)
            if not self.alive or not self.on():
                return
            self.library.take_in(path, size, changed, got)
            self.done += 1
            self.stopped.wait(min(15, max(.1, time.monotonic() - began)))
            if busy():
                return

    def end(self) -> None:
        self.alive = False
        self.stopped.set()
        if self.reader.one:
            self.reader.one.kill()
        self.wait(3000)


def busy() -> bool:
    """Something else is hard at work, or the PC runs on its battery."""
    kernel, power, now = ctypes.WinDLL("kernel32"), (ctypes.c_ubyte * 12)(), []
    if kernel.GetSystemPowerStatus(ctypes.byref(power)) and power[0] == 0:
        return True
    for _ in range(2):
        times = [ctypes.c_ulonglong() for _ in range(3)]
        kernel.GetSystemTimes(*map(ctypes.byref, times))
        now.append([t.value for t in times])
        time.sleep(.5 if len(now) == 1 else 0)
    idle, all_ = now[1][0] - now[0][0], now[1][1] - now[0][1] + now[1][2] - now[0][2]
    return all_ > 0 and 1 - idle / all_ > .45


def snippet(text: str, words: list[str], most: int = 190) -> str:
    """The sentence in which most of these words stand, falling back to semantic similarity."""
    query = " ".join(words).replace("|", " ")
    want = facts.stems(query)
    lines = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"])|\n\s*\n|(?<=[a-z,;])\n(?=[A-Z][a-z]+ [A-Z])", text) if len(s.split()) > 2] or [text]
    exact = max(lines, key=lambda s: (facts.alike(want, facts.stems(s)), -len(s)))
    best = exact if facts.alike(want, facts.stems(exact)) else max(lines, key=lambda s: (semantic.similarity(s, query), -len(s)))
    line = " ".join(best.split())
    if len(line) <= most:
        return line
    at = min((m.start() for w in want if (m := re.search(re.escape(w), line, re.I))), default=0)
    a = max(0, min(at - most // 3, len(line) - most))
    a = line.find(" ", a) + 1 if a else 0
    b = line.rfind(" ", a, a + most) if a + most < len(line) else len(line)
    return line[a:b]
