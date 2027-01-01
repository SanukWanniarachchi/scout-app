"""A small calculator of his own for the sums that Claude writes down. It knows numbers, + - * / ^, comparing, brackets and a few functions,
and nothing else: there is no way from a sum to a file, a program or Python itself. What can't be worked out gives None."""

from __future__ import annotations

import math
import re

TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+)|([A-Za-z_]\w*)|(<=|>=|==|!=|\*\*|[-+*/^(),<>%]))")
LONG, DEEP = 400, 40


class Bad(ValueError):
    """That is no sum he knows."""


def payment(rate: float, times: float, amount: float) -> float:
    """What you pay each time to be rid of that amount after so many times."""
    return amount / times if not rate else amount * rate / (1 - (1 + rate) ** -times)


def times(rate: float, each: float, amount: float) -> float:
    """How many times you pay before that amount is gone. Never, when what you pay is less than the interest."""
    if amount <= 0:
        return 0.0
    if each <= amount * rate:
        return math.inf
    return amount / each if not rate else -math.log(1 - amount * rate / each) / math.log(1 + rate)


def grown(rate: float, n: float, start: float, each: float) -> float:
    """What it has become after so many times, with something added at the end of each."""
    return start + each * n if not rate else start * (1 + rate) ** n + each * ((1 + rate) ** n - 1) / rate


def left(rate: float, n: float, amount: float, each: float) -> float:
    """What is still to be paid after so many times."""
    return max(0.0, grown(rate, n, amount, -each))


def rounded(v: float, digits: float = 0) -> float:
    k = 10 ** int(max(-6, min(9, digits)))
    return math.floor(v * k + .5) / k


FUNCTIONS = {"min": (min, 1, 9), "max": (max, 1, 9), "abs": (abs, 1, 1), "round": (rounded, 1, 2), "floor": (math.floor, 1, 1), "ceil": (math.ceil, 1, 1), "sqrt": (math.sqrt, 1, 1), "ln": (math.log, 1, 1),
             "log10": (math.log10, 1, 1), "exp": (math.exp, 1, 1), "payment": (payment, 3, 3), "times": (times, 3, 3), "grown": (grown, 4, 4), "left": (left, 4, 4), "if": (None, 3, 3)}
SIGNS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a / b, "%": lambda a, b: a % b, "<": lambda a, b: float(a < b), ">": lambda a, b: float(a > b),
         "<=": lambda a, b: float(a <= b), ">=": lambda a, b: float(a >= b), "==": lambda a, b: float(a == b), "!=": lambda a, b: float(a != b)}


class Sum:
    """One sum, read once and worked out as often as you like. names: what may stand in it."""

    def __init__(self, text: str, names) -> None:
        text = str(text)
        if len(text) > LONG:
            raise Bad("too long")
        self.parts, at = [], 0
        while at < len(text.rstrip()):
            m = TOKEN.match(text, at)
            if not m:
                raise Bad(f"what is “{text[at:at + 12]}”?")
            self.parts.append(("number", float(m[1])) if m[1] else ("name", m[2]) if m[2] else ("sign", "^" if m[3] == "**" else m[3]))
            at = m.end()
        self.i, self.names, self.uses = 0, set(names), set()
        self.tree = self.compare(0)
        if self.i < len(self.parts):
            raise Bad("something is left over")

    # --- reading it: comparing binds least, then + and -, then * and /, then a minus in front, then powers ------------------------
    def next(self, *signs) -> str:
        if self.i < len(self.parts) and self.parts[self.i][0] == "sign" and self.parts[self.i][1] in signs:
            self.i += 1
            return self.parts[self.i - 1][1]
        return ""

    def row(self, deep: int, signs, inner):
        one = inner(deep)
        while sign := self.next(*signs):
            one = sign, one, inner(deep)
        return one

    def compare(self, deep): return self.row(deep, ("<", ">", "<=", ">=", "==", "!="), self.add)
    def add(self, deep): return self.row(deep, ("+", "-"), self.multiply)
    def multiply(self, deep): return self.row(deep, ("*", "/", "%"), self.minus)

    def minus(self, deep):
        if deep > DEEP:
            raise Bad("too deep")
        if self.next("-"):
            return "-", ("number", 0.0), self.minus(deep + 1)
        self.next("+")
        one = self.single(deep)
        return ("^", one, self.minus(deep + 1)) if self.next("^") else one

    def single(self, deep):
        if self.next("("):
            one = self.compare(deep + 1)
            if not self.next(")"):
                raise Bad("a bracket is open")
            return one
        if self.i >= len(self.parts) or self.parts[self.i][0] == "sign":
            raise Bad("a number is missing")
        kind, what = self.parts[self.i]
        self.i += 1
        if kind == "number":
            return kind, what
        if self.next("("):
            if what not in FUNCTIONS:
                raise Bad(f"no function {what}")
            inside = [self.compare(deep + 1)]
            while self.next(","):
                inside.append(self.compare(deep + 1))
            _, low, high = FUNCTIONS[what]
            if not self.next(")") or not low <= len(inside) <= high:
                raise Bad(f"{what} is not written right")
            return "do", what, inside
        if what not in self.names:
            raise Bad(f"no figure {what}")
        self.uses.add(what)
        return "name", what

    # --- working it out ----------------------------------------------------------------------------------------------------------------
    def of(self, values: dict) -> float | None:
        """None: there is no answer. Endless, when it never happens."""
        try:
            out = self.work(self.tree, values)
            return None if out is None or isinstance(out, complex) or math.isnan(out) else float(out)
        except (ArithmeticError, ValueError, TypeError):
            return None

    def work(self, one, values):
        kind = one[0]
        if kind == "number":
            return one[1]
        if kind == "name":
            if (v := values.get(one[1])) is None:
                raise ValueError(one[1])
            return v
        if kind == "do":
            if one[1] == "if":
                return self.work(one[2][1 if self.work(one[2][0], values) else 2], values)
            return FUNCTIONS[one[1]][0](*(self.work(x, values) for x in one[2]))
        a, b = self.work(one[1], values), self.work(one[2], values)
        return math.pow(a, b) if kind == "^" else SIGNS[kind](a, b)
