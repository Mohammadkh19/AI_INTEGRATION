# Clinic AI Agents over CPaaS

![CI](https://github.com/Mohammadkh19/AI_INTEGRATION/actions/workflows/ci.yml/badge.svg) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green)

A working multi-agent system for a clinic booking use case. Course: *Selected AI Applications* (Mohammad Khashab, ID 96528).
Patients write on **WhatsApp, SMS or voice**; the CPaaS sends everything to one webhook; our runtime picks the right AI agent, or hands the chat to a person.

![The web interface after the Arabic booking demo](docs/screenshot.png)

## Run it

```bash
docker compose up --build        # open http://localhost:8088  (other port: CLINIC_PORT=9000 in .env)
# or, without Docker:
pip install -r requirements.txt && uvicorn app:app --port 8000
```

**Try it in 2 minutes:** press the **Booking in Arabic** demo (it books an appointment, checks identity by SMS code and payment), then **Emergency and medical** (never answered by an AI), then **Human takes over** (reception replies in the same chat). The panel *What the system did* shows each decision.

The page has guided demos, a phone mock-up, a live flow diagram, a reception console (a person answers a handed-off patient), metrics and a log.
With a free local LLM (downloads Ollama and a model automatically, first start takes a few minutes):
`docker compose -f docker-compose.yml -f docker-compose.llm.yml up --build`

Tests: `python -m unittest discover -s tests -t .` and `python evaluate.py` (30 conversations in English, Arabic and Arabizi).

## Architecture

```mermaid
flowchart LR
  P[Patient<br/>WhatsApp, SMS, Voice] --> C[CPaaS layer]
  C --> G[Guardrails<br/>emergency, medical, injection]
  G -->|danger| H[Human handoff]
  G --> R[Routing agent]
  R --> F[FAQ agent] --> K[(Public knowledge base)]
  R --> B[Booking agent]
  R --> Bi[Billing agent]
  B & Bi --> S[(Private systems via API<br/>access matrix, identity, payment check)]
  B & Bi -. error .-> E[Retry / disable agent] --> H
```

## The four challenges from the lecture

| Challenge | Where |
|---|---|
| **1. Build the agents** | `clinic/agents.py`: FAQ, Booking, Billing, Doctor, Admin. One job, own tools, own access |
| **2. Knowledge distribution** | Public info in `data/public_kb/` (EN + AR). Private data only through `clinic/systems.py`, with a least-privilege access matrix; no agent reads medical records |
| **3. Runtime** | `clinic/router.py`, `clinic/runtime.py`: guardrails, SMS identity check, payment checked at the gateway, retries, disable on major error, structured log |
| **4. Human handoff** | `clinic/handoff.py`: emergency, medical, requested, stuck, error. The ticket carries the whole chat; a person replies and can hand it back |

## AI integration (optional LLM)

Works rule-based with no internet. Set one provider (see `.env.example`) and the system understands free text:

| Provider | Setting |
|---|---|
| Anthropic | `ANTHROPIC_API_KEY` |
| OpenAI | `OPENAI_API_KEY` |
| Ollama (local, free) | `docker-compose.llm.yml` (see above) or `CLINIC_LLM_PROVIDER=ollama` |

The LLM routes messages, extracts booking details from sentences, and answers FAQs from the public knowledge base only.
It sees no private data and has no tools; its output is validated by code; emergencies, identity, payment and access are code, not LLM.
Tested live with Gemini 2.5 Flash (OpenAI-compatible endpoint): a free-text request such as "my skin acts up, can someone see me next week after lunch?" is routed to the Booking agent with specialty and time of day extracted. If the provider fails the rules take over (circuit breaker after 3 failures). Routing accuracy of the rules alone on 40 messages: 75% (`python eval_routing.py`).

## Notes

- CI (`.github/workflows/ci.yml`): lint, tests on Python 3.10 to 3.14, a no-dependencies job, and a Docker build and health check.
- Booking system, payment gateway and SMS are in-memory mocks; `cpaas.Outbox.send` is the single place to plug a real provider (Twilio, Infobip, ...).
- Limits: rule-based understanding is demo level; staff replies are English only; state is in memory.
