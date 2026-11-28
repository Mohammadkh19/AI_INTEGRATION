"""CPaaS layer: turns each channel's payload into one common Message, and formats replies per channel."""

import re
import textwrap

from .models import Message

URL = re.compile(r"https?://\S+")


def normalize(payload):
    """WhatsApp, SMS and voice arrive in different shapes. After this step every channel looks the same.
    Voice is already speech-to-text: the CPaaS gives us a transcript."""
    channel = (payload.get("channel") or "whatsapp").lower()
    text = payload.get("body") or payload.get("Body") or payload.get("text") or payload.get("transcript") or ""
    sender = payload.get("from") or payload.get("From") or ""
    return Message(channel=channel, sender=sender, text=text.strip(), sender_type=payload.get("sender_type", "person"))


def format_reply(channel, text):
    """Each channel has its own limits. Returns a list of message segments."""
    if channel == "sms":
        plain = re.sub(r"[*_`]", "", text)
        return textwrap.wrap(plain, 160) or [""]  # plain text, 160-char segments
    if channel == "voice":
        return [URL.sub("(I sent the link by SMS)", text)]  # spoken: no URLs
    return [text]  # whatsapp: rich text is fine


class Outbox:
    """Stands in for the CPaaS 'send' API. Everything the clinic sends is recorded here."""

    def __init__(self):
        self.sent = []

    def send(self, channel, to, text, segments=None):
        self.sent.append({"channel": channel, "to": to, "text": text, "segments": segments or [text]})

    def last_sms_code(self, to):
        for m in reversed(self.sent):
            if m["channel"] == "sms" and m["to"] == to:
                found = re.search(r"(?<!\d)\d{4}(?!\d)", m["text"])
                if found:
                    return found.group()
        return None
