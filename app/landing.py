"""A download that has just come in: he offers the folder it belongs in, with one click.

Which folder is worked out on this PC: from where you put such files before, and from the names of your folders and of what lies in them.
No file is opened and Claude isn't asked. He keeps the name of a download, the website it came from and the folder you put it in, for
ninety days. When he isn't sure he says nothing, and what you said no to he doesn't offer again."""

from __future__ import annotations

import math
import os
import re
import stat
import time
import traceback
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

import at
import facts
import find
import keep
import moves
import store
import windows
from parts import Part

DAYS, MOST, DEEP = 90, 400, 5
GENERIC = frozenset(facts.stem(w) for w in """download file document doc final new copy version draft img image dsc screenshot scan scanned page untitled the and for with from your my our this that part full free print printable
official online web www com org net pdf docx pptx xlsx zip jpg png english en signed update updated latest last first second week day month year jan feb mar apr may jun jul aug sep oct nov dec january february march april june july
august september october november december monday tuesday wednesday thursday friday saturday sunday setup installer install windows win x64 x86 64bit 32bit attachment unnamed""".split())
WEAK = frozenset(facts.stem(w) for w in "lab lecture assignment homework coursework note notes slides report exercise chapter tutorial lesson essay exam quiz test project part paper guide book summary letter list plan form".split())  # these lie everywhere
SKIP = find.SKIP | frozenset("windows programdata $recycle.bin recovery temp tmp cache caches logs steam steamlibrary games perflogs site-packages .git obj bin lib target".split())


def tokens(name: str) -> set[str]:
    """The words in a name that can say what it is about, and codes such as IT2010."""
    stem = os.path.splitext(name)[0]
    codes = {a + b for a, b in re.findall(r"(?<![a-z])([a-z]{1,5})[ _-]?(\d{3,5})(?!\d)", stem.casefold())}
    bare = re.sub(r"[_\W]+", " ", stem)
    words = {facts.stem(w) for w in find.pieces(bare) | find.pieces(bare.casefold()) if not w.isdigit() and len(w) > 2}  # LoRaWAN is a word, and JavaNotes two
    return (words - GENERIC) | {c for c in codes if not re.fullmatch(r"(?:img|dsc|scan|page|v|week|x|p)\d+", c)}


def site_of(path: str) -> str:
    """The website it came from: Windows writes that next to a download."""
    try:
        with open(path + ":Zone.Identifier", encoding="utf-8", errors="replace") as f:
            words = f.read(4000)
    except OSError:
        return ""
    for key in ("ReferrerUrl", "HostUrl"):
        if m := re.search(rf"^{key}=https?://([^/:\s]+)", words, re.M):
            return m[1].casefold().removeprefix("www.")
    return "?" if "ZoneId=3" in words else ""


def folders(roots, stop=lambda: False, seconds: float = 6, leave=()) -> dict[str, list[set]]:
    """Your folders, with the words in the names of the files that lie in each. Not those of programs and projects."""
    from filing import PROJECT, of_a_program
    out, waiting, until = {}, [(r, 0) for r in roots], time.monotonic() + seconds
    seen, leave = set(), {os.path.normcase(x) for x in leave}
    while waiting and not stop() and time.monotonic() < until and len(out) < 4000:
        folder, deep = waiting.pop(0)
        key = os.path.normcase(folder)
        if key in seen:
            continue
        seen.add(key)
        inside, names, low = [], [], set()
        try:
            with os.scandir(folder) as all_:
                for e in all_:
                    low.add(e.name.casefold())
                    if e.name.startswith((".", "$", "~$")):
                        if e.name.casefold() in PROJECT:
                            names = None
                            break
                        continue
                    if e.name.casefold() in PROJECT:
                        names = None
                        break
                    if e.is_dir(follow_symlinks=False):
                        if e.name.casefold() not in SKIP and not e.name.casefold().startswith("program files") and not e.is_junction() and not e.stat(follow_symlinks=False).st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM):
                            inside.append((e.path, deep + 1))
                    elif len(names) < 400:
                        names.append(tokens(e.name))
        except OSError:
            continue
        if names is None or deep and of_a_program(low):
            continue
        if deep < DEEP:
            waiting += inside
        if key not in leave:
            out[folder] = names
    return out


class Landed:
    """What came in before and where you put it, and what you said no to."""

    def __init__(self, folder: Path) -> None:
        self.file, self.all, self.noes = folder / "landed.json", [], []
        self.all, self.noes = store.read(self.file, ([], []), lambda got: (
            [o for o in got["came"] if isinstance(o, dict) and {"path", "number", "site", "when", "to"} <= o.keys() and time.time() - o["when"] < DAYS * 86400],
            [n for n in got["noes"] if isinstance(n, dict) and {"to", "why", "times"} <= n.keys()]))

    def save(self) -> None:
        store.soon(self.file, {"came": self.all[:MOST], "noes": self.noes[-200:]}, neat=True)

    def add(self, path: str, site: str) -> dict:
        one = {"path": path, "number": os.stat(path).st_ino, "site": site, "when": time.time(), "to": ""}
        self.all = [one, *(o for o in self.all if o["path"] != path or o["to"])][:MOST]
        self.save()
        return one

    def follow(self, here: dict | None = None) -> None:
        """Where the ones that left your downloads have gone. here: the folders, to find one that went to another disk by its name."""
        changed = False
        for one in self.all:
            if one["to"] or os.path.exists(one["path"]):
                continue
            new = keep.by_number(one["path"], one["number"]) or ""
            if "\\$recycle.bin\\" in new.casefold():
                new = ""
                one["to"], changed = "-", True  # thrown away: that says nothing about a folder
            if not new and not one["to"] and here is not None:
                name = os.path.basename(one["path"])
                there = [f for f in here if os.path.exists(os.path.join(f, name))]
                new = os.path.join(there[0], name) if len(there) == 1 else ""
                if not new and time.time() - one["when"] > 7 * 86400:
                    one["to"], changed = "-", True
            if new and os.path.normcase(os.path.dirname(new)) != os.path.normcase(os.path.dirname(one["path"])):
                one["to"], changed = os.path.dirname(new), True
        if changed:
            self.save()

    def no(self, to: str, why: list, whole: bool = True) -> None:
        """Not there. whole: you said so; else you let it go by, and three times of that is a no too."""
        old = next((n for n in self.noes if n["to"] == to and set(n["why"]) == set(why)), None)
        if not old:
            self.noes.append(old := {"to": to, "why": sorted(why), "times": 0})
        old["times"] += 3 if whole else 1
        self.save()

    def refused(self, to: str, why) -> bool:
        said = [n for n in self.noes if os.path.normcase(n["to"]) == os.path.normcase(to) and n["times"] > 2]
        return any(set(why) <= set(n["why"]) for n in said) or bool(said) and set(why) <= set().union(*(n["why"] for n in said))

    def forget(self) -> None:
        self.all, self.noes = [], []
        self.save()


def belongs(name: str, site: str, here: dict, landed: Landed) -> tuple | None:
    """(folder, why in words, what it rests on), or None when he isn't sure. here: your folders, as folders() gives them."""
    mine, kind = tokens(name), keep.KIND.get(os.path.splitext(name)[1][1:].lower(), "other")
    if not here:
        return None
    named = {f: tokens(os.path.basename(f) + ".x") for f in here}
    over = {f: tokens(os.path.basename(os.path.dirname(f)) + ".x") for f in here}
    often: dict[str, int] = {}
    for f, names in here.items():
        for w in named[f] | set().union(*names):
            often[w] = often.get(w, 0) + 1
    weigh = lambda w: math.log(1 + len(here) / often.get(w, 1)) * (.5 if w in WEAK else 1.5 if w[-1].isdigit() else 1) if w in often else 0
    before = [o for o in landed.all if o["to"] and o["to"] != "-" and os.path.isdir(o["to"])]
    kind_of = lambda o: keep.KIND.get(os.path.splitext(o["path"])[1][1:].lower(), "other")
    from_site = [o for o in before if site and site != "?" and o["site"] == site]
    got = []
    for f, names in here.items():
        points, why, best = 0.0, set(), ("", 0.0)
        for w in mine:
            many = sum(w in n for n in names)
            put = sum(o["to"] == f and w in tokens(os.path.basename(o["path"])) for o in before)
            worth = weigh(w) * ((1.3 if w in named[f] else .6 if w in over[f] else 0) + (min(1, many / 3) if many > 1 else 0) + min(1.2, .6 * put))
            if worth:
                points, why = points + worth, why | {w}
                how = f"The name says {os.path.basename(f)}." if w in named[f] else f"{many} files there are like it." if many > 1 else "You put one like it there before." if put else f"The name says {os.path.basename(os.path.dirname(f))}."
                best = max(best, (how, worth), key=lambda b: b[1])
        mine_here = [o for o in from_site if o["to"] == f]
        if len(mine_here) > 1 and len(mine_here) >= .7 * len(from_site):
            same = [o for o in mine_here if kind_of(o) == kind]
            points += 2.2 if same else .8
            why.add(f"site:{site}")
            if best[1] < 2.2 and same:
                best = f"You put {len(mine_here)} others from {site} there.", 2.2
        if points:
            got.append((points, f, best[0], why))
    got.sort(key=lambda g: -g[0])
    if not got:
        return None
    rivals = [g for g in got if g[0] > got[0][0] / 1.35]
    line = sorted(rivals, key=lambda g: -len(g[1]))
    if got[0][0] < 2.0 or any(not moves.within(line[0][1], g[1]) for g in rivals):  # weak, or two that could both be it
        return None
    points, f, how, why = next((g for g in line if mine & named[g[1]]), got[0])  # folders in each other: the innermost that is called so
    return None if landed.refused(f, why) else (f, how, sorted(why))


class Watch(QThread):
    """Looks every few seconds whether something new lies in your downloads: only the time of that folder, until that changes."""
    came = pyqtSignal(object)

    def __init__(self, landed: Landed, on, where=None) -> None:
        super().__init__()
        self.landed, self.on, self.where, self.alive, self.pause = landed, on, where or (lambda: at.download_folders()), True, 4000  # asked each time, so a check can put its own folder there
        self.known, self.stamp, self.places, self.asked = {}, {}, [], 0.0
        self.tree, self.tree_at, self.coming, self.partial = None, 0.0, {}, set()

    def run(self) -> None:
        try:
            while self.alive:
                try:
                    if self.on():
                        self.look()
                    else:
                        self.known, self.stamp = {}, {}
                except Exception:
                    traceback.print_exc()
                for _ in range(self.pause // 250):
                    if self.alive:
                        self.msleep(250)
        finally:
            windows.let_go()

    def look(self) -> None:
        if not self.places or time.monotonic() - self.asked > 900:
            self.places, self.asked = self.where(), time.monotonic()
        for folder in self.places:
            try:
                now = os.stat(folder).st_mtime_ns
            except OSError:
                continue
            if self.stamp.get(folder) != now or any(os.path.dirname(p) == folder for p in self.coming):
                self.stamp[folder] = now if time.time_ns() - now > 2e9 else 0  # so fresh that more can come within the same tick of the clock: once more
                self.see(folder)

    def see(self, folder: str) -> None:
        there = {}
        with os.scandir(folder) as all_:
            for e in all_:
                if e.is_file(follow_symlinks=False):
                    info = e.stat(follow_symlinks=False)
                    there[e.path] = info.st_size, info.st_mtime_ns
        was, self.known[folder] = self.known.get(folder), set(there)
        if was is None:  # what lay there already is nothing new
            return
        self.partial |= {p for p in there if p.lower().endswith(at.PARTIAL)}
        for path in set(there) - was:
            if not path.lower().endswith((*at.PARTIAL, ".tmp", ".lnk", ".url")) and not os.path.basename(path).startswith((".", "~$")):
                self.coming[path] = None
        for path, last in list(self.coming.items()):
            if os.path.dirname(path) != folder:
                continue
            if path not in there:
                del self.coming[path]
            elif there[path] != last or not there[path][0]:
                self.coming[path] = there[path]  # still growing: once more, a moment later
            elif not moves.busy(path):
                del self.coming[path]
                self.landed_one(path)
        if was - set(there):
            self.landed.follow()

    def landed_one(self, path: str) -> None:
        site = site_of(path)
        if not site and not any(p.startswith(os.path.splitext(path)[0]) for p in self.partial):
            return  # you put it there yourself
        if self.tree is None or time.monotonic() - self.tree_at > 600:
            self.tree, self.tree_at = folders(self.roots(), lambda: not self.alive, leave=self.places), time.monotonic()
        self.landed.follow(self.tree)
        got = belongs(os.path.basename(path), site, self.tree, self.landed)
        self.landed.add(path, site)
        if got and os.path.isdir(got[0]):
            self.came.emit({"path": path, "to": got[0], "how": got[1], "why": got[2]})

    def roots(self) -> list[str]:
        """Your own folders, where you put downloads before, and the top of the disk where they come in when that isn't the one with Windows."""
        out = [p for _, p in keep.places()] + [os.path.dirname(o["to"]) for o in self.landed.all if o["to"] not in ("", "-")]
        home = os.path.splitdrive(os.environ.get("SystemRoot", "C:\\"))[0].casefold()
        out += [os.path.splitdrive(p)[0] + "\\" for p in self.places if p[1:2] == ":" and os.path.splitdrive(p)[0].casefold() != home]
        return [p for p in dict.fromkeys(out) if keep.near(p) and os.path.isdir(p)]

    def end(self) -> None:
        self.alive = False
        self.wait(3000)


class Landing(Part):
    """Part of Skills."""
    landing = None

    def watch_landing(self) -> None:
        self.landing = Watch(self.skills.landed, lambda: self.skills.likes.get("landing", True) is not False)
        self.landing.came.connect(self.landed_here)
        self.landing.start(QThread.Priority.LowPriority)

    def landed_here(self, it: dict) -> None:
        if not self.skills.clocks.can_wait(lambda: self.offer_place(it)):
            self.offer_place(it)

    def offer_place(self, it: dict) -> None:
        path, to = it["path"], it["to"]
        if not os.path.exists(path) or not os.path.isdir(to):
            return
        name = os.path.basename(path)
        said = []

        def put(m):
            said.append(1)
            m.put()
            self.skills.filing.shift([path], lambda p: to, "", order=[to])

        def no(m):
            said.append(1)
            self.skills.landed.no(to, it["why"])
            m.say("Not there, then", "I won't offer that again for files like it.", life=4)
        words = f"It looks like it belongs in {moves.place(to)}, in {moves.place(os.path.dirname(to))}. {it['how']}"
        m = self.talk.words(f"“{name[:50]}” came in", words, [(f"Put it in {moves.place(to)}"[:44], put), ("Not there", no)], life=20, pic=keep.Store.of_file(path), mood="point", seconds=1.6)
        m.passed = lambda: said or self.skills.landed.no(to, it["why"], False)
