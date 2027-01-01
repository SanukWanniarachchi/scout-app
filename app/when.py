"""What time you mean: "20 minutes", "an hour and a half", "at half past four". And how to say a time back."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
UNIT = {"s": 1, "m": 60, "h": 3600}
MOST = 24 * 3600


def figures(text: str) -> str:
    """Numbers in words become figures: "twenty five minutes" is "25 minutes"."""
    text = re.sub(r"\b(" + "|".join(TENS) + r")(?:[ -](one|two|three|four|five|six|seven|eight|nine))?\b", lambda m: str(TENS[m[1]] + ONES.get(m[2], 0)), text)
    return re.sub(r"\b(" + "|".join(ONES) + r")\b", lambda m: str(ONES[m[1]]), text)


SPAN = r"(?:(?P<half>half an? (?:hour|minute)|(?:a )?quarter of an hour|(?:3|three) quarters of an hour)|(?P<n>\d+(?:[.,]\d+)?|an?(?= ))(?: and a half)? ?-?(?P<u>seconds?|secs?|s|minutes?|mins?|min|m|hours?|hrs?|hr|h)\b(?: and a (?P<more>half|quarter))?)"
CLOCK = r"(?:(?P<past>half past|half|quarter past|quarter to|\d{1,2}(?: minutes?)? (?:past|to)) (?P<ph>\d{1,2})|(?P<noon>noon|midday|midnight)|(?P<hh>\d{1,2})(?:[:.h ](?P<mm>\d{2}))?)(?: ?o'?clock)?(?: ?(?P<ap>a\.?m\.?|p\.?m\.?|in the (?:morning|afternoon|evening)|at night|tonight))?(?!\w)"


SMALL = r"(?:in|at|after|for|to|of|and|with)(?: about| around)?|about|around"
DAY = r"(?:tomorrow(?: (?:morning|afternoon|evening|night))?|tonight|this (?:morning|afternoon|evening))"


def span(text: str) -> tuple[float, str] | None:
    """(seconds, the words that are left) when it says how long."""
    text, total, found = figures(text), 0.0, []
    for m in re.finditer(SPAN, text):
        if found and re.sub(r"\band\b|,", "", text[found[-1][1]:m.start()]).strip():
            break
        if m["half"]:
            total += 30 if "minute" in m["half"] else 1800 if m["half"].startswith("half") else 2700 if m["half"][0] in "3t" else 900
        else:
            n, unit = 1.0 if m["n"].startswith("a") else float(m["n"].replace(",", ".")), UNIT[m["u"][0]]
            n += .5 * ("and a half" in m[0]) + .25 * (m["more"] == "quarter")
            total += n * unit
        found.append(m.span())
    return (total, around(text[:found[0][0]], text[found[-1][1]:], SMALL)) if found else None


def clock(text: str, now: datetime) -> tuple[datetime, str] | None:
    """The next time it is that late, when you say a time of day."""
    text = figures(text.lower())
    m = re.search(rf"\b(?:at|by|until|till|for|to)\s+{CLOCK}", text) or re.fullmatch(rf"\s*{CLOCK}\s*", text)
    if not m or not (m["past"] or m["noon"] or m["hh"]):
        return None
    before, after, day = text[:m.start()], text[m.end():], ""  # "tomorrow at nine", "at nine tomorrow"; not "at five to pack for tomorrow"
    if near := re.search(rf"\b{DAY}\s*,?\s*$", before) or re.match(rf"\s*{DAY}\b", before):
        day, before = near[0], before[:near.start()] + " " + before[near.end():]
    elif near := re.match(rf"\s*,?\s*{DAY}\b", after):
        day, after = near[0], after[near.end():]
    if m["noon"]:
        h, mi, half = (0 if m["noon"] == "midnight" else 12), 0, ""
    elif m["past"]:
        h, half = int(m["ph"]), m["ap"] or ""
        off = 30 if "half" in m["past"] else 15 if "quarter" in m["past"] else int(re.match(r"\d+", m["past"])[0])
        h, mi = (h - 1, 60 - off) if m["past"].endswith("to") else (h, off)
        h %= 24
    else:
        h, mi, half = int(m["hh"]), int(m["mm"] or 0), m["ap"] or ""
    if h > 23 or mi > 59:
        return None
    if day and not half and not m["noon"]:
        half = "am" if "morning" in day or "tomorrow" in day and day.strip(" ,") == "tomorrow" and 7 <= h < 12 else "" if day.strip(" ,") == "tomorrow" and (h > 12 or h == 0) else "pm"
    if half:
        late = half[0] == "p" or "afternoon" in half or "evening" in half or "night" in half
        h = h % 12 + 12 * late if h <= 12 else h
        sure = True
    else:
        sure = h > 12 or bool(m["noon"]) or h == 0
    base = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if "tomorrow" in day:
        return base + timedelta(days=1), around(before, after, "for")
    ways = [base] if sure or h > 12 else [base, base + timedelta(hours=12)]  # "at five" is the next five there is
    best = min(w if w > now else w + timedelta(days=1) for w in ways)
    return best, around(before, after, "for")


def tidy(text: str) -> str:
    """What it is for: "to call mum" leaves "call mum". Only small words at the front: at the end they can belong to it, as in "turn the lights on"."""
    text = " ".join(text.split()).strip(" ,.;:-")
    for _ in range(3):
        text = re.sub(r"^(?:in|at|after|for|to|about|that|of|on|and|from now|called|named|i have to|i need to|i should|it'?s time to)\b\s*", "", text).strip(" ,.;:-")
    return text


def around(before: str, after: str, small: str) -> str:
    """The words before and after the time as one. small: the one word before it that belongs to the time, such as "in" of "log in in ten minutes"."""
    return tidy(re.sub(rf"(?:^|\s+)(?:{small})\s*$", "", " ".join(before.split()).rstrip(" ,.;:-")) + " " + tidy(after))


ORDER = re.compile(r"(?:please|can you|could you|would you|hey|just)\b|(?:set|start|put|make|create|give me)(?: me)?(?: on| up)?(?: an?| the| my| another)? ?(?:timer|alarm|countdown|reminder)\b|(?:set|start|put)$|(?:remind|tell|warn|wake|call|ping) me(?: up)?\b|let me know\b|give me a shout\b|(?:an? |the )?(?:timer|alarm|countdown)\b", re.I)


def label(rest: str) -> str:
    """What you want to be called for, without the order itself: only at the front, and nothing after "remind me to", so that "set the table" stays whole."""
    rest = " ".join(rest.split()).strip(" ,.;:-")
    while m := ORDER.match(rest):
        rest = rest[m.end():].strip(" ,.;:-")
        if re.match(r"to\b", rest, re.I):
            return tidy(re.sub(r"(?i),? please$", "", rest))
    return tidy(re.sub(r"(?i)(?:^|\s+)(?:please|timer|alarm|countdown)$", "", rest))


def as_said(words: str, said: str) -> str:
    """With the capitals you gave it: "call Sam". Not that of the first word, which every sentence has."""
    big = {w.lower(): w for w in re.findall(r"[^\s,.;:!?]+", said)[1:] if w != w.lower()}
    return re.sub(r"[^\s,.;:!?]+", lambda m: big.get(m[0], m[0]), words)


def read(text: str, now: datetime | None = None) -> tuple[float, str, bool] | None:
    """(seconds from now, what it is for, whether you gave a time of day). None when there is no time in it."""
    now, said, text = now or datetime.now(), text, text.lower().strip()
    if got := span(text):
        return (got[0], as_said(got[1], said), False) if 1 <= got[0] <= MOST else None
    if got := clock(text, now):
        return (got[0] - now).total_seconds(), as_said(got[1], said), True
    return None


def long(seconds: float) -> str:
    """"25 minutes", "1 hour 20 minutes"."""
    s = max(0, round(seconds))
    if s >= 120:
        s = round(s / 60) * 60
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return " ".join(f"{n} {name}{'s' * (n != 1)}" for n, name in ((h, "hour"), (m, "minute"), (s, "second")) if n) or "0 seconds"


def left(seconds: float) -> str:
    """"4:05" on a clock that runs down."""
    s = max(0, int(seconds + .999))
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"
