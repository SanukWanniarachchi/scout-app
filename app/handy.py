"""On a button, a file, a paragraph or a download: what he offers when you put him there, and what he does when you ask."""

from __future__ import annotations

import os
import re
import time
from dataclasses import replace

from PyQt6.QtGui import QGuiApplication

import ask as claude_asks
import at
import document
import files
import keep
import made
import many
import moves
import page
import selection
import windows
from page import flat
from jobs import Final, Trouble
from meant import MANY, WHOLE, by_place, item, itself, settled
from words import Ask
from parts import Part

LONG = 120_000  # letters of a file that are read in one go
READS = 24  # files that are read together for one question; pictures: see many.py


class Things(Part):
    """Part of Skills. self.talk, self.him and self.jobs are his."""
    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.put_at, self.put_number, self.offer = None, 0, None  # where you last put him down, and what he offered there

    def places(self) -> list[tuple]:
        """The places you can mean, in screen dots, the likeliest first: where you just put him, where your pointer was when you called him, and what he still stands on."""
        k, now, put, out = self.him.devicePixelRatio(), time.perf_counter(), self.put_at, []
        stands = put and (put[3] is self.him.spot or self.skills.in_front() == put[4])
        if stands and now - put[2] < 60:
            out.append(put)
        if self.talk.pointed and now - self.talk.pointed[2] < 90:
            out.append(self.talk.pointed)
        if stands and put[3] is self.him.spot and put not in out:
            out.append(put)
        return [(p[0] * k, p[1] * k) for p in out]

    def look_at(self, spots: list, kinds: tuple) -> dict:
        """In a job: what is at the first of these places that holds such a thing."""
        seen = {"kind": "", "hwnd": 0}
        for spot in spots:
            it = at.what_is(*spot)
            if it["kind"] in kinds:
                return it
            seen = it if it["kind"] == "private" else seen
        if seen["kind"] == "private":
            raise Final("I leave this window alone", "It is a private window or a password program.")
        return seen

    def put_on(self, x: float, y: float) -> None:
        """You put him down here: if it is a thing he can do something with, he offers it. x, y as he sees the screen."""
        k = self.him.devicePixelRatio()
        self.put_at = x, y, time.perf_counter(), self.him.spot, self.skills.in_front()
        if self.offer and self.offer.out:
            self.offer.put()
        self.put_number += 1
        mine = self.put_number

        def done(_, it):
            him = self.him
            if mine != self.put_number or him.mode == "held" or not self.put_at or it["kind"] not in ("button", "file", "download", "text", "place"):
                return
            self.put_at = (*self.put_at[:3], him.spot, self.put_at[4])  # he may have stepped onto the button meanwhile
            it["seen"] = time.time()
            self.offer_for(it)

        def work(job):
            it = at.what_is(x * k, y * k)
            return {**it, "item": item(it["path"])} if it["kind"] == "file" else it
        self.jobs.go("", work, done, quiet=True)

    def offer_for(self, it: dict) -> None:
        kind = it["kind"]
        if kind == "button":
            title, acts, pic = it["name"][:60] or f"A {it['role']}", [("What does it do?", lambda m: self.button(it, m))], None
        elif kind == "text":
            title, pic = "This part", None
            acts = [(name, lambda m, what=what: self.on_text(what, it["text"], m)) for name, what in (("Explain", "explain"), ("Simplify", "simplify"))]
            spot = tuple(v * self.him.devicePixelRatio() for v in self.put_at[:2])
            acts.append(("Translate", lambda m: self.skills.inplace.in_place(None, "", lambda m, language: self.on_text("translate", it["text"], m, "", language), "point", spot, m)))
        elif kind == "place":  # the Recycle Bin, something in a zip: no file, but he knows what it is
            title, pic, acts = it["name"], it["thing"], self.odd_acts(it["thing"])
            if not acts:
                title, text = selection.why_not(pic)
                self.offer = self.talk.words(title, text, [], life=9, pic=pic, mood="present", seconds=1)
                return
        elif kind == "download":
            title, acts, pic = "Still coming in", [("Tell me when it is done", lambda m: self.watch_downloads([it["path"]], m))], None
        else:
            one, seen = keep.Store.of_file(it["path"]), it.get("item") or keep.Store.of_file(it["path"])
            title, acts, pic = seen["name"], self.file_acts(one), seen
            if seen.get("shortcut"):
                acts.insert(0, ("What does it open?", lambda m: (m.put(), self.what_opens(seen))))
        self.offer = self.talk.words(title, "", acts, life=7, pic=pic, mood="ask" if kind == "button" else "present", seconds=1)

    def odd_acts(self, it: dict) -> list:
        """What he can do with something selected that is no file, see selection.py."""
        acts = [("What is in it?", lambda m: (m.put(), self.skills.looks.ask_here("What is in it?", "What is in it?", things=[it])))] if it["holds"] and it["where"] != "device" else []
        if selection.readable(it) and os.path.splitext(it["id"])[1].casefold() in document.READABLE:
            acts.append(("Summarize", lambda m: self.summarize(it, m)))
        if not it["where"]:
            acts += [("Open it", lambda m: self.talk.open(it, m)), ("What is it?", lambda m: (m.put(), self.what_opens(it)))]
        return acts

    # --- a button ------------------------------------------------------------------------------------
    def do_what(self, ask, said: str) -> None:
        """A button under him or your mouse, or an icon that you selected or point at."""
        if given := [i for i in ask.things or [] if isinstance(i, dict) and (i["kind"] == "file" or selection.is_odd(i))]:
            return self.what_opens(given[0], said) if len(given) == 1 else self.skills.meant.which(given, lambda things: self.what_opens(things[0], said), said)
        spots, snap = self.places(), self.skills.meant.snap()

        def work(job):
            it = self.look_at(spots, ("button",))
            if it["kind"] == "button":
                return it
            here = self.skills.meant.look_round(snap, job)
            if got := here.selected or ([here.under] if here.under else []):
                return got
            if not spots:
                raise Final("Which one do you mean?", "Put me on it, select it, or point at it with your mouse and press the Copilot key.")
            raise Trouble("I don't see a button or an icon there", "Put me on it, select it, or point right at it and ask again.")

        def done(_, got):
            if isinstance(got, dict):
                return self.button(got, None, said)
            self.what_opens(got[0], said) if len(got) == 1 else self.skills.meant.which(got, lambda things: self.what_opens(things[0], said), said)
        self.jobs.go("", work, done, said, quiet=True)

    def what_opens(self, it: dict, said: str = "") -> None:
        """What you get when you open this icon. A folder, a file or a page he can tell himself; for a program he asks Claude, with what Windows knows of it."""
        self.talk.this, to = it, (it.get("way") or {}).get("to", "")
        if selection.is_odd(it):
            if it["where"]:
                title, text = selection.why_not(it)
                self.talk.words(title, text, self.odd_acts(it), said=said, reply=True, pic=it, mood="present", seconds=2)
                return

            def told(m, got):
                m.say(got["title"], got["does"], [a for a in self.odd_acts(it) if a[0] != "What is it?"], said=said, reply=True, pic=it, mood="talk", seconds=2)
            self.jobs.go(f"Looking up “{it['name'][:40]}”", lambda job: claude_asks.about_program(it["name"], {"what Windows says of it": selection.in_words(it)}, job), told, said, pic=it)
            return
        runs = not it.get("folder") and os.path.splitext(it["path"])[1].lower() in at.RUNS
        open_ = ("Open it", lambda m: self.talk.open(it, m))
        tell = lambda title, text, *acts: self.talk.words(title, text, [open_, *acts], said=said, reply=True, pic=it, mood="present", seconds=2)
        if it.get("folder"):
            return tell(f"It opens the folder “{os.path.basename(it['path'].rstrip(chr(92))) or it['path']}”", f"It is in {self.him.bag.short(os.path.dirname(it['path']))}.", ("What is in it?", lambda m: (m.put(), self.skills.looks.do_unfold(Ask("unfold", things=[it]), "What is in it?"))))
        if re.match(r"https?:", to):
            return tell(f"It opens a page of {to.split('//')[-1].split('/')[0].removeprefix('www.')[:50]}", "In your browser.")
        if not runs:
            return tell(f"It opens “{os.path.basename(it['path'])[:60]}”", f"It is in {self.him.bag.short(os.path.dirname(it['path']))}.", *[a for a in self.file_acts(it) if a[0] == "Summarize"])

        def work(job):
            return claude_asks.about_program(it["name"], at.facts(it["path"], it.get("way") or {}), job)

        def done(m, got):
            m.say(got["title"], got["does"] + (f"\n\nCareful: {got['careful']}" if got["careful"] else ""), [open_, ("Got it", lambda m: m.put())], said=said, reply=True, pic=it, mood="warn" if got["careful"] else "talk", seconds=2)
        self.jobs.go(f"Looking up “{it['name'][:40]}”", work, done, said, pic=it)

    def button(self, it: dict, m=None, said: str = "") -> None:
        name = it["name"][:50] or f"this {it['role']}"

        def work(job):
            it.update(program=windows.called(it["exe"]), subject=windows.subject(it["title"], it["exe"]))
            return claude_asks.about_button(it, at.around(it) if len(it["name"]) < 2 else None, job)

        def done(m, got):
            m.say(got["title"], got["does"] + (f"\n\nCareful: {got['careful']}" if got["careful"] else ""), [("Got it", lambda m: m.put())], said=said, reply=True, mood="warn" if got["careful"] else "talk", seconds=2)
        self.jobs.go(f"Looking up “{name}”" if it["name"] else "Looking at it", work, done, said, m)

    # --- a text --------------------------------------------------------------------------------------
    def the_text(self, then, said: str, on: str = "", what: str = "read", m=None) -> None:
        """then(message, text, page): what you selected, else the paragraph you mean, else the text of the window in front. "This page" is all of it, "where you stand" that paragraph, whatever is selected."""
        hwnd, spot = self.skills.meant.meant_front(), next(iter(self.places()), None)
        if not hwnd:
            self.talk.words("There is no window in front", f"Click the window you want me to {what}, and say it again.", said=said, reply=True, mood="fail", life=7)
            return
        whole, place = bool(WHOLE.search(on)), by_place(said)

        def work(job):
            got = page.read(hwnd, job, point=spot, picture=True)
            if spot and not got.pointed and (place or not got.chosen) and not whole:
                it = at.what_is(*spot)
                got.pointed = it.get("text", "") if it["hwnd"] == hwnd else ""
            settled(got, said, on)
            if got.marked and got.marked.kind == "picture":  # a picture that you selected
                self.skills.looks.with_picture(got)  # says so when he can't get at it
                return got, ""
            if whole or got.transcript:
                return got, got.chosen or got.transcript or got.text
            return got, got.chosen or got.pointed or got.text
        self.jobs.go("Reading it", work, lambda m, got: then(m, got[1], got[0]), said, m)

    def do_explain(self, ask, said: str) -> None: self.on_this(ask, said, "explain")
    def do_simplify(self, ask, said: str) -> None: self.on_this(ask, said, "simplify")
    def do_translate(self, ask, said: str) -> None: self.on_this(ask, said, "translate")

    def on_this(self, ask, said: str, what: str) -> None:
        def words_of(m, text, seen):
            if not text.strip() and what == "translate" and seen.mark and seen.pictures:
                m.put()
                return self.skills.looks.ask_here(f"Translate all the words in the picture into {ask.what.strip(' .,!?') or self.skills.likes.get('language') or 'English'}.", said, seen)
            if not text.strip() and seen.pictures and what == "translate":  # nothing there to put a translation over
                look = lambda m: (m.put(), self.skills.looks.ask_here(f"Translate all the words in it into {ask.what.strip(' .,!?') or self.skills.likes.get('language') or 'English'}.", said, seen))
                return m.say("There are no words here that I can reach", "It is a picture or a scan, so I can't put the translation in its place. I can look at it and write the translation on my card.", [("Do that", look), ("Never mind", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=2)
            if not text.strip() and seen.pictures:  # a picture: he looks at it
                m.put()
                return self.skills.looks.ask_here("Say in short, plain words what this shows, and what the words in it mean." if what == "simplify" else "Explain what this shows.", said, seen)
            self.on_text(what, text, m, said, ask.what)

        def go(things):
            if not things and what == "translate":
                def on_card(m, language):
                    nonlocal ask
                    ask = replace(ask, what=language)
                    self.the_text(lambda m, text, got: words_of(m, text, self.skills.looks.with_picture(got)), said, ask.on, what, m)

                def marked(_, mark):
                    if mark and mark.kind == "picture":  # nothing there to put a translation over
                        return self.the_text(lambda m, text, got: words_of(m, text, self.skills.looks.with_picture(got)), said, ask.on, what)
                    self.skills.inplace.in_place(ask, said, on_card)
                hwnd = self.skills.meant.meant_front()
                if hwnd and not WHOLE.search(ask.on) and not by_place(said):
                    return self.jobs.go("", lambda job: selection.marked(hwnd), marked, said, quiet=True)
                return marked(None, None)
            if not things:
                return self.the_text(lambda m, text, got: words_of(m, text, self.skills.looks.with_picture(got)), said, ask.on, what)
            if len(things) == 1 and things[0]["kind"] == "text":
                return self.on_text(what, things[0]["text"], None, said, ask.what)
            self.jobs.go(f"Reading {things[0]['name']}", lambda job: self.read_things(things, job, LONG), lambda m, got: words_of(m, got.whole[:LONG], got), said, pic=things[0])
        self.skills.meant.meant(ask, said, go, several=True, places=True)

    def on_text(self, what: str, text: str, m=None, said: str = "", language: str = "") -> None:
        if not text.strip():
            m = m or self.talk.words("", reply=True)
            return m.say("I see no words here that I can read", "Select them, or put me on them, and ask again.", said=said, life=7, reply=True, mood="fail")
        language = language.strip(" .,!?")  # said aloud it ends with a full stop
        if what == "translate" and not language:
            language = self.skills.likes.get("language", "")
            if not language:
                return self.which_language(text, m, said)
        if what == "translate":
            language = language.capitalize()
            self.skills.like("language", language)

        on, subject = self.skills.recall.place_here(), self.skills.recall.dealt()

        def work(job): return claude_asks.about_text(what, text, job, language)

        def done(m, got):
            if not got["answer"]:
                return m.say(f"It is in {language} already" if what == "translate" else "Nothing came of it", "", [("Another language", lambda m: self.which_language(text, m, said))] if what == "translate" else [], said=said, reply=True, life=9, mood="ask")
            title = {"explain": "What it means", "simplify": "In plain words", "translate": f"In {language}"}[what]
            self.skills.recall.had(subject, said or title, f"{title}: {got['answer']}", on=on)
            more = [("Another language", lambda m: self.which_language(text, m, said))] if what == "translate" else [("Simpler", lambda m: self.on_text("simplify", got["answer"], m, said))] if what == "explain" else []
            m.say(title, got["answer"], [("Copy", lambda m: self.copy(got["answer"], m)), *more, ("Save", lambda m: self.save(f"{title}, {text.split(chr(10))[0][:40]}", got["answer"], m))], said=said, reply=True, mood="read", seconds=2)
        self.jobs.go({"explain": "Working out what it means", "simplify": "Putting it in plain words", "translate": f"Translating into {language}"}[what], work, done, said, m)

    def which_language(self, text: str, m=None, said: str = "") -> None:
        acts = [(name, lambda m, name=name: self.on_text("translate", text, m, said, name)) for name in dict.fromkeys(filter(None, (self.skills.likes.get("language"), "English", "Dutch", "French")))][:3]
        acts.append(("Other", lambda m: (m.put(), self.talk.type("", lambda words: self.on_text("translate", text, None, said, words), "Which language?"))))
        m = m or self.talk.words("Into which language?", reply=True)
        m.say("Into which language?", "", acts, said=said, reply=True, mood="ask", seconds=2)

    def copy(self, words: str, m) -> None:
        """The answer stays: only its button says that it is done."""
        QGuiApplication.clipboard().setText(words)
        chip = next((c for c in m.chips if c.name == "Copy" and not c.off), None)
        if not chip:
            return m.say("Copied", life=2, mood="done", seconds=1)
        chip.tell("Copied")
        self.talk.act("done", 1)

    def save(self, title: str, words: str, m=None, about: str = "") -> None:
        """An answer as a file in his own folder."""
        try:
            path = made.write(title, words, about)
        except OSError as e:
            print(repr(e), flush=True)
            m = m or self.talk.words("", reply=True)
            return m.say("I couldn't save it", "The disk is full or closed to me.", life=6, reply=True, mood="fail")
        self.here_it_is([path], m, "Saved")

    def here_it_is(self, paths: list, m=None, title: str = "Here it is", said: str = "", text: str = "") -> None:
        """Files he made: open them, see their folder, or bag them."""
        items = [keep.Store.of_file(str(p)) for p in paths]
        self.talk.this = first = items[0]
        self.skills.steps.made_last = items
        self.skills.undo.undoable(f"making {first['name'][:50]}" if len(items) == 1 else f"making {len(items)} files", kind="made", data={"made": [[str(p), moves.mark(str(p))] for p in paths]})
        m = m or self.talk.words("", reply=True)
        rest = f"{len(items)} files, all in my folder." if len(items) > 1 else f"{files.size(paths[0].stat().st_size)}, in my folder."
        m.say(first["name"] if len(items) == 1 else title, f"{text}\n{rest}".strip(),
              [("Open", lambda m: self.talk.open(first, m)) if len(items) == 1 else ("Open the folder", lambda m: self.talk.folder_of(first, m)), ("Put it in my bag" if len(items) == 1 else "Put them in my bag", lambda m: self.bag_them(items, m)),
               *([("Show the folder", lambda m: self.talk.folder_of(first, m))] if len(items) == 1 else [])], said=said, reply=True, pic=first, mood="done", seconds=1.6)

    def bag_them(self, items: list, m=None) -> None:
        if m:
            m.put()
        self.him.bag.kept([keep.Store.of_file(i["path"]) if i.get("shortcut") else i for i in items])

    # --- a file --------------------------------------------------------------------------------------
    def the_files(self, ask, said: str, then, several: bool = False) -> None:
        """then(items): the files you mean."""
        self.skills.meant.meant(ask, said, then, several, files=True)

    def read_things(self, things: list, job, most: int = 60_000):
        """In a job: files, folders and words, read as one, and many pictures as many.py shows them. seen.told: what of it he did not read; it goes on the card."""
        from looks import Seen
        parts, pictures, cut, bad = [], [], False, []
        shown = [i for i in things if many.is_picture(i)]
        sheets = many.look(shown, job) if len(shown) > many.ALONE else None
        if sheets:
            seen = Seen(None, things[0], document.DocumentContent(pictures=sheets.sheets))
            seen.many, seen.told, seen.title = sheets, sheets.told, f"{len(shown)} pictures"
            things = [i for i in things if not many.is_picture(i)]
            if not things:
                return seen
        some = things[:READS]
        for n, it in enumerate(some, 1):
            job.tell(it["name"][:60])
            if it.get("connected"):
                it = self.skills.connected.newest(it, job)
            try:
                if selection.is_odd(it) and selection.readable(it):
                    it = selection.lend(it)
                odd = selection.is_odd(it)
                if odd:
                    rows, count = selection.listing(it, going=lambda: job.going)
            except Trouble as e:
                if len(things) == 1:
                    raise
                bad.append((it["name"], e))
                continue
            if it["kind"] == "link":
                raise Trouble(f"“{it['name'][:50]}” is a link", "Open it, and ask me again when you see the page.")
            if odd:
                got = document.DocumentContent(f"“{it['name']}” is {selection.in_words(it)}. {count} things in it{f', the first {len(rows)}' if count > len(rows) else ''}:\n" + ("\n".join(rows) or "(It is empty.)"))
            elif it["kind"] == "text":
                got = document.DocumentContent(it["text"])
            elif it.get("folder"):
                got = document.DocumentContent(files.inside(it["path"]))
            elif it.get("shortcut") == it["path"]:  # there is nothing to read in it, but it says what it starts
                got = document.DocumentContent(claude_asks.told_of_program(at.facts(it["path"], it["way"])))
            else:
                try:
                    got = document.read_document(it["path"], lambda: job.going)
                except Trouble as e:
                    if len(things) == 1:
                        raise
                    bad.append((it["name"], e))  # the others are still worth reading
                    continue
            job.page(got.text)
            share = most // len(some)
            cut = cut or len(got.text) > share or got.read < got.total
            pictures += got.pictures[:10 if len(things) == 1 else 3]
            facts = "" if odd or it["kind"] != "file" or it.get("folder") else f" ({files.size(os.path.getsize(it['path']))}, changed {time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(it['path'])))})"
            parts.append(got.text if len(things) == 1 and not sheets else f"=== FILE {n}: {it['name']}{facts} ===\n{got.text[:share] or '(its pages are in the pictures)'}")
            if len(things) == 1 and not sheets:
                return Seen(None, it, got)
        if bad and not parts and not sheets:
            raise bad[0][1]
        whole = document.DocumentContent("\n\n".join(parts), [*(sheets.sheets if sheets else []), *pictures[:12]])
        told = [sheets.told if sheets else "", f"I read the first {len(some)} of the {len(things)} {'other ' if sheets else ''}files." if len(some) < len(things) else "",
                f"I couldn't read {', '.join(name[:40] for name, _ in bad[:3])}{f' and {len(bad) - 3} more' if len(bad) > 3 else ''}." if bad else ""]
        seen = Seen(None, things[0], whole)
        seen.title, seen.partly, seen.text, seen.many, seen.told = f"{things[0]['name']} and {len(things) - 1 + len(shown) * bool(sheets)} more", cut, whole.text, sheets, " ".join(filter(None, told))
        return seen

    def ask_for(self, title: str, text: str, then, said: str = "", near=(), together=()) -> None:
        """The next thing you drop on him is the answer, or one of those that are near. together: (words, things) for some that belong together."""
        for m in [m for m in self.talk.list if m.waits]:
            m.put()
        self.talk.wants = lambda items: then(items)

        def take(these):
            def go(m):
                self.talk.wants = None
                m.put()
                then(list(these))
            return go
        self.talk.words(title, text, [*((words, take(these), these[0]) for words, these in together), *((i["name"][:44], take([i]), i) for i in near), ("Never mind", lambda m: (setattr(self.talk, "wants", None), m.put()))], said=said, reply=True, mood="ask", seconds=3).waits = True

    def file_acts(self, it: dict) -> list:
        """What he can do with a file."""
        acts = []
        if not it.get("folder"):
            if os.path.splitext(it["path"])[1].lower() in document.READABLE:
                acts.append(("Summarize", lambda m: self.summarize(it, m)))
            if files.ways(it["path"]):
                acts.append(("Convert", lambda m: self.convert_to(it, m)))
        acts.append(("Rename", lambda m: (m.put(), self.new_name(it))))
        if it not in self.him.bag.store.items:
            acts.append(("Bag it", lambda m: self.bag_them([it], m)))
        return acts

    def summarize(self, things, m=None, said: str = "") -> None:
        """things: one file, or some of them together."""
        things = things if isinstance(things, list) else [things]
        self.talk.this = it = things[0]
        name, subject = it["name"] if len(things) == 1 else f"{len(things)} files", self.skills.recall.dealt()

        def work(job):
            seen = self.read_things(things, job, LONG)
            got = seen.content
            if len(things) == 1:
                job.tell(f"{got.read} of {got.total} {got.unit}" if got.unit and got.total > 1 else "Reading it")
            cut = len(got.text) > LONG or got.read < got.total or len(things) > 1 and seen.partly
            names = seen.many.names if seen.many else ", ".join(i["name"] for i in things[:READS])
            return claude_asks.about_file(names, got.text[:LONG], got.pictures, job), got, cut, seen

        def done(m, got):
            answer, doc, cut, seen = got
            note = seen.told or cut and (f"I read the first {doc.read} of {doc.total} {doc.unit}." if doc.unit and doc.read < doc.total else "It is a long one: I read the first part.")
            gist = "\n".join(filter(None, [answer["gist"], answer["todo"] and f"To do: {answer['todo']}", note]))
            words, letters = "\n".join([gist, *(f"• {p['say']}" for p in answer["points"])]), flat(seen.whole)[0]
            items = [(p["name"], p["say"], p["quote"] if len(things) == 1 and len(flat(p["quote"])[0]) > 5 and flat(p["quote"])[0] in letters else "") for p in answer["points"]]
            one = self.skills.recall.had(subject, said or f"Summarize {name}", f"{answer['title']}. {words}", seen)
            self.skills.spot.tell_points(m, answer["title"], gist, items, seen, [("Ask about it", lambda m: self.talk.type("", self.skills.recall.more(one, lambda asked: self.skills.looks.ask_here(asked, asked, things=things)), f"Ask about {name[:26]}")), ("Save", lambda m: self.save(f"Summary of {os.path.splitext(name)[0]}", words, m, name)), ("Copy", lambda m: self.copy(words, m))], said, pic=it, mood="read", seconds=2)
        self.jobs.go(f"Reading {name}", work, done, said, m, pic=it)

    def answered(self, m, got: dict, asked: str, again) -> None:
        used = got.get("used") or []
        acts = [("Ask more", lambda m: self.talk.type("", again, "Ask more")), ("Copy", lambda m: self.copy(self.skills.showing.full_words(m, got["answer"]), m)), *([("Change what I know", lambda m: self.skills.recall.one_fact(used[0], m))] if used else [])]
        self.skills.showing.show_answer(m, got, acts, asked, self.skills.recall.told_line(used))

    def do_convert(self, ask, said: str) -> None:
        self.the_files(ask, said, lambda items: self.convert_to(items[0], None, said, files.wanted(ask.what)) if len(items) == 1 else self.convert_all(items, files.wanted(ask.what), said), several=True)

    def convert_to(self, it: dict, m=None, said: str = "", to: str = "") -> None:
        ways = files.ways(it["path"])
        if to:
            return self.make(f"Making a {to.upper()}", lambda job: files.convert(it["path"], to, job), said, m, it)
        if not ways:
            m = m or self.talk.words("", reply=True)
            return m.say("I can't convert this one", "I know pictures, PDFs, Word, PowerPoint, Excel, CSV, text, films and sound.", life=7, said=said, reply=True, pic=it, mood="fail")
        m = m or self.talk.words("", reply=True)
        names = {"docx": "Word", "xlsx": "Excel", "txt": "Only the words", "png": "Pictures" if it["path"].lower().endswith("pdf") else "PNG", "mp3": "Only the sound" if files.end_of(it["path"]) in files.FILMS else "MP3"}
        m.say("Into what?", it["name"], [(names.get(w, w.upper()), lambda m, w=w: self.convert_to(it, m, said, w)) for w in ways[:4]], said=said, reply=True, pic=it, mood="ask")

    def convert_all(self, items: list, to: str, said: str) -> None:
        if not to:
            both = [w for w in files.ways(items[0]["path"]) if all(w in files.ways(i["path"]) for i in items)]
            if not both:
                self.talk.words("They can't all become the same", "Choose files of one kind.", said=said, reply=True, life=7, mood="fail")
                return
            self.talk.words("Into what?", f"All {len(items)} of them", [(w.upper(), lambda m, w=w: (m.put(), self.convert_all(items, w, said))) for w in both[:4]], said=said, reply=True, mood="ask")
            return

        def work(job):
            out = []
            for i, it in enumerate(items):
                job.tell(f"{i + 1} of {len(items)}: {it['name']}")
                if job.going:
                    out += files.convert(it["path"], to, job)
            return out
        self.make(f"Making {len(items)} files", work, said)

    def make(self, title: str, work, said: str = "", m=None, it: dict | None = None) -> None:
        """Something that ends in new files in his folder."""
        def go(job):
            got = work(job)
            return got if isinstance(got, list) else [got]
        self.jobs.go(title, go, lambda m, paths: self.here_it_is(paths, m, f"{len(paths)} files", said), said, m, pic=it)

    def do_rename(self, ask, said: str) -> None:
        if not ask.what and (len(ask.things or []) > 1 or not ask.things and MANY.search(ask.on)):
            return self.skills.tidying.do_names(ask, said)
        self.the_files(ask, said, lambda items: self.new_name(items[0], ask.what, said))

    def new_name(self, it: dict, name: str = "", said: str = "") -> None:
        it = itself(it)
        if not name:
            return self.talk.type(os.path.splitext(it["name"])[0], lambda words: self.new_name(it, words), "New name")
        old = it["path"]
        try:
            to = files.rename(old, name)
        except Trouble as e:
            self.talk.words(e.title, e.text, [("Other name", lambda m: (m.put(), self.new_name(it)))], said=said, reply=True, pic=it, mood="fail", life=10)
            return
        self.moved(old, to)
        self.talk.this = new = keep.Store.of_file(to)
        self.skills.steps.made_last = [new]
        self.talk.words(f"It is “{new['name']}” now", f"It was {os.path.basename(old)}.", [self.skills.undo.undoable(f"the new name of {os.path.basename(old)[:50]}", kind="files", data={"moves": [[old, to, new.get("number", 0)]]})], said=said, reply=True, pic=new, life=9, mood="done")

    def moved(self, old: str, new: str) -> None:
        """Whatever he keeps of that file follows its new name."""
        self.moved_all([(old, new)])

    def moved_all(self, pairs: list) -> None:
        """The same for many; with a folder goes all that is in it."""
        now = {os.path.normcase(old): new for old, new in pairs}
        for it in [*self.him.bag.store.items, *self.talk.memory.names.values()]:
            at, rest = it.get("path") or "", ""
            while at and os.path.normcase(at) not in now and os.path.dirname(at) != at:
                rest, at = os.path.join(os.path.basename(at), rest) if rest else os.path.basename(at), os.path.dirname(at)
            if at and (new := now.get(os.path.normcase(at))):
                it.update(path=os.path.join(new, rest) if rest else new)
                it.update(name=os.path.basename(it["path"]))
        self.him.bag.store.save()
        self.talk.memory.save()
        self.him.bag.changed()

    # --- pieces of a PDF, and pictures ---------------------------------------------------------------
    def do_pages(self, ask, said: str) -> None:
        self.the_files(ask, said, lambda items: self.make("Taking them out", lambda job: files.take_pages(items[0]["path"], ask.what), said, None, items[0]))

    def do_unpages(self, ask, said: str) -> None:
        self.the_files(ask, said, lambda items: self.make("Leaving them out", lambda job: files.take_pages(items[0]["path"], ask.what, True), said, None, items[0]))

    def do_turn(self, ask, said: str) -> None:
        by = {"left": 270, "anticlockwise": 270, "counterclockwise": 270, "270": 270, "upside down": 180, "around": 180, "over": 180, "180": 180}.get(re.sub(r"counter ?clock|anti ?clock", "anticlock", ask.what.casefold().replace(" degrees", "")), 90)
        self.the_files(ask, said, lambda items: self.make("Turning it", lambda job: files.turn(items[0]["path"], by), said, None, items[0]))

    def do_smaller(self, ask, said: str) -> None:
        self.the_files(ask, said, lambda items: self.make("Making it smaller", lambda job: [files.smaller(it["path"]) for it in items], said, None, items[0]), several=True)

    def do_join(self, ask, said: str) -> None:
        def go(items):
            if len(items) < 2:
                return self.ask_for("Which ones?", "Drop them on me together, or choose them in my bag. They go in that order.", go, said)
            self.make(f"Joining {len(items)} files", lambda job: files.join([it["path"] for it in items], job), said)
        self.skills.meant.meant(ask, said, go, several=True, files=True, title="Which ones?")

    def do_bagit(self, ask, said: str) -> None:
        self.the_files(ask, said, lambda items: self.bag_them(items), several=True)

    # --- a download ----------------------------------------------------------------------------------
    def do_download(self, ask, said: str) -> None:
        def work(job):
            got = at.coming_in(at.download_folders())
            if not got:
                raise Final("I see no download going on", "Start it first, then tell me to watch it.")
            return got
        self.jobs.go("", work, lambda _, got: self.watch_downloads(got, None, said), said, quiet=True)

    def watch_downloads(self, paths: list, m=None, said: str = "") -> None:
        n = len(paths)

        def done(m, got):
            self.skills.tellme.download_over(paths)
            if self.skills.clocks.can_wait(lambda: done(None, got)):
                return m.put()
            m = m or self.talk.words("", reply=True)
            if not got:
                return m.say("The download was stopped", "Nothing came in.", life=9, said=said, reply=True, mood="fail")
            things = [keep.Store.of_file(p) for p in got]
            self.talk.this = first = things[0]
            self.skills.steps.made_last = things
            m.say(f"{first['name']} is here" if len(got) == 1 else f"All {len(got)} are here", "", [("Open", lambda m: self.talk.open(first, m)), ("Show the folder", lambda m: self.talk.folder_of(first, m)), ("Put it in my bag" if len(got) == 1 else "Put them in my bag", lambda m: self.bag_them(things, m))], said=said, reply=True, pic=first, mood="found", seconds=2)
            self.him.disturb(time.perf_counter())
        self.skills.tellme.note_download(paths, self.jobs.go("I tell you when it is done" if n == 1 else f"I watch all {n} downloads", lambda job: at.wait_for(paths, job), done, said, m))

    # --- the answer you are looking at, and his folder ------------------------------------------------
    def do_say(self, ask, said: str) -> None:
        m = next((m for m in [self.talk.cur, *reversed(self.talk.list)] if m and m.out and m.all_words and not m.job), None)
        if not m:
            return self.talk.words("There is no answer to keep", "Ask me something first.", life=6, said=said, reply=True, mood="fail")
        self.save(m.title or "Answer", f"{m.title}\n\n{m.all_words}", m)

    def do_made(self, ask, said: str) -> None:
        got = made.latest()
        if not got:
            self.talk.words("I made nothing yet", "Everything I make for you goes into one folder, called Kettle.", said=said, reply=True, life=7, mood="present")
            return
        things = [keep.Store.of_file(str(p)) for p in got]
        self.talk.words("What I made for you", "The newest first.", [*((it["name"], lambda m, it=it: self.talk.open(it, m), it) for it in things), ("Open the folder", lambda m: self.talk.folder_of(things[0], m))], said=said, reply=True, mood="done", seconds=1.6)
