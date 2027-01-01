"""Finding things again: a file by what is in it (54), an answer in a whole folder (55), and what you had open some days ago (63).

The first and the last are done on this PC, without Claude. For a question about a folder the pieces that fit it best are looked up
here, and only those go along with it, once. Every point of the answer names its file and page, and a click opens it there with the sentence marked."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes
from dataclasses import replace
from pathlib import Path

import ask as claude_asks
import claude
import facts
import find
import keep
import library
import moves
import privacy
import shapes
import windows
from follow import Want
from jobs import Trouble
from page import flat
from past import long
from parts import Part

MATERIAL, EACH = 16_000, 6  # letters that go along with a question about a folder, and how many pieces of one file at most
NOW = 60  # so many files that are new or changed he reads while you wait
FOLDER = ('{"none":false,"head":"the answer itself in max 8 words","answer":"the whole answer, max 70 words","points":[{"say":"one point of the answer, max 24 words","from":3,"quote":"the words that show it, copied EXACTLY, 5 to 30 words"}]}\n'
          "The user asks something about a folder of their own files. You get the PIECES of those files that fit the question best, each with its number, file and page. Answer ONLY from those pieces. "
          "points: 1 to 6, each resting on one piece, with its number in from; each quote stands word for word in ONE unbroken sentence of that piece. When two files say different things, say so and give both. "
          "none: true when the pieces don't hold the answer. Then say in answer, in one sentence, what those files are about instead, and leave points empty. Never fill in from what you know yourself. "
          "In what you write call them their files, never pieces, and leave the numbers out.")
BROWSERS = ("msedge.exe", "chrome.exe", "brave.exe", "vivaldi.exe", "opera.exe", "firefox.exe")


def pdf_program() -> str:
    """What Windows opens a PDF with."""
    much, name = wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
    ok = ctypes.WinDLL("shlwapi").AssocQueryStringW(0, 2, ".pdf", "open", name, ctypes.byref(much)) == 0
    return name.value if ok and os.path.isfile(name.value) else ""


def open_at(path: str, page: int, program: str) -> list[str] | None:
    """How that program is told to open it at that page. None: there is no way, so it opens at its beginning."""
    exe = os.path.basename(program).casefold()
    if page < 2 or not path.lower().endswith(".pdf"):
        return None
    if exe in BROWSERS:
        return [program, f"{Path(path).as_uri()}#page={page}"]
    if exe in ("acrobat.exe", "acrord32.exe"):
        return [program, "/A", f"page={page}", path]
    if exe == "sumatrapdf.exe":
        return [program, "-page", str(page), path]
    return None


def asked_words(what: str) -> list[str]:
    """What you said, as words to look for. From Claude: "LoRaWAN|long range radio, sensor|node"."""
    if "|" in what:
        return [w.strip() for w in what.split(",") if w.strip()]
    return library.words_of(what)


def day_of(said: str) -> tuple[float, float]:
    w = find.wish(re.sub(r"\bthis (?:week|month)\b", "", re.sub(r"\b(?:earlier|before|this noon|tonight)\b", "today" if "today" in said else "", f"on {said}")))
    return w.since, w.until


class Finding(Part):
    """Part of Skills."""
    shelf = None

    def start_library(self) -> None:
        self.shelf = library.Shelf(self.skills.library, lambda: self.skills.likes.get("library", True) is not False, self.him.quiet)
        self.shelf.start()

    def library_off(self) -> bool:
        return self.skills.likes.get("library", True) is False

    # --- in a job ----------------------------------------------------------------------------------------------------------------
    def bring_up(self, job, reader, roots=None, most: int = NOW, seconds: float = 25) -> int:
        """Reads what is new or changed, as far as that goes quickly. Gives how many are still to be read."""
        todo = self.skills.library.waiting(roots, lambda: not job.going)
        if len(todo) > most:
            return len(todo)
        until = time.monotonic() + seconds
        for n, (path, size, changed) in enumerate(todo):
            if not job.going or job.halted or time.monotonic() > until:
                return len(todo) - n
            job.tell(f"Reading {n + 1} of {len(todo)}: {os.path.basename(path)[:50]}")
            self.skills.library.take_in(path, size, changed, reader.read(path, seconds=40))
        return 0

    @staticmethod
    def piece(reader, path: str, page: int, a: int, b: int) -> str:
        """The words of a piece, from the file as it is now."""
        low = path.lower()
        is_img = os.path.splitext(low)[1] in (library.IMAGES | library.PHOTO_IMAGES)
        got = reader.read(path, page if low.endswith((".pdf", ".pptx")) else None, 30, ocr=is_img)
        text = next((t for n, t in got["pages"] if n == page), "")
        if not text and low.endswith(".pdf"):
            got = reader.read(path, page, 30, ocr=True)
            text = next((t for n, t in got["pages"] if n == page), "")
        clean = library.without_secrets(text)[0]
        return clean[a:b] if a < len(clean) else clean[:1400]

    @staticmethod
    def ocr_pending(job, reader, lib, under: str = "", place: str = "", limit: int = 12, seconds: float = 20) -> int:
        """Lazily OCR pending scanned PDFs and screenshots on demand within a time budget."""
        pending = lib.pending_ocr(under, place, limit)
        until, did = time.monotonic() + seconds, 0
        for n, (path, size, changed) in enumerate(pending):
            if not job.going or job.halted or time.monotonic() > until:
                break
            job.tell(f"Reading scan {n + 1} of {len(pending)}: {os.path.basename(path)[:45]}")
            lib.take_in(path, size, changed, reader.read(path, seconds=40, ocr=True))
            did += 1
        return did

    # --- a file by what is in it (54) -----------------------------------------------------------------------------------------------
    def do_findin(self, ask, said: str) -> None:
        """what: the words that stand in it. who, on: its kind, place or day."""
        words = asked_words(ask.what.strip() or ask.look)  # Claude can give them as what to look for
        if not words:
            return self.talk.type("", lambda more: self.do_findin(type(ask)("findin", more, who=ask.who, on=ask.on), said), "What is it about?")
        if self.library_off():
            return self.talk.words("I don't look inside your files", "You switched that off in my settings, under Memory. I can still find a file by its name.", said=said, reply=True, mood="present", life=12)
        self.find_inside(words, find.wish(f"{ask.on} {ask.who}"), said, open_=ask.open or bool(re.match(r"\W*(?:\w+\W+){0,3}?open\b", said, re.I)), rule=bool(self.skills.rule))

    def find_inside(self, words: list, wish, said: str, open_: bool = False, rule: bool = False, all_of: bool = False, m=None) -> None:
        about = ", ".join(w.split("|")[0] for w in words)[:60]

        def work(job):
            reader = library.Reader(False)
            try:
                left = self.bring_up(job, reader, None, 10**6 if all_of else NOW, 900 if all_of else 25)
                place = next((p for n, p in keep.places() if n == wish.place), "") if wish.place else ""
                hits = self.skills.library.look(words, "", wish.kinds, wish.since, wish.until, place)
                need, guessed = max(1, (len(words) + 1) // 2), any("|" in w for w in words)  # of the words that Claude thought of, the first is the one that counts
                if left and not hits:  # he has not read everything yet, but a name can say it already
                    hits = [{"path": f["path"], "score": 1.0, "hits": set(range(len(words))), "parts": []} for w in words for one in w.split("|") for f in find.newest(find.Wish(kinds=wish.kinds, words=frozenset(find.pieces(one.casefold()))), seconds=2, stop=lambda: not job.going)[0]]
                    hits = list({h["path"]: h for h in hits}.values())
                hits = [h for h in hits if (len(h["hits"]) >= need or guessed and 0 in h["hits"] or h.get("semantic")) and os.path.exists(h["path"])]
                if not hits and self.ocr_pending(job, reader, self.skills.library, "", place):
                    hits = self.skills.library.look(words, "", wish.kinds, wish.since, wish.until, place)
                    hits = [h for h in hits if (len(h["hits"]) >= need or guessed and 0 in h["hits"] or h.get("semantic")) and os.path.exists(h["path"])]
                hits = [h for h in hits if h["score"] >= .3 * hits[0]["score"]][:5]
                scans = [] if hits else [p for p, in self.skills.library.db().execute("SELECT path FROM files WHERE state IN ('scan', 'scan_none') ORDER BY changed DESC")]
                if not hits and rule and not left and claude.ON:
                    raise Trouble(f"I find nothing about {about} inside your files", "The files are looked through by the very words. Other words for the same thing may stand there.")
                out = []
                for h in hits:
                    job.tell(f"Looking in {os.path.basename(h['path'])[:50]}")
                    page, text = 0, ""
                    if h["parts"]:
                        _, page, a, b, _ = h["parts"][0]
                        text = library.snippet(self.piece(reader, h["path"], page, a, b), words)
                    out.append({**h, "page": page, "text": text})
                return out, left, scans, self.skills.library.told()["files"]
            finally:
                reader.end()
                self.skills.library.shut()

        def done(m, got):
            hits, left, scans, many = got
            more = [(f"Read the other {left} now", lambda m: self.find_inside(words, wish, said, open_, all_of=True, m=m))] if left else []
            unread = f"I have read {many} of about {many + left} files so far. I go on when you are away." if left else ""
            if not hits:
                lies = f"{len(scans)} PDF{'s are scans' if len(scans) > 1 else ' is a scan'} without words, so I can't look in {'those' if len(scans) > 1 else 'it'}: {', '.join(os.path.basename(p) for p in scans[:3])}{' and more' if len(scans) > 3 else ''}." if scans else ""
                return self.skills.reach.show(m, f"I find nothing about {about}", "\n".join(filter(None, (f"Not inside the {many} files that I know." if many else "", unread, lies))), [*more, ("Look in another folder", lambda m: self.another_folder(words, wish, said, m))], said, reply=True, mood="fail", seconds=2)
            items = [keep.Store.of_file(h["path"]) for h in hits]
            self.talk.this, self.skills.steps.made_last = items[0], items
            if self.skills.steps.now_step:
                self.skills.steps.now_step[1].seen = "Found: " + ", ".join(i["name"] for i in items)
            if open_ and (len(hits) == 1 or hits[0]["score"] > 1.6 * hits[1]["score"]) and (len(hits[0]["hits"]) == len(words) or 0 in hits[0]["hits"] and any("|" in w for w in words)):
                m = m if m and m.out else self.talk.words("", said=said, reply=True)
                m.say(f"Opening {items[0]['name']}", hits[0]["text"], life=6, pic=items[0], said=said, reply=True, mood="point", seconds=1.5)
                return self.open_place(items[0], hits[0]["page"], hits[0]["text"], m)
            rows = [(i["name"], self.page_words(h["page"], h["path"]) or moves.place(os.path.dirname(h["path"])), h["text"] or f"Its name says it. In {moves.place(os.path.dirname(h['path']))}.") for i, h in zip(items, hits)]
            shape = shapes.Places("It is in this one" if len(hits) == 1 else f"{len(hits)} files say something about it", rows, "\n".join(filter(None, (unread, "Click one to open it there."))), mark=" ".join(words).replace("|", " "))
            shape.pick = lambda i: self.open_place(items[i], hits[i]["page"], hits[i]["text"], m_) if i is not None else self.skills.spot.stop_pointing(back=False)
            m_ = m if m and m.out else self.talk.words("", said=said, reply=True)
            m_.say(shape.title, "", [("Show the folder", lambda m: self.talk.folder_of(items[max(0, shape.on or 0)], m)), *more], said=said, reply=True, mood="found", seconds=1.6, shape=shape)
        self.jobs.go("Reading your files" if all_of else "Looking inside your files", work, done, said, m)

    def another_folder(self, words, wish, said, m) -> None:
        m.put()

        def go(name):
            def found(_, got):
                if not got:
                    return self.talk.words(f"I see no folder “{name[:40]}”", "Say where it is, like: Study on the D drive.", said=said, reply=True, mood="fail", life=9)

                def add(folder):
                    def work(job):
                        self.skills.library.add_root(folder)
                        self.skills.library.shut()
                    self.jobs.go("", work, lambda *_: self.find_inside(words, wish, said, all_of=True), said, quiet=True)
                add(got[0]) if len(got) == 1 else self.skills.reach.choose_one("Which folder?", "", [(f"{moves.place(p)}, in {moves.place(os.path.dirname(p))}"[:44], lambda p=p: add(p)) for p in got[:4]], said)
            self.jobs.go("", lambda job: self.skills.filing.folders_of(name, "", lambda: not job.going), found, said, quiet=True)
        self.talk.type("", go, "Which folder?")

    @staticmethod
    def page_words(page: int, path: str) -> str:
        return "" if page < 1 else f"slide {page}" if path.lower().endswith(".pptx") else f"page {page}"

    def open_place(self, it: dict, page: int, quote: str, m) -> None:
        """Opens it there, and marks the sentence as soon as you see it."""
        how = open_at(it["path"], page, pdf_program()) if page > 1 else None
        want = {0: Want("words", quote)} if quote else {}

        def start():
            if how:
                try:
                    subprocess.Popen(how, creationflags=subprocess.CREATE_NO_WINDOW)
                    return True
                except OSError as e:
                    print("It could not be opened at its page:", repr(e), flush=True)
            return self.him.bag.launch(it)
        self.skills.spot.open_and_mark(it, m, want, start=start)

    # --- a whole folder (55) --------------------------------------------------------------------------------------------------------------
    def do_askfolder(self, ask, said: str) -> None:
        """what: the question. on or a thing of the list: the folder; else the one in front."""
        given, snap = next((i["path"] for i in ask.things or [] if isinstance(i, dict) and i.get("folder")), ""), self.skills.meant.snap()
        if not ask.what.strip() and self.skills.steps.now_step and self.skills.rule == "":  # his whole sentence is the question then
            ask = replace(ask, what=said)
        if not ask.what.strip():
            return self.talk.type("", lambda words: self.do_askfolder(type(ask)("askfolder", words, on=ask.on, who=ask.who, things=ask.things), said), "What do you want to know?")

        def work(job):
            if given:
                return [given]
            near, name = self.skills.meant.look_round(snap, job).near, ask.on or ask.who or ask.look
            got = self.skills.filing.folders_of(name, near, lambda: not job.going) if name and not re.fullmatch(r"(?:this|that|the|it|here)(?: folder)?", name.strip(), re.I) else [near] if near else []
            if not got:
                raise Trouble(f"I see no folder “{name[:40]}”" if name else "Which folder do you mean?", "Open it in File Explorer, or name it.")
            return got

        def done(_, got):
            if len(got) == 1:
                return self.ask_folder(got[0], ask.what, said)
            self.skills.reach.choose_one("Which folder?", "", [(f"{moves.place(p)}, in {moves.place(os.path.dirname(p))}"[:44], lambda p=p: self.ask_folder(p, ask.what, said)) for p in got[:4]], said)
        self.jobs.go("", work, done, said, quiet=True)

    def ask_folder(self, folder: str, asked: str, said: str, before: str = "") -> None:
        name, subject = moves.place(folder), self.skills.recall.dealt()

        def work(job):
            reader = library.Reader(False)
            lib = self.skills.library
            try:
                if self.library_off():  # only for this question, and gone again after it
                    import tempfile
                    with tempfile.TemporaryDirectory(prefix="kettle-", ignore_cleanup_errors=True) as at:
                        lib = library.Library(Path(at))
                        try:
                            return self.from_folder(lib, folder, asked, before, reader, job)
                        finally:
                            lib.shut()
                lib.add_root(folder)
                return self.from_folder(lib, folder, asked, before, reader, job)
            finally:
                reader.end()
                self.skills.library.shut()

        def done(m, got):
            answer, pieces, left, scans, many = got
            note = "\n".join(filter(None, (f"I read {many} files, {left} were too many for now." if left else "", f"{scans} scan{'s have' if scans > 1 else ' has'} no words, so I couldn't look in {'those' if scans > 1 else 'it'}." if scans else "")))
            on = keep.Store.of_file(folder)
            words = answer["answer"]
            one = self.skills.recall.had(subject, asked, words, on=on)
            ask_more = ("Ask more", lambda m: self.talk.type("", self.skills.recall.more(one, lambda more: self.ask_folder(folder, more, more, f"{asked}\n{words}")), "Ask more"))
            if answer["none"]:
                self.skills.spot.basis = self.talk.now, None, (), ()
                return m.say(f"That isn't in {name}", "\n".join(filter(None, (words, f"I looked in {many} file{'s' * (many != 1)}." if not left else "", note))), self.skills.recall.with_subject([ask_more, ("Ask without it", lambda m: (m.put(), self.skills.looks.ask_alone(asked, asked)))]), said=said, reply=True, mood="ask", seconds=2)
            self.skills.spot.basis = self.talk.now, None, tuple(p["quote"] for p in answer["points"] if p["quote"]), ()
            rows = [(p["say"], "", ", ".join(filter(None, (os.path.basename(p["path"]), self.page_words(p["page"], p["path"]))))) for p in answer["points"]]
            head, rest = claude_asks.headed(answer)
            shape = shapes.Places(head, rows, "\n".join(filter(None, ("Click one to see it in its file.", note))), intro=rest if len(rows) != 1 or words != rows[0][0] else "", source=True)
            shape.pick = lambda i: self.open_place(keep.Store.of_file(answer["points"][i]["path"]), answer["points"][i]["page"], answer["points"][i]["quote"], m) if i is not None else self.skills.spot.stop_pointing(back=False)
            m.say(shape.title, "", self.skills.recall.with_subject([ask_more, ("Copy", lambda m: self.skills.handy.copy(shape.words(), m)), ("Save", lambda m: self.skills.handy.save(f"{asked[:60]}", shape.words(), m))]), said=said, reply=True, mood="present", seconds=1.4, shape=shape)
        self.jobs.go(f"Looking in {name}", work, done, said, pic=keep.Store.of_file(folder))

    def from_folder(self, lib, folder: str, asked: str, before: str, reader, job) -> tuple:
        todo = lib.waiting([folder], lambda: not job.going)
        until, left = time.monotonic() + 90, 0
        for n, (path, size, changed) in enumerate(todo):
            if not job.going:
                raise Trouble("Stopped")
            if time.monotonic() > until:
                left = len(todo) - n
                break
            job.tell(f"Reading {n + 1} of {len(todo)}: {os.path.basename(path)[:50]}")
            lib.take_in(path, size, changed, reader.read(path, seconds=40))
        if time.monotonic() < until:
            self.ocr_pending(job, reader, lib, under=folder, seconds=max(10.0, until - time.monotonic()))
        states = [(p, s) for p, s in lib.db().execute("SELECT path, state FROM files") if moves.within(p, folder)]
        many, scans = sum(s == "ok" for _, s in states), sum(s in ("scan", "scan_none") for _, s in states)
        if not many:
            raise Trouble(f"I can't read anything in {moves.place(folder)}", f"{scans} file{'s are scans' if scans > 1 else ' is a scan'} without words." if scans else "I read PDF, Word, PowerPoint, text and web pages.")
        words = library.words_of(f"{asked} {before.splitlines()[0] if before and len(library.words_of(asked)) < 3 else ''}")
        pieces = self.best_pieces(lib, folder, words)
        job.tell(f"Reading {len({p['path'] for p in pieces})} file{'s' * (len({p['path'] for p in pieces}) != 1)} that fit")
        out, size = [], 0
        for one in pieces:
            text = privacy.hide_secrets(self.piece(reader, one["path"], one["page"], *one["at"])).strip()
            job.page(text)
            if text and size + len(text) < MATERIAL * 1.15:
                out.append({**one, "text": text})
                size += len(text)
        told = "\n\n".join(f"[{n}] {os.path.basename(p['path'])}{', ' + self.page_words(p['page'], p['path']) if p['page'] > 0 else ''}:\n{p['text']}" for n, p in enumerate(out, 1))
        others = ", ".join(os.path.basename(p) for p, s in states if s == "ok")[:900]
        job.tell("Thinking")
        got = claude.shaped(claude_asks.RULES + FOLDER, (f"Asked and answered before:\n{before[-3000:]}\n\n" if before else "") + f"THE FOLDER: {moves.place(folder)}\nALL ITS FILES: {others}\n\nPIECES:\n{told}\n\nTHE QUESTION: {asked}", "A folder", job)
        return self.checked(got, out), out, left, scans, many

    @staticmethod
    def best_pieces(lib, folder: str, words: list) -> list[dict]:
        """Those that fit the question best, no more than a few of one file; all of it when the folder is small."""
        db = lib.db()
        mine = {n: p for n, p in db.execute("SELECT id, path FROM files WHERE state='ok'") if moves.within(p, folder)}
        whole = [(n, f, page, a, b) for n, f, page, a, b in db.execute("SELECT id, file, page, begin, end_ FROM parts WHERE page > -1 ORDER BY file, id") if f in mine]
        if sum(b - a for *_, a, b in whole) <= MATERIAL:
            return [{"path": mine[f], "page": page, "at": (a, b)} for _, f, page, a, b in whole]
        out, size, per = [], 0, {}
        scored = sorted(((s * (1 + .15 * len(h["hits"])), h["path"], page, a, b) for h in lib.look(words, folder) for _, page, a, b, s in h["parts"][:EACH * 2]), key=lambda p: -p[0])
        for _, path, page, a, b in scored:
            if per.get(path, 0) < EACH and size + b - a <= MATERIAL:
                per[path], size = per.get(path, 0) + 1, size + b - a
                out.append({"path": path, "page": page, "at": (a, b)})
        if not out:  # none of your words stand in there: the beginning of each file says what it is about
            seen = set()
            for _, f, page, a, b in whole:
                if f not in seen and size + b - a <= MATERIAL / 2:
                    seen.add(f)
                    size += b - a
                    out.append({"path": mine[f], "page": page, "at": (a, b)})
        return sorted(out, key=lambda p: (p["path"], p["page"], p["at"]))

    @staticmethod
    def checked(got: dict, pieces: list) -> dict:
        """Only points that rest on a piece he was given, with the words that really stand there."""
        texts, points = [flat(p["text"])[0] for p in pieces], []
        for one in got.get("points") if isinstance(got.get("points"), list) else []:
            if not isinstance(one, dict) or not (say := claude_asks.words(one.get("say"), 220).replace("—", ",")):
                continue
            quote, n = claude_asks.words(one.get("quote"), 400), one.get("from")
            n = n - 1 if isinstance(n, int) and 0 < n <= len(pieces) else None
            key = flat(quote)[0]
            where = next((i for i in ([n] if n is not None else []) + list(range(len(pieces))) if len(key) > 8 and key in texts[i]), None)
            if where is None and n is None:
                continue  # it rests on nothing
            piece = pieces[n if where is None else where]
            points.append({"say": say, "quote": quote if where is not None else "", "path": piece["path"], "page": piece["page"]})
        answer = claude_asks.words(got.get("answer"), 700).replace("—", ",")
        if got.get("none") is True or not points:
            if not answer:
                raise Trouble("Claude's answer was unclear", "So I did nothing with it. Try it once more.")
            return {"none": True, "answer": answer, "head": "", "points": []}
        return {"none": False, "answer": answer, "head": claude_asks.words(got.get("head"), 90).replace("—", ","), "points": points[:6]}

    # --- what you had open (63) ---------------------------------------------------------------------------------------------------------------
    def do_hadopen(self, ask, said: str) -> None:
        """what: words of it, or nothing for all of a day. who: the day."""
        if self.skills.likes.get("past", True) is False:
            return self.skills.showing.not_kept(said)
        since, until = day_of(ask.who.casefold()) if ask.who else (0, float("inf"))
        ask = replace(ask, what=ask.what.strip() or ask.look)
        want = facts.stems(re.sub(r"\b(?:page|site|website|tab|window|thing|article|video)s?\b", " ", ask.what, flags=re.I))
        got = []
        for one in self.skills.past.all:
            if ask.who and since and not any(since <= time.mktime(time.strptime(d, "%Y-%m-%d")) + 43200 < until for d in (one.get("days") or {time.strftime("%Y-%m-%d", time.localtime(one["last"])): 0})):
                continue
            there = facts.stems(" ".join((one["subject"], windows.called(one["exe"]), re.sub(r"[^\w]+", " ", (one.get("url") or "").split("?")[0].split("//")[-1]), os.path.basename(one.get("file") or ""))))
            hit = facts.alike(want, there) if want else 1
            if hit and (want or one["seconds"] >= 20):
                got.append((hit / max(1, len(want)), one))
        best = max((h for h, _ in got), default=0)
        got = [one for h, one in sorted(got, key=lambda g: (-g[0], -g[1]["last"])) if h >= best * .75]
        same = {}
        for one in got:
            same.setdefault((one["subject"].casefold(), one["exe"]), one)
        got = list(same.values()) if want else sorted(same.values(), key=lambda o: -o["seconds"])
        when = ask.who and f" on {ask.who}" if re.fullmatch(r"(?:last )?\w+day", ask.who or "") and ask.who not in ("today", "yesterday") else f" {ask.who}" if ask.who else ""
        if not got:
            acts = [("Any day", lambda m: (m.put(), self.do_hadopen(type(ask)("hadopen", ask.what), said)))] if ask.who and ask.what else []
            acts += [("Look for a file", lambda m: (m.put(), self.do_findin(type(ask)("findin", ask.what), said)))] if ask.what and not self.library_off() else []
            return self.talk.words(f"I saw nothing like that{when.replace(' on last', ' last')}", "I note the titles of the windows you work in for a week, and never private ones.", acts, said=said, reply=True, mood="fail", life=0 if acts else 12, seconds=2)
        if want and len(got) == 1 and best >= .5:
            m = self.talk.words(f"“{got[0]['subject'][:60]}”", said=said, reply=True)
            return self.skills.where.back_to(got[0], m)
        shown = got[:7]

        def line(one):
            site = (one.get("url") or "").split("//")[-1].split("/")[0].removeprefix("www.")
            return one["subject"][:90], self.day_word(one["last"]), ", ".join(filter(None, (site or windows.called(one["exe"]), long(one["seconds"]))))
        shape = shapes.Places(f"What you had open{when}" if not want else f"{len(got)} fit that", [line(o) for o in shown], "\n".join(filter(None, (f"The {len(shown)} you were longest in, of {len(got)}." if len(got) > len(shown) and not want else "", "Click one to go back to it."))), mark=ask.what)
        m = self.talk.words(shape.title, "", said=said, reply=True, mood="found", seconds=1.6, shape=shape)
        shape.pick = lambda i: self.skills.where.back_to(shown[i], self.talk.words("", said=said, reply=True)) if i is not None else None

    @staticmethod
    def day_word(when: float) -> str:
        then, now = time.localtime(when), time.localtime()
        days = round((time.mktime((*now[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*then[:3], 12, 0, 0, 0, 0, -1))) / 86400)
        return time.strftime("%H:%M", then) if days < 1 else "yesterday" if days == 1 else time.strftime("%A", then)
