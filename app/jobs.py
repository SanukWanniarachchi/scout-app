"""Slow work beside him, so he never stands still for it. One job is one message: it says what he is doing, can be stopped, and becomes the answer."""

from __future__ import annotations

import itertools
import threading
import time
import traceback

from PyQt6.QtCore import QObject, pyqtSignal

import atwork
import windows


class Trouble(Exception):
    """Something that can't be done, in plain words for you: a title and perhaps a second line."""

    def __init__(self, title: str, text: str = "") -> None:
        super().__init__(title)
        self.title, self.text = title, text


class Final(Trouble):
    """And no other way would help: he says it at once."""


NUMBERS = itertools.count(1)


class Job:
    def __init__(self, jobs, message, said: str, quiet: bool = False) -> None:
        self.jobs, self.message, self.said, self.quiet, self.over = jobs, message, said, quiet, threading.Event()
        self.soft = self.halted = False  # soft: Stop lets it end by itself, so that it can still tell how far it got
        self.number = next(NUMBERS)  # a later one has a higher number
        self.began = time.time()
        self.front = 0  # the window you were in when it began
        self.step = None  # the step of your sentence that it belongs to, see steps.py
        self.title, self.rows = "", []  # what atwork.py shows of it
        self.rule = ""  # the words, when a local rule (not Claude) started this job

    @property
    def going(self) -> bool:
        return not self.over.is_set()

    def tell(self, words: str) -> None:
        """From the thread: what he is at now."""
        self.jobs.news.emit(self, words)

    def page(self, text: str) -> None:
        """From the thread: he reads this now. His card shows how long its lines are."""
        self.rows = atwork.rows_of(text) or self.rows


def why(e: Exception, front: int) -> Final:
    """In plain words what an unexpected error means. front: the window you were in when he began."""
    if front and not windows.there(front):
        return Final("That window is closed", "It went away while I was busy with it, so I stopped.")
    if type(e).__name__ == "COMError":  # what he was reading was taken away under his hands: another tab, a page that loads again
        return Final("It changed while I was looking", "The window showed something else halfway, so I stopped. Try it once more.")
    return Final("That went wrong", "Something unexpected happened, so I stopped. Nothing was changed after that.")


class Jobs(QObject):
    news, ready = pyqtSignal(object, str), pyqtSignal(object, object, object)

    def __init__(self, him) -> None:
        super().__init__(him)
        self.him, self.all, self.threads, self.pressed = him, set(), [], False
        self.news.connect(self.line)
        self.ready.connect(self.answer)

    def go(self, title: str, work, done, said: str = "", message=None, pic=None, quiet: bool = False, soft: bool = False) -> Job:
        """work(job) runs in a thread of its own; done(message, what it gave) runs here. A Trouble becomes his answer.
        quiet: no message while he works, for something that takes a moment; done gets None and says it itself."""
        talk, acts = self.him.talk, [("Stop", lambda m: self.stop(job))]
        if quiet:
            message = None
        elif message and message.out:
            message.say(title, bar=True, acts=acts, said=said, reply=True, pic=pic)
        else:
            message = talk.words(title, bar=True, acts=acts, said=said, reply=True, pic=pic)
        job = Job(self, message, said, quiet)
        job.title = title
        job.step, job.soft, job.front = talk.skills.steps.now_step, soft, talk.skills.in_front()
        job.rule = "" if job.step or self.pressed else talk.skills.rule  # what you press is no sentence that a rule misunderstood
        if message:
            message.job = job
        self.all.add(job)

        def run():
            try:
                got = work(job)
            except Trouble as e:
                got = (Final if isinstance(e, Final) else Trouble)(e.title, e.text)  # without the way it came: that would keep hold of what this thread used
            except Exception as e:
                if job.going:  # one that you stopped is let go of in the middle of something: that is no fault
                    traceback.print_exc()
                got = why(e, job.front)
            finally:
                windows.let_go()
            if job.going:
                self.ready.emit(job, got, done)
        thread = threading.Thread(target=run, daemon=True, name="Kettle job")
        self.threads = [t for t in self.threads if t.is_alive()] + [thread]
        thread.start()
        return job

    def press(self, do) -> object:
        """You pressed something on a card."""
        was, self.pressed = self.pressed, True
        try:
            return do()
        finally:
            self.pressed = was

    def line(self, job: Job, words: str) -> None:
        if job.going:
            self.him.at_work.hears(job, words)
        if job.going and job.message and job.message.out:
            job.message.line(words)

    def answer(self, job: Job, got, done) -> None:
        self.all.discard(job)
        if not job.going:
            return
        job.over.set()
        self.him.at_work.over(job, not isinstance(got, Trouble))
        m = job.message
        if m:
            m.job = None
        if job.quiet and not isinstance(got, Trouble):
            return self.tell(done, None, got, job)
        if isinstance(got, Trouble) and job.step and self.him.talk.skills.steps.mend(job.step, got, m, lambda: self.show(job, got, None, done)):  # also a Final one: the step has to know that it failed
            return
        if isinstance(got, Trouble) and not isinstance(got, Final) and not job.step and job.rule:
            if m and m.out:
                m.put()
            return self.him.talk.skills.mind.astray(job.said, f"{got.title}. {got.text}".strip(". "), lambda: self.show(job, got, None, done), job.rule)
        self.show(job, got, m, done)

    def show(self, job: Job, got, m, done) -> None:
        if m is None or not m.out:  # you put it away meanwhile: the answer comes as a new one
            m = self.him.talk.words(m.title if m else got.title, said=job.said, reply=True)
        if isinstance(got, Trouble):
            with self.him.talk.skills.steps.during(job.step):
                m.say(got.title, got.text, said=job.said, reply=True, mood="fail", seconds=2)
        else:
            self.tell(done, m, got, job)

    def tell(self, done, m, got, job: Job) -> None:
        """A fault while he tells it must not leave him standing there as if he were still busy."""
        try:
            with self.him.talk.skills.steps.during(job.step):
                done(m, got)
        except Exception:
            traceback.print_exc()
            title, text = "That went wrong", "I have the answer, but I couldn't show it."
            m.say(title, text, said=job.said, reply=True, mood="fail", seconds=2) if m and m.out else self.him.talk.words(title, text, said=job.said, reply=True, mood="fail", seconds=2)

    def stop(self, job: Job) -> None:
        if job.going and job.soft:
            if not job.halted and job.message:
                job.message.line("Stopping after this one")
            job.halted = True
            return
        if job.going:
            self.him.talk.skills.log.note("stopped", job.said or (job.message.title if job.message else ""))
        job.over.set()
        self.all.discard(job)
        if job.message:
            job.message.put()

    def end(self, seconds: float = 20) -> None:
        """He closes. What was going on may first let go of the programs it uses, or a Word that you can't see would stay behind."""
        for job in self.all:
            job.over.set()
        until = time.monotonic() + seconds
        for t in self.threads:
            t.join(max(0, until - time.monotonic()))
