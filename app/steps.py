"""One step at a time: he does it, looks at what really happened, and goes on from there.

What goes wrong goes to Claude, with what was done and what he saw, and Claude may choose another way. What was done is never
done again for the same sentence, what failed only after something else was done, and after a few tries he says what went wrong."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field, replace

import arrive
import meant
import mind
import selection
import windows
from jobs import Final, Trouble
from words import Ask
from parts import Part

MENDS, ROUNDS = 3, 6  # how often he may try another way, and how often he may look and go on, for one sentence
TRIES = 3  # so often he asks Windows to put the window in front that the next step is about
AGAIN = {"media", "volume", "undo"}  # twice is something else than once


@dataclass(eq=False)
class One:
    """A step, and what came of it."""
    ask: Ask
    ok: bool = True
    heard: list = field(default_factory=list)  # what he told you about it
    seen: str = ""   # what he saw happen
    window: int = 0  # the window that it opened
    made: list = field(default_factory=list)  # the names of the files that it made
    final: bool = False  # it went wrong, and there is no other way
    asks: object = None  # the card on which he asked you something before he does it


@dataclass(eq=False)
class Asked:
    """One sentence of yours, with all he does for it."""
    text: str
    said: str
    run: int
    sure: bool = True
    done: list = field(default_factory=list)
    todo: list = field(default_factory=list)
    look: str = ""       # what has to be seen after that, before Claude can go on
    mends: int = 0
    rounds: int = 0
    mending: bool = False
    brought: int = 0     # how often he has put the window in front that the last step opened
    since: float = 0.0
    quiet: float = 0.0
    front: int = 0       # the window that was in front when you said it


def mark(step: Ask) -> tuple:
    """Two steps with the same mark do the same."""
    return step.do, step.what.casefold().strip(" .?!"), step.who.casefold(), step.look.casefold(), tuple(i["name"] if isinstance(i, dict) else str(i) for i in step.things or [])


def told(step: Ask) -> str:
    all_ = [i["name"] for i in step.things or [] if isinstance(i, dict)]
    names = ", ".join(all_[:6]) + (f" and {len(all_) - 6} more" if len(all_) > 6 else "")
    return " ".join(filter(None, (step.do, step.what and f"“{step.what[:120]}”", step.who and f"({step.who})", names or step.look)))


def in_front_of_you(step: Ask) -> bool:
    """Is this step done in the window that is in front, whichever that is? Then it has to be the right one."""
    takes = mind.CAN.get(step.do, ("",))[0]
    if step.do in ("arrange", "closewindow"):
        return not step.who
    return takes == "window" or step.do in ("closetab", "video") or takes == "things" and not step.things and not meant.FILE.search(step.on)


class Steps(Part):
    """Part of Skills."""

    chain: Asked | None = None  # the sentence that isn't finished yet
    made_last = None  # the files he made in this step
    said_in = 0       # the window that was in front when you said the last sentence
    now_step = None   # (Asked, One) while something of that step is being done or told

    @contextmanager
    def during(self, step):
        """All that is said and started in here belongs to that step."""
        was, self.now_step = self.now_step, step
        try:
            yield step
        finally:
            self.now_step = was

    def first(self, ask: Ask, text: str, said: str) -> tuple:
        """A step on its own, from a rule or a button."""
        req = Asked(text, said, self.talk.run, front=self.said_in)
        req.done.append(One(ask))
        return req, req.done[0]

    def noted(self, title: str, text: str, mood: str) -> None:
        """Each card with an answer: what he told you is what came of the step."""
        if self.now_step:
            one = self.now_step[1]
            one.heard = [*one.heard, f"{title}. {text}"[:400]][-3:]
            if mood == "fail":
                one.ok = False

    # --- opening, and looking whether it opened ----------------------------------------------------------------
    def sees_open(self, it: dict, said: str, start) -> None:
        """start() opens it. Then he looks out for it, and says so if something else came of it."""
        before, step = arrive.look(), self.now_step
        if start() is False:
            return

        def done(_, came):
            if step:
                step[1].window, step[1].seen = came.hwnd, {"": "It is open", "likely": "A window came up", "asks": "Windows asks with which program to open it"}[came.how] + f": “{came.title}”"
            if came.how == "asks":
                self.talk.words("Windows asks you something", f"Choose there which program opens {it['name'][:50]}.", life=9, reply=False, mood="ask")
        self.jobs.go("", lambda job: arrive.wait(it, before, lambda: job.going), done, said, quiet=True)

    # --- what went wrong ---------------------------------------------------------------------------------------
    def wrong_with(self, req: Asked) -> str:
        return "\n".join(f"- {told(o.ask)}: {' '.join(o.heard) or 'it did not work'}" for o in req.done if not o.ok)

    def done_of(self, req: Asked) -> str:
        return "\n".join(f"- {told(o.ask)}: " + "; ".join(filter(None, (o.seen, " ".join(o.heard), o.made and f"it made {', '.join(o.made)}"))) for o in req.done if o.ok and (o.seen or o.heard or o.made or req.todo or len(req.done) > 1))

    def can_mend(self, req: Asked, trouble: Trouble | None = None) -> bool:
        return not isinstance(trouble, Final) and req.mends < MENDS and req.run == self.talk.run

    def mend(self, step, trouble: Trouble, m, show) -> bool:
        """Something went wrong in this step. True: he looks for another way first, and show() tells what went wrong if there is none."""
        req, one = step
        one.ok, one.final = False, True  # this is asked once for each step
        if not self.can_mend(req, trouble):
            return False
        one.heard = [f"{trouble.title}. {trouble.text}".strip()]
        if m and m.out:
            m.say("That didn't work", "Let me see if there is another way.", bar=True, reply=True)

        def none(why):
            with self.during(step):
                show()
        self.another_way(req, none, m)
        return True

    def another_way(self, req: Asked, none, m=None) -> None:
        req.mends, req.mending, req.quiet = req.mends + 1, True, 0.0
        if not self.talk.state:
            self.talk.pose("thinking")
        self.skills.log.note("wrong", self.wrong_with(req).replace("\n", " "))
        self.skills.mind.work_it_out(req.text, req.said, req.sure, wrong=self.wrong_with(req), instead=none, req=req, card=m)

    def new_only(self, req: Asked | None, steps: list) -> list:
        """Without what was done for this sentence already, and without what failed, unless something else was done since: Word can go to the left once it is open."""
        if not req:
            return steps
        done = {mark(o.ask) for o in req.done if o.ok and o.ask.do not in AGAIN}
        failed = set()
        for o in req.done:
            failed = failed | {mark(o.ask)} if not o.ok else set()
        out = []
        for step in steps:
            if mark(step) not in done and (out or mark(step) not in failed):
                out.append(step)
        return out

    # --- one step, or some of them one after the other -----------------------------------------------------------
    def carry(self, steps: list, text: str, said: str, things: list | None = None, req: Asked | None = None, look: str = "") -> None:
        first, rest = steps[0], steps[1:]
        if things is not None:
            first = replace(first, things=things)
        more = req is not None and len([o for o in req.done if o.ok]) > 0
        req = req or Asked(text, said, self.talk.run, front=self.said_in)
        req.todo, req.look, req.mending, req.since, req.quiet = rest, look, False, self.talk.now, 0.0
        self.chain = req if rest or look or more else None
        self.start_step(req, first, text if not rest and not more else first.words or first.what or text, said if not rest and not more else first.words or said)

    def start_step(self, req: Asked, step: Ask, text: str, said: str, one: One | None = None) -> None:
        self.made_last, req.brought = None, 0
        if req.done and not one:  # what was highlighted when you said it counts for the first step only: now he has changed something himself
            selection.let_go()
        if one:
            one.ask = step
        else:
            one = One(step)
            req.done.append(one)
        self.talk.carry(step, text, said, step=(req, one))

    def made_of(self, req: Asked) -> list:
        """What R stands for: the files that the last step made, or the thing it was about."""
        return list(self.made_last or ([self.talk.this] if self.talk.this and req.done else []))

    def looked_up(self, step: Ask, job) -> Ask:
        return mind.looked_up(step, self.talk.memory, job, self.skills.mind.near)

    @staticmethod
    def with_made(step: Ask, made: list) -> Ask:
        if not step.things or "R" not in step.things:
            return step
        if not made:
            raise Final("The step before made no file")
        return replace(step, things=[*made, *(i for i in step.things if i != "R")])

    def chain_step(self, dt: float) -> None:
        """Every picture: is this step over, and may the next one begin?"""
        req, talk = self.chain, self.talk
        if req and req.mending:
            req.quiet = 0.0 if self.jobs.all or talk.state else req.quiet + dt
            if req.quiet > 3:  # no answer is on its way any more
                self.chain = None
        if not req or req.mending:
            return
        one = req.done[-1]
        if one.asks:
            if one.asks.out:
                req.quiet = 0.0
                return
            one.asks, one.ok, one.final, one.heard = None, False, True, ["The user didn't want this."]  # you put the question away: that is a no, also for what comes after it
        if not one.ok and not self.jobs.all:
            if one.final or not self.can_mend(req):
                return self.stop_there(req)
            one.final, cards = True, [m for m in talk.list if m.out and m.mood == "fail"]  # he has told you already: another way takes the place of that
            return self.another_way(req, lambda why: None, cards[-1] if cards else None)
        asking = any(m.out and (m.waits or m.mood == "ask") for m in talk.list) or bool(self.skills.meant.which_card and self.skills.meant.which_card.out)
        req.quiet = 0.0 if self.jobs.all or talk.state or asking or talk.now - req.since < .3 else req.quiet + dt
        if talk.now - req.since > 3600:
            self.chain = None
        elif req.quiet > .7:
            if self.made_last:
                one.made = [i["name"] for i in self.made_last]
            if (req.todo or req.look) and one.window and self.skills.in_front() != one.window and not req.brought:  # what comes next is about what this step opened
                req.brought, req.quiet = 1, 0.0
                windows.bring(one.window)
            elif req.todo and req.brought and self.skills.in_front() != one.window and in_front_of_you(req.todo[0]) and self.stays_behind(one.window):
                if req.brought < TRIES:
                    req.brought, req.quiet = req.brought + 1, 0.0
                    windows.bring(one.window)
                else:  # never in the window that happens to be there
                    talk.words("I can't get that window in front", "Click it once, and say again what I should do there.", life=12, reply=False, mood="fail")
                    self.stop_there(req)
            elif req.todo:
                step, req.todo = req.todo[0], req.todo[1:]
                self.next_of_chain(req, step)
            elif req.look and req.rounds < ROUNDS:
                self.go_on_from(req)
            else:
                self.chain = None

    def stays_behind(self, hwnd: int) -> bool:
        """It is still there, and what is in front is of another program."""
        return bool(windows.program(hwnd)) and windows.program(self.skills.in_front()) != windows.program(hwnd)

    def stop_there(self, req: Asked) -> None:
        self.chain = None
        if req.todo or req.look:
            self.talk.words("So I stopped there", f"Not done: {', then '.join([s.words or told(s) for s in req.todo] or ['the rest of it'])}.", life=12, reply=False, mood="fail")

    def go_on_from(self, req: Asked) -> None:
        """The steps up to here are done: Claude sees what came of them, and goes on."""
        def over(why):
            self.chain = None
            if why:
                self.talk.words("So I stopped there", f"{why.title}. {why.text}".strip(), life=12, reply=False, mood="fail")
        req.rounds, req.mending, req.quiet = req.rounds + 1, True, 0.0
        self.talk.pose("thinking")
        self.skills.mind.work_it_out(req.text, req.said, req.sure, instead=over, req=req)

    def next_of_chain(self, req: Asked, step: Ask) -> None:
        req.quiet, req.since, made, one = 0.0, self.talk.now, self.made_of(req), One(step)
        req.done.append(one)

        def done(_, now):
            if self.chain is req:
                self.start_step(req, now, now.words or now.what, now.words or req.said, one)
        with self.during((req, one)):
            self.jobs.go("", lambda job: self.looked_up(self.with_made(step, made), job), done, req.said, quiet=True)
