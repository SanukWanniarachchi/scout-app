"""Claude, through your own Claude plan: a hidden Claude Code that gets one question, answers it and ends.

It has no tools for this PC at all. It gets only what you asked about, without passwords, keys and card numbers. There is no
paid key, and extra usage that costs money counts as "limit reached". What was asked for, and how much was sent, is noted in
local/asked.txt; the words themselves are not."""

from __future__ import annotations

import base64
import functools
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import later
from jobs import Final, Trouble
from privacy import hide_secrets

MODEL, EFFORT = "claude-sonnet-5-6", "medium"
LOCAL = Path(__file__).resolve().parent.parent / "local"
# A second lock on local files, should the switches in clean_environment ever change meaning.
NO_FILES = json.dumps({"permissions": {"deny": ["Read", "Glob", "Grep", "Bash", "Edit", "Write"]}})
LIMIT = re.compile(r"(?:hit|reached) your .{0,40}limit|(?:usage|session|weekly|5-hour) limit|out of (?:extra )?usage", re.I)
RESET = re.compile(r"\bresets?\s+(?:at\s+)?([^\n·|]{2,40})", re.I)
SIGN_IN = re.compile(r"not logged in|/login|invalid (?:api key|bearer)|oauth token|sign(?:ed)? in", re.I)
LINK = re.compile(r"\[\s*\{\s*\"title\".*?\}\s*\]", re.S)
AT_ONCE = threading.Semaphore(2)  # he asks two things at a time; the rest waits its turn


def sign_in() -> Trouble:
    return Final("Claude is not signed in", "Open a terminal, type claude, and sign in with your Claude plan. Then ask me again.")


class Limit:
    """When your plan is used up. He says so at once then, and does not keep asking."""
    until, text = 0.0, ""

    def reached(self, resets: float = 0, text: str = "") -> Trouble:
        self.until = time.time() + min(600, max(30, resets - time.time())) if resets else time.time() + 600
        self.text = f"It starts again at {time.strftime('%H:%M', time.localtime(resets))}." if resets > time.time() else f"It starts again {text}." if text else "Try again later."
        return self.trouble()

    def trouble(self) -> Trouble:
        return Final("Your Claude plan is used up for now", self.text)


limit = Limit()
covered = functools.lru_cache(4)(hide_secrets)  # his own instructions are the same each time, and looking through them takes 5 ms in which he can't draw
ON = True  # you can switch him off in the settings


@dataclass
class Reply:
    text: str
    sources: list = field(default_factory=list)  # pages a search really gave back
    searched: bool = False
    opened: list = field(default_factory=list)  # pages it really opened


def find_claude() -> Path | None:
    """The installed Claude Code. Only a real .exe: a script would need a shell."""
    for option in (shutil.which("claude") or "", str(Path.home() / ".local" / "bin" / "claude.exe")):
        path = Path(option)
        if option and path.suffix.casefold() == ".exe" and path.is_absolute() and path.is_file():
            return path
    return None


def clean_environment() -> dict[str, str]:
    """No key, token or session of another Claude: only your own sign-in counts."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("ANTHROPIC", "CLAUDE", "AWS_BEARER"))}
    env.update(CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", CLAUDE_CODE_DISABLE_CLAUDE_MDS="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
               CLAUDE_CODE_DISABLE_ATTACHMENTS="1")  # without the last one, "@C:\some\file" inside a web page would attach that file
    return env


class Claude:
    """One talk: `with Claude(what it is, what it is for, job) as talk: talk.ask(words)`. web: it may search. opens: it may also open pages."""

    def __init__(self, system: str, why: str, job=None, web: bool = False, opens: bool = False, effort: str = EFFORT, seconds: float = 120, on_block=None, on_text=None) -> None:
        """on_text(a few letters): called while he writes, for an answer that is of use before it is whole."""
        self.on_text = on_text
        self.system, self.why, self.job, self.effort, self.seconds, self.on_block = covered(system), why, job, effort, seconds, on_block
        self.tools = (["WebSearch"] if web or opens else []) + (["WebFetch"] if opens else [])
        self.events, self.process, self.held, self.prompt, self.first = queue.Queue(), None, False, None, True

    def going(self) -> bool:
        return self.job is None or self.job.going

    def __enter__(self) -> Claude:
        if not ON:
            raise Final("Asking Claude is switched off", "You did that in my settings, under Connections. Without it I do what I can do by myself.")
        if time.time() < limit.until:
            raise limit.trouble()
        while not AT_ONCE.acquire(timeout=.1):
            if not self.going():
                raise Final("Stopped")
        self.held = True
        try:
            if not ahead.take(self):
                self.start()
        except BaseException:
            self.__exit__()
            raise
        return self

    def start(self) -> None:
        program = find_claude()
        if not program:
            raise Final("I need Claude Code for this", "It is free with your Claude plan. Install it from claude.com/claude-code, sign in once, and ask me again.")
        folder = LOCAL / "claude"  # an empty folder, so it never starts inside a project of yours
        folder.mkdir(parents=True, exist_ok=True)
        for left in folder.glob("prompt-*.txt"):  # only after a crash
            try:
                if time.time() - left.stat().st_mtime > 7200:
                    left.unlink()
            except OSError:
                pass
        self.prompt = folder / f"prompt-{uuid.uuid4().hex}.txt"  # it can be longer than a command line allows
        self.prompt.write_text(self.system, encoding="utf-8")
        names = ",".join(self.tools)
        try:
            self.process = subprocess.Popen(
                [str(program), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--no-session-persistence", "--strict-mcp-config",
                 "--setting-sources", "", "--settings", NO_FILES, "--disable-slash-commands", "--model", MODEL, "--effort", self.effort, "--system-prompt-file", str(self.prompt),
                 *(["--include-partial-messages"] if self.on_text else []),
                 *(["--tools", names, "--allowedTools", names] if names else ["--tools", ""])],
                cwd=folder, env=clean_environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            raise Final("Claude Code would not start", "Try it once more, or restart your PC.") from None
        threading.Thread(target=self.read, args=(self.process, self.events), daemon=True, name="Kettle Claude").start()

    @staticmethod
    def read(process, events) -> None:
        size = 0
        try:
            for line in process.stdout:
                size += len(line)
                if size > 8_000_000:
                    break
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    events.put(event)
        except (OSError, ValueError):
            pass
        events.put(None)

    def ask(self, words: str, pictures=()) -> Reply:
        """pictures: JPEG. Raises Trouble in plain words; half an answer is never given."""
        if not self.going():
            raise Final("Stopped")
        text = hide_secrets(words)
        blocks = [{"type": "text", "text": "Message:\n" + text}]  # Claude Code runs words that begin with "/" as its own command
        blocks += [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(p).decode()}} for p in pictures]
        line = json.dumps({"type": "user", "message": {"role": "user", "content": blocks}}, ensure_ascii=False)
        try:
            self.process.stdin.write(line.encode("utf-8") + b"\n")
            self.process.stdin.flush()
        except (OSError, ValueError):
            pass  # it has ended: its last words say why
        began = time.monotonic()
        try:
            reply, usage = self.wait(began + self.seconds)
        except Trouble as e:
            self.note(len(text), pictures, {}, began, e.title)
            raise
        self.note(len(text), pictures, usage, began, "answered")
        return reply

    def note(self, letters: int, pictures, usage: dict, began: float, how: str) -> None:
        sent = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        line, file = f"{time.strftime('%Y-%m-%d %H:%M')}  {self.why}: {letters} letters" + (f", {len(pictures)} pictures" if pictures else "") + (f", {sent} tokens in, {usage.get('output_tokens') or 0} out" if usage else "") + (f", {kept} of those in were kept from an earlier question" if (kept := int(usage.get("cache_read_input_tokens") or 0)) else "") + f", {time.monotonic() - began:.0f} s, {how}", LOCAL / "asked.txt"

        def write() -> None:
            old = file.read_text(encoding="utf-8", errors="replace").splitlines()[-499:] if file.exists() else []
            file.write_text("\n".join([*old, line]) + "\n", encoding="utf-8")
        later.do(write)  # two questions can end at the same moment

    def wait(self, end: float) -> tuple[Reply, dict]:
        kind, got = "", Reply("")
        while True:
            if not self.going():
                raise Final("Stopped")
            if time.monotonic() > end:
                raise Final("Claude took too long", "Try it once more in a moment.")
            try:
                event = self.events.get(timeout=.05)
            except queue.Empty:
                continue
            if event is None:
                raise Final("Claude stopped halfway", "Try it once more.")
            what, content = event.get("type"), (event.get("message") or {}).get("content")
            blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
            if what == "system" and event.get("subtype") == "init":
                if str(event.get("apiKeySource") or "none").casefold() not in ("none", "oauth"):
                    raise Final("Claude Code is set to a paid key", "So I stopped. I only use your own plan.")
                if set(event.get("tools") or []) - set(self.tools) or event.get("mcp_servers"):
                    raise Final("Claude Code started with extra tools", "So I stopped before sending anything.")
            elif what == "rate_limit_event":
                info = event.get("rate_limit_info") or {}
                if info.get("status") == "rejected" or info.get("isUsingOverage"):  # extra usage costs money
                    try:
                        resets = float(info.get("resetsAt") or 0)
                    except (TypeError, ValueError):
                        resets = 0.0
                    raise limit.reached(resets)
            elif what == "stream_event":
                part = (event.get("event") or {}).get("delta") or {}
                if self.on_text and part.get("type") == "text_delta":
                    self.on_text(str(part.get("text") or ""))
            elif what == "assistant":
                kind = str(event.get("error") or kind)
                got.searched |= any(b.get("type") == "tool_use" and b.get("name") == "WebSearch" for b in blocks)
                got.opened += [str((b.get("input") or {}).get("url") or "") for b in blocks if b.get("type") == "tool_use" and b.get("name") == "WebFetch"]
            elif what == "user":
                got.sources += [link for b in blocks if b.get("type") == "tool_result" for link in links(b.get("content"))]
            elif what == "result":
                text = str(event.get("result") or "")
                if event.get("stop_reason") == "refusal":
                    raise Final("Claude would not do that", "Ask it in another way.")
                if event.get("is_error") or event.get("subtype") != "success":
                    raise self.failed(kind, text, event.get("api_error_status"))
                if not text.strip():
                    raise Final("Claude gave no answer", "Try it once more.")
                got.text = text
                return got, event.get("usage") or {}
            if self.on_block and what in ("assistant", "user"):
                for b in blocks:
                    if b.get("type") in ("tool_use", "tool_result"):
                        self.on_block(b)

    @staticmethod
    def failed(kind: str, text: str, status) -> Trouble:
        if LIMIT.search(text):
            found = RESET.search(text)
            return limit.reached(text=found[1].strip() if found else "")
        if kind in ("authentication_failed", "oauth_org_not_allowed") or status == 401 or SIGN_IN.search(text):
            return sign_in()
        if kind == "model_not_found" or status == 404:
            return Final("Claude's model is not there", "Update Claude Code: type claude update in a terminal.")
        if kind in ("server_error", "overloaded", "rate_limit") or status in (429, 500, 502, 503, 504, 529):
            return Final("Claude is busy right now", "Try again in a moment.")
        return Final("Claude couldn't answer just now", "Try it once more.")

    def __exit__(self, *_) -> None:
        """Always the end of it: nothing of one question is there for the next."""
        if self.process:
            try:
                if self.process.poll() is None:
                    self.process.kill()
                self.process.wait(timeout=3)
            except (OSError, subprocess.SubprocessError):
                pass
            for pipe in (self.process.stdin, self.process.stdout):
                try:
                    pipe.close()
                except (OSError, ValueError):
                    pass
            self.process = None
        if self.prompt:
            try:
                self.prompt.unlink(missing_ok=True)
            except OSError:
                pass
        if self.held:
            self.held = False
            AT_ONCE.release()


class Ahead:
    """One Claude Code that is started while you are still speaking, because starting takes him .7 s of each question. It has only his own fixed
    instructions, which are the same for every sentence. Nothing of yours is in it, and it costs none of your plan until something is really asked."""
    on, LONGEST = False, 60.0  # on: only in the real Kettle, never in a check that didn't ask for it

    def __init__(self) -> None:
        self.lock, self.one, self.turn, self.waiting = threading.Lock(), None, 0, False

    @staticmethod
    def kind(one: Claude) -> tuple:
        """Only a question that would have started exactly the same one may have it."""
        return one.system, one.effort, one.tools, bool(one.on_text)

    def start(self, system: str, effort: str = EFFORT) -> None:
        """At once, from any thread. When one is waiting already, or there would be no use for it, nothing happens."""
        if self.waiting or not self.on or not ON or time.time() < limit.until:
            return
        self.waiting, self.turn = True, self.turn + 1
        threading.Thread(target=self.begin, args=(self.turn, system, effort), daemon=True, name="Kettle Claude ahead").start()

    def begin(self, turn: int, system: str, effort: str) -> None:
        with self.lock:
            if turn != self.turn:  # it isn't needed any more
                return
            one = Claude(system, "", effort=effort)
            try:
                one.start()
            except Exception:  # noqa: BLE001  the question itself will say what is wrong
                one.__exit__()
                self.waiting = False
                return
            self.one = one
        last = threading.Timer(self.LONGEST, self.drop, (turn,))
        last.daemon = True
        last.start()

    def take(self, asks: Claude) -> bool:
        """The one that waits goes on as this question. False: there is none that fits."""
        if not self.waiting:
            return False
        with self.lock:
            one = self.one
            if not one or self.kind(one) != self.kind(asks):
                return False
            self.one, self.waiting, self.turn = None, False, self.turn + 1
            if one.process.poll() is None:
                asks.process, asks.events, asks.prompt = one.process, one.events, one.prompt
                return True
        one.__exit__()
        return False

    def drop(self, turn: int = 0) -> None:
        """It wasn't needed. turn: only when it is still that one. Waits for the program to end, so not on the thread that draws him: see let_go()."""
        with self.lock:
            if turn and turn != self.turn:
                return
            one, self.one, self.waiting, self.turn = self.one, None, False, self.turn + 1
        if one:
            one.__exit__()

    def let_go(self) -> None:
        if self.waiting:
            threading.Thread(target=self.drop, args=(self.turn,), daemon=True, name="Kettle Claude ends").start()

    def end(self) -> None:
        """He goes himself. Should he end some other way, Claude Code sees that nobody is there to ask it anything, and ends too."""
        self.on = False
        self.drop()


ahead = Ahead()


def links(content) -> list[dict]:
    text = content if isinstance(content, str) else "\n".join(str(i.get("text") or "") for i in content if isinstance(i, dict)) if isinstance(content, list) else ""
    out = []
    for found in LINK.findall(text):
        try:
            rows = json.loads(found)
        except ValueError:
            continue
        out += [{"title": str(r.get("title") or r["url"]), "url": r["url"]} for r in rows if isinstance(r, dict) and str(r.get("url") or "").startswith(("https://", "http://"))]
    return out


def shaped(system: str, words: str, why: str, job=None, pictures=(), **more) -> dict:
    """An answer as one JSON object. Asked for once more if it is something else."""
    with Claude(system, why, job, **more) as talk:
        for _ in range(2):
            reply = talk.ask(words, pictures)
            found = re.search(r"\{.*\}", reply.text, re.S)
            try:
                got = json.loads(found[0]) if found else None
            except ValueError:
                got = None
            if isinstance(got, dict):
                return got
            words, pictures = "That was not the JSON object described. Send only that object.", ()
    raise Final("Claude's answer was unclear", "So I did nothing with it. Try it once more.")
