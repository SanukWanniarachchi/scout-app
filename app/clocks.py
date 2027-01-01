"""Timers, focus time, and how your PC is doing."""

from __future__ import annotations

import os
import re
import time
import winsound
from datetime import datetime

import apps
import desk
import find
import keep
import pc
import store
import when
import windows
from at import class_of
from jobs import Final
from parts import Part



class Clocks(Part):
    """Part of Skills. A timer is {"id", "end", "start", "what", "kind"}; kind is timer, study or focus."""
    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.timers, self.focus, self.warm, self.told = [], None, False, 0.0

    # --- timers (35) ---------------------------------------------------------------------------------
    def load_timers(self) -> None:
        self.timers = store.read(self.skills.folder / "timers.json", [], lambda got: [t for t in got if isinstance(t, dict) and isinstance(t.get("end"), (int, float)) and isinstance(t.get("start"), (int, float)) and t.get("kind") == "timer"][:20])

    def keep_timers(self) -> None:
        store.soon(self.skills.folder / "timers.json", [t for t in self.timers if t["kind"] == "timer"])


    @staticmethod
    def time() -> float:
        return time.time()

    def do_timer(self, ask, said: str) -> None:
        got = when.read(ask.what) or when.read(said)
        if not got:
            what = when.label(re.sub(r"\b(?:for )?\d+ ?(?:seconds?|minutes?|hours?|mins?|secs?|days?)\b", "", ask.what))  # "remind me to call Sam": what it is for stays with it
            return self.talk.words("For how long?" if not what else "When?", what[:1].upper() + what[1:], [(name, lambda m, s=s: self.set_timer(s, what, m)) for name, s in (("5 minutes", 300), ("10 minutes", 600), ("25 minutes", 1500))] + [("Another time", lambda m: (m.put(), self.talk.type("", lambda words: self.do_timer(type(ask)("timer", f"{words} {what}".strip()), words), "How long, or at what time?")))], said=said, reply=True, mood="ask", seconds=2)
        what = when.label(got[1])
        self.set_timer(got[0], what, None, said)

    def set_timer(self, seconds: float, what: str = "", m=None, said: str = "") -> dict:
        now = self.time()
        if len(self.timers) >= 20:
            self.talk.words("That is a lot of timers", "I have 20 running. Stop one first.", life=6, said=said, reply=True, mood="fail")
            return {}
        one = {"id": max([t["id"] for t in self.timers], default=0) + 1, "start": now, "end": now + seconds, "what": what, "kind": "timer"}
        self.timers.append(one)
        self.keep_timers()
        at = datetime.fromtimestamp(one["end"])

        def stop(m):
            self.drop_timer(one)
            m.say("Timer stopped", life=2.5)
        title, text = f"{when.long(seconds)}{f', {what}' if what else ''}", f"I call you {'tomorrow ' if at.date() > datetime.fromtimestamp(now).date() else ''}at {at:%H:%M}{f':{at:%S}' if seconds < 120 else ''}."
        if m and m.out:
            m.say(title, text, [("Stop it", stop)], life=5, reply=True, mood="done", seconds=1.2)
        else:
            self.talk.words(title, text, [("Stop it", stop)], life=5, said=said, reply=True, mood="done", seconds=1.2)
        return one

    def drop_timer(self, one: dict) -> None:
        if one in self.timers:
            self.timers.remove(one)
            self.keep_timers()

    def called_(self, one: dict) -> str:
        return keep.begin(one["what"]) or {"study": "Study time", "focus": "Focus time"}.get(one["kind"], f"{when.long(one['end'] - one['start'])}")

    def do_timers(self, ask, said: str) -> None:
        if not self.timers:
            return self.talk.words("No timer is running", "Say “10 minutes” and I start one.", life=6, said=said, reply=True, mood="present")
        m = self.talk.words("", said=said, reply=True)
        m.clock = True
        self.tell_time(m)

    def tell_time(self, m) -> None:
        """The message that counts along. Only its words change, so it doesn't jump."""
        all_, now = sorted(self.timers, key=lambda t: t["end"]), self.time()
        if not all_:
            m.clock = False
            return m.put()
        if len(all_) == 1:
            title, text = f"{when.left(all_[0]['end'] - now)} left", self.called_(all_[0]) if all_[0]["what"] or all_[0]["kind"] != "timer" else ""
        else:
            title, text = f"{when.left(all_[0]['end'] - now)} left for the first", "\n".join(f"{when.left(t['end'] - now)}  {self.called_(t)}" for t in all_)
        if (title, text) == (m.title, m.text):
            return
        acts = [("Stop it" if len(all_) == 1 else "Stop them all", lambda m: self.stop_all(m))]
        if m.acts and m.acts[0][0] == acts[0][0]:
            m.both(title, text)
        else:
            m.say(title, text, acts, said=m.said, reply=True, mood="present")

    def stop_all(self, m=None, said: str = "") -> None:
        gone = [t for t in self.timers if t["kind"] == "timer"]
        if self.focused and len(gone) < len(self.timers):
            if m:
                m.clock = False
            self.end_focus(False, said, m)
            if not gone:
                return
            m = None
        self.timers = []
        self.keep_timers()

        def undo(m):
            self.timers += [t for t in gone if t["end"] > self.time()]
            self.keep_timers()
            m.say("Running again", life=2.5)
        m = m or self.talk.words("", said=said, reply=True)
        m.clock = False
        m.say("Timer stopped" if len(gone) < 2 else f"{len(gone)} timers stopped", "", [self.skills.undo.undoable("stopping the timer" if len(gone) < 2 else "stopping the timers", undo)] if gone else [], life=5, said=said, reply=True, mood="done", seconds=1)

    def do_untimer(self, ask, said: str) -> None:
        if not self.timers:
            return self.talk.words("No timer is running", life=4, said=said, reply=True, mood="present")
        self.stop_all(None, said)

    def clocks_step(self) -> None:
        """Every picture: does one end, and how hot is he?"""
        now, him = self.time(), self.him
        hot = 0.0
        for one in list(self.timers):
            left, whole = one["end"] - now, max(1.0, one["end"] - one["start"])
            if left <= 0:
                self.timers.remove(one)
                self.keep_timers()
                self.rings(one, -left)
            else:
                hot = max(hot, 1 - left / min(60.0, whole * .3))
        hot = max(0.0, min(1.0, hot))
        if hot > 0 or self.warm:
            him.show_hot, self.warm = .9 * hot, hot > 0
            if hot > .25 and him.mode == "stand" and not him.play and not self.talk.state and him.fig.mood in ("idle", "ledge", "polish", "doze", "heat"):
                him.napping = False
                him.tell(heat=.35 + .45 * hot)
                if him.fig.mood != "heat":
                    him.fig.feel("heat")
            elif not hot and him.fig.mood == "heat" and not him.heating:
                him.fig.feel("idle")
        if now - self.told >= .25 or now < self.told:
            self.told = now
            for m in self.talk.list:
                if getattr(m, "clock", False):
                    self.tell_time(m)

    def rings(self, one: dict, late: float) -> None:
        if one["kind"] != "timer":
            return self.end_focus(True)
        what = one["what"][:1].upper() + one["what"][1:]
        title = what or "Time is up"
        text = (f"{'Time is up. ' if what else ''}{when.long(one['end'] - one['start'])} {'have' if one['end'] - one['start'] != 60 else 'has'} gone by." if late < 60 else f"This was for {datetime.fromtimestamp(one['end']):%H:%M}, {when.long(late)} ago. I was not awake then.")
        self.ding()
        self.talk.words(title, text, [("Got it", lambda m: m.put()), ("5 more minutes", lambda m: self.set_timer(300, one["what"], m)), *([("Once more", lambda m: self.set_timer(one["end"] - one["start"], one["what"], m))] if late < 60 else [])], reply=True, mood="raise", seconds=3)
        self.be_seen()

    def be_seen(self) -> None:
        """There is something you asked him to call you for."""
        him = self.him
        him.disturb(time.perf_counter())
        him.napping = False
        if him.absent:  # a film is on: he comes for a moment
            him.return_(True)
        elif him.mode == "stand" and not him.play and not him.home and not self.talk.state:
            him.fig.feel("raise", 3)

    @staticmethod
    def ding() -> None:
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    # --- focus time (36) -------------------------------------------------------------------------------
    @property
    def focused(self) -> bool:
        return self.focus is not None

    def can_wait(self, tell) -> bool:
        """Something he would come up with by himself. True: it is kept for after your focus time. tell() says it then."""
        if not self.focused:
            return False
        self.focus["held"].append(tell)
        return True

    def do_focus(self, ask, said: str) -> None:
        got = when.read(ask.what) if ask.what else None
        self.focus_on(got[0] if got else 25 * 60, "focus", said)

    def focus_on(self, seconds: float | None, kind: str, said: str = "", m=None) -> None:
        held = self.focus["held"] if self.focus else []
        self.timers = [t for t in self.timers if t["kind"] == "timer"]
        self.focus = {"held": held, "kind": kind, "since": self.focus["since"] if self.focus else self.time()}
        now = self.time()
        if seconds:
            self.timers.append({"id": 0, "start": now, "end": now + seconds, "what": "", "kind": kind})
        name = "Study time" if kind == "study" else "Focus time"
        title = f"{name}: {when.long(seconds)}" if seconds else f"{name}, until you say stop"
        text = "I keep quiet. Timers still ring, anything else waits until you are done."
        acts = [(n, lambda m, s=s: self.focus_on(s, kind, "", m)) for n, s in (("50 minutes", 3000), ("Until I say stop", None)) if s != seconds] + [("Stop", lambda m: self.end_focus(False, "", m))]
        if m and m.out:
            m.say(title, text, acts, life=6, reply=True, mood="done", seconds=1.2)
        else:
            self.talk.words(title, text, acts, life=6, said=said, reply=True, mood="done", seconds=1.2)

    def do_unfocus(self, ask, said: str) -> None:
        if not self.focused:
            return self.talk.words("You are not in focus time", "Nothing was held back.", life=5, said=said, reply=True, mood="present")
        self.end_focus(False, said)

    def end_focus(self, by_itself: bool, said: str = "", m=None) -> None:
        if not self.focus:
            return
        was, self.focus = self.focus, None
        self.timers = [t for t in self.timers if t["kind"] == "timer"]
        held, spent = was["held"], self.time() - was["since"]
        name = "Study time" if was["kind"] == "study" else "Focus time"
        text = f"{len(held)} thing{'s' * (len(held) != 1)} waited for you." if held else "Nothing came in meanwhile."
        if by_itself:
            text = f"That was {when.long(spent)}. {'Take a short break.' if spent > 1200 else ''}\n{text}"
            self.ding()
        acts = [("Show me", lambda m: (m.put(), [tell() for tell in held]))] if held else []
        if by_itself:
            acts.append(("Go on for 25 minutes", lambda m: (setattr(self, "focus", {"held": held, "kind": was["kind"], "since": self.time()}), self.focus_on(1500, was["kind"], "", m))))
        acts.append(("Got it" if not held else "Leave it", lambda m: m.put()))
        if m and m.out:
            m.say(f"{name} is over", text, acts, life=0 if held or by_itself else 5, reply=True, mood="wave", seconds=1.6)
        else:
            self.talk.words(f"{name} is over", text, acts, life=0 if held or by_itself else 5, said=said, reply=True, mood="wave", seconds=1.6)

    # --- what slows it (33) ------------------------------------------------------------------------------
    def do_slow(self, ask, said: str) -> None:
        def work(job):
            now = pc.running(lambda: job.going)
            return now, pc.disk()

        def done(m, got):
            now, (free, whole) = got
            why, busy = [], max(now.programs, key=lambda p: p.cpu)
            total, full = sum(p.cpu for p in now.programs), 1 - now.free_mb / now.total_mb
            if busy.cpu >= 20:
                why.append(f"{busy.name} works hard: {busy.cpu:.0f}% of your processor.")
            if full > .85:
                why.append(f"Your memory is nearly full: {pc.heading(now)}. That makes everything slow.")
            if free < 15 or free / whole < .06:
                why.append(f"Your disk is nearly full: {free:.0f} GB left.")
            title = "I see why" if why else "Nothing is slowing it down" if total < 40 else "It is a bit busy"
            most = [p for p in now.programs if p.kind != "kettle"][:4]
            rows = "\n".join(f"• {p.name}: {pc.size(p.mb)}{f', {p.cpu:.0f}% of the processor' if p.cpu >= 1 else ''}" for p in most)
            heavy = sorted((p for p in now.programs if not p.kind), key=lambda p: -(p.cpu * 100 + p.mb))[:2] if why or total >= 40 else []
            m.say(title, "\n".join([*(why or [f"Memory: {pc.heading(now)}. Processor: {total:.0f}%."]), "", rows]).strip(), [*((f"Close {p.name}"[:34], lambda m, p=p: self.close_program(p, m)) for p in heavy), ("Look again", lambda m: self.look_again(work, done, m))], said=said, reply=True, mood="found" if why else "done", seconds=2)
        self.jobs.go("Looking at your PC", work, done, said)

    def look_again(self, work, done, m) -> None:
        self.jobs.go("Looking at your PC", work, done, "", m)

    def do_close(self, ask, said: str) -> None:
        """You named a program: he asks first, because all its windows go."""
        rule = self.skills.rule

        def work(job):
            got = pc.running(lambda: job.going)
            fits = apps.fitting(ask.what, [{"name": p.name, "p": p} for p in got.programs])
            return fits, [] if fits else self.windows_called(ask.what)

        def done(_, got):
            fits, open_ = got
            if open_:
                name, n = open_[0][1], len(open_)
                which = ", ".join(f"“{what[:40]}”" for _, _, what in open_[:3]) + (f" and {n - 3} more" if n > 3 else "")
                return self.talk.words(f"Close {name}?", which if n == 1 else f"Its {n} windows: {which}.", [("Close it" if n == 1 else "Close them", lambda m: self.close_windows(open_, m)), ("Leave it" if n == 1 else "Leave them", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=2)
            if not fits:
                return self.skills.mind.astray(said, f"no program called “{ask.what[:60]}” is running.", lambda: self.talk.words(f"{ask.what[:1].upper() + ask.what[1:]} isn't running", life=5, said=said, reply=True, mood="fail"), rule)
            one = fits[0]["p"]
            if one.kind:
                return self.talk.words(f"I leave {one.name} alone", "That is me: right-click on me to close me." if one.kind == "kettle" else "It keeps your PC safe or running.", life=6, said=said, reply=True, mood="present")
            self.talk.words(f"Close {one.name}?", "All of its windows. It still asks you about work you didn't save.", [("Close it", lambda m: self.close_program(one, m)), ("Leave it", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=2)
        self.jobs.go("", work, done, said, quiet=True)

    @staticmethod
    def windows_called(name: str) -> list[tuple]:
        """(its number, its program, what is in it) of the open windows of a program that isn't in the list of what runs: File Explorer is a part
        of Windows itself, and some apps sit in a frame of Windows. Of File Explorer only the folders, never the desktop or a copy that is going on."""
        all_ = []
        for hwnd in desk.all_windows():
            exe, title = windows.program(hwnd), windows.title(hwnd)
            called = windows.of(hwnd)
            if windows.private(title, exe) or pc.guarded(windows.short(exe), called) or windows.short(exe) == "explorer" and class_of(hwnd) not in ("CabinetWClass", "ExploreWClass"):
                continue
            all_.append({"name": called, "it": (hwnd, called, windows.subject(title, exe))})
        fits = apps.fitting(name, all_)
        return [a["it"] for a in all_ if fits and a["name"] == fits[0]["name"]]

    def close_windows(self, open_: list, m) -> None:
        """Only these windows, each as if you pressed its X. The program itself is left alone."""
        name = open_[0][1]

        def work(job):
            mine = [h for h, called, _ in open_ if desk.is_window(h) and windows.of(h) == called]
            if mine and not any([desk.close(h) for h in mine]):
                raise Final("Windows doesn't let me close it", "It may run as administrator.")
            end = time.monotonic() + 6
            while (left := sum(map(desk.is_window, mine))) and time.monotonic() < end and job.going:
                time.sleep(.1)
            return left

        def done(m, left):
            m.say(f"{name} is still open" if left else f"{name} is closed", "Perhaps it asks you something." if left else "", life=6, reply=True, mood="present" if left else "done", seconds=1.4)
        self.jobs.go(f"Closing {name}", work, done, "", m)

    def close_program(self, one, m) -> None:
        """The way its own X does it: the program itself still asks about work you didn't save."""
        def work(job):
            closing = pc.close(one)
            while not closing.done and job.going:
                if closing.state == "question":
                    job.tell(f"{one.name} asks you something. Answer it there.")
                time.sleep(.1)
            return closing

        def done(m, got):
            title, text = {"closed": (f"{one.name} is closed", f"That gives you back {pc.size(got.freed_mb)}."), "hidden": (f"{one.name} still runs in the background", "Its windows are closed."), "open": (f"{one.name} stayed open", "It didn't want to close."),
                           "windowless": (f"{one.name} has no window to close", "It runs in the background. I leave it alone."), "refused": ("Windows doesn't let me close it", "It runs as administrator."), "changed": (f"{one.name} is closed already", "")}.get(got.state, (f"I leave {one.name} alone", "It keeps your PC safe or running."))
            m.say(title, text, life=8, reply=True, mood="done" if got.state in ("closed", "changed") else "present", seconds=1.4)
        self.jobs.go(f"Asking {one.name} to close", work, done, "", m)

    # --- what changed on it (34) ----------------------------------------------------------------------------
    def do_today(self, ask, said: str) -> None:
        text, midnight = said.lower(), datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        since, name, until = (midnight - 86400, "yesterday", midnight) if "yesterday" in text and "since" not in text else (midnight - 86400, "since yesterday", 9e12) if "since yesterday" in text else (midnight - 6 * 86400, "this week", 9e12) if re.search(r"week|lately|recently", text) else (midnight, "today", 9e12)

        def work(job):
            got, whole = find.newest(find.Wish(kinds=frozenset(keep.KIND.values()), since=since, until=until), most=60, seconds=6, stop=lambda: not job.going)
            programs = [p for p in pc.installed(since) if p[1] < until]
            return got, whole, programs, [u for u in pc.updates(since) if u[1] < until]

        def done(m, got):
            mine, whole, programs, renewed = got
            down = [f for f in mine if os.path.basename(os.path.dirname(f["path"])).casefold() == "downloads"]
            rest = [f for f in mine if f not in down]
            new, old, bad = [p for p in programs if p[2]], [p for p in programs if not p[2]], [u for u in renewed if not u[2]]

            def some(things, most=3):
                names = [t[0] if isinstance(t, tuple) else t["name"] for t in things]
                return ", ".join(n[:44] for n in names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")
            rows = [f"• {title}: {some(things)}" for title, things in (("New programs", new), ("Programs that were renewed", old), ("Windows updates", [u for u in renewed if u[2]]), ("Updates that failed", bad), ("Downloads", down), ("Files you worked on", rest)) if things]
            if not rows:
                return m.say(f"Nothing changed {name}", "No new programs, updates or files that I can see.", life=9, said=said, reply=True, mood="present")
            n = len(programs) + len(renewed) + len(mine)
            m.say(f"{n}{'+' * (len(mine) >= 60)} thing{'s' * (n != 1)} changed {name}", "\n".join(rows) + ("" if whole else "\nI couldn't look in every folder in time."), [*((f["name"][:40], lambda m, f=f: self.talk.open(f, m), f) for f in mine[:2]), ("Save", lambda m: self.skills.handy.save(f"What changed {name}", "\n".join([*(f"Program: {p[0]}" for p in programs), *(f"Update{'' if u[2] else ' (failed)'}: {u[0]}" for u in renewed), *(f"File: {f['path']}, {keep.ago(f['when'])}" for f in mine)]), m))], said=said, reply=True, mood="found", seconds=2)
        self.jobs.go(f"Looking at what changed {name}", work, done, said)
