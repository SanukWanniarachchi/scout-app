""""Quiz me on this": key words of the page in front are covered, and you say what stood there.

Claude is asked once, for the words and the clues. Whether an answer is right is worked out on this PC.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import re
from difflib import SequenceMatcher
import threading

from ideas import Line
from page import flat

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {word: 10 * n for n, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_NUMBERS = {**{word: n for n, word in enumerate(_ONES)}, **_TENS}
_LEAD = re.compile(
    r"^(?:(?:um+|uh+|er|hmm+|well|so|okay|ok|i think|i guess|i believe|i'd say|maybe|probably|is it|it is|it's|that is|that's|that would be|"
    r"the answer is|the word is|they are|they're|was it|it was),? )+"
)
_SMALL = frozenset("a an the of to in on and or is are be it its".split())
_GIVE_UP = re.compile(
    r"(?:i )?(?:really )?(?:don't|do not) (?:know|remember)(?: (?:it|that|this)(?: one)?)?|(?:i have )?no (?:idea|clue)|(?:i )?give up|skip(?: (?:it|this|that)(?: one)?)?|"
    r"(?:next|pass)(?: (?:one|question))?|(?:just )?(?:show|tell) me(?: (?:it|the (?:answer|word)))?|what(?: is|'s) (?:it|the answer)|what was it|i forgot(?: it)?"
)
_HINT = re.compile(r"(?:(?:give me|can i (?:have|get)|i need) )?(?:a |another |the )?(?:hint|clue)|help(?: me)?|(?:say|read|repeat) (?:it|that|the (?:question|clue))(?: again)?|repeat")
_AGAIN = re.compile(r"(?:(?:once|one) more|again|(?:do|play|try) (?:it|that) again|start (?:over|again)|quiz me again)")
_END = re.compile(r"(?:stop|end|finish|quit|close|exit|leave)(?: (?:it|this|the quiz|quiz))?|(?:that's|that is) enough|put (?:it|this|that|the quiz) away|i'm done|enough")
_SOUNDS = tuple((re.compile(a), b) for a, b in (
    (r"^kn", "n"), (r"^wr", "r"), (r"ph", "f"), (r"tch|ch|sh|ti(?=on)", "X"), (r"dg|j|g(?=[eiy])", "J"), (r"ck|q", "k"), (r"c(?=[eiy])", "s"),
    (r"x", "ks"), (r"[cgk]", "k"), (r"z", "s"), (r"[bp]", "p"), (r"th", "D"), (r"[dt]", "t"), (r"[vf]", "f"), (r"gh|h|w", ""),
    (r"[aeiouy]+", "a"), (r"(.)\1+", r"\1"),
))
ALIKE = .84


def _sound(word: str) -> str:
    for pattern, sound in _SOUNDS:
        word = pattern.sub(sound, word)
    return word


def alike(a: str, b: str) -> float:
    """How much two short phrases sound alike, 0 to 1."""
    if a == b:
        return 1.0
    x, y = "".join(map(_sound, a.split())), "".join(map(_sound, b.split()))
    return SequenceMatcher(None, x, y, autojunk=False).ratio() * .7 + SequenceMatcher(None, a, b, autojunk=False).ratio() * .3


def _plain(text: str) -> str:
    text = re.sub(r"[^\w' ]+", " ", text.casefold().replace("’", "'").replace("-", " "))
    return _LEAD.sub("", " ".join(text.split()))


def _words(text: str) -> list[str]:
    """The words that count, with numbers in figures: "twenty three" and "23" are the same answer."""
    out: list[str] = []
    for word in _plain(text).split():
        value = _NUMBERS.get(word)
        if value is not None and value < 10 and out and out[-1].isdigit() and int(out[-1]) in _TENS.values() and value:
            out[-1] = str(int(out[-1]) + value)
        elif word not in _SMALL:
            out.append(word if value is None else str(value))
    kept = [word for word in out if word != "1"]  # "one wooden box" is "a wooden box"
    return kept if kept and not any(word.isdigit() for word in kept) else out


def is_order(text: str) -> bool:
    """A hint, giving up, or the end: about the quiz itself."""
    said = _plain(text)
    return any(order.fullmatch(said) for order in (_HINT, _GIVE_UP, _END, _AGAIN))


def is_right(said: str, line: Line) -> bool:
    """Close enough counts, because it was heard and not typed. A wrong number never does."""
    heard = _words(said)
    if not heard:
        return False
    for answer in (line.quote, *line.also):
        wanted = _words(answer)
        if not wanted:
            if _plain(said) == _plain(answer):
                return True
            continue
        if len(heard) > len(wanted) + 4:
            continue  # a whole speech is no answer
        if [w for w in wanted if w.isdigit()] != [w for w in heard if w.isdigit()]:
            continue
        if flat("".join(heard))[0] == flat("".join(wanted))[0] or alike(" ".join(heard), " ".join(wanted)) >= ALIKE:
            return True
        if all(any(alike(word, other) >= ALIKE for other in heard) for word in wanted):
            return True
    return False


@dataclass(frozen=True)
class Reply:
    """What became of the last thing that was said, for the show and for the island."""

    kind: str  # right | wrong | shown | hint | again | end
    at: int = -1  # which of the covered words it is about
    words: str = ""
    then: int = -1  # the one that is asked now, or -1 when that was the last
    back: tuple[int, ...] = ()  # these are covered once more


class Quiz:
    """One round through all covered words, and a second one through those that were missed."""

    def __init__(self, lines: tuple[Line, ...]) -> None:
        self.lines = lines
        self._lock = threading.Lock()
        self._start()

    def _start(self) -> None:
        self.left = deque(range(len(self.lines)))
        self.missed: list[int] = []  # in the first round
        self.learned: list[int] = []  # of those, known in the second
        self.round, self.tries, self.hints = 1, 0, 0

    @property
    def now(self) -> int:
        return self.left[0] if self.left else -1

    @property
    def over(self) -> bool:
        return not self.left

    @property
    def score(self) -> int:
        return len(self.lines) - len(self.missed)

    def question(self) -> str:
        if self.over:
            return ""
        total = len(self.missed) if self.round == 2 else len(self.lines)
        return f"{total - len(self.left) + 1} of {total}: {self.lines[self.now].say}"

    def _hint(self) -> str:
        word = self.lines[self.now].quote
        count = len(word.split())
        start = f"It starts with “{word[:1 + min(2, self.hints)]}”"
        self.hints += 1
        return f"{start}, {count} words" if count > 1 else start

    def reply(self, text: str) -> Reply:
        with self._lock:
            return self._reply(text)

    def _reply(self, text: str) -> Reply:
        said = _plain(text)
        if _END.fullmatch(said):
            return Reply("end")
        if self.over:
            if _AGAIN.fullmatch(said):
                self._start()
                return Reply("again", words=f"From the top\n{self.question()}", then=self.now, back=tuple(range(len(self.lines))))
            return Reply("end")
        at, line = self.now, self.lines[self.now]
        if is_right(text, line):  # first of all, or "repeat" could never be an answer
            if self.round == 2:
                self.learned.append(at)
            return self._go_on("right", at, f"Right, {' '.join(line.quote.split())}")
        if _HINT.fullmatch(said):
            return Reply("hint", at, f"{line.say}\n{self._hint()}", at)
        if _GIVE_UP.fullmatch(said) or self.tries >= 1:
            if self.round == 1:
                self.missed.append(at)  # it comes back at the end
            return self._go_on("shown", at, f"It was {' '.join(line.quote.split())}")
        self.tries += 1
        return Reply("wrong", at, f"Not quite, one more try\n{line.say} {self._hint()}", at)

    def _go_on(self, kind: str, at: int, words: str) -> Reply:
        self.left.popleft()
        self.tries = self.hints = 0
        back: tuple[int, ...] = ()
        if not self.left and self.round == 1 and self.missed:
            self.round, back = 2, tuple(self.missed)
            self.left.extend(back)
        once_more = f"Once more, the {len(back)} you missed. " if len(back) > 1 else "Once more, the one you missed. " if back else ""
        return Reply(kind, at, f"{words}\n{once_more}{self.question() or self.verdict()}", self.now, back)

    def verdict(self) -> str:
        whole = len(self.lines)
        if self.score == whole:
            return f"All {whole} right"
        got = f", and {len(self.learned)} more the second time" if self.learned else ""
        return f"{self.score} of {whole} the first time{got}"

    def in_words(self, title: str) -> str:
        """For the results folder: what was asked, what it was, and how it went."""
        def how(k: int) -> str:
            return "right" if k not in self.missed else "right the second time" if k in self.learned else "missed"
        rows = "\n\n".join(f"{line.say}\n{' '.join(line.quote.split())} ({how(k)})" for k, line in enumerate(self.lines))
        return f"{title or 'Quiz'}\n\n{self.verdict()}\n\n{rows}"
