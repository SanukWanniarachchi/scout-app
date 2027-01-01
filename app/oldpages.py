"""Copies of public pages that he has looked at for you, so that it can tell later what was changed in them.

Only words, only on this PC, and only of pages you asked something about: terms you had checked, or a page you asked to
remember. Pages of an account, a mailbox or a local address have no public address and are never kept.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import gzip
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlencode, urlsplit

from jobs import Trouble

_PER_PAGE, _PAGES = 4, 200
_LONGEST = 400_000


@dataclass(frozen=True)
class Copy:
    text: str
    when: datetime
    title: str = ""

    @property
    def day(self) -> str:
        return f"{self.when:%d %B %Y}".lstrip("0")


def _letters(text: str) -> str:
    return "".join(c for c in text.casefold() if c.isalnum())


class KeptPages:
    def __init__(self, runtime_dir: Path) -> None:
        self.folder = runtime_dir / "kept_pages"
        self._lock = threading.Lock()

    def _file(self, address: str) -> Path:
        return self.folder / f"{hashlib.sha256(address.casefold().rstrip('/').encode()).hexdigest()[:32]}.json.gz"

    def _read(self, address: str) -> list[Copy]:
        """The oldest first. A file that can't be read is as good as none."""
        try:
            data = json.loads(gzip.decompress(self._file(address).read_bytes()))
            return [Copy(str(one["text"]), datetime.fromisoformat(one["when"]), str(one.get("title", ""))) for one in data["copies"]]
        except FileNotFoundError:
            return []
        except (OSError, EOFError, ValueError, KeyError, TypeError) as error:
            print("A kept page could not be read: ", type(error).__name__, flush=True)
            return []

    def last(self, address: str) -> Copy | None:
        with self._lock:
            copies = self._read(address) if address else []
        return copies[-1] if copies else None

    def keep(self, address: str, title: str, text: str, now: datetime | None = None) -> bool:
        """Whether there is a copy of this text now. The same text again is no new copy."""
        text = text.strip()[:_LONGEST]
        if not address or not text:
            return False
        try:
            with self._lock:
                copies = self._read(address)
                if copies and _letters(copies[-1].text) == _letters(text):
                    return True
                copies = [*copies, Copy(text, now or datetime.now(), title[:200])][-_PER_PAGE:]
                self.folder.mkdir(parents=True, exist_ok=True)
                path = self._file(address)
                fresh = path.with_suffix(".new")
                fresh.write_bytes(gzip.compress(json.dumps({
                    "address": address, "copies": [{"when": one.when.isoformat(), "title": one.title, "text": one.text} for one in copies],
                }, ensure_ascii=False).encode()))
                fresh.replace(path)
                old = sorted(self.folder.glob("*.json.gz"), key=lambda one: one.stat().st_mtime)
                for one in old[:-_PAGES]:
                    one.unlink(missing_ok=True)
            return True
        except OSError as error:
            print("A page could not be kept: ", type(error).__name__, flush=True)
            return False


# --- the Internet Archive: only after a clear yes, for it tells them the address ---
_ASK = "https://archive.org/wayback/available"
_HOSTS = frozenset({"archive.org", "web.archive.org"})
_MOST_BYTES, _WHOLE_S = 4_000_000, 25.0
_SKIPPED = frozenset({"script", "style", "noscript", "template", "svg", "head", "nav", "button", "select", "iframe"})
_BLOCKS = frozenset(
    "p div section article header footer main aside h1 h2 h3 h4 h5 h6 li ul ol dl dt dd tr td th table br hr blockquote pre form fieldset".split()
)
_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())


class _Words(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._inside: list[str] = []  # the skipped parts that are open

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIPPED and tag not in _VOID:
            self._inside.append(tag)
        if tag in _BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._inside:  # a part that was never closed ends with the one round it
            del self._inside[self._inside.index(tag):]
        if tag in _BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._inside:
            self.parts.append(re.sub(r"\s+", " ", data))


def words_of(html: str) -> str:
    """What a page says, one block to a line."""
    reader = _Words()
    reader.feed(html)
    reader.close()
    lines = (" ".join(line.split()) for line in "".join(reader.parts).split("\n"))
    return "\n".join(line for line in lines if line)


def _get(client, url: str, active: Callable[[], bool], end: float) -> tuple[bytes, str]:
    """One address of theirs, with its redirects, which must stay with them."""
    for _ in range(5):
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in _HOSTS:
            raise Trouble("The Internet Archive sent me somewhere else, so I stopped.")
        with client.stream("GET", url) as reply:
            if reply.is_redirect:
                url = str(reply.next_request.url).replace("http://", "https://", 1) if reply.next_request else ""
                continue
            if reply.status_code in {429, 503}:
                raise Trouble("The Internet Archive is busy. Try again in a few minutes.")
            reply.raise_for_status()
            data = bytearray()
            for block in reply.iter_bytes():
                data += block
                if len(data) > _MOST_BYTES or time.monotonic() > end or not active():
                    raise Trouble("That old copy took too long to come in.")
            return bytes(data), reply.encoding or "utf-8"
    raise Trouble("The Internet Archive kept sending me round, so I stopped.")


def old_copy(
    address: str, active: Callable[[], bool], *, now: datetime | None = None, transport=None,
) -> Copy:
    """The page as it was about a year ago, or as near to that as they have it. ``address``: host and path, nothing more."""
    import httpx
    now, end = now or datetime.now(), time.monotonic() + _WHOLE_S
    try:
        with httpx.Client(
            timeout=httpx.Timeout(12, connect=6), follow_redirects=False, trust_env=False, transport=transport,
            headers={"User-Agent": "Mozilla/5.0 (compatible; page-compare)"},
        ) as client:
            wanted = f"{now - timedelta(days=365):%Y%m%d}"
            data, _ = _get(client, f"{_ASK}?{urlencode({'url': address, 'timestamp': wanted})}", active, end)
            found = ((json.loads(data) or {}).get("archived_snapshots") or {}).get("closest") or {}
            stamp = str(found.get("timestamp") or "")
            if not re.fullmatch(r"\d{14}", stamp) or str(found.get("status")) != "200":
                raise Trouble("The Internet Archive has no older copy of this page.")
            # "id_": the page as it was, without their own bar on top
            page, encoding = _get(client, f"https://web.archive.org/web/{stamp}id_/https://{address}", active, end)
    except httpx.HTTPError as error:
        print("The archive did not answer: ", type(error).__name__, flush=True)
        raise Trouble("I couldn't reach the Internet Archive. Try again in a minute.") from None
    except ValueError:
        raise Trouble("The Internet Archive gave an answer I couldn't read.") from None
    try:
        text = words_of(page.decode(encoding, "replace"))
    except LookupError:
        text = words_of(page.decode("utf-8", "replace"))
    if len(text.split()) < 40:
        raise Trouble("There is an older copy, but its words can't be read.")
    return Copy(text, datetime.strptime(stamp, "%Y%m%d%H%M%S"))
