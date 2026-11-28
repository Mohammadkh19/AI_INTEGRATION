"""Routing evaluation: how well does the router pick the right agent for realistic messages?
Compares the rule-based router with the LLM router (when an LLM is configured, see README).

Run:  python eval_routing.py              rules only, or rules + LLM if ANTHROPIC_API_KEY / OPENAI_API_KEY /
                                           CLINIC_LLM_BASE_URL is set
      python eval_routing.py --markdown   print a markdown report (used for docs/ROUTING_EVAL.md)

Emergency and medical messages are not in this set: they are caught by code guardrails before routing."""

import sys

from clinic.errors import MinorError
from clinic.intents import rule_route
from clinic.llm import INTENTS, from_env

# (message, expected agent, language)
CASES = [
    ("How much is a cardiology visit?", "faq", "en"),
    ("What time do you open on Saturday?", "faq", "en"),
    ("Which doctor sees children?", "faq", "en"),
    ("Do I need to fast before a blood test?", "faq", "en"),
    ("Where are your branches?", "faq", "en"),
    ("What is your cancellation policy?", "faq", "en"),
    ("Do you accept credit cards?", "faq", "en"),
    ("I want to book an appointment with a dermatologist", "booking", "en"),
    ("Can I see a cardiologist on Monday?", "booking", "en"),
    ("I need to cancel my appointment", "booking", "en"),
    ("Show my appointments", "booking", "en"),
    ("Is there a free slot tomorrow morning?", "booking", "en"),
    ("My skin has been acting up, can someone see me next week?", "booking", "en"),
    ("Please move my visit to Friday", "booking", "en"),
    ("Do you have anything open on Thursday afternoon?", "booking", "en"),
    ("I want to pay my invoice", "billing", "en"),
    ("How much do I owe?", "billing", "en"),
    ("Send me the payment link", "billing", "en"),
    ("I paid the deposit already", "billing", "en"),
    ("Can I get a receipt for my last visit?", "billing", "en"),
    ("شو ساعات الدوام؟", "faq", "ar"),
    ("قديش سعر زيارة القلب؟", "faq", "ar"),
    ("مين دكتور الجلدية؟", "faq", "ar"),
    ("وين فروعكم؟", "faq", "ar"),
    ("هل بتقبلوا الدفع بالكرت؟", "faq", "ar"),
    ("بدي احجز موعد عند دكتور جلدية", "booking", "ar"),
    ("بدي ألغي موعدي", "booking", "ar"),
    ("في مكان فاضي بكرا الصبح؟", "booking", "ar"),
    ("بدي شوف دكتور قلب نهار الاثنين", "booking", "ar"),
    ("بدي دفع الفاتورة", "billing", "ar"),
    ("بعتلي رابط الدفع", "billing", "ar"),
    ("كم عليّ من حساب؟", "billing", "ar"),
    ("2addesh se3er zyaret el 2alb", "faq", "arabizi"),
    ("shu sa3at el dawem", "faq", "arabizi"),
    ("wein el fro3", "faq", "arabizi"),
    ("bade e7jez maw3ed jildiyye", "booking", "arabizi"),
    ("bade shoof doktor 2alb nhar el tlata", "booking", "arabizi"),
    ("bade elghi maw3edi", "booking", "arabizi"),
    ("bade edfa3 el fatoura", "billing", "arabizi"),
    ("ba3atli el link la edfa3", "billing", "arabizi"),
]


def run_router(name, fn):
    rows = []
    for text, want, lang in CASES:
        try:
            got = fn(text)
        except MinorError:
            got = "error"
        rows.append((text, want, got, lang))
    return rows


def accuracy(rows, lang=None):
    sel = [r for r in rows if lang is None or r[3] == lang]
    return sum(r[1] == r[2] for r in sel), len(sel)


def main():
    markdown = "--markdown" in sys.argv
    routers = {"rules": rule_route}
    llm = from_env()
    if llm:
        routers[f"LLM ({llm.name}, {llm.model})"] = lambda t: llm.classify(t, INTENTS)
    results = {n: run_router(n, f) for n, f in routers.items()}
    langs = [None, "en", "ar", "arabizi"]
    if markdown:
        print("| Router | All | English | Arabic | Arabizi |\n|---|---|---|---|---|")
        for n, rows in results.items():
            cells = [f"{a}/{b} ({100 * a // b}%)" for a, b in (accuracy(rows, lg) for lg in langs)]
            print(f"| {n} | " + " | ".join(cells) + " |")
        print("\nMessages the rule-based router gets wrong:\n")
        for text, want, got, lang in results["rules"]:
            if want != got:
                print(f"- `{text}` ({lang}): expected {want}, rules said {got}")
        return
    sys.stdout.reconfigure(encoding="utf-8")
    for n, rows in results.items():
        print(f"\n== {n} ==")
        for text, want, got, lang in rows:
            print(
                ("  ok   " if want == got else "  MISS ")
                + f"[{lang:7}] {text}"
                + ("" if want == got else f"   -> {got} (expected {want})")
            )
        print("  accuracy: " + ", ".join(f"{lg or 'all'} {a}/{b}" for lg in langs for a, b in [accuracy(rows, lg)]))
    if len(results) == 1:
        print("\nNo LLM configured. Set ANTHROPIC_API_KEY, OPENAI_API_KEY or CLINIC_LLM_BASE_URL to compare it with the rules.")


if __name__ == "__main__":
    main()
