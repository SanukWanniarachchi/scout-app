"""Things he does on your PC: opens programs, sites and folders, sets windows and sound, study mode, and mails that are ready for you to send."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import replace
from urllib.parse import quote, urlencode

from PyQt6.QtGui import QGuiApplication

import ask as claude_asks
import apps
import around
import desk
import gmail
import keep
import media
import mind
import selection
import store
import when
import windows
from jobs import Final, Trouble
from subjects import place_of
from words import exactly
from parts import Part

MAIL = ('{"subject":"max 9 words","body":"the whole mail, with line breaks"}\n'
        "Write the mail the user asks for, in the language they ask in unless they name another. Short, warm and natural, as a person writes. Use only facts the user gave; where something is needed that you do not know, write it in [square brackets]. "
        "Start with a greeting, end with a closing line and [your name].")
GMAIL = "https://mail.google.com/mail/?"


class Doing(Part):
    """Part of Skills."""

    # --- open (30) -----------------------------------------------------------------------------------
    def open_named(self, ask, said: str, then, exact: bool = False) -> None:
        """A folder, a drive, a page of the settings, a program or a site of that name; then() when it is none of them: it can be a file of yours.
        exact: it is most likely a file, so only a program that is called just that."""
        name, run = exactly(said, ask.what) or ask.what, self.talk.run
        if not exact and (it := apps.folder(name)):
            return self.start_it(it, said)
        there = None if exact else apps.site(name)
        if there and (re.search(r"\.\w{2,}", there["name"]) or re.search(r"\b(?:website|site|page|online|browser)$", name.strip(), re.I)):  # an address, or you said that it is a site
            return self.start_it(there, said)

        def programs(job):
            try:
                if spot := apps.inside(name):
                    if got := apps.within(*spot, lambda: not job.going):
                        return got
                if exact:
                    return apps.exact(name, apps.programs())
                if place := apps.drive(name) or apps.setting(name):
                    return place if "missing" in place else [place]
                return apps.fitting(name, apps.programs())
            except Exception as e:  # then it can still be a file
                print("The Start list did not answer:", repr(e), flush=True)
                return []

        def done(_, got):
            if run != self.talk.run:  # you have asked something else meanwhile
                return
            if isinstance(got, dict):  # a drive that is not in this PC
                self.talk.done()
                self.talk.words(f"I see no {got['missing']}" if got["missing"] else "Which one?", "These are in your PC now:" if got["missing"] and got["there"] else "", [(a["name"][:40], lambda m, a=a: self.start_it(a, said, m)) for a in got["there"][:6]], said=said, reply=True, mood="ask", seconds=2)
            elif len(got) == 1:
                self.start_it(got[0], said)
            elif got:
                self.talk.done()
                self.talk.words("Which one?", "", [(a["name"][:40], lambda m, a=a: self.start_it(a, said, m)) for a in got], said=said, reply=True, mood="ask", seconds=2)
            elif there:
                self.start_it(there, said)
            else:
                then()
        self.jobs.go("", programs, done, said, quiet=True)

    def start_it(self, it: dict, said: str = "", m=None) -> None:
        self.talk.done()
        if it.get("kind") == "link":
            return self.talk.open(it, m or self.talk.words("", said=said, reply=True))
        m = m or self.talk.words("", said=said, reply=True)

        def start():
            try:
                apps.start(it)
            except OSError as e:
                print(repr(e), flush=True)
                m.say(f"I couldn't open {it['name']}", "Windows didn't let me start it.", life=7, said=said, reply=True, mood="fail")
                return False
            m.say(f"Opening {it['name']}", life=3, said=said, reply=True, mood="point", seconds=1.5)
            return True
        self.skills.steps.sees_open(it, said, start)

    def do_search(self, ask, said: str) -> None:
        """The results of a search, in your browser."""
        it = apps.searching(ask.what or said, ask.who)
        self.talk.open(it, self.talk.words("", said=said, reply=True))

    def do_contents(self, ask, said: str) -> None:
        """What lies in a folder or on a drive: only the names, sizes and days go to Claude."""
        name, before, subject = ask.who or ask.what, self.skills.recall.earlier(), self.skills.recall.dealt()
        path = next((mind.folder_path(it) for it in ask.things or [] if mind.folder_path(it)), "")
        if not path and self.skills.mind.near and apps.plain(re.sub(r"^(?:the|this|my)\s+|\s+folder$", "", name.strip(), flags=re.I)) in ("", "this", apps.plain(os.path.basename(self.skills.mind.near.rstrip("\\")))):
            path = self.skills.mind.near  # the one that is open in front of you
        near, odd = self.skills.mind.near, next((i for i in ask.things or [] if selection.is_odd(i)), None)

        here = self.skills.meant.meant_front() if not path and not odd and re.fullmatch(r"(?:(?:this|the|here|it|in|folder|place|window)\W*)*", name.strip(), re.I) else 0

        def work(job):
            nonlocal path
            place = odd or here and selection.place(here)  # what is open in front, also when it is no real folder
            path = path or (place or {}).get("path", "")
            title, rows, count = around.contents(name, lambda: not job.going, **({"path": path} if path else {"odd": place} if place else {"near": near} if near else {}))
            return claude_asks.question(ask.what or said, "\n".join(rows) or "(It is empty.)", job, f"{title}, {count} things in it" + ("" if count <= len(rows) else f", the newest {len(rows)} of them are shown") + (f"\nAsked and answered before:\n{before}" if before else ""))

        def done(m, got):
            self.skills.spot.basis = self.talk.now, None, (), ()
            one = self.skills.recall.had(subject, said, got["answer"], on=place_of(keep.Store.of_file(path)) if path else None)
            self.skills.handy.answered(m, got, said, self.skills.recall.more(one, lambda more: self.do_contents(replace(ask, what=more), more)))
        self.jobs.go(f"Looking in {odd['name'] if odd else name}"[:50], work, done, said)

    # --- music and sound (31) --------------------------------------------------------------------------
    def do_media(self, ask, said: str) -> None:
        text = ask.what.lower()
        what = "next" if re.search(r"next|skip", text) else "previous" if re.search(r"previous|last|back", text) else "pause" if re.search(r"pause|stop", text) else "play"

        rule = self.skills.rule

        def work(job):
            try:
                return media.control(what)
            except Trouble as e:
                if what != "play" or not rule:
                    raise
                return None, e

        def done(_, got):
            title, artist = got
            if title is None:  # "play some music", and nothing is there to go on with
                return self.skills.mind.work_it_out(rule, said, wrong=f"A simple rule pressed play, but: {artist.title}. {artist.text}", instead=lambda why: self.talk.words(artist.title, artist.text, life=8, said=said, reply=True, mood="fail"))
            self.talk.words({"pause": "Paused", "play": "Playing", "next": "The next one", "previous": "One back"}[what], " · ".join(filter(None, (title[:80], artist[:60]))), life=3.5, said=said, reply=True, mood="love" if what != "pause" else "done", seconds=1.2)
        self.jobs.go("", work, done, said, quiet=True)

    def words_for(self, ask, said: str) -> str:
        """What says how it is to be done. When Claude read your sentence only what he made of it counts: "the biggest picture" doesn't mean that a window has to be big."""
        return (f"{ask.what} {said}" if self.skills.rule or not ask.what else ask.what).lower()

    def do_volume(self, ask, said: str) -> None:
        text = self.words_for(ask, said)

        def work(job):
            now, mute = media.loud()
            if m := re.search(r"\bby (\d{1,3})", text):  # by so much, not to it
                want, mute = max(0, min(100, now + (-1 if re.search(r"down|quieter|softer|lower", text) else 1) * int(m[1]))), False
            elif m := re.search(r"\d{1,3}", ask.what):
                want, mute = min(100, int(m[0])), False
            elif re.search(r"\bunmute|\bon\b", text):
                want, mute = now, False
            elif re.search(r"\bmute|\boff\b", text):
                want, mute = now, True
            else:
                want, mute = max(0, min(100, now + (-10 if re.search(r"down|quieter|softer|lower", text) else 10))), False
            was = media.loud()
            media.set_loud(want if want != now else None, mute)
            return was, media.loud()

        def done(_, got):
            (was, was_mute), (now, mute) = got

            def undo(m):
                self.jobs.go("", lambda job: media.set_loud(was, was_mute), lambda *_: m.say("Undone", life=2.5), quiet=True)
            self.talk.words("The sound is off" if mute else f"Volume {now}%", "" if mute or now != was else "It was that already." if now not in (0, 100) else "It can't go further.", [self.skills.undo.undoable("the volume", undo)] if (was, was_mute) != (now, mute) else [], life=4, said=said, reply=True, mood="done", seconds=1)
        self.jobs.go("", work, done, said, quiet=True)

    # --- one window, or some of them (31) ----------------------------------------------------------------
    def set_there(self, title: str, before: list, said: str, text: str = "", m=None, label: str = "") -> None:
        """Said after windows have moved, with the way back."""
        def undo(m):
            self.jobs.go("", lambda job: [desk.put_back(b) for b in before], lambda *_: m.say("Back as it was", life=2.5), quiet=True)
        what = label or ("moving the windows" if len(before) > 1 else "moving the window")
        acts = [self.skills.undo.undoable(what, undo)] if before else []
        if m:
            m.say(title, text, acts, life=6, said=said, reply=True, mood="done", seconds=1.2)
        else:
            self.talk.words(title, text, acts, life=6, said=said, reply=True, mood="done", seconds=1.2)

    @staticmethod
    def window_called(name: str, all_: list, opened=()) -> int:
        """The window of that program, or 0. opened: (what, its window) of what he opened for this sentence: that is the one you mean."""
        fits = lambda called: bool(called and apps.fitting(name, [{"name": called}]))
        last = lambda h: re.split(r"\s+[-–—|]\s+", windows.title(h))[-1]
        return (next((h for what, h in opened if h in all_ and (fits(what) or apps.plain(what) == apps.plain(name))), 0)
                or next((h for h in all_ if fits(windows.of(h))), 0) or next((h for h in all_ if fits(last(h))), 0)
                or apps.site(name) and next((h for h in all_ if apps.plain(name) in [apps.plain(p) for p in re.split(r"\s+[-–—|]\s+", windows.title(h))]), 0) or 0)

    def do_arrange(self, ask, said: str) -> None:
        text, here = ask.what.lower() if ask.who else self.words_for(ask, said), self.skills.in_front()
        opened = [(o.ask.what, o.window) for o in reversed(self.skills.steps.now_step[0].done) if o.window] if self.skills.steps.now_step else []

        def work(job):
            all_ = [h for h in desk.all_windows()]
            front = here if here in all_ else 0
            if ask.who:
                names = [w for w in re.split(r",| and ", ask.who) if w.strip()]
                named = [self.window_called(w.strip(), all_, opened) for w in names]
                if 0 in named:
                    raise Trouble(f"I see no window of {names[named.index(0)].strip()}", "Open it first, and ask me again.")
                front, all_ = named[0], [*named, *(h for h in all_ if h not in named)]
                [desk.show(h, "normal") for h in named if desk.small(h) and "minimi" not in text]
            up = [h for h in all_ if not desk.small(h)]
            if re.search(r"every|\ball\b|desktop|my screen", text) and not re.search(r"grid|tile|side by side", text):
                before = [desk.state(h) for h in up]
                n = sum(desk.show(h, "small") for h in up)
                return ("The desktop is clear" if n else "There was nothing to clear"), before if n else [], "", "clearing the desktop"
            if re.search(r"side by side|next to|beside|grid|split|tile", text):
                near = [h for h in up if desk.screen_of(h) == desk.screen_of(front or up[0])] if up else []
                want = near if re.search(r"grid|tile|\ball\b", text) else near[:2]
                if len(want) < 2:
                    raise Trouble("I need two open windows for that", "Open the second one, and say it again.")
                want = want[:9]
                before = [desk.state(h) for h in want]
                ok = [desk.move(h, box) for h, box in zip(want, desk.grid(desk.screen_of(want[0]), len(want)))]
                return ("Side by side" if len(want) == 2 else f"All {len(want)} in a grid"), before, "" if all(ok) else "One of them won't move, or can't get that small.", ("putting windows side by side" if len(want) == 2 else f"putting {len(want)} windows in a grid")
            if not front:
                raise Trouble("There is no window in front", "Click the window you mean, and say it again.")
            before, name = [desk.state(front)], windows.subject(windows.title(front), windows.program(front))[:50]
            if re.search(r"maximi|full screen|\bbig", text):
                ok, title, label = desk.show(front, "large"), f"“{name}” is as large as it goes", f"maximizing {name}"
            elif re.search(r"minimi", text):
                ok, title, label = desk.show(front, "small"), f"“{name}” is put away", f"minimizing {name}"
            elif re.search(r"(?:other|next) screen", text):
                every, now = desk.screens(), desk.screen_of(front)
                if len(every) < 2:
                    raise Final("There is only one screen", "I can put it left, right, top or bottom.")
                to = every[(every.index(now) + 1) % len(every)] if now in every else every[0]
                box = desk.seen_box(front)
                w, h = min(box[2] - box[0], to[2] - to[0]), min(box[3] - box[1], to[3] - to[1])
                x, y = to[0] + max(0, min(box[0] - now[0], to[2] - to[0] - w)), to[1] + max(0, min(box[1] - now[1], to[3] - to[1] - h))
                ok, title, label = desk.move(front, (x, y, x + w, y + h)), f"“{name}” is on the other screen", f"moving {name} to the other screen"
            else:
                where = ask.what.lower()
                ok, title, label = desk.move(front, desk.part(desk.screen_of(front), where)), f"“{name}” is {'in the' if where in ('middle', 'center', 'centre') else 'at the' if where in ('top', 'bottom') else 'on the' if ' ' not in where else 'in the'} {where}{' corner' if ' ' in where else ''}", f"moving {name}"
            if not ok:
                raise Final("That window won't move", "It may run as administrator, or it has one fixed size.")
            return title, before, "", label
        self.jobs.go("", work, lambda _, got: self.set_there(got[0], got[1], said, got[2], label=got[3]), said, quiet=True)

    def do_closewindow(self, ask, said: str) -> None:
        """The window in front, the way its own X does it. He asks first: a browser can hold many pages."""
        def go(it):
            name = it["subject"][:50] or windows.called(it["exe"])
            self.talk.words(f"Close “{name}”?", "It still asks you about work you didn't save.", [("Close it", lambda m: self.close_window(it["hwnd"], name, m)), ("Leave it", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=2)
        self.skills.about_front(go, said, "closed")

    def close_window(self, hwnd: int, name: str, m) -> None:
        def work(job):
            if not desk.close(hwnd):
                raise Final("Windows doesn't let me close it", "It may run as administrator.")
            end = time.monotonic() + 6
            while desk.is_window(hwnd) and time.monotonic() < end and job.going:
                time.sleep(.1)
            return desk.is_window(hwnd)
        self.jobs.go("Closing it", work, lambda m, there: m.say(f"“{name}” is still open" if there else f"“{name}” is closed", "Perhaps it asks you something." if there else "", life=6, reply=True, mood="present" if there else "done"), "", m)

    # --- a whole layout (31) -------------------------------------------------------------------------------
    @property
    def layouts(self) -> dict:
        if self.kept_layouts is None:
            self.kept_layouts = store.read(self.skills.folder / "layouts.json", {}, lambda got: {k: v for k, v in got.items() if isinstance(v, list)})
        return self.kept_layouts

    kept_layouts = None

    def keep_layouts(self) -> bool:
        return store.write(self.skills.folder / "layouts.json", self.layouts, neat=True)

    def do_layout(self, ask, said: str) -> None:
        name = apps.plain(ask.what) or "my"

        def work(job):
            out = []
            for h in desk.all_windows():
                exe, title = windows.program(h), windows.title(h)
                if desk.small(h) or not exe or windows.private(title, exe):
                    continue
                it = windows.about(h, True)
                _, how, box = desk.state(h)
                out.append({"exe": exe, "subject": it["subject"], "url": it.get("url", ""), "file": it["file"] if os.path.isabs(it.get("file") or "") else "", "how": how, "box": list(box)})
            if not out:
                raise Final("There are no open windows to remember")
            return out

        def done(_, got):
            old = self.layouts.get(name)
            self.layouts[name] = got
            if not self.keep_layouts():
                self.layouts.pop(name) if old is None else self.layouts.update({name: old})
                return self.talk.words("I couldn't keep the layout", "The disk is full or closed to me.", life=7, said=said, reply=True, mood="fail")

            self.talk.words(f"Kept as your {name} layout" if name != "my" else "Kept as your layout", f"{len(got)} window{'s' * (len(got) > 1)}{', in place of the old one' if old else ''}. Say “put my {name + ' ' if name != 'my' else ''}layout back” when you want it.", [self.skills.undo.undoable("keeping that layout", kind="layout", data=[name, old])], life=9, said=said, reply=True, mood="love")
        self.jobs.go("", work, done, said, quiet=True)

    def do_layouts(self, ask, said: str) -> None:
        name = apps.plain(ask.what)
        if name and name in self.layouts:
            was = self.layouts.pop(name)
            self.keep_layouts()
            return self.talk.words(f"I forgot your {name} layout", "Your windows stay as they are.", [self.skills.undo.undoable(f"forgetting your {name} layout", kind="layout", data=[name, was])], life=7, said=said, reply=True, mood="present")
        if name:
            return self.skills.mind.astray(said, f"no layout of windows is called “{name[:40]}”. There are: {', '.join(self.layouts) or 'none'}.", lambda: self.talk.words(f"I have no {name} layout", "", life=5, said=said, reply=True, mood="fail"))
        if not self.layouts:
            return self.talk.words("You have no layouts yet", "Put your windows how you like them, and say “save this layout as work”.", life=9, said=said, reply=True, mood="present")
        self.talk.words("Your layouts", "", [(n.capitalize(), lambda m, n=n: (m.put(), self.put_layout(n))) for n in list(self.layouts)[-5:]], said=said, reply=True, mood="present")

    def do_relayout(self, ask, said: str) -> None:
        name = apps.plain(ask.what)
        if name in ("", "my", "last", "old", "saved"):
            name = "my" if "my" in self.layouts or not self.layouts else list(self.layouts)[-1]
        if name not in self.layouts:
            if name == "my" and not self.layouts and re.search(r"\bback\b", said) and self.skills.open_.missing():  # "put my windows back": there is no layout, so it is about what was open
                return self.skills.back.show_back(None, said)
            return self.do_layouts(type(ask)("layouts", ""), said)
        self.put_layout(name, said)

    @staticmethod
    def paired(want: list, here: list) -> list:
        """For each window that was kept the one that is open now: the same page or paper first, then the same program."""
        left, out = list(here), [None] * len(want)
        for test in (lambda w, h: w["exe"].casefold() == h["exe"].casefold() and w["subject"] == h["subject"], lambda w, h: w["exe"].casefold() == h["exe"].casefold() and not w.get("file")):
            for i, w in enumerate(want):
                if out[i] is None and (hit := next((h for h in left if test(w, h)), None)):
                    out[i] = hit
                    left.remove(hit)
        return out

    def open_now(self) -> list[dict]:
        return [{"hwnd": h, "exe": windows.program(h), "subject": windows.subject(windows.title(h), windows.program(h))} for h in desk.all_windows()]

    def put_layout(self, name: str, said: str = "", then=None) -> None:
        want = self.layouts[name]

        def work(job):
            got = self.paired(want, self.open_now())
            before = [desk.state(h["hwnd"]) for h in got if h]
            for w, h in reversed(list(zip(want, got))):  # the front one last
                if h:
                    desk.put_back((h["hwnd"], w["how"], w["box"]))
            return before, [w for w, h in zip(want, got) if not h]

        def done(_, got):
            before, gone = got
            title = "Your windows are back" if name == "my" else f"Your {name} layout is back"
            if not gone:
                return self.set_there(title, before, said)
            names = list(dict.fromkeys(windows.called(w["exe"]) for w in gone))
            m = self.talk.words(title if before else f"Nothing of your {name} layout is open" if name != "my" else "None of those windows is open", f"Not open now: {', '.join(names)}.",
                                [(f"Open {'it' if len(gone) == 1 else 'them'}", lambda m: self.open_rest(gone, m)), ("Leave it", lambda m: m.put())], said=said, reply=True, mood="ask", seconds=2)
            m.before = before
        self.jobs.go("", work, done, said, quiet=True)

    def open_rest(self, gone: list, m) -> None:
        """What of a layout was closed: opened again, and put in its place as soon as it is there."""
        before = {h["hwnd"] for h in self.open_now()}

        def work(job):
            lost = []
            for w in gone:
                it = {"kind": "link", "name": w["subject"], "url": w["url"]} if w.get("url") else {"kind": "file", "name": w["subject"], "path": w.get("file") or w["exe"]}
                if it["kind"] == "file" and not os.path.exists(it["path"]):
                    lost.append(w)
                    continue
                self.open_quietly(it)
                time.sleep(.3)
            waits, end = [w for w in gone if w not in lost], time.monotonic() + 15
            while waits and job.going and time.monotonic() < end:
                new = [h for h in self.open_now() if h["hwnd"] not in before]
                for w in list(waits):
                    hit = next((h for h in new if h["exe"].casefold() == w["exe"].casefold()), None)
                    if hit:
                        time.sleep(.4)  # it sets its own size first
                        desk.put_back((hit["hwnd"], w["how"], w["box"]))
                        before.add(hit["hwnd"])
                        new.remove(hit)
                        waits.remove(w)
                time.sleep(.25)
            return lost, waits

        def done(m, got):
            lost, waits = got
            text = " ".join(filter(None, (lost and f"{', '.join(dict.fromkeys(windows.called(w['exe']) for w in lost))} isn't on this PC any more.", waits and "I couldn't put every window in its place.")))
            m.say("They are open" if len(gone) - len(lost) else "I couldn't open them", text, life=7, reply=True, mood="done" if not text else "present")
        self.jobs.go("Opening them", work, done, "", m)

    @staticmethod
    def open_quietly(it: dict) -> None:
        """From a thread: the same as a double click."""
        os.startfile(it["url"] if it["kind"] == "link" else it["path"])

    # --- study mode (31) -------------------------------------------------------------------------------------
    def do_study(self, ask, said: str) -> None:
        got = when.read(said)
        minutes = got[0] if got and not got[2] else 60 * self.skills.likes.get("study", 25)
        self.skills.clocks.focus_on(minutes, "study", said)
        if "study" in self.layouts:
            self.put_layout("study")

    def do_unstudy(self, ask, said: str) -> None:
        self.skills.clocks.do_unfocus(ask, said)

    # --- a mail that is ready (32) -----------------------------------------------------------------------------
    def address_of(self, who: str) -> str:
        """An address you said, or one you gave a name to."""
        text = re.sub(r"\s+at\s+", "@", re.sub(r"\s+dot\s+", ".", who.strip(), flags=re.I), flags=re.I).replace(" ", "") if re.search(r"@|\bat\b.*\bdot\b", who, re.I) else ""
        if not text:
            text = str((self.talk.memory.names.get(re.sub(r"\s+", " ", who.casefold().strip())) or {}).get("text") or "")
        m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)
        return m[0] if m else ""

    def do_mail(self, ask, said: str) -> None:
        who, what = ask.who.strip(), ask.what.strip()
        if ask.on or ask.things:
            return self.skills.handy.the_files(ask, said, lambda items: self.mail_with(items, who, what, said), several=True)
        if not what:
            return self.talk.type("", lambda words: self.write_mail(words, who), f"What should the mail{f' to {who}' if who else ''} say?"[:44])
        self.write_mail(what, who, said)

    def write_mail(self, what: str, who: str = "", said: str = "", m=None, items=(), old: dict | None = None) -> None:
        asked = f"TO: {who or '(not said)'}\nWHAT THE USER WANTS TO SAY: {json.dumps(what, ensure_ascii=False)}" + (f"\nFILES THAT GO WITH IT: {', '.join(i['name'] for i in items)}" if items else "") + (f"\n\nTHE MAIL AS IT IS NOW, to be changed as asked:\n{old['subject']}\n\n{old['body']}" if old else "")

        def work(job):
            got = claude_asks.claude.shaped(claude_asks.RULES + MAIL, asked, "Write a mail", job)
            it = {"subject": claude_asks.words(got.get("subject"), 150), "body": claude_asks.words(got.get("body"), 12_000)}
            if not it["body"]:
                raise Final("The mail didn't come out right", "Try it once more.")
            return it
        self.jobs.go("Writing it", work, lambda m, it: self.show_mail(it, who, items, m, said), said, m)

    def show_mail(self, it: dict, who: str, items, m, said: str = "") -> None:
        m.say(it["subject"] or "Your mail", it["body"], [("Open in Gmail", lambda m: self.to_gmail(it, who, items, m)), ("Change it", lambda m: self.talk.type("", lambda words: self.write_mail(words, who, "", m if m.out else None, items, it), "What should be different?")),
                                                         ("Copy", lambda m: self.skills.handy.copy(it["body"], m))], said=said, reply=True, mood="present", seconds=1.6)

    def mail_with(self, items: list, who: str, what: str, said: str = "") -> None:
        items = [i for i in items if i["kind"] == "file"]
        if what:
            return self.write_mail(what, who, said, None, items)
        self.to_gmail({"subject": os.path.splitext(items[0]["name"])[0] if len(items) == 1 else "", "body": ""}, who, items, None, said)

    def to_gmail(self, it: dict, who: str, items, m=None, said: str = "") -> None:
        """A new mail in Gmail with everything filled in. Sending it is yours: there is nothing in here that could."""
        to, parts, long = self.address_of(who) if who else "", {"view": "cm", "fs": "1", "tf": "1"}, len(it["body"]) > 1500
        if to:
            parts["to"] = to
        if it["subject"]:
            parts["su"] = it["subject"]
        if it["body"] and not long:
            parts["body"] = it["body"]
        if long:  # an address can only hold so much
            QGuiApplication.clipboard().setText(it["body"])
        m = m or self.talk.words("", said=said, reply=True)
        lines = ["The text is copied: press Ctrl+V in the mail." if long else "", f"I don't know the address of {who}, so fill that in." if who and not to else "", "Fill in what stands in [brackets]." if re.search(r"\[[^\]\n]{1,80}\]", it["body"]) else "", "Read it, and send it yourself."]
        link = {"kind": "link", "name": "Gmail", "url": GMAIL + urlencode(parts, quote_via=quote)}
        rest = "\n".join(filter(None, lines))

        def ready(m, more: str = "", mood: str = "point"):
            m.say("It is ready in Gmail", f"{more}\n{rest}".strip(), [("Got it", lambda m: m.put())], said=said, reply=True, mood=mood, seconds=2)
        if not items:
            ready(m)
            return self.him.bag.launch(link, m)
        folders, paths = [i for i in items if i.get("folder")], [i["path"] for i in items if not i.get("folder")]

        def work(job):
            before = gmail.open_now()
            self.open_quietly(link)
            try:
                return gmail.attach(paths, before, job) if paths else 0
            except (Trouble, OSError, ValueError, gmail.page.ui_error()) as e:
                print("The file is not attached:", repr(e), getattr(e, "title", ""), flush=True)
                return 0

        def done(m, n):
            if n == len(items):
                return ready(m, "The file is in it." if n == 1 else f"All {n} files are in it.")
            for i in items:
                self.him.bag.store.add(i)
            self.him.bag.changed()
            what = "the file" if len(items) == 1 else "the files" if not n else "the rest"
            ready(m, f"I couldn't put {what} in it. Drag {'it' if what == 'the file' else 'them'} from my bag into the mail." + (" A folder can't go in a mail: zip it first." if folders else ""), "ask")
        self.jobs.go("Putting it in a new mail", work, done, said, m)
