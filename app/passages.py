"""Which parts of a long text go along with a question, when all of it is too much: its beginning, what is on the screen, and the paragraphs that share words with the question.

A text that fits goes as it is. What was left out is always marked, so nobody takes a part for the whole."""

from __future__ import annotations

import re

from facts import alike, stems

ALL_AT_ONCE = 30_000  # letters: a text up to this goes whole, that costs less than asking twice
MOST = 120_000        # and never more than this
HEAD, ROUND = 3_000, 14_000  # letters of the beginning, and round the place that you see
LEFT_OUT = "[… a part is left out here …]"
# you ask about all of it, so a part will not do
WHOLE = re.compile(r"\b(?:whole|entire|entirely|every|each|all|anywhere|throughout|overall|total|how many|how often|list|summar\w*|compare|conclusions?|chapters?|pages? \d+)\b", re.I)


def blocks(text: str, most: int = 1500) -> list[tuple[int, int]]:
    """Its paragraphs, as (begin, end). Long ones are cut between two lines or sentences."""
    out, at = [], 0
    for part in re.split(r"(?<=\n)(?=\s*\n|\[Page \d+\])", text):
        end = at + len(part)
        while end - at > most:
            cut = max(text.rfind("\n", at + most // 2, at + most), text.rfind(". ", at + most // 2, at + most) + 1)
            cut = cut if cut > at else at + most
            out.append((at, cut))
            at = cut
        if end > at:
            out.append((at, end))
        at = end
    return out


def chosen(text: str, asked: str, most: int = MOST, at: int = 0) -> str:
    """No more than `most` letters of it. at: how far into it the screen begins."""
    if len(text) <= most:
        return text
    head, half = min(HEAD, most // 6), min(ROUND, most // 3) // 2
    all_, want = blocks(text), stems(asked)
    seen = range(max(0, at - half // 3), min(len(text), at + 2 * half - half // 3))
    taken, size = set(), 0

    def take(i: int) -> None:
        nonlocal size
        begin, end = all_[i]
        if i not in taken and size + end - begin <= most:
            taken.add(i)
            size += end - begin
    for i, (begin, end) in enumerate(all_):
        if begin < head or begin < seen.stop and end > seen.start:
            take(i)
    words = [stems(text[begin:end]) for begin, end in all_]
    scored = [(alike(want, w), i) for i, w in enumerate(words)]
    # a word that stands in nearly every paragraph says nothing about where the answer is
    common = {a for a in want if sum(bool(alike({a}, w)) for w in words) > len(all_) * .4}
    scored = [(alike(want - common, words[i]) * 3 + n, i) for n, i in scored]
    for n, i in sorted(scored, key=lambda s: (-s[0], s[1])):
        if not n or size >= most:
            break
        for j in (i, i + 1, i - 1):  # an answer often stands just after the words that you ask with
            if 0 <= j < len(all_):
                take(j)
    for i in range(len(all_)):  # and if there is room left: from the place on the screen on, then from the beginning
        if all_[i][0] >= at:
            take(i)
    for i in range(len(all_)):
        take(i)
    out, last = [], -1
    for i in sorted(taken):
        if i != last + 1:
            out.append(f"\n{LEFT_OUT}\n")
        out.append(text[all_[i][0]:all_[i][1]])
        last = i
    if last != len(all_) - 1:
        out.append(f"\n{LEFT_OUT}\n")
    return "".join(out)
