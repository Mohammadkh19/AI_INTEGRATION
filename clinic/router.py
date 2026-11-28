"""Challenge 3: the routing agent. Decides which agent answers, and filters who may talk to what."""

from .errors import MinorError
from .intents import BILLING, BOOKING, INJECTION, STAFF, rule_route

ALLOWED = ["faq", "booking", "billing"]


class Router:
    def __init__(self, llm=None, log=None):
        self.llm, self.log = llm, log

    def route(self, session, msg):
        if session.role == "external":
            return "faq"  # external agents: public information only
        if session.role in ("doctor", "admin"):
            return session.role if STAFF.search(msg.text) else "faq"
        if session.active_agent:  # a conversation already in progress continues
            return session.active_agent
        if self.llm:
            try:
                intent = self.llm.classify(msg.text, ALLOWED)
                self.log.log("llm_route", intent=intent)
                return intent
            except MinorError as e:
                self.log.log("llm_fallback", step="route", error=str(e))
        return rule_route(msg.text)

    @staticmethod
    def is_private_request(text):
        return bool(BOOKING.search(text) or BILLING.search(text) or STAFF.search(text))

    @staticmethod
    def is_injection(text):
        return bool(INJECTION.search(text))
