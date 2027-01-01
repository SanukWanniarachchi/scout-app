"""“What went wrong here?”: an error in a terminal, a dialog, a log or on a page. What it means, which line it is about, and what to change.

He gathers it himself: the last command and what came of it, the lines of the files it names, and the log it points to. Claude explains it.
What Claude says about a line is held against the real file, and only a line that is really there is marked. He changes nothing, and he
runs nothing: a file with code is opened in a program to read it in, never by its own name, which would start it."""

from __future__ import annotations

import os
import re
import subprocess
import textwrap
from dataclasses import dataclass, replace
from pathlib import Path

import ask as claude_asks
import claude
import desk
import document
import page
import privacy
import shapes
import windows
from follow import Want
from jobs import Final, Trouble
from looks import Seen
from meant import settled
from verbs import FILE
from parts import Part

CODE = document.PLAIN - {".txt", ".md", ".csv", ".tsv", ".log", ".srt"} | {".vue", ".svelte", ".scss", ".lua", ".r", ".m", ".dart", ".scala", ".pl", ".ino", ".cc", ".hpp", ".toml", ".ini", ".cfg", ".gradle", ".cmake", ".mjs", ".cjs", ".kts"}
LOGS = {".log", ".txt", ".out", ".err", ".trace"}
BAD = re.compile(r"(?i)\b(?:\w*error|\w*exception|traceback|fatal|failed|failure|cannot|can't|can not|couldn't|could not|unable to|denied|not found|not recogni[sz]ed|no such file|undefined|unresolved|unexpected|invalid|panic(?:ked)?|segmentation fault|aborted|core dumped|crash(?:ed)?|timed out|refused|missing|stopped working|went wrong|ERR!)(?!\w)")
FINE = re.compile(r"(?i)\b(?:0|no|zero|without(?: any)?) (?:\w+ )?(?:errors?|failures?|failed)\b|\b(?:errors?|failed|failures?)\s*[:=]\s*0\b")
PROMPT = re.compile(r"^(?:\([^)\n]{1,40}\) ?)?(?:PS (?P<a>[A-Za-z]:\\[^>\n]*|[A-Za-z]:)> ?|(?P<b>[A-Za-z]:\\[^>\n]*)>|[\w.-]+@[\w.-]+(?: \w+)?[: ]\S*.{0,40}?[$#%] |[$❯➜] )")
NAME = r"(?:[A-Za-z]:[\\/]|\.{0,2}[\\/])?(?:[\w .@()+&'-]+[\\/])*[\w.@+-]+\.[A-Za-z]\w{0,6}"
PLACES = [re.compile(p, re.M) for p in (
    r'File "(?P<file>[^"\n]+)", line (?P<line>\d+)',                                       # Python
    r"(?P<file>(?:[A-Za-z]:)?[^\s:()\"'<>|]+\.[A-Za-z]\w{0,6})\((?P<line>\d+)(?:,\s*\d+)?\)",   # TypeScript, C#, MSVC, Java
    r" in (?P<file>[A-Za-z]:\\[^\n:]+):line (?P<line>\d+)",                                # .NET
    r"At (?P<file>[A-Za-z]:\\[^\n:]+):(?P<line>\d+) char:\d+",                             # PowerShell
    r"(?:^|(?<=[\s(\"'\[=]))(?P<file>(?:[A-Za-z]:[\\/])?[^\s:()\"'<>|*?]+\.[A-Za-z]\w{0,6}):(?P<line>\d+)(?::\d+)?",  # nearly all the others
    rf"(?i)in (?:file )?[\"'“]?(?P<file>{NAME})[\"'”]?,? (?:on |at )?line (?P<line>\d+)",   # PHP and people
    r"(?i)\bline (?P<line>\d+) (?:of|in) (?:file )?[\"'“]?(?P<file>[^\s\"'”]+\.[A-Za-z]\w{0,6})")]
OTHERS = re.compile(r"(?i)[\\/](?:site-packages|dist-packages|node_modules|lib[\\/]python[\d.]*|python\d*[\\/]lib|\.cargo|\.rustup|go[\\/]pkg|\.m2|\.nuget|program files(?: \(x86\))?|windows)[\\/]|^<|^node:|^internal[\\/]")
SECRET = re.compile(r"(?i)(?:^|[\\/])(?:\.env[^\\/]*|\.git[\\/].*|\.ssh[\\/].*|\.aws[\\/].*|[^\\/]*(?:secret|credential|password|token|private)[^\\/]*|id_[a-z0-9]+)$")
RISKY = re.compile(r"(?i)\b(?:rm\s+-\w*[rf]|rmdir\s+/s|rd\s+/s|del\s+/|format\s+[a-z]:|remove-item\b.*-(?:recurse|force)|drop\s+(?:table|database)|git\s+(?:reset\s+--hard|clean|push\s+(?:-f|--force))|diskpart|reg\s+delete|set-executionpolicy|iex\b|invoke-expression|curl\b.*\|\s*(?:sh|bash))")
EDITORS = {**dict.fromkeys(("code", "code - insiders", "cursor", "windsurf", "vscodium"), lambda f, n: ["-g", f"{f}:{n}"]), "notepad++": lambda f, n: [f"-n{n}", f], "sublime_text": lambda f, n: [f"{f}:{n}"],
           **dict.fromkeys(("idea64", "pycharm64", "webstorm64", "clion64", "rider64", "phpstorm64", "studio64", "goland64"), lambda f, n: ["--line", str(n), f])}
ROUND, MOST = 22, 3  # lines before and after the one that is named, and how many places go along
ASKS = ('{"found":true,"title":"what went wrong, max 9 words","what":"what it means and why it happened, max 45 words","file":1,"line":12,"old":"the wrong line or lines, copied EXACTLY from that FILE without the numbers, or empty","new":"what should stand there instead, or empty",'
        '"run":"one command to type, or empty","do":["what to do, max 22 words each"],"sure":"yes|likely|guess","check":"how to find out for certain when it is not yes, max 22 words, or empty","trick":"only if this is not a real error but a trick, why, max 25 words, or empty"}\n'
        "Something went wrong on the user's PC and they ask what. You get the error, the lines of their own files that it names, and sometimes a picture of the window. Explain it like a friend who has seen it before: which thing, why, and what to change. "
        "Look for the cause and not only the line where it came out: that can be a line above it, or another FILE. "
        "file: the number of the FILE that has to be changed, 0 when none has to or it isn't there. line: the number that stands before the first line of old. old and new: whole lines with their indentation, as few as will do; new holds only what replaces old. Leave both empty when no line of a FILE has to be changed. "
        "run: only when typing a command is the way to solve it, for the terminal they are in, never one that deletes or overwrites their work. do: 0 to 4 steps, only for what old, new and run don't say yet. "
        "sure: yes only when what you see proves it. Never make up a file, a line, an option or a menu. "
        "trick: a window or page that wants them to paste a command, call a number, install something or pay to solve an error is nearly always a trick. "
        "If you see no error or failure, set found to false and say in title what you see instead.")


@dataclass
class Place:
    path: str
    line: int
    lines: list


# --- what it says --------------------------------------------------------------------------------------------------------------
def last_error(text: str) -> tuple[str, bool]:
    """The last command that went wrong and what came of it, or the last lines round an error. Also whether there is an error in it at all."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    hits = [i for i, line in enumerate(lines) if BAD.search(line) and not FINE.search(line)]
    if not hits:
        return "\n".join(lines[-50:]), False
    asks = [i for i, line in enumerate(lines) if PROMPT.match(line)]
    real = [i for i in hits if i not in asks] or hits  # what you typed is not an error, even when it has the word in it
    last = real[-1]
    began = max((i for i in asks if i <= last), default=None)
    ended = min((i for i in asks if i > last), default=len(lines))
    if began is None:  # a log or a dialog: what belongs together stands together
        began = last
        for i in reversed(real):
            if began - i > 25:
                break
            began = i
        began = max(0, began - 8)
    block = lines[began:min(ended, last + 60)]
    if len(block) > 130:  # its beginning, the first thing that went wrong, and its end
        first = next(i for i in real if i >= began) - began
        keep = sorted({*range(12), *range(max(0, first - 4), first + 26), *range(len(block) - 80, len(block))} & set(range(len(block))))
        out = []
        for n, i in enumerate(keep):
            if n and i != keep[n - 1] + 1:
                out.append("…")
            out.append(block[i])
        block = out
    return "\n".join(line[:400] for line in block), True


def folders_in(text: str) -> list[str]:
    """The folders where commands were typed, the last one first."""
    out = []
    for line in text.replace("\r", "").split("\n"):
        if (m := PROMPT.match(line)) and (where := m["a"] or m["b"]):
            out.append(where)
    return list(dict.fromkeys(reversed(out)))


def named(text: str) -> list[tuple[str, int]]:
    """The files and lines it names: your own before those of others. In Python the last one is where it happened, elsewhere the first."""
    found = [(m.start(), m["file"].strip(), int(m["line"])) for rule in PLACES for m in rule.finditer(text)]
    found.sort(reverse="Traceback (most recent call last)" in text)
    seen = list(dict.fromkeys((f, n) for _, f, n in found if n > 0 and not f.startswith(("http:", "https:", "//", "\\\\"))))
    return [p for p in seen if not OTHERS.search(p[0])]


def find_file(name: str, folders) -> str:
    """Where that file really is. Only on this PC, and never one that holds secrets."""
    name = name.replace("/", "\\")
    if name.startswith("\\\\") or SECRET.search(name):
        return ""
    for one in [name] if re.match(r"[A-Za-z]:\\", name) else [os.path.join(f, name.removeprefix(".\\")) for f in folders if f and not f.startswith("\\\\")]:
        one = os.path.normpath(one)
        try:
            real = os.path.realpath(one)
            if os.path.isfile(one) and not real.startswith("\\\\") and not SECRET.search(real):
                return one
        except (OSError, ValueError):
            continue
    return ""


def read_places(text: str, folders) -> list[Place]:
    out, had = [], {}
    for name, line in named(text):
        path = find_file(name, folders)
        if not path or os.path.splitext(path)[1].casefold() not in CODE or os.path.getsize(path) > 3_000_000:
            continue
        if any(p.path == path and abs(p.line - line) < ROUND for p in out):
            continue
        try:
            lines = had.setdefault(path, None) or document._plain(Path(path)).replace("\r\n", "\n").split("\n")
        except (OSError, Trouble):
            continue
        had[path] = lines
        if line <= len(lines):
            out.append(Place(path, line, lines))
        if len(out) == MOST:
            break
    return out


def log_named(text: str, folders) -> str:
    """The log it points to, if it does."""
    for m in re.finditer(rf"(?i)(?P<file>{NAME})", text):
        if os.path.splitext(m["file"])[1].casefold() in (".log", ".err", ".trace") and (path := find_file(m["file"].strip(), folders)):
            return path
    return ""


def tail(path: str, most: int = 400_000) -> str:
    """The end of a file, however long it is: a log says last what went wrong last."""
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - most))
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or raw[:200].count(b"\0") > 40:
        return raw.decode("utf-16-le" if raw[:2] != b"\xfe\xff" else "utf-16", errors="replace").lstrip("\ufeff")
    return raw.decode("utf-8", errors="replace").lstrip("\ufeff")


def mine(text: str) -> str:
    """Without the name of your own folder, which is often your own name."""
    home = str(Path.home())
    return re.sub(re.escape(home).replace(r"\\", r"[\\/]+"), "~", text, flags=re.I)


def as_sent(n: int, p: Place) -> str:
    a, b = max(0, p.line - 1 - ROUND), min(len(p.lines), p.line + ROUND)
    return f"FILE {n}: {os.path.basename(p.path)}, line {p.line} is named\n" + "\n".join(f"{i + 1}  {p.lines[i][:300]}" for i in range(a, b))


def where_in(p: Place, old: str, line) -> tuple[int, int] | None:
    """Where those lines really stand in that file, the nearest to the line Claude names: (first, how many). Letter for letter, apart from what stands before and behind it."""
    want = [w.strip() for w in old.strip("\n").split("\n")]
    if not any(want):
        return None
    near = line if isinstance(line, int) and not isinstance(line, bool) else p.line
    hits = [i for i in range(len(p.lines) - len(want) + 1) if all(p.lines[i + j].strip() == w for j, w in enumerate(want))]
    return (min(hits, key=lambda i: abs(i + 1 - near)), len(want)) if hits else None


def indented(new: str, old: list) -> list[str]:
    """The new lines, as far in as the old ones were."""
    lines = textwrap.dedent(new.expandtabs(4).strip("\n")).split("\n")
    first = old[0].expandtabs(4)
    in_ = " " * (len(first) - len(first.lstrip()))
    return [in_ + line if line.strip() else "" for line in lines]


@dataclass
class Fault:
    title: str
    what: str
    path: str = ""
    at: int = 0         # the number of the first line to change
    code: list = None   # (number or nothing, its words, "", "old" or "new")
    old: str = ""       # that line as it stands there
    new: str = ""       # what to put there, ready to copy
    run: str = ""
    steps: tuple = ()
    note: str = ""
    trick: str = ""


def judged(got: dict, places: list) -> Fault:
    """What Claude said, held against the real files."""
    say = claude_asks.words
    it = Fault(say(got.get("title"), 100) or "Something went wrong", say(got.get("what"), 420), trick=say(got.get("trick"), 240))
    if it.trick:  # then nothing of it is to be followed
        return it
    n, old, new = got.get("file"), str(got.get("old") or ""), str(got.get("new") or "")
    if privacy.HIDDEN in new:
        new = ""
    if isinstance(n, int) and not isinstance(n, bool) and 0 < n <= len(places) and old.strip():
        p = places[n - 1]
        if hit := where_in(p, old, got.get("line")):
            first, many = hit
            lines = p.lines[first:first + many]
            fresh = indented(new, lines) if new.strip() else []
            if [f.strip() for f in fresh] != [o.strip() for o in lines]:
                while fresh and len(fresh) > 1 and many > 1 and fresh[-1].strip() == lines[-1].strip():  # what stays as it is
                    fresh, lines, many = fresh[:-1], lines[:-1], many - 1
                while len(fresh) > 1 and many > 1 and fresh[0].strip() == lines[0].strip():
                    fresh, lines, many, first = fresh[1:], lines[1:], many - 1, first + 1
                before = [(first, p.lines[first - 1], "")] if first and p.lines[first - 1].strip() else []
                after = [(first + many + 1, p.lines[first + many], "")] if first + many < len(p.lines) and p.lines[first + many].strip() else []
                it.path, it.at, it.old, it.new = p.path, first + 1, next((o.strip() for o in lines if o.strip()), ""), "\n".join(fresh)
                it.code = [*before, *((first + 1 + i, o, "old") for i, o in enumerate(lines[:8])), *((None, f, "new") for f in fresh[:10]), *after]
    run = " ".join(str(got.get("run") or "").split()).strip("`$ ")
    it.run = run[:300] if privacy.HIDDEN not in run else ""
    steps = got.get("do") if isinstance(got.get("do"), list) else []
    it.steps = tuple(filter(None, (say(s, 200) for s in steps[:4])))
    if new.strip() and not it.code:  # a line that isn't there can't be marked, but what he thinks is still worth something
        it.steps = (*it.steps, f"I can't find the line it is about, but it should become: {' '.join(new.split())[:160]}")
    check = say(got.get("check"), 180)
    if got.get("sure") != "yes":
        it.note = ("I think it is this, but I'm not certain." if got.get("sure") == "likely" else "This is my best guess.") + (f" {check}" if check else "")
    if it.run and RISKY.search(it.run):
        it.note = " ".join(filter(None, ("Careful: that command can delete or change things for good. Be sure before you run it.", it.note)))
    return it


def open_code(path: str, line: int) -> tuple[list[str], bool]:
    """How to open it at that line in the editor that is open, else in Notepad: (what to start, whether it goes to the line itself). Never by its own name: that would run it."""
    for hwnd in desk.all_windows():
        exe = windows.program(hwnd)
        if exe and (how := EDITORS.get(windows.short(exe))):
            return [exe, *how(path, line)], True
    return [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "notepad.exe"), path], False


class Wrong(Part):
    """Part of Skills."""

    def do_wrong(self, ask, said: str) -> None:
        def start(things):
            it = things[0] if things else None
            if it and it["kind"] == "file" and it.get("folder"):
                it = None
            if not it and not self.skills.meant.meant_front():
                return self.skills.looks.nothing_here(said)
            self.look_into(it, ask.what, said)
        if ask.on and not re.search(rf"\b(?:logs?|{FILE})\b", ask.on):  # "this error", "my script": what you see, not something to look for by that name
            ask = replace(ask, on="this")
        self.skills.meant.meant(ask, said, start)

    def look_into(self, it, what: str, said: str) -> None:
        hwnd, spot, subject = self.skills.meant.meant_front(), next(iter(self.skills.handy.places()), None), self.skills.recall.dealt()

        def work(job):
            got = seen = None
            if it and it["kind"] == "file":
                folders = [os.path.dirname(it["path"])]
                if os.path.splitext(it["path"])[1].casefold() in LOGS | CODE:
                    body = tail(it["path"])
                    seen = Seen(None, it, document.DocumentContent(text=body))
                else:
                    seen = self.skills.handy.read_things([it], job)
                    body = seen.whole
                mine_, title = True, it["name"]
            elif it and it["kind"] == "text":
                body, folders, mine_, title, seen = it["text"], [], True, "what they selected", self.skills.handy.read_things([it], job)
            else:
                got = settled(page.read(hwnd, job, point=spot, picture=True, whole=True), said)
                seen = Seen(got)
                body, title = got.chosen if len(got.chosen) > 12 else got.body or got.text, seen.title
                folders = folders_in(got.body)
                # a page from somewhere else can name any file it likes: only what runs on this PC gets one read
                mine_ = not got.url or got.url.startswith("file:") or bool(re.match(r"https?://(?:localhost|127\.0\.0\.1|\[::1\])(?:[:/]|$)", got.url))
                if got.file:
                    folders.append(os.path.dirname(got.file))
            job.tell(title[:60])
            error, sure = last_error(body)
            folders += [os.path.dirname(f) for f, _ in named(body) if re.match(r"[A-Za-z]:[\\/]", f)]
            places, more = read_places(error, folders) if mine_ else [], ""
            if mine_ and (log := log_named(error, folders)) and not (it and log == it.get("path")):
                try:
                    more = f"\n\nTHE LOG IT NAMES, {os.path.basename(log)}, its last error:\n{last_error(tail(log))[0][-5000:]}"
                except OSError:
                    pass
            pictures = []
            if got and (not sure or len(error) < 600) and (shot := page.photo(hwnd)):  # a dialog, or something that has no words for it
                pictures = [page.jpeg(shot)]
            if not error.strip() and not pictures:
                raise Trouble("I see no words in it", "Select the error, or put it in front of me, and ask again.")
            words = "\n".join(filter(None, [f"They asked: {said}" if said else "", f"What they mean: {what}" if what else "", f"Program and window: {windows.called(got.exe) if got else ''} {title}".strip(), f"\nTHE ERROR:\n{error[-9000:]}",
                                            *(f"\n{as_sent(n, p)}" for n, p in enumerate(places, 1)), more]))
            told = claude.shaped(claude_asks.RULES + ASKS, mine(words), "Say what went wrong", job, pictures, seconds=120)
            if told.get("found") is False:
                raise Final("I don't see that anything went wrong", claude_asks.words(told.get("title"), 160))
            return seen, judged(told, places), error

        def done(m, got):
            seen, fault, error = got
            answer = ". ".join(filter(None, (fault.title, fault.what, fault.old and f"Line {fault.at} of {os.path.basename(fault.path)} is now: {fault.old}. It should be: {fault.new or 'taken out'}", fault.run and f"Command: {fault.run}", *fault.steps, fault.note, fault.trick)))
            self.skills.recall.had(subject, said or "What went wrong here?", answer, seen)
            if fault.trick:
                return m.say("This is no real error", f"{fault.trick}\nDon't do what it says. Close it.", said=said, reply=True, mood="warn", seconds=3)
            shape = shapes.Mend(fault.title, fault.what, fault.code or [], f"{os.path.basename(fault.path)}, line {fault.at}" if fault.code else "", fault.run, fault.steps, fault.note)
            acts = []
            if fault.code:
                show = lambda m: self.show_line(fault, m)
                acts.append(("Show me the line", show))
                shape.pick = lambda key: show(m)
            if fault.new.strip() or fault.run:
                acts.append(("Copy", lambda m: self.skills.handy.copy(fault.new if fault.new.strip() else fault.run, m)))
            acts.append(("Ask more", lambda m: self.talk.type("", self.skills.recall.more(self.skills.recall.dealt(), lambda more: self.skills.looks.ask_here(more, more, seen, f"{answer}\n\nThe error was:\n{mine(error[-3000:])}")), "Ask more")))
            m.say(fault.title, "", acts, said=said, reply=True, shape=shape, mood="point" if fault.code else "talk", seconds=2)
            if hwnd and (quote := self.line_seen(seen, fault, error)):
                self.skills.spot.point_at(m, hwnd, {0: Want("words", quote)})
        self.jobs.go("Looking into it", work, done, said, pic=it)

    @staticmethod
    def line_seen(seen, fault: Fault, error: str) -> str:
        """What to mark in the window in front: the line to change when that is there, else the line that says what went wrong."""
        body = seen.page.body if seen and seen.page and not seen.page.pictured else ""
        if fault.old and len(fault.old) > 5 and fault.old in body:
            return fault.old
        said = [line.strip() for line in error.split("\n") if BAD.search(line) and not FINE.search(line) and not PROMPT.match(line)]
        best = next((s for s in reversed(said) if re.match(r"(?i)(?:[\w.]*(?:error|exception)|fatal|npm ERR!)\b", s)), said[-1] if said else "")
        return best[:200] if len(best) > 5 and best[:200] in body else ""

    def show_line(self, fault: Fault, m) -> None:
        """The file, opened to read, with a mark on the line. Your editor when it is open."""
        name = os.path.basename(fault.path)
        if not os.path.isfile(fault.path):
            return m.say("That file is gone", name, reply=True, mood="fail", life=6)

        def start():
            how, _ = open_code(fault.path, fault.at)
            try:
                subprocess.Popen(how, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x00000008 | 0x00000200, close_fds=True)
            except OSError as e:
                print("Could not open the editor:", repr(e), flush=True)
                self.talk.words("I couldn't open it", f"It is line {fault.at} of {name}.", reply=True, mood="fail", life=8)
        self.skills.spot.open_and_mark({"kind": "file", "name": name, "path": fault.path}, m, {0: Want("words", fault.old)} if len(fault.old) > 2 else {}, start=start)
