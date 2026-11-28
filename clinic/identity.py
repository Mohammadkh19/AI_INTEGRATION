"""Identity check: private data is only used after the patient types a code sent to their own phone."""

import re
import secrets

from .i18n import T


class Identity:
    MAX_TRIES = 3

    def __init__(self, outbox):
        self.outbox = outbox
        self.pending = {}

    def start(self, sender, lang="en"):
        code = str(secrets.randbelow(9000) + 1000)
        self.pending[sender] = {"code": code, "tries": 0}
        self.outbox.send("sms", sender, T("sms_code", lang, code=code))

    def check(self, sender, text):
        """Returns 'ok', 'wrong', 'locked' or 'nocode' (the message had no 4-digit code)."""
        rec = self.pending.get(sender)
        found = re.search(r"(?<!\d)\d{4}(?!\d)", text)
        if not rec or not found:
            return "nocode"
        if secrets.compare_digest(found.group(), rec["code"]):
            del self.pending[sender]
            return "ok"
        rec["tries"] += 1
        if rec["tries"] >= self.MAX_TRIES:
            del self.pending[sender]
            return "locked"
        return "wrong"
