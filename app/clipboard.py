"""Opt-in quiet clipboard awareness: errors, foreign text, tables and suspicious links.

Off by default in Settings. When turned on, it only watches changes after that moment,
never modifies the clipboard, never calls Claude or the network on its own, keeps no
copied text on disk, and stays silent for private windows, password programs, excluded
clipboard formats, secrets, focus time, hidden/film states, and Kettle's own copies.
"""

from __future__ import annotations

import csv
import ctypes
import hashlib
import io
import ipaddress
import os
import re
import unicodedata
from ctypes import wintypes

from PyQt6.QtGui import QGuiApplication

import inplace
import patches
import privacy
import tables
import totable
import trap
import windows
from parts import Part
from tables import Grid

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.GetClipboardOwner.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

MAX_READ = 100_000
MAX_LINK = 2_000
MAX_ERROR = 20_000
MAX_FOREIGN = 10_000
MAX_TABLE_LINES = 2_000
CARD_LIFE = 18

EXCLUDED_SUBSTR = (
    "excludeclipboardcontent",
    "clipboard viewer ignore",
    "keepass",
    "1password",
    "bitwarden",
    "lastpass",
    "dashlane",
    "nordpass",
    "protonpass",
)
ZERO_FLAGS = ("canincludeinclipboardhistory", "canuploadtocloudclipboard")

SCRIPT_NAMES = {
    "SINHALA": "Sinhala",
    "TAMIL": "Tamil",
    "DEVANAGARI": "Devanagari",
    "BENGALI": "Bengali",
    "TELUGU": "Telugu",
    "KANNADA": "Kannada",
    "MALAYALAM": "Malayalam",
    "GUJARATI": "Gujarati",
    "GURMUKHI": "Gurmukhi",
    "ORIYA": "Oriya",
    "ARABIC": "Arabic",
    "HEBREW": "Hebrew",
    "CYRILLIC": "Cyrillic",
    "GREEK": "Greek",
    "THAI": "Thai",
    "HANGUL": "Korean",
    "HIRAGANA": "Japanese",
    "KATAKANA": "Japanese",
    "CJK": "Chinese or Japanese",
    "ARMENIAN": "Armenian",
    "GEORGIAN": "Georgian",
    "KHMER": "Khmer",
    "LAO": "Lao",
    "ETHIOPIC": "Ethiopic",
    "MYANMAR": "Burmese",
}
_JAPANESE_FAMILY = frozenset(("HIRAGANA", "KATAKANA", "CJK"))

_STOPWORDS = {
    "English": frozenset(
        "the and is are was were have has had will would could should with from that this these those not for you your "
        "they their what when where which about there here can into been".split()
    ),
    "French": frozenset(
        "le la les des une est sont dans pour avec sur pas plus vous nous mais qui que cette cet aux tout merci "
        "bonjour demain aujourd hui être avoir très aussi elle ils".split()
    ),
    "German": frozenset(
        "der die das und ist sind nicht ein eine einen einem einer für mit auf den dem von zu sich ich wir sie aber "
        "oder auch wie wird werden über können dies diese dieser morgen bitte danke".split()
    ),
    "Dutch": frozenset(
        "het een van dat op voor met zijn niet ook naar maar aan worden wordt deze dit bij uit geen nog heeft hebben "
        "kunnen morgen dank graag jullie wij de".split()
    ),
    "Spanish": frozenset(
        "el la los las un una unos unas y es son está están en para por con que del pero más como sus muy también "
        "este esta estos estas todo todos gracias hola mañana puede equipo reunión".split()
    ),
    "Portuguese": frozenset(
        "o os as um uma e é são está estão em no na dos das para por com que não mais como muito também este esta "
        "isso tudo obrigado obrigada olá amanhã você".split()
    ),
    "Italian": frozenset(
        "il lo gli le una uno e è sono di del della che non per con nel nella sul ma più come molto anche questo "
        "questa tutto grazie ciao domani possiamo".split()
    ),
}

_CODE_HINT_RE = re.compile(r"(?m)^\s*(?:def |class |import |from \S+ import |function |const |let |var |return |#include )|[{}]|=>|!=|==|;\s*$")
_WORD_RE = re.compile(r"[^\W\d_]+")
_MD_SEP_RE = re.compile(r"[\s|:+-]+")

_TRACEBACK_RE = re.compile(r"(?m)^Traceback \(most recent call last\):")
_TYPED_ERR_RE = re.compile(r"\b[A-Z][A-Za-z0-9_]*(?:Error|Exception)\s*:")
_PREFIX_ERR_RE = re.compile(r"(?im)^(?:FATAL|ERROR|ERR!|npm ERR!|fatal:|error(?:\s+[A-Z0-9-]+)?:|panic:|CRITICAL:|SEVERE:|Exception in thread\b)")
_SPECIFIC_ERR_RE = re.compile(
    r"(?i)\b(?:exit(?:ed with)? (?:code|status) [1-9]\d*|status(?: code)? [45]\d\d|segmentation fault|core dumped|"
    r"command not found|not recognized as an internal or external command|access is denied|permission denied|"
    r"connection refused|enoent|eaddrinuse|econnrefused|eacces|undefined reference|cannot read propert(?:y|ies) of)\b"
)
_LOCAL_SCAM_RE = re.compile(
    r"(?i)\b(?:seed|recovery|secret) (?:phrase|words)\b|\bprivate key\b|\bgift cards?\b|\blottery\b|\bwire transfer\b"
    r"|\byou(?:['\u2019]ve| have) won\b|\b(?:send|give|share|forward|reply with)\b[^.!?]{0,40}\b(?:password|pin|cvv|otp|code)\b"
)


def is_excluded(mime) -> bool:
    """Whether the clipboard entry carries a privacy or password-manager exclusion format."""
    if mime is None:
        return True
    try:
        formats = list(mime.formats())
    except Exception:
        return True
    for fmt in formats:
        low = fmt.casefold()
        if any(mark in low for mark in EXCLUDED_SUBSTR):
            return True
        if low in ZERO_FLAGS:
            try:
                raw = bytes(mime.data(fmt))
            except Exception:
                return True
            if raw and ((len(raw) >= 4 and int.from_bytes(raw[:4], "little") == 0) or raw == b"0"):
                return True
    return False


def _is_local_host(host: str) -> bool:
    if not host:
        return False
    low = host.casefold()
    if low == "localhost" or low.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(low)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        return False


def _preview(text: str, limit: int = 110) -> str:
    line = " ".join(text.split())
    return line if len(line) <= limit else line[: limit - 1].rstrip() + "…"


def detect_link(text: str) -> tuple | None:
    """(TrapSubject, TrapReport) when copied text holds a suspicious link, without touching the network."""
    if len(text) > MAX_LINK:
        return None
    subject = trap.build_subject(text, source_kind="clipboard")
    if not subject.url:
        return None
    if _is_local_host(trap.host_of(subject.url)) and not _LOCAL_SCAM_RE.search(text):
        return None
    signs = trap.analyze_signs(subject, [subject.url])
    if not (any(s.kind == "bad" and s.weight >= 2 for s in signs) or sum(s.weight for s in signs) >= 2):
        return None
    return subject, trap.build_report(subject, [subject.url])


def detect_error(text: str) -> str | None:
    """A short line from a real code, build or terminal error, or None."""
    if not (15 <= len(text) <= MAX_ERROR):
        return None
    import wrong

    snippet, sure = wrong.last_error(text)
    if not sure:
        return None
    has_place = any(rule.search(snippet) for rule in wrong.PLACES)
    if not (
        _TRACEBACK_RE.search(snippet)
        or _TYPED_ERR_RE.search(snippet)
        or _PREFIX_ERR_RE.search(snippet)
        or _SPECIFIC_ERR_RE.search(snippet)
        or (has_place and wrong.BAD.search(snippet) and not wrong.FINE.search(snippet))
    ):
        return None
    lines = [line.strip() for line in snippet.splitlines() if line.strip()]
    best = next(
        (
            line for line in reversed(lines)
            if _TYPED_ERR_RE.search(line) or _PREFIX_ERR_RE.search(line) or _SPECIFIC_ERR_RE.search(line)
        ),
        next((line for line in reversed(lines) if wrong.BAD.search(line) and not wrong.FINE.search(line)), lines[-1]),
    )
    return _preview(best, 110)


def parse_table(text: str) -> Grid | None:
    """A Grid when copied text is unmistakably tabular (TSV, pipe/Markdown, semicolon or strict CSV)."""
    if len(text) > MAX_READ:
        return None
    lines = [line for line in text.replace("\r", "").split("\n") if line.strip()]
    if not (2 <= len(lines) <= MAX_TABLE_LINES):
        return None

    for sign in ("\t", "|"):
        data = [line for line in lines if not (sign == "|" and _MD_SEP_RE.fullmatch(line))]
        if len(data) < 2:
            continue
        stripped = [line.strip().strip("|" if sign == "|" else "") for line in data]
        counts = [line.count(sign) for line in stripped]
        first = counts[0]
        if first >= 1 and sum(n == first for n in counts) >= 0.9 * len(counts):
            body = [[tables.bare(c) for c in line.split(sign)] for line, n in zip(stripped, counts) if n == first]
            if len(body) >= 2:
                head, rows = tables.parted(body)
                grid = Grid("", head, rows, how="cells").tidy()
                if grid.rows and grid.wide >= 2:
                    return grid

    for sign in (";", ","):
        try:
            raw_rows = [row for row in csv.reader(io.StringIO("\n".join(lines)), delimiter=sign) if any(cell.strip() for cell in row)]
        except csv.Error:
            continue
        if len(raw_rows) < 2:
            continue
        cols = len(raw_rows[0])
        if cols < 2 or (len(raw_rows) < 3 and cols < 3):
            continue
        if sum(len(row) == cols for row in raw_rows) < 0.9 * len(raw_rows):
            continue
        same = [[tables.bare(cell) for cell in row] for row in raw_rows if len(row) == cols]
        cells = [cell for row in same for cell in row]
        if not cells or max(len(cell) for cell in cells) > 80 or sum(len(cell) for cell in cells) / len(cells) > 32:
            continue
        if sign == "," and sum(row[-1].rstrip().endswith((".", "!", "?")) and len(row[-1].split()) > 3 for row in same) >= 0.5 * len(same):
            continue
        head, rows = tables.parted(same)
        grid = Grid("", head, rows, how="cells").tidy()
        if grid.rows and grid.wide >= 2:
            return grid
    return None


def detect_foreign(text: str, target_lang: str = "") -> str | None:
    """A readable label for non-English/foreign text, skipping the user's own target script or language."""
    if not text.strip() or len(text) > MAX_FOREIGN:
        return None
    target = (target_lang or "").strip().casefold()
    alpha = [c for c in text[:800] if c.isalpha()]
    if len(alpha) >= 12:
        script = patches.script(text)
        if script and script != "LATIN":
            family = _JAPANESE_FAMILY if script in _JAPANESE_FAMILY else {script}
            same = sum(unicodedata.name(c, "?").split()[0].split("-")[0] in family for c in alpha)
            if same / len(alpha) >= 0.5:
                if target and inplace.SCRIPTS.get(target) == script:
                    return None
                return SCRIPT_NAMES.get(script, "foreign")

    words = [word.casefold() for word in _WORD_RE.findall(text[:2000])]
    if len(words) < 5:
        return None
    if len(_CODE_HINT_RE.findall(text[:1000])) >= 2:
        return None
    en_hits = sum(word in _STOPWORDS["English"] for word in words)
    best_lang, best_score = "", (0, 0)
    for lang, stops in _STOPWORDS.items():
        if lang == "English":
            continue
        hits = [word for word in words if word in stops]
        distinct = len(set(hits))
        score = (len(hits), distinct)
        if distinct >= 2 and (len(words) < 10 or distinct >= 3 or len(hits) / len(words) >= 0.25) and score > best_score:
            best_lang, best_score = lang, score
    total = best_score[0]
    if not best_lang or total / len(words) < 0.2 or total < en_hits * 2 + 2:
        return None
    if target == best_lang.casefold():
        return None
    return best_lang


def classify(text: str, target_lang: str = "") -> tuple[str, object] | None:
    """Priority: suspicious link -> error -> table -> foreign text."""
    if link := detect_link(text):
        return "link", link
    if err := detect_error(text):
        return "error", err
    if grid := parse_table(text):
        return "table", grid
    if lang := detect_foreign(text, target_lang):
        return "foreign", lang
    return None


class ClipWatch(Part):
    """Part of Skills."""

    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.last_seq = 0
        self.last_digest = b""
        self.watched = False
        self.card = None

    def on(self) -> bool:
        return self.skills.likes.get("clipboard") is True

    @staticmethod
    def clip_number() -> int:
        return totable.ToTable.clip_number()

    @staticmethod
    def owner() -> tuple[int, int, str, str]:
        """(hwnd, pid, title, exe) for whoever owns the clipboard right now."""
        hwnd = int(_user32.GetClipboardOwner() or 0)
        if not hwnd:
            return 0, 0, "", ""
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        return hwnd, int(pid.value), windows.title(hwnd), windows.program(hwnd)

    def sync(self) -> None:
        """Connect or disconnect clipboard notifications to match the opt-in Settings switch."""
        board = QGuiApplication.clipboard()
        if self.on() and not self.watched:
            self.last_seq = self.clip_number()
            if hasattr(board, "dataChanged"):
                board.dataChanged.connect(self.changed)
            self.watched = True
        elif not self.on() and self.watched:
            self.end()

    def end(self) -> None:
        if self.watched:
            board = QGuiApplication.clipboard()
            if hasattr(board, "dataChanged"):
                try:
                    board.dataChanged.disconnect(self.changed)
                except (TypeError, RuntimeError):
                    pass
            self.watched = False
        self.last_digest = b""
        if self.card and self.card.out:
            self.card.put()
        self.card = None

    def changed(self) -> None:
        if not self.on():
            return
        seq = self.clip_number()
        if seq == self.last_seq:
            return
        self.last_seq = seq

        front = self.skills.in_front()
        if front and windows.private(windows.title(front), windows.program(front)):
            return
        owner_hwnd, owner_pid, owner_title, owner_exe = self.owner()
        if owner_pid and owner_pid == os.getpid():
            return
        if owner_hwnd and windows.private(owner_title, owner_exe):
            return
        if self.skills.clocks.focused or self.talk.state or self.talk.panel.on or self.him.home or self.him.absent:
            return

        mime = QGuiApplication.clipboard().mimeData()
        if is_excluded(mime) or not mime.hasText():
            return
        text = mime.text()
        if mime.hasUrls() and not text.strip().startswith(("http://", "https://")):
            return
        if not text or not text.strip() or len(text) > MAX_READ:
            return
        if privacy.secrets_in(text):
            return

        digest = hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=16).digest()
        if digest == self.last_digest:
            return
        hit = classify(text, self.skills.likes.get("language", ""))
        if not hit:
            return
        self.last_digest = digest
        self.offer(hit[0], hit[1], text, seq)

    def _clear(self, m) -> None:
        if self.card is m:
            self.card = None

    def offer(self, kind: str, detail, text: str, seq: int) -> None:
        if self.card and self.card.out and not self.card.reply:
            self.card.put()

        if kind == "link":
            subject, report = detail
            title = "Careful with that link" if report.level == "trap" else "Unsure about that link"
            shown = [s.say for s in report.signs if s.kind != "good"][:2] or [trap.host_of(subject.url) or subject.url]
            body = "\n".join(f"• {line}" for line in shown)
            acts = [("Check it", lambda m: self.skills.guards.check_text(text)), ("Not now", lambda m: m.put())]
            mood = "warn"
        elif kind == "error":
            title = "Looks like an error"
            body = detail
            acts = [
                ("Explain it", lambda m: self.skills.wrong.look_into({"kind": "text", "name": "what you copied", "text": text}, "", "What went wrong here?")),
                ("Not now", lambda m: m.put()),
            ]
            mood = "point"
        elif kind == "table":
            grid = detail
            n_rows, n_cols = len(grid.rows), grid.wide
            title = f"A table ({n_rows} row{'s' if n_rows != 1 else ''}, {n_cols} column{'s' if n_cols != 1 else ''})"
            preview_row = grid.head or grid.rows[0]
            body = _preview(" · ".join(c for c in preview_row if c), 96)

            def open_table(m):
                taken = totable.Taken(grid, 0, "text", clip=seq)
                self.skills.totable.taken = taken
                self.skills.totable.table_card(m, taken, "")

            acts = [("Open as table", open_table), ("Not now", lambda m: m.put())]
            mood = "present"
        else:
            lang = detail
            target = self.skills.likes.get("language") or "English"
            title = f"Copied {lang} text"
            body = f"{_preview(text, 90)}\nTranslate into {target}?"
            acts = [("Translate", lambda m: self.skills.handy.on_text("translate", text, m, "", target)), ("Not now", lambda m: m.put())]
            mood = "read"

        m = self.talk.words(title, body, acts, life=CARD_LIFE, reply=False, mood=mood, seconds=1.4)
        self.card = m
        m.passed = lambda m=m: self._clear(m)
