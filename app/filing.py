"""Your files in their place: moving, copying and sorting them, making folders, and what keeps a file from moving.

He shows what goes where before he moves more than a few, and whenever something isn't simple: a name that is taken, a file that leaves
your cloud. Nothing is overwritten. All of one sentence is one step for "undo that", also when he was stopped halfway.
To sort by subject Claude gets the names of the files and never what is in them."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import time
from dataclasses import dataclass
from pathlib import Path

import apps
import ask as claude_asks
import at
import blocking
import claude
import desk
import files as files_
import find
import keep
import meant as meant_
import mind
import moves
import pc
import privacy
import selection
import shapes
import windows
from jobs import Final, Trouble
from parts import Part

SHOWN, MANY = 3, 2000  # up to so many he moves without showing them first; and the most in one go
KINDS = {"pdf": "PDFs", "doc": "Documents", "img": "Pictures", "sheet": "Spreadsheets", "csv": "Spreadsheets", "slides": "Presentations", "zip": "Archives", "film": "Videos", "sound": "Audio", "code": "Code", "program": "Programs", "other": "Other files"}
ALSO = {"PDFs": "pdf", "Documents": "docs word documents", "Pictures": "images photos pics", "Spreadsheets": "excel sheets", "Presentations": "slides powerpoint", "Archives": "zips zip compressed", "Videos": "movies films", "Audio": "music sounds songs", "Programs": "installers setups apps", "Code": "scripts source", "Other files": "other misc"}
KIND_ALL = frozenset(find.KINDS)
PROGRAMS = {"exe", "msi", "msix", "appx", "bat", "cmd"}
PROJECT = {".git", "package.json", "pyproject.toml", "requirements.txt", "cargo.toml", "pom.xml", "build.gradle", "makefile", "cmakelists.txt", ".vscode", ".idea", "gemfile", "go.mod"}
PARTS_OF = {"conda-meta", "pyvenv.cfg", "common7"}


def of_a_program(names: set) -> bool:
    """An installed program lies in that folder: nothing of yours. names: all that is in it, in small letters."""
    parts = sum(n.endswith(".dll") for n in names)
    return bool(names & PARTS_OF or {"bin", "lib"} <= names or parts > 1 or parts and any(n.endswith(".exe") for n in names) or any(re.fullmatch(r"unins\w*(?:[- ].*)?\.exe", n) for n in names))


HERE = re.compile(r"^(?:in )?(?:here|this folder|the folder in front|this one|current folder|the current folder)$", re.I)
THERE = re.compile(r"^(?:it|there|in there|that|that folder|the (?:new )?folder|that new folder)$", re.I)
ALL = re.compile(r"\b(?:all|every|everything|each|any)\b", re.I)
GROUPS = ('{"folders":[{"name":"the name of the folder","files":[1,4]}],"left":[3]}\n'
          "You sort files into folders, going by their names only. HOW says what the user wants. FOLDERS are the ones that are there already: use one of those, with its name letter for letter, whenever a file fits in it. Make a new folder only for two or more files that belong together, "
          "with a short plain name in the style of the ones that are there. At most 12 folders. A file whose name doesn't say where it belongs goes in left: never guess. Every number stands in exactly one place.")


@dataclass
class Put:
    """One file and where it goes."""
    old: str
    new: str
    why: str = ""     # what is special about it, in a few words
    off: bool = False  # not chosen until you say so


def guarded(path: str) -> str:
    """Why he keeps his hands off it, or ""."""
    path = os.path.abspath(path)
    if os.path.dirname(path) == path:
        return "That is a whole drive"
    for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        if os.environ.get(name) and moves.within(path, os.environ[name]):
            return "That belongs to Windows or a program"
    home = str(Path.home())
    if any(os.path.normcase(path) == os.path.normcase(p) for p in (home, *(p for _, p in keep.places()))) or moves.within(path, os.path.join(home, "AppData")) and not moves.within(path, os.environ.get("TEMP", "?")):
        return "Windows needs that folder where it is"
    try:
        if os.lstat(moves.deep(path)).st_file_attributes & stat.FILE_ATTRIBUTE_SYSTEM:
            return "That belongs to Windows"
    except OSError:
        pass
    return ""


def lying_in(folder: str, wish: find.Wish | None = None, folders: bool = False) -> list[str]:
    """What lies right in that folder and fits: no hidden ones, no shortcuts, nothing that is still coming in."""
    out = []
    try:
        with os.scandir(folder) as all_:
            for e in all_:
                name = e.name.casefold()
                info = e.stat(follow_symlinks=False)
                if e.name.startswith((".", "~$")) or name.endswith((*at.PARTIAL, *meant_.SHORTCUT)) or info.st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM):
                    continue
                if e.is_dir():
                    if folders and not (wish and wish.kinds) and (not wish or not wish.words or find.fits(e.name, "", wish.words)):
                        out.append(e.path)
                    continue
                if wish and (wish.kinds and kind_of(e.path) not in wish.kinds or wish.words and not find.fits(e.name, "", wish.words) or not wish.since <= max(info.st_mtime, info.st_birthtime) < wish.until):
                    continue
                out.append(e.path)
    except OSError:
        raise Trouble(f"I can't look into {moves.place(folder)}", "It is not there any more, or closed to me.") from None
    return sorted(out, key=lambda p: natural(os.path.basename(p)))


def natural(name: str) -> list:
    """Lesson 2 comes before lesson 10."""
    return [(0, int(w), "") if w.isdigit() else (1, 0, w) for w in re.findall(r"\d+|\D+", name.casefold())]


def kind_of(path: str) -> str:
    end = files_.end_of(path)
    return "program" if end in PROGRAMS else keep.KIND.get(end, "other")


def alike(a: str, b: str, most: int = 60_000_000) -> bool:
    """The same words in both files."""
    try:
        if os.path.isdir(a) or os.path.isdir(b) or os.path.getsize(a) != os.path.getsize(b) or os.path.getsize(a) > most:
            return False
        one, two = hashlib.blake2b(), hashlib.blake2b()
        for path, sum_ in ((a, one), (b, two)):
            with open(path, "rb") as f:
                while part := f.read(1 << 20):
                    sum_.update(part)
        return one.digest() == two.digest()
    except OSError:
        return False


def planned(all_: list[str], folder_of, copy: bool = False) -> tuple[list[Put], list[tuple]]:
    """Where each goes, with a free name for all of them, and those that stay: (path, why). folder_of(path): its new folder."""
    out, stay, taken = [], [], set()
    for path in all_:
        path = os.path.abspath(path)
        folder, name = folder_of(path), os.path.basename(path)
        if not copy and (why := guarded(path)):
            stay.append((path, why))
            continue
        if os.path.isdir(path) and moves.within(folder, path):
            stay.append((path, "A folder can't go into itself"))
            continue
        if os.path.normcase(os.path.dirname(path)) == os.path.normcase(os.path.abspath(folder)) and not copy:
            stay.append((path, "It is there already"))
            continue
        want = os.path.join(folder, name)
        new = moves.free_name(want, taken)
        one = Put(path, new)
        if new != want:
            same = alike(path, want)
            one.why, one.off = ("the same file is there already", True) if same else ("that name is taken there", False)
        taken.add(new)
        out.append(one)
    return out, stay


def type_name(path: str) -> str:
    return "Folders" if os.path.isdir(path) else KINDS[kind_of(path)]


def when_of(path: str) -> time.struct_time:
    there = os.stat(path)
    return time.localtime(min(there.st_mtime, there.st_birthtime))  # a copy is younger than what it is a copy of


def by_rule(how: str):
    """The name of the folder for a file, for the ways he knows himself. None: that takes reading."""
    how = how.casefold()
    if re.search(r"\b(?:types?|kinds?|formats?|extensions?|endings?|sorts?)\b", how):
        return type_name
    if re.search(r"\byears?\b", how) and "month" not in how:
        return lambda p: time.strftime("%Y", when_of(p))
    if re.search(r"\b(?:months?|dates?|when|age|time)\b", how):
        return lambda p: time.strftime("%Y-%m %B", when_of(p))
    if re.search(r"\bdays?\b", how):
        return lambda p: time.strftime("%Y-%m-%d", when_of(p))
    if re.search(r"\b(?:letters?|alphabet\w*|names?|a to z)\b", how):
        return lambda p: os.path.basename(p)[:1].upper() if os.path.basename(p)[:1].isalpha() else "0-9"
    return None


def there_already(name: str, inside: list[str]) -> str:
    """A folder that is there and stands for the same: Images for Pictures."""
    known = {d.casefold(): d for d in inside}
    for one in (name, *ALSO.get(name, "").split()):
        if one.casefold() in known:
            return known[one.casefold()]
    return name


class Filing(Part):
    """Part of Skills."""

    # --- which files -------------------------------------------------------------------------------------------------------------
    def those(self, ask, said: str, then, whole: bool = False, folders: bool = True) -> None:
        """then(paths, the folder they are in). whole: with nothing selected it is about all that lies in the folder in front.
        Something selected that is no file, such as the Recycle Bin, is never taken for one, and never another file in its place."""
        if self.skills.recall.is_gone(ask.things, said):
            return
        left: list = []
        snap, words, things = self.skills.meant.snap(), " ".join(filter(None, (ask.on, ask.look))), ask.things

        def work(job):
            here = self.skills.meant.look_round(snap, job)
            near = here.near
            wish = self.wished(words)
            if things:
                left[:] = [i for i in things if selection.apart(i)]
            if left and len(left) == len(things):
                return [], near
            if things and (given := [i for i in things if isinstance(i, dict) and i.get("path") and not selection.apart(i)]):
                if len(given) == 1 and given[0].get("folder") and (whole or ask.look):
                    return self.all_in(given[0]["path"], wish if ask.look else None, folders and not whole)
                paths = [meant_.itself(i)["path"] for i in given]
                if len(paths) >= 12 and {os.path.normcase(p) for p in paths} <= {os.path.normcase(meant_.itself(i)["path"]) for i in here.selected}:
                    paths, left[:] = self.all_selected(here)  # Claude only saw the first of them
                return paths, os.path.dirname(paths[0])
            chosen, odd = self.all_selected(here)
            place, rest = self.said_place(words, near, job)
            wish = self.wished(rest)
            if chosen and not place and not re.search(r"\b(?:all|every|everything|folder|desktop)\b", words, re.I):
                fit = [p for p in chosen if not wish.kinds or kind_of(p) in wish.kinds]
                left[:] = odd
                return fit or chosen, os.path.dirname(chosen[0])
            if odd and not chosen and not place and (not words.strip() or meant_.SELECTED.search(words) or not (wish.kinds or wish.words or wish.since or ALL.search(words))):
                left[:] = odd
                return [], near
            described = bool(wish.kinds and meant_.MANY.search(words) or wish.since) or ALL.search(words)
            if whole or place or described:
                if not (place or near) and here.hwnd:
                    raise Trouble("Which folder do you mean?", "Open it in File Explorer, or name it.")
                return self.all_in(place or near or at.desktop_folder(), wish if described or wish.kinds else None, folders and not whole)
            got = meant_.choose(words, here, True, True)
            if isinstance(got, meant_.Which) and not got and wish.words:  # named, and not here
                hit = mind.lying(words, near)
                got = [hit] if hit else find.likely(words, most=4, stop=lambda: not job.going)
                if not got:
                    raise Trouble(f"I can't find {' '.join(words.split())[:60]}", "Not in my bag, not on your screen, and not in your own folders.")
                got = got if len(got) == 1 else meant_.Which(got)
            if isinstance(got, meant_.Which):
                return got, near
            return [meant_.itself(i)["path"] for i in got], near

        def done(_, got):
            all_, near = got
            if left and not all_:
                return self.skills.meant.cannot(left, said)
            if left:
                self.skills.meant.left_out(left)
            if isinstance(all_, meant_.Which) and all_:
                return self.skills.meant.which(all_, lambda things: then([meant_.itself(i)["path"] for i in things], near), said)
            if not all_:
                return self.skills.handy.ask_for("Which files do you mean?", "Select them and say it again, or drop them on me together.", lambda items: then([i["path"] for i in items if i.get("path")], near), said)
            then(all_, near)
        self.jobs.go("", work, done, said, quiet=True)

    @staticmethod
    def all_selected(here) -> tuple[list[str], list]:
        """The paths of all that is selected, and what is selected but is no file."""
        if here.count > MANY:
            raise Final(f"That are {here.count} things", f"I take up to {MANY} in one go. Select a part of them.")
        all_ = meant_.Meant.every_one(here)
        return [meant_.itself(i)["path"] for i in all_ if meant_.is_file(i)], [i for i in all_ if selection.apart(i)]

    @staticmethod
    def all_in(folder: str, wish, folders: bool) -> tuple:
        got = lying_in(folder, wish, folders)
        if not got:
            raise Trouble(f"I see nothing like that in {moves.place(folder)}" if wish and (wish.words or wish.kinds or wish.since) else f"There are no loose files in {moves.place(folder)}", "I only look right in that folder, not deeper.")
        if len(got) > MANY:
            raise Final(f"That are {len(got)} files", f"I move up to {MANY} in one go. Name a part of them.")
        return got, folder

    @staticmethod
    def wished(words: str) -> find.Wish:
        """What they must be like. Only words that say something about a file count."""
        wish = find.wish(words)
        wish.words = frozenset(wish.words - meant_.SMALL - (KIND_ALL if wish.kinds else frozenset()) - {"folder", "folders", "directory", "loose", "stuff", "mess", "everything", "front", "open", "of", "which", "those"})
        return wish

    def said_place(self, words: str, near: str, job) -> tuple[str, str]:
        """The folder that is named as the place where they are, "the PDFs in my downloads", and the words without it."""
        if m := re.search(r"\b(?:in |from )?(?:here|this folder|the folder in front)\b", words, re.I):
            return near, words.replace(m[0], " ")
        text = words.strip(" .,!?")
        m = re.search(r"\b(?:in|on|from|inside) (?:my |the )?(.+?)(?: folder| directory)?$", text, re.I) or re.fullmatch(r"(?:my |the )?(.+?)(?: folder)?", text, re.I)
        if not m or m[1].casefold() in ("this", "that", "it", "these", "those", "them", "files", "everything", "screen", "window"):
            return "", words
        rest = text[:m.start()]
        if m[1].casefold() in find.PLACES:
            return next((p for n, p in keep.places() if n == find.PLACES[m[1].casefold()]), ""), rest
        if not re.search(r"\b(?:in|from|inside|folder|directory)\b", text, re.I):
            return "", words
        got = self.folders_of(m[1], near, lambda: not job.going)
        return (got[0], rest) if len(got) == 1 else ("", words)

    # --- which folder -------------------------------------------------------------------------------------------------------------
    def folders_of(self, name: str, near: str = "", stop=lambda: False) -> list[str]:
        """The folders you can mean by that name, the nearest first. One: that is it."""
        text = " ".join(name.strip(" .,!?\"“”").split())
        bare = re.sub(r"^(?:in(?:to)? |to )?(?:the |my |our )?|(?: folder| directory)$", "", text, flags=re.I)
        if os.path.isabs(text) and os.path.isdir(text):
            return [text]
        if HERE.match(text) and near:
            return [near]
        if mine := self.talk.memory.names.get(bare.casefold()):
            now = keep.check(mine) if mine.get("folder") else {}
            if mine.get("folder") and now.get("state") != "lost":
                return [now.get("path", mine["path"])]
        if bare.casefold() in find.PLACES:
            return [p for n, p in keep.places() if n == find.PLACES[bare.casefold()]][:1]
        if (disk := apps.drive(text)) and disk.get("path"):
            return [disk["path"]]
        roots = [near] if near else []
        if part := apps.inside(text):
            bare, roots = re.sub(r"^(?:the|my) |(?: folder)$", "", part[0], flags=re.I), [part[1]]
        elif m := re.fullmatch(r"(.+?) (?:in|on|inside|under) (?:my |the )?(.+)", bare, re.I):
            if len(over := self.folders_of(m[2], near, stop)) == 1:
                bare, roots = re.sub(r" folder$", "", m[1], flags=re.I), over
        want = find.pieces(bare)
        if not want:
            return []
        if near and find.same_name(os.path.basename(near.rstrip("\\")), bare):
            return [near]
        exact, part_ = [], []
        only = bool(roots) and roots != [near]
        for root, seconds, deepest in [(r, 2, 3) for r in roots] + ([] if only else [(p, 1, 3) for _, p in keep.places()] + [(f"{d['letter']}:\\", 1, 1) for d in apps.drives()]):
            for hit in apps.within(f"{bare} folder", root, stop, seconds, deepest):
                path = os.path.normpath(hit["id"])
                if os.path.isdir(path) and path not in exact and path not in part_:
                    (exact if find.same_name(hit["name"], bare) else part_).append(path)
            if exact and root == near:  # the one in front of you is the one you mean
                break
        return exact or part_

    def goes_to(self, name: str, files: list, near: str, said: str, then, new: bool = False) -> None:
        """then(folder): the one you mean by that name. One that isn't there he offers to make."""
        new = new or bool(re.match(r"^(?:in(?:to)? )?(?:a |the )?new folder\b", name.strip(), re.I)) and bool(re.search(r"\bfolder \S", name, re.I))
        last = self.talk.this if self.talk.this and self.talk.this.get("folder") else None
        if last and THERE.match(name.strip(" .!?")):
            return then(last["path"])
        bare = re.sub(r"^(?:a |the |my )?(?:new )?(?:folder )?(?:called |named )?|(?: folder)$", "", name.strip(" .,!?\"“”"), flags=re.I) or name
        base = near or (os.path.dirname(files[0]) if files else at.desktop_folder())

        def made(where):
            path = os.path.join(where, keep.clean(bare))
            then(path)
        if new:
            return made(base)

        def done(_, got):
            label = lambda p: f"{moves.place(p)}, in {moves.place(os.path.dirname(p))}"
            if len(got) == 1 and (find.same_name(moves.place(got[0]), bare) or got[0] == near or os.path.isabs(name) or not find.pieces(bare) or bare.casefold() in find.PLACES or self.talk.memory.names.get(bare.casefold())):
                return then(got[0])
            make = [(f"New folder “{bare[:22]}”", lambda: made(base))]
            if got:
                return self.skills.reach.choose_one("Which folder?", "" if len(got) < 4 else f"{len(got)} fit that.", [*((label(p)[:44], lambda p=p: then(p)) for p in got[:3]), *(make if not any(find.same_name(moves.place(p), bare) for p in got) else [])], said)
            docs = next((p for n, p in keep.places() if n == "Documents"), "")
            ways = [(f"Make it in {moves.place(base)}"[:44], lambda: made(base))] + ([("Make it in Documents", lambda: made(docs))] if docs and os.path.normcase(docs) != os.path.normcase(base) else [])
            self.skills.reach.choose_one(f"I see no folder “{bare[:40]}”", "Not here, not in your own folders and not on top of a drive. Shall I make it?", ways, said, more=[("Leave it", lambda m: m.put())])
        self.jobs.go("", lambda job: self.folders_of(name, near, lambda: not job.going), done, said, quiet=True)

    # --- moving and copying ---------------------------------------------------------------------------------------------------------
    def do_move(self, ask, said: str) -> None:
        """what: the folder. who: new for one that has to be made, copy when the old ones stay."""
        how = ask.who.casefold()
        copy = "copy" in how or bool(self.skills.rule and re.match(r"(?:\W*\w+){0,3}?\W*\bcop(?:y|ies)\b", said, re.I))

        def go(all_, near):
            if not ask.what.strip():
                return self.talk.type("", lambda words: self.goes_to(words, all_, near, said, there), "Into which folder?")

            def there(folder):
                self.shift(all_, lambda p: folder, said, copy, [folder])
            self.goes_to(ask.what, all_, near, said, there, "new" in how)
        self.those(ask, said, go)

    def shift(self, all_: list, folder_of, said: str, copy: bool = False, order: list | None = None, title: str = "", m=None, show: bool = False) -> None:
        """Works out what goes where, shows it when there is something to see, and does it."""
        def work(job):
            plan, stay = planned(all_, folder_of, copy)
            if not plan:
                why = stay[0][1] if stay else "There is nothing to move"
                raise Final(why if len(stay) < 2 else f"All {len(stay)} stay where they are", "" if len(stay) < 2 and why.startswith("There") else (f"“{os.path.basename(stay[0][0])[:60]}” stays where it is." if len(stay) < 2 else f"{why}."))
            over = [p for p in plan if copy or moves.disk_of(p.old) != moves.disk_of(os.path.dirname(p.new))]
            size = sum(moves.weight(p.old) for p in over)
            if over and size > (free := moves.room_on(os.path.dirname(over[0].new)) - 50_000_000):
                raise Final("That doesn't fit there", f"It takes {files_.size(size)}, and there is {files_.size(max(0, free))} left on that disk. I moved nothing.")
            leaves = [] if copy else [p for p in plan if (c := moves.cloud_of(p.old)) and not moves.within(p.new, c)]
            far = [p for p in over if any(map(moves.in_cloud, moves.files_in(p.old)[:200]))]
            return plan, stay, leaves, far, size

        def done(m_, got):
            plan, stay, leaves, far, size = got
            word = "Copy" if copy else "Move"
            notes = [f"{len(leaves)} of them leave your cloud folder, so they go from your other devices too." if len(leaves) > 1 else "It leaves your cloud folder, so it goes from your other devices too." if leaves else "",
                     "Windows has to fetch what is only in the cloud first." if far else "", f"That is {files_.size(size)} to another disk." if size > 2_000_000_000 else "",
                     f"{len(stay)} stay: {stay[0][1][:1].lower() + stay[0][1][1:]}." if stay else ""]
            clash = [p for p in plan if p.why]
            go = lambda these: self.carry_all(these, said, copy)
            if not show and len(plan) == 1 and not leaves:
                one = plan[0]
                if not clash:
                    return go(plan)
                name, new = os.path.basename(one.old), os.path.basename(one.new)
                text = "It holds exactly the same." if one.off else f"Yours is of {self.day(one.old)}, that one of {self.day(os.path.join(os.path.dirname(one.new), name))}. I never write over one."
                return self.skills.reach.ask_first(f"There is a “{name[:44]}” in {moves.place(os.path.dirname(one.new))[:30]} already", text, f"Keep both, as {new}"[:44], lambda: go(plan), said)
            if not show and len(plan) <= SHOWN and not clash and not leaves:
                return go(plan)
            if not show and len(plan) == 1:
                return self.skills.reach.ask_first(f"{word} “{os.path.basename(plan[0].old)[:44]}” to {moves.place(os.path.dirname(plan[0].new))[:30]}?", "\n".join(filter(None, [*notes, clash and f"There is one of that name already, so this one becomes {os.path.basename(plan[0].new)}."])), f"{word} it", lambda: go(plan), said)
            self.show_plan(title or (f"{word} {'these ' + str(len(plan)) if len(plan) > 1 else 'this'}?"), plan, "\n".join(filter(None, notes)), f"{word} them" if len(plan) > 1 else f"{word} it", go, said, order)
        self.jobs.go("", work, done, said, m, quiet=True)

    @staticmethod
    def day(path: str) -> str:
        try:
            day = time.localtime(os.stat(path).st_mtime)
        except OSError:
            return "another day"
        return f"{day.tm_mday} {time.strftime('%B %Y', day)}"

    def show_plan(self, title: str, plan: list[Put], note: str, yes_: str, go, said: str, order: list | None = None) -> None:
        """What goes where, before it goes. You take out what you don't want."""
        folders = list(dict.fromkeys([*(order or []), *(os.path.dirname(p.new) for p in plan)]))
        folders = [f for f in folders if any(os.path.dirname(p.new) == f for p in plan)]
        plan = sorted(plan, key=lambda p: folders.index(os.path.dirname(p.new)))
        n = [sum(os.path.dirname(p.new) == f for p in plan) for f in folders]
        heads = [(moves.place(f), f"{'new, ' if not os.path.isdir(f) else ''}{k} file{'s' * (k != 1)}" if len(folders) > 1 else f"{'a new folder ' if not os.path.isdir(f) else ''}in {moves.place(os.path.dirname(f))}") for f, k in zip(folders, n)]
        rows = [(folders.index(os.path.dirname(p.new)), os.path.basename(p.old), os.path.basename(p.new) if os.path.basename(p.new) != os.path.basename(p.old) else "", p.why) for p in plan]
        said_ = lambda one: f"{len(one.on)} of {len(plan)} file{'s' * (len(plan) != 1)}" + (f", into {len({rows[i][0] for i in one.on})} folders" if len(folders) > 1 else "")
        shape = shapes.Choose(title, rows, heads, note, said_, off=[i for i, p in enumerate(plan) if p.off])

        def yes():
            these = [plan[i] for i in shape.on]
            if not these:
                return self.talk.words("You chose none of them", "So they stay where they are.", said=said, reply=True, life=6, mood="present")
            go(these)
        self.skills.reach.ask_first(title, "", yes_, yes, said, shape=shape)

    def carry_all(self, plan: list[Put], said: str, copy: bool = False, named: bool = False) -> None:
        """Does it, one after the other. What has gone is written down at once, so it can go back whatever happens."""
        folders = list(dict.fromkeys(os.path.dirname(p.new) for p in plan))
        there = moves.place(folders[0]) if len(folders) == 1 else f"{len(folders)} folders"
        n, name = len(plan), os.path.basename(plan[0].old)
        what = f"the new name{'s' * (n > 1)} of {name[:40] if n == 1 else f'{n} files'}" if named else f"{'copying' if copy else 'moving'} {name[:40] if n == 1 else f'{n} files'} to {there}"
        data = {"made": [], "folders": []} if copy else {"moves": [], "folders": []}
        undo = self.skills.undo.undoable(what, kind="made" if copy else "files", data=data)
        entry = self.skills.undos.all[0]
        self.skills.undos.busy.add(entry["id"])

        def work(job):
            try:
                return carry(job)
            finally:
                self.skills.undos.busy.discard(entry["id"])

        def carry(job):
            stuck, went = [], []
            going = lambda: job.going and not job.halted
            for i, one in enumerate(plan):
                if not going():
                    break
                job.tell(f"{i + 1} of {n}: {os.path.basename(one.old)[:60]}" if n > 1 else "")
                try:
                    data["folders"] += moves.new_folder(os.path.dirname(one.new))
                    last = [0.0]

                    def part(x, i=i, one=one):
                        if x - last[0] > .05:
                            last[0] = x
                            job.tell(f"{f'{i + 1} of {n}: ' if n > 1 else ''}{os.path.basename(one.old)[:50]}, {x:.0%}")
                    if copy:
                        moves.twin(one.old, one.new, going, part)
                        data["made"].append([one.new, moves.mark(one.new)])
                    else:
                        moves.carry(one.old, one.new, going, part)
                        data["moves"].append([one.old, one.new, os.stat(moves.deep(one.new)).st_ino])
                    went.append(one)
                except moves.Stuck as e:
                    if e.why == "part":  # it is there, and something of the old one stayed
                        went.append(one)
                        data["moves"].append([one.old, one.new, 0]) if not copy else None
                    stuck.append((e, blocking.holders(e.path) if e.why == moves.OPEN and os.path.exists(e.path) else [], one))
                    if e.why in (moves.FULL, moves.STOPPED):
                        break
                self.skills.undos.save()
            if not went:
                moves.drop_folders(data["folders"])
            left = [p for p in plan if p not in went and not any(p is s[2] for s in stuck)]
            return went, stuck, left

        def done(m, got):
            went, stuck, left = got
            if not went:
                self.skills.undos.drop(entry)
            if went and not copy:
                self.skills.handy.moved_all([(one.old, one.new) for one in went])
            self.tell_moved(m, went, stuck, left, there, folders, undo, said, copy, named)
        big = not named and (n > 12 or any(os.path.isdir(p.old) for p in plan) or copy and n > 3 or any(moves.disk_of(p.old) != moves.disk_of(os.path.dirname(p.new)) for p in plan[:1])) or n > 60
        title = "Giving them their names" if named else f"{'Copying' if copy else 'Moving'} {f'“{name[:40]}”' if n == 1 else f'{n} files'}"
        self.jobs.go(title if big else "", work, done, said, quiet=not big, soft=big)

    def tell_moved(self, m, went: list, stuck: list, left: list, there: str, folders: list, undo: tuple, said: str, copy: bool, named: bool = False) -> None:
        why = "\n".join(dict.fromkeys(f"• {moves.in_words(e, list(dict.fromkeys(h.name for h in who)))}." for e, who, _ in stuck))
        halted = any(e.why == moves.STOPPED for e, _, _ in stuck) or left and not stuck
        rest = [one for _, _, one in stuck if one not in went] + left
        again = [("Try again" if stuck and not halted else "Go on", lambda m: (m.put(), self.carry_all(rest, said, copy, named)))] if rest else []
        held = next(((e, h) for e, who, _ in stuck for h in who if self.can_close(h)), None)
        ask = [(f"Ask {held[1].name} to close"[:44], lambda m: self.let_go_of(held[0].path, held[1], m, lambda: self.carry_all(rest, said, copy, named)))] if held else []
        if not went:
            title = "They keep their names" if named else "Nothing moved" if len(rest) > 1 else "I couldn't copy it" if copy else "I couldn't move it"
            return self.skills.reach.show(m, title, why or "You stopped it.", [*ask, *again], said, reply=True, mood="fail")
        items = [keep.Store.of_file(p.new) for p in went]
        self.talk.this, self.skills.steps.made_last = items[0], items
        if self.skills.steps.now_step:
            self.skills.steps.now_step[1].seen = f"{len(went)} {'copied' if copy else 'moved'} to {there}"
        new = os.path.basename(went[0].new)
        title = f"“{new[:44]}” is in {there[:30]} now" if len(went) == 1 else f"{len(went)} files are in {there[:34]} now"
        if named and len(went) > 1:
            title = f"{len(went)} files have new names"
        elif named:
            title = f"It is “{new[:50]}” now"
        text = (f"It was {os.path.basename(went[0].old)}." if len(went) == 1 and new != os.path.basename(went[0].old) else "") + ("\nThe old ones stay where they were." if copy and len(went) > 1 else "")
        if rest or stuck:
            text += f"\n{'You stopped it. ' if halted else ''}{'Not renamed' if named else 'Not moved'}: {len(rest)}." * bool(rest) + (f"\n{why}" if why and not halted else "")
        show = [("Show it" if len(went) == 1 else "Show them", lambda m: self.talk.folder_of(items[0], m))]
        self.skills.reach.show(m, title, text.strip(), [undo, *ask, *again, *show], said, reply=True, pic=items[0] if len(items) == 1 else None, mood="warn" if rest else "done", life=0 if rest else 12, seconds=1.6)

    # --- sorting ------------------------------------------------------------------------------------------------------------------------
    def do_sort(self, ask, said: str) -> None:
        """what: by what. Nothing said: he asks. Always shown first."""
        def go(all_, near):
            base = os.path.commonpath([os.path.dirname(p) for p in all_]) if len({os.path.splitdrive(p)[0].casefold() for p in all_}) == 1 else os.path.dirname(all_[0])
            loose = [p for p in all_ if not os.path.isdir(p)]
            if not loose:
                return self.talk.words("Those are all folders", "I sort files. Select the files, or open the folder they are in.", said=said, reply=True, mood="fail", life=8)
            try:
                project = {e.name.casefold() for e in os.scandir(base)} & PROJECT
            except OSError:
                project = set()
            if project:
                return self.skills.reach.ask_first(f"{moves.place(base)} looks like a project", f"There is a {sorted(project)[0]} in it. Programs that use these files won't find them after sorting.", "Sort them anyway", lambda: self.sort_by(ask.what, loose, base, said), said)
            self.sort_by(ask.what, loose, base, said)
        self.those(ask, said, go, whole=True)

    def sort_by(self, how: str, all_: list, base: str, said: str) -> None:
        if not how.strip():
            ways = [("By type", "type"), ("By month", "month"), ("By subject", "subject")]
            return self.skills.reach.choose_one(f"Sort {len(all_)} files by what?", "By subject, Claude reads their names, not what is in them.", [(n, lambda w=w: self.sort_by(w, all_, base, said)) for n, w in ways], said)
        rule = by_rule(how)

        def work(job):
            inside = [e.name for e in os.scandir(base) if e.is_dir() and not e.name.startswith(".")]
            if rule:
                return {p: there_already(rule(p), inside) for p in all_}
            return self.by_subject(how, all_, inside, job)

        def done(m, got):
            if m:
                m.put()
            if not got:
                return self.talk.words("Their names don't say where they belong", "I changed nothing. Try by type or by month.", said=said, reply=True, mood="present", life=9)
            order = [os.path.join(base, n) for n in sorted(set(got.values()), key=lambda n: (n == "Other files", natural(n)))]
            left = len(all_) - len(got)
            self.shift(list(got), lambda p: os.path.join(base, got[os.path.join(os.path.dirname(p), os.path.basename(p))]), said, order=order, title=f"Sort {len(got)} files?" + (f" {left} stay" if left else ""), show=True)
        all_ = [os.path.abspath(p) for p in all_]
        self.jobs.go("" if rule else "Working out where they belong", work, done, said, quiet=bool(rule))

    @staticmethod
    def by_subject(how: str, all_: list, inside: list, job) -> dict:
        if len(all_) > 400:
            raise Final(f"{len(all_)} files are too many to read", "I do up to 400 by subject. By type or by month there is no such end.")
        names = "\n".join(f"{n} {privacy.hide_secrets(os.path.basename(p))}" for n, p in enumerate(all_, 1))
        got = claude.shaped(claude_asks.RULES + GROUPS, f"HOW: {how}\nFOLDERS: {', '.join(inside[:80]) or '(none)'}\nFILES:\n{names}", "Sort files", job, effort="low", seconds=90)
        out = {}
        for one in got.get("folders") if isinstance(got.get("folders"), list) else []:
            name = keep.clean(str(one.get("name") or "")) if isinstance(one, dict) else ""
            for n in one.get("files") or [] if name else []:
                if isinstance(n, int) and 0 < n <= len(all_) and all_[n - 1] not in out:
                    out[all_[n - 1]] = there_already(name, inside)
        return out

    # --- a new folder ----------------------------------------------------------------------------------------------------------------------
    def do_newfolder(self, ask, said: str) -> None:
        """what: its name, several with | between them. who: where; else the folder in front, else the desktop."""
        names = [keep.clean(n) for n in ask.what.split("|") if n.strip(" .\"“”")][:60]
        if not names:
            return self.talk.type("", lambda words: self.do_newfolder(type(ask)("newfolder", words, who=ask.who, things=ask.things), said), "What shall it be called?")
        given = next((i["path"] for i in ask.things or [] if isinstance(i, dict) and i.get("folder")), "")
        snap = self.skills.meant.snap()

        def work(job):
            near = self.skills.meant.look_round(snap, job).near
            base = given
            if not base and ask.who.strip():
                got = self.folders_of(ask.who, near, lambda: not job.going)
                if not got:
                    raise Trouble(f"I see no folder “{ask.who[:40]}”", "So I don't know where to put the new one.")
                base = got[0]
            base = base or near or at.desktop_folder()
            if not base:
                raise Trouble("I don't know where to make it", "Open the folder it belongs in, or name it.")
            if why := guarded(os.path.join(base, "x")):
                raise Final(why, "I make nothing there.")
            made, there = [], []
            for name in names:
                try:
                    got = moves.new_folder(os.path.join(base, name))
                except moves.Stuck as e:
                    moves.drop_folders(made)
                    raise Final("I couldn't make it", f"{moves.in_words(e)}.") from None
                made += got
                there += [] if got else [name]
            return base, made, there

        def done(_, got):
            base, made, there = got
            first = keep.Store.of_file(made[0] if made else os.path.join(base, names[0]))
            self.talk.this, self.skills.steps.made_last = first, [first]
            open_ = ("Open it", lambda m: self.talk.open(first, m))
            if not made:
                return self.talk.words(f"“{names[0][:44]}” is there already" if len(names) == 1 else "They are all there already", f"In {moves.place(base)}.", [open_], said=said, reply=True, pic=first, mood="present", life=9)
            undo = self.skills.undo.undoable(f"making {'the folder ' + names[0][:40] if len(made) == 1 else f'{len(made)} folders'}", kind="files", data={"moves": [], "folders": made})
            if self.skills.steps.now_step:
                self.skills.steps.now_step[1].seen = f"Made in {moves.place(base)}: {', '.join(os.path.basename(p) for p in made[:12])}"
            self.talk.words(f"“{names[0][:44]}” is made" if len(made) == 1 else f"{len(made)} folders are made", f"In {moves.place(base)}." + (f" There already: {', '.join(there[:5])}." if there else ""), [undo, open_] if len(made) == 1 else [undo, ("Show them", lambda m: self.talk.folder_of(first, m))], said=said, reply=True, pic=first, mood="done", life=10, seconds=1.4)
        self.jobs.go("", work, done, said, quiet=True)

    # --- what has it open (62) ----------------------------------------------------------------------------------------------------------------
    @staticmethod
    def can_close(one) -> bool:
        """A program with windows of its own, that isn't Windows or himself."""
        return one.kind in (1, 2) and bool(one.exe) and one.pid != os.getpid() and not pc.guarded(windows.short(one.exe), one.name)

    def do_blocking(self, ask, said: str) -> None:
        self.skills.handy.the_files(ask, said, lambda items: self.blocked(items[0], said))

    def blocked(self, it: dict, said: str = "", m=None, then=None) -> None:
        path, name = it["path"], it["name"]

        def work(job):
            if not os.path.lexists(path):
                raise Final(f"“{name[:50]}” is not there any more")
            try:
                return blocking.holders(path), moves.busy(path), moves.in_cloud(path), guarded(path)
            except OSError as e:
                raise Trouble("Windows can't tell me now", str(e)) from None

        def done(m, got):
            who, busy, cloud, own = got
            again = ("Look again", lambda m: self.blocked(it, said, m, then))
            if not who:
                shut = next((n for h in desk.all_windows() if name.casefold() in (n := windows.title(h)).casefold() or os.path.splitext(name)[0].casefold() in n.casefold() and len(name) > 6), "")
                title = f"No program holds “{name[:44]}”" if not busy or busy == moves.OPEN else f"Windows itself keeps “{name[:40]}” shut"
                text = f"{own}." if own else "It is only in the cloud, so it can take a moment or need the internet." if cloud else "You may not have the right to change it. An administrator can." if busy == moves.DENIED else f"It is open in “{shut[:60]}”, but that one doesn't hold on to it." if shut else "You can move, rename or delete it now."
                return self.skills.reach.show(m, title, text, [again], said, reply=True, pic=it, mood="found", seconds=1.6)
            names = list(dict.fromkeys(h.name for h in who))
            can = list({h.name: h for h in who if self.can_close(h)}.values())
            title = f"{names[0]} has “{name[:44]}” open" if len(names) == 1 else f"{len(names)} programs have “{name[:36]}” open"
            text = "" if len(names) == 1 else f"{', '.join(names[:5])}."
            if not can:
                text += "\nThat is a part of Windows. File Explorer lets go when you choose another file or close its preview." if any(windows.short(h.exe) == "explorer" for h in who) else "\nIt has no window, so I can't ask it to close. It may be done with it in a moment."
            self.skills.reach.show(m, title, text.strip(), [*((f"Ask {h.name} to close"[:44], lambda m, h=h: self.let_go_of(path, h, m, then)) for h in can[:2]), again], said, reply=True, pic=it, mood="found", seconds=1.6)
        self.jobs.go("", work, lambda _, got: done(m, got), said, quiet=True)

    def let_go_of(self, path: str, one, m, then=None) -> None:
        """Asks that program to close: only the window with this file when it has more of them. As its own X does it, never by force."""
        name = os.path.basename(path)

        def work(job):
            mine = [h for h in desk.all_windows() if windows.program(h) and os.path.normcase(windows.program(h)) == os.path.normcase(one.exe)]
            words = os.path.splitext(name)[0].casefold()
            its = [h for h in mine if words in windows.title(h).casefold()]
            asks = its or mine
            if not asks:
                raise Final(f"{one.name} has no window I can close", "End it yourself, if you know what it is doing.")
            if not any([desk.close(h) for h in asks]):
                raise Final("Windows doesn't let me close it", "It may run as administrator.")
            end = time.monotonic() + 12
            while job.going and time.monotonic() < end:
                time.sleep(.25)
                try:
                    if not any(h.pid == one.pid for h in blocking.holders(path)):
                        return True
                except OSError:
                    pass
            return False

        def done(m, free):
            if free and then:
                m.put()
                return then()
            again = [("Look again", lambda m: self.blocked(keep.Store.of_file(path), "", m, then))]
            m.say(f"“{name[:44]}” is free now" if free else f"{one.name} still has it open", "" if free else "It may ask you about work you didn't save. Answer it there.", [] if free else again, reply=True, life=7 if free else 0, mood="done" if free else "present", seconds=1.4)
        self.jobs.go(f"Asking {one.name} to close", work, done, "", m)
