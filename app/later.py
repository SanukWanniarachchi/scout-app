"""Small files are written here, one after the other, away from the thread that draws him: a busy disk takes 15 to 60 ms, and he would stutter.

What is written is settled before it gets here. done() waits until all of it is on the disk: before one of these files is read, and before he leaves."""

from __future__ import annotations

import queue
import threading
import traceback

_work: queue.Queue = queue.Queue()


def _write() -> None:
    while True:
        do = _work.get()
        try:
            do()
        except Exception:  # one file that can't be written must never stop the ones after it
            traceback.print_exc()
        finally:
            _work.task_done()


threading.Thread(target=_write, daemon=True, name="writes").start()


def do(write) -> None:
    _work.put(write)


def done(seconds: float = 3) -> bool:
    """Everything asked for so far is written. False: the disk took too long."""
    there = threading.Event()
    _work.put(there.set)
    return there.wait(seconds)
