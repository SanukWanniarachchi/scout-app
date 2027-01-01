"""An answer shown as what it is: a table, a chart, a day, a checklist, or just words. The shapes themselves are in shapes.py."""

from __future__ import annotations

import time

import ask as claude_asks
import shapes
from follow import Want
from page import flat
from past import long
from parts import Part

MOST = 7  # so many programs have a bar of their own in "where did my day go"


class Showing(Part):
    """Part of Skills."""

    def show_answer(self, m, got: dict, acts: list, said: str, note: str = "", seen=None, pic=None, mood: str = "talk", text: str | None = None) -> bool:
        """On a card of its own shape when Claude gave one that is right, else in words. note: a line that belongs under it, whatever it is. text: what stands under its head, when that is known already.
        True: the rows of the card point at the page themselves."""
        head, rest = claude_asks.headed(got) if text is None else (got["head"], text)
        fresh = self.skills.connected.line(seen.file) if seen else ""
        note = "\n".join(filter(None, (note, fresh)))
        shape, quotes = shapes.made(got.get("card"), got.get("head") or head)
        if isinstance(shape, tuple):  # one figure
            big, sub = shape
            m.say(big, "\n".join(filter(None, (sub, note))), self.skills.recall.with_subject(acts), said=said, reply=True, mood=mood, seconds=2, big=True)
            return False
        if shape is None:
            m.say(head, "\n".join(filter(None, (rest, "" if text is not None else note))), self.skills.recall.with_subject(acts), said=said, reply=True, mood=mood, seconds=2, pic=pic)
            return False
        letters = flat(seen.whole)[0] if seen and seen.hwnd else ""
        want = {i: Want("words", q) for i, q in enumerate(quotes) if len(flat(q)[0]) > 5 and flat(q)[0] in letters}
        if isinstance(shape, shapes.Rail) and want:
            shape.clicks = set(want)
            note = "\n".join(filter(None, (note, "Click one to see it on the page.")))
        self.under(shape, note)
        if quotes:
            shape.pick = lambda i: self.show_place(m, seen, want.get(i) if i is not None else None)
        shape.act = lambda what, more: self.in_card(what, more)
        if quotes:
            acts = [a for a in acts if a[0] not in ("Show me where", "Mark it in the file")]
        m.say(shape.title, "", self.skills.recall.with_subject(acts), said=said, reply=True, mood="present", seconds=1.2, shape=shape)
        return bool(quotes)

    @staticmethod
    def under(shape, note: str) -> None:
        """A line under it, also under the same thing as a table."""
        for one in filter(None, (shape, shape.other)):
            one.note = "\n".join(filter(None, (one.note, note)))

    @staticmethod
    def full_words(m, words: str) -> str:
        """What goes with Copy and Save: the answer, and what is on the card. A table goes into a spreadsheet as it is."""
        return "\n\n".join(filter(None, (words, m.shape and m.shape.in_words())))

    def show_place(self, m, seen, want) -> None:
        """You clicked a row: its sentence stands out on the page, and no other."""
        if want and seen and seen.hwnd:
            self.skills.spot.point_at(m, seen.hwnd, {0: want}, go=0)
            self.talk.act("point", 1)
        elif self.skills.spot.pointing and self.skills.spot.pointing.m is m:
            self.skills.spot.stop_pointing()

    def in_card(self, what: str, more) -> None:
        from PyQt6.QtGui import QGuiApplication
        if what == "copy":
            QGuiApplication.clipboard().setText(more)
            self.talk.act("done", 1)
        elif more:  # the last step
            self.talk.act("done", 1.4)

    # --- where did my day go ---------------------------------------------------------------------------------------
    def not_kept(self, said: str) -> None:
        self.talk.words("I don't keep that", "You switched it off in my settings, under Memory.", [("Open settings", lambda m: (m.put(), self.talk.panel.open(1)))], said=said, reply=True, mood="present", life=11)

    def do_day(self, ask, said: str) -> None:
        """From the windows you were in, which he notes on this PC. Nobody is asked."""
        yesterday = "yesterday" in f"{ask.what} {said}".casefold()
        got = [(name, seconds, parts) for name, seconds, parts in self.skills.past.on(time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400 * yesterday))) if seconds >= 60]
        if not got and self.skills.likes.get("past", True) is False:
            return self.not_kept(said)
        if not got:
            return self.talk.words("I saw nothing yesterday" if yesterday else "I don't know yet", "I note which windows you work in while I am on, on this PC only. Ask me again in a while.", said=said, reply=True, mood="present", life=9)
        total, day = sum(s for _, s, _ in got), "yesterday" if yesterday else "today"
        first, much, _ = got[0]
        share = much / total
        title = f"All of it went to {first}" if len(got) == 1 else f"Most of it went to {first}" if share > .57 else f"About half went to {first}" if share > .43 else f"Mostly {first}, then {got[1][0]}"
        one = self.skills.recall.had(None, said or f"Where did my day go {day}?", f"{title}. " + ", ".join(f"{n} {long(s)}" for n, s, _ in got[:MOST]))
        acts = [("Ask more", lambda m: self.talk.type("", self.skills.recall.more(one, lambda more: self.skills.looks.ask_alone(more, more)), "Ask more")), ("Copy", lambda m: self.skills.handy.copy(self.full_words(m, ""), m))]
        if len(got) == 1:
            return self.talk.words(title, f"{long(total)} in all.", acts[:1], said=said, reply=True, mood="present")
        minutes = lambda parts: [(a, b / 60) for a, b in parts if b >= 30][:6]
        rows = [(n, s / 60, minutes(parts)) for n, s, parts in got[:MOST]]
        if len(got) > MOST:
            rows.append(("Everything else", sum(s for _, s, _ in got[MOST:]) / 60, [(n, s / 60) for n, s, _ in got[MOST:MOST + 6]]))
        shape = shapes.both(shapes.Bars(title, rows, "min", f"{'Yesterday' if yesterday else 'Until now'}, {shapes.amount(total / 60, 'min')} in all. Click a line to see what it was."), "Program")
        shape.other.head[1], shape.other.note = "Time", f"{'Yesterday' if yesterday else 'Until now'}, {shapes.amount(total / 60, 'min')} in all."
        self.talk.words(title, "", acts, said=said, reply=True, mood="present", seconds=1.2, shape=shape)
