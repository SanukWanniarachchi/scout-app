"""His hands: pressing, ticking, choosing and typing in other programs, their tabs, and Windows' "choose a file" window. Parts of it from Dart.

Where it can he asks the program itself to do it, so your mouse stays where it is. Keys are only used for what no program offers another way:
putting words in at the cursor, and bringing a closed tab back.

What he never touches: private windows, password programs, security questions of Windows, and any field for a password, a code or a card.
What sends, deletes, buys or submits is asked first: risky() says which those are. As soon as you move the mouse or type, he stops.

Never call it on the thread that draws him."""

from __future__ import annotations

import ctypes
import re
import time
from collections import Counter
from ctypes import wintypes
from dataclasses import dataclass, field

import at
import desk
import lead
import page
import privacy
import windows
from around import MEMORY
from jobs import Final, Trouble

user32 = windows.user32
NAME, BOX, KIND, USABLE, HELP, SECRET, VALUE, READONLY, TICKED, PICKED, FOLDED, LABEL = 30005, 30001, 30003, 30010, 30013, 30019, 30045, 30046, 30086, 30079, 30070, 30018
HIDDEN, OWN_ID = 30022, 30011
INVOKE, WRITE, UNFOLD, PICK, TEXT, TICK, INTO_VIEW, OLD_WAY = 10000, 10002, 10005, 10010, 10014, 10015, 10017, 10018
KINDS = lead.KINDS
FIELDS, LISTS, TICKS = {"text box", "number box"}, {"drop-down list"}, {"tick box", "choice"}
SHELLS = {"windowsterminal", "cmd", "powershell", "pwsh", "conhost", "openconsole", "putty", "mintty", "wezterm-gui", "alacritty"}  # what is pasted there with a line end is carried out at once
GUARDS = {"consent", "credentialuibroker", "smartscreen", "logonui", "lockapp", "securityhealthhost", "securityhealthui", "sechealthui"}  # Windows asks you something about safety there
TABBED = windows.BROWSERS | {"notepad", "windowsterminal", "explorer"}
MOST = 140   # controls that Claude hears of
LATE, GONE = -2146233083, -2147220991  # what Windows says when a program takes too long to answer, and when a thing is not there any more
CORNER = re.compile(r"(?i)(?:minimi[sz]e|maximi[sz]e|restore|close)\b")
SLIP = 8     # a mouse that moves less than this was only shaken by the table

# what he never fills in, whatever the words are
OFF_LIMITS = re.compile(r"pass ?(?:word|code|phrase|key)|passwor[td]|wachtwoord|mot de passe|contraseñ|\bpin\b|\bcv[vc]2?\b|\bcsc\b|\botp\b|\b2fa\b|two.?factor|\biban\b|\bssn\b|social security|"
                        r"(?:security|verification|confirmation|authenticat\w+|authori[sz]ation|access|login|log-?in|sign-?in|one.?time|sms|backup|recovery|reset|unlock|\d.?digit)[\s-]*(?:code|key|token)|^\s*(?:enter )?(?:the |your )?code\s*\*?$|"
                        r"(?:credit|debit|bank|payment)[\s-]*card|card[\s-]*(?:number|no\b|holder|details)|name on (?:the )?card|(?:account|routing|sort)[\s-]*(?:number|code)|\b(?:expiry|expiration)\b|valid (?:thru|until)|secret key|api key|"
                        r"pass?port\b|paspoort|\bnational (?:id|insurance|identity)|\b(?:identity|identification|id)[\s-]*(?:card|number|document|no\b|nr\b)|\bnic\b|\bbsn\b|rijksregister|personalausweis|aadhaar|\bpan (?:card|number)|social insurance|"
                        r"\btax(?:payer)?[\s-]*(?:id|identification|number|file)|\btin\b|driv(?:er'?s?|ing)[\s-]*licen[cs]e|(?:licen[cs]e|permit|visa) number|(?:security|secret) (?:question|answer)|maiden name", re.I)
# what sends, deletes, buys, submits, signs or can't be taken back
RISK = (r"send|submit|post|publish|share|reply|forward|tweet|upload|delete|remove|erase|discard|don'?t save|empty|trash|wipe|format|reset|restore|uninstall|overwrite|replace|buy|pay|purchase|place|order|check ?out|book|reserve|rent|"
        r"subscribe|unsubscribe|donate|bid|transfer|withdraw|deposit|trade|sell|confirm|approve|accept|agree|allow|grant|authori[sz]e|sign up|sign out|log ?out|sign and|sign the|register|create (?:an )?account|join|apply|enrol+|install|"
        r"run|execute|deploy|merge|push|commit|shut ?down|restart|reboot|block|report|unfollow|unfriend|follow|like|dislike|vote|call|dial|hang up|end (?:call|meeting)|leave|cancel (?:my |the |this )?(?:order|subscription|booking|membership|account|reservation)|"
        r"close (?:my |the |this )?account|disconnect|revoke|kick|ban|sync now|finish|complete|finali[sz]e|"
        r"verzenden|versturen|verwijderen|betalen|bestellen|kopen|plaatsen|envoyer|supprimer|payer|acheter|commander|senden|löschen|bezahlen|kaufen|bestellen")
STARTS, HOLDS = re.compile(rf"^\W*(?:yes,? |ok,? |now )?(?:{RISK})\b", re.I), re.compile(rf"\b(?:{RISK})\b", re.I)
NOT_RISK = re.compile(r"^(?:sort|order by|format painter|format cells|report(?:s|ing)$|posts$|orders$|books$|show|hide|view|open|see|learn|how|why|what|about|run(?:s|ning)$|calls$|find and replace|filter|leave a comment$)\b", re.I)
AGREE = re.compile(r"\b(?:agree|accept|consent|terms|authori[sz]e|certify|confirm|declare|subscribe|newsletter|marketing|permission|allow)\b", re.I)
YES = re.compile(r"^\W*(?:yes|ok(?:ay)?|continue|proceed|go(?: ahead)?|got it|done|save changes)\W*$", re.I)
HARMLESS = re.compile(r"^\W*(?:search|find|next|previous|prev|back|show|hide|more|less|expand|collapse|open|browse|choose|select|pick|edit|view|menu|close|cancel|filter|sort|add|new|copy|preview|zoom|play|pause|mute|unmute|settings|options|help|refresh|reload|home|undo|redo|bold|italic|underline|insert|calendar|clear|today|calculate|convert|translate|compare)\b", re.I)


class Touched(Exception):
    """You are using the PC yourself."""


# --- are your hands off? --------------------------------------------------------------------------------------------
def last_input() -> int:
    """When you last touched the mouse or a key. Not what it was."""
    last = (ctypes.c_uint * 2)(8, 0)
    user32.GetLastInputInfo(ctypes.byref(last))
    return last[1]


def mouse_at() -> tuple[int, int]:
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


class Hold:
    """From here on he is busy in your program. ok() before everything he does."""

    def __init__(self) -> None:
        self.mine()

    def mine(self) -> None:
        """What came in just now was his own, or your answer to him."""
        self.when, self.at = last_input(), mouse_at()

    def own(self) -> None:
        """After keys of his own. A mouse that moved meanwhile was yours: the next ok() stops him."""
        x, y = mouse_at()
        if abs(x - self.at[0]) + abs(y - self.at[1]) < SLIP:
            self.mine()

    def touched(self) -> bool:
        now = last_input()
        if now == self.when or windows.nudged[0] - 16 <= now <= windows.nudged[1] and mouse_at() == self.at:  # nothing, or he did it himself, see windows.nudge()
            return False
        x, y = mouse_at()
        if 0 < abs(x - self.at[0]) + abs(y - self.at[1]) < SLIP:
            self.when = now
            return False
        return True

    def ok(self) -> None:
        complete.clear()  # what he does now can change the window
        if self.touched():
            raise Touched

    def settle(self, seconds: float = 2.0) -> None:
        """You have only just spoken, and your hand can still be on its way: he waits for a quiet moment, and doesn't start without one."""
        end, calm = time.monotonic() + seconds, time.monotonic()
        self.mine()
        while time.monotonic() - calm < .25:
            time.sleep(.03)
            if self.touched():
                if time.monotonic() > end:
                    raise Touched
                calm = time.monotonic()
                self.mine()


# --- which windows are left alone -----------------------------------------------------------------------------------
def owners(hwnd: int) -> list[int]:
    out = []
    while hwnd and hwnd not in out and len(out) < 6:
        out.append(hwnd)
        hwnd = int(user32.GetWindow(wintypes.HWND(hwnd), 4) or 0)
    return out


def safe(hwnd: int) -> None:
    """Raises a Final for a window that is none of his business, also for a box that belongs to one."""
    if not hwnd or not user32.IsWindow(wintypes.HWND(hwnd)):
        raise Final("That window is closed")
    for one in owners(hwnd):
        title, exe = windows.title(one), windows.program(one)
        if windows.private(title, exe):
            raise Final("I leave this window alone", "It is a private window or a password program.")
        if windows.short(exe) in GUARDS or re.fullmatch(r"(?i)windows security|user account control|windows hello.*", title):
            raise Final("That one is yours", "Windows asks something about safety there. I never answer that.")


# --- what is there ---------------------------------------------------------------------------------------------------
@dataclass(eq=False)
class Thing:
    """Something that can be pressed, ticked, chosen or filled in."""
    el: object
    name: str
    role: str
    box: tuple = (0, 0, 0, 0)
    off: bool = False       # greyed out
    secret: bool = False    # for a password
    over: bool = False      # in a box or a menu on top
    hwnd: int = 0
    on: bool | None = None  # ticked or chosen; None: that is no question here
    text: str = ""          # what stands in a field, or is chosen in a list
    url: str = ""
    help: str = ""
    seen: bool = True       # on the screen now
    fixed: bool = False     # can't be written in
    nth: int = 0            # how many of the same name and kind come before it

    @property
    def closed(self) -> bool:
        """A field that he never fills in."""
        return self.secret or self.role in FIELDS | LISTS and bool(OFF_LIMITS.search(f"{self.name} {self.help}"))

    def line(self) -> str:
        """For Claude: its name and how it stands. Never what you have filled in."""
        how = [] if not self.off else ["greyed out"]
        if self.on is not None:
            how.append("on" if self.on else "off")
        if self.closed:
            how.append("Kettle never fills this in")
        elif self.role in FIELDS:
            how.append("filled in" if self.text else "empty")
        elif self.role in LISTS and self.text:
            how.append(f"now “{privacy.hide_secrets(self.text)[:40]}”")
        return f"{self.role} “{self.name[:70]}”" + (f" ({', '.join(how)})" if how else "") + (", in the box on top" if self.over else "")


def boxes_of(hwnd: int) -> list[int]:
    """That window, and the menus and boxes that it has open. Never another window of the same program that stands on its own."""
    near = [h for h in lead.windows_of(hwnd) if h != hwnd and (hwnd in owners(h) or not desk.is_window(h))]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(one, _):  # a browser lets another program of its own ask for the file: it still belongs to that window
        if one != hwnd and one not in near and user32.IsWindowVisible(wintypes.HWND(one)) and hwnd in owners(one):
            near.append(one)
        return True
    user32.EnumWindows(each, 0)
    return [*near, hwnd]


def things(hwnd: int, hidden: bool = False) -> list[Thing]:
    """hidden: also what you would have to scroll to."""
    auto, _ = windows.uia()
    ask = auto.CreateCacheRequest()
    for number in (NAME, BOX, KIND, USABLE, HELP, SECRET, VALUE, READONLY, TICKED, PICKED, HIDDEN):
        ask.AddProperty(number)
    want = None
    for kind in KINDS:
        one = auto.CreatePropertyCondition(KIND, kind)
        want = auto.CreateOrCondition(want, one) if want else one
    if not hidden:
        want = auto.CreateAndCondition(want, auto.CreatePropertyCondition(HIDDEN, False))
    out, count, had = [], Counter(), set()
    for top in boxes_of(hwnd):
        frame = page.frame(top)
        try:
            found = auto.ElementFromHandle(top).FindAllBuildCache(4, want, ask)
            all_ = [found.GetElement(i) for i in range(min(found.Length, 1200))]
        except (page.ui_error(), OSError, ValueError):
            continue
        for el in all_:
            try:
                r, role = el.CachedBoundingRectangle, KINDS[el.CachedControlType]
                name, value = " ".join(MEMORY.sub("", el.CachedName or "").split())[:160], str(el.GetCachedPropertyValue(VALUE) or "")
                ticked, picked = el.GetCachedPropertyValue(TICKED), el.GetCachedPropertyValue(PICKED)
                box = (r.left, r.top, r.right, r.bottom)
                inside = box[2] - box[0] > 3 and box[3] - box[1] > 3 and frame[0] - 8 <= (box[0] + box[2]) / 2 <= frame[2] + 8 and frame[1] - 8 <= (box[1] + box[3]) / 2 <= frame[3] + 8
                if not (inside or hidden) or (name, role, box) in had:  # what is in a box is told again as a part of the window under it
                    continue
                had.add((name, role, box))
                secret = bool(el.CachedIsPassword)
                one = Thing(el, name, role, box, not el.CachedIsEnabled, secret, top != hwnd, top, seen=inside and not el.CachedIsOffscreen, help=(el.CachedHelpText or "")[:160], fixed=el.GetCachedPropertyValue(READONLY) is True)
                one.on = ticked == 1 if role == "tick box" and isinstance(ticked, int) else picked if role in ("choice", "tab") and isinstance(picked, bool) else ticked == 1 if role == "button" and isinstance(ticked, int) and ticked in (0, 1) and not isinstance(ticked, bool) and is_switch(el) else None
                one.text = "" if secret or role not in FIELDS | LISTS else value[:4000]
                one.url = value if role == "link" else ""
            except (page.ui_error(), OSError, ValueError, KeyError):
                continue
            corner = top == hwnd and desk.is_window(hwnd) and role in ("button", "menu item") and box[1] < frame[1] + 60 and (CORNER.match(name) and (box[2] > frame[2] - 190 or in_title(el)) or name == "System")
            if not corner:  # closing a window is something else, see closewindow
                out.append(one)
    lists, names = [t.box for t in out if t.role in LISTS], {t.name for t in out}
    out = [t for t in out if t.role != "button" or not any(a <= t.box[0] and b <= t.box[1] and c >= t.box[2] and d >= t.box[3] for a, b, c, d in lists)]  # the small arrow of a list
    for t in out:
        if not t.name and t.role in FIELDS | LISTS | TICKS:
            t.name = label_of(t, names) or f"unnamed {t.role}"
        t.nth = count[t.name, t.role]
        count[t.name, t.role] += 1
    return [t for t in out if t.name]


def in_title(el) -> bool:
    try:
        return windows.uia()[0].ControlViewWalker.GetParentElement(el).CurrentControlType == 50037
    except (page.ui_error(), OSError, ValueError, AttributeError):
        return False


def is_switch(el) -> bool:
    """A button that stays down, such as Bold."""
    try:
        return bool(el.GetCurrentPattern(TICK))
    except (page.ui_error(), OSError, ValueError):
        return False


def label_of(one: Thing, taken: set) -> str:
    """A field without a name of its own: what it says it is, or the words left of it or just above it. taken: names that belong to another one."""
    auto, _ = windows.uia()
    try:
        by = one.el.GetCurrentPropertyValue(LABEL)
        if by:
            by = by.QueryInterface(windows.uia()[1].IUIAutomationElement).CurrentName
        if by or one.help:
            return " ".join((by or one.help).split())[:80]
        ask = auto.CreateCacheRequest()
        ask.AddProperty(NAME), ask.AddProperty(BOX)
        found = auto.ElementFromHandle(one.hwnd).FindAllBuildCache(4, auto.CreatePropertyCondition(KIND, 50020), ask)
        best = None
        a, b, c, d = one.box
        for t in map(found.GetElement, range(min(found.Length, 400))):
            r, words = t.CachedBoundingRectangle, " ".join((t.CachedName or "").split())
            if not 1 < len(words) < 60 or words in taken or words.rstrip(" :*") in taken:
                continue
            beside = r.right <= a + 6 and r.top < d and r.bottom > b
            above = r.bottom <= b + 6 and r.left < c and r.right > a
            far = a - r.right if beside else (b - r.bottom) * 1.5 if above else 999
            if far < 160 and (best is None or far < best[0]):
                best = far, words
        return best[1].rstrip(" :*") if best else ""
    except (page.ui_error(), OSError, ValueError, AttributeError):
        return ""


def ready(hwnd: int, job=None, hidden: bool = False, seconds: float = 2.0) -> list[Thing]:
    """The same, once no more of it is coming: a browser that is asked for the first time tells only the half of it.
    When he saw a moment ago that all of it was there, and did nothing since, one look is enough.
    A window in which nothing at all is seen is most likely still opening, or too busy to answer: it gets the whole time."""
    title = windows.title(hwnd)
    seen, end = things(hwnd, hidden), time.monotonic() + seconds
    if (was := complete.get(hwnd)) and was[0] == title and time.monotonic() - was[1] < 1 and (len(seen) == was[3] if hidden == was[2] else hidden and len(seen) >= was[3]):
        complete[hwnd] = title, was[1], hidden, len(seen)
        return seen
    while time.monotonic() < end and (not job or job.going):
        time.sleep(.2)
        now = things(hwnd, hidden)
        if seen and len(now) <= len(seen):
            complete[hwnd] = title, time.monotonic(), hidden, len(now)
            return now or seen
        seen = now
    if not seen:
        complete[hwnd] = title, time.monotonic(), hidden, 0
    return seen


complete: dict[int, tuple] = {}  # of each window: its title, when he saw that no more was coming, whether with what is out of sight, and how many there were


def told(hwnd: int, job=None, whole: bool = True) -> str:
    """What can be used in that window now, for Claude, also what you would have to scroll to. Not whole, when you let no pictures go: then without lists and links, whose names can be what you read or wrote."""
    safe(hwnd)
    all_ = [t for t in ready(hwnd, job, True) if whole or t.role not in ("list item", "tree item", "link", "tab")]
    all_ = sorted(all_, key=lambda t: (not t.over, t.role in ("list item", "tree item", "link") and 1 + (not t.seen), not t.seen))[:MOST]
    many, lines = Counter((t.name, t.role) for t in all_), []
    for n, t in enumerate(all_):
        beside_ = near_of(t) if many[t.name, t.role] > 1 and n < 60 else ""
        lines.append(t.line() + (f", next to “{beside_}”" if beside_ else "") + ("" if t.seen else ", out of sight"))
    return privacy.hide_secrets("\n".join(lines))


def near_of(t) -> str:
    """A few words from the row in which it stands, to tell it from another one of that name."""
    auto, _ = windows.uia()
    try:
        up = t.el
        for _ in range(4):
            up = auto.ControlViewWalker.GetParentElement(up)
            if not up or up.CurrentControlType in (50030, 50032, 50033):
                return ""
            found = up.FindAll(4, auto.CreatePropertyCondition(KIND, 50020))
            all_ = [up.CurrentName or "", *(found.GetElement(i).CurrentName or "" for i in range(min(found.Length, 6)))]
            for words in (all_[0], " ".join(all_[1:])):
                if words := " ".join(re.sub(rf"(?<!\w){re.escape(t.name)}(?!\w)|[•·]", " ", words).split()):
                    return words[:28]
    except (page.ui_error(), OSError, ValueError):
        pass
    return ""


# --- which one is meant ----------------------------------------------------------------------------------------------
WORD_FOR = {"button": "button", "link": "link", "tab": "tab", "menu": "menu item", "icon": "button", "checkbox": "tick box", "check box": "tick box", "tick box": "tick box", "box": "", "option": "", "field": "text box"}


def find(want: str, all_: list[Thing], roles: set | None = None, near: str = "") -> list[Thing]:
    """The ones that name fits, the best only. Better none than the wrong one. near: words that stand beside the one that is meant."""
    from spot import SAME, alike
    want = want.strip(" \"“”'‘’.")
    m = re.fullmatch(r"(?i)(?:the )?(.+?) (button|link|tab|menu|icon|check ?box|tick box|box|option|field)", want)
    bare, kind = (m[1], WORD_FOR.get(m[2].lower(), "")) if m else (want, "")
    pool = [t for t in all_ if not roles or t.role in roles]
    best: list[tuple] = []
    for name, role in ((want, ""), (bare, kind)):
        for t in pool:
            good = max(alike(name, t.name), alike(name, lead.plain(t.name)))
            if good < SAME or role and t.role != role and any(o.role == role and alike(name, o.name) >= SAME for o in pool):
                continue
            words = len(lead.plain(t.name).split()) - len(lead.plain(name).split())
            best.append((good - .012 * max(0, min(words, 12)) + .05 * t.over - .03 * (t.role in ("list item", "tree item")) + .02 * t.seen, t))
    if not best:
        return []
    top = max(n for n, _ in best)
    hits = list(dict.fromkeys(t for n, t in sorted(best, key=lambda b: -b[0]) if n >= top - .011))
    hits = one_each(hits)
    if len(hits) > 1 and near:
        hits = beside(hits, near)
    return hits


def one_each(hits: list[Thing]) -> list[Thing]:
    """A button in a list item of the same name, or a picture and a title that lead to the same page, are one."""
    out: list[Thing] = []
    for t in sorted(hits, key=lambda t: t.role in ("list item", "tree item")):
        inside = lambda a, b: a[0] >= b[0] - 2 and a[1] >= b[1] - 2 and a[2] <= b[2] + 2 and a[3] <= b[3] + 2
        if not any(t.name == o.name and (inside(o.box, t.box) or inside(t.box, o.box)) or t.url and t.url == o.url for o in out):
            out.append(t)
    return [t for t in hits if t in out]


def beside(hits: list[Thing], near: str) -> list[Thing]:
    """Of several with the same name the one in the row or the part where those words stand."""
    auto, _ = windows.uia()
    want = set(re.findall(r"\w+", near.casefold())) - {"the", "a", "of", "in", "row", "next", "to", "for", "with"}
    if not want:
        return hits
    levels = []
    for t in hits:
        up, level = t.el, 99
        for n in range(6):
            try:
                up = auto.ControlViewWalker.GetParentElement(up)
                if not up:
                    break
                found = up.FindAll(4, auto.CreateTrueCondition())
                words = {w for i in range(min(found.Length, 60)) for w in re.findall(r"\w+", (found.GetElement(i).CurrentName or "").casefold())} | set(re.findall(r"\w+", (up.CurrentName or "").casefold()))
            except (page.ui_error(), OSError, ValueError):
                break
            if want <= words:
                level = n
                break
        levels.append(level)
    best = min(levels)
    return [t for t, n in zip(hits, levels) if n == best] if best < 99 else hits


# --- may he? ---------------------------------------------------------------------------------------------------------
def around_it(t: Thing) -> str:
    """The words of the box that it stands in, for a "Yes" or an "OK" that says nothing itself."""
    auto, _ = windows.uia()
    try:
        top = auto.ElementFromHandle(t.hwnd)
        found = top.FindAll(4, auto.CreatePropertyCondition(KIND, 50020))
        return " ".join([windows.title(t.hwnd), *((found.GetElement(i).CurrentName or "") for i in range(min(found.Length, 30)))])[:1500]
    except (page.ui_error(), OSError, ValueError):
        return ""


def risky(t: Thing, filled: bool = False) -> bool:
    """Would this send, delete, buy, submit or sign something? filled: he has filled in something here for the same sentence, so any button he doesn't know can be the one that sends it."""
    name = " ".join(t.name.split())
    if t.role in ("tab", "tree item") or t.role in FIELDS:
        return False
    if t.role in TICKS:
        return bool(AGREE.search(name))
    few = len(name.split()) <= (6 if t.role in ("button", "menu item") else 3)
    if not NOT_RISK.search(name) and (STARTS.search(name) or few and HOLDS.search(name)):
        return True
    if t.role in ("link", "list item", "drop-down list"):
        return False
    if YES.search(name) and (t.over or at.class_of(t.hwnd) == "#32770") and HOLDS.search(around_it(t)):
        return True
    return filled and not HARMLESS.search(name)


def no_secret(text: str) -> None:
    if privacy.hide_secrets(text) != text or privacy.secrets_in(text):
        raise Final("I don't type that", "It looks like a password, a code or a card number. Those are yours to fill in.")


# --- doing it --------------------------------------------------------------------------------------------------------
def way(el, number: int, kind: str):
    """What it offers under that number, or nothing."""
    try:
        got = el.GetCurrentPattern(number)
        return got.QueryInterface(getattr(windows.uia()[1], kind)) if got else None
    except (page.ui_error(), OSError, ValueError, AttributeError):
        return None


def show(t: Thing) -> None:
    """Scrolled to, when it isn't on the screen."""
    if not t.seen and (one := way(t.el, INTO_VIEW, "IUIAutomationScrollItemPattern")):
        try:
            one.ScrollIntoView()
            time.sleep(.25)
        except (page.ui_error(), OSError):
            pass


def old_button(el) -> int:
    try:
        hwnd = int(el.CurrentNativeWindowHandle or 0)
        return hwnd if hwnd and re.search(r"(?i)^button$|\.button\.|commandbutton", at.class_of(hwnd)) else 0
    except (page.ui_error(), OSError):
        return 0


def press(t: Thing, hold: Hold) -> None:
    """The way the program offers for it. A window that asks something at once keeps the program from answering: that is no fault."""
    show(t)
    if t.role == "button" and (old := old_button(t.el)):  # an older program does nothing else until the box that comes up is answered; this way nobody waits for it
        hold.ok()
        if user32.PostMessageW(wintypes.HWND(old), 0x00F5, 0, 0):
            return
    order = [(INVOKE, "IUIAutomationInvokePattern", "Invoke"), (PICK, "IUIAutomationSelectionItemPattern", "Select"), (TICK, "IUIAutomationTogglePattern", "Toggle"), (UNFOLD, "IUIAutomationExpandCollapsePattern", "Expand"), (OLD_WAY, "IUIAutomationLegacyIAccessiblePattern", "DoDefaultAction")]
    if t.role in ("tab", "list item", "tree item", "choice"):
        order = [order[4], order[1], order[0]] if t.role == "tab" else [order[1], order[0], order[4]]
    elif t.role == "drop-down list":
        order = [order[3], order[0], order[4]]
    for number, kind, name in order:
        if one := way(t.el, number, kind):
            hold.ok()
            try:
                getattr(one, name)()
                return
            except (page.ui_error(), OSError) as e:
                code = getattr(e, "hresult", 0) or getattr(e, "winerror", 0)
                if code == LATE:
                    return
                if code == GONE:
                    raise Trouble(f"“{t.name[:50]}” is gone", "It was there a moment ago.") from None
    raise Trouble(f"“{t.name[:50]}” can't be pressed", "The program shows it, but offers no way to use it.")


def tick(t: Thing, on: bool, hold: Hold) -> bool:
    """Ticked or not, as you want it. False: it was like that already."""
    show(t)
    if t.on == on:
        return False
    if t.role == "choice":
        if not on:
            raise Final(f"“{t.name[:50]}” can only be chosen", "It goes off when you choose another one.")
        press(t, hold)
    else:
        one = way(t.el, TICK, "IUIAutomationTogglePattern")
        for _ in range(2 if one else 0):  # one with three ways to stand needs two
            was = one.CurrentToggleState
            hold.ok()
            one.Toggle()
            if not waits(lambda was=was: one.CurrentToggleState != was, 2.0) or (one.CurrentToggleState == 1) == on:  # a busy page tells late: pressed again too soon, it would go back to how it was
                break
        if not one:
            press(t, hold)
    end = time.monotonic() + 1.5
    while time.monotonic() < end:
        now = state_of(t)
        if now is None:
            return True
        if now == on:
            time.sleep(.15)
            if state_of(t) in (on, None):  # it stays so
                return True
        time.sleep(.1)
    raise Trouble(f"“{t.name[:50]}” won't go {'on' if on else 'off'}", "I pressed it, and it stands as it was.")


def state_of(t: Thing) -> bool | None:
    if one := way(t.el, TICK, "IUIAutomationTogglePattern"):
        return one.CurrentToggleState == 1
    if one := way(t.el, PICK, "IUIAutomationSelectionItemPattern"):
        return bool(one.CurrentIsSelected)
    return None


def value_of(el) -> str:
    """What stands in it."""
    if (one := way(el, WRITE, "IUIAutomationValuePattern")) and el.CurrentControlType != 50030:  # the value of a page is its address
        try:
            return str(one.CurrentValue or "")
        except (page.ui_error(), OSError):
            pass
    if one := way(el, TEXT, "IUIAutomationTextPattern"):
        try:
            return str(one.DocumentRange.GetText(200_000) or "").replace("\ufffc", "")
        except (page.ui_error(), OSError):
            pass
    return ""


def choose(t: Thing, option: str, job, hold: Hold) -> str:
    """Another choice in a drop-down list. Gives what it was called there."""
    from spot import SAME, alike
    show(t)
    auto, _ = windows.uia()
    old, names = old_list(t.el)
    if old:
        good = [(alike(option, n), i) for i, n in enumerate(names)]
        best = max(good)[0]
        hits = [i for g, i in good if g == best and best >= SAME]
        if len(hits) != 1:
            raise Trouble(f"More than one choice fits “{option[:40]}”" if hits else f"“{t.name[:40]}” has no “{option[:40]}”", f"There is {', '.join(f'“{names[i][:30]}”' for i in (hits or range(min(12, len(names)))))}.")
        hold.ok()
        old_choose(old, hits[0])
        if send(old, 0x0147) != hits[0]:
            raise Trouble(f"“{t.name[:40]}” didn't take it", f"I chose “{names[hits[0]][:40]}”, but the list doesn't show it.")
        return names[hits[0]]
    fold = way(t.el, UNFOLD, "IUIAutomationExpandCollapsePattern")
    items = auto.CreateOrCondition(auto.CreatePropertyCondition(KIND, 50007), auto.CreatePropertyCondition(KIND, 50011))

    def options():
        out = []
        for top in (t.el, *(auto.ElementFromHandle(h) for h in boxes_of(t.hwnd) if h != t.hwnd)):
            found = top.FindAll(4, items)
            out += [o for o in map(found.GetElement, range(min(found.Length, 400))) if (o.CurrentName or "").strip()]
            if out:
                return out
        return []
    there = options()
    opened = False
    if not there and fold:
        hold.ok()
        fold.Expand()
        opened = True
        end = time.monotonic() + 1.5
        while not (there := options()) and time.monotonic() < end and job.going:
            time.sleep(.1)
    named = [(alike(option, o.CurrentName), " ".join(o.CurrentName.split()), o) for o in there]
    best = max((n for n, _, _ in named), default=0)
    hits = [(name, o) for n, name, o in named if n == best and best >= SAME]
    if not hits or len({n for n, _ in hits}) > 1:
        if opened:
            fold.Collapse()
        if hits:
            raise Trouble(f"More than one choice fits “{option[:40]}”", f"There is {', '.join(f'“{n}”' for n, _ in hits[:5])}.")
        names = [n for _, n, _ in named][:12]
        raise Trouble(f"“{t.name[:40]}” has no “{option[:40]}”", f"There is {', '.join(f'“{n[:30]}”' for n in names)}." if names else "I see no choices in it.")
    name, one = hits[0]
    hold.ok()
    if pick := way(one, PICK, "IUIAutomationSelectionItemPattern"):
        pick.Select()
    else:
        press(Thing(one, name, "list item"), hold)
    if fold:
        try:
            if fold.CurrentExpandCollapseState == 1:
                time.sleep(.1)
                fold.Collapse()
        except (page.ui_error(), OSError):
            pass
    end = time.monotonic() + 2
    while time.monotonic() < end:
        now = value_of(t.el) or " ".join((t.el.CurrentName or "").split())
        chosen = way(one, PICK, "IUIAutomationSelectionItemPattern")
        try:
            if alike(name, now) >= SAME or chosen and chosen.CurrentIsSelected:
                return name
        except (page.ui_error(), OSError):  # the list is closed: only its value counts
            pass
        time.sleep(.1)
    raise Trouble(f"“{t.name[:40]}” didn't take it", f"I chose “{name[:40]}”, but the list doesn't show it.")


# --- keys and the clipboard, only when nothing else will do -------------------------------------------------------------
class Key(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("how", wintypes.DWORD), ("when", wintypes.DWORD), ("more", ctypes.c_size_t)]


class Either(ctypes.Union):
    _fields_ = [("key", Key), ("room", ctypes.c_ubyte * 32)]


class Event(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("is_", Either)]


def keys(hwnd: int, hold: Hold, *codes: int) -> None:
    """These keys together, and only into that window."""
    hold.ok()
    if user32.GetForegroundWindow() not in boxes_of(hwnd):
        raise Trouble("That window isn't in front any more", "So I pressed nothing.")
    down = [Event(1, Either(key=Key(vk=c))) for c in codes]
    up = [Event(1, Either(key=Key(vk=c, how=2))) for c in reversed(codes)]
    all_ = (Event * (2 * len(codes)))(*down, *up)
    if windows.sends(all_, len(all_), ctypes.sizeof(Event)) != len(all_):
        windows.sends((Event * len(up))(*up), len(up), ctypes.sizeof(Event))  # no key may stay down
        raise Trouble("Windows didn't let me press the keys", "Perhaps that program runs as administrator.")
    time.sleep(.03)
    hold.own()


CONTROL, SHIFT, ENTER, V, T, W = 17, 16, 13, 86, 84, 87
AWAY = "ExcludeClipboardContentFromMonitorProcessing"  # Windows keeps no copy of it in its list


class Clipboard:
    """Lends the clipboard for a moment, and gives back what was on it."""

    def __init__(self, text: str, page_: bytes = b"") -> None:
        self.text, self.page, self.was = text, page_, {}  # page: the same as a piece of a web page, for who can take that

    @staticmethod
    def open() -> None:
        import win32clipboard as board
        for n in range(20):
            try:
                return board.OpenClipboard()
            except board.error:  # another program has it for a moment
                if n == 19:
                    raise Trouble("Another program holds the clipboard", "Try it once more.") from None
                time.sleep(.05)

    def __enter__(self) -> Clipboard:
        import win32clipboard as board
        self.open()
        try:
            kind = 0
            while kind := board.EnumClipboardFormats(kind):
                if kind in (2, 3, 9, 14):  # drawings, which Windows makes itself from the others
                    continue
                try:
                    self.was[kind] = board.GetClipboardData(kind)
                except (board.error, TypeError, ValueError, MemoryError):
                    continue
            board.EmptyClipboard()
            board.SetClipboardData(13, self.text)
            if self.page:
                board.SetClipboardData(board.RegisterClipboardFormat("HTML Format"), self.page)
            board.SetClipboardData(board.RegisterClipboardFormat(AWAY), b"\0\0\0\0")
        finally:
            board.CloseClipboard()
        return self

    def __exit__(self, *_) -> None:
        import win32clipboard as board
        time.sleep(.15)
        self.open()
        try:
            board.EmptyClipboard()
            for kind, data in self.was.items():
                try:
                    if kind == 15:  # files: Windows wants them in its own way
                        board.SetClipboardData(kind, files_on_board(data))
                    else:
                        board.SetClipboardData(kind, data)
                except (board.error, TypeError, ValueError):
                    continue
        finally:
            board.CloseClipboard()


def files_on_board(paths) -> bytes:
    return b"\x14\0\0\0" + b"\0" * 12 + b"\x01\0\0\0" + ("\0".join(paths) + "\0\0").encode("utf-16-le")


# --- words in a field ------------------------------------------------------------------------------------------------
def flat(text: str) -> str:
    return " ".join(text.replace("\ufffc", " ").replace("\u200b", "").split())


def focused(hwnd: int):
    """Where your cursor stands in that window, or nothing."""
    auto, _ = windows.uia()
    try:
        el = auto.GetFocusedElement()
        up = el
        for _ in range(30):
            if not up:
                return None
            if up.CurrentNativeWindowHandle and int(user32.GetAncestor(wintypes.HWND(up.CurrentNativeWindowHandle), 2) or 0) in boxes_of(hwnd):
                return el
            up = auto.ControlViewWalker.GetParentElement(up)
    except (page.ui_error(), OSError, ValueError):
        pass
    return None


def can_write(el) -> bool:
    """May words be put in there?"""
    try:
        if el.CurrentIsPassword or not el.CurrentIsEnabled:
            return False
        if text := way(el, TEXT, "IUIAutomationTextPattern"):
            fixed = text.DocumentRange.GetAttributeValue(40015)
            if isinstance(fixed, bool):
                return not fixed
        if one := way(el, WRITE, "IUIAutomationValuePattern"):
            return not one.CurrentIsReadOnly
        return el.CurrentControlType == 50004
    except (page.ui_error(), OSError, ValueError):
        return False


def send(hwnd: int, what: int, a=0, b=0) -> int:
    """A question to an older kind of field. It gets three seconds: a program that hangs must not hold him up."""
    out = ctypes.c_size_t()
    user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
    ok = user32.SendMessageTimeoutW(wintypes.HWND(hwnd), what, a, b if isinstance(b, int) else ctypes.cast(b, ctypes.c_void_p), 2, 3000, ctypes.byref(out))
    return ctypes.c_int(out.value & 0xFFFFFFFF).value if ok else -1


def old_list(el) -> tuple[int, list[str]]:
    """A drop-down list of an older program: its number and its choices, without opening it."""
    try:
        hwnd = int(el.CurrentNativeWindowHandle or 0)
        if not hwnd or not re.search(r"(?i)combobox", at.class_of(hwnd)):
            return 0, []
    except (page.ui_error(), OSError):
        return 0, []
    out = []
    for n in range(min(400, max(0, send(hwnd, 0x0146)))):  # how many
        room = ctypes.create_unicode_buffer(max(1, send(hwnd, 0x0149, n)) + 2)
        send(hwnd, 0x0148, n, room)
        out.append(room.value)
    return (hwnd, out) if out else (0, [])


def old_choose(hwnd: int, n: int) -> None:
    """And its program hears of it, as it does when you choose one."""
    send(hwnd, 0x014E, n)
    up, number = user32.GetParent(wintypes.HWND(hwnd)), user32.GetDlgCtrlID(wintypes.HWND(hwnd)) & 0xFFFF
    for said in (1, 9):  # chosen, and that it is final
        send(up, 0x0111, said << 16 | number, hwnd)


def old_selection(hwnd: int) -> tuple[int, int, str]:
    """Where the selection begins and ends in a plain field, and all that is in it."""
    first, last = wintypes.DWORD(), wintypes.DWORD()
    user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
    out = ctypes.c_size_t()
    user32.SendMessageTimeoutW(wintypes.HWND(hwnd), 0x00B0, ctypes.cast(ctypes.byref(first), ctypes.c_void_p), ctypes.cast(ctypes.byref(last), ctypes.c_void_p), 2, 3000, ctypes.byref(out))
    room = ctypes.create_unicode_buffer(max(0, send(hwnd, 0x000E)) + 2)
    send(hwnd, 0x000D, len(room), room)
    return first.value, last.value, room.value


def native(el) -> int:
    """The number of a plain Windows field, which takes words without any key."""
    try:
        hwnd = int(el.CurrentNativeWindowHandle or 0)
        return hwnd if hwnd and re.search(r"(?i)^edit$|richedit|\.edit\.|textbox", at.class_of(hwnd)) else 0
    except (page.ui_error(), OSError):
        return 0


def put_in(hwnd: int, el, text: str, hold: Hold) -> None:
    """Over what is selected there, or at the cursor."""
    if box := native(el):
        hold.ok()
        words = ctypes.create_unicode_buffer(text.replace("\r\n", "\n").replace("\n", "\r\n"))
        if send(box, 0x00C2, 1, words) != -1:
            return
    if "\n" in text and windows.short(windows.program(hwnd)) in SHELLS:
        raise Final("I put no lines in there", "In a window for commands each line would be carried out at once.")
    bring(hwnd, hold)
    if not el.CurrentHasKeyboardFocus:
        hold.ok()
        el.SetFocus()
        time.sleep(.08)
    if el.CurrentIsPassword:
        raise Final("That is a field for a password", "Those are yours to fill in.")
    with Clipboard(text):
        keys(hwnd, hold, CONTROL, V)
        time.sleep(.25)


def paste_rich(hwnd: int, text: str, page_: bytes, hold: Hold) -> bool:
    """At the cursor, as a table where the program can take one. True: he sees it there."""
    if windows.short(windows.program(hwnd)) in SHELLS:
        raise Final("I put no lines in there", "In a window for commands each line would be carried out at once.")
    bring(hwnd, hold)
    el = focused(hwnd)
    if el is not None and (el.CurrentIsPassword or OFF_LIMITS.search(f"{el.CurrentName or ''} {el.CurrentHelpText or ''}")):
        raise Final("I don't fill in that field", "Passwords, codes and card details are yours.")
    if el is None or el.CurrentControlType in (50000, 50005, 50031):
        raise Trouble("I don't see where to paste it", "Click where the table should come, and say it again.")
    was = words_on(hwnd)
    with Clipboard(text, page_):
        keys(hwnd, hold, CONTROL, V)
        time.sleep(.6)
    first = [flat(w) for w in re.split(r"[\t\r\n]+", text) if len(flat(w)) > 1][:12]
    return waits(lambda: (now := words_on(hwnd)) != was and sum(w in flat(now) for w in first) >= .7 * len(first) or holds(el, first[0] if first else text), 2.5)


def bring(hwnd: int, hold: Hold) -> None:
    """In front, so that keys go there."""
    if user32.GetForegroundWindow() in boxes_of(hwnd):
        return
    hold.ok()
    windows.bring(hwnd)
    end = time.monotonic() + 1.5
    while user32.GetForegroundWindow() not in boxes_of(hwnd) and time.monotonic() < end:
        time.sleep(.05)
    hold.own()
    if user32.GetForegroundWindow() not in boxes_of(hwnd):
        raise Trouble("I can't get that window in front", "Click it once, and say it again.")


def holds(el, text: str) -> bool:
    """Is it in there now? A field may set it out its own way: 0471234567 becomes 0471 23 45 67."""
    now, want = value_of(el), flat(text)
    bare = lambda s: re.sub(r"[\W_]+", "", s).casefold()
    return want in flat(now) or bool(bare(want)) and bare(want) in bare(now)


def write(t: Thing, text: str, hold: Hold) -> str:
    """In a field with that name. One line: in place of what was there. More lines: at the cursor, or at the end. Gives what stood there before."""
    if t.closed:
        raise Final(f"I don't fill in “{t.name[:50]}”", "Passwords, codes and card details are yours.")
    if t.fixed:
        raise Trouble(f"“{t.name[:50]}” can't be written in", "It only shows something.")
    show(t)
    was, one = value_of(t.el), way(t.el, WRITE, "IUIAutomationValuePattern")
    long = t.box[3] - t.box[1] > 60 or "\n" in was
    hold.ok()
    if one and (not was.strip() or not long):
        if taken(t.el, one, text, text):
            return was
        if value_of(t.el) != was:  # it took something else: a number box that has a most, a field with a fixed length
            now = value_of(t.el)
            raise Trouble(f"“{t.name[:40]}” didn't take all of it", f"It now says “{now[:60]}”.")
    if one and long and was.strip():  # below what you wrote yourself
        hold.ok()
        if taken(t.el, one, was.rstrip("\r\n") + "\n" + text, text):
            return was
    if was.strip() and not long:
        raise Trouble(f"“{t.name[:40]}” didn't take it", "What was there is still there.")
    if value_of(t.el) != was:  # it came after all: never a second time
        if waits(lambda: holds(t.el, text), 1):
            return was
        raise Trouble(f"“{t.name[:40]}” didn't take all of it", f"It now says “{value_of(t.el)[:60]}”.")
    put_in(t.hwnd, t.el, text, hold)
    if not waits(lambda: holds(t.el, text), 1.5):
        raise Trouble(f"“{t.name[:40]}” didn't take it", "I tried it two ways, and the words are not in it.")
    return was


def taken(el, way_, whole: str, text: str) -> bool:
    """Set at once, without keys. A busy page tells late what is in its field, so he gives it time: else he would put the words in twice."""
    try:
        way_.SetValue(whole)
    except (page.ui_error(), OSError) as e:
        if (getattr(e, "hresult", 0) or 0) != LATE:
            return holds(el, text)
    return waits(lambda: holds(el, text), 2.0)


def waits(test, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while True:
        try:
            if test():
                return True
        except (page.ui_error(), OSError, ValueError):
            pass
        if time.monotonic() > end:
            return False
        time.sleep(.06)


def write_here(hwnd: int, text: str, hold: Hold) -> tuple:
    """Where the cursor stands. Gives (that field, what was in it)."""
    bring(hwnd, hold)
    el = focused(hwnd)
    if el is None or el.CurrentControlType not in (50004, 50030, 50003, 50025, 50026, 50033) or not can_write(el):
        raise Trouble("I don't see where to type", "Click in the field you mean, or tell me its name.")
    if el.CurrentIsPassword or OFF_LIMITS.search(f"{el.CurrentName or ''} {el.CurrentHelpText or ''}"):
        raise Final("I don't fill in that field", "Passwords, codes and card details are yours.")
    was = value_of(el)
    put_in(hwnd, el, text, hold)
    if not waits(lambda: value_of(el) != was and holds(el, text), 1.5):
        raise Trouble("The words are not in it", "I put them at the cursor, but the program shows no change.")
    return el, was


def put_back(el, text: str, hold: Hold) -> bool:
    """What stood in that field before."""
    one = way(el, WRITE, "IUIAutomationValuePattern")
    hold.ok()
    try:
        if one:
            one.SetValue(text)
    except (page.ui_error(), OSError):
        pass
    return waits(lambda: flat(value_of(el)) == flat(text), .8)


# --- what you selected -----------------------------------------------------------------------------------------------
def selection(hwnd: int) -> tuple:
    """(where it is, the words, whether they can be changed there)."""
    places = [focused(hwnd)]
    if main := page.main_part(hwnd):
        places.append(main[0])
    places += [p for p in page.parts_of(hwnd)[:40] if p.CurrentControlType == 50004]  # a program that isn't in front has no cursor, but what is selected stays so
    for el in places:
        if el is None:
            continue
        if (box := native(el)) and not way(el, TEXT, "IUIAutomationTextPattern"):
            first, last, whole = old_selection(box)
            if last > first and not el.CurrentIsPassword:
                return el, whole[first:last], can_write(el)
            continue
        up, auto = el, windows.uia()[0]
        for _ in range(4):  # the words can belong to the page around it
            text = way(up, TEXT, "IUIAutomationTextPattern") if up else None
            if text:
                try:
                    got = text.GetSelection()
                    words = "".join(got.GetElement(i).GetText(40_000) for i in range(got.Length)) if got else ""
                    if words.strip("\ufffc \r\n\t"):
                        fixed = got.GetElement(0).GetAttributeValue(40015)
                        return up, words.replace("\ufffc", ""), not fixed if isinstance(fixed, bool) else can_write(up)
                except (page.ui_error(), OSError, ValueError):
                    pass
            up = auto.ControlViewWalker.GetParentElement(up) if up else None
    return None, "", False


def selection_of(box: int) -> str:
    first, last, whole = old_selection(box)
    return whole[first:last]


def replace(hwnd: int, el, old: str, new: str, hold: Hold) -> bool:
    """The selected words become others, if they are still selected. True: seen that it is so."""
    bring(hwnd, hold) if not native(el) else None
    now = selection(hwnd)
    if flat(now[1]) != flat(old):
        raise Trouble("Something else is selected now", "So I changed nothing.")
    was = value_of(el)
    put_in(hwnd, now[0] if native(now[0]) or not native(el) else el, new, hold)
    return waits(lambda: value_of(el) != was and holds(el, new), 1.5)


def select(el, words: str) -> bool:
    """These words, selected in there. The last place where they stand counts."""
    text = way(el, TEXT, "IUIAutomationTextPattern")
    if not words.strip():
        return False
    if not text:
        box = native(el)
        begin = old_selection(box)[2].replace("\r\n", "\n").rfind(words.strip().replace("\r\n", "\n")) if box else -1
        if begin < 0:
            return False
        begin += old_selection(box)[2].replace("\r\n", "\n")[:begin].count("\n")
        send(box, 0x00B1, begin, begin + len(words.strip().replace("\r\n", "\n").replace("\n", "\r\n")))
        return flat(selection_of(box)) == flat(words)
    try:
        first, *_, last = [p for p in re.split(r"[\r\n]+", words.strip()) if p.strip()] * 2
        whole = text.DocumentRange
        hit = whole.FindText(last[-200:], True, False)
        if hit is None:
            return False
        if first != last or len(last) > 200:
            begin = whole.FindText(first[:200], True, False)
            if begin is None:
                return False
            hit.MoveEndpointByRange(0, begin, 0)
        if flat(hit.GetText(40_000)) != flat(words):  # a browser counts wrong after a picture or a line of its own
            hit = page.place_of(text, whole.GetText(200_000), words)
            if hit is None or flat(hit.GetText(40_000)) != flat(words):
                return False
        hit.Select()
        return waits(lambda: flat("".join(text.GetSelection().GetElement(i).GetText(40_000) for i in range(text.GetSelection().Length))) == flat(words), .8)
    except (page.ui_error(), OSError, ValueError):
        return False


# --- what came of it -------------------------------------------------------------------------------------------------
@dataclass
class Look:
    title: str = ""
    url: str = ""
    boxes: dict = field(default_factory=dict)
    things: Counter = field(default_factory=Counter)
    gone: bool = False
    words: str = ""  # what you can read there


def words_on(hwnd: int) -> str:
    """The first part of what stands there, to see whether it changes."""
    try:
        if main := page.main_part(hwnd):
            return main[1].DocumentRange.GetText(12_000).replace("\ufffc", " ")
        auto, _ = windows.uia()
        ask = auto.CreateCacheRequest()
        ask.AddProperty(NAME)
        found = auto.ElementFromHandle(hwnd).FindAllBuildCache(4, auto.CreatePropertyCondition(KIND, 50020), ask)
        return "\n".join(found.GetElement(i).CachedName or "" for i in range(min(found.Length, 200)))
    except (page.ui_error(), OSError, ValueError):
        return ""


def look(hwnd: int) -> Look:
    if not user32.IsWindow(wintypes.HWND(hwnd)):
        return Look(gone=True)
    all_ = things(hwnd)
    return Look(windows.title(hwnd), windows.address(hwnd) if windows.short(windows.program(hwnd)) in windows.BROWSERS else "", {h: windows.title(h) for h in boxes_of(hwnd) if h != hwnd}, Counter((t.role, t.name, t.on, t.text) for t in all_), words=words_on(hwnd))


def changed(before: Look, now: Look, name: str = "") -> str:
    """In words, what is different. Empty: nothing that he can see."""
    if now.gone:
        return "the window closed"
    out = []
    if fresh := [t for h, t in now.boxes.items() if h not in before.boxes]:
        out.append(f"a box came up: “{next(filter(None, fresh), 'no title')[:60]}”")
    elif before.boxes and len(now.boxes) < len(before.boxes):
        out.append("the box closed")
    if now.url != before.url:
        out.append(f"the page is now “{windows.subject(now.title)[:60]}”")
    elif now.title != before.title:
        out.append(f"the window is now called “{windows.subject(now.title)[:60]}”")
    lines = lambda text: {flat(l) for l in text.splitlines()} - {""}
    if not out and (new := [l for l in map(flat, now.words.splitlines()) if l and l not in lines(before.words) and l != name]) and len(new) < 40:
        out.append(f"it now says “{privacy.hide_secrets(new[0])[:80]}”")
    if not out and now.things != before.things:
        fresh = [n for (role, n, _, _) in (now.things - before.things) if n and n != name][:4]
        out.append(f"there is now {', '.join(f'“{n[:40]}”' for n in fresh)}" if fresh else "something in it changed")
    return "; ".join(out)


def came_of(hwnd: int, before: Look, job, name: str = "", seconds: float = 2.6) -> str:
    """Looks until something changed and has come to rest."""
    end, last = time.monotonic() + seconds, None
    while job.going:
        time.sleep(.15)
        now = look(hwnd)
        what = changed(before, now, name)
        if what and (last == now or now.gone):
            return what
        last = now if what else None
        if time.monotonic() > end + (2 if what else 0):
            return what
    return ""


# --- tabs ------------------------------------------------------------------------------------------------------------
@dataclass(eq=False)
class Tab:
    hwnd: int
    name: str
    on: bool
    el: object = None
    pinned: bool = False


def tabs(hwnd: int) -> list[Tab]:
    """The tabs of a program, not those that a page has of its own."""
    if windows.short(windows.program(hwnd)) not in TABBED:
        return []
    try:
        auto, _ = windows.uia()
        top, ask = auto.ElementFromHandle(hwnd), auto.CreateCacheRequest()
        for what in (NAME, BOX, PICKED):
            ask.AddProperty(what)
        inside = top.FindFirst(4, auto.CreatePropertyCondition(KIND, 50030)) if windows.short(windows.program(hwnd)) in windows.BROWSERS else None
        edge = inside.CurrentBoundingRectangle if inside else None
        found, out = top.FindAllBuildCache(4, auto.CreatePropertyCondition(KIND, 50019), ask), []
        for one in map(found.GetElement, range(min(found.Length, 300))):
            r, whole = one.CachedBoundingRectangle, one.CachedName or ""
            if edge and edge.bottom > edge.top and r.top >= edge.top and r.bottom > r.top:
                continue
            if name := MEMORY.sub("", whole).strip():
                out.append(Tab(hwnd, name, one.GetCachedPropertyValue(PICKED) is True, one, bool(re.search(r"\bpinned\b", whole[len(name):], re.I))))
        return out
    except (page.ui_error(), OSError, ValueError, AttributeError) as e:
        print("The tabs could not be seen:", repr(e)[:120], flush=True)
        return []


def the_tab(tab: Tab) -> Tab | None:
    """The same one, as it is now."""
    now = tabs(tab.hwnd)
    try:
        number = tuple(tab.el.GetRuntimeId())
        return next((t for t in now if tuple(t.el.GetRuntimeId()) == number), None)
    except (page.ui_error(), OSError):
        return None


def to_tab(tab: Tab, hold: Hold) -> bool:
    """The page you see becomes that one."""
    if not tab.on:
        press(Thing(tab.el, tab.name, "tab", hwnd=tab.hwnd), hold)
    return waits(lambda: (now := the_tab(tab)) is not None and now.on, 2)


def close_tab(tab: Tab, hold: Hold) -> bool:
    """Its own cross. False: it is still there, so it asks you something."""
    auto, _ = windows.uia()
    there = lambda: bool(user32.IsWindow(wintypes.HWND(tab.hwnd))) and the_tab(tab) is not None

    def cross():
        found = tab.el.FindAll(4, auto.CreatePropertyCondition(KIND, 50000))
        return next((b for b in map(found.GetElement, range(min(found.Length, 10))) if re.match(r"(?i)close\b|sluiten|fermer|schließen", b.CurrentName or "") or (b.CurrentAutomationId or "") == "CloseButton"), None)
    hold.ok()
    button = cross()
    if button is None:  # a narrow tab shows no cross until you are on it
        to_tab(tab, hold)
        button = cross()
    if button is not None:
        press(Thing(button, "Close", "button", hwnd=tab.hwnd), hold)
    else:
        if not (the_tab(tab) or tab).on:
            raise Trouble(f"I can't get to “{tab.name[:50]}”")
        bring(tab.hwnd, hold)
        keys(tab.hwnd, hold, CONTROL, W)
    return waits(lambda: not there(), 2.5)


# --- a window that asks for a file -------------------------------------------------------------------------------------
OPEN = {"open", "openen", "ouvrir", "öffnen", "attach", "choose", "select", "upload", "insert", "import", "ok"}


def chooser(hwnd: int) -> int:
    """Windows' own file window that is open in front, or that belongs to that window. 0: there is none."""
    auto, _ = windows.uia()
    for one in dict.fromkeys([hwnd, *boxes_of(hwnd)]):
        if at.class_of(one) == "#32770":
            try:
                if auto.ElementFromHandle(one).FindFirst(4, auto.CreateAndCondition(auto.CreatePropertyCondition(OWN_ID, "1148"), auto.CreatePropertyCondition(KIND, 50004))):
                    return one
            except (page.ui_error(), OSError):
                continue
    return 0


def give_files(box: int, paths: list[str], hold: Hold) -> None:
    """The names in the field for them, and Open. Never in a window that saves something."""
    auto, ui = windows.uia()
    top = auto.ElementFromHandle(box)
    fields = top.FindAll(4, auto.CreateAndCondition(auto.CreatePropertyCondition(OWN_ID, "1148"), auto.CreatePropertyCondition(KIND, 50004)))
    buttons = top.FindAll(4, auto.CreateAndCondition(auto.CreatePropertyCondition(OWN_ID, "1"), auto.CreateOrCondition(auto.CreatePropertyCondition(KIND, 50000), auto.CreatePropertyCondition(KIND, 50031))))
    if fields.Length != 1 or buttons.Length != 1:
        raise Trouble("I don't know this file window", "It is not the one of Windows itself.")
    called = (buttons.GetElement(0).CurrentName or "").replace("&", "").strip()
    if called.casefold() not in OPEN:
        raise Final("This window saves a file", f"Its button says “{called[:30]}”. I only choose files that are there already.")
    text = paths[0] if len(paths) == 1 else " ".join(f'"{p}"' for p in paths)
    hold.ok()
    fields.GetElement(0).GetCurrentPattern(WRITE).QueryInterface(ui.IUIAutomationValuePattern).SetValue(text)
    if value_of(fields.GetElement(0)) != text:
        raise Trouble("The file window didn't take the name")
    press(Thing(buttons.GetElement(0), called, "button", hwnd=box), hold)
    if waits(lambda: not user32.IsWindow(wintypes.HWND(box)) or not user32.IsWindowVisible(wintypes.HWND(box)), 4):
        return
    asks = [h for h in lead.windows_of(box) if h != box and box in owners(h)]
    raise Trouble("The file window is still open", f"Windows says: {around_it(Thing(None, '', 'button', hwnd=asks[0]))[:160]}" if asks else "It didn't take the file.")
