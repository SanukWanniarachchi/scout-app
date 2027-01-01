"""Structured editable local personal profile: kept in local/profile.json, on this PC.

Fills forms on this PC (Claude never sees the details there). When you ask about one of
your own details, only that one goes to Claude with the question. Passwords, keys, card
numbers and IBANs are refused so secrets never enter the profile.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import facts
import privacy
import store

# (key, label, placeholder)
FIELDS: tuple[tuple[str, str, str], ...] = (
    ("name", "Name", "Your full name"),
    ("email", "Email", "you@example.com"),
    ("phone", "Phone", "+94 77 123 4567"),
    ("street", "Street address", "House number and street"),
    ("city", "City", "City or town"),
    ("postcode", "Postcode", "Postal or ZIP code"),
    ("country", "Country", "Country"),
    ("role", "Work or study", "Job title, course or role"),
    ("organisation", "Company or school", "Employer, university or school"),
    ("website", "Website", "Portfolio, LinkedIn or homepage"),
    ("notes", "Preferences", "Allergies, tone, units, working hours"),
)
FIELD_MAP = {k: (label, hint) for k, label, hint in FIELDS}
_MINE = r"\bmy (?:(?:own|full|first|last|whole|home|current|personal|private|work|student|street|postal|mailing) )*"
_HOME = _MINE + r"address\b|\bwhere (?:do|am) i liv(?:e|ing)\b|\bwhere i live\b|" + _MINE + r"(?:home|house|place)\b"
_WORK = r"\bwhere (?:do|am) i (?:work|study)(?:ing)?\b"
# A question has to ask for the detail itself. A shared word is not enough: "who should I call" is not about your number
ASKED = {key: re.compile(rule) for key, rule in {
    "name": _MINE + r"(?:sur|family )?names?\b|\bwho am i\b|\bwhat am i called\b",
    "email": r"(?<!check )(?<!open )(?<!read )" + _MINE + r"e-?mails?\b(?! (?:from|to|about|inbox|app|folder)\b)",
    "phone": _MINE + r"(?:(?:mobile|cell|telephone|phone|whatsapp|contact) )*number\b|\bwhat(?:'?s| is) my (?:phone|mobile)\b",
    "street": _HOME + "|" + _MINE + r"street\b",
    "city": _HOME + "|" + _MINE + r"(?:city|town|location)\b",
    "postcode": _MINE + r"(?:address|post ?code|postal code|zip(?: code)?)\b",
    "country": _MINE + r"(?:address|country|nationality)\b|\b(?:what|which) country (?:do|am) i\b",
    "role": _MINE + r"(?:job|role|occupation|profession|degree|major|field of study)\b|\bwhat (?:do|am) i (?:do for|study)(?:ing)?\b|" + _WORK,
    "organisation": _MINE + r"(?:company|employer|school|university|uni|college|workplace)\b|\bwho do i work for\b|" + _WORK,
    "website": _MINE + r"(?:website|web ?site|homepage|home page|portfolio|linkedin)\b",
}.items()}
# Of your preferences only the sentence that fits goes along: one that shares a word with the question, or is about the same thing
THEMES = tuple(map(re.compile, (r"allerg|intoleran", r"\bdiet|vegetarian|vegan|halal|kosher", r"\bunits?\b|metric|imperial|celsius|fahrenheit", r"working hours|work hours|office hours")))
# "My email is now sam@example.org": which detail, and what it is now
_NOW = re.compile(r"\bmy (?P<what>[\w -]{3,40}?)(?: address)? (?:is now|is|(?:has |was |got )?changed to|has become|became) (?:now )?(?P<value>.+)$", re.I | re.S)
_CALLED = {key: re.compile(rule, re.I) for key, rule in {
    "name": r"(?:full |own )?name", "email": r"(?:new |personal |private |own )*e-?mail", "phone": r"(?:new |own )*(?:(?:mobile|cell|telephone|phone|whatsapp|contact)(?: number)?|number)", "city": r"(?:new |home )*(?:city|town)",
    "postcode": r"(?:new )?(?:post ?code|postal code|zip(?: code)?)", "country": r"(?:new |home )*country", "role": r"(?:new |current )*(?:job|job title|role|occupation|profession)",
    "organisation": r"(?:new |current )*(?:company|employer|school|university|uni|college|workplace)", "website": r"(?:new |own )*(?:website|web ?site|homepage|home page|portfolio)"}.items()}
_LIKE = {"email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "phone": re.compile(r"\+?\d[\d ()/-]{4,}\d"), "website": re.compile(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?")}
MAX_LEN = 240
MAX_NOTES = 400


class Profile:
    def __init__(self, folder: Path) -> None:
        self.file = folder / "profile.json"
        self.values: dict[str, str] = {}
        self.when: dict[str, float] = {}
        loaded = store.read(self.file, {}, dict)
        raw_vals = loaded.get("values") if isinstance(loaded.get("values"), dict) else {}
        raw_when = loaded.get("when") if isinstance(loaded.get("when"), dict) else {}
        for key in FIELD_MAP:
            val = raw_vals.get(key)
            if isinstance(val, str) and val.strip():
                self.values[key] = val.strip()
                ts = raw_when.get(key)
                self.when[key] = float(ts) if isinstance(ts, (int, float)) else 0.0

    def save(self) -> bool:
        return store.write(self.file, {"values": self.values, "when": self.when}, neat=True)

    def _keep(self, old_values: dict[str, str], old_when: dict[str, float]) -> None:
        if not self.save():
            self.values, self.when = old_values, old_when
            raise ValueError("I couldn't write that down. Is the disk full?")

    def get(self, key: str) -> str:
        return self.values.get(key, "")

    def set(self, key: str, value: str) -> tuple[str, str]:
        """Set or clear one field. Returns (new_value, old_value). Rejects secrets."""
        if key not in FIELD_MAP:
            raise ValueError(f"Unknown profile field: {key}")
        clean = " ".join(str(value or "").split())[: (MAX_NOTES if key == "notes" else MAX_LEN)]
        if clean and (privacy.HIDDEN in clean or privacy.secrets_in(clean) or privacy.hide_secrets(clean) != clean):
            raise ValueError("I don't keep passwords, keys or card numbers in your profile.")
        old = self.values.get(key, "")
        if clean == old:
            return clean, old
        was_v, was_w = dict(self.values), dict(self.when)
        if clean:
            self.values[key] = clean
            self.when[key] = time.time()
        else:
            self.values.pop(key, None)
            self.when.pop(key, None)
        self._keep(was_v, was_w)
        return clean, old

    def told(self, words: str) -> tuple[str, str] | None:
        """(field, what it is now) when you say that a detail in your profile is another one now. None: it isn't about one that is filled in, or not plainly said."""
        if not (m := _NOW.search(words)):
            return None
        key = next((k for k, rule in _CALLED.items() if rule.fullmatch(m["what"].strip())), "")
        if not self.values.get(key):
            return None
        value = m["value"].strip().rstrip(" .!?")
        if key in _LIKE:
            value = found[0].strip() if (found := _LIKE[key].match(value)) and len(found[0]) > len(value) - 2 else ""
        elif len(value.split()) > 6 or re.search(r"[,;:.!?]\s|\b(?:and|but|because|so|not|when|until|very|really)\b", value, re.I):
            value = ""  # more than the detail itself: that is something to remember, no field
        return (key, value) if value else None

    def clear(self, key: str) -> str:
        _, old = self.set(key, "")
        return old

    def clear_all(self) -> dict[str, str]:
        old = dict(self.values)
        if not old:
            return old
        was_v, was_w = dict(self.values), dict(self.when)
        self.values, self.when = {}, {}
        self._keep(was_v, was_w)
        return old

    def put_back(self, snapshot: dict[str, str]) -> None:
        was_v, was_w = dict(self.values), dict(self.when)
        now = time.time()
        for key, val in snapshot.items():
            if key in FIELD_MAP and val:
                self.values[key] = val
                self.when.setdefault(key, now)
        self._keep(was_v, was_w)

    def filled(self) -> list[tuple[str, str, str]]:
        """[(key, label, value)] for every non-empty field, in display order."""
        return [(key, label, self.values[key]) for key, label, _ in FIELDS if self.values.get(key)]

    def for_form(self) -> str:
        """Labelled lines that forms.py parses directly on this PC."""
        labels = {
            "name": "Name",
            "email": "Email",
            "phone": "Phone",
            "street": "Street",
            "city": "City",
            "postcode": "Postcode",
            "country": "Country",
            "role": "Job title",
            "organisation": "Company",
            "website": "Website",
            "notes": "Notes",
        }
        return "\n".join(f"{labels[k]}: {self.values[k]}" for k, _, _ in FIELDS if self.values.get(k))

    def asked_for(self, question: str) -> list[dict]:
        """The details that this question asks for, and no other, in the same shape as Facts.all. This is all that Claude ever gets of the profile."""
        low, out = " ".join(question.casefold().replace("’", "'").split()), []
        for key, label, _ in FIELDS:
            if (val := self.values.get(key)) and key != "notes" and ASKED[key].search(low):
                out.append({"id": f"profile:{key}", "text": f"The user's {label.lower()} is {val}.", "when": self.when.get(key, 0.0), "profile": key})
        want, all_ = facts.stems(low), re.search(r"\bmy preferences?\b", low)
        for n, one in enumerate(self.preferences()):
            if all_ or facts.alike(want, facts.stems(one)) or any(t.search(low) and t.search(one.casefold()) for t in THEMES):
                out.append({"id": f"profile:notes:{n}", "text": f"User preference: {one}", "when": self.when.get("notes", 0.0), "profile": "notes", "part": one})
        return out

    def preferences(self) -> list[str]:
        """Your preferences, a sentence at a time."""
        return [s for s in re.split(r"(?<=[.;!?])\s+", self.values.get("notes", "")) if s]

    def forget(self, some: list[dict]) -> dict[str, str]:
        """Takes out what asked_for gave: whole fields, of the preferences only those sentences. Gives what stood there, for put_back."""
        old, was_v, was_w = {}, dict(self.values), dict(self.when)
        for key in dict.fromkeys(one["profile"] for one in some):
            if not self.values.get(key):
                continue
            parts = [one["part"] for one in some if one["profile"] == key and "part" in one]
            left = " ".join(s for s in self.preferences() if s not in parts) if parts else ""
            if left == self.values[key]:
                continue
            old[key] = self.values[key]
            if left:
                self.values[key] = left
            else:
                self.values.pop(key)
                self.when.pop(key, None)
        if old:
            self._keep(was_v, was_w)
        return old
