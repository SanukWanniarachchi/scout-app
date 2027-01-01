"""“Show me how”: he leads you through a program, button by button. Claude makes the plan once; finding each button is done here. He never presses anything himself."""

from __future__ import annotations

import ctypes
import difflib
import re
import time
from ctypes import wintypes

import ask as claude_asks
import claude
import page
import windows
from jobs import Final
from life import clamp, crosses
from parts import Part

KINDS = {50000: "button", 50002: "tick box", 50003: "drop-down list", 50004: "text box", 50005: "link", 50007: "list item", 50011: "menu item", 50013: "choice", 50015: "slider", 50016: "number box", 50019: "tab", 50024: "tree item", 50031: "button"}
MOST = 260  # controls that Claude hears of
PLAN = ('{"possible":true,"title":"the goal in max 6 words","steps":[{"id":12,"name":"the name of the control, exactly as the program shows it","where":"in which tab, menu or panel it is, max 8 words","say":"what to do, max 14 words","how":"click|type|key|look"}],"note":"one thing worth knowing, or empty"}\n'
        "The user wants to be led through a program. Give the shortest reliable way, 1 to 9 steps, one control in each step. The list shows the controls that can be seen NOW, with their numbers: give the id when the step uses one of them, else 0 and the exact name it will have once it is there. "
        "how: click for pressing one control, type for filling something in, key for a key combination, look for anything without a control. Start from what is on the screen now, and go by this version of the program. "
        "Steps that delete, pay, send or publish say so plainly in their words. If it can't be done in this program, set possible to false, leave steps empty and tell in the note where it can be done.")


def plain(name: str) -> str:
    name = re.sub(r"\s*\((?:ctrl|alt|shift|win)\+[^)]*\)|\t.*$|\s+(?:ctrl|alt|shift)\+\S+$", "", name.replace("&", ""), flags=re.I)
    return " ".join(re.sub(r"[^\w+#%/ -]", " ", name).casefold().split())


def windows_of(hwnd: int) -> list[int]:
    """That window, and the menus and boxes of the same program that are open over it. The last opened first."""
    pid, out = wintypes.DWORD(), []
    windows.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(one, _):
        its = wintypes.DWORD()
        windows.user32.GetWindowThreadProcessId(wintypes.HWND(one), ctypes.byref(its))
        if its.value == pid.value and windows.user32.IsWindowVisible(wintypes.HWND(one)) and one != hwnd:
            a, b, c, d = page.frame(one)
            owner = windows.user32.GetWindow(wintypes.HWND(one), 4)
            if c - a > 20 and d - b > 12 and (owner or c - a < 900):
                out.append(one)
        return True
    windows.user32.EnumWindows(each, 0)
    return [*out[:6], hwnd]


def elements(hwnd: int, most: int = 900) -> list[tuple]:
    """(the element, its name, its kind) of what can be pressed or filled in and is on the screen."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    for number in (30001, 30003, 30005, 30010, 30022, 30019):  # outline, kind, name, usable, out of sight, password
        ask.AddProperty(number)
    want = None
    for kind in KINDS:
        one = auto.CreatePropertyCondition(30003, kind)
        want = auto.CreateOrCondition(want, one) if want else one
    want = auto.CreateAndCondition(want, auto.CreatePropertyCondition(30022, False))
    found = auto.ElementFromHandle(hwnd).FindAllBuildCache(4, want, ask)
    all_ = [found.GetElement(i) for i in range(min(found.Length, most))]
    return [(el, " ".join((el.CachedName or "").split())[:90], KINDS[el.CachedControlType]) for el in all_]


def controls(hwnd: int) -> list[dict]:
    """What can be pressed or filled in now: {"name", "role", "off", "box" in screen dots, "over": in a menu or box on top}."""
    out = []
    for one in windows_of(hwnd):
        frame = page.frame(one)
        try:
            for el, name, role in elements(one):
                r = el.CachedBoundingRectangle
                if name and r.right - r.left > 3 and r.bottom - r.top > 3 and frame[0] - 8 <= (r.left + r.right) / 2 <= frame[2] + 8 and frame[1] - 8 <= (r.top + r.bottom) / 2 <= frame[3] + 8:
                    out.append({"name": name, "role": role, "off": not el.CachedIsEnabled, "box": (r.left, r.top, r.right, r.bottom), "over": one != hwnd})
        except (page.ui_error(), OSError, ValueError):
            continue
    return out


def all_controls(hwnd: int, seconds: float = 2.0) -> list[dict]:
    """The same, once there are no more coming: a browser that is asked for the first time tells only the half of it."""
    seen, until = controls(hwnd), time.monotonic() + seconds
    while time.monotonic() < until:
        time.sleep(.3)
        now = controls(hwnd)
        if len(now) <= len(seen):
            return now or seen
        seen = now
    return seen


def match(step: dict, seen: list[dict]) -> dict | None:
    """The control that a step is about, or nothing. Better nothing than the wrong one."""
    want, best = plain(step["name"]), None
    if not want:
        return None
    for one in seen:
        name = plain(one["name"])
        if not name:
            continue
        if name == want:
            good = 1.0
        elif len(want) > 3 and re.match(re.escape(want) + r"\b", name):
            good = .93
        elif len(name) > 3 and len(name) > len(want) * .6 and re.match(re.escape(name) + r"\b", want):
            good = .9
        else:
            good = difflib.SequenceMatcher(None, name, want).ratio() * .95
        if good < .84:
            continue
        good += .04 * one["over"] - .05 * one["off"] - .03 * (one["role"] in ("list item", "tree item", "link"))
        if step.get("box"):  # there may be more of that name: the one Claude chose
            good += .1 - min(.1, sum(abs(a - b) for a, b in zip(one["box"][:2], step["box"][:2])) / 4000)
        if not best or good > best[0]:
            best = good, one
    return best and best[1]


def make_plan(goal: str, it: dict, seen: list[dict], job, done=()) -> dict:
    """Claude's plan, checked. done: the steps you did already, when he asks a second time."""
    some = sorted(seen, key=lambda c: (not c["over"], c["role"] in ("list item", "tree item", "link")))[:MOST]
    lines = [f"{i}. {c['name']} ({c['role']}{', greyed out' if c['off'] else ''}{', in what is open on top' if c['over'] else ''})" for i, c in enumerate(some, 1)]
    words = f"THE GOAL: {goal}\nProgram: {it['program']}\nWindow title: {it['subject']}\n" + (f"Done already: {'; '.join(done)}. The next control was not found: go on from what is on the screen now.\n" if done else "") + "\nCONTROLS ON THE SCREEN NOW:\n" + "\n".join(lines)
    got = claude.shaped(claude_asks.RULES + PLAN, words, "Show me how", job)
    steps = []
    for s in got.get("steps") if isinstance(got.get("steps"), list) else []:
        if not isinstance(s, dict) or not str(s.get("say") or "").strip():
            continue
        n = s.get("id") if isinstance(s.get("id"), int) else 0
        one = some[n - 1] if 0 < n <= len(some) else None
        steps.append({"name": one["name"] if one else claude_asks.words(s.get("name"), 90), "box": one and one["box"], "where": claude_asks.words(s.get("where"), 70), "say": claude_asks.words(s.get("say"), 140), "how": s.get("how") if s.get("how") in ("click", "type", "key", "look") else "click"})
    note = claude_asks.words(got.get("note"), 260)
    if not steps:
        raise Final("I can't lead you there from here", note or "Open the program you want to do it in, and ask again.")
    return {"title": claude_asks.words(got.get("title"), 60) or goal[:60], "steps": steps[:9], "note": note}


class Lead:
    def __init__(self, goal: str, it: dict, plan: dict, said: str) -> None:
        self.goal, self.it, self.plan, self.said = goal, it, plan, said
        self.at, self.message, self.job, self.one, self.boxes, self.since, self.again, self.held, self.lost = 0, None, None, None, [], 0.0, 0, False, False
        self.done = []

    @property
    def step(self) -> dict:
        return self.plan["steps"][self.at]


class Leads(Part):
    """Part of Skills."""
    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.lead = None

    def do_how(self, ask, said: str) -> None:
        hwnd = self.skills.in_front()
        if not hwnd:
            self.talk.words("In which program?", "Click the window you want to do it in, and ask again.", said=said, reply=True, mood="ask", life=8)
            return
        goal = ask.what

        def work(job):
            it = windows.about(hwnd, False)
            if windows.private(it["title"], it["exe"]):
                raise Final("I leave this window alone", "It is a private window or a password program.")
            it.update(program=windows.called(it["exe"]))
            seen = all_controls(hwnd)
            job.tell(it["program"])
            return it, make_plan(goal, it, seen, job)

        def done(m, got):
            self.end_lead()
            self.lead = Lead(goal, *got, said)
            self.skills.remember_place()
            self.lead.message = m
            self.lead.job = self.jobs.go("", self.watch_for(self.lead), lambda _, got: None, quiet=True)
            self.show_step()
        self.jobs.go("Working out the way", work, done, said)

    def watch_for(self, lead: Lead):
        """In a thread: looks for the button of this step, over and over, for as long as he leads you."""
        def work(job):
            while job.going:
                at, start = lead.at, time.perf_counter()
                try:
                    front = windows.user32.GetForegroundWindow() or lead.it["hwnd"]
                    seen = controls(front if windows.program(front) == lead.it["exe"] else lead.it["hwnd"])
                    self.skills.found_step.emit(lead, at, match(lead.step, seen), [c["box"] for c in seen])
                except (page.ui_error(), OSError, ValueError, IndexError) as e:
                    print("Looking for the button:", repr(e), flush=True)
                job.over.wait(max(.35, 2 * (time.perf_counter() - start)))  # never more than a third of the time
        return work

    def show_step(self) -> None:
        lead = self.lead
        lead.one, lead.since, lead.held, lead.lost = None, self.talk.now, False, False
        n, last = len(lead.plan["steps"]), lead.at == len(lead.plan["steps"]) - 1
        lead.message.say(lead.step["say"], f"Step {lead.at + 1} of {n}" + (f", {lead.step['where']}" if lead.step["where"] else ""), [("Done" if last else "Next", lambda m: self.next_step()), ("Stop", lambda m: self.end_lead(True))], said="", reply=True, mood="point", seconds=1.6)

    def next_step(self) -> None:
        lead = self.lead
        if not lead:
            return
        lead.done.append(lead.step["say"])
        if lead.at + 1 < len(lead.plan["steps"]):
            lead.at += 1
            self.show_step()
            return
        m, note, title = lead.message, lead.plan["note"], lead.plan["title"]
        self.end_lead()
        m.say("That was all of it", note or title, said="", reply=True, life=8, mood="done", seconds=1.8)

    def end_lead(self, away: bool = False) -> None:
        lead, self.lead = self.lead, None
        if lead:
            self.jobs.stop(lead.job)
            self.skills.marks.off()
            self.skills.go_back()
            if away:
                lead.message.put()

    def do_next(self, ask, said: str) -> None:
        if self.lead:
            self.next_step()
        elif self.skills.walk.walk_by(1):
            pass
        else:
            self.skills.mind.astray(said, "Kettle isn't showing the user steps or pages at the moment, so there is no next one.", lambda: self.talk.words("I'm not showing you anything now", "Say “show me how to…” and what you want to do.", said=said, reply=True, life=7, mood="ask"))

    def saw(self, lead: Lead, at: int, one: dict | None, boxes: list) -> None:
        """From the thread: where the button of this step is now."""
        if lead is not self.lead or at != lead.at:
            return
        k = self.him.devicePixelRatio()
        logical = lambda b: tuple(v / k for v in b)
        lead.boxes = [logical(b) for b in boxes]
        if not one:
            if lead.one and lead.one["pressed"]:  # it went away because you used it
                return self.next_step()
            lead.one = None
            self.skills.marks.off()
            if not lead.lost and self.talk.now - lead.since > 4 and lead.step["how"] in ("click", "type") and lead.step["name"]:
                self.not_found()
            return
        box, before = logical(one["box"]), lead.one
        lead.one = {**one, "box": box, "pressed": before["pressed"] if before else False}
        if lead.lost:
            lead.lost = False
            self.show_step()
            lead.one = {**one, "box": box, "pressed": False}
        self.skills.marks.ring(box)
        if not before or sum(abs(a - b) for a, b in zip(box, before["box"])) > 6:
            self.stand_by(box, lead.boxes)

    def not_found(self) -> None:
        lead = self.lead
        lead.lost = True
        lead.message.say(lead.step["say"], f"I can't see “{lead.step['name'][:40]}” here." + (f" It should be {lead.step['where']}." if lead.step["where"] else ""), [("Look again", lambda m: self.other_way()), ("Next", lambda m: self.next_step()), ("Stop", lambda m: self.end_lead(True))], reply=True, mood="ask", seconds=1.6)

    def other_way(self) -> None:
        """The program is not as Claude thought: a new plan from what is on the screen now. Only when you ask for it."""
        lead = self.lead
        self.jobs.stop(lead.job)
        self.skills.marks.off()

        def work(job):
            front = windows.user32.GetForegroundWindow() or lead.it["hwnd"]
            hwnd = front if windows.program(front) == lead.it["exe"] else lead.it["hwnd"]
            return make_plan(lead.goal, lead.it, controls(hwnd), job, lead.done or ["nothing yet"])

        def done(m, plan):
            if self.lead is not lead:
                return
            lead.plan, lead.at, lead.message = plan, 0, m
            lead.job = self.jobs.go("", self.watch_for(lead), lambda _, got: None, quiet=True)
            self.show_step()
        self.jobs.go("Looking again", work, done, lead.said, lead.message)

    def lead_step(self, dt: float) -> None:
        """Every picture while he leads: did you press it?"""
        lead = self.lead
        if not lead:
            return
        if not lead.message.out and not lead.message.job:
            return self.end_lead()  # you put it away
        down, (x, y) = self.him.pressing(), self.him.pointer()
        one = lead.one
        if one and lead.step["how"] == "click":
            a, b, c, d = one["box"]
            if down and not lead.held and a - 2 <= x <= c + 2 and b - 2 <= y <= d + 2 and not self.him.grip:
                one["pressed"] = True
            elif not down and one["pressed"] and lead.held:
                lead.held = False
                return self.next_step()
        lead.held = down

    # --- where he stands ---------------------------------------------------------------------------------
    def stand_by(self, box: tuple, boxes: list) -> None:
        place = self.place_by(box, boxes)
        if place and (abs(place[0] - self.him.x_) > 3 or abs(place[1] - self.him.y_) > 3):
            self.him.step_aside(*place, shows=True)

    def place_by(self, box: tuple, boxes: list) -> tuple | None:
        """Beside that button: he covers neither it nor another, and his words stay off it."""
        him = self.him
        s, a = him.size_, him.screen_()
        left, top, right, bottom = box
        near = [b for b in boxes if crosses(b, (left - 420, top - 320, right + 420, bottom + 320)) and (b[2] - b[0]) * (b[3] - b[1]) < 60_000]
        xs = sorted({clamp(him.x_, left + 4, right - 4), (left + right) / 2, left - s * .5, right + s * .5, left - s * .9, right + s * .9, left - s * 1.5, right + s * 1.5, left - s * 2.4, right + s * 2.4})
        ys = sorted({top - 1, top - s * .3, bottom, bottom + s * .3, bottom + s * .7, bottom + s * 1.05, bottom + s * 1.5, bottom + s * 2.1, top - s * .7})
        best, blank = None, self.skills.stands.blank()
        for x in xs:
            for y in ys:
                if not (a[0] + s * .5 <= x <= a[2] - s * .5 and a[1] + s * .95 <= y <= a[3] - 2):
                    continue
                me = him.body(x, y)
                if crosses(me, box, -1):
                    continue
                bad = 9000 * sum(crosses(me, b, 1) for b in near if b != box) + math_far(x, y, box) + .15 * abs(x - him.x_)
                for zone in self.talk.zones_at(x, y):
                    bad += 20_000 * crosses(zone, box, -4) + 40 * sum(crosses(zone, b) for b in near)
                if blank:
                    bad += .15 * self.skills.stands.hides(x, y, blank)
                if best is None or bad < best[0]:
                    best = bad, x, y
        return best and best[1:]


def math_far(x: float, y: float, box: tuple) -> float:
    return ((max(box[0] - x, 0, x - box[2])) ** 2 + (max(box[1] - y, 0, y - box[3])) ** 2) ** .5
