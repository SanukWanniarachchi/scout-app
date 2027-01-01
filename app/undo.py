"""Taking back what he did. One list of what he changed, and how each of them goes back; every feature that changes something writes here.

What can be told in plain data (files that moved, a note, a name) also goes back after he was closed: that part is in local/undo.json,
for a week. What only lives in a window that is open now (a text in its place, where the windows stood) is gone when he is closed, and he says so.
All that one sentence of yours did is taken back together. What can't be taken back, he says, and never pretends."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import blocking
import desk
import keep
import moves
import store
from words import Ask
from parts import Part

DAYS, MOST, OLD = 7, 80, 1800  # how long he can take it back, how many he keeps, and after how long he asks first

# what he did in the world outside him that has no way back of its own: what it was, and what you can do about it
DEEDS = {
    "open": ("opened “{}”", ""), "openall": ("opened {}", ""), "search": ("opened a search for “{}”", ""), "video": ("started a video", "Say “pause”, or close its tab."),
    "close": ("closed “{}”", "Its windows are gone, and I can't bring back what was in them."), "closewindow": ("closed a window", "I can't bring back what was in it."),
    "click": ("pressed “{}”", "What a program did with that is its own business. Ctrl+Z in that program may still help."), "choosefile": ("gave a file to that window", "Take it out there, in the program itself."),
    "tick": ("ticked “{}”", "Click it again there."), "pick": ("chose “{}”", "Choose the other one there."), "type": ("typed something", "Ctrl+Z in that program may still help."), "rewrite": ("changed the words you selected", "Ctrl+Z in that program may still help."),
    "mail": ("wrote a mail", "It is a draft and I never send it: close it, or throw it away in Gmail."), "media": ("used your music", "Say “play” or “pause”."), "timer": ("set a timer", "Say “stop the timer”."),
    "focus": ("began focus time", "Say “stop focus”."), "study": ("began study mode", "Say “stop study mode”."), "switch": ("went to another window", ""), "bag": ("opened my bag", ""),
}
SAME = {"rename": "name", "renamed": "name", "renaming": "name", "moved": "move", "moving": "move", "moves": "move", "sorted": "sort", "sorting": "sort", "sound": "volume", "words": "text", "rewriting": "text", "rewrite": "text", "wording": "text", "typing": "text", "deleted": "bin",
        "delete": "bin", "deleting": "bin", "duplicates": "bin", "copies": "bin", "arranging": "windows", "window": "windows", "layouts": "layout", "folders": "folder", "files": "file", "names": "name", "notes": "note", "tabs": "tab", "closing": "tab",
        "clear": "clear", "cleared": "clear", "clearing": "clear", "screen": "desktop", "minimized": "minimize", "minimizing": "minimize", "minimise": "minimize", "minimised": "minimize", "minimising": "minimize", "maximized": "maximize", "maximizing": "maximize", "maximise": "maximize", "maximised": "maximize", "maximising": "maximize"}
SMALL = frozenset("the a an of to in on for my your you i it that this those these them what did do done just last thing things all everything please back again from with and".split())


def words_of(text: str) -> set[str]:
    return {SAME.get(w, w) for w in re.findall(r"[\w']+", text.casefold()) if w not in SMALL}


class Undos:
    """The list, the newest first. go: how it goes back while he is on; kind and data: how it does later."""

    def __init__(self, folder: Path) -> None:
        self.file, self.all, self.ways, self.last, self.busy = folder / "undo.json", [], {}, 0, set()  # busy: he is still doing those
        self.all = store.read(self.file, [], lambda got: [one for one in got if isinstance(one, dict) and {"id", "when", "what", "kind", "of"} <= one.keys() and time.time() - one["when"] < DAYS * 86400])
        self.last = max((one["id"] for one in self.all), default=0)

    def add(self, what: str, kind: str = "", data=None, go=None, of: str = "") -> dict:
        """what: how he calls it: "the new name of budget.txt". of: the sentence it belongs to."""
        self.last = max(self.last + 1, time.time_ns() // 1000)
        one = {"id": self.last, "when": time.time(), "what": what[:160], "kind": kind, "of": of or str(self.last), "data": data}
        if go:
            self.ways[one["id"]] = go
        self.all = [one, *self.all][:MOST]
        self.ways = {k: v for k, v in self.ways.items() if any(o["id"] == k for o in self.all)}
        self.save()
        return one

    def drop(self, one: dict) -> None:
        """It was taken back, or can't be any more."""
        self.all = [o for o in self.all if o["id"] != one["id"]]
        self.ways.pop(one["id"], None)
        self.save()

    def there(self, one: dict) -> bool:
        return any(o["id"] == one["id"] for o in self.all)

    def possible(self, one: dict) -> bool:
        return bool(one["kind"]) or one["id"] in self.ways

    def groups(self) -> list[list[dict]]:
        """What each sentence did, the newest first."""
        out: list[list[dict]] = []
        for one in self.all:
            mine = next((g for g in out if g[0]["of"] == one["of"]), None)
            mine.append(one) if mine else out.append([one])
        return out

    def forget(self) -> None:
        self.all, self.ways = [], {}
        self.save()

    def save(self) -> None:
        store.soon(self.file, [o for o in self.all if time.time() - o["when"] < DAYS * 86400], neat=True)





class Undoing(Part):
    """Part of Skills."""

    deed_before = None
    deed = None  # the last thing he did that has no entry of its own: (when, the action, its words, its step)

    def of_now(self) -> str:
        """The sentence that he is busy with. Something you press later is one of its own."""
        if not self.skills.steps.now_step:
            return ""
        req = self.skills.steps.now_step[0]
        if not getattr(req, "mark", ""):
            req.mark = f"s{time.time_ns()}"
        return req.mark

    def undoable(self, what: str, go=None, kind: str = "", data=None, name: str = "Undo") -> tuple:
        """Writes down that he did it, and gives the choice that takes it back. go(m) does it now; else the undo_… of its kind."""
        one = self.skills.undos.add(what, kind, data, go, self.of_now())
        self.deed = None
        return name, lambda m: self.take_back(one, m)

    def note_deed(self, ask) -> None:
        if ask.do in DEEDS or ask.do == "translate":
            self.deed_before = self.deed
            self.deed = time.time(), ask, self.skills.steps.now_step[1] if self.skills.steps.now_step else None

    def nothing_done(self) -> None:
        """It turned out that there was nothing to do: what he did before is still the last thing."""
        self.deed = self.deed_before

    def take_back(self, one: dict, m, said: str = "") -> None:
        """One of them, on this card."""
        if not self.skills.undos.there(one):
            return m.say("I took that back already", life=3)
        if one["id"] in self.skills.undos.busy:
            return m.say("I'm still busy with that", "Press Stop on its card first.", life=6)
        go = self.skills.undos.ways.get(one["id"])
        if one["kind"] in ("files", "bin", "made"):  # these can go wrong halfway, so they keep what is left
            return self.files_back([one], m, said)
        self.skills.undos.drop(one)
        if go:
            return go(m)
        way = getattr(self.skills.can.get(f"undo_{one['kind']}"), f"undo_{one['kind']}", None)
        if not way:
            return m.say("I can't take that back any more", "That was before I was closed.", life=7, reply=True, mood="fail")
        way(one["data"], m)

    # --- "undo that" -------------------------------------------------------------------------------------------------------------
    def do_undo(self, ask, said: str) -> None:
        want, all_ = ask.what.casefold().strip(" .?!"), self.skills.undos.groups()
        if self.deed and self.deed[1].do == "translate":
            if not want and self.skills.inplace.over_page:
                return self.skills.inplace.end_over()
            self.deed = None
        if want in ("list", "what", "show"):
            return self.undo_list(said)
        many = re.search(r"\b(?:last )?(two|three|four|five|\d{1,2})\b(?: things| times| steps)?$", want)
        n = {"two": 2, "three": 3, "four": 4, "five": 5}.get(many[1]) or int(many[1]) if many else 1
        left = words_of(want) - ({many[1]} if many else set()) - {"times", "steps"}
        if left:
            scored = [(len(left & set().union(*(words_of(f"{o['what']} {o['kind']}") for o in g))), g) for g in all_]
            best = max((s for s, _ in scored), default=0)
            hits = [g for s, g in scored if s == best and s]
            if not hits:
                def miss():
                    recent = next((g for g in all_ if any(self.skills.undos.possible(o) for o in g) and time.time() - g[0]["when"] < 180), None)
                    if recent:
                        return self.talk.words("I see nothing like that that I did", f"The last thing I did was {self.called_undo(recent)}. Take that back?", self.offer_back([recent]), said=said, reply=True, mood="ask", life=14)
                    return self.undo_list(said, "I see nothing like that that I did")
                return self.skills.mind.astray(said, f"Kettle found no undoable action matching “{want[:60]}”.", miss)
            all_ = hits
        elif self.deed and (not all_ or self.deed[0] > all_[0][0]["when"]) and not (self.deed[2] and not self.deed[2].ok):
            return self.no_way_back(all_, said)
        if not all_:
            return self.talk.words("There is nothing I can take back", "For what you did yourself in a program, Ctrl+Z works there.", said=said, reply=True, mood="present", life=8)
        some = all_[:n]
        if not want and (now := next((j for j in sorted(self.jobs.all, key=lambda j: -j.number) if j.going and j.message and j.message.out and j.began > some[0][0]["when"] and some[0][0]["id"] not in self.skills.undos.busy), None)):
            return self.still_busy(now, all_, said)  # you may well mean what he is doing now
        lost = [g for g in some if not any(self.skills.undos.possible(o) for o in g)]
        if len(lost) == len(some):
            [self.skills.undos.drop(o) for o in lost[0]]
            rest = self.skills.undos.groups()
            return self.talk.words(f"I can't take back {self.called_undo(lost[0])}", "That was before I was closed, and it only worked while I was on.", self.offer_back(rest), said=said, reply=True, mood="fail", life=12)
        some = [[o for o in g if self.skills.undos.possible(o)] for g in some if g not in lost]
        if time.time() - some[0][0]["when"] > OLD or len(some) > 1:  # it may not be what you have in mind any more
            text = "\n".join(f"• {keep.begin(self.called_undo(g))}, {keep.ago(g[0]['when'])}" for g in some)
            return self.skills.reach.ask_first("Take this back?" if len(some) == 1 else f"Take these {len(some)} back?", text, "Take it back" if len(some) == 1 else "Take them back", lambda: self.back_all(some, said), said)
        self.back_all(some, said)

    def still_busy(self, job, groups: list, said: str) -> None:
        def stop(m):
            m.put()
            self.jobs.stop(job)
        self.talk.words("I'm still busy", f"Do you mean what I do now, “{job.message.title}”, or what I did before it?", [("Stop that", stop), *self.offer_back(groups)], said=said, reply=True, mood="ask", life=16)

    def back_all(self, groups: list, said: str) -> None:
        """The newest first. Files that moved in one sentence go back as one."""
        all_ = [o for g in groups for o in g if self.skills.undos.there(o)]
        while all_:
            files = [all_.pop(0)]
            if files[0]["kind"] in ("files", "bin", "made"):
                while all_ and all_[0]["kind"] in ("files", "bin", "made"):
                    files.append(all_.pop(0))
                self.files_back(files, None, said)
            else:
                self.take_back(files[0], self.talk.words("", said=said, reply=True), said)

    def called_undo(self, group: list) -> str:
        """In the order in which he did them."""
        names = list(dict.fromkeys(o["what"] for o in reversed(group)))
        return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")

    def offer_back(self, groups: list) -> list:
        can = next((g for g in groups if any(self.skills.undos.possible(o) for o in g)), None)
        if not can:
            return []
        what = self.called_undo(can)
        if len(what) > 22:  # "the new name", not all of its letters
            what = re.split(r" (?:of|on|for) |, | and ", what)[0]
        return [(f"Take back {what[:40]}", lambda m: (m.put(), self.back_all([can], "")))]

    def no_way_back(self, groups: list, said: str) -> None:
        """The last thing he did was something in another program."""
        _, ask, one = self.deed
        did, why = DEEDS[ask.do]
        name = ", ".join(i["name"] for i in ask.things or [] if isinstance(i, dict)) or ask.what.replace("|", ", ")
        did = did.format(name[:60]) if name or "{}" not in did else re.sub(r" [“{].*", " something", did)
        acts, hwnd = [], one.window if one else 0
        if ask.do in ("open", "openall", "search") and hwnd and desk.is_window(hwnd):
            acts, why = [("Close it again", lambda m: self.jobs.go("", lambda job: desk.close(hwnd), lambda _, ok: m.say("I asked it to close" if ok else "Windows doesn't let me close it", life=4), quiet=True))], "I can ask it to close."
        elif ask.do == "close":
            acts = [("Open it again", lambda m: (m.put(), self.talk.carry(Ask("open", ask.what, True), f"open {ask.what}", "")))]
        elif not why:
            why = "Close it yourself, or tell me to."
        before = self.offer_back(groups)
        self.talk.words("That one I can't take back", f"The last thing I did: I {did}. {why}", [*acts, *before], said=said, reply=True, mood="present", life=16)

    def undo_list(self, said: str = "", title: str = "") -> None:
        groups = [g for g in self.skills.undos.groups() if any(self.skills.undos.possible(o) for o in g)]
        if not groups:
            return self.talk.words(title or "There is nothing I can take back", "I did nothing lately that can go back." if not title else "", said=said, reply=True, mood="present", life=7)
        acts = [(keep.begin(self.called_undo(g))[:46], lambda m, g=g: (m.put(), self.back_all([g], ""))) for g in groups[:4]]
        self.talk.words(title or "What I can take back", "The last is on top. Click the one you want back as it was.", acts, said=said, reply=True, mood="present")

    # --- files -----------------------------------------------------------------------------------------------------------------------
    def files_back(self, all_: list, m, said: str = "") -> None:
        """data of files: {"moves": [[was, is, its number]], "folders": [those he made]}; of bin: {"went": [[was, where it lies in the bin]]}; of made: {"made": [[path, how it looked]]}."""
        if any(one["id"] in self.skills.undos.busy for one in all_):
            return self.skills.reach.show(m, "I'm still busy with that", "Press Stop on its card first, then say it again.", [], said, reply=True, mood="present", life=8)

        def work(job):
            done, stuck = [], []
            for n, one in enumerate(all_):
                data, left = one["data"], []
                for was, now, number in reversed(data.get("moves", [])):
                    job.tell(os.path.basename(was))
                    try:
                        if not job.going:
                            raise moves.Stuck(moves.STOPPED, was)
                        at = self.where_now(now, number)
                        moves.new_folder(os.path.dirname(was))
                        moves.carry(at, was, lambda: job.going)
                        done.append((at, was))
                    except moves.Stuck as e:
                        left.append([was, now, number])
                        stuck.append((e, blocking.who(e.path) if e.why == moves.OPEN else None))
                back = []
                for was, lies in data.get("went", []):
                    try:
                        moves.out_of_bin(lies, was)
                        done.append(("", was))
                    except moves.Stuck as e:
                        back.append([was, lies]) if e.why != "emptied" else None
                        stuck.append((e, None))
                mine = []
                for path, look in data.get("made", []):
                    try:
                        if moves.mark(path) != look:
                            stuck.append((moves.Stuck("changed", path), None))
                            continue
                        moves.recycle(path)
                        done.append((path, ""))
                    except OSError:
                        stuck.append((moves.Stuck(moves.GONE, path), None))
                    except moves.Stuck as e:
                        mine.append([path, look])
                        stuck.append((e, None))
                stay = moves.drop_folders(data.get("folders", []))
                one["data"] = {"moves": left[::-1], "went": back, "made": mine, "folders": stay if left else []}
            return done, stuck

        def over(m_, got):
            done, stuck = got
            for one in all_:
                self.skills.undos.save() if any(one["data"][k] for k in ("moves", "went", "made")) else self.skills.undos.drop(one)
            if pairs := [(at, was) for at, was in done if at and was]:
                self.skills.handy.moved_all(pairs)
            why = "\n".join(dict.fromkeys(f"• {self.why_stuck(e, who)}." for e, who in stuck))
            card = m_ or m or self.talk.words("", said=said, reply=True)
            again = [("Try again", lambda m: self.files_back([o for o in all_ if self.skills.undos.there(o)], m, said))] if any(self.skills.undos.there(o) for o in all_) else []
            if not done and not stuck:  # only folders
                return card.say("Undone", life=3, said=said)
            if not done:
                return card.say("I can't put it back" if len(stuck) == 1 else "I can't put them back", why, again, said=said, reply=True, mood="fail", life=16)
            backs, gone = [was for _, was in done if was], [at for at, was in done if not was]
            places = list(dict.fromkeys(moves.place(os.path.dirname(b)) for b in backs))
            first = os.path.basename(backs[0] if backs else gone[0])
            title = (f"“{first[:50]}” is back as it was" if len(backs) == 1 else f"{len(backs)} files are back as they were") if backs else f"“{first[:46]}” is in the Recycle Bin" if len(gone) == 1 else f"{len(gone)} files are in the Recycle Bin"
            text = f"In {places[0]}." if len(places) == 1 else f"In {', '.join(places[:3])}." if 1 < len(places) < 4 else ""
            if backs:
                self.talk.this = keep.Store.of_file(backs[0])
            card.say(title, text + (f"\nNot these:\n{why}" if stuck else ""), again, said=said, reply=True, mood="ask" if stuck else "done", life=0 if stuck else 5, seconds=1.4)
        many = sum(len(o["data"].get(k, [])) for o in all_ for k in ("moves", "went", "made"))
        if many > 12:
            return self.jobs.go("Putting them back", work, over, said, m)
        self.jobs.go("", work, over, said, quiet=True)

    @staticmethod
    def where_now(now: str, number: int) -> str:
        """You may have moved or renamed it since: then Windows still knows it by its number."""
        if os.path.lexists(moves.deep(now)):
            return now
        new = keep.by_number(now, number)
        if not new or "\\$recycle.bin\\" in new.lower():
            raise moves.Stuck(moves.GONE, now)
        return new

    @staticmethod
    def why_stuck(e, who=None) -> str:
        if e.why == "changed":
            return f"“{os.path.basename(e.path)}” was changed since, so I leave it"
        return moves.in_words(e, who)

    # --- the other things he keeps ----------------------------------------------------------------------------------------------------
    def undo_bagin(self, data, m) -> None:
        bag = self.him.bag.store
        gone = [it for it in bag.items if it["id"] in data]
        for it in gone:
            bag.remove(it)
        self.him.bag.changed()
        m.put() if self.him.bag.open else m.say("Out of my bag again" if gone else "It is out of my bag already", life=2.5)  # open, you see it yourself

    def undo_bagout(self, data, m) -> None:
        bag = self.him.bag.store
        for it, at in reversed(data):
            if not any(i["id"] == it["id"] for i in bag.items):
                bag.put_back({"state": "", **it}, at)
        bag.last = max([bag.last, *(i["id"] for i in bag.items)])
        self.him.bag.changed()
        m.put() if self.him.bag.open else m.say("Back in my bag", life=2.5)

    def undo_noteon(self, data, m) -> None:
        if one := next((n for n in self.skills.notes.all if n["id"] == data), None):
            self.skills.notes.remove(one)
        m.say("The note is gone again", life=2.5)

    def undo_noteoff(self, data, m) -> None:
        one, at = data
        if not any(n["id"] == one["id"] for n in self.skills.notes.all):
            self.skills.notes.put_back(one, at)
        m.say("The note is back", life=2.5)

    def undo_name(self, data, m) -> None:
        name, was = data
        self.talk.memory.put_back(name, was)
        m.say(f"“{name}” means {was['name']} again" if was else "Undone", life=3)

    def undo_layout(self, data, m) -> None:
        name, was = data
        self.skills.doing.layouts.pop(name, None)
        if was:
            self.skills.doing.layouts[name] = was
        self.skills.doing.keep_layouts()
        m.say("Undone", life=2.5)

    def undo_tabs(self, data, m) -> None:
        """After he was closed: their addresses still open."""
        links = [{"kind": "link", "name": t["name"], "url": t["url"]} for t in data if t.get("url")]
        if not links:
            return m.say("I can't bring that tab back any more", "Ctrl+Shift+T in your browser may.", life=8, reply=True, mood="fail")
        m.put()
        self.talk.open_all(links, "")
