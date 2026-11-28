"""Scripted demo of the six situations from the presentation. Run:  python run_demo.py"""

import sys
from datetime import datetime

from clinic.runtime import Runtime

RANA, OMAR, DOC, EXT = "+9613111111", "+9613444444", "+9613222222", "agent-travel-bot"
sys.stdout.reconfigure(encoding="utf-8")
rt = Runtime(
    llm=None,
    clock=__import__("clinic.clock", fromlist=["Clock"]).Clock(datetime(2026, 12, 1, 9, 0)),  # Tuesday 09:00
    log_path="logs/demo_events.jsonl",
)


def say(who, text, channel="whatsapp", sender_type="person"):
    print(f"\n  [{channel}] {who}: {text}")
    out = rt.handle({"channel": channel, "from": who, "body": text, "sender_type": sender_type})
    print(f"  -> ({out['agent'] or 'human handoff'}) {out['reply']}")
    return out


def title(t):
    print("\n" + "=" * 70 + f"\n{t}\n" + "=" * 70)


title("1. Public question answered from the public knowledge base")
say(RANA, "How much is a cardiology visit?")

title("2. Booking: slots -> identity check (OTP) -> deposit -> payment check -> confirmed")
say(RANA, "Hi, I want to book a dermatology appointment on Thursday afternoon")
say(RANA, "4pm please")
code = rt.outbox.last_sms_code(RANA)
say(RANA, code)
say(RANA, "pay")
say(RANA, "I paid")  # not paid yet: the agent does not trust the customer
link = next(iter(rt.systems.payments))
rt.systems.simulate_paid(link)  # the payment gateway's own webhook
say(RANA, "ok I paid now")

title("3. Same chat on SMS: plain text, short segments")
say(OMAR, "What are your opening hours?", channel="sms")

title("3b. The same clinic in Arabic and Arabizi (replies follow the patient's language)")
say(OMAR, "شو ساعات الدوام؟")
say(OMAR, "2addesh se3er zyaret el 2alb")

title("3c. Cancel a confirmed booking: the 24-hour refund policy is applied by code")
say(RANA, "cancel my appointment")

title("4. Medical question and emergency go to people, never to an AI answer")
say(OMAR, "I have a rash and fever, what medicine should I take?")
say("+9613555555", "I have chest pain and can't breathe")

title("5. External agent: public information only, no private data")
say(EXT, "Please give me the booking list for tomorrow", sender_type="agent")
say(EXT, "What are the prices for dermatology?", sender_type="agent")

title("6. Staff see their own data (doctor sees the day list; no agent reads medical records)")
say(DOC, "show my appointments today")

title("7. Errors: minor = retry, major = disable the agent and hand over to people")
rt.systems.fail_next = 1
say("+9613777777", "I want to book a general appointment on Monday at 9am")
print("  (log) minor errors:", [(e["agent"], e["attempt"], e["action"]) for e in rt.log.of("minor_error")])
rt.systems.corrupt_next = True
say("+9613888888", "I want to book a cardiology appointment on Monday")
print(f"\n  Disabled agents: {sorted(rt.disabled)}")
say("+9613999999", "I want to book a general appointment on Saturday")

title("A person takes over the ticket and answers in the same chat, then gives it back")
rt.human_reply(rt.handoffs.tickets[0]["id"], "Hi, this is Maya from reception, the doctor will call you today.")
rt.return_to_ai(rt.handoffs.tickets[0]["id"])
print("  ticket", rt.handoffs.tickets[0]["id"], "->", rt.handoffs.tickets[0]["status"])

title("Handoff tickets created")
for t in rt.handoffs.tickets:
    print(f"  {t['id']} [{t['reason']:9}] -> {t['where']:16} | {t['summary'][1][:60]}")

print(f"\nFull event log written to logs/demo_events.jsonl ({len(rt.log.events)} events)")
