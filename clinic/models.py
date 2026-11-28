from dataclasses import dataclass, field


@dataclass
class Message:
    channel: str  # whatsapp | sms | voice
    sender: str  # phone number (or agent id for external agents)
    text: str
    sender_type: str = "person"  # person | agent


@dataclass
class Handoff:
    reason: str  # emergency | medical | requested | stuck | error
    detail: str = ""


@dataclass
class AgentResult:
    reply: str
    handoff: Handoff | None = None
    next_agent: str | None = None  # agent-to-agent transfer inside the clinic
    done: bool = True  # False: the same agent gets the next message


@dataclass
class Session:
    sender: str
    role: str = "patient"  # patient | doctor | admin | external
    history: list = field(default_factory=list)  # (who, text)
    verified: bool = False
    active_agent: str | None = None
    state: dict = field(default_factory=dict)
    unknown_count: int = 0
    lang: str = "en"
