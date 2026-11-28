"""Parsers for days, times and specialties in patient messages (English, Arabic, Arabizi)."""

import calendar
import re
from datetime import timedelta

DAY_NAMES = list(calendar.day_name)  # Monday ... Sunday
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

DAY_PATTERNS = {
    "Monday": r"monday|\bmon\b|الاثنين|الإثنين|الاتنين|\bitnein\b|\btnein\b",
    "Tuesday": r"tuesday|\btue\b|الثلاثاء|التلات|\btlata\b|\btalata\b",
    "Wednesday": r"wednesday|\bwed\b|الأربعاء|الاربعاء|الاربعا|\barba3a\b|\barbi3a\b",
    "Thursday": r"thursday|\bthu(r|rs)?\b|الخميس|\bkhamis\b|\bkhamees\b",
    "Friday": r"friday|\bfri\b|الجمعة|الجمعه|\bjem3a\b|\bjum3a\b|\bjoum3a\b",
    "Saturday": r"saturday|\bsat\b|السبت|\bsabet\b|\bsabt\b",
    "Sunday": r"sunday|\bsun\b|الأحد|الاحد|\ba7ad\b|\bahad\b",
}
TOMORROW = re.compile(r"tomorrow|بكرا|بكره|بكرة|غدا|غداً|\bbukra\b|\bbokra\b", re.I)
TODAY = re.compile(r"\btoday\b|اليوم|\bhal ?yom\b", re.I)
SPECIALTY_PATTERNS = {
    "dermatology": r"dermatolog\w*|\bderm\b|\bskin\b|جلد\w*|\bj[ie]ld\w*",
    "cardiology": r"cardio\w*|\bheart\b|قلب|\b2alb\b",
    "pediatrics": r"p(a)?ediatric\w*|\bchild(ren)?\b|\bkids?\b|أطفال|اطفال|طفل|\batfal\b|\btifl\b",
    "general": r"\bgeneral\b|\bgp\b|family doctor|طب عام|طبيب عام|دكتور عام|\b(tabib|doktor|doctor|dktor) 3am\b",
}
PART_PATTERNS = {
    "afternoon": r"afternoon|بعد الظهر|العصر|الظهر|\b3asr\b|\bdohr\b|\bzohr\b|\bba3d el ?(dohr|zohr)\b",
    "morning": r"morning|الصبح|صباح|\bsob(e)?h\b|\bsabah\b",
    "evening": r"evening|مساء|المسا|\bmasa\b|\bmasaa\b",
}
PARTS = {"morning": (6, 12), "afternoon": (12, 18), "evening": (17, 22)}


def norm(text):
    return text.translate(AR_DIGITS)


def parse_specialty(text):
    for spec, pat in SPECIALTY_PATTERNS.items():
        if re.search(pat, text, re.I):
            return spec
    return None


def parse_day(text, now):
    if TOMORROW.search(text):
        return DAY_NAMES[(now + timedelta(days=1)).weekday()]
    if TODAY.search(text):
        return DAY_NAMES[now.weekday()]
    for name, pat in DAY_PATTERNS.items():
        if re.search(pat, text, re.I):
            return name
    return None


def parse_part(text):
    for part, pat in PART_PATTERNS.items():
        if re.search(pat, text, re.I):
            return part
    return None


def in_part(slot, part):
    lo, hi = PARTS[part]
    return lo <= int(slot.split(":")[0]) < hi


def parse_time(text):
    """'4:30' -> '16:30', '3pm' -> '15:00', 'الساعة 4' -> '16:00'. Needs ':', am/pm or a word like 'at'/'الساعة',
    so that codes like 4821 are ignored."""
    t = norm(text).lower()
    m = re.search(r"(?<!\d)(\d{1,2})[:.](\d{2})(?!\d)\s*(am|pm)?", t)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        m = re.search(r"(?<!\d)(\d{1,2})\s*(am|pm)\b", t)
        if m:
            h, mi, ap = int(m.group(1)), 0, m.group(2)
        else:
            m = re.search(r"(?:الساعة|ساعة|\bsa3a|\bsa3et|\bat)\s*(\d{1,2})(?![\d:.])", t)
            if not m:
                return None
            h, mi, ap = int(m.group(1)), 0, None
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if ap is None and h < 8:  # the clinic opens at 08:00, so "4:30" means 16:30
        h += 12
    if h > 23 or mi > 59:
        return None
    return f"{h:02d}:{mi:02d}"


def next_occurrence(day, time, now):
    """The next date and time of a weekly slot such as 'Thursday', '16:00'."""
    delta = (DAY_NAMES.index(day) - now.weekday()) % 7
    h, m = map(int, time.split(":"))
    dt = (now + timedelta(days=delta)).replace(hour=h, minute=m, second=0, microsecond=0)
    return dt if dt > now else dt + timedelta(days=7)
