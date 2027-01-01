"""One thing Kettle can do, as an object with names of its own.

Each part keeps what it needs under its own name, so a change in one can't overwrite something of another. What belongs to another part is asked of that part:
self.skills.spot.point_at(...). What all of them share stands in Skills itself: self.skills.in_front(). skills.py says which parts there are."""

from __future__ import annotations

from PyQt6.QtCore import QObject


class Part(QObject):
    def __init__(self, skills) -> None:
        super().__init__(skills)
        self.skills, self.talk, self.him, self.jobs = skills, skills.talk, skills.him, skills.jobs
