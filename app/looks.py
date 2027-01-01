"""Help with what is on your screen: questions about it, attack, digest, analyse, fact check, trace back, quiz, show me this, and what he can do here."""

from __future__ import annotations

import os
import re
from dataclasses import replace

import ask as claude_asks
import claude
import ideas
import many
import page
import passages
import quiz
import trail
import windows
from jobs import Final, Trouble
from lookout import SECRET, covered
from meant import settled
from follow import Want
from page import flat
from privacy import HIDDEN
from parts import Part

SHELLS = {"windowsterminal", "cmd", "powershell", "pwsh", "conhost", "openconsole", "code", "cursor", "pycharm64", "idea64"}  # where "what is wrong with this" is about an error

BUSY = {"attack": "Looking for the weak spots", "digest": "Reading it for you", "analyse": "Seeing how it works on you", "factcheck": "Checking the facts online", "quiz": "Making a quiz of it", "catch": "Looking for the catch",
        "pay": "Adding it all up", "send": "Reading it before you send it", "changed": "Comparing them"}
SHORT = {"attack": "Attack", "digest": "Summary", "analyse": "How it works", "factcheck": "Fact check", "catch": "The catch", "pay": "Before you pay", "send": "Before you send", "changed": "What changed", "unfold": "Inside"}
HERE = re.compile(r"\b(?:here|this|that|these|page|site|website|article|window|screen|document|email|mail|message|video|tab|he|she|they|it)\b", re.I)
UNFOLD = ('{"title":"what this is, max 9 words","findings":[{"title":"max 7 words","say":"one sharp sentence, max 20 words","kind":"key|warning|number|action|detail","quote":"copied EXACTLY, 4 to 22 words"}]}\n'
          "Open this up for somebody who sees it for the first time. Give 6 to 8 findings (3 to 5 if it is short) that matter most: key ideas, warnings, concrete numbers, dates and money, things to do. Spread them over the whole of it, in its order. "
          "Each quote is copied WORD FOR WORD from ONE unbroken line or sentence, never stitched together. With pictures instead of text, leave quote empty and begin say with the page number.")
LONG, TALK = passages.MOST, 60_000  # letters of a file that go with a question, and of what is said in a video
PART = 18_000  # letters of a long page that go along first
IN_PICTURE = {"digest": "What is this, and what matters in it?", "attack": "What is weak or wrong in what this shows or says?", "analyse": "How does this picture try to influence whoever sees it?"}
SHOW = re.compile(r"\W*(?:(?:please|kettle|hey|ok|okay|can you|could you|and)\W+)*(?:show|open|bring up|pull up)\b", re.I)  # "show me the best one": then it opens too
MARK = {"warning": "Watch out: ", "action": "To do: ", "number": ""}


class Seen:
    """What is asked about: the window in front, or a file."""

    def __init__(self, got, file: dict | None = None, content=None) -> None:
        self.page, self.file, self.content = got, file, content
        self.hwnd = got.hwnd if got else 0
        self.many, self.told = None, ""  # many pictures, see many.py; what you have to know about how much of it he saw
        self.mark = mark = got.marked if got else None
        chosen = got.chosen if got and (len(got.chosen.split()) > 2 or mark and mark.kind in ("cells", "rows")) else ""  # a few words are enough: you selected them on purpose
        said = f"SAID IN THE VIDEO:\n{got.transcript}" if got and got.transcript and not chosen else ""
        self.whole = (said or got.body) if got else content.text
        self.text = (chosen or said[:TALK] or got.text) if got else content.text[:page.SENT]
        self.chosen = bool(chosen)
        self.title = got.subject if got else file["name"]
        self.place = got.place if got else ""
        self.spoken = got.spoken if got else ""
        self.partly = (len(said) > TALK if said else got.partly and not chosen) if got else len(content.text) > page.SENT
        self.pictures = content.pictures if content else list(got.cut)
        if mark and mark.kind == "picture":  # a picture that you selected on the page: that, and not the words round it
            self.text, self.chosen, self.partly = "", True, False
        if mark and mark.partly:
            self.told = "The program only tells me what is on the screen, so I did not see all that you selected."


class Looks(Part):
    """Part of Skills."""
    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.quiz = self.quiz_of = self.quiz_card = None

    # --- reading it ------------------------------------------------------------------------------------
    def look_at_it(self, ask, said: str, title: str, work, done, want=(), whole: bool = False) -> None:
        """work(seen, job) in a job, done(message, seen, what it gave): about what you mean, which is the window in front if it is nothing else."""
        def start(things):
            hwnd, spot = self.skills.meant.meant_front(), next(iter(self.skills.handy.places()), None)
            if not things and not hwnd:
                if ask.do == "mark":  # "highlight the Recycle Bin", on the desktop: no words on a page, but a thing you see
                    return self.skills.mind.astray(said, "no page or text is in front to mark words in. It may be about an icon on the desktop.", lambda: self.nothing_here(said))
                return self.nothing_here(said)

            def go(job):
                seen = self.skills.handy.read_things(things, job) if things else self.with_picture(settled(page.read(hwnd, job, want=want, point=spot, whole=whole, picture=True), said, ask.on))
                job.tell(seen.title[:60])
                job.page(seen.text)
                return seen, work(seen, job)
            self.jobs.go(title, go, lambda m, got: done(m, *got), said, pic=things[0] if things else None)
        self.skills.meant.meant(ask, said, start, several=True, places=True)

    def nothing_here(self, said: str) -> None:
        self.talk.words("I don't see what you mean", "No window is in front, and nothing is selected. Click it or select it, and ask again.", said=said, reply=True, mood="fail", life=8)

    def look(self, verb: str, ask, said: str, **more) -> None:
        def work(seen, job):
            if len(seen.text.strip()) < (12 if seen.chosen else 40):
                if seen.pictures:  # a photo, a chart, a scan: what he sees in it
                    if verb == "factcheck":
                        return claude_asks.web("Is what this picture shows and says true? Say first what it claims, then what you found.", job, "", seen.pictures)
                    return claude_asks.question(IN_PICTURE[verb], "", job, "\n".join(filter(None, (f"Picture: {seen.title}", seen.many and seen.many.names))), seen.pictures, many=bool(seen.many))
                raise Trouble("There are too few words here for that")
            at = seen.page.pointed if verb == "factcheck" and seen.page and not seen.chosen else ""
            sent = f"THE MOUSE RESTS ON THIS PART. If it makes a claim, check that one first:\n{at[:1500]}\n\nALL OF IT:\n{seen.text}" if len(at.split()) > 4 and len(at) < len(seen.text) * .8 else ""
            return ideas.ask_about_page(verb, seen.text, job, page_url=seen.place, page_title=seen.title, sent=sent, **more)

        def done(m, seen, got):
            if not isinstance(got, dict):
                return self.tell_it(m, verb, seen, got, said, subject=subject)
            one = self.skills.recall.had(subject, said or SHORT[verb], got["answer"], seen)
            self.skills.handy.answered(m, got, said, self.skills.recall.more(one, lambda asked: self.ask_here(asked, asked, seen)))
        subject = self.skills.recall.dealt()
        self.look_at_it(ask, said, BUSY[verb], work, done, whole=verb == "digest")

    @staticmethod
    def with_picture(got) -> Seen:
        """A window without words, or almost none: its picture goes along. With a picture selected in it only that one."""
        seen = Seen(got)
        if seen.mark and seen.mark.kind == "picture" and not seen.pictures:
            raise Final("I may not look at that picture", "You selected a picture, but pictures of a window may not go to Claude: you switched that off in the settings.") if not page.SEND else Trouble("I can't get a good look at that picture", "Put its window in front, so that all of it is on the screen, and ask again.")
        if not seen.pictures and got.pictured and len(got.body.strip()) < 40 and (shot := page.shown(got.hwnd)):
            seen.pictures = [page.jpeg(shot)]
        return seen

    def do_attack(self, ask, said: str) -> None:
        exe = windows.short(windows.program(self.skills.in_front())) if self.skills.in_front() else ""
        if re.search(r"\bwrong\b", said, re.I) and ask.on in ("this", "it", "that") and exe in SHELLS:  # "what's wrong with this", in a terminal
            return self.skills.wrong.do_wrong(replace(ask, what=""), said)
        self.look("attack", ask, said)

    def do_analyse(self, ask, said: str) -> None: self.look("analyse", ask, said)
    def do_factcheck(self, ask, said: str) -> None: self.look("factcheck", ask, said)

    def do_digest(self, ask, said: str) -> None:
        self.skills.meant.meant(ask, said, lambda things: self.skills.handy.summarize(things, None, said) if things and all(i["kind"] in ("file", "shell") for i in things) else self.look("digest", replace(ask, things=things), said), several=True, places=True)

    # --- telling it --------------------------------------------------------------------------------------
    def tell_it(self, m, verb: str, seen: Seen, got, said: str, extra=(), subject=None) -> None:
        """The whole of it in a few lines, then point by point. Each of them is marked where it stands, all at once."""
        head, full = ideas.in_words(verb, got)
        if seen.partly:
            full += "\n\n" + ideas.PARTLY
        if seen.told:
            full += "\n\n" + seen.told
        f = got.facts
        if verb == "digest":
            short = f.get("gist", "")
        elif verb in ideas.LOOKS_OUT:
            short = "\n".join(filter(None, [got.title, *(a + b for a, b in ideas.statements(verb, got))]))
        else:
            short = "\n".join(filter(None, [f.get("summary"), f.get("verdict_summary"), f.get("wants") and f"It wants you to {ideas.lead(f['wants'])}", f.get("missing") and f"It leaves out {ideas.lead(f['missing'])}"]))
            if verb == "factcheck" and not got.searched:
                short += "\nI could not check it online this time."
            if f.get("framing") == "satire":
                short = "This is satire, so it is not meant as fact.\n" + short
        short = "\n".join(filter(None, (short, seen.told)))
        items = [(self.head_of(verb, line), line.say + (f"\nBetter: {line.fix}" if line.fix else "") + (f"\nBefore: “{line.before}”" if line.before else "") + (f" ({line.source})" if line.source else "") + ("" if seen.hwnd else f"\n{quoted(verb, line)}"), line.quote) for line in got.lines]
        name = f"{SHORT[verb]} of {seen.title}"[:80]
        one = self.skills.recall.had(subject or self.skills.recall.dealt(), said or SHORT[verb], in_points(f"{head}. {short}", items), seen, private=verb in ("pay", "send"))  # what you buy or write to somebody is not written down
        acts = [*extra, ("Ask more", lambda m: self.talk.type("", self.skills.recall.more(one, lambda asked: self.ask_here(asked, asked, seen)), "Ask about it")), ("Save", lambda m: self.skills.handy.save(name, f"{head}\n\n{full}", m, seen.place or seen.title))]
        self.skills.spot.tell_points(m, head, short, items, seen, acts, said, mood="warn" if verb in ("catch", "pay", "send") and items else "read", seconds=2)

    @classmethod
    def head_of(cls, verb: str, line) -> str:
        """What a point is called: its name, or what kind it is and how its sentence begins."""
        return line.name or f"{cls.label(verb, line)}: {claude_asks.short(quoted(verb, line).strip('“”'))}"

    @staticmethod
    def label(verb: str, line) -> str:
        if verb == "attack":
            return "This one held" if line.held else ideas.CRITICS[line.kind]
        if verb == "factcheck":
            return ideas.VERDICTS.get(line.kind, "Unconfirmed")
        if verb == "analyse":
            return ideas.KINDS[line.kind]
        if verb in ideas.LOOKS_OUT and line.kind:
            return ideas.LABELS[verb][line.kind]
        return "Worth knowing"

    # --- a question about it (18), also about a video (39) ----------------------------------------------------
    def do_ask(self, ask, said: str) -> None:
        asked = ask.what or said
        if ask.things and ask.things[0] and ask.things[0]["name"] == "the last answer" and self.skills.mind.talked_ok():  # going on about it
            _, before, answer, seen = self.skills.mind.talked
            if seen:
                return self.ask_here(asked, said, seen, "" if self.skills.recall.dealt() else f"User: {before}\nKettle: {answer}")
            return self.ask_alone(asked, said)
        if ask.things and ask.things[0] and ask.things[0]["kind"] == "gone":  # that page is closed: what was said about it is still there
            return self.ask_alone(asked, said)

        def go(things):
            if not things and not self.skills.meant.meant_front():
                return self.nothing_here(said)
            self.ask_here(asked, said, things=things)
        self.skills.meant.meant(ask, said, go, several=True, places=True)

    def ask_here(self, asked: str, said: str, seen: Seen | None = None, before: str = "", things=()) -> None:
        """Your question, with what is in those things or in the window in front. before: what was said about it already."""
        hwnd, spot, subject, facts = self.skills.meant.meant_front(), next(iter(self.skills.handy.places()), None), self.skills.recall.dealt(), self.skills.facts.fitting(asked)

        def work(job):
            one = seen
            mine = [i for i in things if i]
            if one is None and len(mine) == 1 and mine[0].get("folder") and mine[0]["kind"] == "file" and many.about_pictures(asked):  # "the best photo in this folder": he has to see them
                mine = many.in_folder(mine[0]) or mine
            if one is None and mine:
                one = self.skills.handy.read_things(mine, job)
                if len(mine) < len(things) and hwnd:  # and the window beside it
                    got = page.read(hwnd, job)
                    one.whole = f"=== THE WINDOW IN FRONT: {got.subject} ===\n{got.text}\n\n=== {one.title} ===\n{one.whole}"
            if one is None:
                got = settled(page.read(hwnd, job, point=spot, picture=True), said)
                one = self.with_picture(got)
                if not got.cut and (got.pictured or not one.chosen) and (shot := page.shown(hwnd)):
                    one.pictures = [page.jpeg(shot)]
            title = f"Window title: {one.title}" if one.page else f"{'Folder' if one.file and one.file.get('folder') else 'File'}: {one.title}"
            mark = one.mark
            about = [title, one.place and f"Public website: {one.place}", one.page and one.page.chosen and f"Selected by the user{f', {mark.said}' if mark and mark.kind != 'words' else ''}: {one.page.chosen[:4000]}",
                     one.page and one.page.cut and f"The {'picture that goes along is' if len(one.page.cut) == 1 else 'pictures that go along are'} what the user selected in this window: the question is about that" + (". The colour of the selection lay over it, so its colours are only about right" if mark and mark.tinted else ""), mark and mark.partly and "More is selected than this: the program only told what is on the screen. Say so if it matters",
                     one.many and one.many.names, one.page and one.page.pointed and not one.page.chosen and f"Under the mouse (it may only rest there): {one.page.pointed[:1500]}",
                     one.spoken and f"Spoken in the video, the newest last:\n{one.spoken}", (told := before or self.skills.recall.earlier(self.skills.recall.place_seen(one), subject)) and f"Asked and answered before:\n{told[-6000:]}"]
            text, more = self.material(one, asked, job)
            return one, claude_asks.question(asked, text, job, "\n".join(filter(None, about)), one.pictures, facts, more, many=bool(one.many))

        def done(m, got):
            one, answer = got
            words, letters = answer["answer"], flat(one.whole)[0]
            quotes = [q for q in answer["quotes"] if len(flat(q)[0]) > 5 and flat(q)[0] in letters]
            self.skills.spot.basis = self.talk.now, one, tuple(quotes), tuple(answer.get("pages", ()))
            want = {i: Want("words", q) for i, q in enumerate(quotes)}
            talk = self.skills.recall.had(subject, asked, words, one)
            acts, told = [], one.told
            if one.many and (picks := one.many.picked(answer["picks"])):  # the picture that he chose is what you talk about now
                self.talk.this = first = picks[0]
                if SHOW.match(said or asked) and first.get("path") and not seen:
                    told = f"{told} I opened {'it' if len(picks) == 1 else 'the first'} for you."
                    self.skills.steps.sees_open(first, "", lambda: self.him.bag.launch(first))
                    picks = picks[1:]
                acts = [("Open it" if len(picks) == 1 and picks[0] is first else i["name"][:34], lambda m, i=i: self.talk.open(i, m), i) for i in picks[:3]]
            elif want and one.hwnd:
                acts = [("Show me where", lambda m: self.skills.spot.show_next(m, one.hwnd, want))]
            elif want and one.file and self.skills.spot.opens(one.file):
                acts = [("Mark it in the file", lambda m: self.skills.spot.open_and_mark(one.file, m, want))]
            acts += [("Ask more", lambda m: self.talk.type("", self.skills.recall.more(talk, lambda more: self.ask_here(more, more, one)), "Ask more")), ("Copy", lambda m: self.skills.handy.copy(self.skills.showing.full_words(m, words), m)), ("Save", lambda m: self.skills.handy.save(asked[:60], f"{asked}\n\n{self.skills.showing.full_words(m, words)}", m, one.place or one.title))]
            if self.skills.showing.show_answer(m, answer, acts, said, "\n".join(filter(None, (told, self.skills.recall.told_line(answer.get("used") or [])))), one, pic=self.talk.this if one.many and self.talk.this else one.file):
                return  # its rows show their own places on the page, when you click them
            if want and one.hwnd:
                self.skills.spot.point_at(m, one.hwnd, want)
            else:
                self.skills.spot.point_out(m, words)
        self.jobs.go(f"Looking in {things[0]['name']}" if len(things) == 1 and things[0] else f"Looking at {len(things)} pictures" if things and all(map(many.is_picture, things)) else f"Looking in {len(things)} files" if things else "Looking", work, done, said, pic=things[0] if things else None)

    def material(self, one: Seen, asked: str, job) -> tuple:
        """What goes along with a question: all of it when that is not too long or when you ask about all of it. Else the part that fits the question best, and how to get more."""
        got = one.page
        if one.chosen and one.mark and one.mark.kind != "words":  # a cell or a picture says little without what stands round it
            return "\n\n".join(filter(None, (one.text, got.text.strip() and f"ROUND IT, not selected:\n{got.text[:5000]}"))), None
        if one.chosen:
            return one.text, None
        if got and got.transcript:
            return f"{one.text}\n\nTHE PAGE ROUND IT:\n{got.text[:4000]}", None
        text, at = one.whole, max(0, one.whole.find(got.text[:300])) if got else 0
        if not got or got.begins and (len(text) <= passages.ALL_AT_ONCE or passages.WHOLE.search(asked)):
            return passages.chosen(text, asked, LONG, at), None

        def more() -> str:
            whole = text if got.begins else page.read(got.hwnd, job, whole=True).body  # a PDF in a browser was read from the page you see on
            return passages.chosen(whole, asked, LONG, at if got.begins else max(0, whole.find(text[:300])))
        if passages.WHOLE.search(asked):
            return more(), None
        return passages.chosen(text, asked, PART, at), more if len(text) > PART or not got.begins else None

    def ask_alone(self, asked: str, said: str) -> None:
        """A question that has nothing to do with your screen: only its words go out, with what you asked before."""
        subject, before, facts = self.skills.recall.dealt(), self.skills.recall.earlier(), self.skills.facts.fitting(asked)

        def done(m, got):
            self.skills.spot.basis = self.talk.now, None, (), tuple(got.get("pages", ()))
            one = self.skills.recall.had(subject, said or asked, got["answer"])
            self.skills.handy.answered(m, got, said or asked, self.skills.recall.more(one, lambda more: self.ask_alone(more, more)))
        self.jobs.go("Thinking", lambda job: claude_asks.question(asked, "", job, f"Asked and answered before:\n{before}" if before else "", facts=facts), done, said)

    def do_web(self, ask, said: str) -> None:
        self.look_up(ask.what or said, said)

    def look_up(self, asked: str, said: str) -> None:
        """Only your question goes out, and he says from which pages the answer comes."""
        subject = self.skills.recall.dealt()
        before = self.skills.recall.earlier(subject=subject) if subject else ""

        def done(m, got):
            words, pages = got["answer"], got["pages"]
            self.skills.spot.basis = self.talk.now, None, (), tuple(pages)
            one = self.skills.recall.had(subject, asked, words)
            sites = list(dict.fromkeys(p["url"].split("//")[-1].split("/")[0].removeprefix("www.") for p in pages))
            head, rest = claude_asks.headed(got)
            text = "\n".join(filter(None, (rest, f"From {', '.join(sites[:3])}." if sites else "" if got["searched"] else "I could not check this online.")))
            acts = [(f"Open {sites[0]}"[:34], lambda m: self.talk.open({"kind": "link", "name": sites[0], "url": pages[0]["url"]}, m))] if pages else []
            self.skills.showing.show_answer(m, {**got, "head": head}, [*acts, ("Ask more", lambda m: self.talk.type("", self.skills.recall.more(one, lambda more: self.look_up(more, more)), "Ask more")), ("Copy", lambda m: self.skills.handy.copy(self.skills.showing.full_words(m, words), m)),
                                                 ("Save", lambda m: self.skills.handy.save(asked[:60], "\n".join([asked, "", self.skills.showing.full_words(m, words), "", *(p["url"] for p in pages)]), m))], said, f"From {', '.join(sites[:3])}" if sites else "I could not check this online", mood="found", text=text)
        self.jobs.go("Looking it up", lambda job: claude_asks.web(asked, job, before), done, said)

    def do_said(self, ask, said: str) -> None:
        self.ask_here(said or "What was just said?", said)

    # --- show me this (23) --------------------------------------------------------------------------------------
    def do_unfold(self, ask, said: str) -> None:
        def work(seen, job):
            got = claude.shaped(claude_asks.RULES + UNFOLD, f"{seen.title}\n\n{seen.text}" if seen.text.strip() else f"{seen.title}. {seen.many.names if seen.many else 'Its pages are in the pictures.'}", "Show me this", job, seen.pictures, seconds=180)
            letters, items = flat(seen.whole)[0], []
            for one in got.get("findings") if isinstance(got.get("findings"), list) else []:
                if not isinstance(one, dict) or not one.get("say"):
                    continue
                quote = " ".join(str(one.get("quote") or "").split())
                if not seen.pictures and (len(quote) < 6 or flat(quote)[0] not in letters):
                    continue  # it does not stand there, so it is not shown
                items.append((claude_asks.words(one.get("title"), 72) or "Worth knowing", MARK.get(one.get("kind"), "") + claude_asks.words(one["say"], 210), "" if seen.pictures else quote))
            if not items:
                raise Final("The answer didn't match it", "So I left it out. Try it once more.")
            return claude_asks.words(got.get("title"), 100) or seen.title, items[:8]

        def done(m, seen, got):
            title, items = got
            full = "\n\n".join(f"{a}\n{b}" + (f"\n“{q}”" if q else "") for a, b, q in items)
            self.skills.recall.had(subject, said or "Show me this", in_points(title, items), seen)
            acts = [("Open it", lambda m: self.talk.open(seen.file, m))] if seen.file and not self.skills.spot.opens(seen.file) else []
            self.skills.spot.tell_points(m, title, "", items, seen, [*acts, ("Save", lambda m: self.skills.handy.save(f"Inside {os.path.splitext(seen.title)[0]}"[:80], f"{title}\n\n{full}", m, seen.place or seen.title))], said, mood="read", seconds=2, pic=seen.file)
        subject = self.skills.recall.dealt()
        self.look_at_it(ask, said, "Opening it up", work, done, whole=True)

    # --- trace it back (21) -----------------------------------------------------------------------------------------
    def do_trace(self, ask, said: str) -> None:
        def work(seen, job):
            one = seen.page
            if not seen.text.strip():
                raise Trouble("I see no words in it to trace back", "Select the claim, or ask me what the picture shows.")
            claim = trail.pick(seen.text[:20_000], one.chosen if one else "", one.pointed if one else "", seen.title, seen.place, seen.spoken, job)
            job.tell(f"“{claim.plain[:90]}”")
            return claim, trail.back(claim, seen.place, job, lambda step: job.tell({"search": "Searching", "open": f"Opening {step.words}", "read": f"Read {step.words}"}.get(step.what, "")) if step.what in ("search", "open", "read") else None)
        self.look_at_it(ask, said, "Following it back", work, lambda m, seen, got: self.tell_trail(m, seen, *got, said))

    def tell_trail(self, m, seen: Seen, claim, found, said: str) -> None:
        steps = [f"{n}. {' · '.join(filter(None, (s.site, s.date)))}" + (f"\n{s.drift}" if s.drift and n > 1 else "") for n, s in enumerate(found.stops, 1)]
        words = "\n".join(filter(None, (f"“{claim.plain}”", trail.why(found), found.changed and f"On the way: {found.changed}", *steps, trail.closing(found))))
        full = "\n\n".join(filter(None, (claim.plain, trail.why(found), found.changed, *(f"{s.site} {s.date}\n“{s.quote}”\n{s.url}" for s in found.stops), trail.closing(found))))

        self.skills.recall.had(self.skills.recall.dealt(), said, f"{trail.title(found)}. {words}", seen)

        def further(m):
            self.jobs.go("Looking for something older", lambda job: trail.back(claim, seen.place, job, first=found), lambda m, more: self.tell_trail(m, seen, claim, more, said), said, m)
        acts = [("Open the oldest", lambda m: self.talk.open({"kind": "link", "name": found.stops[0].site, "url": found.stops[0].url}, m))] if found.stops else []
        m.say(trail.title(found), words, [*acts, *([] if found.found else [("Look further", further)]), ("Save", lambda m: self.skills.handy.save(f"Where it comes from, {claim.plain[:40]}", f"{trail.title(found)}\n\n{full}", m, seen.place or seen.title))], said=said, reply=True, mood="found" if found.found else "ask", seconds=2)

    # --- quiz me (22) ----------------------------------------------------------------------------------------------------
    def do_quiz(self, ask, said: str) -> None:
        def work(seen, job):
            if not seen.text.strip():
                raise Trouble("There are no words here for a quiz", "It is a picture.")
            got = ideas.ask_about_page("quiz", seen.text, job, page_url=seen.place, page_title=seen.title)
            if len(got.lines) < 2:
                raise Trouble("There is too little here for a quiz")
            return got

        def done(m, seen, got):
            self.end_quiz()
            self.quiz, self.quiz_of, self.quiz_card = quiz.Quiz(got.lines), (got.title or seen.title, seen), m
            self.ask_next("")
        self.look_at_it(ask, said, BUSY["quiz"], work, done)

    def ask_next(self, before: str, mood: str = "ask") -> None:
        title, seen = self.quiz_of
        m = self.quiz_card
        if not m.out:
            m = self.quiz_card = self.talk.words("", reply=True)
        if self.quiz.over:
            m.say(self.quiz.verdict(), before, [("Once more", lambda m: self.quiz_said("again")), ("Save", lambda m: (self.skills.handy.save(f"Quiz, {title}"[:80], self.quiz.in_words(title), m, seen.place or seen.title), self.end_quiz())), ("Done", lambda m: self.end_quiz(True))], said="", reply=True, mood="love" if self.quiz.score == len(self.quiz.lines) else "done", seconds=2)
            return
        m.say(self.quiz.question(), before, [("Say it", lambda m: self.talk.listen()), ("Type it", lambda m: self.talk.type("", self.quiz_said, "Your answer")), ("Hint", lambda m: self.quiz_said("hint")), ("Skip", lambda m: self.quiz_said("skip"))], said="", reply=True, mood=mood, seconds=1.4)

    def quiz_said(self, words: str) -> None:
        got = self.quiz.reply(words)
        first = got.words.split("\n")[0]
        if got.kind == "end":
            return self.end_quiz(True)
        if got.kind == "hint":
            return self.ask_next(got.words.split("\n")[-1])
        if got.kind == "wrong":
            return self.ask_next(f"Not quite, one more try. {self.quiz._hint()}", "ask")
        self.ask_next("" if got.kind == "again" else first, {"right": "love", "shown": "fail"}.get(got.kind, "ask"))

    def end_quiz(self, away: bool = False) -> None:
        if self.quiz and away and self.quiz_card.out:
            self.quiz_card.put()
        self.quiz = None

    def takes(self, words: str) -> bool:
        """What you say or type during a quiz is an answer, unless it is clearly something else you want."""
        from words import understood
        if not self.quiz:
            return False
        if not self.quiz_card.out:  # you put it away
            self.end_quiz()
            return False
        line = self.quiz.lines[self.quiz.now] if not self.quiz.over else None
        if not (line and quiz.is_right(words, line)) and not quiz.is_order(words):
            if understood(words, list(self.talk.memory.names)).do != "other" and (self.quiz.over or len(words.split()) > 2):
                return False
        self.talk.done()
        self.quiz_said(words)
        return True

    # --- what can I do here (24) ----------------------------------------------------------------------------------------------
    def do_ideas(self, ask, said: str) -> None:
        """From what kind of window it is; nothing is sent for this."""
        hwnd = self.skills.in_front()
        self.skills.about_front(lambda it: self.offer_ideas(it, said), said, "look at") if hwnd else self.offer_ideas(None, said)

    def offer_ideas(self, it: dict | None, said: str) -> None:
        def say(words): return lambda m: (m.put(), self.talk.think(words, words))
        if not it:
            title, all_ = "Things to ask me", [("Find a file", say("find my latest file")), ("Where was I?", say("where was I")), ("Set a timer", lambda m: (m.put(), self.talk.type("", lambda w: self.talk.think(f"timer for {w}", w), "How long?"))), ("My notes", say("my notes"))]
        else:
            url, title_ = it.get("url") or "", it["title"].casefold()
            title = f"In {it['subject'][:40]}" if it["subject"] else "Here"
            always = [("Ask something", lambda m: (m.put(), self.talk.type("", lambda w: self.ask_here(w, w), "Ask about this window")))]
            if re.search(r"youtube\.com/watch|vimeo\.com/\d|netflix\.", url):
                all_ = [("What was just said?", say("what did they just say")), ("Digest it", say("digest this")), ("Quiz me", say("quiz me on this"))]
            elif re.search(r"mail\.google|outlook\.|mail\.yahoo|proton\.me|web\.whatsapp", url) or re.search(r"outlook|olk|thunderbird", windows.short(it["exe"])):
                all_ = [("Is this a trap?", say("is this a trap")), ("Before I send", say("before I send this")), ("Digest it", say("digest this"))]
            elif re.search(r"checkout|/cart|basket|/order|/booking|payment", url):
                all_ = [("Before I pay", say("before I pay")), ("The catch", say("find the catch")), ("Is this a trap?", say("is this a trap"))]
            elif re.search(r"\b(?:terms|conditions|privacy|agreement|contract|policy|eula|lease)\b", title_ + url):
                all_ = [("The catch", say("find the catch")), ("What changed?", say("what did they change")), ("Digest it", say("digest this"))]
            elif url.startswith("http"):
                all_ = [("Digest it", say("digest this")), ("Fact check", say("fact check this")), ("Attack it", say("attack this")), ("Quiz me", say("quiz me on this")), ("Trace it back", say("trace this back")), ("How it works on me", say("analyse this")), ("Is this a trap?", say("is this a trap"))]
            elif re.search(r"\.(?:docx|pptx)$", it.get("file", ""), re.I):
                all_ = [("Ready to hand in?", say("is this ready to hand in")), ("Attack it", say("attack this")), ("Digest it", say("digest this page")), ("Quiz me", say("quiz me on this")), ("Show me this", say("show me this")), ("Convert it", say("convert this file"))]
            elif it.get("file"):
                all_ = [("Show me this", say("show me this")), ("Digest it", say("digest this page")), ("Attack it", say("attack this")), ("Quiz me", say("quiz me on this")), ("Convert it", say("convert this file"))]
            else:
                all_ = [("Show me how", lambda m: (m.put(), self.talk.type("", lambda w: self.talk.think(f"show me how to {w}", w), "How do I…"))), ("Pin a note", lambda m: (m.put(), self.talk.type("", lambda w: self.talk.think(f"note: {w}", w), "Your note"))), ("Digest it", say("digest this"))]
            all_ = [*always, *all_]

        def show(m, at=0):
            some = all_[at:at + 3]
            more = [("More", lambda m: show(m, at + 3 if at + 3 < len(all_) else 0))] if len(all_) > 4 else all_[3:4]
            m.say(title, "What shall I do?", [*some, *more], said=said, reply=True, mood="ask", life=20, seconds=2)
        show(self.talk.words("", reply=True))


def in_points(head: str, items: list) -> str:
    """A card with points in one piece, numbered as you see it: so "the second one" can be found again."""
    return " ".join([head, *(f"{n}. {a}: {b}" if b else f"{n}. {a}" for n, (a, b, _) in enumerate(items, 1))])


def quoted(verb: str, line) -> str:
    """A secret in your message is not shown again, and does not go along with a later question."""
    if verb == "send" and line.say == SECRET:
        return HIDDEN
    words = " ".join(line.quote.split())
    return f"“{covered(words) if verb == 'send' else words}”"
