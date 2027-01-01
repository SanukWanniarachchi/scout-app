"""Notes that he pins to a window, a file or a folder. notes.py keeps them; this shows them and takes them off."""

from __future__ import annotations

import time

import keep
import selection
from parts import Part


class Pins(Part):
    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.shown = {}  # when each note was last seen

    def do_note(self, ask, said: str) -> None:
        def go(things):
            thing = things[0] if things else None
            if thing and selection.is_odd(thing):  # never on the window in its place
                return self.talk.words(f"I can't pin a note to “{thing['name'][:40]}”", "Only to files, folders and windows.", said=said, reply=True, mood="fail", life=9)
            if thing and thing["kind"] == "file" and not thing.get("copy"):
                return self.write_note(ask.what, thing, thing["name"], said)
            self.skills.about_front(lambda it: self.write_note(ask.what, it, it["subject"], said), said, "a note on")
        self.skills.meant.meant(ask, said, go, raw=True)

    def write_note(self, text: str, on: dict, name: str, said: str = "") -> None:
        if not text:
            return self.talk.type("", lambda words: self.write_note(words, on, name), f"Note on {name[:28]}")
        one = self.skills.notes.add(text, on)
        if not one:
            self.talk.words("I couldn't keep the note", "The disk is full or closed to me.", [("Try again", lambda m: (m.put(), self.write_note(text, on, name)))], said=said, reply=True, mood="fail")
            return
        self.shown[one["id"]] = time.time()
        self.talk.words(f"Pinned to “{name[:60]}”", f"{one['text']}\n\nIt comes back when you open it again.", [self.skills.undo.undoable(f"the note on “{name[:40]}”", kind="noteon", data=one["id"])], said=said, reply=True, life=8, mood="love", seconds=1.4)

    def pinned(self, it: dict) -> None:
        """You came into a window: its notes come out, those of the last one go in."""
        now, mine = time.time(), self.skills.notes.on_window(it)
        for m in [m for m in self.talk.list if getattr(m, "note", None) and m.note not in mine]:
            m.put()
        for one in mine:
            here = any(getattr(m, "note", None) is one for m in self.talk.list)
            if not here and now - self.shown.get(one["id"], 0) > 1800:  # not each time you go back and forth
                self.skills.clocks.can_wait(lambda one=one: self.show_note(one)) or self.show_note(one, own=True)
            self.shown[one["id"]] = now

    def show_note(self, one: dict, own: bool = False, m=None) -> None:
        acts = [("Keep it", lambda m: m.put()), ("Done with it", lambda m: self.unpin(one, m))]
        title, text = ("Your note" if own else f"On “{self.skills.notes.place(one)[:60]}”"), f"{one['text']}\n{keep.begin(keep.ago(one['when']))}"
        if m:
            m.say(title, text, acts, mood="present")
        else:
            m = self.talk.words(title, text, acts, mood="present", seconds=1.6)
        m.note = one if own else None

    def unpin(self, one: dict, m) -> None:
        if one not in self.skills.notes.all:
            return m.put()
        at = self.skills.notes.remove(one)
        m.note = None
        m.say("Note taken off", one["text"], [self.skills.undo.undoable(f"taking a note off “{self.skills.notes.place(one)[:40]}”", kind="noteoff", data=[one, at])], life=6, mood="done", seconds=1.2)

    def do_notes(self, ask, said: str) -> None:
        all_ = self.skills.notes.all
        if not all_:
            self.talk.words("You have no notes", "Say “note: ask Sam about this” and I pin it to the window you are in.", said=said, reply=True, life=9, mood="present")
            return
        more = [("Older ones", lambda m: self.note_pages(m, 4))] if len(all_) > 4 else []
        self.talk.words("Your notes" if len(all_) > 1 else "Your note", "", [*map(self.note_chip, all_[:4]), *more], said=said, reply=True, mood="present")

    def note_chip(self, one: dict) -> tuple:
        return one["text"][:46], lambda m: self.show_note(one, m=m), {"kind": "text", "name": self.skills.notes.place(one), "text": one["text"]}

    def note_pages(self, m, at: int) -> None:
        part = self.skills.notes.all[at:at + 4]
        if not part:
            return m.put()
        more = [("Older ones", lambda m: self.note_pages(m, at + 4))] if len(self.skills.notes.all) > at + 4 else [("From the start", lambda m: self.note_pages(m, 0))]
        m.say("Your notes", "", [*map(self.note_chip, part), *more], reply=True)
