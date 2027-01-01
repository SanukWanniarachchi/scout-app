"""How everything he shows looks and moves: one set of colours, letters, distances and speeds. Cards, shapes, choices, his bag, the menu and the settings all take
theirs from here, so a change here is a change everywhere. check_surfaces.py sees to it that the words can be read on any page."""

from __future__ import annotations

# --- colours ------------------------------------------------------------------------------------------------------------
# Eight digits begin with how solid it is. The glass lets 26 % of the page through: on a white page it is #525457, and every ink for words is at least 4.5 to 1 on that.
TEXT, SOFT, DIM = "#f6f4ee", "#e8e6e0", "#d9d7d1"  # words: what matters, what goes with it, the rest
MAIN, LIT, HELD, ON = "#e2b45c", "#edc475", "#cd9f49", "#241c0b"  # gold: the main button, the same when you point at it and when you press it, and the words on it
FOCUS = "#c79a45"  # round what has the keyboard
GOLD = "#ecc678"  # gold for words
OK, WARN, NO = "#8edcb5", "#f6ce82", "#ffbdad"  # met or working, look at this, wrong or missing
REST = "#a8adb3"  # the edge of an empty box, an arrow, a dot of what is past: never for words
CARD, LINE, GRID, PRESS, DOWN = "#d113161b", "#3dffffff", "#21ffffff", "#18ffffff", "#28ffffff"  # a drawn plate, an edge, a line in a chart, what you point at, what you press
WELL = "#5c000000"  # the dark plate under a command or a piece of code
RING, INK = "#1b1e23", "#17130a"  # round a dot in a chart, and words on a colour of a chart
COLOURS = ("#eda63a", "#68aef2", "#45c493", "#d79be8")  # charts: the brighter ones, each more than 3 to 1 on the glass over a white page; always in this order

# --- letters, in points of the screen -------------------------------------------------------------------------------------------
BIG, TITLE, BODY, SMALL, TINY = 32, 15, 14, 13, 12  # one figure as the answer; the title; words; what goes with them; a number in a ring, an axis
ROW = 20.3  # one line of BODY


def line(size: float) -> float:
    """How high one line of that size is."""
    return round(size * 1.45, 1)


# --- distances ----------------------------------------------------------------------------------------------------------------
EDGE, TOP = 16, 10  # from the edge of a card to its words, at the sides and above
CROSS = 34, 6  # where the mark that puts it away stands: this far from the right, and from the top. It ends where the words end
SCROLL = 14  # over how many points a list that goes on fades at its end

# --- how things move: how strong the pull is, and how much it is held back (under 1 it goes a little too far first) -------------------------
COME = 180, .84  # a card, the list of his bag, the settings: out of his pot and back
POP = 205, .72  # something small: a choice, the typing window, a sign
SLIDE = 190, .92  # to another place
GROW = 170, 1.0  # to another size
OPEN = 210, 1.0  # a part that unfolds, a list that gets longer (critically damped: no bounce)
SWAP = 330, 1.0  # one for the other on the same spot: a tab, a switch, a word
