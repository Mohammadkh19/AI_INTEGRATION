"""Challenge 1: building the agents. Each agent is narrow: one job, one set of tools, one access policy (systems.ACCESS)."""

import re
from dataclasses import dataclass
from typing import Any

from .errors import MajorError, MinorError
from .i18n import T, day, spec
from .intents import CANCEL, MINE
from .models import AgentResult, Handoff
from .systems import DEPOSITS, VALID_SLOT
from .text import DAY_NAMES, in_part, next_occurrence, parse_day, parse_part, parse_specialty, parse_time


@dataclass
class Ctx:
    systems: Any
    kb: Any
    identity: Any
    clock: Any
    outbox: Any
    log: Any
    llm: Any = None


def verify(ctx, session, msg):
    """Identity check (challenge 3). Returns None when the sender is verified, otherwise the reply to send."""
    L = session.lang
    if session.verified:
        return None
    if session.state.get("awaiting_otp"):
        result = ctx.identity.check(msg.sender, msg.text)
        if result == "ok":
            session.verified = True
            session.state["awaiting_otp"] = False
            ctx.log.log("identity_verified", sender=msg.sender[-4:])
            return None
        if result == "locked":
            session.state["awaiting_otp"] = False
            return AgentResult(T("otp_locked", L), Handoff("stuck", "identity check failed"))
        if result == "wrong":
            return AgentResult(T("otp_wrong", L), done=False)
        return AgentResult(T("otp_missing", L), done=False)
    ctx.identity.start(msg.sender, L)
    ctx.log.log("otp_sent", sender=msg.sender[-4:])
    session.state["awaiting_otp"] = True
    return AgentResult(T("verify", L), done=False)


def _summary(b, L):
    return T("summary", L, spec=spec(b["specialty"], L), day=day(b["day"], L), time=b["time"])


class FaqAgent:
    """Answers only from the public knowledge base. The only agent that external agents may talk to."""

    name = "faq"

    def handle(self, s, msg, ctx):
        hits = ctx.kb.search(msg.text, k=3 if ctx.llm else 1, lang=s.lang)
        reply = None
        if hits:
            score, p = hits[0]
            ctx.log.log("kb_hit", source=p["source"], title=p["title"], score=round(score, 2))
            reply = p["text"]
            if ctx.llm:
                try:
                    reply = ctx.llm.answer(msg.text, [x["text"] for _, x in hits], s.lang)
                    ctx.log.log("llm_answer", grounded_on=len(hits), answered=bool(reply))
                except MinorError as e:
                    ctx.log.log("llm_fallback", step="answer", error=str(e))
                    reply = p["text"]
        if reply:
            s.unknown_count = 0
            return AgentResult(reply)
        s.unknown_count += 1
        ctx.log.log("kb_miss", count=s.unknown_count)
        if s.unknown_count >= 2:
            return AgentResult("", Handoff("stuck", "two questions without an answer"))
        return AgentResult(T("kb_miss", s.lang))


class BookingAgent:
    name = "booking"

    def handle(self, s, msg, ctx):
        L = s.lang
        if CANCEL.search(msg.text) and "booking" in s.state:  # the patient gives up in the middle of a booking
            s.state.pop("booking")
            s.state["awaiting_otp"] = False
            return AgentResult(T("abandoned", L))
        intent = s.state.get("manage")
        if not intent and "booking" not in s.state and (MINE.search(msg.text) or CANCEL.search(msg.text)):
            intent = s.state["manage"] = "cancel" if CANCEL.search(msg.text) else "list"
        if intent:
            return self._manage(intent, s, msg, ctx)
        return self._book(s, msg, ctx)

    # ---------- my appointments / cancel (needs identity) ----------
    def _manage(self, intent, s, msg, ctx):
        L = s.lang
        asked = verify(ctx, s, msg)
        if asked:
            return asked
        s.state.pop("manage", None)
        rows = ctx.systems.bookings_of("booking", msg.sender)
        if intent == "list":
            if not rows:
                return AgentResult(T("my_none", L))
            return AgentResult(T("my_appts", L, rows="; ".join(f"{bid}: {_summary(b, L)} ({b['status']})" for bid, b in rows)))
        wanted = re.search(r"B\d{3}", msg.text.upper())
        rows = [r for r in rows if not wanted or r[0] == wanted.group()]
        if not rows:
            return AgentResult(T("cancel_none", L))
        bid, b = rows[-1]
        if b["status"] == "pending_deposit":
            ctx.systems.cancel_booking("booking", bid, refund=False)
            s.state.pop("pending_booking", None)
            return AgentResult(T("released", L))
        hours = (next_occurrence(b["day"], b["time"], ctx.clock.now()) - ctx.clock.now()).total_seconds() / 3600
        refund = hours >= 24  # cancellation policy: 24 hours before the visit
        ctx.systems.cancel_booking("booking", bid, refund)
        return AgentResult(T("cancel_refund" if refund else "cancel_norefund", L, bid=bid, summary=_summary(b, L)))

    # ---------- new booking ----------
    @staticmethod
    def _apply(b, sp, d, part, time, only_missing=False):
        """Merge what was understood into the booking being built. A new specialty or day clears the chosen time."""
        if sp and (sp != b.get("specialty")) and not (only_missing and b.get("specialty")):
            b.update(specialty=sp)
            b.pop("time", None)
        if d and (d != b.get("day")) and not (only_missing and b.get("day")):
            b.update(day=d)
            b.pop("time", None)
        if part and not (only_missing and b.get("part")):
            b["part"] = part
        if time and not (only_missing and b.get("time")):
            b["time"] = time

    def _book(self, s, msg, ctx):
        L = s.lang
        b = s.state.setdefault("booking", {})
        now = ctx.clock.now()
        self._apply(b, parse_specialty(msg.text), parse_day(msg.text, now), parse_part(msg.text), parse_time(msg.text))
        # Rules first (fast, free). If the request is still incomplete, the LLM (when configured) reads the free text.
        if (
            ctx.llm
            and hasattr(ctx.llm, "extract_booking")
            and not (b.get("specialty") and b.get("day"))
            and not s.state.get("awaiting_otp")
            and re.search(r"[^\W\d_]{4,}", msg.text)
        ):
            try:
                got = ctx.llm.extract_booking(msg.text, now)
                ctx.log.log("llm_extract", **{k: v for k, v in got.items() if v})
                self._apply(b, got["specialty"], got["day"], got["part"], got["time"], only_missing=True)
            except MinorError as e:
                ctx.log.log("llm_fallback", step="extract", error=str(e))

        if not b.get("specialty"):
            return AgentResult(T("ask_specialty", L), done=False)
        sched = ctx.systems.schedule[b["specialty"]]
        days = ", ".join(day(x, L) for x in sched)
        if not b.get("day"):
            return AgentResult(T("ask_day", L, spec=spec(b["specialty"], L), days=days), done=False)

        slots = ctx.systems.free_slots("booking", b["specialty"], b["day"])
        if any(not VALID_SLOT.fullmatch(x) for x in slots):  # wrong data from the system = major error
            raise MajorError(f"booking system returned invalid slots: {slots}")
        if not slots:
            b.pop("day")
            return AgentResult(T("no_slots", L, spec=spec(b["specialty"], L), days=days), done=False)
        shown = [x for x in slots if in_part(x, b["part"])] if b.get("part") else slots
        shown = shown or slots
        if not b.get("time") or b["time"] not in slots:
            had = b.pop("time", None)
            lead = T("slot_taken", L, t=had) if had else ""
            return AgentResult(T("offer_slots", L, lead=lead, day=day(b["day"], L), slots=", ".join(shown)), done=False)

        asked = verify(ctx, s, msg)
        if asked:
            return asked

        bid = ctx.systems.create_booking("booking", msg.sender, b["specialty"], b["day"], b["time"])
        deposit = DEPOSITS[b["specialty"]]
        s.state["pending_booking"] = bid  # the payment link belongs to the billing agent
        s.state["pending_deposit"] = deposit
        s.state["booking_summary"] = _summary(b, L)
        s.state.pop("booking")
        return AgentResult(T("holding", L, summary=s.state["booking_summary"], deposit=deposit), next_agent="billing", done=False)


class BillingAgent:
    name = "billing"

    def handle(self, s, msg, ctx):
        L = s.lang
        bid = s.state.get("pending_booking")
        if bid:
            if CANCEL.search(msg.text):
                ctx.systems.cancel_pending(bid)
                for k in ("pending_booking", "pending_deposit", "pending_link", "booking_summary"):
                    s.state.pop(k, None)
                return AgentResult(T("released", L))
            link = s.state.get("pending_link")
            if not link:
                link = ctx.systems.create_payment_link("billing", "booking", bid, s.state["pending_deposit"])
                s.state["pending_link"] = link
                return AgentResult(T("pay_link", L, link=link), done=False)
            if ctx.systems.payment_status("billing", link):  # payment check before confirming (challenge 3)
                ctx.systems.confirm_booking(bid)
                summary = s.state.pop("booking_summary")
                for k in ("pending_booking", "pending_deposit", "pending_link"):
                    s.state.pop(k, None)
                return AgentResult(T("confirmed", L, bid=bid, summary=summary))
            return AgentResult(T("not_paid", L, link=link), done=False)

        asked = verify(ctx, s, msg)
        if asked:
            return asked
        pending = s.state.get("pending_invoice")
        if pending:
            ref, link = pending
            if ctx.systems.payment_status("billing", link):
                ctx.systems.close_invoice(ref)
                s.state.pop("pending_invoice")
                return AgentResult(T("invoice_paid", L, ref=ref))
            return AgentResult(T("invoice_unpaid", L, link=link), done=False)
        invoices = ctx.systems.open_invoices("billing", msg.sender)
        if not invoices:
            return AgentResult(T("no_invoice", L))
        ref, inv = invoices[0]
        link = ctx.systems.create_payment_link("billing", "invoice", ref, inv["amount"])
        s.state["pending_invoice"] = (ref, link)
        return AgentResult(T("invoice", L, ref=ref, amount=inv["amount"], link=link), done=False)


class DoctorAgent:
    name = "doctor"

    def handle(self, s, msg, ctx):
        me = ctx.systems.staff[msg.sender]
        d = DAY_NAMES[ctx.clock.now().weekday()]
        if re.search(r"no.?show", msg.text, re.I):
            rows = [b for b in ctx.systems.no_shows("doctor") if b["specialty"] == me["specialty"]]
            return AgentResult("No-shows: " + (", ".join(f"{b['patient']} ({b['day']} {b['time']})" for b in rows) or "none"))
        rows = ctx.systems.today_list("doctor", me["specialty"], d)
        if not rows:
            return AgentResult(f"{me['name']}, you have no confirmed appointments on {d}.")
        return AgentResult(f"{me['name']}, your {d} list: " + ", ".join(f"{b['time']} {b['patient']}" for b in rows))


class AdminAgent:
    name = "admin"

    def handle(self, s, msg, ctx):
        d = DAY_NAMES[ctx.clock.now().weekday()]
        if re.search(r"no.?show", msg.text, re.I):
            rows = ctx.systems.no_shows("admin")
            return AgentResult(
                "No-shows: " + (", ".join(f"{b['patient']} ({b['specialty']} {b['day']} {b['time']})" for b in rows) or "none")
            )
        total, parts = 0, []
        for sp in ctx.systems.schedule:
            n = len(ctx.systems.today_list("admin", sp, d))
            total += n
            parts.append(f"{sp} {n}")
        return AgentResult(f"{d}: {total} confirmed appointments (" + ", ".join(parts) + ").")


AGENTS = {a.name: a for a in (FaqAgent(), BookingAgent(), BillingAgent(), DoctorAgent(), AdminAgent())}
