"""Many files at once: names from the title inside them (64), and the same file more than once (65).

Both are shown before anything happens, you take out what you don't want, and both are one step for "undo that". What is there twice is
compared byte for byte, and goes to the Recycle Bin only after your yes."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import time

import ask as claude_asks
import claude
import document
import files as files_
import filing
import keep
import landing
import moves
import privacy
import selection
import shapes
import titles
from jobs import Trouble
from parts import Part

NAMES = ('{"names":{"1":"the new name","2":""}}\n'
         "You give files a new name. HOW says how the user wants them. Of each file you get its number, its name now and the beginning of what is in it. Give every number a name without its ending, short and plain, at most 12 words, in the language of the file, all in the same style. "
         "Use only what stands there: never invent a title, a name or a date. Leave a name empty when the file doesn't say enough.")
BY_TITLE = re.compile(r"^(?:by |after |with |from )?(?:the(?:ir)? |its )?(?:own |real )?(?:titles?|headings?|headers?)(?: (?:that (?:is|are)|which (?:is|are)))?(?: (?:in|inside|of)(?: (?:them|it|the files?|each(?: file)?|every file))?)?$", re.I)
LEAST = 1  # bytes: an empty file is no copy of another


def numbered(how: str) -> str:
    """"Holiday 1, Holiday 2 and so on": the word before the number."""
    m = re.fullmatch(r"(?:as |like |to )?[\"“]?(.+?)[\"”]? ?(?:0*1\b.*|(?:and|with|plus) (?:a )?numbers?.*|numbered.*)", how.strip(), re.I)
    return m[1].strip(" ,\"“”") if m else ""


def copies(roots: list, job, seconds: float = 90, only=None) -> tuple[list[list[str]], bool]:
    """Files with the same content, those that take most room first, and whether all was looked at. A file that is only in the cloud is left alone."""
    by_size, until, whole, waiting, seen = {}, time.monotonic() + seconds, True, [(r, 0) for r in roots], set()
    going = lambda: job.going and time.monotonic() < until

    def take(path, info):
        if info.st_size >= LEAST and not info.st_file_attributes & (moves.CLOUDY | stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_HIDDEN):
            by_size.setdefault(info.st_size, []).append((path, info))
    for path in only or []:
        if os.path.isfile(path):
            take(path, os.stat(path))
    while waiting:
        if not going():
            whole = False
            break
        folder, deep = waiting.pop()
        key = os.path.normcase(folder)
        if key in seen:
            continue
        seen.add(key)
        job.tell(f"Looking in {moves.place(folder)[:50]}")
        try:
            with os.scandir(folder) as all_:
                here = [e for e in all_ if not e.name.startswith((".", "~$", "$"))]
            names = {e.name.casefold() for e in here}
            if deep and (names & filing.PROJECT or filing.of_a_program(names)) or os.path.isdir(os.path.join(folder, ".git")):
                continue  # what a program has twice it needs twice
            for e in here:
                if e.is_dir(follow_symlinks=False):
                    if not e.is_junction() and e.name.casefold() not in landing.SKIP and not e.name.casefold().startswith("program files"):
                        waiting.append((e.path, deep + 1))
                elif e.is_file(follow_symlinks=False) and not e.name.lower().endswith((*filing.at.PARTIAL, ".lnk", ".url", ".ini")):
                    take(e.path, os.stat(e.path, follow_symlinks=False))
        except OSError:
            continue
    same, groups = {}, []
    for size, all_ in sorted(((s, a) for s, a in by_size.items() if len(a) > 1), key=lambda g: -g[0] * (len(g[1]) - 1)):
        for path, info in {i.st_ino: (p, i) for p, i in all_}.values():  # two names of one file take no room twice
            if not going():
                whole = False
                break
            if start := look(path, 65536, job):
                same.setdefault((size, start), []).append(path)
        for key in [k for k in same if k[0] == size]:
            paths = same.pop(key)
            if len(paths) < 2:
                continue
            if size <= 65536:
                groups.append(paths)
                continue
            full: dict = {}
            for path in paths:
                job.tell(f"Comparing {os.path.basename(path)[:50]}")
                if sum_ := look(path, 0, job, going):
                    full.setdefault(sum_, []).append(path)
                elif not going():
                    whole = False
            groups += [p for p in full.values() if len(p) > 1]
        if not whole:
            break
    return groups, whole


def look(path: str, most: int, job, going=None) -> bytes:
    """The sum of what is in it, or of its beginning. b"": it could not be read, or it took too long."""
    sum_ = hashlib.blake2b(digest_size=20)
    try:
        with open(moves.deep(path), "rb") as f:
            if most:
                sum_.update(f.read(most))
            else:
                while part := f.read(1 << 20):
                    if not (going or (lambda: job.going))():
                        return b""
                    sum_.update(part)
    except OSError:
        return b""
    return sum_.digest()


def stays(paths: list[str]) -> str:
    """Which one he would keep: one with a place of its own before one in Downloads, without "copy" in its name, the oldest."""
    def poor(path):
        name, folder = os.path.splitext(os.path.basename(path))[0], os.path.basename(os.path.dirname(path)).casefold()
        try:
            info = os.stat(path)
            when = min(info.st_mtime, info.st_birthtime)
        except OSError:
            when = float("inf")
        return bool(re.search(r"\(\d+\)$|\bcop(?:y|ie)\b|- copy|_copy|^copy of", name, re.I)), folder in ("downloads", "desktop", "temp"), when, len(path)
    return min(paths, key=poor)


class Tidying(Part):
    """Part of Skills."""

    # --- names for many files (64) ------------------------------------------------------------------------------------------------
    def do_names(self, ask, said: str) -> None:
        """what: by what. Nothing said: the title inside them."""
        def go(all_, near):
            loose = [os.path.abspath(p) for p in all_ if not os.path.isdir(p) and not filing.guarded(p)]
            if not loose:
                return self.talk.words("Those are folders", "I give names to files.", said=said, reply=True, mood="fail", life=8)
            self.name_all(loose, ask.what.strip(" .!?"), said)
        self.skills.filing.those(ask, said, go, whole=True)

    def name_all(self, all_: list, how: str, said: str, given: dict | None = None) -> None:
        """given: names that are there already, from the time before."""
        by_title = not how or bool(BY_TITLE.match(how))
        word = "" if by_title else numbered(how)
        if not by_title and not word and len(all_) > 60:
            return self.talk.words(f"{len(all_)} files are too many to read", "For names in your own way Claude reads the beginning of each. Take up to 60.", said=said, reply=True, mood="fail", life=10)

        def work(job):
            names, bad = dict(given or {}), []
            if word:
                wide = max(len(str(len(all_))), 1)
                return {p: f"{word} {n:0{wide}}" for n, p in enumerate(all_, 1)}, bad
            if by_title:
                for n, path in enumerate(all_, 1):
                    if not job.going:
                        break
                    if path in names:
                        continue
                    job.tell(f"{n} of {len(all_)}: {os.path.basename(path)[:50]}")
                    try:
                        if moves.in_cloud(path):
                            raise Trouble("only in the cloud")
                        names[path] = titles.title(path)
                    except (Trouble, OSError):
                        names[path] = ""
                return names, bad
            return self.names_by_claude(how, all_, job), bad

        def done(m, got):
            m.put() if m else None
            self.show_names(all_, {p: titles.as_name(n) for p, n in got[0].items() if n}, by_title, said)
        slow = by_title and len(all_) > 6 or not by_title and not word
        self.jobs.go("Reading their titles" if by_title else "Thinking of names", work, done, said, quiet=not slow)

    @staticmethod
    def names_by_claude(how: str, all_: list, job) -> dict:
        parts = []
        for n, path in enumerate(all_, 1):
            job.tell(f"{n} of {len(all_)}: {os.path.basename(path)[:50]}")
            try:
                words = "" if moves.in_cloud(path) else document.read_document(path, lambda: job.going).text
            except (Trouble, OSError):
                words = ""
            try:
                info = os.stat(path)
            except OSError:  # it went away meanwhile: the others still get their names
                continue
            day = time.strftime("%Y-%m-%d", time.localtime(min(info.st_mtime, info.st_birthtime)))
            parts.append(f"{n}. {privacy.hide_secrets(os.path.basename(path))} (of {day}): {' '.join(privacy.hide_secrets(words[:1200]).split())[:600] or '(no words in it)'}")
        got = claude.shaped(claude_asks.RULES + NAMES, f"HOW: {how}\nFILES:\n" + "\n".join(parts), "Names for files", job, effort="low", seconds=90)
        names = got.get("names") if isinstance(got.get("names"), dict) else {}
        return {p: str(names.get(str(n)) or "")[:140] for n, p in enumerate(all_, 1)}

    def show_names(self, all_: list, names: dict, by_title: bool, said: str) -> None:
        plan, taken, same, none = [], set(), 0, [p for p in all_ if not names.get(p)]
        for path in all_:
            if not (name := names.get(path)):
                continue
            end = os.path.splitext(path)[1]
            name = name[:-len(end)] if end and name.casefold().endswith(end.casefold()) else name
            want = os.path.join(os.path.dirname(path), name + end)
            if os.path.normcase(want) == os.path.normcase(path):
                same += 1
                continue
            new = moves.free_name(want, taken)
            taken.add(new)
            plan.append(filing.Put(path, new, "that name is taken" if new != want else ""))
        ask_claude = [(f"Ask Claude about {'it' if len(none) == 1 else f'the {len(none)}'}", lambda m: (m.put(), self.name_all(none, "by the title or, when it has none, what it is about", said)))] if none and by_title and len(none) <= 60 and self.skills.likes.get("claude", True) is not False else []
        if not plan:
            title = "They have their titles as names already" if same and not none else "I found no title in them" if len(all_) > 1 else "I found no title in it"
            return self.talk.words(title, "" if not none else "Pictures and scans have none, and some files never say what they are.", ask_claude if none else [], said=said, reply=True, mood="present", life=0 if ask_claude and none else 9)
        note = "\n".join(filter(None, (f"{len(none)} {'have' if len(none) > 1 else 'has'} no title I can find, so {'they keep their names' if len(none) > 1 else 'it keeps its name'}." if none else "", f"{same} {'have' if same > 1 else 'has'} that name already." if same else "")))
        shape = shapes.Choose(f"New names for {len(plan)} files?" if len(plan) > 1 else "A new name for it?", [(0, os.path.basename(p.old), os.path.basename(p.new), p.why) for p in plan], [("", "")], note, lambda one: f"{len(one.on)} of {len(plan)} get a new name")

        def yes():
            these = [plan[i] for i in shape.on]
            if not these:
                return self.talk.words("You chose none of them", "So they keep their names.", said=said, reply=True, life=6, mood="present")
            self.skills.filing.carry_all(these, said, named=True)
        self.skills.reach.ask_first(shape.title, "", "Rename them" if len(plan) > 1 else "Rename it", yes, said, shape=shape, more=ask_claude)

    # --- the same file more than once (65) --------------------------------------------------------------------------------------------
    def do_copies(self, ask, said: str) -> None:
        snap, words, things = self.skills.meant.snap(), " ".join(filter(None, (ask.on, ask.look, ask.what))), ask.things

        def work(job):
            here = self.skills.meant.look_round(snap, job)
            near = here.near
            given = [i["path"] for i in things or [] if isinstance(i, dict) and i.get("path") and not selection.apart(i)] or self.skills.filing.all_selected(here)[0]
            place, _ = self.skills.filing.said_place(words, near, job)
            all_mine = bool(re.search(r"\b(?:pc|computer|laptop|everywhere|all my (?:files|folders|documents))\b", words, re.I))
            only = [p for p in given if not os.path.isdir(p)]
            if place or all_mine or not given or len(only) < 2 and not any(map(os.path.isdir, given)):
                roots = [place] if place else [p for _, p in keep.places()] if all_mine or not near else [near]
                only = []
            else:
                roots = [p for p in given if os.path.isdir(p)]
            groups, whole = copies(roots, job, only=only)
            return groups, whole, " and ".join(moves.place(r) for r in roots[:2]) if len(roots) < 3 and roots else "your own folders" if roots else "these files"

        def done(m, got):
            groups, whole, where = got
            if not groups:
                return m.say("Nothing is there twice", f"I compared what is in the files, not only their names, in {where}." + ("" if whole else " I did not get through all of it."), life=12, said=said, reply=True, mood="done")
            m.put()
            self.show_copies(groups, whole, where, said)
        self.jobs.go("Looking for the same file twice", work, done, said)

    def show_copies(self, groups: list, whole: bool, where: str, said: str) -> None:
        most, sizes = groups[:60], []
        rows, heads, stay = [], [], {}
        for g, paths in enumerate(most):
            keeps, size = stays(paths), files_.size_of(paths)
            sizes.append(size)
            heads.append((os.path.basename(keeps), f"{len(paths)} times, {files_.size(size)} each"))
            for path in sorted(paths, key=lambda p: p != keeps):
                if path == keeps:
                    stay[g] = len(rows)
                rows.append((g, f"{moves.place(os.path.dirname(path))}, in {moves.place(os.path.dirname(os.path.dirname(path)))}" if os.path.dirname(os.path.dirname(path)) != os.path.dirname(path) else moves.place(os.path.dirname(path)),
                             "", f"{os.path.basename(path)}, {self.skills.filing.day(path)}"))
        flat = [p for g, paths in enumerate(most) for p in sorted(paths, key=lambda p, g=g: p != stays(most[g]))]
        marks = {p: moves.mark(p) for p in flat}
        line = lambda one: f"{len(one.on)} cop{'y goes' if len(one.on) == 1 else 'ies go'}, {files_.size(sum(sizes[rows[i][0]] for i in one.on))} free"
        note = "\n".join(filter(None, (f"The {len(most)} that take most room, of {len(groups)}." if len(groups) > len(most) else "", "" if whole else "I did not get through all of it.", "Click another one to keep that, or a name to keep all of it.")))
        shape = shapes.Choose(f"{len(groups)} file{'s are' if len(groups) > 1 else ' is'} there more than once", rows, heads, note, line, single=True, stays=stay)

        def yes():
            goes = [(flat[i], flat[shape.stays[rows[i][0]]]) for i in shape.on]
            if not goes:
                return self.talk.words("Then they all stay", said=said, reply=True, life=5, mood="present")
            self.bin_copies(goes, marks, said)
        self.skills.reach.ask_first(shape.title, "", "To the Recycle Bin", yes, said, no_="Keep them all", shape=shape)

    def bin_copies(self, goes: list, marks: dict, said: str) -> None:
        """goes: (what goes, the one that stays)."""
        n, data = len(goes), {"went": []}
        undo = self.skills.undo.undoable(f"throwing away {os.path.basename(goes[0][0])[:40] if n == 1 else f'{n} copies'}", kind="bin", data=data)
        entry = self.skills.undos.all[0]
        self.skills.undos.busy.add(entry["id"])

        def work(job):
            stuck, freed = [], 0
            try:
                for i, (path, stay) in enumerate(goes):
                    if not job.going or job.halted:
                        break
                    job.tell(f"{i + 1} of {n}: {os.path.basename(path)[:60]}" if n > 1 else "")
                    try:
                        if any(not os.path.exists(p) or moves.mark(p) != marks[p] for p in (path, stay)):
                            stuck.append((moves.Stuck("changed", path), None))
                            continue
                        lies = moves.recycle(path)
                        data["went"].append([path, lies])
                        freed += marks[path][0]
                    except moves.Stuck as e:
                        stuck.append((e, filing.blocking.who(e.path) if e.why == moves.OPEN else None))
                    except OSError:
                        stuck.append((moves.Stuck(moves.GONE, path), None))
                    self.skills.undos.save()
            finally:
                self.skills.undos.busy.discard(entry["id"])
            return stuck, freed

        def done(m, got):
            stuck, freed = got
            went, why = len(data["went"]), "\n".join(dict.fromkeys(f"• {self.skills.undo.why_stuck(e, who)}." for e, who in stuck))
            if not went:
                self.skills.undos.drop(entry)
                return self.skills.reach.show(m, "Nothing went into the Recycle Bin", why, [], said, reply=True, mood="fail", life=14)
            self.skills.reach.show(m, f"{went} cop{'y is' if went == 1 else 'ies are'} in the Recycle Bin", f"{files_.size(freed)} is free when you empty it. One of each is still in its place." + (f"\nNot these:\n{why}" if stuck else ""), [undo], said, reply=True, mood="warn" if stuck else "done", life=0 if stuck else 14, seconds=1.6)
        self.jobs.go("Putting them in the Recycle Bin" if n > 4 else "", work, done, said, quiet=n < 5, soft=n > 4)
