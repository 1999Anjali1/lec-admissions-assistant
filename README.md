# Admissions Assistant – AI agent demo for a tuition centre

![CI](https://github.com/1999Anjali1/lec-admissions-assistant/actions/workflows/ci.yml/badge.svg)

> **Unofficial portfolio demo.** Built on the public website of London Education Centre (LEC), Qatar,
> to show how an AI agent could handle admissions enquiries. Not affiliated with or endorsed by LEC.

**Try it:** follow the run steps below, then open the chat at `/` · Website widget demo: `/widget-demo.html` · Staff dashboard: `/staff.html`

An AI agent that answers parents' and students' questions about tuition (IGCSE, IB, A Level, SAT,
home and online tutoring, branches, office hours), recommends a study plan, and **books LEC's free
diagnostic assessment or a callback**, saving each lead with the same fields as LEC's own enquiry form
so staff can follow it up. Works in **English and Arabic**.

## What it does

| A parent asks… | The agent… |
|---|---|
| "Do you have female home tutors in The Pearl?" | searches LEC's published information and answers with the source |
| "How much is IB Maths tuition?" | explains that LEC doesn't publish fees (they depend on level, subject and tutor) and offers the free assessment, instead of inventing a price |
| "Are you open now?" | checks the office hours against the current Qatar time |
| "My son needs IGCSE Physics, 2 sessions a week?" | recommends a plan from LEC's guidance (1 / 2 / 3+ sessions a week) |
| "Book the free assessment for Fatima, 5512 3456…" | collects the details, reads them back, books only after a clear yes, and returns a reference (LEC-00001) |

## Add it to any website

The assistant can sit on an existing website as a chat bubble, with one line of code:

```html
<script src="https://YOUR-APP.onrender.com/widget.js" defer></script>
```

Options: `data-lang="ar"` opens in Arabic, `data-color="#1d4e89"` sets the button colour. The chat only
loads when a visitor opens it, so the host page stays fast. See `/widget-demo.html`.

## Transparent answers

Every reply shows its source links and a **"How I answered"** panel listing the tools the agent used
(for example *Searched LEC's published information → Checked branches and office hours*) and how long it
took. A booking shows a summary card with the reference number, matching what staff see in the dashboard.

## Architecture

```mermaid
flowchart LR
    U[Parent / student<br/>chat page EN/AR] -->|POST /api/chat| API[FastAPI]
    API --> AG[Agent loop<br/>max 6 steps]
    AG <-->|tool calls| LLM[LLM<br/>Gemini / Groq / OpenAI]
    AG --> T1[search_knowledge]
    AG --> T2[list_courses · get_centre_info · recommend_plan]
    AG --> T3[book_free_assessment · request_callback]
    T1 --> R[Hybrid retriever<br/>BM25 + embeddings, RRF]
    R --> V[(PostgreSQL + pgvector)]
    T3 --> L[(Leads, conversations)]
    S[Staff dashboard] -->|Bearer token| API
```

## Design decisions

- **Grounded answers, cited sources.** Facts come only from tool results built from LEC's public
  pages ([knowledge file](backend/app/knowledge/lec_knowledge.json)). Every answer shows its source links.
  The prompt forbids inventing fees, dates, discounts or grade promises.
- **Structured tools for exact facts.** Branches, hours, courses and study-plan guidance come from
  structured tools, not free text, so they are always exact. "Open now?" is computed in Asia/Qatar time.
- **The server validates every action.** Booking tools check Qatar and international phone numbers,
  required fields and allowed values, refuse to save until `confirmed=true`, and never save a duplicate.
  A wrong or unconfirmed tool call returns an error to the model, which then asks the user.
- **Hybrid retrieval.** BM25 keyword search (with English and Arabic synonyms) is merged with semantic
  search using Reciprocal Rank Fusion. Embeddings are stored in **pgvector** and cached by content hash,
  so restarts don't pay for embeddings again.
- **Safe by default.** Bounded agent loop, unknown tools and extra arguments ignored, history loaded
  from the database (the browser can't inject fake assistant messages), message length limits,
  rate limiting, and a staff dashboard behind a token.
- **Keeps working when the model doesn't.** If the LLM is down or over quota, the assistant answers
  straight from search results instead of failing. With no API key at all it runs as an offline demo.
- **Provider-agnostic.** Any OpenAI-compatible API: Gemini (default, free tier), Groq or OpenAI,
  set by environment variables.

## Tests and evaluation

```bash
cd backend && pip install -r requirements-dev.txt
ruff check app tests && pytest -v
```

- **Retrieval evaluation:** 28 real-style questions (English and Arabic) must find the right source
  in the top 3, and at least 85% in first place ([cases](backend/tests/retrieval_cases.json)).
  Off-topic questions must return nothing.
- **Agent loop:** a scripted fake LLM checks tool-call handling, errors fed back to the model, bad JSON,
  unknown tools, the step limit, and the full booking flow.
- **Tools:** phone formats, validation, confirmation, duplicates, office hours on Fridays and evenings.
- **API:** offline mode, conversation history, limits, rate limiting, staff auth, LLM outage fallback.
- **pgvector:** semantic search and embedding cache on real PostgreSQL (GitHub Actions runs a
  `pgvector/pgvector` service).
- CI also builds the Docker image and smoke-tests it.

## Run it locally

```bash
cp .env.example .env          # add a free Gemini key: https://aistudio.google.com/apikey
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload # http://127.0.0.1:8000  (staff: /staff.html, token = ADMIN_TOKEN)
```

Or with PostgreSQL + pgvector: `docker compose up --build`.

## Deploy (free)

1. Create a free PostgreSQL database on [Neon](https://neon.tech) (pgvector is built in) and copy its connection string.
2. On [Render](https://render.com), create a **Web Service** from this repo (Docker). Set `LLM_API_KEY`,
   `DATABASE_URL` and `ADMIN_TOKEN`. Health check path: `/api/health`.

## Next steps

- WhatsApp channel (most enquiries in Qatar arrive on WhatsApp) using the same agent and tools
- Arabic version of the knowledge base, and daily re-sync from the website
- Send new leads to the CRM or a Google Sheet, and notify staff by email
- Conversation analytics: top questions, unanswered questions, booking conversion

---
Built by **Anjali P** · Python, FastAPI, PostgreSQL/pgvector, LLM tool calling · [GitHub](https://github.com/1999Anjali1)
