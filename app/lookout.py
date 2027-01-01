"""He looks out for you: the catch in what you agree to, the real price, a message before it goes out, and what was changed.

What can be worked out on this PC is worked out here and not asked of Claude: sums, secrets, a forgotten attachment, and
which sentences differ. Claude only says what it means for you.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
import json
import re
from typing import Any

from page import flat
from privacy import HIDDEN, secrets_in

CATCHES = {
    "money": "Costs you", "renews": "Renews by itself", "rights": "You give this up", "stuck": "Hard to leave", "data": "Your data",
    "change": "They can change it", "fair": "In your favour",
}
COSTS = {
    "extra": "Extra cost", "ticked": "Already ticked", "hurry": "Pressure", "renews": "Renews by itself", "unclear": "Not clear",
    "fair": "Good to know",
}
SLIPS = {
    "missing": "Missing", "wrong": "Looks wrong", "private": "Private", "tone": "Could land badly", "unclear": "Not clear",
}
CHANGES = {"worse": "Worse for you", "better": "Better for you", "same": "Just different"}

ASK = {
    "way": (
        '{"title":"what has to be done, max 8 words","best":"the best way to do it and why, max 40 words",'
        '"steps":["what to do first, max 16 words","then this"],"watch":"the mistake people make most, max 20 words",'
        '"points":[{"quote":"copied EXACTLY","say":"why this decides how to do it, max 16 words"}]}\n{QUOTES} '
        "The user wants the best way to do what this text is about or asks for: an assignment, a form, a problem, a plan, a set of "
        "instructions. Do NOT summarise it. Give real advice from your own knowledge that fits the limits in the text (time, tools, rules, "
        "marks). Pick ONE way, not a list of options, and give 3 to 6 steps in order. Mark 2 to 5 lines of the text that decide it, such as "
        "a deadline, a rule or what earns the marks. If the text holds nothing that can be done, say in \"best\" what you would do with it."
    ),
    "catch": (
        '{"title":"what is agreed to, max 8 words","sum":"what you agree to in plain words, max 30 words",'
        '"worst":"the one thing that can hurt most, max 26 words","out":"how to get out of it and by when, as the text says, or empty, max 26 words",'
        '"hits":[{"quote":"copied EXACTLY","kind":"money|renews|rights|stuck|data|change|fair","say":"what it means for you, max 20 words"}]}\n{QUOTES} '
        "You read terms, a contract, a subscription or an offer for the person who is about to agree to it. Find the lines they would want to "
        "know before they say yes: money = costs, fees, deposits, fines; renews = goes on or turns into paid by itself; rights = what they give "
        "up, such as court, refunds, ownership of their work, or liability limits; stuck = hard, slow or costly to end; data = what is taken or passed on; "
        "change = the other side may change price or terms; fair = a line that is clearly good for them. Give at most 9, the most harmful first "
        "in importance, at most 2 of them fair. Leave out ordinary lines that every such text has and that hurt nobody. Use the real numbers and "
        "dates of the text. If nothing in it can hurt them, send an empty hits list and say so in sum. Never call it safe, and give no legal advice."
    ),
    "pay": (
        '{"title":"what is being bought, max 8 words","sum":"what to do before paying, max 26 words",'
        '"total":"the amount to pay now, copied as the page shows it, or empty",'
        '"left_out":[{"what":"max 5 words","amount":"copied as shown"}],'
        '"again":[{"what":"max 5 words","amount":"copied as shown","every":"week|month|year"}],'
        '"hits":[{"quote":"copied EXACTLY","kind":"extra|ticked|hurry|renews|unclear|fair","say":"what it means for you, max 20 words"}]}\n{QUOTES} '
        "Quotes here may be 3 to 30 words. You look at a cart, checkout, booking or price page for the person who is about to pay. extra = a fee, cost, tax or "
        "add-on that is easy to miss; ticked = one of the TICKED BOXES that costs money, signs them up or shares their data (quote its words exactly as "
        "listed there); hurry = pressure such as a countdown, 'only 2 left' or 'others are looking' (you cannot know whether it is true, so say how to test it, "
        "never that it is fake); renews = goes on by itself; unclear = the page does not say something that matters, quoted at the nearest line; "
        "fair = free returns, a free cancellation date and the like. left_out holds only costs that the page itself names and that are NOT inside the total it shows. "
        "Never do the sum yourself and never guess an amount. At most 9 hits, at most 2 fair. Nothing to warn about: an empty hits list, and say so in sum."
    ),
    "send": (
        '{"title":"what it is and who it is for, max 9 words","sum":"can it go like this, or what first, max 24 words",'
        '"hits":[{"quote":"copied EXACTLY from the MESSAGE, 2 to 30 words","kind":"missing|wrong|private|tone|unclear","say":"what is the matter and what to write instead, max 26 words"}]}\n'
        "Every quote must be copied word for word from the MESSAGE, and no two may overlap. You read a message right before the user sends it. Look only for things they would "
        "regret: missing = something is promised or asked for that is not there; wrong = a name, date, weekday, number or fact that does not agree with the rest of what you "
        "see, or a sentence that was left unfinished; private = something this reader should not get to see; tone = a line that can come across as rude, cold or desperate; unclear = the reader "
        "will not know what to do. Do not improve the style, and do not mention small spelling mistakes unless they change the meaning or sit in a name. At most 6 hits. If it can go, "
        "send an empty hits list and say so in sum. " + HIDDEN + " stands where Kettle covered a secret; leave that alone."
    ),
    "changed": (
        '{"title":"what this is, max 8 words","sum":"what the changes come down to for the user, max 30 words",'
        '"worst":"the change that hurts most, max 24 words, or empty",'
        '"hits":[{"n":1,"kind":"worse|better|same","say":"what it means for the user, max 20 words"}]}\n'
        "You get the numbered differences between an OLD and a NEW version of the same text, found by a program. For each number that matters say whether it is worse, "
        "better or just different for the user, who is the customer or reader. At most 9, the most important first. Leave out moved words, spelling, dates of the page itself and layout. "
        "GONE means the sentence was taken out, ADDED means it was not there before. Never invent a difference that is not listed. If none of them matters, send an empty hits list and say so in sum."
    ),
}

STATED = ("best", "watch", "sum", "worst", "out")  # single sentences in the answers above


# ----- money: the sum is done here, with amounts that really stand on the page -----
_AMOUNT = re.compile(r"\d[\d.,'\u00a0\u202f ]*\d|\d")
_SIGNS = {"eur": "€", "euro": "€", "euros": "€", "usd": "$", "us$": "$", "gbp": "£", "inr": "₹", "rs": "rs", "rs.": "rs", "lkr": "rs", "jpy": "¥"}
_TIMES = {"week": 52, "month": 12, "year": 1}


@dataclass(frozen=True)
class Money:
    value: Decimal
    sign: str
    shown: str  # as the page writes it

    def like(self, value: Decimal) -> str:
        """Another amount, written the same way."""
        number = _AMOUNT.search(self.shown)
        assert number is not None
        old = number[0]
        point = "," if re.search(r",\d{1,2}$", old) else "."
        thousands = "." if point == "," else ","
        words = f"{value:,.2f}" if value != value.to_integral_value() or re.search(r"[.,]\d{2}$", old) else f"{value:,.0f}"
        words = words.replace(",", "\0").replace(".", point).replace("\0", thousands)
        return self.shown[:number.start()] + words + self.shown[number.end():]


def money(shown: str) -> Money | None:
    shown = " ".join(str(shown or "").split())
    found = _AMOUNT.findall(shown)
    if len(found) != 1 or len(shown) > 30:
        return None
    digits = re.sub(r"[\s'\u00a0\u202f]", "", found[0])
    cents = re.search(r"[.,](\d{1,2})$", digits)
    whole = re.sub(r"[.,]", "", digits[:cents.start()] if cents else digits)
    if not whole:
        return None
    sign = re.sub(r"[\s\d]|(?:/|per).*$", "", shown.replace(found[0], "").casefold()).strip(" -+")
    return Money(Decimal(f"{whole}.{cents[1] if cents else 0}"), _SIGNS.get(sign, sign), shown)


def _on_page(shown: str, page: str) -> bool:
    return bool(shown) and re.sub(r"\s", "", shown).casefold() in page


def costs(data: dict[str, Any], text: str) -> dict[str, str]:
    """What it comes to: now, and later on by itself. An amount that is not on the page is left out, and so is any sum with it."""
    page = re.sub(r"\s", "", text).casefold()

    def read(name: str) -> list[tuple[str, Money, str]]:
        raw = data.get(name)
        out = []
        for one in raw[:6] if isinstance(raw, list) else ():
            if isinstance(one, dict) and (found := money(one.get("amount", ""))) and _on_page(found.shown, page):
                out.append((" ".join(str(one.get("what") or "").split())[:40], found, str(one.get("every") or "").strip().lower()))
        return out

    facts: dict[str, str] = {}
    total = money(str(data.get("total") or ""))
    if total is not None and _on_page(total.shown, page):
        more = [(what, one) for what, one, _ in read("left_out") if one.sign == total.sign and one.value > 0]
        facts["now"] = total.like(total.value + sum((one.value for _, one in more), Decimal())) if more else total.shown
        if more:
            facts["added"] = f"The page says {total.shown}. Not in there yet: " + ", ".join(f"{what or 'extra'} {one.shown}" for what, one in more)
    again = [(what, one, every) for what, one, every in read("again") if every in _TIMES]
    if again:
        facts["later"] = "; ".join(
            f"{one.shown} every {every}{f' for {what}' if what else ''}"
            + (f", so {one.like(one.value * _TIMES[every])} a year" if every != "year" else "") for what, one, every in again
        )
    return facts


# ----- a message before it goes out -----
_PROMISED = re.compile(r"\b(?:attach(?:ed|ing|ment|ments)?|enclosed|enclosing)\b", re.I)
_NOT_PROMISED = re.compile(
    r"\b(?:no|not|without|didn't|don't|forgot|can't|cannot|couldn't|unable)\b[^.!?\n]{0,30}\battach"
    r"|\battach\w*\b[^.!?\n]{0,20}\b(?:importance|value|weight|strings|conditions|meaning)\b|\b(?:very|so|too|quite|really|emotionally) attached\b", re.I,
)
_A_FILE = re.compile(r"[\w)\]-]\.(?:pdf|docx?|xlsx?|pptx?|zip|rar|7z|png|jpe?g|gif|heic|txt|csv|mp[34]|mov|odt|pages|key)\b", re.I)
_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?](?=\w)[^.!?\n]*)*[.!?]*")


SECRET = "This looks like a password, a code or a card number. Send it another way, or take it out."


@dataclass(frozen=True)
class Own:
    """Something he found by itself: where it stands, what kind it is and what to say about it."""

    begin: int
    end: int
    kind: str
    say: str


def _sentence_round(text: str, at: int) -> tuple[int, int]:
    for one in _SENTENCE.finditer(text):
        if one.start() <= at < one.end():
            begin = one.start() + len(one[0]) - len(one[0].lstrip())
            return begin, one.end()
    return at, at


def slips(message: str, around: str) -> list[Own]:
    """Secrets, and a promised attachment that is nowhere to be seen. ``around``: everything else in the window."""
    out = []
    for begin, end in secrets_in(message):
        if end - begin < 6:  # too little to be found again on the page
            begin, end = _sentence_round(message, begin)
        out.append(Own(begin, end, "private", SECRET))
    promise = next((one for one in _PROMISED.finditer(message)), None)
    if promise is not None and not _A_FILE.search(around) and not _NOT_PROMISED.search(message):
        begin, end = _sentence_round(message, promise.start())
        # only its own part of the sentence: something else can be the matter with the rest
        cut = max(message.rfind(sign, begin, promise.start()) for sign in ",;:")
        begin = begin if cut < 0 else cut + 1 + len(message[cut + 1:]) - len(message[cut + 1:].lstrip())
        end = min((at for sign in ",;:" if (at := message.find(sign, promise.end(), end)) > 0), default=end)
        if not any(one.begin < end and one.end > begin for one in out):
            out.append(Own(begin, end, "missing", "You mention an attachment, but I can't see a file with it."))
    return out


def covered(text: str) -> str:
    """The message with its secrets covered, so that they never leave this PC."""
    for begin, end in reversed(secrets_in(text)):
        text = text[:begin] + HIDDEN + text[end:]
    return text


# ----- two versions of one text -----
@dataclass(frozen=True)
class Change:
    old: str  # "" when it was added
    new: str  # "" when it was taken out
    begin: int = -1  # where the new one stands in the new text


def _pieces(text: str) -> list[tuple[int, str, str]]:
    """Every sentence that says something: its place, itself, and only its letters."""
    out = []
    for one in re.finditer(r"[^\n]+?(?:[.!?;](?=\s|$)|(?=\n|$))", text):
        words = one[0].strip()
        n = len(words.split())
        if n >= 5 or n >= 2 and any(c.isdigit() for c in words):
            out.append((one.start() + one[0].index(words[0]), words, flat(words)[0]))
    return out


def differences(old: str, new: str) -> list[Change]:
    """What is not the same any more, in the order of the new text; what was taken out comes last. Moved sentences are no change."""
    was, now = _pieces(old), _pieces(new)
    all_old, all_new = flat(old)[0], flat(new)[0]
    left = [(words, set(re.findall(r"\w+", words.casefold()))) for _, words, letters in was if letters and letters not in all_new]
    out: list[Change] = []
    seen: set[str] = set()
    for begin, words, letters in now:
        if not letters or letters in all_old or letters in seen:
            continue
        seen.add(letters)
        mine = set(re.findall(r"\w+", words.casefold()))
        best, at = .5, -1
        same = SequenceMatcher(None, "", words.casefold().split(), autojunk=False)
        for k, (other, theirs) in enumerate(left):
            if len(mine & theirs) < .4 * min(len(mine), len(theirs)):
                continue
            same.set_seq1(other.casefold().split())
            if same.real_quick_ratio() > best and same.quick_ratio() > best and (alike := same.ratio()) > best:
                best, at = alike, k
        out.append(Change(left.pop(at)[0] if at >= 0 else "", words, begin))
    return out + [Change(words, "") for words, _ in left]


_MOST_CHANGES, _MOST_LETTERS = 60, 16_000


def listed(changes: list[Change]) -> tuple[list[Change], str]:
    """The changes that are sent, and how they are written down. With too many, those with numbers and the rewritten ones go first."""
    def weight(one: Change) -> int:
        return -(2 * bool(one.old and one.new) + any(c.isdigit() for c in one.old + one.new))

    chosen: list[Change] = []
    letters = 0
    for one in sorted(changes, key=weight)[:_MOST_CHANGES]:
        letters += len(one.old) + len(one.new)
        if letters > _MOST_LETTERS and chosen:
            break
        chosen.append(one)
    rows = []
    for n, one in enumerate(chosen, 1):
        if one.old and one.new:
            rows.append(f"{n}. OLD: {one.old}\n   NEW: {one.new}")
        else:
            rows.append(f"{n}. ADDED: {one.new}" if one.new else f"{n}. GONE: {one.old}")
    return chosen, "\n".join(rows)


def ticked_note(ticked: Iterable[str]) -> str:
    """What he saw for itself, handed over as plain material."""
    return "TICKED BOXES AND CHOSEN OPTIONS (read from the page by Kettle; everything not listed is NOT ticked):\n" + (
        "\n".join(f"- {json.dumps(one, ensure_ascii=False)}" for one in ticked) or "- none"
    )
