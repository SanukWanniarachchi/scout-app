"""One thing held against what another asks for: an essay against its brief, a CV against a job advertisement, an offer against the request.

Which two is worked out by two_of() in meant.py. Claude reads both, once, and gives the points; each rests on a sentence on both sides, and a
sentence only counts when it really stands there. What can be counted, he counted himself."""

from __future__ import annotations

import os
import re
from dataclasses import replace

import ask as claude_asks
import claude
import files
import handin
import page
import shapes
import windows
from follow import Want
from jobs import Final, Trouble
from meant import WHOLE
from page import stands
from parts import Part

MOST = 90_000  # letters of each of the two
POINTS = ('{"asks":"ONE or TWO: the text that says what is wanted","title":"what it comes to, max 8 words","points":[{"want":"one thing that is asked, max 12 words","state":"met|missing|unclear","asked":"the words that ask it, copied EXACTLY, 3 to 25 words","shown":"the words of the other text that show it, copied EXACTLY, 3 to 25 words, or empty","say":"why, max 22 words"}]}\n'
          "Two texts are held against each other. One asks for something: a brief, a job advertisement, a request, a rubric. The other has to fit it: the work, a CV, an offer. Go through everything the first one asks, in its order, and say of each whether the other has it. "
          "At most 14 points, each one thing that can be checked. Take small ones together, and leave out what nobody can see in a text. "
          "met: it is clearly there. missing: it is not there, or it is against what is asked. unclear: it is partly there, or the text doesn't say. Judge only what stands there, never what is likely. COUNTED was measured by Kettle: go by it for length and kind of file, and don't count yourself. "
          "asked is copied out of the text that asks, shown out of the other one, each out of ONE unbroken sentence or line. When it is missing leave shown empty.")
STATE = {"met": "met", "missing": "missing", "unclear": "unsure"}


def counted(it: dict | None) -> str:
    """What he can count of a file himself."""
    if not it or it["kind"] != "file" or os.path.splitext(it["path"])[1].casefold() not in handin.WRITTEN:
        return ""
    try:
        one = handin.look(it["path"])
    except Trouble:
        return ""
    parts = [f"{one.words} words" if one.words >= 0 else "", *(f"of which {n} in {name}" for name, n in one.apart.items()), f"{one.pages} {one.unit}" if one.unit else "", f"{handin.KIND.get(one.kind, one.kind)} file of {files.size(one.size)}", f"called {it['name']}"]
    return ", ".join(filter(None, parts))


def points(got: dict, one, two) -> tuple:
    """(the text that asks, the other, the title, the points): only what rests on words that are really there. One without a place in the text that asks is left out."""
    all_ = [p for p in got.get("points") if isinstance(p, dict)] if isinstance(got.get("points"), list) else []
    there = [sum(bool(stands(text.whole, " ".join(str(p.get("asked") or "").split()))) for p in all_ if p.get("asked")) for text in (one, two)]
    second = there[1] > there[0] if there[0] != there[1] else str(got.get("asks") or "").strip().upper() == "TWO"  # where the sentences stand says it better than Claude's word for it
    asks, work = (two, one) if second else (one, two)
    out = []
    for p in all_:
        if p.get("state") not in STATE or not (want := claude_asks.words(p.get("want"), 120)):
            continue
        asked, shown = (" ".join(str(p.get(k) or "").split()) for k in ("asked", "shown"))
        say, state = claude_asks.words(p.get("say"), 220), STATE[p["state"]]
        if not (asked and stands(asks.whole, asked)):
            if not asks.pictures:
                continue
            asked = ""
        if shown and not stands(work.whole, shown):
            shown = ""
        if state == "met" and not shown and not work.pictures:
            counts = any(w in say.casefold() + want.casefold() for w in ("word", "page", "slide", "file", "pdf", "mb"))  # that is measured, there is no sentence for it
            if not counts:
                state, say = "unsure", f"{say} I can't find the place that shows it.".strip()
        out.append((state, want, say, asked, "" if state == "missing" and not shown else shown))
    return asks, work, claude_asks.words(got.get("title"), 80), out[:14]


class Against(Part):
    """Part of Skills."""

    def do_against(self, ask, said: str) -> None:
        if ask.look and not ask.on and len(ask.things or []) < 2:  # Claude gave the name of one or both instead of its id
            if not ask.things:
                ask = replace(ask, on=ask.look)
            elif not ask.who:
                ask = replace(ask, who=ask.look)
        self.skills.meant.two_of(ask, said, lambda a, b: self.hold(a, b, said))

    def hold_against(self, it: dict, said: str) -> None:
        """This one, against the brief: he looks for it, or asks."""
        from words import Ask
        self.skills.meant.two_of(Ask("against", "", who="the brief", things=[it]), said, lambda a, b: self.hold(a, b, said))

    def hold(self, a: dict | None, b: dict | None, said: str) -> None:
        """None is the window in front."""
        from looks import Seen
        hwnd, subject = self.skills.meant.meant_front(), self.skills.recall.dealt()

        def read(it, job):
            if it:
                return self.skills.handy.read_things([it], job, MOST)
            one = self.skills.looks.with_picture(page.read(hwnd, job, whole=True, picture=True))
            if one.chosen and not re.search(rf"\b(?:this|that|the|whole|entire) (?:web ?)?{WHOLE.pattern}", said, re.I):  # what you selected is what you mean
                one.whole = one.text
            return one

        def work(job):
            both: list[Seen] = []
            for it in (a, b):
                job.tell(it["name"][:60] if it else "The window in front")
                one = read(it, job)
                if len(one.whole.strip()) < 20 and not one.pictures:
                    raise Trouble(f"There are too few words in {one.title[:50]}")
                both.append(one)
            job.tell("Going through it point by point")
            told = "\n\n".join(f"=== TEXT {n}: {one.title} ===\n{f'COUNTED: {c}' if (c := counted(it)) else ''}\n{one.whole[:MOST] if len(one.whole.strip()) > 19 else '(it is in the pictures)'}" for n, one, it in (("ONE", both[0], a), ("TWO", both[1], b)))
            got = claude.shaped(claude_asks.RULES + POINTS, told, "One thing against another", job, [*both[0].pictures[:4], *both[1].pictures[:4]], seconds=200)
            asks, mine, title, out = points(got, *both)
            if not out:
                raise Final("I couldn't hold them against each other", f"I found nothing in “{asks.title[:50]}” that asks for something I can check.")
            return asks, mine, title, out

        self.jobs.go("Holding them against each other", work, lambda m, got: self.tell_against(m, *got, said, subject, (a, b)), said, pic=a or b)

    def tell_against(self, m, asks, work, title: str, rows: list, said: str, subject, things: tuple) -> None:
        met = sum(r[0] == "met" for r in rows)
        note = [f"Asked in “{asks.title[:60]}”, looked for in “{work.title[:60]}”.", "One of them is very long: I read the first part." if max(len(asks.whole), len(work.whole)) > MOST else "", "One of them is a picture, so I can't show the place in it." if asks.pictures and not asks.whole.strip() or work.pictures and not work.whole.strip() else ""]
        shape = shapes.Against(title or f"{met} of {len(rows)} are there", rows, (short_of(asks.title), short_of(work.title)), " ".join(filter(None, note)))
        shape.pick = lambda key: self.show_side(m, asks, work, rows, key)
        one = self.skills.recall.had(subject, said or "Check this against that", f"{shape.title}. {shape.words()}", work)
        acts = [("Ask more", lambda m: self.talk.type("", self.skills.recall.more(one, lambda asked: self.skills.looks.ask_here(asked, asked, things=list(things))), "Ask about it")), ("Copy", lambda m: self.skills.handy.copy(shape.in_words(), m)), ("Save", lambda m: self.skills.handy.save(f"{work.title[:40]} against {asks.title[:40]}", shape.in_words(), m, work.place or work.title))]
        m.say(shape.title, "", acts, said=said, reply=True, mood="read", seconds=1.6, shape=shape)

    def show_side(self, m, asks, work, rows: list, key) -> None:
        """A click on one of the two sentences shows it where it stands. Unfolding a row marks it only in what is in front of you already."""
        if isinstance(key, tuple):
            i, side = key
            seen, quote = (asks, rows[i][3]) if side == "asked" else (work, rows[i][4])
            return self.show_words(m, seen, quote)
        if key is not None:
            for seen, quote in ((work, rows[key][4]), (asks, rows[key][3])):
                if quote and (seen.hwnd and seen.hwnd == self.skills.in_front() or seen.file and self.skills.handin.is_shown(seen.file)):
                    return self.show_words(m, seen, quote)
        if self.skills.spot.pointing and self.skills.spot.pointing.m is m:
            self.skills.spot.stop_pointing()

    def show_words(self, m, seen, quote: str) -> None:
        """Those words of a page or a file, also when it isn't in front of you."""
        want, front = {0: Want("words", quote)}, self.skills.in_front()
        if seen.hwnd and seen.hwnd != front:
            if windows.bring(seen.hwnd, seen.title):
                self.skills.spot.when_open(lambda hwnd: hwnd == seen.hwnd, lambda hwnd: self.skills.spot.point_at(m, hwnd, want, go=0), m)
        elif seen.hwnd or seen.file and self.skills.handin.is_shown(seen.file):
            self.skills.spot.point_at(m, front, want, go=0)
        elif seen.file and self.skills.spot.opens(seen.file):
            self.skills.spot.open_and_mark(seen.file, m, want)
        self.talk.act("point", 1)


def short_of(title: str, most: int = 34) -> str:
    """The name of a file or page as it fits over a line."""
    name = os.path.splitext(title)[0] if os.path.splitext(title)[1][1:].isalnum() and len(os.path.splitext(title)[1]) < 6 else title
    return name if len(name) <= most else name[:most - 1].rstrip() + "…"
