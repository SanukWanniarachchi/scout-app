"""His memory at work: which subject a sentence goes on with, what you told him once, and the cards on which you see, change or forget it."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, replace

import keep
import windows
from meant import KIND_WORDS, name_words
from page import VIDEO
from profile import FIELD_MAP
from privacy import HIDDEN, hide_secrets, secrets_in
from subjects import Subject, place_of, same_place
from parts import Part

READS = {"ask", "digest", "unfold", "explain", "simplify", "translate", "attack", "analyse", "factcheck", "trace", "quiz", "mark"}  # what he does with something you read
BACK = {"it", "that", "them", "those", "that one"}  # points back at something


POINTS = re.compile(r"\b(?:it|its|it's|that|this|they|them|those|these|he|she|him|her|then|there|one)\b", re.I)  # the sentence leans on what was said before


def told(facts, subjects, text: str, last: str = "") -> list:
    """What you told him that can matter for this sentence. "It moved to the 14th" doesn't say what moved: then your last question counts too, and what it was about."""
    found, now = facts.fitting(text), subjects.now
    if POINTS.search(text):
        found += [f for f in facts.fitting(" ".join([last, *([now.name, *(turn[1] for turn in now.turns[-1:])] if now else [])])) if f not in found]
    return found[:6]


@dataclass
class Dealing:
    """What one sentence of yours is about."""
    run: int
    subject: Subject | None
    text: str = ""
    said: str = ""
    other: object = None  # the other one it can be: a Subject or "new"
    back: bool = False    # it came back to an older one
    turn: list | None = None  # what was written down for it


class Recall(Part):
    """Part of Skills."""

    dealing: Dealing | None = None
    was_about = None  # what he took it for, before you said it was something else

    # --- which subject ----------------------------------------------------------------------------------------
    def deal(self, subject, text: str = "", said: str = "", other=None, back: bool = False) -> None:
        self.dealing = Dealing(self.talk.run, subject, text, said, other, back)

    def dealt(self) -> Subject | None:
        """The subject of what you said last, if that is known."""
        return self.dealing.subject if self.dealing and self.dealing.run == self.talk.run else None

    def more(self, subject, then):
        """For "Ask more" on a card: what you ask then goes on with the subject of that card, whatever came in between."""
        def go(words):
            self.deal(subject)
            then(words)
        return go

    def place_here(self) -> dict | None:
        """The page in front of you, as far as he knows it already."""
        return place_of(window=self.skills.window) if self.skills.window and self.skills.window["hwnd"] == self.skills.in_front() else None

    @staticmethod
    def place_seen(seen) -> dict | None:
        """The file or page that he read."""
        if not seen:
            return None
        if seen.file:
            return place_of(seen.file)
        one = seen.page
        return place_of(window={"subject": one.subject, "url": windows.clean(one.url), "file": one.file, "exe": one.exe}) if one else None

    def earlier(self, on: dict | None = None, subject: Subject | None = None) -> str:
        """What was said before about the subject of this question, and nothing of any other."""
        one = subject or self.dealt() or self.skills.subjects.about(on)
        return one.words(self.skills.subjects.clock()) if one else "" if on else self.skills.mind.recent()

    def had(self, subject: Subject | None, asked: str, said: str, seen=None, private: bool = False, on: dict | None = None) -> Subject:
        """An answer: it is the last one now, and belongs to its subject. Without one, to that of the file or page it came from."""
        self.skills.mind.talked, on, hwnd = (self.talk.now, asked, said, seen), self.place_seen(seen) or on, self.skills.in_front()
        one = subject or self.skills.subjects.about(on) or self.skills.subjects.new(seen.title if seen else "", on)
        private = private or bool(hwnd) and windows.private(windows.title(hwnd), windows.program(hwnd))
        same = not one.on or not on or same_place(one.on, on)  # it stays with the place where it began
        self.skills.subjects.had(one, asked, said, None if one.on else on, seen if same else None, private)
        if self.dealing and self.dealing.subject is one:
            self.dealing.turn = one.turns[-1]
        return one

    def from_subject(self, step, here):
        """A step on a subject gets what that was about: its file, the page if it is in front of you, or the words that he read there."""
        if not step.things or not any(isinstance(i, dict) and i.get("kind") in ("subject", "fact") for i in step.things):
            return step
        out = []
        for it in step.things:
            if isinstance(it, dict) and it.get("kind") == "fact":
                if step.do in ("fact", "forget"):
                    out.append(it)
            elif isinstance(it, dict) and it.get("kind") == "subject":
                out.append(self.what_of(it["subject"], here, step.do))
            else:
                out.append(it)
        if step.do != "ask" or not any(out):  # nothing but the window in front
            out = [i for i in out if i]
        return replace(step, things=out)

    @staticmethod
    def what_of(one: Subject, here, do: str) -> dict | None:
        """None: it is the window in front."""
        on = one.on
        if on and on["kind"] == "file":
            now = keep.check(dict(on))
            if now.get("state") != "lost":
                return {**on, **now}
        elif on and here.window and same_place(on, place_of(window=here.window)):
            return None
        elif on and do == "open" and on.get("url"):
            return {"kind": "link", "name": on["name"], "url": on["url"]}
        if one.seen and one.seen.whole.strip():
            return {"kind": "text", "name": on["name"] if on else one.name, "text": one.seen.whole}
        return {"kind": "gone", "name": on["name"] if on else one.name, "url": (on or {}).get("url", "")}

    def is_gone(self, things, said: str) -> bool:
        """It says so when what you mean was closed, and he has no words of it any more."""
        it = next((i for i in things or [] if isinstance(i, dict) and i.get("kind") == "gone"), None)
        if it:
            open_ = [("Open it", lambda m: self.talk.open({"kind": "link", "name": it["name"], "url": it["url"]}, m))] if it.get("url") else []
            self.talk.words(f"“{it['name'][:60]}” isn't open any more", "Open it again, and ask me then.", open_, said=said, reply=True, mood="fail", life=12)
        return bool(it)

    def unclear(self, ask, text: str = "") -> bool:
        """A rule knows what to do, but not with what: "that" can be what you talked about or what is in front, and "the contract" one of yesterday. Claude decides those."""
        on, now = ask.on.strip().casefold(), self.skills.subjects.now
        if ask.do == "said":  # "what does it say": in a video that is what somebody says there
            return now is not None and bool(re.search(r"\bit\b", text, re.I)) and not (self.skills.window and self.skills.window["hwnd"] == self.skills.in_front() and VIDEO.search(self.skills.window.get("url") or ""))
        if ask.do not in READS or ask.things is not None:
            return False
        if on in BACK:
            just = self.talk.this and self.talk.now - self.talk.last_seen < 45 and self.talk.last_seen >= self.skills.mind.talked[0]  # a thing that you gave him after his last answer
            return now is not None and not just
        named = name_words(on) or {w for w in on.split()[-1:] if on.startswith("the ") and w not in KIND_WORDS}
        window = self.skills.window if self.skills.window and self.skills.window["hwnd"] == self.skills.in_front() else None
        if not named or window and any(w in window["subject"].casefold() for w in named):
            return False
        found = self.skills.subjects.fitting(" ".join(named))
        return bool(found) and not any(one.on and (one.on["kind"] == "file" or same_place(one.on, place_of(window=window))) for one in found)  # a file by its name he finds himself, see choose() in meant.py

    # --- "About: …" on a card -----------------------------------------------------------------------------------
    def with_subject(self, acts: list) -> list:
        """When he went back to an older subject, or could not be sure, the card says which one he took, and you can change it."""
        d = self.dealing
        if not d or d.run != self.talk.run or not d.subject or not (d.back or d.other):
            return acts
        name = d.subject.name
        return [*acts[:3], (f"About: {name[:26].strip()}{'…' if len(name) > 26 else ''}", lambda m: self.switch(m, d))]

    def switch(self, m, d: Dealing) -> None:
        if d.other:
            return self.take_for(m, d, d.other)
        others = [s for s in self.skills.subjects.all if s is not d.subject][:2]
        m.say("What is it about?", "", [*((s.name[:44], lambda m, s=s: self.take_for(m, d, s)) for s in others), ("Something new", lambda m: self.take_for(m, d, "new"))], said=d.said, reply=True, mood="ask", seconds=2)

    def take_for(self, m, d: Dealing, which) -> None:
        """You meant another subject: the same question again, about that one."""
        self.skills.subjects.take_back(d.subject, d.turn)
        self.was_about = d.subject if d.subject in self.skills.subjects.all else "new"
        m.put()
        self.talk.run += 1
        self.skills.steps.chain = None
        self.talk.pose("thinking")
        self.skills.mind.work_it_out(d.text, d.said, meant=which)

    # --- what you told him -----------------------------------------------------------------------------------------
    def do_fact(self, ask, said: str) -> None:
        text = ask.what.strip()
        if not text:
            return self.talk.type("", lambda words: self.do_fact(replace(ask, what=words), words), "What shall I remember?")
        if HIDDEN in text or secrets_in(text) or secrets_in(said) or hide_secrets(said) != said:
            return self.talk.words("I don't keep passwords or card numbers", "What I remember goes along with your questions, so a secret doesn't belong there. A password program keeps it safe.", said=said, reply=True, mood="warn", life=12)
        if now := self.skills.profile.told(said) or self.skills.profile.told(text):
            return self.new_detail(*now, said)
        instead = next((i["fact"]["id"] for i in ask.things or [] if isinstance(i, dict) and i.get("kind") == "fact" and not i["fact"].get("profile")), None)
        try:
            one, old = self.skills.facts.add(text, ask.who, instead)
        except ValueError as e:
            return self.talk.words("I couldn't remember that", str(e), said=said, reply=True, mood="fail", life=8)

        def undo(m):
            self.skills.facts.put_back(old, one)
            m.say("Undone", life=2.5)
        self.talk.words("I'll remember that", one["text"] + (f"\nInstead of: {old['text']}" if old and old["text"] != one["text"] else ""), [self.skills.undo.undoable("remembering that", undo), ("Change it", lambda m: self.change_fact(one, m))], said=said, reply=True, life=10, mood="love", seconds=1.6)

    def new_detail(self, key: str, value: str, said: str) -> None:
        """It is in your profile already: there it changes, or he would know two of them."""
        mine = self.skills.profile
        try:
            now, old = mine.set(key, value)
        except ValueError as e:
            return self.talk.words("I couldn't change your profile", str(e), said=said, reply=True, mood="fail", life=8)
        label = FIELD_MAP[key][0]
        if now == old:
            return self.talk.words("That's in your profile already", f"{label}: {now}", said=said, reply=True, life=5)

        def undo(m):
            mine.put_back({key: old})
            m.say("It's as it was", f"{label}: {old}", life=3)
        self.talk.words("I changed your profile", f"{label}: {now}\nInstead of: {old}", [self.skills.undo.undoable("changing your profile", undo)], said=said, reply=True, life=8, mood="love", seconds=1.2)

    def change_fact(self, one: dict, m) -> None:
        def new(words):
            try:
                now, _ = self.skills.facts.add(words, one.get("words", ""), one["id"])
            except ValueError as e:
                return self.talk.words("I couldn't change that", str(e), reply=True, mood="fail", life=8)
            self.talk.words("Changed", now["text"], reply=True, life=6, mood="love", seconds=1.2)
        m.put()
        self.talk.type(one["text"], new, "What is it now?")

    def forget_mine(self, some: list, said: str = "") -> None:
        """Details of your profile: your address is several of them."""
        mine = self.skills.profile
        try:
            old = mine.forget(some)
        except ValueError as e:
            return self.talk.words(str(e), said=said, reply=True, mood="fail", life=6)
        if not old:
            return self.talk.words("That isn't in your profile any more", said=said, reply=True, life=5)

        def undo(m):
            mine.put_back(old)
            m.say("It's in your profile again", life=3)
        self.talk.words("I took that out of your profile", "\n".join(one["text"] for one in some), [self.skills.undo.undoable("forgetting something in your profile", undo)], said=said, reply=True, life=8, mood="present", seconds=.8)

    def forget_fact(self, one: dict, said: str = "", m=None) -> None:
        try:
            old = self.skills.facts.forget(one["id"])
        except ValueError as e:
            return self.talk.words(str(e), said=said, reply=True, mood="fail", life=6)
        if m:
            m.put()
        if old:
            def undo(m):
                self.skills.facts.put_back(old)
                m.say("I remember it again", old["text"], life=3)
            self.talk.words("I forgot that", old["text"], [self.skills.undo.undoable("forgetting something you told me", undo)], said=said, reply=True, life=8, mood="present", seconds=.8)
        else:
            self.talk.words("I don't remember that any more", said=said, reply=True, life=5)

    def told_line(self, used: list) -> str:
        """Under an answer: what of yours he used for it."""
        return "\n".join(f"{'From your profile' if one.get('profile') else 'You told me'}: “{one['text']}”" for one in used[:2])

    # --- all of it ------------------------------------------------------------------------------------------------------
    def remembered(self, said: str = "", m=None, at: int = 0) -> None:
        """What you told him, your names for things, and what you talked about; four at a time."""
        talk, names = self.talk, sorted(self.talk.memory.names.items(), key=lambda n: -n[1].get("since", 0))
        rows = [(one["text"][:60], lambda m, one=one: self.one_fact(one, m)) for one in self.skills.facts.all]
        rows += [(n, lambda m, n=n: talk.one_name(n, m), it) for n, it in names]
        if self.skills.subjects.all:
            rows.append(("What we talked about", lambda m: self.talks(m=m)))
        if not rows:
            return talk.words("I remember nothing yet", "Say “remember that my exam is on 12 March”. Or drop something on me and say “remember this as coursework”.", said=said, reply=True, mood="present", life=11)
        self.pages("What I remember", rows, said, m, at)

    def pages(self, title: str, rows: list, said: str = "", m=None, at: int = 0) -> None:
        part = rows[at:at + 4]
        if len(rows) > 4:
            part = [*rows[at:at + 3], ("More", lambda m: self.pages(title, rows, said, m, at + 3 if at + 3 < len(rows) else 0))]
        m = m if m and m.out else self.talk.words("", said=said, reply=True)
        m.say(title, "", part, said=said, reply=True, mood="present", seconds=.9)

    def one_fact(self, one: dict, m) -> None:
        if one not in self.skills.facts.all:
            return self.remembered(m=m)
        m.say(one["text"], f"You told me {keep.ago(one.get('when', time.time()))}.", [("Change it", lambda m: self.change_fact(one, m)), ("Forget it", lambda m: self.forget_fact(one, m=m)), ("Back", lambda m: self.remembered(m=m))], reply=True)

    def do_talks(self, ask, said: str) -> None:
        self.talks(said)

    def talks(self, said: str = "", m=None) -> None:
        rows = [(one.name[:60], lambda m, one=one: self.one_talk(one, m)) for one in self.skills.subjects.all]
        if not rows:
            return self.talk.words("We haven't talked about anything yet", "I keep what you ask me and what I say for a week, on this PC.", said=said, reply=True, mood="present", life=9)
        self.pages("What we talked about", rows, said, m)

    def one_talk(self, one: Subject, m) -> None:
        if one not in self.skills.subjects.all or not one.turns:
            return self.talks(m=m)
        when, asked, answer = one.turns[-1]
        on = f"\nFrom “{one.on['name'][:60]}”" if one.on and one.on["name"] != one.name else ""

        def forget(m):
            was = self.skills.subjects.forget(one)

            def undo(m):
                self.skills.subjects.put_back(was)
                m.say("I remember it again", life=2.5)
            m.say("I forgot that talk", one.name, [self.skills.undo.undoable("forgetting a talk", undo)], life=7, reply=True)
        m.say(one.name, f"{keep.begin(keep.ago(when))} you asked: “{asked}”\n{answer}{on}", [("Go on with it", lambda m: (m.put(), self.talk.type("", self.more(one, lambda words: self.go_on(one, words)), f"About {one.name[:28]}"))), ("Forget it", forget), ("Back", lambda m: self.talks(m=m))], reply=True)

    def go_on(self, one: Subject, words: str) -> None:
        """You chose that subject yourself, so nothing has to be guessed."""
        self.was_about = None
        self.talk.pose("thinking")
        self.skills.mind.work_it_out(words, words, meant=one)

    def do_untalk(self, ask, said: str) -> None:
        if not self.skills.subjects.all:
            return self.talk.words("There is nothing to forget", said=said, reply=True, life=4)
        was = self.forget_talks()

        def undo(m):
            self.skills.subjects.put_back(was)
            m.say("I remember it again", life=2.5)
        self.talk.words("I forgot what we talked about", "What you asked me to remember is still there.", [self.skills.undo.undoable("forgetting what we talked about", undo)], said=said, reply=True, life=8, mood="present")

    def forget_talks(self) -> list:
        self.skills.mind.talked, self.dealing = (0.0, "", "", None), None
        return self.skills.subjects.forget()
