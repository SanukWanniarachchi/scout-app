"""Steam that he lets off on purpose: soft lumps that rise, turn, grow and thin out, as in preview/cycle.js.

Each lump has a shaded underside, so it can be seen on a white page as well as on a dark one."""

from __future__ import annotations

import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QRadialGradient

SIDE = 128
lumps: list[QImage] = []


def ready() -> None:
    """Draws the four lumps once. It takes a moment, so not while he is on his way."""
    if lumps:
        return
    shake = random.Random(7)
    for _ in range(4):
        image = QImage(SIDE, SIDE, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        p.setPen(Qt.PenStyle.NoPen)
        for many, colour, down, much in ((13, (104, 116, 126), 7, .15), (17, (246, 248, 249), -3, .2)):
            for _ in range(many):
                a, r, size = shake.random() * 7, 30 * math.sqrt(shake.random()), 15 + 15 * shake.random()
                soft = QRadialGradient(QPointF(64 + math.cos(a) * r, 64 + math.sin(a) * r * .86 + down), size)
                for where, part in ((0, 1), (.55, .6), (1, 0)):
                    soft.setColorAt(where, QColor(*colour, round(255 * much * part)))
                p.fillRect(image.rect(), soft)
        p.end()
        lumps.append(image)


class Steam:
    def __init__(self) -> None:
        ready()
        self.puffs, self.owed = [], 0.0

    def puff(self, x: float, y: float, across: float, down: float, size: float, grow: float, life: float, strong: float, drag: float, lift: float, floor: float) -> None:
        self.puffs.append({"x": x, "y": y, "vx": across, "vy": down, "r": size, "grow": grow, "life": life, "a": strong, "drag": drag, "lift": lift, "floor": floor,
                           "t": 0.0, "turn": random.random() * 7, "spin": (random.random() - .5) * 1.2, "lump": lumps[len(self.puffs) % 4]})

    def every(self, seconds: float, dt: float, do) -> None:
        """As many as belong to this picture."""
        self.owed += dt
        while self.owed > seconds:
            self.owed -= seconds
            do()

    def step(self, dt: float) -> None:
        for p in self.puffs:
            p["t"] += dt
            slow = math.exp(-dt * p["drag"])
            p["vx"], p["vy"] = p["vx"] * slow, p["vy"] * slow - p["lift"] * dt
            p["x"] += (p["vx"] + 9 * math.sin(p["t"] * 3 + p["turn"])) * dt
            p["y"] += p["vy"] * dt
            p["turn"] += p["spin"] * dt
            if p["y"] > p["floor"]:  # it can't go through what he stands on: it spreads along it
                p["y"], p["vx"], p["vy"] = p["floor"], p["vx"] + (-1 if p["vx"] < 0 else 1) * abs(p["vy"]) * .5, 0.0
        self.puffs = [p for p in self.puffs if p["t"] < p["life"]]

    def draw(self, p: QPainter) -> None:
        whole = QRectF(0, 0, SIDE, SIDE)
        for one in self.puffs:
            q, r = one["t"] / one["life"], one["r"] + one["grow"] * one["t"]
            p.save()
            p.setOpacity(one["a"] * min(1, q * 9) * (1 - q) ** 1.35)
            p.translate(one["x"], one["y"])
            p.rotate(math.degrees(one["turn"]))
            p.drawImage(QRectF(-r, -r, 2 * r, 2 * r), one["lump"], whole)
            p.restore()
