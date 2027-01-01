"""What stands on his card can be said as well as pressed: "the second one", "budget may", "show the folder". And Claude knows what stood there, so that "summarize the second one" works too.

Part of Skills."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import find
import meant
from words import understood
from parts import Part

NTH = {w: n for n, all_ in enumerate(("first 1st one 1 top", "second 2nd two 2", "third 3rd three 3", "fourth 4th four 4", "fifth 5th five 5", "sixth 6th six 6")) for w in all_.split()} | {"last": -1, "bottom": -1}
COUNTS = r"one|two|three|four|five|six|[1-6]"
CHATTER = r"(?:(?:no|nope|ok|okay|yes|yeah|well|sorry|actually|oh|and|just|then|please|not that|i (?:mean|meant|want|wanted|said|think)|it is|its|it's|that's|make it|lets|let's|rather)\W+)*"
NTH_SAID = re.compile(rf"(?P<chat>{CHATTER})(?:(?P<verb>open|show(?: me)?|take|use|pick|choose|give me|get(?: me)?|try|start|go (?:with|for)) )?"
                      rf"(?:(?:number|option|choice|nr|file) (?P<count>{COUNTS})|(?P<alone>{COUNTS})|(?:the )?(?P<nth>{'|'.join(w for w in NTH if not re.fullmatch(COUNTS, w))}|other)(?: (?:one|file|option|choice|result|of (?:these|those|them)|(?:one )?(?:on|in) the list))?)(?: please| instead| then| thanks)*", re.I)
OPENS = re.compile(r"open|show|start|get|try|give", re.I)
STANDING = {"say it again", "type it", "no", "yes", "try again", "stop", "cancel", "ask claude", "about this window", "keep it", "leave it"}  # on many cards: no choice between things


def plain(words: str) -> str:
    return " ".join(re.sub(r"[^\w' ]", " ", words.casefold()).split())


def nth_said(words: str) -> tuple[int, str, bool] | None:
    """(which one, the verb before it, is it said against what he just did): 0 the first, -1 the last, None for "the other one". Nothing when more than that is said: "delete the second one" is an order, "what about the first one" a question."""
    text = plain(words)
    m = NTH_SAID.fullmatch(text)
    if not m or m["alone"] and m["chat"] and not m["verb"]:  # "no one", "just two"
        return None
    word = m["count"] or m["alone"] or m["nth"]
    return None if word == "other" else NTH[word], (m["verb"] or "").lower(), bool(re.match(r"no|nope|sorry|actually|i mean|i meant|not that", m["chat"], re.I)) or word == "other"


def other_order(got: tuple, card) -> bool:
    """He asks which one to convert, and you say "open the second one": that is something else."""
    return bool(got[1] and OPENS.match(got[1]) and not re.search(r"\b(?:open|start|show|go to|switch|play)\b", card.said if card else "", re.I))


def pick(got: tuple, many: int, had: int | None = None) -> int | None:
    n, _, _ = got
    if n is None:
        return 1 - had if many == 2 and had is not None else None
    return many - 1 if n == -1 and many else n if n < many else None


def by_name(words: str, names: list) -> int | None:
    """The one choice in whose name all of your words stand."""
    said = [w for w in re.findall(r"\w+", re.sub(r"^(?:no|ok|okay|yes|please|i mean|i meant|open|take|show me|show|use|the|a|with|in)\b\W*", "", plain(words))) if w not in meant.SMALL or w.isdigit()]
    if not said or len(said) > 6:
        return None
    hits = [i for i, name in enumerate(names) if name and all(w in parts or len(w) > 3 and any(p.startswith(w) for p in parts) for parts in [find.every(name) | set(re.findall(r"\w+", name.casefold()))] for w in said)]
    return hits[0] if len(hits) == 1 else None


@dataclass
class Shown:
    """The last card with something to choose from."""
    at: float
    card: object
    title: str
    asks: bool
    rows: list = field(default_factory=list)  # (its name, what pressing it does, the thing or None)
    turn: int = 0  # how many sentences you had said by then


class Offer(Part):
    """Part of Skills."""
    choices, newest, sentences = None, None, 0

    def offered(self, m) -> None:
        """A card with an answer came. Its choices stay sayable, and known, after it is gone."""
        self.newest = m
        rows = [(a[0], a[1], a[2] if len(a) > 2 else None) for a in m.own if len(a) > 2 and a[2] or m.mood == "ask" and plain(a[0]) not in STANDING]
        if len(rows) > 1:
            self.choices = Shown(self.talk.now, m, m.title, m.mood == "ask", rows, self.sentences)
        elif self.choices and self.choices.card is m:  # the same card says something else now
            self.choices = Shown(**{**self.choices.__dict__, "card": None, "turn": self.sentences})
        if m.said:
            self.skills.mind.turn(m.said, self.card_told(m))

    def card_told(self, m) -> str:
        """For Claude: what stood on that card. The names of what you could choose, never what a card with an answer says."""
        rows = self.choices.rows if self.choices and self.choices.card is m else []
        why = f": {m.text}" if m.mood == "fail" and m.text else ""
        return f"(On his card: \"{m.title[:90]}\"{why[:160]}" + (", to choose from: " + ", ".join(f"{n} \"{name[:60]}\"" for n, (name, *_) in enumerate(rows[:6], 1)) if rows else "") + ")"

    def on_card(self) -> list:
        """The choices on the card that he shows now, for Claude to press when you ask for that in other words. Never the yes or no to a question that needs your own answer."""
        m = self.newest
        if not m or not m.out or self.talk.cur is not m or m.bar or m.job or self.skills.reach.waits and self.skills.reach.waits.card is m:
            return []
        return [(a[0], a[1]) for a in m.own if plain(a[0]) not in STANDING][:8]

    def on_card_more(self) -> bool:
        """Is there something on his card that "it" can be, more than an answer or a thing that is done?"""
        return any(plain(name) not in ("undo", "ask more", "copy", "save", "show it") for name, _ in self.on_card())

    def do_choose(self, ask, said: str) -> None:
        """One of the choices on his own card, as if you had pressed it."""
        do = next((do for name, do in self.on_card() if plain(name) == plain(ask.what)), None)
        if not do:
            return self.talk.words("That isn't on my card any more", "Ask me for it again.", life=6, said=said, reply=True, mood="fail")
        do(self.newest)

    def things_shown(self) -> tuple:
        """(the title of that card, the things on it), of the last ten minutes."""
        s = self.choices
        return (s.title, [thing for *_, thing in s.rows if thing]) if s and self.talk.now - s.at < 600 else ("", [])

    def card_said(self, words: str, said: str, sure: bool) -> bool:
        """You say what stands on his card, in place of pressing it."""
        self.sentences += 1
        s, new = self.choices, self.newest
        there = new if new and new.out and self.talk.cur is new else None
        if there and sure and not there.bar:
            text = plain(words)
            if a := next((a for a in there.own if plain(a[0]) == text), None):
                return self.press_it(a[1], there, a[0], said)
        if not s or not sure:
            return False
        open_ = bool(s.card and s.card.out and s.card is new)
        if there and self.skills.reach.waits and self.skills.reach.waits.card is there:  # he waits for your yes: only a yes or the button's own words are that, never a part of them
            return False
        names, now = [name for name, *_ in s.rows], self.talk.this
        had = next((i for i, (*_, thing) in enumerate(s.rows) if thing and now and meant.same(thing, now)), None) if not open_ or not s.asks else None
        n = None
        if got := nth_said(words):
            if s.asks and other_order(got, s.card):
                return False
            if open_ or got[2] or had is not None:
                n = pick(got, len(s.rows), had)
        elif open_ and understood(words, list(self.talk.memory.names)).do in ("other", "open", "find"):
            n = by_name(words, names)
        if n is None:
            return False
        name, do, thing = s.rows[n]
        if open_:
            return self.press_it(do, s.card, name, said)
        if s.asks or not thing or self.talk.now - s.at > 300 or self.sentences - s.turn > 2:  # it is gone, and pressing it did more than open something: Claude looks at what was done
            return False
        return self.press_it(do, None, name, said)

    def press_it(self, do, card, name: str, said: str) -> bool:
        self.skills.log.note("said it", name)
        self.skills.mind.turn(said, f"(Kettle took \"{name[:60]}\" from his card)")
        self.talk.done()
        do(card or self.talk.words("", said=said, reply=True))
        return True
