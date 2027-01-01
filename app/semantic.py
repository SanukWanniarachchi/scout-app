"""Compact 100% local semantic vectors for hybrid file search (zero model downloads, zero text stored).

Each text chunk becomes a 128-dim float16 unit vector combining:
- 56 curated everyday/work/study/tech concept axes (catching synonyms & paraphrases like rent<->lease,
  flight<->airline/baggage, bill<->invoice, doctor<->clinic, cv<->resume), and
- 72 signed feature-hashed stem + char 4-gram dimensions (catching typos, compounds, and domain terms).

Vectors are irreversible numeric summaries, so raw file text is never stored in library.db.
"""

from __future__ import annotations

import math
import re
import zlib

import numpy as np

import facts

# 56 distinct everyday, work, study, finance, legal, travel, health and technical concept clusters.
_CONCEPT_GROUPS: tuple[str, ...] = (
    "rent lease landlord tenant deposit apartment flat housing accommodation roommate tenancy sublet",
    "invoice bill receipt payment paid due total charge fee cost price amount euro euros dollar dollars rupee rupees lkr usd eur",
    "budget expense expenses spending income salary paycheck payroll wage wages bank account savings loan mortgage interest tax taxes",
    "contract agreement terms clause clauses policy policies warranty liability renewal cancel cancellation signature legal binding",
    "travel trip flight flights airline airport boarding hotel booking reservation itinerary luggage baggage passport visa train ticket",
    "study exam exams test quiz midterm final lecture lectures course coursework assignment homework essay thesis rubric grade university syllabus",
    "resume cv curriculum vitae interview job career employer company hiring offer promotion reference portfolio applicant candidate",
    "meeting agenda minutes action items deadline schedule calendar appointment milestone timeline roadmap standup sync",
    "medical health doctor clinic hospital prescription diagnosis allergy allergic symptom patient pharmacy medicine vaccine",
    "recipe recipes cook cooking ingredient ingredients soup meal dinner lunch breakfast bake baking kitchen food dish spice ginger garlic",
    "weather rain umbrella wind storm forecast temperature sunny cloud clouds climate valley season winter summer",
    "wireless radio antenna signal lorawan mqtt sensor sensors gateway gateways node nodes bluetooth wifi zigbee telemetry iot",
    "software code programming python javascript typescript java rust golang bug error exception crash debug compiler refactor",
    "database sql sqlite postgres mysql table tables schema query index migration backup restore json csv",
    "server cloud docker kubernetes deploy deployment container api endpoint http https webhook microservice",
    "security privacy encryption certificate tls ssl firewall phishing scam malware antivirus vulnerability audit",
    "shopping order delivery parcel package shipping tracking courier return refund store cart checkout discount",
    "vehicle car driving maintenance fuel petrol diesel parking licence license repair garage service tyre tire mileage",
    "project proposal report summary overview analysis chart graph figure figures metric metrics quarterly annual",
    "electricity water gas utility utilities internet broadband fibre fiber router meter outage",
    "email mail inbox newsletter draft reply recipient attachment message chat slack teams whatsapp",
    "photo photos picture image screenshot camera lens portrait album gallery wallpaper graphic",
    "video film movie audio podcast music song playlist speaker microphone subtitle transcript",
    "book books chapter novel author reading library magazine article paper journal citation",
    "fitness gym workout exercise running cycling swim swimming marathon calories nutrition weight",
    "family parent parents mother father child children sibling wedding birthday anniversary gift",
    "garden plant plants tree trees soil compost flower flowers lawn greenhouse harvest",
    "sea harbour harbor port boat ship vessel ferry tide tides mooring anchor marina coast lighthouse",
    "hardware cpu gpu ram memory disk ssd battery voltage circuit board resistor capacitor solder",
    "design layout typography font color colour palette wireframe mockup prototype ui ux",
    "marketing sales client customer lead campaign brand social media seo conversion revenue",
    "hr onboarding leave vacation holiday sick benefits appraisal performance review",
    "print printer scanner scan pdf document docx spreadsheet excel powerpoint slide slides",
    "science physics chemistry biology experiment lab laboratory hypothesis molecule cell gene",
    "math mathematics algebra calculus equation formula matrix vector probability statistics integral",
    "history historical century empire war revolution treaty ancient museum archive",
    "geography map city country border mountain river ocean island continent population",
    "language translation dictionary grammar vocabulary dialect pronunciation bilingual",
    "guitar piano violin drums chord melody rhythm tempo orchestra symphony",
    "sport sports football soccer cricket tennis basketball match tournament score league",
    "pet pets dog cat vet veterinary breed adoption shelter feeding",
    "home furniture kitchen bedroom bathroom repair plumber electrician paint renovation",
    "event party concert festival conference workshop ticket invite invitation guest",
    "charity donate donation volunteer nonprofit community fundraiser grant",
    "crypto bitcoin ethereum blockchain wallet token exchange staking",
    "ai machine learning neural model transformer prompt llm embedding whisper ocr",
    "git commit branch merge pull request repository diff rebase stash",
    "windows desktop taskbar explorer registry powershell terminal shortcut hotkey",
    "startup founder investor pitch equity valuation runway seed series",
    "law court lawsuit judge attorney lawyer copyright patent trademark compliance",
    "insurance claim premium deductible coverage policy accident liability",
    "farming agriculture crop crops irrigation tractor livestock harvest organic",
    "energy solar wind turbine battery grid kilowatt renewable carbon",
    "architecture building blueprint concrete steel floorplan structural permit",
    "fashion clothes clothing shirt shoes jacket size fabric tailor",
    "news press journalist headline editorial broadcast media report",
)

N_CONCEPTS = len(_CONCEPT_GROUPS)
N_HASH = 192
DIM = N_CONCEPTS + N_HASH
CONCEPT_WEIGHT = 0.85
HASH_WEIGHT = 0.52
SEMANTIC_MIN = 0.44

_WORD_RE = re.compile(r"[^\W_]+")
_CONCEPT_INDEX: dict[str, list[int]] = {}
for _idx, _group in enumerate(_CONCEPT_GROUPS):
    for _raw in _group.split():
        for _tok in (_raw, facts.stem(_raw)):
            if len(_tok) > 1:
                _bucket = _CONCEPT_INDEX.setdefault(_tok, [])
                if _idx not in _bucket:
                    _bucket.append(_idx)


def _tokens(text: str) -> list[str]:
    out = []
    for w in _WORD_RE.findall(text.casefold()):
        if w in facts.SMALL:
            continue
        if len(w) > 1 or w.isdigit():
            out.append(w)
    return out


def _hash_slot(key: str) -> tuple[int, float]:
    h = zlib.crc32(key.encode("utf-8"))
    return h % N_HASH, 1.0 if (h >> 16) & 1 else -1.0


def embed(text: str) -> np.ndarray:
    """128-dim unit float16 vector for a document chunk or query. Zero vector if no content tokens."""
    toks = _tokens(text)
    vec = np.zeros(DIM, dtype=np.float32)
    if not toks:
        return vec.astype(np.float16)

    concept_counts: dict[int, int] = {}
    hash_acc = np.zeros(N_HASH, dtype=np.float32)

    for w in toks:
        st = facts.stem(w)
        axes = _CONCEPT_INDEX.get(w) or _CONCEPT_INDEX.get(st)
        if axes:
            for ax in axes:
                concept_counts[ax] = concept_counts.get(ax, 0) + 1
        for k in range(4):
            slot, sign = _hash_slot(f"w{k}:{st}")
            hash_acc[slot] += sign * 0.75
        if len(w) >= 4:
            padded = f"<{w}>"
            for i in range(len(padded) - 3):
                g_slot, g_sign = _hash_slot("g:" + padded[i : i + 4])
                hash_acc[g_slot] += g_sign * 0.55

    c_vec = np.zeros(N_CONCEPTS, dtype=np.float32)
    for ax, count in concept_counts.items():
        c_vec[ax] = math.log1p(count)

    c_norm = float(np.linalg.norm(c_vec))
    h_norm = float(np.linalg.norm(hash_acc))
    if c_norm > 0 and h_norm > 0:
        vec[:N_CONCEPTS] = (c_vec / c_norm) * CONCEPT_WEIGHT
        vec[N_CONCEPTS:] = (hash_acc / h_norm) * HASH_WEIGHT
    elif c_norm > 0:
        vec[:N_CONCEPTS] = c_vec / c_norm
    elif h_norm > 0:
        vec[N_CONCEPTS:] = hash_acc / h_norm

    total = float(np.linalg.norm(vec))
    if total > 0:
        vec /= total
    return vec.astype(np.float16)


def embed_query(words: list[str]) -> np.ndarray | None:
    """Embed a list of query terms (expanding '|' alternatives)."""
    joined = " ".join(w.replace("|", " ") for w in words if w)
    if not joined.strip():
        return None
    vec = embed(joined)
    return vec if float(np.linalg.norm(vec.astype(np.float32))) > 0 else None


def from_blob(blob: bytes) -> np.ndarray | None:
    if not blob or len(blob) != DIM * 2:
        return None
    return np.frombuffer(blob, dtype=np.float16)


def similarity(a: str, b: str) -> float:
    va, vb = embed(a).astype(np.float32), embed(b).astype(np.float32)
    return float(np.dot(va, vb))
