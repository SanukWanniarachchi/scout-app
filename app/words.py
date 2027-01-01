"""What you mean. Plain rules, at once and on this PC. What they don't cover comes back as "other", so he never guesses at doing something."""

from __future__ import annotations

import re
from dataclasses import dataclass

from memory import tidy
from verbs import verb


@dataclass(frozen=True)
class Ask:
    do: str        # find, open, name, forget, list, bag, shut, inside, away, stop, other
    what: str = ""  # the words that go with it
    open: bool = False
    on: str = ""   # what it should happen to
    who: str = ""  # whom it is for
    things: list | None = None  # what is meant, when that is known already. []: the window in front. None: still to be worked out
    look: str = ""  # a file to look for first
    words: str = ""  # the part of the sentence it is


POLITE = re.compile(r"^(?:(?:hey|hi|ok|okay|so|um+|uh+|well|kettle|please|now|can you|could you|would you|will you|i want you to|i need you to|i want to|i'd like to|let's|just|quickly) )+")
END = re.compile(r"(?: (?:please|kettle|for me|now|thanks|thank you|right now|quickly|will you|would you|can you))+$")
FIND = r"(?:find|look for|search for|search|locate|get|bring|bring up|pull up|show|give|where is|where's|where are|where did i (?:put|save)|have you seen|do you have|do i have|which is|what is|what's)"
FILES = r"(?:assignment|coursework|homework|essay|report|submission|file|document|doc|pdf|spreadsheet|excel|slides|presentation|powerpoint|picture|photo|image|screenshot|video|recording|zip|csv|notes?|cv|resume|draft|download)s?"
NAME = r"(?P<name>[\w' -]{2,50})"
THIS = r"(?:(?:this|the|that|these|those) (?:one|ones|files?|links?|page|document|picture|text|folder|things?)|this|that|it|these|those)"
NEWEST = r"\b(?:latest|last|newest|most recent)\b"
RULES = (
    ("stop", r"(?:(?:oh |no |wait |just |now )*(?:stop|cancel|abort|halt|quit)(?: (?:it|that|this|now|looking|searching|working|talking|checking|thinking|(?:doing|with) (?:it|that|this)|what (?:you're|you are) doing|(?:the|that|this) (?:search|check|job|answer)))?|never ?mind(?: (?:that|it))?|forget (?:about )?(?:it|that)|don't(?: do (?:it|that))?|leave it|enough|that's enough|nothing|no|(?:be )?quiet|shut up)"),
    ("list", r"(?:what (?:do|did) you (?:remember|know)(?: about me)?|what have you remembered|(?:show|list|tell)(?: me)? (?:my|all|all my|the) (?:names|shortcuts)|(?:show|open)(?: me)? your memory|which names do you know|what names do you know|(?:show me )?everything you (?:know|remember)(?: about me)?)"),
    ("shut", r"(?:close|shut) (?:your|the) (?:bag|pot|lid)"),
    ("inside", r"(?:what(?:'s| is)? (?:do you have )?in (?:your|the|my) (?:bag|pot)|what (?:do you have|are you (?:holding|carrying|keeping))(?: in (?:your|the) (?:bag|pot))?)"),
    ("bag", r"(?:open|show(?: me)?) (?:your|the) (?:bag|pot|lid)"),
    ("away", r"(?:go away|go home|hide|leave|goodbye|bye|bye bye)"),
    ("name", rf"remember {THIS} as {NAME}"),  # "save this as draft" is about a file, or about a program: Claude reads that
    ("name", rf"(?:call|name) {THIS} (?!(?:by|after|from|using|according to|based on) )(?!(?:{FILES}|number|person|contact|function|method|variable|class|man|woman|guy|company|shop|store|place|street|animal|colou?r|part|parts|word|song|tune|movie|film|back|now|again|later|off|out)$){NAME}"),
    ("name", rf"when(?:ever)? i say {NAME},? i mean {THIS}"),
    ("where", r"(?:where was i|where were we|where did i (?:leave off|stop)|what (?:was i|were we) (?:doing|working on|up to|busy with|at)(?: last| before| just now| earlier| yesterday| today)?|what did i (?:do|work on)(?: last| before| earlier| today| yesterday)?)"),
    ("day", r"(?:where (?:did|has|does) (?:my|the|all my) (?:whole )?(?:day|time|morning|afternoon|evening) (?:go|gone|went)(?: to)?(?: today| yesterday)?|(?:what|how) did i spend (?:my|the) (?:day|time)(?: on)?(?: today| yesterday)?|what (?:did i|have i) (?:spend|spent) (?:my|the most|most) (?:day|time)(?: on)?(?: today| yesterday)?)"),
    ("back", r"(?:take me back(?: there| to (?:it|that|what i was (?:doing|working on)|my work|work))?|(?:go )?back to (?:work|my work|what i was (?:doing|working on))|bring me back)"),
    ("unpast", r"(?:forget|delete|clear|erase|wipe) (?:what i (?:did|was doing|worked on|have done)|everything i did|my (?:history|day|past))"),
    ("talks", r"what (?:did|have|were) we (?:talk|talked|talking|discuss|discussed|discussing|spoken|speak)(?: about)?(?: (?:last|before|earlier|today|yesterday|this week|lately|so far))?|(?:show|list)(?: me)? (?:our|my|all our) (?:conversations?|chats?|talks?|subjects?)"),
    ("untalk", r"(?:forget|delete|clear|erase|wipe) (?:(?:everything |all )?(?:that )?(?:what )?we (?:talked|spoke|said|discussed)(?: about)?|(?:our|all our|my|all my) (?:conversations?|chats?|talks?))"),
    ("notes", r"(?:(?:show|list|open|read|see|what are|where are)(?: me)?(?: all)?(?: of)? (?:my|the) (?:sticky )?notes|(?:my |all my )?notes|(?:do i have|are there)(?: any)? notes(?: here| on this)?|what notes do i have)"),
    ("made", r"(?:(?:open|show(?: me)?) (?:your|the kettle|kettle's|kettle) folder|(?:show me |open )?(?:what|everything|the (?:things|files)|things|files)(?: that)? you(?:'ve| have)? (?:made|saved|created)(?: for me)?|what (?:have you|did you) (?:make|made|saved?|created?)(?: for me)?|where (?:do you|are the things you) (?:save|keep|put|made?)(?: (?:things|files|it|everything))?)"),
    ("forget", rf"forget (?:about |the name |what )?{NAME}(?: means)?"),
)


HEAD = re.compile(r"(?:(?:make|write|take|leave|put|pin|stick|add|create|attach)(?: me)?(?: an?| this| the)? (?:sticky )?note|(?:sticky )?note(?: down| to self)?|remind me(?= here\b| when i\b| next time i\b))\b[:,]?", re.I)
PLACE = re.compile(r" *(?:(?:on|to|for|in|with|onto) )?(?:(?:this|the|that|my) (?P<on>window|page|file|tab|document|site|website|app|program|one)|(?P<here>here|(?:on|to|for) (?:this|it))|(?:when|next time) i(?:'m| am)? ?(?:(?:open|come|get|go|see|use|back)\b ?)+(?:(?:here|to|this|it|the|that)\b ?)*(?P<then>window|page|file|tab|document|site|website|app|program)?)(?: ?again)?\b[:,]?", re.I)
SAYS = re.compile(r" *(?:(?:that|which) says|saying|says|that|with|to)\b[:,]? *", re.I)
START = re.compile(r"^(?:(?:hey|hi|ok|okay|so|um+|uh+|well|kettle|please|now|can you|could you|would you|will you|i want you to|just|quickly)[ ,]+)+", re.I)


# what is there already: "out of these pictures", "of the ones I selected". Never something to look for by its name in all your folders
_THINGS = r"(?:files?|documents?|docs|pdfs|pictures|photos|images|screenshots|presentations|slides|spreadsheets|videos|recordings|songs|zips|folders|wallpapers|backgrounds|essays|reports|icons|ones|things|items)"
AMONG = re.compile(rf"\b(?:out of|of|among|amongst|from|between|in)\s+(?:all\s+|any\s+|both\s+)?(?:of\s+)?(?P<on>(?:these|those|them|the (?:selected|highlighted))(?:\s+(?:[\w-]+\s+){{0,2}}?{_THINGS}\b(?:\s+(?:that |which )?i(?:'ve| have)? (?:just )?(?:selected|highlighted|marked|clicked|chose|picked))?|(?=\W*$|\s+(?:is|are|was|has|have|looks?|shows?|does|do|would|should|can|fits?|goes|mentions?|says?|contains?|with|that|to|for|and|which)\b))"
                   rf"|(?:the|all) (?:[\w-]+\s+){{0,2}}?{_THINGS} (?:that |which )?i(?:'ve| have)? (?:just )?(?:selected|highlighted|marked|clicked|chose|picked))", re.I)
ASKS = re.compile(r"(?:which|what|who|where|how many|how much|show(?: me)?|tell me|find(?: me)?|give me|pick(?: me| out)?|choose|is any|is one|are any|do any|does any|is there|are there|of|out of|among|from)\b")


# not the name of something in your folders: one of the things you just had, a part of what you see, or something on the web
_THERE = r"(?:this|that|these|those|the|my) (?:[\w-]+ )?(?:folder|window|page|document|file|pdf|code|text|sheet|spreadsheet|table|e?-?mail|message|letter|chapter|video|picture|photo|image|list|article|site|website|tab|channel|paragraph|slide|slides|sentence|book|program|app|screen|essay|report|lecture|question|line)"
POINTS = re.compile(rf"\bones?\b(?! ?(?:note|drive)\b)|\b(?:these|those|it|its|them|they|you|we|here|both|this(?! (?:pc|computer|week|month|year|semester|term|morning|afternoon|evening|summer|winter)\b))\b|^(?:the )?(?:first|second|third|fourth|fifth|next|previous|other) [\w-]+$|^(?:the )?(?:[\w-]+ )?(?:results?|links?|menu|comments?|description)$|\bon (?:youtube|google|the (?:web|internet)|wikipedia|amazon|ebay|spotify|github|chatgpt)$|\b(?:in|with|using) (?:notepad|word|excel|powerpoint|paint|photos|chrome|edge|firefox|acrobat|vlc|vs ?code|(?:my|the|a) browser)$", re.I)
PIECE = re.compile(rf"(?:the |a |an |any |all (?:the )?)?(?:[\w-]+ )?(?:answers?|pages?|slide|part|section|chapter|mistakes?|errors?|bugs?|total|sum|dates?|words?|sentences?|paragraphs?|lines?|definitions?|differences?|button|e?-?mails?|way|reason|names?|numbers?|value|meaning|cause|solution|email address|phone number|title|method|function|class|variable)\b(?! (?:file|document|pdf|notes|folder))|.* (?:in|on|from|of) (?:here|there|in here|{_THERE})$", re.I)
SOME = re.compile(r"(?:an?|some|any|another|more) (?!.*\b(?:my|i|downloads|desktop|documents|onedrive|yesterday|today|last|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b)|(?:pictures|photos|images|videos|diagrams|memes) (?:of|about|on|for|with) (?!.*\b(?:my|i|yesterday|today|last)\b)", re.I)


def among(text: str, said: str) -> Ask | None:
    """A question about some things that are there. Pictures he looks at himself; for other files Claude decides whether their names or their words are meant."""
    if not (m := AMONG.search(text)):
        return None
    return Ask("ask", said, on=m["on"]) if ASKS.match(text) and re.search(r"\b(?:pictures?|photos?|images?|wallpapers?|screenshots?)\b", text) else Ask("other", said)


def note(said: str) -> Ask | None:
    """A note to stick on something: your own words, exactly as you said them, and what it goes on."""
    text = START.sub("", said.strip()).strip()
    head = HEAD.match(text)
    if not head:
        return None
    rest, on = text[head.end():], ""
    if place := PLACE.match(rest):
        on, rest = (place["on"] or place["then"] or "").lower(), rest[place.end():]
    elif re.match(r" *(?:to|for) ", rest, re.I) and not head[0].lower().startswith("note"):  # a note to somebody is a letter
        return None
    if says := SAYS.match(rest):
        rest = rest[says.end():]
    return Ask("note", rest.strip(" \n\t:,"), on=on)


def plain(said: str) -> str:
    """Without the small talk around it."""
    text = " ".join(re.sub(r"[^\w' -]", " ", said.replace("’", "'").casefold()).split())
    text = END.sub("", POLITE.sub("", text + " ").strip())
    return POLITE.sub("", text + " ").strip()


def exactly(said: str, part: str) -> str:
    """Those words as you said them, with their capitals and signs."""
    if not part:
        return ""
    found = re.search(r"[^\w]+".join(map(re.escape, re.findall(r"\w+", part))) + r"[^\w\s]*", said.replace("’", "'"), re.I)
    return found[0].strip(" ,?!") if found else part


ORDER = re.compile(r"(?:open|play|close|start|put|make|send|e?mail|turn|set|convert|summari[sz]e|tell|show|find|save|bag|read|check|translate|move|remind|search|give|write|rename|explain|quiz|stop|pause) ", re.I)
ALONE = {"note", "mail", "rename", "name", "forget", "how", "form"}  # what comes after these are your own words, "and" and all


# Unambiguous Whisper speech-to-text splits and confusions on command keywords, applied only when exact rules find nothing.
HEARD = (
    (re.compile(r"^(?:cattle|kettel|ketel)\b", re.I), "kettle"),
    (re.compile(r"\bdie just\b", re.I), "digest"),
    (re.compile(r"\b(?:pity f|p d f)\b", re.I), "pdf"),
    (re.compile(r"\bun do\b", re.I), "undo"),
    (re.compile(r"\btrans late\b", re.I), "translate"),
    (re.compile(r"\b(?:sum arise|summer eyes|some arise)\b", re.I), "summarize"),
    (re.compile(r"\bfat check\b", re.I), "fact check"),
    (re.compile(r"\bscreen shot\b", re.I), "screenshot"),
    (re.compile(r"\bre name\b", re.I), "rename"),
)


def heard_as(said: str) -> str:
    """Fix only unambiguous Whisper splits/confusions so local rules don't miss obvious commands."""
    out = said
    for pattern, right in HEARD:
        out = pattern.sub(right, out)
    return out


def understood(said: str, names=()) -> Ask:
    """What one sentence asks for. Two orders in one sentence are more than a rule can take: Claude reads those."""
    got = _understood(said, names)
    if got.do == "other":
        fixed = heard_as(said)
        if fixed != said:
            got = _understood(fixed, names)
            if got.do == "other":
                return Ask("other", said)
    return got


def _understood(said: str, names=()) -> Ask:
    if (m := SAY.match(said)) and tidy(m["name"]) and (all_ := parts(m["all"])):  # "when I say study time, open Spotify and Word"
        return Ask("nameset", "|".join(all_), who=tidy(m["name"]))
    one = one_order(said, names)
    if one.do in ALONE or one.do == "other" or one.do == "timer" and re.search(r"\bremind me to\b", said, re.I):
        return one
    for m in re.finditer(r",? (?:and then|and also|and|then|after that) ", said, re.I):
        rest = said[m.end():]
        if one.do == "tellwhen" and re.fullmatch(r"(?:tell|let|warn|call|ping|notify|alert)(?: me)?(?: know)?(?: please)?\W*", rest, re.I):  # "wait until it is done and tell me" is one thing
            continue
        if len(rest.split()) > 1 and one_order(said[:m.start()], names).do != "other" and (ORDER.match(rest) or one_order(rest, names).do != "other"):
            return Ask("other", said)
    if one.do == "open" or one.do == "find" and one.open:
        m = re.match(r"(?:open|start|launch)(?: up)? (.+)", START.sub("", said.strip()), re.I)
        if m and len(all_ := parts(m[1])) > 1 and tidy(one.what) not in {tidy(n) for n in names}:
            return Ask("openall", "|".join(all_))
    return one


SAY = re.compile(r"^\W*(?:(?:hey|ok|okay|kettle|please|and|so)[ ,]+)*when(?:ever)? i (?:say|tell you) [\"“']?(?P<name>[\w' -]{2,40}?)[\"”']?,? (?:then )?(?:i want you to |you (?:should |must )?|please )?(?:open|start|launch)(?: up)? (?P<all>.+)$", re.I)


def parts(said: str) -> list[str]:
    """Spotify, Word and Excel: the names, or nothing when one of them is more than a name."""
    all_ = [re.sub(r"^(?:the|my|also) ", "", p.strip(" .!?\"“”"), flags=re.I) for p in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+(?:also\s+)?", END.sub("", said.strip(" .!?")))]
    return all_ if 0 < len(all_) < 9 and all(p and len(p.split()) < 5 and not re.search(r"\b(?:to|then|with|side|next|left|right|it|them|that|this)\b", p, re.I) for p in all_) else []


def one_order(said: str, names=()) -> Ask:
    """names: the ones he knows; what you named goes before everything else."""
    text = plain(said)
    if not text:
        return Ask("other", said)
    known = {tidy(n) for n in names}
    if tidy(text) not in known and (one := note(said)):
        return one
    opening = re.fullmatch(r"(?:open(?: up)?|show(?: me)?|start|go to|bring up|pull up|get|find|where is|where's) (.+)", text)
    if tidy(text) in known:
        return Ask("open", tidy(text), True)
    if opening and tidy(opening[1]) in known:
        return Ask("open", tidy(opening[1]), not re.match(r"where|find", text))
    for do, rule in RULES:
        if m := re.fullmatch(rule, text):
            name = tidy(m.groupdict().get("name") or "")
            if do == "forget" and name not in known:
                if re.match(r"forget (?:the name|what)", text):
                    return Ask("forget", name)
                continue
            if do == "name" and (other := verb(text)) and other[0] == "convert":  # "save this as a pdf"
                break
            if do != "name" or name and not re.fullmatch(THIS, name):
                return Ask(do, name)
    if (there := among(text, said)) and not verb(text):
        return there
    if got := verb(text):
        do, what, on, who = got
        return Ask(do, exactly(said, what), on=on, who=exactly(said, who))
    first = re.match(rf"(open(?: up)?|{FIND})(?: me)? (.+)", text)
    about = re.sub(r"^(?:like|maybe|perhaps) ", "", first[2]) if first else text
    if first and first[1].startswith("open") and re.fullmatch(r"(?:this|my) (?:pc|computer)", about):
        return Ask("open", about, True)
    if first and re.fullmatch(THIS, about) and first[1].startswith("open"):
        return Ask("open", "", True, on=about)
    if first and (re.match(r"(?:this|that|these|those|it|them) ", about + " ") or POINTS.search(about)):  # what is there, or one of what you had: nothing to look for in your folders. "Give it my cv" is no search either
        return Ask("other", said)
    if first and not first[1].startswith("open") and (PIECE.match(about) or SOME.match(about)):  # a part of what you see, or anything of that kind: not one of your files
        return Ask("other", said)
    if first and first[1] == "search for" and not re.search(rf"\b(?:{FILES}|my|i)\b", about):
        return Ask("other", said)
    if first and first[1].startswith("open") and re.match(r"(?:an?|another|one more|some|any) ", about):  # not the name of something
        return Ask("other", said)
    if re.search(rf"\b{FILES}\b", about) and (first or re.match(rf"(?:(?:my|the) )?{NEWEST}", about) and len(about.split()) < 9):
        asked = bool(first) and bool(re.match(r"what|which|do ", text)) and not re.search(NEWEST, about)  # "what is a presentation" is no file
        if not asked:
            return Ask("find", about, bool(first) and first[1].startswith("open"))
    if first and re.match(r"(?:find|look for|search for|locate|where|have you seen)", first[1]) and re.search(r"\b(?:my|i|named|called|in my|on my)\b", about):
        return Ask("find", about)
    if first and re.fullmatch(r"find|look for|search for|locate|have you seen", first[1]) and not re.match(r"(?:out|an?|some\w*|any\w*|ways?|how|what|who|why|when|where|whether|if)\b", about):
        return Ask("find", about)  # "find the brief": something of yours. "Find a hotel" and "find out why" are not
    return Ask("open", about) if first and first[1].startswith("open") else Ask("other", said)
