"""Challenge 3: runtime. One entry point for every message: guardrails, routing, retries, handoff, logging, metrics."""

import time

from . import cpaas, guardrails
from .agents import AGENTS, Ctx
from .clock import Clock
from .errors import MajorError, MinorError, PermissionDenied
from .handoff import HandoffQueue
from .i18n import T, detect
from .identity import Identity
from .knowledge import KnowledgeBase
from .llm import from_env
from .logger import EventLog, mask_phone
from .models import Handoff, Session
from .router import Router
from .systems import ClinicSystems

MAX_RETRIES = 2  # minor errors: try again
DISABLE_AFTER_FAILURES = 3  # an agent that keeps failing is switched off


class Runtime:
    def __init__(self, kb_folder="data/public_kb", log_path=None, clock=None, llm="env"):
        self.clock = clock or Clock()
        self.log = EventLog(log_path)
        self.llm = from_env() if llm == "env" else llm
        self.outbox = cpaas.Outbox()
        self.systems = ClinicSystems(self.clock, self.log)
        self.identity = Identity(self.outbox)
        self.handoffs = HandoffQueue(self.clock)
        self.router = Router(self.llm, self.log)
        self.ctx = Ctx(self.systems, KnowledgeBase(kb_folder), self.identity, self.clock, self.outbox, self.log, self.llm)
        self.sessions = {}
        self.transcripts = {}  # sender -> list of chat entries, shown by the web UI
        self.disabled = set()
        self.failures = {}
        self.stats = {"messages": 0, "by_agent": {}, "handoffs": {}, "latency": []}

    # ------------------------------------------------------------------ public API
    def handle(self, payload):
        """Process one incoming CPaaS message. Returns reply, segments, agent, handoff ticket, trace and timing."""
        t0, n0 = time.perf_counter(), len(self.log.events)
        out = self._handle(payload)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        trace = self._trace(self.log.events[n0:])
        entry = out.pop("entry")
        entry.update(trace=trace, ms=ms)
        out.update(trace=trace, ms=ms)
        self.stats["messages"] += 1
        key = out["agent"] or "human"
        self.stats["by_agent"][key] = self.stats["by_agent"].get(key, 0) + 1
        self.stats["latency"].append(ms)
        if out["handoff"]:
            r = out["handoff"]["reason"]
            self.stats["handoffs"][r] = self.stats["handoffs"].get(r, 0) + 1
        return out

    def human_reply(self, ticket_id, text, staff="Reception"):
        """A staff member answers the patient inside the same chat (challenge 4)."""
        t = self.handoffs.get(ticket_id)
        s = self.sessions[t["sender"]]
        self.outbox.send(t["channel"], t["sender"], text, cpaas.format_reply(t["channel"], text))
        t["history"].append(("human", text))
        s.history.append(("human", text))
        t["status"] = "in_progress"
        self.transcripts.setdefault(t["sender"], []).append(
            {"who": "human", "text": text, "staff": staff, "channel": t["channel"], "t": time.time()}
        )
        self.log.log("human_reply", ticket=ticket_id, staff=staff)

    def return_to_ai(self, ticket_id):
        """The person resolves the ticket and gives the chat back to the assistant."""
        t = self.handoffs.get(ticket_id)
        s = self.sessions[t["sender"]]
        s.state["handed_off"] = False
        t["status"] = "resolved"
        text = T("back_to_ai", s.lang)
        self.outbox.send(t["channel"], t["sender"], text, cpaas.format_reply(t["channel"], text))
        self.transcripts.setdefault(t["sender"], []).append(
            {
                "who": "assistant",
                "text": text,
                "agent": None,
                "handoff": False,
                "trace": [],
                "ms": 0,
                "channel": t["channel"],
                "t": time.time(),
            }
        )
        self.log.log("ticket_resolved", ticket=ticket_id)

    def metrics(self):
        st, lat = self.stats, self.stats["latency"]
        n = st["messages"] or 1
        return {
            "messages": st["messages"],
            "by_agent": st["by_agent"],
            "handoffs": st["handoffs"],
            "handoff_rate": round(100 * sum(st["handoffs"].values()) / n, 1),
            "avg_ms": round(sum(lat) / len(lat), 1) if lat else 0,
            "recent_ms": lat[-20:],
            "minor_errors": len(self.log.of("minor_error")),
            "major_errors": len(self.log.of("major_error")),
            "llm": getattr(self.llm, "name", "off"),
            "disabled": sorted(self.disabled),
        }

    # ------------------------------------------------------------------ one message
    def _handle(self, payload):
        msg = cpaas.normalize(payload)
        s = self.sessions.setdefault(msg.sender, Session(sender=msg.sender))
        s.role = self.systems.role_of(msg.sender, msg.sender_type)
        s.lang = detect(msg.text, s.lang)
        if s.role in ("doctor", "admin"):
            s.verified = True  # staff numbers are registered in the clinic system
        safe_text = guardrails.redact(msg.text)
        self.log.log("message_in", sender=mask_phone(msg.sender), channel=msg.channel, role=s.role, lang=s.lang, text=safe_text)
        self.transcripts.setdefault(msg.sender, []).append(
            {"who": "patient", "text": safe_text, "channel": msg.channel, "t": time.time()}
        )
        s.history.append(("patient", safe_text))

        if s.state.get("handed_off"):  # a person owns this conversation now
            ticket = self.handoffs.open_for(msg.sender)
            if ticket:
                ticket["history"].append(("patient", safe_text))
            return self._send(msg, s, T("handed_off", s.lang), None, None)

        # ---- guardrails on the way in ----
        if s.role == "external":
            if self.router.is_injection(msg.text) or self.router.is_private_request(msg.text):
                self.log.log(
                    "external_blocked",
                    agent_id=msg.sender,
                    reason="prompt_injection" if self.router.is_injection(msg.text) else "private_request",
                )
                return self._send(msg, s, T("external_blocked", s.lang), None, "faq")
        else:
            if guardrails.is_emergency(msg.text):
                return self._handoff(msg, s, Handoff("emergency"))
            if guardrails.wants_person(msg.text):
                return self._handoff(msg, s, Handoff("requested"))
            if guardrails.is_medical(msg.text) and s.role == "patient":
                return self._handoff(msg, s, Handoff("medical"))
            if guardrails.has_card_number(msg.text):
                return self._send(msg, s, T("card_warning", s.lang), None, None)

        # ---- routing ----
        name = self.router.route(s, msg)
        self.log.log("routed", agent=name)
        if name in self.disabled:
            return self._handoff(msg, s, Handoff("error", f"{name} agent is disabled"))

        # ---- run the agent ----
        try:
            result = self._run(name, s, msg)
        except MajorError as e:
            self.disabled.add(name)
            self.log.log("major_error", agent=name, error=str(e), action="agent_disabled")
            s.state.pop("booking", None)
            return self._handoff(msg, s, Handoff("error", str(e)), agent=name)
        except PermissionDenied as e:
            self.log.log("permission_denied", agent=name, error=str(e))
            return self._handoff(msg, s, Handoff("error", "access denied"), agent=name)
        except MinorError as e:
            self.failures[name] = self.failures.get(name, 0) + 1
            self.log.log("minor_error_gave_up", agent=name, failures=self.failures[name])
            if self.failures[name] >= DISABLE_AFTER_FAILURES:
                self.disabled.add(name)
                self.log.log("agent_disabled", agent=name, reason="repeated failures")
            return self._handoff(msg, s, Handoff("error", str(e)), agent=name)

        self.failures[name] = 0
        if result.handoff:
            return self._handoff(msg, s, result.handoff, agent=name)
        s.active_agent = result.next_agent or (None if result.done else name)
        return self._send(msg, s, result.reply, None, name)

    def _run(self, name, s, msg):
        last = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                return AGENTS[name].handle(s, msg, self.ctx)
            except MinorError as e:
                self.log.log("minor_error", agent=name, attempt=attempt + 1, error=str(e), action="retry")
                last = e
        raise last

    def _handoff(self, msg, s, h, agent=None):
        t = self.handoffs.create(s, msg.channel, h.reason, h.detail)
        s.state["handed_off"] = True
        s.active_agent = None
        self.log.log("handoff", ticket=t["id"], reason=h.reason, where=t["where"], agent=agent)
        return self._send(msg, s, t["reply"], t, agent)

    def _send(self, msg, s, reply, handoff, agent):
        ok, reply = guardrails.check_reply(reply)
        if not ok:
            self.log.log("output_blocked", agent=agent)
            return self._handoff(msg, s, Handoff("medical", "agent reply blocked"), agent=agent)
        segments = cpaas.format_reply(msg.channel, reply)
        s.history.append(("assistant", reply))
        self.outbox.send(msg.channel, msg.sender, reply, segments)
        self.log.log("message_out", channel=msg.channel, agent=agent, handoff=bool(handoff))
        entry = {
            "who": "assistant",
            "text": " ".join(segments),
            "agent": agent,
            "handoff": bool(handoff),
            "channel": msg.channel,
            "t": time.time(),
        }
        self.transcripts[msg.sender].append(entry)
        return {"reply": reply, "segments": segments, "agent": agent, "handoff": handoff, "entry": entry}

    # ------------------------------------------------------------------ explainability
    @staticmethod
    def _trace(events):
        out = []
        for e in events:
            k = e["event"]
            if k == "routed":
                out.append(f"Router → {e['agent']} agent")
            elif k == "llm_route":
                out.append(f"LLM understood the intent: {e['intent']}")
            elif k == "llm_answer":
                out.append(f"LLM wrote the answer from {e['grounded_on']} public passage(s)")
            elif k == "llm_extract":
                got = ", ".join(f"{a}={b}" for a, b in e.items() if a not in ("t", "event"))
                out.append(f"LLM read the booking request: {got or 'nothing'}")
            elif k == "llm_fallback":
                out.append(f"LLM failed at {e['step']} → rule-based fallback")
            elif k == "kb_hit":
                out.append(f"Public knowledge base: “{e['title']}” ({e['source']}, score {e['score']})")
            elif k == "kb_miss":
                out.append(f"Knowledge base: no good passage (miss #{e['count']})")
            elif k == "tool_call":
                args = ", ".join(f"{a}={b}" for a, b in e.items() if a not in ("t", "event", "agent", "tool"))
                out.append(f"Tool {e['agent']}.{e['tool']}({args})")
            elif k == "otp_sent":
                out.append("SMS code sent to the patient's phone")
            elif k == "identity_verified":
                out.append("Identity verified with SMS code")
            elif k == "minor_error":
                out.append(f"Minor error in {e['agent']} ({e['error']}) → retry {e['attempt']}")
            elif k == "major_error":
                out.append(f"MAJOR error in {e['agent']} ({e['error']}) → agent disabled")
            elif k == "permission_denied":
                out.append(f"Access denied for {e['agent']}: {e['error']}")
            elif k == "external_blocked":
                out.append(f"External agent blocked ({e['reason']})")
            elif k == "output_blocked":
                out.append("Reply blocked by the output check")
            elif k == "handoff":
                out.append(f"Handoff {e['ticket']}: {e['reason']} → {e['where']}")
        return out
