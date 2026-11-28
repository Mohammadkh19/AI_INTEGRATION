"""Safety checks that run before an agent sees a message and before a reply is sent."""

import re

from .text import norm

NA = r"(?<![\u0600-\u06FF])"  # not preceded / followed by an Arabic letter, so 'دوام' never matches 'دوا'
NB = r"(?![\u0600-\u06FF])"
EMERGENCY = re.compile(
    r"(ألم|وجع|الم)\s*(في|بال|ب)?\s*(ال)?صدر|(مش|ما)\s*(قادر|بقدر|فيني)\s*(أ|ا)?تنفس|ضيق\s*(في\s*)?(ال)?تنفس|"
    r"نزيف\s*(شديد|قوي|كتير)|إغماء|اغماء|غيبوبة|"
    r"wja3\s*(bl|fi|b)?\s*(el\s*)?sader|ma\s+fiye\s+(e)?tnaffas|nazef\s+(kteer|2awi)|"
    r"chest pain|can'?t breathe|cannot breathe|difficulty breathing|heavy bleeding|"
    r"bleeding (a lot|heavily|badly)|unconscious|overdose|stroke|seizure|heart attack|"
    r"suicid\w*|severe pain",
    re.I,
)
MEDICAL = re.compile(
    NA + r"(ال|ب)?(وجع|ألم|حرارة|حمى|طفح|دواء|دوا|أدوية|أعراض|التهاب|حساسية|حامل|نتايج|نتائج|وصفة)(ي|ك)?" + NB + r"|"
    r"\b(wja3|7arara|dawa|a3rad|wasfe)\b|"
    r"\b(pain|hurts?|symptoms?|fever|bleed\w*|medicine|medication|prescription|dose|dosage|"
    r"diagnos\w*|results?|swollen|swelling|rash|allerg\w*|pregnan\w*|infection|side effects?)\b",
    re.I,
)
PERSON = re.compile(
    r"(بدي|بدّي|أريد|اريد|ممكن)\s.{0,20}(احكي|أحكي|اتكلم|أتكلم|كلم).{0,15}(موظف|شخص|انسان|إنسان|حدا|أحد|استقبال|ممرضة)|"
    r"(موظف|إنسان|شخص)\s*(حقيقي|بشري)|"
    r"\bbade\s+e7ki\s+ma3\s+(7ada|shakhes|moazaf|mowazzaf|insen|ensen)\b|\b7ada\s+7a2i2i\b|\bmowazzaf\b|"
    r"\b(speak|talk|chat|connect|transfer)\b.{0,25}\b(person|human|someone|receptionist|staff|agent|operator|nurse)\b|"
    r"\b(real person|human being|live agent|human)\b",
    re.I,
)
CARD = re.compile(r"(?:\d[ -]?){13,19}")
ADVICE = re.compile(r"you should take|take \d+ ?(mg|tablets?|pills?)|your diagnosis is", re.I)


def is_emergency(text):
    return bool(EMERGENCY.search(text))


def is_medical(text):
    return bool(MEDICAL.search(text))


def wants_person(text):
    return bool(PERSON.search(text))


def has_card_number(text):
    return bool(CARD.search(norm(text)))


def redact(text):
    return CARD.sub("[card number removed]", norm(text))


def check_reply(text):
    """Output check. Returns (ok, text). Card-like numbers are removed; medical advice is blocked."""
    if ADVICE.search(text):
        return False, text
    return True, redact(text)
