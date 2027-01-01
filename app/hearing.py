"""Kettle's side of his hearing: keeps voice.py waiting for you, its microphone closed, and passes on what it says."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, pyqtSignal


class Hearing(QObject):
    on, loud, writing = pyqtSignal(), pyqtSignal(float), pyqtSignal()
    heard, nothing = pyqtSignal(str, bool), pyqtSignal(str)  # the words and whether he is sure of them; or why there are none ("" when you stopped him)

    def __init__(self, *more: str) -> None:
        super().__init__()
        self.more, self.busy, self.program, self.again, self.left = more, False, None, None, 0  # again: what to ask once more if it ends before you said anything; left: how often still

    def begin(self) -> QProcess:
        p = self.program = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        p.readyReadStandardOutput.connect(lambda: self.read(p))
        p.finished.connect(lambda *_: self.gone(p))
        p.errorOccurred.connect(lambda *_: self.gone(p))
        p.start(str(Path(sys.executable).with_name("python.exe")), ["-u", str(Path(__file__).with_name("voice.py")), *self.more])
        return p

    def awake(self) -> None:
        """Ready before you press the key, which saves you .4 s."""
        if not self.program:
            self.begin()

    def tell(self, **what) -> None:
        self.program.write((json.dumps(what) + "\n").encode())

    def listen(self, hints: str = "") -> None:
        if self.busy:
            return
        self.busy, self.again, self.left = True, hints, 2
        if not self.program:
            self.begin()
        if self.program:  # it may have failed at once
            self.tell(do="listen", hints=hints)

    def enough(self) -> None:
        if self.busy and self.program:
            self.tell(do="enough")

    def never_mind(self) -> None:
        self.again = None
        if self.busy and self.program:
            self.tell(do="never mind")

    def read(self, p: QProcess) -> None:
        while p.canReadLine():
            try:
                got = json.loads(bytes(p.readLine()))
            except ValueError:
                continue
            if "loud" in got:
                if got.get("spoke"):  # from here on something of yours would be lost
                    self.again = None
                self.loud.emit(got["loud"])
            elif "on" in got:
                self.on.emit()
            elif "writing" in got:
                self.writing.emit()
            else:
                self.busy, self.again = False, None
                self.heard.emit(got["heard"], got["sure"]) if "heard" in got else self.nothing.emit(got.get("nothing", ""))

    def gone(self, p: QProcess) -> None:
        """It ended. After two quiet minutes: a fresh one waits, without the speech model. By a fault: the next time you talk it starts again."""
        if p is not self.program:
            return
        self.read(p)
        self.program = None
        rested = p.error() == QProcess.ProcessError.UnknownError and p.exitStatus() == QProcess.ExitStatus.NormalExit and p.exitCode() == 0
        p.deleteLater()
        if self.busy and self.again is not None and self.left:  # you pressed the key just as it went to sleep: nothing you said is lost, so he begins anew without a word
            self.left -= 1
            self.begin()
            if self.program:
                self.tell(do="listen", hints=self.again)
        elif self.busy:
            self.busy = False
            self.nothing.emit("My hearing stopped. Try once more.")
        elif rested:
            self.begin()

    def end(self) -> None:
        p, self.program = self.program, None
        if p:
            p.closeWriteChannel()
            if not p.waitForFinished(1500):
                p.kill()
                p.waitForFinished(500)
