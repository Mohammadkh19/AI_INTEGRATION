"""Challenge 4: human handoff. Creates a ticket with the conversation and picks where it goes."""

from .i18n import T

EMERGENCY_NUMBER = "140"  # Lebanese Red Cross ambulance; change for another country
OPEN_HOUR, CLOSE_HOUR = 8, 20


class HandoffQueue:
    def __init__(self, clock):
        self.clock = clock
        self.tickets = []

    def is_open(self):
        return OPEN_HOUR <= self.clock.now().hour < CLOSE_HOUR

    def create(self, session, channel, reason, detail=""):
        if reason == "emergency":
            where = "emergency_alert"  # always immediate, day or night
        else:
            where = "reception_inbox" if self.is_open() else "morning_queue"
        said = [t for who, t in session.history if who == "patient"][-2:]
        ticket = {
            "id": f"T{len(self.tickets) + 1:03d}",
            "reason": reason,
            "where": where,
            "status": "open",
            "channel": channel,
            "sender": session.sender,
            "lang": session.lang,
            "summary": [f"Reason: {reason}" + (f" ({detail})" if detail else ""), "Patient said: " + " / ".join(said)[:200]],
            "collected": {
                "verified": session.verified,
                "specialty": session.state.get("specialty"),
                "pending_booking": session.state.get("pending_booking"),
            },
            "history": list(session.history),  # the staff member receives the whole conversation
        }
        ticket["reply"] = self._reply(reason, where, session.lang)
        self.tickets.append(ticket)
        return ticket

    def open_for(self, sender):
        for t in reversed(self.tickets):
            if t["sender"] == sender and t["status"] != "resolved":
                return t
        return None

    def get(self, ticket_id):
        return next((t for t in self.tickets if t["id"] == ticket_id), None)

    @staticmethod
    def _reply(reason, where, lang):
        if reason == "emergency":
            return T("h_emergency", lang, num=EMERGENCY_NUMBER)
        lead = T({"medical": "h_medical", "requested": "h_requested", "error": "h_error"}.get(reason, "h_stuck"), lang)
        return lead + T("tail_open" if where == "reception_inbox" else "tail_closed", lang)
