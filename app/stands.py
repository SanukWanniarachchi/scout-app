"""The one place that decides whether he goes somewhere else because of what you read.

- Never while the page moves or you type. Each new scroll starts the wait anew, so down, back and down again is one stretch of reading for him.
- After it at most one move, and only when he and his card cover what is there and there is a free place.
- No free place anywhere: once to the edge of the screen, where he hides least. There he stays, solid, and you can take hold of him.
- While you scroll and something comes under his answer, it folds up to its title, once. After the pause it opens again where nothing comes under it.
  Pointing at it opens it at any time.
- What is free is judged with a wide look: a column of text stays one between its lines, and he keeps in mind where there was text a moment ago.
- To the place he has just left, or straight back the other way, only for much more.
- Where you put him yourself he stays until you read on there. Then he steps aside as from any other place, and he goes back to yours when you are on
  another page and it is free there, or when only his card had made him leave it.
Everything counts as a part of what he covers himself, so it is the same for him alone and for him with a large card."""

from __future__ import annotations

import math
import re
import time

import windows
from parts import Part

REST, LOOK = 2.0, 1.5      # seconds without scrolling or typing before he moves; and before he looks where it is empty, so that he can go at once
MUCH, BETTER = .22, .22    # how much of him and his card must lie on something; how much less that must be somewhere else
CLEAR = .1                 # with so little under it his answer may open again
WALK = 1600                # so many points away costs as much as lying on something entirely
FAR = 12800                # the same with a new card: that comes out anyway, so then he may go further for a clean place
BACK, TURN, SOON = .3, .15, 40.0  # what it costs to go to a place he left less than so many seconds ago, or back the other way
NEW = .19                  # so much less than MUCH and BETTER is enough when a new card comes: then he looks for a good place once
TIRED = .2                 # so much more he must cover, and so much better it must be, when he has already stepped aside in the last SOON seconds
HIMSELF = 5                # he is small beside a large card, so what lies under him counts so many times
HAND = .15                 # what it costs to leave the place where you put him for a card
PLACES = 40                # places weighed in one picture
TOP, TOPS = 90, 1          # the top of a window has its buttons, tabs and address: empty in a picture, but no place to stand; and how much that counts
FORGETS = .8               # what is left at each look of where there was text before
COMES = .2                 # so much of his card must have something under it before it folds up
FIRST, NEXT, LATER = .25, .5, 1.0  # while you scroll with his answer open: when he looks what is under it, how soon again, and how soon after three times nothing
FOLDS = 2                  # when it has folded so often in SOON seconds it stays folded, until he finds a better place or you point at it


class Stands(Part):
    """Part of Skills."""

    seen_text: tuple = (0, None)  # the window, and where there was text in it lately
    left, thought, due, gave_up, stood_in = (), -99.0, None, -99.0, None
    passing: tuple = (0, None, -99.0)  # what he saw while the page was moving: the window, what, and when
    began, looks, folded, came_by, folds, to_open, over_at = None, 0, False, (), (), False, None  # this stretch of scrolling; what came under his answer lately; when it folded
    only_now = False  # nowhere is free with what he remembers, so he goes by what stands there now
    yours: dict = {}  # the places you gave him and that he left himself: window -> (the place, the page, and when it was only for a card: since when)
    page_at, page_was = -99.0, ""

    def fresh_place(self) -> None:
        self.seen_text, self.left, self.thought, self.due, self.gave_up, self.stood_in = (0, None), (), -99.0, None, -99.0, None
        self.passing, self.began, self.looks, self.folded, self.came_by, self.folds, self.to_open, self.over_at, self.yours, self.page_at, self.page_was, self.only_now = (0, None, -99.0), None, 0, False, (), (), False, None, {}, -99.0, "", False

    def stirred(self) -> float:
        """When the page last moved, or you last used the wheel or a key."""
        return max(self.him.wheel_at, self.him.scroll_at, self.slid_at)

    def remember_text(self, hwnd: int, blank) -> None:
        """Keeps where there was text the last few times, as long as the window has the same size."""
        was = self.seen_text[1] if self.seen_text[0] == hwnd else None
        if was is not None and was.wide.shape == blank.wide.shape and (was.left, was.top) == (blank.left, blank.top):
            blank.look_back(was, FORGETS)
        self.seen_text = hwnd, blank

    def part(self, zones: list, blank) -> float:
        """How much of these boxes lies on something, 0 to 1: half what is there now, half what tends to be there."""
        if not blank:
            return 0.0
        all_ = bad = 0
        for i, z in enumerate(zones):
            much = 1 if i else HIMSELF
            all_ += much * (z[2] - z[0]) * (z[3] - z[1])
            bad += much * blank.ink(z) if self.only_now else much * (.5 * blank.ink(z) + .5 * max([blank.tends(z), *(b.ink(z) for _, b in self.came_by)]))
        return bad / (all_ or 1)

    def mine(self, x: float, y: float, folded: bool = False) -> list:
        return [self.him.body(x, y), *(self.talk.zones_at(x, y, folded) if self.card_shows() else ())]

    def card_shows(self) -> bool:
        m = self.talk.cur if self.talk.talking else None
        return bool(m and m.out and m.reply and not m.bar)

    def is_moving_him(self, x: float, y: float) -> None:
        """He goes from here to (x, y)."""
        him, now = self.him, time.perf_counter()
        self.left = *((*p,) for p in self.left if now - p[0] < SOON), (now, him.x_, him.y_, x - him.x_)
        if him.spot.get("hand") and him.spot["how"] == "float" and him.key:
            self.yours = {**self.yours, him.key: (dict(him.spot), self.page_name(), now if self.card_shows() and (self.due != "page" or bool(self.skills.spot.pointing)) else None)}
        self.to_open = bool(self.card_shows() and self.talk.cur.small)
        self.talk.meant = (x, y, self.talk.best_corner(x, y, [self.talk.cur.open_size])) if self.card_shows() else None

    def page_name(self) -> str:
        """Which page is in front, without what changes in a title by itself: how many messages wait, whether it is saved."""
        return re.sub(r"[\d()\[\]*•●\s]+", " ", windows.title(self.skills.in_front() or 0)).strip()

    def dear(self, x: float, y: float, now: float) -> float:
        """What it costs him to go there, before what he covers there."""
        him = self.him
        cost = math.hypot(x - him.x_, y - him.y_) / (FAR if self.due == "card" else WALK) + (HAND if him.spot.get("hand") and self.due != "page" else 0)
        lately = [p for p in self.left if now - p[0] < SOON]
        if any(math.hypot(x - p[1], y - p[2]) < 160 for p in lately):
            cost += BACK
        if lately and abs(lately[-1][3]) > 80 and (x - him.x_) * lately[-1][3] < 0 and abs(x - him.x_) > 80:
            cost += TURN
        return cost

    def weighing_places(self, blank, boxes=(), edge: bool = False):
        """In pieces, None as long as he is at it: (the best place, how bad it is there and to go there, how bad it is here, how bad only there).
        edge: only along both sides of the screen, with his card as it is now."""
        him, now, a = self.him, time.perf_counter(), self.him.screen_()

        def shared(z, b) -> float:
            return max(0, min(z[2], b[2]) - max(z[0], b[0])) * max(0, min(z[3], b[3]) - max(z[1], b[1]))

        frame, folded = him.known_front[1], edge and bool(self.talk.cur and self.talk.cur.small)
        head = (frame[0], frame[1], frame[2], frame[1] + TOP) if frame else (0, 0, 0, 0)

        def bad(x, y) -> float:
            zones = self.mine(x, y, folded)
            if shared(zones[0], head) > 60:
                return TOPS + self.part(zones, blank)
            return self.part(zones, blank) + (min(3, sum(shared(z, b) for z in zones for b in boxes) / 400) if boxes else 0)
        left, right, top, low = self.sides(a)
        across = (left, right) if edge else [left + (right - left) * i / 15 for i in range(16)]
        places = sorted((self.dear(x, y, now), x, y) for x in across for y in [top + (low - top) * j / 9 for j in range(10)])
        here, best = bad(him.x_, him.y_), None
        for start in range(0, len(places), PLACES):
            if start:
                yield None
            him.room = a
            try:
                for cost, x, y in places[start:start + PLACES]:
                    if best and cost >= best[0]:
                        break
                    if (one := (cost + (only := bad(x, y)), x, y, only)) and (best is None or one < best):
                        best = one
            finally:
                him.room = None
        yield best[1:3], best[0], here, best[3]

    @staticmethod
    def better_there(there: float, here: float) -> bool:
        """With a new card, or with marks he shows you: is it worth going there?"""
        return there + BETTER - NEW < here

    def sides(self, a: tuple) -> tuple:
        s = self.him.size_
        return a[0] + s * .7, a[2] - s * .7, a[1] + s * 1.1, a[3] - 4

    def settle_place(self) -> None:
        """Every picture."""
        him, talk, hwnd, now = self.him, self.talk, self.skills.in_front(), time.perf_counter()
        judging, self.judging = self.judging, None
        if him.mode == "trip" or him.ghost or him.play and him.leaves:  # on his way: his card hides and comes along
            if self.to_open:
                self.unfold_card()
            return
        m, waits, shows = talk.cur if talk.talking else None, bool(talk.cur and talk.cur.out), self.card_shows()
        if him.grip:
            self.held, self.thought = m, now
            self.left, self.due, self.came_by, self.folds = (), None, (), ()
            self.yours = {k: v for k, v in self.yours.items() if k != him.key}
        if self.skills.spot.pointing and self.skills.spot.pointing.follow and self.skills.spot.pointing.follow.slides:
            self.slid_at = now
        still = now - self.stirred() > REST
        if not waits:
            self.came_by = self.folds = ()
        if self.to_open and him.mode == "stand":
            self.unfold_card()
        if not hwnd or him.home or him.absent or not him.key or him.key[0] != hwnd:
            if self.clear_of and not waits and still:
                self.clear_of = False
                self.skills.go_back()
            self.judged = self.judged if waits else None
            self.stood_in = None
            return
        self.fold_card(m if shows else None, hwnd, now)
        if self.clear_of and not waits:
            if still:
                self.clear_of, self.judged, self.due = False, None, None
                self.skills.go_back()
                self.thought = now
            return
        if not waits:
            self.judged = None
        what = (m, m.title, m.text) if shows else None
        if what and what != self.judged and not m.small:
            self.due = "card"
        elif self.stood_in != him.key:
            self.due, self.thought = "here", now  # what you did in the window before says nothing about this one
        elif not waits and self.due != "home" and self.may_go_home(now):
            self.due = "home"
        elif self.stirred() > self.thought and self.due not in ("card", "home"):
            self.due = "page"
        self.stood_in = him.key
        looks = now - self.stirred() > LOOK
        if talk.state == "thinking" and still and not self.looked_since(self.stirred()):  # so that he has seen it when the answer comes
            self.look_for_blank(hwnd)
        if not self.due:
            return
        if self.skills.spot.pointing and shows and looks and not self.looked_since(self.stirred()):  # spot.py asks what he hides there
            self.look_for_blank(hwnd)
        if self.skills.spot.pointing and shows and m.small and still and self.looked_since(self.stirred()) and him.mode == "stand" and self.can_open():
            self.unfold_card()
        how = him.spot["how"]
        if him.mode != "stand" or him.play or him.grip or self.skills.spot.pointing or self.skills.leads.lead or shows and (m is self.held or m.pause()) and self.due != "card":
            if shows and m is self.held and self.due == "page" and not (him.play or him.grip or self.skills.spot.pointing or self.skills.leads.lead or m.pause()):
                self.held = None  # you read on: from now on it is a place like any other
            return
        if how == "thing" or shows and m is self.held or not shows and (how != "float" or him.spot.get("hand") and self.due != "page" or waits):  # his place is on an edge, or you chose it just now
            self.done_thinking(what, now)
            return
        if not looks:
            return
        if not self.looked_since(self.stirred(), 5 if judging or self.due != "card" else 1):  # another page may have come without a scroll
            self.gave_up = self.gave_up if self.gave_up > max(self.stirred(), 0) else now  # since when he has tried
            if now - self.gave_up > 3:  # this window can't be looked at
                self.unfold_card()
                self.done_thinking(what, now)
            else:
                self.look_for_blank(hwnd)
            return
        if not still:
            return
        blank, small = self.blank(), bool(shows and m.small)
        lately = any(now - p[0] < SOON for p in self.left)
        if self.due == "home":
            home = self.go_home(blank)
            self.done_thinking(what, now)
            if not home:  # then it is a page like any other
                self.thought = -99.0
            return
        more = TIRED if self.due == "page" and lately and not small else -NEW if self.due == "card" else 0
        why = what, him.x_, him.y_, blank, m and m.open_size, self.only_now
        if judging and judging[0] != why:
            judging = None
        if not judging and (small and self.can_open() or not small and self.part(self.mine(him.x_, him.y_), blank) < MUCH + more):
            self.unfold_card()
            self.done_thinking(what, now)
            return
        self.judging = judging or (why, self.weighing_places(blank), False)
        if not (got := next(self.judging[1])):
            return
        (_, _, edge), self.judging, (best, there, here, only) = self.judging, None, got
        if edge:
            self.step_to(best, shows)
            self.to_open = False
        elif only < MUCH and there + (0 if small else BETTER + more) < here:
            self.step_to(best, shows)
        elif only < MUCH and small and self.can_open(MUCH):  # it is hardly better anywhere else
            self.unfold_card()
        elif only >= MUCH and not self.only_now and not lately:
            self.only_now, self.came_by = True, ()
            return
        elif only >= MUCH and not lately and min(abs(him.x_ - x) for x in self.sides(him.screen_())[:2]) > 4:
            self.judging = why, self.weighing_places(blank, edge=True), True
            return
        self.done_thinking(what, now)

    def step_to(self, place: tuple, shows: bool) -> None:
        if shows:
            self.skills.remember_place()
            self.clear_of = True
        self.him.step_aside(*place, **{"shows": True} if shows else {})

    # --- his answer folds up ----------------------------------------------------------------------------------
    def fold_card(self, m, hwnd: int, now: float) -> None:
        """You scroll, and something comes under his answer: only its title stays. Once in each stretch, and never under your pointer."""
        moving = now - self.stirred() < .5 and not self.him.writing
        if not moving and now - self.stirred() > REST:
            self.began, self.looks, self.folded = None, 0, False
        if not m:
            self.over_at = None
            return
        if m.small:
            (x, y), box = self.talk.hand.at or (0, 0), m.box
            over = m.underMouse() and not (x > box[2] - 36 and y < box[1] + 36)  # not on its cross: that would go from under your pointer
            self.over_at = (self.over_at or now) if over else None
            if over and now - self.over_at > .12:
                self.unfold_card()
                self.done_thinking((m, m.title, m.text), now)
            return
        if not moving or self.folded or self.skills.leads.lead or self.talk.state or self.him.mode not in ("stand", "hop") or m.pause() or m.holds is not None or self.him.grip:
            return
        self.began = self.began or now
        seen_in, blank, at = self.passing
        if blank and seen_in == hwnd and at >= self.began:
            boxes = [m.box, *(c.box for c in m.chips if not c.off)]
            if sum(map(blank.ink, boxes)) > COMES * sum((b[2] - b[0]) * (b[3] - b[1]) for b in boxes):
                self.folded, self.came_by = True, (*((t, b) for t, b in self.came_by[-2:] if now - t < SOON), (now, blank))
                self.folds = *(f for f in self.folds if now - f < SOON), now
                m.fold_up()
                return
        if now - self.began > FIRST and now - at > (NEXT if self.looks < 3 else LATER):
            self.looks += 1
            self.look_for_blank(hwnd, passing=True)

    def unfold_card(self) -> None:
        self.to_open = False
        if (m := self.talk.cur) and m.small:
            m.open_up()

    def can_open(self, much: float = CLEAR) -> bool:
        """Is there hardly anything under it where he stands, and has it not folded again and again?"""
        zones = self.mine(self.him.x_, self.him.y_)
        if self.skills.spot.pointing and any(min(z[2], b[2]) - max(z[0], b[0]) > 3 and min(z[3], b[3]) - max(z[1], b[1]) > 3 for rows in self.skills.spot.pointing.was.values() for b in rows for z in zones):
            return False
        return self.part(zones, self.blank()) < much and len(self.folds) < FOLDS

    # --- back to the place you gave him ---------------------------------------------------------------------------
    def may_go_home(self, now: float) -> bool:
        """You put him somewhere in this window, he left it himself, and now you are on another page, or it was only for a card that is gone."""
        him = self.him
        if him.key not in self.yours or not him.spot.get("aside") or now - self.page_at < 1:
            return False
        self.page_at = now
        _, page, card = self.yours[him.key]
        name = self.page_name() or page
        if name != page and name != self.page_was:  # another page: what he remembers of the one before doesn't count here
            self.page_was, self.slid_at, self.seen_text = name, now, (0, None)
        return card is not None or bool(page) and name != page

    def go_home(self, blank) -> bool:
        him = self.him
        spot, _, card = self.yours[him.key]
        at = him.where(spot, him.host(him.known_front) if spot["host"] == him.spot["host"] else him.known_front[1])
        if card is not None and self.stirred() < card or self.part([him.body(*at)], blank) < MUCH:  # you haven't read on since then, or it is free
            self.is_moving_him(*at)
            him.go(spot)
            him.spots[him.key], him.fresh = spot, True
            self.yours = {k: v for k, v in self.yours.items() if k != him.key}
            return True
        self.yours = {**self.yours, him.key: (spot, self.page_name(), None)}  # not free on this page either: he asks again on the next one
        return False

    def hides_much(self) -> bool:
        """While he shows you something: has so much else come under him and his card that he had better go?"""
        m, still = self.talk.cur, time.perf_counter() - self.stirred() > REST
        if not still or not self.looked_since(self.stirred()):
            return False
        return bool(m and m.small) or self.part(self.mine(self.him.x_, self.him.y_), self.blank()) > MUCH + (TIRED if self.stirred() > self.thought else 0)

    def looked_since(self, at: float, old: float = 5) -> bool:
        """Has he seen this window since then, and no more than so many seconds ago?"""
        hwnd, blank, when = self.seen_blank
        return hwnd == self.skills.in_front() and blank is not None and when > at and time.perf_counter() - when < old

    def done_thinking(self, what, now: float) -> None:
        self.judged, self.due, self.thought, self.gave_up, self.only_now = what or self.judged, None, now, -99.0, False
