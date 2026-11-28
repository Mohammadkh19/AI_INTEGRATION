# Clinic AI Agents over CPaaS

![CI](https://github.com/Mohammadkh19/AI_INTEGRATION/actions/workflows/ci.yml/badge.svg) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green)

A working multi-agent system for a clinic, built for the course *Selected AI Applications* (Mohammad Khashab, ID 96528).
Patients write on **WhatsApp, SMS or voice**. The CPaaS sends every message to one webhook, and our runtime decides which
AI agent answers, or whether a person must take over. Python 3.10+; the core needs **no external packages**.

## Quick start

**Option A: Docker (one command)**

```bash
docker compose up --build            # then open http://localhost:8000   (API docs: /docs)
```

**Option B: Python**

```bash
pip install -r requirements.txt      # FastAPI + uvicorn
uvicorn app:app --port 8000          # web interface + CPaaS webhook -> http://localhost:8000
python server.py 8000                # same thing, standard library only, no packages at all
```

**Checks**

```bash
python run_demo.py                          # scripted demo in the terminal
python evaluate.py                          # 30 scripted conversations (English, Arabic, Arabizi), pass/fail report
python eval_routing.py                      # routing accuracy: rules vs LLM (40 messages)
python -m unittest discover -s tests -t .   # 56 tests, including the LLM layer over real HTTP
ruff check . && ruff format --check .       # lint (pip install -r requirements-dev.txt)
```

The web page has: **six guided demos** that play a conversation step by step with a caption explaining what the system does, a phone mock-up (WhatsApp / SMS / voice look), a live diagram that lights up the parts used by the last message, the patient's SMS inbox (OTP codes), a **reception console** where a person answers
a handed-off patient and gives the chat back to the AI, buttons that simulate the payment gateway and failing systems, a
step-by-step **trace** of how each message was handled, live **metrics**, and the event log.

## Architecture

```mermaid
flowchart LR
  P[Patient / external agent<br/>WhatsApp, SMS, Voice] --> C[CPaaS layer<br/>normalize + format per channel]
  C --> G[Guardrails<br/>emergency, medical, human request,<br/>card numbers, injection]
  G -->|danger| H[Human handoff<br/>ticket + whole conversation]
  G --> R[Routing agent<br/>rules, or LLM with fallback]
  R --> F[FAQ agent]
  R --> B[Booking agent]
  R --> Bi[Billing agent]
  R --> D[Doctor / Admin agents]
  F --> K[(Public knowledge base<br/>EN + AR, indexed passages)]
  B & Bi & D --> S[(Private systems via API<br/>access matrix, identity check,<br/>payment gateway check)]
  B -. error .-> E[Runtime: retry minor,<br/>disable on major] --> H
  F & B & Bi & D --> L[(Structured event log)]
```

## The four challenges from the lecture

| Challenge | Where in the code |
|---|---|
| **1. Build the agents** | `clinic/agents.py`: FAQ, Booking, Billing, Doctor, Admin. Narrow agents: one job, own tools, own access |
| **2. Knowledge distribution** | *Public*: `data/public_kb/*.md` (English and Arabic), indexed in `clinic/knowledge.py`. *Private*: only through `clinic/systems.py`; the `ACCESS` matrix gives each agent the least data it needs, and **no agent can read medical records** |
| **3. Runtime** | `clinic/router.py` (routing agent), `clinic/runtime.py` (guardrails, retries, disabling agents), `clinic/identity.py` (SMS code), payment checked at the gateway **before** a booking is confirmed, external agents get public information only, `clinic/logger.py` (every step logged, phone numbers masked) |
| **4. Human handoff** | `clinic/handoff.py` + `Runtime.human_reply` / `return_to_ai`: reasons are emergency, medical, requested, stuck, error. The ticket carries the whole conversation. Emergencies are never queued; other tickets go to the morning queue after hours. A person answers inside the same chat and can hand it back |

## Features beyond the basics

- **Three channels, one brain** (`clinic/cpaas.py`): SMS replies are plain text in 160-character segments, voice replies never contain links.
- **Arabic, English and Arabizi** (`clinic/i18n.py`, `clinic/text.py`, `data/public_kb/*.ar.md`): the patient can write "بدي احجز موعد جلدية يوم الخميس" or "bade e7jez maw3ed jildiyye nhar el khamis"; the answer comes in Arabic. The Arabizi lexicon is small (demo level).
- **Cancel and "my appointments"**: identity-gated; a patient only sees their own bookings. The **24-hour refund rule** from the cancellation policy is applied in code.
- **Payment safety**: the agent never trusts "I paid". The gateway must say so, and card numbers sent in chat are refused and removed from logs.
- **Prompt-injection defence** for external agents: blocked before reaching any agent.
- **Explainability and metrics**: each reply carries a trace (router decision, knowledge-base passage, tools called, errors, handoff) and timing.
- **Evaluation harness** (`evaluate.py`): replays scripted conversations and checks agent, reply and handoff for each turn.

## AI integration: the LLM layer

By default the system is rule-based and needs no internet. Set one provider and the **routing agent** understands free text,
the **booking agent** extracts specialty, day and time from sentences like "my skin acts up, can someone see me next week after lunch?",
and the **FAQ agent** writes a natural answer **grounded only in the retrieved public passages** (it must say `NO_ANSWER` when they do not contain it).

| Provider | Settings (see `.env.example`) |
|---|---|
| Anthropic (Claude) | `ANTHROPIC_API_KEY`, optional `CLINIC_LLM_MODEL` (default `claude-haiku-5-5`) |
| OpenAI | `OPENAI_API_KEY`, optional `CLINIC_LLM_MODEL` (default `gpt-4o-mini`) |
| Ollama (local, free, no key) | `CLINIC_LLM_PROVIDER=ollama`, `CLINIC_LLM_MODEL=llama3.2` |
| Any OpenAI-compatible server | `CLINIC_LLM_BASE_URL`, `CLINIC_LLM_MODEL`, optional `OPENAI_API_KEY` |
| Off | `CLINIC_LLM=off` (forces rule-based mode) |

With Docker: put the settings in `.env` (copy `.env.example`); `docker compose` loads it automatically.

**Safety design** (`clinic/llm.py`):

- The LLM sees only the patient's message and public passages: **no tools, no private data** (a test checks that phone numbers, names and invoices never appear in a request).
- Every LLM output is **validated by code**: the intent must be one of three values, the specialty and weekday must exist, the time must be `HH:MM`. Anything else is a minor error.
- Emergency and medical detection, identity check, payment check and access control are **code, not LLM**; the LLM cannot override them (a test proves an emergency never reaches the LLM).
- **Fallback and circuit breaker**: any LLM failure is logged and the rule-based path answers. After 3 failures in a row the LLM is skipped for 60 seconds, so a provider outage does not slow every message.
- Patient text is passed as untrusted data, with instructions not to follow commands inside it.

**What was tested.** The HTTP code of both provider formats is tested against a local mock server (`tests/mock_llm.py`): request format, headers, errors, bad JSON, invalid values, circuit breaker, free-text booking end to end, and fallback when the provider is down.
*A live call to a real provider was not run during development (no API key in the build environment), so run `python eval_routing.py` with your key to measure it.*

**Routing accuracy, rule-based** (`python eval_routing.py --markdown`; the LLM row appears when a provider is configured):

| Router | All | English | Arabic | Arabizi |
|---|---|---|---|---|
| rules | 30/40 (75%) | 15/20 (75%) | 8/12 (66%) | 7/8 (87%) |

The messages the rules miss are exactly the free-form ones, which is why the LLM layer exists.

## Error handling

- **Minor error** (slow API): the runtime retries up to 2 times. If a conversation still fails the patient goes to a person, and after 3 failures in a row the agent is disabled.
- **Major error** (invalid data from a system, access denied): the agent is disabled at once and the chat goes to a person. Other agents keep working.

## Connecting to a real CPaaS

`cpaas.Outbox.send` is the only place that "sends". Replace it with the provider's send API (Twilio, Infobip, ...) and point the
provider's webhook to `POST /webhook/<channel>` (JSON or form-encoded). The booking system, payment gateway and SMS are in-memory
mocks in `systems.py`; replace them with real API calls. State is in memory, so a real deployment would add a database.

## Known limits (honest list)

- Intent and slot understanding is rule-based unless the LLM mode is on; unusual phrasings can be missed.
- Mock data and in-memory state; one clinic, weekly schedule only.
- Staff (doctor/admin) replies are English only.

## Docker and CI

- `Dockerfile`: python 3.12 slim, runs as a non-root user, health check on `/health`. `docker-compose.yml` adds a log volume and an optional local Ollama (`--profile local-llm`).
- `.github/workflows/ci.yml` runs on every push and pull request: lint, tests on Python 3.10 to 3.14, a job with **no packages installed** (proves the core is standard-library only), and a Docker job that builds the image, waits for it to be healthy and calls the webhook in English and Arabic.
- `.github/workflows/docker-publish.yml` publishes the image to GitHub Container Registry when you push a tag such as `v1.0.0`.

## Push to GitHub

```bash
git init && git add . && git commit -m "Clinic AI agents over CPaaS"
git branch -M main
git remote add origin https://github.com/Mohammadkh19/AI_INTEGRATION.git
git push -u origin main
```
The CI starts by itself on push (Actions tab).
