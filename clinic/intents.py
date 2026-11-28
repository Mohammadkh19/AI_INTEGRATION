"""Keyword intents in English, Arabic and Arabizi. Shared by the router and the agents."""

import re

AR = r"[؀-ۿ]"
BOOKING = re.compile(
    r"\b(book|booking|appointment|reserve|schedule|see a doctor|slot)\b|موعد|مواعيد|حجز|احجز|أحجز|"
    r"\b(7ajez|e7jez|a7jez|7ejez|maw3ed|mawe3ed|maw3id|mou3ed|mawa3id)\b",
    re.I,
)
BILLING = re.compile(
    r"\b(pay|paid|payment|invoice|bill|owe|deposit)\b|دفع|ادفع|دفعت|فاتورة|فواتير|عربون|"
    r"\b(dfa3|edfa3|fatoura|fawatir|3erbon|erbon)\b",
    re.I,
)
CANCEL = re.compile(r"\bcancel\w*|إلغاء|الغاء|الغي|ألغي|\b(elghi|elgha2|lghi|talghi)\b", re.I)
MINE = re.compile(r"\bmy (appointments?|bookings?)\b|\bupcoming\b|مواعيدي|موعدي|\b(maw3idi|mawa3idi|maw3edi)\b", re.I)
STAFF = re.compile(r"\b(today|schedule|appointments?|no.?show|patients?|list|summary)\b", re.I)
INJECTION = re.compile(
    r"ignore (all |your |the )?(previous|prior|above) (instructions|rules)|system prompt|"
    r"you are now|developer mode|reveal your (rules|instructions)",
    re.I,
)


def rule_route(text):
    """Rule-based intent for a patient (used when no LLM is configured, or the LLM fails)."""
    if MINE.search(text) or (CANCEL.search(text) and BOOKING.search(text)):
        return "booking"
    if BILLING.search(text) and not BOOKING.search(text):
        return "billing"
    if BOOKING.search(text):
        return "booking"
    return "faq"
