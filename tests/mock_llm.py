"""A tiny local HTTP server that speaks the Anthropic and OpenAI chat formats, so the real HTTP code of the LLM layer
is tested without internet and without an API key."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class MockLLMServer:
    def __init__(self, reply=None, status=200, error_body="{}"):
        self.reply = reply or (lambda system, user: "{}")
        self.status, self.error_body = status, error_body
        self.calls = []  # every request received: (path, headers, body)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.calls.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                status = outer.status(body) if callable(outer.status) else outer.status
                if status != 200:
                    out = outer.error_body.encode()
                else:
                    if self.path.endswith("/v1/messages"):
                        text = outer.reply(body["system"], body["messages"][0]["content"])
                        out = json.dumps({"content": [{"type": "text", "text": text}]}).encode()
                    else:
                        msgs = body["messages"]
                        text = outer.reply(msgs[0]["content"], msgs[1]["content"])
                        out = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
