"""One certain video on YouTube: looked up on its own page of results, without a key and without signing in. Only the words you look for go there."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from urllib.parse import quote

from jobs import Trouble

RESULTS = "https://www.youtube.com/results?search_query="
BY_DATE = "&sp=CAISAhAB"  # only videos, the newest first
SMALL = frozenset("the a an of by from on in to and for with video videos song clip youtube play me please official latest newest last new one that this some his her their channel called named about".split())
NEWEST = re.compile(r"\b(?:latest|newest|most recent|last)\b", re.I)


def pieces(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold())


def read(url: str) -> str:
    ask = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    with urllib.request.urlopen(ask, timeout=8) as got:
        return got.read(6_000_000).decode("utf-8", "replace")


def videos(page: str) -> list[dict]:
    """The videos in a page of results, in its order. Empty when the page is built another way than he knows."""
    m = re.search(r"ytInitialData\s*=\s*(\{)", page)
    if not m:
        return []
    try:
        data, _ = json.JSONDecoder().raw_decode(page, m.start(1))
    except ValueError:
        return []
    out, left = [], [data]
    words = lambda it: "".join(r.get("text", "") for r in it.get("runs", [])) or it.get("simpleText", "") if isinstance(it, dict) else ""
    while left:
        one = left.pop()
        if isinstance(one, dict):
            if isinstance(it := one.get("videoRenderer"), dict) and re.fullmatch(r"[\w-]{11}", str(it.get("videoId", ""))):
                out.append({"id": it["videoId"], "title": words(it.get("title")), "channel": words(it.get("ownerText")) or words(it.get("longBylineText")), "long": words(it.get("lengthText")), "when": words(it.get("publishedTimeText"))})
                continue
            left.extend(reversed(list(one.values())))
        elif isinstance(one, list):
            left.extend(reversed(one))
    return [v for v in {v["id"]: v for v in out}.values() if v["title"]]


def fits(want: str, video: dict) -> float:
    """How many of your words are in its name or that of its channel, from 0 to 1."""
    mine, there = [w for w in dict.fromkeys(pieces(want)) if w not in SMALL], pieces(f"{video['title']} {video['channel']}")
    whole = "".join(there)
    return sum(any(t == w or len(w) > 3 and (t.startswith(w) or w.startswith(t) and len(t) > 3) for t in there) or len(w) > 4 and w in whole for w in mine) / len(mine) if mine else 0.0


def look_for(what: str, who: str = "") -> list[dict]:
    """The likeliest first, each with how well it fits."""
    want = f"{what} {who}".strip()
    url = RESULTS + quote(want, safe="") + (BY_DATE if NEWEST.search(what) else "")
    try:
        got = videos(read(url))
    except (OSError, urllib.error.URLError, ValueError) as e:
        print("YouTube did not answer:", repr(e)[:160], flush=True)
        raise Trouble("I can't reach YouTube", "It didn't answer. Is there internet?") from None
    if who:  # of that channel, when there is one
        named = [v for v in got if fits(who, {"title": "", "channel": v["channel"]}) > .5]
        got = named or got
    got = [{**v, "fits": fits(want, v)} for v in got[:20]]
    best = max((v["fits"] for v in got), default=0)
    return sorted(got, key=lambda v: v["fits"] < best - .01)[:4]


def link(video: dict) -> dict:
    return {"kind": "link", "name": video["title"][:90], "url": f"https://www.youtube.com/watch?v={video['id']}"}
