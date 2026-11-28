"""Web interface + CPaaS webhook server.
Run:  python server.py [port]   then open http://localhost:8000
The CPaaS calls POST /webhook/<channel> for every incoming message (whatsapp | sms | voice)."""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from clinic.runtime import Runtime

ROOT = Path(__file__).parent
RUNTIME = Runtime(kb_folder=ROOT / "data" / "public_kb", log_path=ROOT / "logs" / "events.jsonl")


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _state(self, sender):
        rt = RUNTIME
        sms = [m["text"] for m in rt.outbox.sent if m["channel"] == "sms" and m["to"] == sender]
        return {
            "transcript": rt.transcripts.get(sender, []),
            "sms": sms[-5:],
            "tickets": rt.handoffs.tickets,
            "events": rt.log.events[-14:],
            "metrics": rt.metrics(),
            "unpaid": sum(1 for p in rt.systems.payments.values() if not p["paid"]),
        }

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/":
            body = (ROOT / "web" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if path == "/api/state":
            return self._json(200, self._state(parse_qs(query).get("sender", [""])[0]))
        if path == "/health":
            return self._json(200, {"status": "ok", **RUNTIME.metrics()})
        if path == "/tickets":
            return self._json(200, RUNTIME.handoffs.tickets)
        self._json(404, {"error": "not found"})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8")
        ctype = self.headers.get("Content-Type", "")
        data = json.loads(raw or "{}") if "json" in ctype or raw.startswith("{") else {k: v[0] for k, v in parse_qs(raw).items()}
        global RUNTIME
        if self.path == "/api/reset":
            RUNTIME = Runtime(kb_folder=ROOT / "data" / "public_kb", log_path=ROOT / "logs" / "events.jsonl")
            return self._json(200, {"ok": True})
        rt = RUNTIME
        if self.path == "/api/pay":  # stands in for the payment gateway's own webhook
            for link in rt.systems.payments:
                rt.systems.simulate_paid(link)
            return self._json(200, {"ok": True})
        if self.path == "/api/slow":
            rt.systems.fail_next = 1
            return self._json(200, {"ok": True})
        if self.path == "/api/corrupt":
            rt.systems.corrupt_next = True
            return self._json(200, {"ok": True})
        if self.path == "/api/human_reply":  # reception answers inside the patient's chat
            rt.human_reply(data["ticket"], data["text"], data.get("staff", "Reception"))
            return self._json(200, {"ok": True})
        if self.path == "/api/resolve":
            rt.return_to_ai(data["ticket"])
            return self._json(200, {"ok": True})
        if self.path.startswith("/webhook/"):
            data["channel"] = self.path.rsplit("/", 1)[1]
            out = rt.handle(data)
            return self._json(
                200,
                {
                    "reply": out["reply"],
                    "segments": out["segments"],
                    "agent": out["agent"],
                    "handoff": bool(out["handoff"]),
                    "trace": out["trace"],
                    "ms": out["ms"],
                },
            )
        self._json(404, {"error": "not found"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    mode = f"LLM: {RUNTIME.llm.name} ({RUNTIME.llm.model})" if RUNTIME.llm else "LLM: off (rule-based mode)"
    print(f"Open http://localhost:{port} in your browser   |   {mode}")
    print("Webhook for a real CPaaS: POST /webhook/whatsapp | sms | voice")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
