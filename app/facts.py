"""What you told Kettle to remember about yourself: one short line for each thing. On this PC only, in local/facts.json, and only what you ask him to keep.

With each line stand a few other words you may ask for it with ("rent" for "I pay the landlord on the 5th"). They are looked through
here, and only the lines that fit your question go along with it."""

from __future__ import annotations

import re
import time
from pathlib import Path

import store

MOST, LONGEST = 500, 300
SMALL = frozenset("""a about after again all also am an and any are as at be because been before being but by can could did do does doing done don for from get go going got had has have he her here him his how
i if in into is it its just kettle know last let like make many may me mean more much my need new next no not now of off on one or our out over please put remember said say see she should show so some tell than that the
their them then there these they thing things think this those to told too up us use very want was we were what when where which who whom why will with would yes you your yours""".split())


def stem(word: str) -> str:
    """Without its ending, so that "paying", "pays" and "pay" are one."""
    for end in ("ing", "ied", "ies", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 3 and not word.endswith("ss"):
            word = word[:-len(end)] + ("y" if end in ("ied", "ies") else "")
            break
    return word[:-1] if len(word) > 4 and (word[-1] == "e" or word[-1] == word[-2]) else word


def stems(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[^\W_]+", str(text).casefold().replace("’", "'").replace("'s", "")) if w not in SMALL and (len(w) > 1 or w.isdigit())}


def alike(asked: set[str], there: set[str]) -> int:
    """How many of those words stand there, also when one is the beginning of the other: exam and exams, holiday and holidays."""
    return sum(any(a == b or min(len(a), len(b)) > 4 and (a.startswith(b) or b.startswith(a)) for b in there) for a in asked)


class Facts:
    def __init__(self, folder: Path, profile=None) -> None:
        self.file, self.all, self.profile = folder / "facts.json", [], profile
        self.all = store.read(self.file, [], lambda got: [one for one in got if isinstance(one, dict) and {"id", "text"} <= one.keys()])

    def save(self) -> bool:
        return store.write(self.file, self.all, neat=True)

    def _keep(self, was: list) -> None:
        """What was changed is written down, or it did not happen."""
        if not self.save():
            self.all = was
            raise ValueError("I couldn't write that down. Is the disk full?")

    def get(self, number) -> dict | None:
        return next((one for one in self.all if one["id"] == number), None)

    def add(self, text: str, words: str = "", instead=None) -> tuple[dict, dict | None]:
        """Gives it, and the one whose place it took. instead: the number of the one that is not true any more."""
        text, was = " ".join(text.split())[:LONGEST], list(self.all)
        if not text:
            raise ValueError("There is nothing to remember in that.")
        old = self.get(instead) or next((one for one in self.all if one["text"].casefold().strip(" .") == text.casefold().strip(" .")), None)
        if not old and len(self.all) >= MOST:
            raise ValueError(f"I already know {MOST} things. Let me forget some first.")
        one = {"id": time.time_ns(), "text": text, "words": " ".join(str(words).split())[:200], "when": time.time()}
        self.all = [one, *(o for o in self.all if o is not old)]
        self._keep(was)
        return one, old

    def forget(self, number) -> dict | None:
        old, was = self.get(number), list(self.all)
        if old:
            self.all = [one for one in self.all if one is not old]
            self._keep(was)
        return old

    def put_back(self, old: dict | None, instead: dict | None = None) -> None:
        """Undo: that one again, in place of the other."""
        self.all = [one for one in self.all if one is not instead and one is not old]
        if old:
            self.all = sorted([old, *self.all], key=lambda one: -one.get("when", 0))
        self.save()

    def fitting(self, asked: str, most: int = 6) -> list[dict]:
        """Those that share a word with your question, the best first. Before them the details of your profile that you ask for."""
        want = stems(asked)
        scored = [(alike(want, stems(f"{one['text']} {one.get('words', '')}")), one) for one in self.all]
        best = max((n for n, _ in scored), default=0)
        mine = self.profile.asked_for(asked) if self.profile else []
        return [*mine, *(one for n, one in sorted(scored, key=lambda s: (-s[0], -s[1].get("when", 0))) if n and n * 3 >= best)][:most]
