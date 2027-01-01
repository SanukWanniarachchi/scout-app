"""What Kettle can do when you ask. understood() in words.py gives a word such as "where"; the function of that name in one of the parts below does it."""

from __future__ import annotations

import threading
import time

from PyQt6.QtCore import QObject, pyqtSignal

import apps
import claude
import library
import page
import selection
import store
import windows
from jobs import Final, Jobs
from notes import Notes
from against import Against
from blank import Clearing
from clipboard import ClipWatch
from connected import Connected
from forms import Forms
from facts import Facts
from profile import Profile
from reach import Hands
from past import Past, Watcher
from recall import Recall
from showing import Showing
from subjects import Subjects
from clocks import Clocks
from doing import Doing
from filing import Filing
from finding import Finding
from guards import Guards
from handin import HandIn
from handy import Things
from inplace import InPlace
from keepmarks import KeepMarks
from light import Light
from landing import Landed, Landing
from lead import Leads
from looks import Looks
from marks import Marks
from heard import Heard
from meant import Meant
from mind import Mind
from offer import Offer
from pins import Pins
from oldpages import KeptPages
from patches import Patches
from spot import Spots
from steps import Steps
from walk import Walk
from where import Where
from wrong import Wrong
from whatif import Tries
from back import Back, Open
from tellme import TellMe
from tidying import Tidying
from totable import ToTable
from undo import Undoing, Undos


PARTS = dict(offers=Offer, undo=Undoing, filing=Filing, tidying=Tidying, landing=Landing, finding=Finding, handin=HandIn, against=Against, keepmarks=KeepMarks, walk=Walk, wrong=Wrong, whatif=Tries, totable=ToTable, forms=Forms, back=Back, tellme=TellMe, reach=Hands, meant=Meant, steps=Steps, mind=Mind, recall=Recall, showing=Showing, handy=Things, leads=Leads, looks=Looks, spot=Spots, inplace=InPlace, guards=Guards, doing=Doing, clocks=Clocks, stands=Clearing, where=Where, pins=Pins, clipboard=ClipWatch)


class Skills(QObject):
    """What all parts share, and the way to each of them: skills.spot, skills.filing and so on. A part never keeps anything here."""
    PARTS = PARTS
    here = pyqtSignal(object)  # you have settled in a window
    drawn = pyqtSignal()  # a page that moves has a new picture
    found_step = pyqtSignal(object, int, object, object)  # where the next button is, while he leads you

    def __init__(self, talk, folder) -> None:
        super().__init__(talk)
        self.talk, self.him, self.folder = talk, talk.him, folder
        self.jobs, self.past, self.notes, self.watcher = Jobs(self.him), Past(folder), Notes(folder), None
        self.profile = Profile(folder)
        self.facts, self.subjects, self.connected = Facts(folder, self.profile), Subjects(folder), Connected(folder)
        self.undos, self.landed, self.library = Undos(folder), Landed(folder), library.Library(folder)
        self.can = {}  # "do_where": the part that does it
        for name, kind in PARTS.items():
            setattr(self, name, one := kind(self))
            for what in dir(kind):
                if what.startswith(("do_", "undo_")) and self.can.setdefault(what, one) is not one:
                    raise TypeError(f"Two parts have {what}")
        self.likes = store.read(folder / "likes.json", {}, dict)
        self.open_ = Open(folder, self.past, lambda: self.likes.get("past", True) is not False)
        self.obey()
        self.rule = ""  # the words, when a rule and not Claude chose what he does now
        self.stood = None  # where he was before he went to show you something
        self.log = Heard(folder, self.likes)
        self.kept = KeptPages(folder)
        self.marks = Marks(type(talk.him.sheet)())
        self.patches = Patches(type(talk.him.sheet)())
        self.glow = talk.him.glow = Light(talk.him)
        self.found_step.connect(self.leads.saw)
        self.drawn.connect(self.spot.along)
        self.window = None  # the window you are in, as windows.about() tells it

    def start(self) -> None:
        self.clocks.load_timers()
        threading.Thread(target=lambda: setattr(self.talk.memory, "programs", tuple(apps.likely())), daemon=True, name="Kettle programs").start()  # not where files are written: what he reads next would wait for it
        self.back.begin_open()
        self.watcher = Watcher(self.in_front, self.him.quiet, self.open_.look)
        self.watcher.came.connect(self.came)
        self.watcher.stayed.connect(self.stayed)
        self.watcher.start()
        self.landing.watch_landing()
        self.tellme.load_waits()
        self.finding.start_library()
        self.clipboard.sync()

    def step(self, dt: float) -> None:
        """Every picture."""
        self.leads.lead_step(dt)
        self.steps.chain_step(dt)
        self.clocks.clocks_step()
        self.back.back_step()
        self.tellme.waits_step(dt)
        self.spot.step_pointing(dt)
        self.inplace.step_over(dt)
        self.stands.keep_clear()
        self.marks.hush = not self.spot.pointing and not self.marks.words and time.perf_counter() - self.him.scroll_at < .4
        self.marks.step(dt)
        self.glow.step(dt)

    @staticmethod
    def now() -> float:
        return time.perf_counter()

    def remember_place(self) -> None:
        """Before he goes to show you something."""
        if not self.stood:
            self.stood = self.him.key, dict(self.him.spot)

    def go_back(self) -> None:
        """To where he stood before, if you are still in that window and did not put him somewhere else."""
        him, (key, spot) = self.him, self.stood or (None, None)
        self.stood = None
        if spot and him.key == key and him.mode in ("stand", "hop") and him.spot.get("shows") and spot["how"] != "float":  # to his edge. In the air one place is as good as another, and for where you put him see stands.py
            self.stands.is_moving_him(*him.where(spot, him.host(him.known_front)))
            him.go(spot)
            him.spots[him.key], him.fresh = spot, True

    def end(self) -> None:
        self.leads.end_lead()
        self.spot.stop_pointing(back=False)
        self.inplace.end_over()
        self.patches.gone()
        self.marks.gone()
        self.glow.gone()
        self.tellme.end_waits()
        self.jobs.end()
        if self.watcher:
            self.watcher.end()
        if self.landing.landing:
            self.landing.landing.end()
        if self.finding.shelf:
            self.finding.shelf.end()
        self.clipboard.end()

    def new_sentence(self) -> None:
        """What was highlighted, and where you were, counts from now on afresh."""
        selection.let_go()
        self.steps.said_in = self.in_front()

    def in_front(self) -> int:
        return self.him.known_front[0] or 0

    def like(self, name: str, value) -> None:
        """A small thing he remembers for next time, such as the language you want."""
        if self.likes.get(name) == value:
            return
        self.likes[name] = value
        store.soon(self.folder / "likes.json", self.likes)

    def do(self, ask, said: str) -> bool:
        """False: that is nothing he can do."""
        one = self.can.get(f"do_{ask.do}")
        if one:
            getattr(one, f"do_{ask.do}")(ask, said)
        return bool(one)

    def obey(self) -> None:
        """What you switched off in the settings is off everywhere, from this one place."""
        claude.ON, page.SEND = self.likes.get("claude", True) is not False, self.likes.get("picture", True) is not False
        self.clipboard.sync()

    def about_front(self, then, said: str, what: str) -> None:
        """then(what is known of the window you are in). It asks the window for its address, so it takes a moment."""
        hwnd = self.in_front()
        if not hwnd:
            self.talk.words("There is no window in front", f"Click the window you want {what}, and say it again.", said=said, reply=True, mood="fail", life=7)
            return

        def work(job):
            it = windows.about(hwnd, True)
            if windows.private(it["title"], it["exe"]):
                raise Final("I leave this window alone", "It is a private window or a password program.")
            return it
        self.jobs.go("", work, lambda _, it: then(it), said, quiet=True)

    def came(self, it: dict) -> None:
        self.window = it
        self.here.emit(it)
        self.pins.pinned(it)

    def stayed(self, it: dict, seconds: float) -> None:
        if self.likes.get("past", True) is not False:
            self.past.add(it, seconds)
