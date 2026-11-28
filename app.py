"""FastAPI version of the web interface and CPaaS webhook.
Run:   uvicorn app:app --port 8000        then open http://localhost:8000   (API docs: http://localhost:8000/docs)
Needs: pip install -r requirements.txt   (the stdlib server.py still works with no packages at all)"""

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from clinic.runtime import Runtime

ROOT = Path(__file__).parent
rt = Runtime(kb_folder=ROOT / "data" / "public_kb", log_path=ROOT / "logs" / "events.jsonl")


@asynccontextmanager
async def lifespan(_app):
    # uvicorn prints the port *inside* the container; tell the person which address to open on their computer
    port = os.environ.get("CLINIC_PORT", "8000")
    mode = f"LLM: {rt.llm.name} ({rt.llm.model})" if rt.llm else "LLM: off (rule-based)"
    print(f"\n  >>> Open http://localhost:{port} in your browser   |   {mode}\n", flush=True)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Clinic AI Agents over CPaaS",
    description="Webhook for WhatsApp / SMS / voice messages, plus the endpoints used by the demo page.",
)


class HumanReply(BaseModel):
    ticket: str
    text: str
    staff: str = "Reception"


class Resolve(BaseModel):
    ticket: str


class WebhookReply(BaseModel):
    reply: str
    segments: list[str]
    agent: str | None
    handoff: bool
    trace: list[str]
    ms: float


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(ROOT / "web" / "index.html")


@app.post(
    "/webhook/{channel}",
    response_model=WebhookReply,
    tags=["CPaaS"],
    summary="Incoming message from the CPaaS (whatsapp, sms or voice)",
)
async def webhook(channel: str, request: Request):
    """Accepts JSON (`from`, `body`) or the form-encoded body that CPaaS providers usually post."""
    if channel not in ("whatsapp", "sms", "voice"):
        raise HTTPException(404, "unknown channel")
    raw = (await request.body()).decode("utf-8")
    data = json.loads(raw or "{}") if raw.lstrip().startswith("{") else {k: v[0] for k, v in parse_qs(raw).items()}
    data["channel"] = channel
    out = rt.handle(data)
    return {**{k: out[k] for k in ("reply", "segments", "agent", "trace", "ms")}, "handoff": bool(out["handoff"])}


@app.get("/api/state", tags=["demo page"])
def state(sender: str = ""):
    sms = [m["text"] for m in rt.outbox.sent if m["channel"] == "sms" and m["to"] == sender]
    return {
        "transcript": rt.transcripts.get(sender, []),
        "sms": sms[-5:],
        "tickets": rt.handoffs.tickets,
        "events": rt.log.events[-14:],
        "metrics": rt.metrics(),
        "unpaid": sum(1 for p in rt.systems.payments.values() if not p["paid"]),
    }


@app.post("/api/human_reply", tags=["reception"], summary="Reception answers the patient inside the same chat")
def human_reply(body: HumanReply):
    if rt.handoffs.get(body.ticket) is None:
        raise HTTPException(404, "unknown ticket")
    rt.human_reply(body.ticket, body.text, body.staff)
    return {"ok": True}


@app.post("/api/resolve", tags=["reception"], summary="Resolve the ticket and give the chat back to the AI")
def resolve(body: Resolve):
    if rt.handoffs.get(body.ticket) is None:
        raise HTTPException(404, "unknown ticket")
    rt.return_to_ai(body.ticket)
    return {"ok": True}


@app.post("/api/reset", tags=["simulate"], summary="Start a fresh demo (clears chats, bookings and tickets)")
def reset():
    global rt
    rt = Runtime(kb_folder=ROOT / "data" / "public_kb", log_path=ROOT / "logs" / "events.jsonl")
    return {"ok": True}


@app.post("/api/pay", tags=["simulate"], summary="Payment gateway marks all pending payments as paid")
def pay():
    for link in rt.systems.payments:
        rt.systems.simulate_paid(link)
    return {"ok": True}


@app.post("/api/slow", tags=["simulate"], summary="Next booking API call is slow (minor error)")
def slow():
    rt.systems.fail_next = 1
    return {"ok": True}


@app.post("/api/corrupt", tags=["simulate"], summary="Next booking API call returns corrupt data (major error)")
def corrupt():
    rt.systems.corrupt_next = True
    return {"ok": True}


@app.get("/health", tags=["ops"])
def health():
    return {"status": "ok", **rt.metrics()}


@app.get("/tickets", tags=["ops"])
def tickets():
    return rt.handoffs.tickets
