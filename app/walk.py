"""“Walk me through this”: a diagram, a formula, a chart, a table or some code, part by part. The light from his eyes lies on the part he talks about.

Claude says in one go what the parts are and about where they are in the picture. Where exactly is found here: words of a text by the text
itself, and in a picture by the words that Windows reads there and by the lines round it. When two of those are right, Claude has seen
the picture as it is, and its other places count too. If not, a part without words gets a wider light, and the card says that it is about there. Going from part to part costs nothing any more."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, replace

import ask as claude_asks
import claude
import page
import shapes
import windows
from follow import Want
from jobs import Final, Trouble
from looks import Seen
from meant import settled
import parts

SIDE = 1500  # dots of the longest side of the picture that goes along
PLAN = ('{"found":true,"title":"what it is, max 8 words","kind":"diagram|formula|chart|table|code|text|other","parts":[{"name":"max 5 words","say":"one short note, max 30 words","quote":"the words as they stand in THE TEXT, copied EXACTLY, or empty","label":"the words you can read IN that part of the picture, copied exactly, or empty","box":[left,top,right,bottom]}]}\n'
        "The user wants to be walked through what THEY MEAN, part by part, like a friend who points at it. Give 3 to 9 parts in the order in which it is best understood: first what the whole is about, then one part after the other, in the end what follows from it. "
        "Each note says what this part is and what it does or means, in plain words, going on from the one before. For a formula every sign that matters, for code what the lines do and not how they are spelled, for a chart what to look at and what it shows, for a table how to read it and what stands out. "
        "box: where that part is in the picture, in dots from its left top corner, close round the part and nothing else. Look carefully: a light falls on exactly that place. "
        "quote: only when the part is a sentence, a line or a formula that stands in THE TEXT, 2 to 25 words, out of one unbroken line. label: words that stand inside that box, at most 6, to find it back by. "
        "If what they mean can't be seen in the picture and isn't in the text, set found to false, leave parts empty and say in title what you see instead.")


@dataclass
class Part:
    name: str
    say: str
    want: Want
    sure: bool = True


@dataclass
class Walking:
    m: object
    hwnd: int
    title: str
    parts: list
    seen: object
    at: int = 0
    asked: str = ""
    lost: bool = field(default=False)


# --- where a part of a picture is ------------------------------------------------------------------------------------------
def spoken(text: str) -> str:
    """Only its letters and figures. The ones that look alike in a picture count as the same."""
    return re.sub(r"[\W_]+", "", text.casefold()).translate(str.maketrans("i1|0", "lllo"))


def label_at(label: str, words: list, box: tuple) -> tuple | None:
    """Where those words stand in the picture, the ones nearest to the box when they are there more than once. words: (word, its box), in reading order."""
    want = spoken(label)
    if len(want) < 2 and not want.isalnum():
        return None
    mid, best = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), None
    small = [spoken(w) for w, _ in words]
    for i in range(len(words)):
        got, j = "", i
        while j < len(words) and len(got) < len(want) and want.startswith(got + small[j]):
            got += small[j]
            j += 1
        if got != want:
            continue
        some = [b for _, b in words[i:j]]
        hit = min(b[0] for b in some), min(b[1] for b in some), max(b[2] for b in some), max(b[3] for b in some)
        far = max(0, hit[0] - box[2], box[0] - hit[2]) + max(0, hit[1] - box[3], box[1] - hit[3])
        near = abs((hit[0] + hit[2]) / 2 - mid[0]) + abs((hit[1] + hit[3]) / 2 - mid[1])
        if best is None or (far, near) < best[0]:
            best = (far, near), hit
    return best and best[1]


def edges(grey, box: tuple, slack: tuple) -> tuple:
    """Each side of the box goes to the straight line that is really there, when there is one close by."""
    import numpy
    high, wide = grey.shape
    out = list(box)
    for side in range(4):
        across = side in (0, 2)  # a left or right side: a line from top to bottom
        a, b = (box[1], box[3]) if across else (box[0], box[2])
        inset, much = (b - a) * .22, slack[0] if across else slack[1]
        a, b, at, end = int(a + inset), int(b - inset), box[side], wide if across else high
        low, top = max(1, int(at - much)), min(end - 1, int(at + much) + 1)
        if b - a < 6 or top - low < 3:
            continue
        strip = grey[a:b, low - 1:top + 1] if across else grey[low - 1:top + 1, a:b].T
        step = (numpy.abs(numpy.diff(strip.astype(int), axis=1)) > 14).mean(0)  # for each place, how much of the side has an edge there
        good = [i for i in range(len(step)) if step[i] > .8]
        if good:
            out[side] = low + min(good, key=lambda i: abs(low + i - at))
    return tuple(out) if out[2] - out[0] > 8 and out[3] - out[1] > 6 else tuple(box)


def filled(grey, box: tuple) -> bool:
    """Is there anything in it, or only the plain paper that is round it too?"""
    import numpy
    a, b, c, d = (int(v) for v in box)
    x, y = max(0, a - 6), max(0, b - 6)
    part, wider = grey[b:d, a:c].astype(int), grey[y:d + 6, x:c + 6]
    if part.size < 20:
        return False
    rim = numpy.concatenate([wider[0], wider[-1], wider[:, 0], wider[:, -1]])
    return bool((numpy.abs(part - numpy.median(rim)) > 22).mean() >= .002)


def settle(box, label: str, words: list, grey) -> tuple | None:
    """(where that part is, is that certain?), or nothing when there is nothing there."""
    high, wide = grey.shape
    try:
        a, b, c, d = (float(v) for v in box)
    except (TypeError, ValueError):
        a = b = c = d = 0.0
    a, b, c, d = max(0, min(a, c)), max(0, min(b, d)), min(wide, max(a, c)), min(high, max(b, d))
    told = c - a > 5 and d - b > 5
    hit = label_at(label, words, (a, b, c, d) if told else (0, 0, wide, high)) if label else None
    if not told:
        return (tuple(hit), True) if hit else None
    reach = .5 * max(c - a, d - b) + .04 * max(wide, high)
    inside = lambda r: max(0, min(r[2], c) - max(r[0], a)) * max(0, min(r[3], d) - max(r[1], b)) / max(1, (r[2] - r[0]) * (r[3] - r[1]))
    short = hit and len(spoken(label)) < 3  # one letter stands in many places
    large = hit and (hit[2] - hit[0] > 1.25 * (c - a) or hit[3] - hit[1] > 1.25 * (d - b))  # its word was read together with others
    if hit and (short or large) and inside(hit) < .4:
        hit = None
    elif hit and (short or large or inside(hit) > .97):
        return edges(grey, (a, b, c, d), (8 + .16 * (c - a), 8 + .2 * (d - b))), True
    if hit and max(0, hit[0] - c, a - hit[2]) + max(0, hit[1] - d, b - hit[3]) < reach:
        x = hit[2] - c if hit[2] > c else hit[0] - a if hit[0] < a else 0  # moved until its words are in it
        y = hit[3] - d if hit[3] > d else hit[1] - b if hit[1] < b else 0
        box = (a + x, b + y, c + x, d + y) if hit[2] - hit[0] <= c - a + 4 and hit[3] - hit[1] <= d - b + 4 else (min(a, hit[0]), min(b, hit[1]), max(c, hit[2]), max(d, hit[3]))
        slack = 8 + .16 * (box[2] - box[0]) + abs(x), 8 + .2 * (box[3] - box[1]) + abs(y)
        box = edges(grey, box, slack)
        return (min(box[0], hit[0]), min(box[1], hit[1]), max(box[2], hit[2]), max(box[3], hit[3])), True
    if filled(grey, (a, b, c, d)):  # its words stand somewhere else, or it has none: that is only about where it is
        return (a, b, c, d), False
    return (tuple(hit), True) if hit and len(spoken(label)) > 5 else None


# --- a place in a picture that goes along with the page -------------------------------------------------------------------------
def anchor(hwnd: int, all_: list) -> list:
    """all_: boxes on the screen. For each of them how to find it back when the page scrolls: beside or inside a thing that Windows knows. Nothing: only as long as nothing moves."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    for number in (30000, 30001, 30003):  # its number, its outline, its kind
        ask.AddProperty(number)
    want = None
    for kind in (50006, 50020, 50026, 50036, 50004, 50025, 50005, 50000, 50029, 50007, 50034):  # a picture, words, a group, a table, a field, something of its own, a link, a button, a cell, an item, a heading
        one = auto.CreatePropertyCondition(30003, kind)
        want = auto.CreateOrCondition(want, one) if want else one
    main = page.main_part(hwnd)
    root = main[0] if main else auto.ElementFromHandle(hwnd)
    whole = page.frame(hwnd)
    figure = min(b[0] for b in all_), min(b[1] for b in all_), max(b[2] for b in all_), max(b[3] for b in all_)
    found, best = root.FindAllBuildCache(4, want, ask), None
    for i in range(min(found.Length, 1500)):
        el = found.GetElement(i)
        r, number = el.CachedBoundingRectangle, el.GetCachedPropertyValue(30000)
        w, h = r.right - r.left, r.bottom - r.top
        if not number or w < 12 or h < 8 or w * h > .95 * (whole[2] - whole[0]) * (whole[3] - whole[1]):
            continue
        out = max(0, r.left - figure[0], figure[2] - r.right) + max(0, r.top - figure[1], figure[3] - r.bottom)
        if out > 400:
            continue
        how = (out > 6, out if out > 6 else 0, w * h, el.CachedControlType != 50006)
        if best is None or how < best[0]:
            best = how, tuple(int(n) for n in number), (r.left, r.top, w, h)
    if not best:
        a, b = whole[:2]
        return [((), (c[0] - a, c[1] - b, c[2] - a, c[3] - b), (0, 0)) for c in all_]
    _, number, (x, y, w, h) = best
    return [(number, (c[0] - x, c[1] - y, c[2] - x, c[3] - y), (w, h)) for c in all_]


def question(what: str, said: str, title: str, chosen: str, text: str, small: tuple | None, at=None) -> str:
    """What goes to Claude besides the picture. small: how large that is, at: where the mouse rests in it."""
    return "\n".join(filter(None, [f"THEY MEAN: {what or 'what this window shows'}", f"They asked: {said}" if said else "", f"Window title: {title}",
                                   f"The picture is {small[0]} dots wide and {small[1]} dots high." if small else "There is no picture: leave label and box empty, and give a quote for every part.",
                                   f"Their mouse rests at {at[0]}, {at[1]} in it (it may only rest there)." if at else "", f"Selected by them: {chosen[:3000]}" if chosen else "", f"\nTHE TEXT:\n{(chosen or text)[:7000]}"]))


# --- what Claude gave ------------------------------------------------------------------------------------------------------------
def seen_right(raw: list, words: list, k: float) -> bool:
    """Did Claude see the places in this picture as they are? At least two of the words it read stand inside the box it gave for them, and none of them somewhere else altogether."""
    good = wrong = 0
    for p in raw:
        box, label = box_of(p, k), str(p.get("label") or "")
        if not box or len(spoken(label)) < 4 or not (hit := label_at(label, words, box)):
            continue
        mid = (hit[0] + hit[2]) / 2, (hit[1] + hit[3]) / 2
        there = box[0] - 6 <= mid[0] <= box[2] + 6 and box[1] - 6 <= mid[1] <= box[3] + 6
        good, wrong = good + there, wrong + (not there)
    return good >= 2 and wrong * 4 <= good


def box_of(p: dict, k: float) -> list | None:
    box = p.get("box")
    return [float(v) * k for v in box] if isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box) else None


def parts_of(got: dict, seen, picture, corner: tuple, hwnd: int) -> list:
    """The parts that can be pointed at. picture: what Claude saw, as (its size there, the whole of it), corner: where that begins on the screen."""
    text, kind = seen.whole, got.get("kind")
    raw = [p for p in got.get("parts") if isinstance(p, dict) and str(p.get("say") or "").strip()] if isinstance(got.get("parts"), list) else []
    out, places = [], []
    if picture:
        small, image = picture
        words, grey = page.places_in(image), None
        k = image.width / small[0]
        right = seen_right(raw, words, k)
    for p in raw[:10]:
        name, say = claude_asks.words(p.get("name"), 44), claude_asks.words(p.get("say"), 260)
        quote, label = " ".join(str(p.get("quote") or "").split()), " ".join(str(p.get("label") or "").split())
        if len(quote) > 5 and (kind in ("text", "code") or not picture or len(quote.split()) > 3) and page.stands(text, quote):
            out.append(Part(name, say, Want("words", quote)))
        elif picture:
            import numpy
            grey = numpy.asarray(image.convert("L")) if grey is None else grey
            box = box_of(p, k)
            if right and box and box[2] - box[0] > 5 and box[3] - box[1] > 5:  # better than anything he could do to it
                hit = ((max(0, box[0]), max(0, box[1]), min(image.width, box[2]), min(image.height, box[3])), True) if filled(grey, tuple(max(0, v) for v in box)) else None
            else:
                hit = settle(box, label or quote, words, grey)
            if hit:
                (a, b, c, d), sure = hit
                places.append((len(out), (a + corner[0], b + corner[1], c + corner[0], d + corner[1])))
                out.append(Part(name, say, None, sure))
    if places:
        for (i, _), how in zip(places, anchor(hwnd, [b for _, b in places])):
            out[i].want = Want("place", out[i].name or str(i), at=how)
    return out


class Walk(parts.Part):
    """Part of Skills."""

    walking: Walking | None = None

    def do_walk(self, ask, said: str) -> None:
        def start(things):
            it = things[0] if things else None
            if it and it.get("lent"):  # only a copy to read: that is not what you would work in
                return self.skills.meant.cannot([it], said)
            if it and it["kind"] == "file" and not it.get("folder"):  # opened first: he can only point at what you see
                m = self.talk.words("I open it first", it["name"], said=said, reply=True, pic=it)
                self.him.bag.launch(it)
                name = os.path.splitext(it["name"])[0].casefold()
                return self.skills.spot.when_open(lambda hwnd: name in windows.title(hwnd).casefold(), lambda hwnd: self.walk_through(hwnd, ask.what, said, m), m)
            if not self.skills.meant.meant_front():
                return self.skills.looks.nothing_here(said)
            self.walk_through(self.skills.meant.meant_front(), ask.what, said)
        self.skills.meant.meant(replace(ask, on=ask.on or "this"), said, start)

    def walk_through(self, hwnd: int, what: str, said: str, m=None) -> None:
        spot, subject = next(iter(self.skills.handy.places()), None), self.skills.recall.dealt()

        def work(job):
            got = settled(page.read(hwnd, job, point=spot, picture=True), said)
            seen = Seen(got)
            job.tell(seen.title[:60])
            corner, image = page.view(hwnd)
            small, pictures = None, []
            if image is not None:
                shown = image.convert("RGB")
                shown.thumbnail((SIDE, SIDE))
                small, pictures = shown.size, [page.jpeg(shown, SIDE)]
            elif len(seen.text.strip()) < 40:
                raise Final("For this I need the picture", "Pictures of a window may not go to Claude: you switched that off in the settings.") if not page.SEND else Trouble("I can't see that window well enough")
            at = small and spot and not got.chosen and [round((spot[i] - corner[i]) * small[0] / image.width) for i in (0, 1)]
            at = at if at and 0 <= at[0] <= small[0] and 0 <= at[1] <= small[1] else None
            words = question(what, said, seen.title, got.chosen, got.text, small, at)
            told = claude.shaped(claude_asks.RULES + PLAN, words, "Walk through something", job, pictures, seconds=120)
            job.tell("Finding each part")
            parts = parts_of(told, seen, small and (small, image), corner, hwnd)
            if len(parts) < 2:
                raise Final("I can't walk you through that", claude_asks.words(told.get("title"), 160) if not told.get("found", True) else "I don't see parts in it that I could point at one by one.")
            return seen, claude_asks.words(told.get("title"), 80) or seen.title[:60], parts

        def done(m, got):
            seen, title, parts = got
            self.skills.recall.had(subject, said or what, f"{title}. " + " ".join(f"{p.name}: {p.say}" for p in parts), seen)
            self.end_walk()
            shape = shapes.Walk(title, [(p.name, p.say + ("" if p.sure else "\nAbout there: I can't tell the exact place.")) for p in parts])
            shape.went = lambda i: self.walk_at(i)
            self.walking = Walking(m, hwnd, title, parts, seen, asked=said)
            m.say(title, "", [("Ask about this part", lambda m: self.ask_part())], said=said, reply=True, shape=shape, mood="shine", seconds=2)
            self.skills.spot.point_at(m, hwnd, {i: p.want for i, p in enumerate(parts)}, go=0)
            self.light_on(0)
        self.jobs.go("Finding my way in it", work, done, said, m)

    def light_on(self, i: int) -> None:
        s, w = self.skills.spot.pointing, self.walking
        if s and w and s.m is w.m:
            s.lit, s.wide, s.go = i, not w.parts[i].sure, i

    def walk_at(self, i: int) -> None:
        """You went to that part."""
        if w := self.walking:
            w.at = i
            self.light_on(i)

    def walk_by(self, way: int) -> bool:
        """Said in words: the next one, the one before. False: he isn't walking you through anything."""
        w = self.walking
        if not w or not w.m.out or w.m is not self.talk.cur:
            return False
        return bool(w.m.shape and w.m.shape.roll(way)) or True

    def do_previous(self, ask, said: str) -> None:
        if not self.walk_by(-1):
            self.skills.mind.astray(said, "Kettle isn't showing the user steps or pages at the moment, so there is no previous one. It may be about the window they were in before (back), or about a choice they had.", lambda: self.skills.where.do_back(ask, said))

    def ask_part(self) -> None:
        w = self.walking
        if w:
            p = w.parts[w.at]
            self.talk.type("", lambda asked: self.skills.looks.ask_here(f"{asked} (This is about “{p.name}” in “{w.title}”: {p.say})", asked, w.seen), f"Ask about {p.name[:30]}")

    def walk_moved(self) -> None:
        """The page went on and he can't tell where the parts are now."""
        w = self.walking
        if w and not w.lost and w.m.out:
            w.lost = True
            w.m.shape.note = "The page has moved, so I can't point at it any more. Put it back, or ask me again."
            w.m.measure()

    def end_walk(self) -> None:
        self.walking = None
