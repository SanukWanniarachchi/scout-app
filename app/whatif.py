"""“What if I pay it off in 2 years?”: a card with a few sliders and a line that moves along.

Claude sets the sum up once: which figures it takes, which of them you can move, and how it is worked out. From then on everything is
worked out here, by sums.py, at every step of a slider, and nothing goes out any more. A figure that you didn't give and that isn't in
front of you is called assumed, whatever Claude says about it. It is a sum and never advice."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import ask as claude_asks
import claude
import page
import shapes
import sums
from jobs import Final, Trouble
from looks import Seen
from page import flat
from when import figures
from parts import Part

ASKS = ('{"found":true,"title":"what it is about, max 7 words","inputs":[{"key":"years","name":"max 4 words","unit":"years","value":2,"from":1,"to":10,"step":0.5,"how":"said|seen|assumed","why":"where it comes from, max 9 words"}],"steps":[["r","rate/100/12"]],'
        '"results":[{"name":"max 4 words","unit":"€","sum":"payment(r, years*12, amount)"}],"over":{"name":"max 4 words","unit":"€","x":"month","last":"years*12","sum":"left(r, t, amount, pay)"},"note":"what is left out or simplified, max 18 words, or empty"}\n'
        "The user wants to play with the numbers of something: what if, how much, how long. Set up the sum. It is then worked out on their own PC while they move sliders, so give the way to work it out and never an answer.\n"
        "inputs: 1 to 4, the one they ask about first, each with a range in which it makes sense and a step a person would take (the range holds the value, 10 to 200 steps). Figures that matter but that nobody would move go in steps as plain numbers. "
        "how: said when they named that figure themselves, seen when it stands in the material, assumed when you filled it in: then take what is usual for them and say in why what that is.\n"
        "steps: 0 to 10, each a short name and a sum, one after the other, that may use the inputs and the names before it. results: 1 to 4, the answer to their question first.\n"
        "A sum has only numbers, those names, + - * / ^ ( ), comparisons, if(test, a, b), min max abs round floor ceil sqrt ln log10 exp, and: payment(rate per time, times, amount) what is paid each time to be rid of it; times(rate per time, each, amount) how many times until it is paid; "
        "left(rate per time, times, amount, each) what is still to be paid after so many times; grown(rate per time, times, start, each) what it has become. Write 5 percent as an input of 5 with unit %, and divide by 100 in the sum. The user's own words for the units, the sign for money.\n"
        "over: only when it is worth seeing how it goes with time (what is still to be paid, what has been saved): sum uses t, which runs from 0 to last, x is what t counts. Else null, and the card shows how the first result goes with the first slider.\n"
        "Never tell them what to buy, sell, choose or invest in. Expected returns are always assumed. If there is nothing in it to work out, set found to false and leave the rest empty.")
KEY = re.compile(r"[A-Za-z_]\w{0,24}")
MARKET = re.compile(r"(?i)\b(?:invest\w*|shares?|stocks?|etfs?|crypto\w*|bitcoin|funds?|bonds?|returns?|dividends?|portfolio|pension|s&p)\b")
DOTS, SOME = 61, 8000  # of the line; and letters of what is in front of you


@dataclass
class Input:
    key: str
    name: str
    unit: str
    value: float
    low: float
    high: float
    step: float
    assumed: bool = False
    why: str = ""

    def near(self, v: float) -> float:
        """The nearest step."""
        if v >= self.high - self.step * 1e-6:
            return self.high
        v = min(self.high, max(self.low, self.low + round((v - self.low) / self.step) * self.step))
        return round(v, 9)


@dataclass
class Result:
    name: str
    unit: str
    sum: sums.Sum


def numbers_in(text: str) -> set[float]:
    """The figures that stand in it, however they are written: 12,500 and 12.500 and 4,5."""
    out = set()
    for m in re.finditer(r"\d[\d.,' \u00a0]*\d|\d", figures(text.casefold())):
        for one in {m[0], *re.split(r"[ \u00a0]", m[0])}:
            one = re.sub(r"[ '\u00a0]", "", one).strip(".,")
            for whole, part in ((",", "."), (".", ",")):
                plain = one.replace(whole, "").replace(part, ".")
                if re.fullmatch(r"\d+(?:\.\d+)?", plain):
                    v = float(plain)
                    out |= {v, *((v * 1000,) if re.match(r"\s?k\b", text[m.end():]) else ())}
    return out


def real(v) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise sums.Bad("that is no figure")
    return float(v)


class Model:
    """The sum behind the card. Raises sums.Bad when something in it can't be right."""

    def __init__(self, got: dict, said: str = "", material: str = "") -> None:
        say = shapes.text
        self.title, self.note = say(got.get("title"), 70) or "Try the numbers", say(got.get("note"), 170)
        told, seen, self.inputs = numbers_in(said), numbers_in(material), []
        for one in (got.get("inputs") or [])[:4]:
            key, value, low, high, step = str(one.get("key")), *(real(one.get(k)) for k in ("value", "from", "to", "step"))
            if not KEY.fullmatch(key) or key == "t" or key in sums.FUNCTIONS or any(key == i.key for i in self.inputs):
                raise sums.Bad(f"the name {key}")
            low, high = min(low, value), max(high, value)
            if step <= 0 or high <= low:
                raise sums.Bad(f"the range of {key}")
            step = max(step, (high - low) / 1000)
            known = value in told if one.get("how") == "said" else value in seen if one.get("how") == "seen" else False
            i = Input(key, say(one.get("name"), 34, True), say(one.get("unit"), 14), value, low, high, step, not known, say(one.get("why"), 70))
            i.low = value - math.floor((value - low) / step + 1e-9) * step  # so that the value itself is one of the steps
            self.inputs.append(i)
        if not self.inputs:
            raise sums.Bad("nothing to move")
        names, self.steps = [i.key for i in self.inputs], []
        for name, one in (got.get("steps") or [])[:12]:
            if not KEY.fullmatch(str(name)) or name in names or name == "t" or name in sums.FUNCTIONS:
                raise sums.Bad(f"the name {name}")
            self.steps.append((name, sums.Sum(one, names)))
            names.append(name)
        self.results = [Result(say(r.get("name"), 34, True), say(r.get("unit"), 14), sums.Sum(r.get("sum"), names)) for r in (got.get("results") or [])[:4]]
        if not self.results:
            raise sums.Bad("no result")
        self.over, over = None, got.get("over")
        if isinstance(over, dict) and over.get("sum"):
            try:
                self.over = say(over.get("name"), 34, True), say(over.get("unit"), 14), say(over.get("x"), 14) or "time", sums.Sum(over.get("last"), names), sums.Sum(over["sum"], [*names, "t"])
            except (sums.Bad, shapes.No) as e:  # then the line shows the first result
                print("No line over time:", repr(e)[:120], flush=True)
        start = self.now()
        if self.of(start)[0] in (None, math.inf):
            raise sums.Bad("the first result has no answer")
        if self.over and len(self.line(start)[1]) < 3:
            self.over = None
        # a slider that changes nothing says that the sum is not what it seems to be
        still = [i for i in self.inputs if all(self.of({**start, i.key: v}) == self.of(start) for v in (i.low, (i.low + i.high) / 2, i.high))]
        if len(still) == len(self.inputs) or self.inputs[0] in still:
            raise sums.Bad("a slider changes nothing")
        self.inputs, self.fixed = [i for i in self.inputs if i not in still], {i.key: i.value for i in still}

    def now(self) -> dict:
        return {**getattr(self, "fixed", {}), **{i.key: i.value for i in self.inputs}}

    def all(self, values: dict) -> dict:
        out = {**getattr(self, "fixed", {}), **values}
        for name, one in self.steps:
            out[name] = one.of(out)
        return out

    def of(self, values: dict) -> list[float | None]:
        known = self.all(values)
        return [r.sum.of(known) for r in self.results]

    def line(self, values: dict) -> tuple[str, list, str, str, str]:
        """(its name, the places on it, the unit up, what stands under it, how far it goes). Over time, or the first result over the first slider."""
        known = self.all(values)
        if self.over:
            name, unit, x, last, one = self.over
            end = last.of(known)
            if not end or not 0 < end < 1e6:
                return name, [], unit, x, 0
            some = [(end * i / (DOTS - 1), one.of({**known, "t": end * i / (DOTS - 1)})) for i in range(DOTS)]
        else:
            i, r = self.inputs[0], self.results[0]
            name, unit, x = r.name, r.unit, i.unit
            some = [(v, r.sum.of(self.all({**values, i.key: v}))) for v in (i.low + (i.high - i.low) * n / (DOTS - 1) for n in range(DOTS))]
        return name, [(a, b) for a, b in some if b is not None and math.isfinite(b)], unit, x, some[-1][0]

    def in_words(self, values: dict) -> str:
        say = shapes.amounts
        return "\n".join([*(f"{r.name}: {say(v, r.unit)}" for r, v in zip(self.results, self.of(values))), *(f"{i.name}: {say(values[i.key], i.unit)}" + (" (assumed)" if i.assumed else "") for i in self.inputs)])


class Tries(Part):
    """Part of Skills."""
    trying = None  # (message, shape, the words it is about)

    def do_numbers(self, ask, said: str) -> None:
        asked = " ".join(filter(None, (ask.what,))) or said
        if self.move_it(asked, said):
            return
        hwnd, subject, before = self.skills.in_front(), self.skills.recall.dealt(), self.skills.recall.earlier()
        if self.trying and self.trying[0].out:  # "and with 5 percent interest too?": it goes on from the card
            m, shape, words = self.trying
            before = f"{before}\nOn the card now, about “{words}”:\n{shape.model.in_words(shape.values())}"
        things = list(ask.things or ())

        def work(job):
            seen = None
            try:
                seen = self.skills.handy.read_things(things, job) if things else Seen(page.read(hwnd, job)) if hwnd else None
            except (Trouble, Final):  # a private window, or nothing to read: the question may do without
                if things:
                    raise
            material = "" if not seen else self.skills.looks.material(seen, asked, job)[0][:SOME]
            words = "\n\n".join(filter(None, [f"THE QUESTION: {said or asked}", before and f"BEFORE:\n{before[-2500:]}", material and f"IN FRONT OF THEM (it may have nothing to do with it): {seen.title}\n{material}"]))
            wrong = ""
            for _ in range(2):
                got = claude.shaped(claude_asks.RULES + ASKS, words + wrong, "Try the numbers", job, seconds=120)
                if not got.get("found", True):
                    return seen, None
                try:
                    return seen, Model(got, f"{said} {asked} {before}", f"{seen.title}\n{material}" if seen else "")
                except (sums.Bad, shapes.No, TypeError, ValueError, AttributeError) as e:
                    print("That sum is not right:", repr(e)[:160], flush=True)
                    wrong = f"\n\nYOUR LAST ONE WAS REFUSED: {e}. Write it again, by the rules."
            raise Final("I couldn't set up that sum", "Say it with the figures you know, like: 12,000 at 6 percent, what if I pay it off in 2 years?")

        def done(m, got):
            seen, model = got
            if not model:  # it was another kind of question
                m.put()
                return self.skills.looks.ask_here(asked, said, seen) if seen else self.skills.looks.ask_alone(asked, said)
            if MARKET.search(f"{said} {model.title} {model.note} {' '.join(i.name for i in model.inputs)}"):
                model.note = " ".join(filter(None, ("A sum, not advice: nobody knows what something will bring.", model.note)))
            shape = shapes.Try(model)
            self.trying = m, shape, said or asked
            had = self.skills.recall.had(subject, said or asked, f"{model.title}.\n{model.in_words(model.now())}", seen)
            m.say(model.title, "", [("Copy", lambda m: self.skills.handy.copy(shape.in_words(), m)), ("As it was", lambda m: shape.again()),
                                    ("Ask more", lambda m: self.talk.type("", self.skills.recall.more(had, lambda more: self.talk.think(more, more)), "Ask more"))], said=said, reply=True, shape=shape, mood="present", seconds=2)
        self.jobs.go("Setting up the sum", work, done, said, pic=things[0] if things else None)

    def move_it(self, asked: str, said: str) -> bool:
        """“And in 3 years?” while the card is there: its own slider goes there, and nothing has to go out."""
        m, shape, about = self.trying or (None, None, "")
        if not m or not m.out or m.shape is not shape:
            return False
        text = figures(asked.casefold())
        found = re.findall(r"(?<![\w.,])[€$£]?\s?(\d[\d.,]*\d|\d)\s?(%|[^\W\d_]+)?", text)
        if len(found) != 1:
            return False
        number, unit = found[0]
        fits = [i for i in shape.model.inputs if unit and flat(i.unit)[0].rstrip("s") == {"percent": "%"}.get(unit, unit).rstrip("s")]
        known = set(re.findall(r"[^\W\d_]{3,}", f"{about} {shape.model.title} {' '.join(i.name + ' ' + i.unit for i in shape.model.inputs)}".casefold()))
        new = [w for w in re.findall(r"[^\W\d_]{3,}", text) if w not in known and w not in SMALL and w != unit]
        values = [v for v in numbers_in(number)]
        if len(fits) != 1 or new or not values:
            return False
        one, v = fits[0], min(values, key=lambda v: abs(v - fits[0].value))
        if not one.low <= v <= one.high * 3 or not v:
            return False
        shape.move(one.key, v)
        m.update()
        now = shape.model.in_words({**shape.values(), one.key: v})
        self.skills.recall.had(self.skills.recall.dealt(), said or asked, f"{shape.model.title}.\n{now}")
        self.talk.act("present", 1.4)
        return True


SMALL = set("and what with if about how the for then make take try put set let say that this would will could can happens does did instead now into only just maybe rather please change over per".split())
