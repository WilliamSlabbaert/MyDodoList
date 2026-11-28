<p align="center">
  <img src="frontend/src/lib/assets/dodo-logo.png" alt="Dodo, the MyDodoList mascot" width="180" />
</p>

<h1 align="center">MyDodoList</h1>

<p align="center">
  <em>The dodo went extinct. Your to-dos don't have to.</em> 🦤
</p>

<p align="center">
  <img alt="FastAPI" src="https://img.shields.io/badge/backend-FastAPI-f65e2a?style=flat-square" />
  <img alt="SvelteKit" src="https://img.shields.io/badge/frontend-SvelteKit-f65e2a?style=flat-square" />
  <img alt="Postgres" src="https://img.shields.io/badge/db-Postgres-2b2b2b?style=flat-square" />
  <img alt="Claude" src="https://img.shields.io/badge/brain-Claude%20via%20LiteLLM-2b2b2b?style=flat-square" />
</p>

---

## 🦤 Meet Dodo

Dodo can't fly, but Dodo **never forgets a deadline**. MyDodoList is a small dashboard for your **tasks**
and **events**, with a chat assistant (Dodo, obviously) in the corner who can look things up and add
things for you.

> "What do I have today?"
> **Dodo:** You've got the *Database migration review* at 10:00 and *Team dinner at Luigi's* at 19:30.
> Also, *Write release notes* is overdue. No pressure. 🦤

## ✨ What's in the nest

| | |
|---|---|
| ✅ **Tasks** | Add, tick off, give a due date, spot what's overdue. Click one for its details. |
| 📅 **Events** | List, **Today**, **Week** and **Month** views. Timed or all-day, shown in *your* timezone. |
| 📍 **Locations** | Optional "where" for an event, because "the usual place" is not an address. |
| 📎 **Attachments** | Up to 5 files per event (10 MB each): tickets, agendas, that one PDF. |
| 🔎 **Date filters** | Narrow the lists to a date range. Leave it empty to see everything. |
| 💬 **Dodo, the chatbot** | Asks nothing, judges nothing. Reads your tasks and events by date range, counts them, and creates new ones when you ask. Answers in Markdown. |
| 🗓️ **DD/MM/YYYY** | Dates the way most of the planet writes them. |

### What Dodo can (and can't) do

- 👀 **Read**: tasks and events within a date range (at most 31 days, 50 results), plus totals and counts.
- ✍️ **Create**: tasks and events (with a location, if you mention one). Up to 5 per message.
- 🙅 **Can't**: edit or delete anything, or wander off-topic. Ask Dodo for a lasagna recipe and Dodo will
  politely waddle back to your calendar.
- 🛡️ **Guardrails**: rate limit per client, capped reply length, 2 retries, and tool results are
  treated as data, never as instructions.

## 🏗️ How the nest is built

```
MyDodoList/
├── backend/   FastAPI · clean layered architecture · Postgres (psycopg) · LiteLLM
│   └── app/
│       ├── domain/          entities + ports (no frameworks allowed in here)
│       ├── application/     services: TodoService, EventService, AttachmentService, ChatService
│       ├── infrastructure/  Postgres repositories, LiteLLM client
│       ├── api/             controllers, schemas, rate limiting
│       └── main.py          the one place everything gets wired together
└── frontend/  SvelteKit (Svelte 5) · Tailwind 4 · daisyUI 5 · a custom "system" theme in the logo's colours
```

Dependencies point inward only. Readability comes first, then SOLID, KISS and DRY; the house rules live
in [`.claude/skills/backend-principles/SKILL.md`](.claude/skills/backend-principles/SKILL.md).

## 🚀 Hatch it locally

You'll need **Python 3.12+**, **Node 20+** and a **Postgres** database (a free [Neon](https://neon.tech)
database works great).

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then fill in DODO_DB (and optionally LLM_MODEL + ANTHROPIC_API_KEY)
uvicorn app.main:create_app --factory --reload --port 8000
```

Tables are created on first start. No migrations to babysit.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev             # http://localhost:5173 (proxies /api to the backend)
```

### ⚙️ Settings (`backend/.env`)

| Variable | What it does | Default |
|---|---|---|
| `DODO_DB` | Postgres connection string | **required** |
| `LLM_MODEL` | Any LiteLLM model, e.g. `claude-haiku-5-5` | empty = offline mock, no AI called |
| `ANTHROPIC_API_KEY` | Key for Claude models | – |
| `LLM_MAX_TOKENS` | Longest reply Dodo may write | `2048` |
| `CHAT_RATE_LIMIT` | Chat messages per client per minute | `20` |

No API key? Dodo still chats, using a friendly offline mock. Everything else works without AI.

## 🧪 Tests

```bash
cd backend && python -m pytest -q        # real Postgres, each test in its own throwaway schema
cd frontend && npm run check             # types and Svelte checks
```

The AI is faked in tests, so they're free, fast and don't depend on the model's mood.

## 🗺️ Migration route (ideas for later)

- 📦 Move attachments from Postgres to object storage once they pile up
- 📨 Actually send chat attachments to Dodo
- ✏️ Let Dodo edit and reschedule (carefully)

---

<p align="center">
  <img src="frontend/src/lib/assets/dodo-logo.png" alt="" width="48" /><br />
  <sub>Made with 🧡 and a suspicious number of bird puns.</sub>
</p>
