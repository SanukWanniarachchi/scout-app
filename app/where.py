"""Where you were: "where was I" and "take me back", from the windows he saw you work in."""

from __future__ import annotations

import os

import keep
import windows
from past import long
from parts import Part


class Where(Part):
    def spots(self) -> list[dict]:
        return self.skills.past.before(self.skills.window if self.skills.window and self.skills.window["hwnd"] == self.skills.in_front() else None)

    def do_where(self, ask, said: str) -> None:
        got = self.spots()
        if not got and self.skills.likes.get("past", True) is False:
            return self.skills.showing.not_kept(said)
        if not got:
            self.talk.words("I don't know yet", "I remember which windows you work in from the moment I am on. Ask me again in a while.", said=said, reply=True, mood="present", life=8)
            return
        first, rest = got[0], got[1:]
        self.talk.words(f"You were in “{first['subject'][:70]}”", f"{windows.called(first['exe'])}, for {long(first['seconds'])}. That was {keep.ago(first['last'])}." + ("\nBefore that:" if rest else ""),
                        [("Take me there", lambda m: self.back_to(first, m)), *((one["subject"][:46], lambda m, one=one: self.back_to(one, m), self.sheet(one)) for one in rest)], said=said, reply=True, mood="found", seconds=1.6)

    def do_back(self, ask, said: str) -> None:
        got = self.spots()
        if not got:
            return self.do_where(ask, said)
        self.back_to(got[0], self.talk.words(f"Back to “{got[0]['subject'][:70]}”", said=said, reply=True))

    @staticmethod
    def sheet(one: dict) -> dict:
        """What stands for it in a small picture."""
        return {"kind": "link", "name": one["subject"], "url": one["url"]} if one.get("url") else {"kind": "file", "name": os.path.basename(one.get("file", "")) or one["subject"], "path": one.get("file", "")}

    def back_to(self, one: dict, m) -> None:
        name = one["subject"][:70]
        if windows.bring(one.get("hwnd", 0), one["subject"]):
            if not windows.is_front(one["hwnd"]):
                return m.say(f"“{name}” is open, but it stays behind", "Windows doesn't let me put it in front now. Click it in the taskbar.", life=6, reply=True, pic=self.sheet(one), mood="fail")
            return m.say(f"Back to “{name}”", life=3, reply=True, pic=self.sheet(one), mood="point", seconds=1.5)
        if one.get("url"):
            return self.talk.open(self.sheet(one), m)
        if os.path.isabs(one.get("file", "")):
            return self.talk.open(keep.Store.of_file(one["file"]), m)
        if one.get("file"):  # only its name is known: look where it is now
            m.put()
            return self.talk.think(f"open {one['file']}")
        if os.path.isfile(one["exe"]):
            m.say(f"“{name}” is closed", f"I can start {windows.called(one['exe'])} again, but not bring back what was in it.", [(f"Start {windows.called(one['exe'])}", lambda m: (m.put(), self.him.bag.launch({"kind": "file", "name": windows.called(one["exe"]), "path": one["exe"]}))), ("Leave it", lambda m: m.put())], reply=True, mood="ask")
        else:
            m.say(f"“{name}” is closed", "And I can't find its program any more.", life=6, reply=True, mood="fail")

    def do_unpast(self, ask, said: str) -> None:
        if not self.skills.past.all and not self.skills.subjects.all:
            self.talk.words("There is nothing to forget", said=said, reply=True, life=4)
            return
        was, talks, open_ = self.skills.past.forget(), self.skills.recall.forget_talks(), self.skills.open_.forget()

        def undo(m):
            self.skills.past.all = self.skills.past.all + was
            self.skills.past.save()
            self.skills.open_.now, self.skills.open_.gone = open_
            self.skills.open_.save()
            self.skills.subjects.put_back(talks)
            m.say("Undone", life=2.5)
        self.talk.words("I forgot what you did", "The list of windows you worked in is empty now, and so is what we talked about.", [self.skills.undo.undoable("forgetting what you did", undo)], said=said, reply=True, life=8, mood="present")
