"""He looks out for you: is this a trap, where is the catch, what will it really cost, is this good to send, and what did they change. He never clicks, pays or sends."""

from __future__ import annotations

import os
import re
from dataclasses import replace

from PyQt6.QtGui import QGuiApplication

import document
import ideas
import lookout
import many
import page
import privacy
import trap
import windows
from jobs import Final, Trouble
from looks import BUSY, Seen
from oldpages import old_copy
from parts import Part

LONG = 120_000  # letters of terms that are read in one go: the catch is rarely on the first screen
AROUND = 5000  # letters of the talk that a reply belongs to
MAIL = re.compile(r"^https?://(?:mail\.google|outlook\.(?:live|office)|mail\.yahoo|mail\.proton|web\.whatsapp|web\.telegram|www\.messenger|app\.slack|teams\.(?:microsoft|live))\.", re.I)
MAILERS = {"outlook", "olk", "thunderbird", "whatsapp", "telegram", "slack", "teams", "ms-teams", "signal"}


def versions(a: str, b: str) -> bool:
    """Is it the same text at two moments? Then many of its lines are the same, or nearly."""
    lines = [{" ".join(re.findall(r"\w+", s.casefold())) for s in re.split(r"[.!?]\s|\n", text)} - {""} for text in (a, b)]
    few, many_ = sorted(lines, key=len)
    if not few or any(len(s) for s in few & many_):
        return bool(few) and (len(few) < 8 or len(few & many_) / len(few) > .12)
    words = [set(re.findall(r"\w{3,}", t.casefold())) for t in (a, b)]
    return len(words[0] & words[1]) > .5 * min(map(len, words))


def inside(box: tuple, spot) -> bool:
    return bool(spot) and box[0] <= spot[0] <= box[2] and box[1] <= spot[1] <= box[3]


class Guards(Part):
    """Part of Skills."""

    # --- is this a trap (25) ---------------------------------------------------------------------------
    def do_trap(self, ask, said: str) -> None:
        spot = next(iter(self.skills.handy.places()), None)

        def subject(seen: Seen):
            one = seen.page
            if one is None:
                return trap.build_subject(seen.text, source_kind="file", title=seen.title)
            blind = "I read this off a picture, so I can't see where its links go" if one.pictured else ""
            if one.chosen:  # a link in what you selected may show other words than its address
                return trap.build_subject(one.chosen, source_kind="selection", explicit_url=next((u for w, u, _ in one.links if len(w) > 3 and w in one.chosen), ""), shown=next((w for w, u, _ in one.links if len(w) > 3 and w in one.chosen), ""), blind=blind)
            under = next(((w, u) for w, u, box in one.links if inside(box, spot)), None)
            if under:
                return trap.build_subject(one.pointed or under[0], title=under[0][:80] or "This link", explicit_url=under[1], shown=under[0], blind=blind)
            if MAIL.match(one.url) or windows.short(one.exe) in MAILERS or re.search(r"\blink\b", ask.on):
                out = [(w, u) for w, u, _ in one.links if not MAIL.match(u) and trap.owner(trap.host_of(u)) != trap.owner(trap.host_of(one.url))]
                worst = trap.worst_link(out) if out else ("", "")
                return trap.build_subject(one.text, title=one.subject, explicit_url=worst[1], shown=worst[0], links=len(out), blind=blind)
            return trap.build_subject(one.text, title=one.subject, explicit_url=one.url, own_page=bool(one.url), blind=blind)

        def work(seen, job):
            it = subject(seen)
            return self._run_trap(it, job)
        self.skills.looks.look_at_it(ask, said, "Checking it", work, lambda m, seen, got: self.tell_trap(m, seen, *got, said), want=("links",))

    @staticmethod
    def _run_trap(it, job):
        hops = [it.url] if it.url else []
        signs = trap.analyze_signs(it, hops)
        try:
            ai, advice = trap.ask_about_trap(it, hops, signs, job)
            note = ""
        except Trouble as e:  # his own checks still count
            if not job.going:
                raise
            ai, advice, note = [], "", e.title
        return it, ai, advice, note, trap.build_report(it, hops, ai_signs=ai, ai_advice=advice)

    def check_text(self, text: str, said: str = "") -> None:
        """Check copied text or a link using the same trap analysis and card as do_trap."""
        if privacy.secrets_in(text):
            self.talk.words("I leave that alone", "It holds a password, code or card number.", said=said, reply=True, mood="fail", life=7)
            return
        seen = Seen(None, {"kind": "text", "name": "what you copied", "text": text}, document.DocumentContent(text=text))

        def work(job):
            return self._run_trap(trap.build_subject(text, source_kind="clipboard"), job)
        self.jobs.go("Checking it", work, lambda m, got: self.tell_trap(m, seen, *got, said), said)

    def tell_trap(self, m, seen: Seen, it, ai, advice: str, note: str, report, said: str) -> None:
        if note and report.level == "clear":  # the wording was not read: that is no "nothing wrong"
            report = replace(report, headline="I couldn't check this well enough", signs=tuple(s for s in report.signs if s.say != trap.WORDING_FINE))
        words = "\n".join(filter(None, [*(f"• {s.say}" for s in report.signs), note and f"{'I could only check the address' if it.url else 'I only looked for the usual signs, nobody read it for you'}: {note}.", report.advice]))
        full = trap.in_words(it, report)[1]

        def follow(m):
            def work(job):
                hops, trace_note, problem = trap.trace_url(it.url, lambda: job.going)
                return trap.build_report(it, hops or [it.url], traced=True, trace_note=trace_note, problem=problem, ai_signs=ai)
            self.jobs.go("Seeing where it goes", work, lambda m, more: self.tell_trap(m, seen, it, ai, advice, note, more, said), said, m)
        host = trap.host_of(it.url)
        acts = [("See where it goes", follow)] if it.url and not report.traced and not it.own_page and not trap.gives_away(it.url) and not trap.well_known(host) else []
        if acts:
            words += f"\nI haven't opened the link. If I look where it goes, {trap.owner(host)} can see that somebody asked."
        talk = self.skills.recall.had(self.skills.recall.dealt(), said, f"{report.headline}. {words}", seen)
        m.say(report.headline, words, [*acts, ("Save", lambda m: self.skills.handy.save(f"Trap check, {it.title}"[:80], f"{report.headline}\n\n{full}", m, seen.place or seen.title)), ("Ask more", lambda m: self.talk.type("", self.skills.recall.more(talk, lambda asked: self.skills.looks.ask_here(asked, asked, seen)), "Ask about it"))], said=said, reply=True, mood={"trap": "warn", "care": "warn"}.get(report.level, "talk"), seconds=2.4)

    # --- the catch (26), before I pay (27), before I send (28) ------------------------------------------------
    def do_catch(self, ask, said: str) -> None:
        def work(seen, job):
            if seen.page and not seen.page.chosen:
                self.keep_page(seen.page)
            text = seen.page.chosen if seen.page and len(seen.page.chosen) > 60 else seen.whole[:LONG]
            seen.text, seen.partly = text, len(seen.whole) > LONG
            return self.asked("catch", seen, job)
        self.skills.looks.look_at_it(ask, said, BUSY["catch"], work, lambda m, seen, got: self.skills.looks.tell_it(m, "catch", seen, got, said), whole=True)

    def do_pay(self, ask, said: str) -> None:
        def work(seen, job):
            ticked = seen.page.ticked if seen.page else []
            return self.asked("pay", seen, job, sent=f"{seen.text}\n\n{lookout.ticked_note(ticked)}", ticked=ticked)
        self.skills.looks.look_at_it(ask, said, BUSY["pay"], work, lambda m, seen, got: self.skills.looks.tell_it(m, "pay", seen, got, said), want=("ticked",))

    @staticmethod
    def asked(verb: str, seen: Seen, job, **more):
        if len(seen.text.split()) < 4:
            raise Trouble("There are too few words here for that")
        return ideas.ask_about_page(verb, seen.text, job, page_url=seen.place, page_title=seen.title, **more)

    def do_send(self, ask, said: str) -> None:
        """The message is what stands in the field you type in, or in the biggest one. In Word or Notepad it is all there is."""
        def work(seen, job):
            one, message, around = seen.page, "", ""
            typed = [f for f in (one.fields if one else []) if len(f[1].split()) >= 3]
            longest = max(typed, key=lambda f: (f[2] and len(f[1].split()) >= 8, len(f[1])), default=None)
            if longest:
                message, around = longest[1], one.body.replace(longest[1], " ")
                head = "\n".join(f"{f[0] or 'A field'}: {f[1][:300]}" for f in one.fields if f is not longest)[:2400]
                sent = f"FIELDS AROUND IT:\n{lookout.covered(head) or '- none with text'}\n\nTHE REST OF THE WINDOW (earlier messages, menus):\n{lookout.covered(around[:AROUND])}\n\nMESSAGE:\n{lookout.covered(message)}"
            else:
                if one and windows.short(one.exe) in windows.BROWSERS and not one.chosen:
                    raise Final("I can't see a message you're writing", "Open it, click in it, and ask me again.")
                message = seen.text
                sent = f"MESSAGE:\n{lookout.covered(message)}"
            if len(message.split()) < 3:
                raise Final("There is hardly anything in it yet")
            seen.text, seen.partly = message, False
            return ideas.ask_about_page("send", message, job, page_url=seen.place, page_title=seen.title, sent=sent, own=lookout.slips(message, around))

        def done(m, seen, got):
            better = [line for line in got.lines if line.fix]
            extra = [("Copy it improved", lambda m: self.copy_better(ideas.rewritten(seen.text, better), m))] if better else []
            self.skills.looks.tell_it(m, "send", seen, got, said, extra)
        self.skills.looks.look_at_it(ask, said, BUSY["send"], work, done, want=("fields",))

    def copy_better(self, words: str, m) -> None:
        QGuiApplication.clipboard().setText(words)
        m.say("Copied, with the better words in it", "Paste it over your message, and read it once more yourself.", life=8, reply=True, mood="done", seconds=1.4)

    # --- what did they change (29) ---------------------------------------------------------------------------------
    def keep_page(self, one) -> bool:
        """A copy on this PC, to compare with later. Only of a whole public page."""
        return bool(one.place and not one.chosen and not one.pictured and self.skills.kept.keep(one.place, one.subject, one.body))

    def do_keep(self, ask, said: str) -> None:
        hwnd = self.skills.in_front()

        def work(job):
            one = page.read(hwnd, job, whole=True)
            if not one.place:
                raise Trouble("I can only remember public web pages", "This one belongs to an account, or is not on the web.")
            if not self.keep_page(one):
                raise Trouble("I couldn't keep a copy of it")
            return one
        self.jobs.go("", work, lambda _, one: self.talk.words("I'll remember this page", "Ask me later: “what did they change?”", said=said, reply=True, life=7, mood="done"), said, quiet=True)

    def do_changed(self, ask, said: str) -> None:
        self.skills.meant.meant(ask, said, lambda things: self.compare_these([i for i in things if i["kind"] == "file" and not i.get("folder")], said), several=True)

    def compare_these(self, things: list, said: str) -> None:
        if len(things) > 2 or things and len(things) == 2 and any(map(many.is_picture, things)):  # more than two versions, or pictures: he looks at all of them
            return self.skills.looks.ask_here(said or "What is the difference between these?", said, things=things)
        if len(things) == 2:
            return self.compare_files(things, said)
        if things:
            it = things[0]
            return self.skills.handy.ask_for("With which one shall I compare it?", f"Drop the other version of {it['name']} on me.", lambda items: self.compare_files([items[0], it], said), said)
        if re.search(r"\b(?:these|two|both|them)\b", said, re.I):
            return self.skills.handy.ask_for("Which two?", "Drop both versions on me together.", lambda items: self.compare_files(items[:2], said) if len(items) > 1 else self.skills.handy.ask_for("And the other one?", f"I have {items[0]['name']}.", lambda more: self.compare_files([items[0], more[0]], said), said), said)
        self.compare_page(said)

    def compare_page(self, said: str, archive: bool = False, m=None) -> None:
        hwnd = self.skills.in_front()
        if not hwnd:
            self.talk.words("There is no window in front", "Click the page you mean, and say it again.", said=said, reply=True, mood="fail", life=7)
            return

        def work(job):
            one = page.read(hwnd, job, whole=True)
            if not one.place:
                raise Trouble("I can only do that for public web pages", "For two versions of a file: choose both in my bag, or drop them on me.")
            old = self.skills.kept.last(one.place)
            if archive:
                job.tell("Asking the Internet Archive")
                old = old_copy(one.place, lambda: job.going)
            seen = Seen(one)
            if old is None:
                return seen, None, self.keep_page(one)
            self.keep_page(one)
            where = f"the Internet Archive's copy of {old.day}" if archive else f"the copy I kept on {old.day}"
            return seen, self.compare(old.text, one.body, where, seen, job), True

        def done(m, got):
            seen, answer, kept = got
            if answer is None:
                m.say("I haven't seen this page before", ("I kept a copy to compare with next time. " if kept else "") + "The Internet Archive may have an old one. Looking there tells them this page's address.", [("Look there", lambda m: self.compare_page(said, True, m)), ("No", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=2)
                return
            self.skills.looks.tell_it(m, "changed", seen, answer, said)
        self.jobs.go(BUSY["changed"], work, done, said, m)

    def compare_files(self, two: list, said: str) -> None:
        if len(two) < 2 or two[0]["path"] == two[1]["path"]:
            self.talk.words("That is the same file twice", "Give me two versions.", said=said, reply=True, life=7, mood="fail")
            return

        def work(job):
            try:
                old, new = sorted(two, key=lambda it: os.path.getmtime(it["path"]))
            except OSError:
                raise Trouble("One of the two isn't there any more", "It was moved or deleted meanwhile. Drop both on me again.") from None
            texts = [document.read_document(it["path"], lambda: job.going) for it in (old, new)]
            if not all(t.text.strip() for t in texts):
                raise Trouble("One of them has no words I can read", "It may be a scan or a picture.")
            seen = Seen(None, new, texts[1])
            if not versions(texts[0].text, texts[1].text):  # two reports, two CVs: a list of every sentence that differs says nothing
                return None, [old, new]
            return seen, self.compare(texts[0].text, texts[1].text, old["name"], seen, job)

        def done(m, got):
            if got[0]:
                return self.skills.looks.tell_it(m, "changed", *got, said)
            m.put()
            self.skills.looks.ask_here(said or "What is the difference between these?", said, things=got[1])
        self.jobs.go(BUSY["changed"], work, done, said, pic=two[0])

    @staticmethod
    def compare(old: str, new: str, against: str, seen: Seen, job):
        found = lookout.differences(old, new)
        if not found:
            return ideas.PageAnswer(facts={"compared": f"Every sentence is the same as in {against}."})
        chosen, words = lookout.listed(found)
        seen.text, seen.partly = new, False
        got = ideas.ask_about_page("changed", new, job, page_url=seen.place, page_title=seen.title, sent=words, changes=chosen)
        got.facts["compared"] = f"Compared with {against}. {len(found)} sentence{'s differ' if len(found) != 1 else ' differs'} in all."
        return got
