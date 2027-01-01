"""Keeps passwords, keys and card numbers out of what is sent to an AI provider.

Only values a request never needs are removed. Email addresses and phone numbers
stay. A picture cannot be filtered.

Whatever comes back mentioning the placeholder must never be typed or acted on,
or it would overwrite the user's real value.
"""

from __future__ import annotations

import re

HIDDEN = "[hidden by Kettle]"

_WHOLE = (
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
    r"AIzaSy[A-Za-z0-9_-]{20,}",
    r"\bsk-[A-Za-z0-9_-]{20,}",
    r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bxox[abprs]-[A-Za-z0-9-]{20,}",
    r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
)
_WHOLE_RE = re.compile("|".join(_WHOLE), re.DOTALL)
# "password: x", "api_key=x", "client_secret": "x" (also inside embedded JSON).
_ASSIGNED_RE = re.compile(
    r"""(?i)((?:password|passwd|pwd|client_secret|secret_key|api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token)"""
    r"""(?:\\?["'])?[ \t]*[:=][ \t]*(?:\\?["'])?)([^\s"'\\,;{}()\[\]<>]{6,})"""
)
_BEARER_RE = re.compile(r"(?i)(\bbearer[ \t]+)([A-Za-z0-9._~+/=-]{20,})")
_CARD_RE = re.compile(r"(?<![\w.-])[3-6](?:[ -]?\d){12,18}(?![\w.-])")


def _passes_luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def _hide_card(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group())
    return HIDDEN if _passes_luhn(digits) else match.group()


def hide_secrets(text: str) -> str:
    text = _WHOLE_RE.sub(HIDDEN, text)
    text = _ASSIGNED_RE.sub(lambda m: m.group(1) + HIDDEN, text)
    text = _BEARER_RE.sub(lambda m: m.group(1) + HIDDEN, text)
    return _CARD_RE.sub(_hide_card, text)


# Said in a sentence, as people write to each other: "the password is swordfish99", "PIN 4821".
_SAID_RE = re.compile(
    r"""(?i)\b(?:password|pass ?code|pin(?: ?code)?|(?:log-?in|sign-?in|security|access|entry|door|gate|alarm|verification|confirmation|safe|lock) code"""
    r"""|cvv|cvc)\b(?:(?:\s+(?:for|to|of|on)\s+[^\n.!?:=]{1,50}?)?\s*(?:\b(?:is|was|stays|will be)\b(?:\s+now)?\s*:?|[:=])|\s)\s*["'“]?"""
    r"""((?=[^\s"'”]*\d)[^\s"'”,;]{3,}[^\s"'”,;.!?])"""
)
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")


def _is_iban(text: str) -> bool:
    letters = re.sub(r"\s", "", text)
    return 15 <= len(letters) <= 34 and int("".join(str(int(c, 36)) for c in letters[4:] + letters[:4])) % 97 == 1


def secrets_in(text: str) -> list[tuple[int, int]]:
    """Where a password, key, bank or card number stands in what someone is about to send. A little wider than what is kept
    from an AI provider, because here the user only gets a warning."""
    found = [one.span() for one in _WHOLE_RE.finditer(text)]
    found += [one.span(2) for pattern in (_ASSIGNED_RE, _BEARER_RE) for one in pattern.finditer(text)]
    found += [one.span() for one in _CARD_RE.finditer(text) if _passes_luhn(re.sub(r"\D", "", one[0]))]
    found += [one.span() for one in _IBAN_RE.finditer(text) if _is_iban(one[0])]
    found += [one.span(1) for one in _SAID_RE.finditer(text)]
    out: list[tuple[int, int]] = []
    for begin, end in sorted(found):
        if out and begin < out[-1][1]:
            out[-1] = out[-1][0], max(end, out[-1][1])
        else:
            out.append((begin, end))
    return out
