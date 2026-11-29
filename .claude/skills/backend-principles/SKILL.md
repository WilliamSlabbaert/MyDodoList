---
name: backend-principles
description: Rules for any change to the FastAPI backend in backend/ (new endpoint, entity, field, repository, service, schema, tool, test, refactor or bug fix). Priority 1 is readability; priority 2 is SOLID, KISS and DRY within this project's layered architecture. Use it before writing or editing any file under backend/, and re-check the diff against it before finishing.
---

# Backend principles: readability first, then SOLID, KISS, DRY

Applies to every change under `backend/`. Read the files you're about to touch first, then make the change fit the layers below. Before finishing, run the checklist at the end against your diff.

## Priority order

1. **Readability.** Someone new to the code should understand a function by reading it once, top to bottom, without jumping through several files.
2. **The principles** (layers, SOLID, KISS, DRY). They exist to make the code easier to understand and change, so they serve readability.

When they pull in different directions, **readability wins**. Typical calls:

- A little duplication that reads plainly beats a shared helper that needs a comment, a flag or a callback to explain it.
- Two clear, explicit functions beat one generic function with a `mode` parameter.
- A few lines inline beat a one-line wrapper whose name says less than the code it hides.
- Don't add an interface, base class or extra layer "for SOLID" if it makes the code harder to follow and nothing needs it yet.

The layer boundaries below still hold: keeping SQL, HTTP and business rules apart is itself what keeps the code readable.

## Readability (priority 1)

- **Names say what things are and do.** Prefer `list_due_between(start, end)` to `query(a, b)`, and `open_tasks` to `ot`. Name booleans as yes/no questions (`all_day`, `is_claude`). Don't abbreviate unless the abbreviation is universal (`id`, `url`, `tz`).
- **Short, single-purpose functions** that read top to bottom: validate, then act, then return. Prefer early returns over nested `if`s.
- **Flat over clever.** No metaprogramming, no dense one-liners that need decoding, no chained comprehensions with several conditions. Split them into named steps.
- **Comments explain *why*, not *what*.** Write one when the reason isn't obvious from the code: a rule, a workaround, a limit, a timezone subtlety. Delete comments that repeat the code.
- **Docstrings on public service and repository methods,** one or two lines saying what comes in, what comes out, and any rule (e.g. "undated tasks never match a range").
- **Type hints on every function signature,** including return types.
- **Explicit over implicit.** Pass values in rather than reading hidden globals; use keyword arguments when a call has several of the same type (`limit=MAX_RESULTS`).
- **Small, focused modules.** One service or controller per file, named after what it serves.
- **Tests read like examples:** arrange, act, assert, with a short comment on what's being proven when it isn't obvious.

## The layers (dependencies point inward only)

```
api/controllers/<name>_controller.py   → HTTP routes (one router per resource), DTO ↔ entity mapping
api/schemas.py                         → Pydantic DTOs + validation
api/rate_limit.py                      → per-client rate limiting for expensive endpoints
application/services/<name>_service.py → use cases: TodoService, EventService, AttachmentService, DocumentIndexService, ChatService
application/services/crud_service.py   → CrudService[T] base the entity services extend
application/services/chat_tools.py     → the tools the chatbot may call, mapped to services
application/errors.py                  → NotFoundError (404), InvalidInputError (422), mapped in main.py
domain/models/<type>.py                → entities, one type per file (task.py holds Task + TaskCounts)
domain/repositories/<type>_repository.py → persistence ports, one per file (Repository base in repository.py)
domain/llm.py, domain/embedder.py      → ports for external services (LLMClient, Embedder)
infrastructure/ → adapters: Postgres repositories (psycopg pool), LiteLLMClient
helpers/        → stateless utilities with no app imports: TextExtractHelper (PDF/Word/Markdown → text), ChunkingHelper (text → sentence chunks), VectorHelper (text → embeddings via LiteLLM)
main.py         → composition root: the ONLY place concrete classes are wired together
```

Naming: services and controllers are named after what they serve (`TodoService` / `todo_controller`), never a generic `services.py` or `routes.py`.

- `domain/` imports no FastAPI, Pydantic, psycopg or other layers.
- `application/` imports `domain/` (and stateless `helpers/`). It never sees HTTP types or SQL. External services
  (LLM, embeddings) are reached through a domain port, never a helper or adapter directly.
- `api/` maps DTO ↔ entity and calls services. It holds no business rules or SQL.
- `infrastructure/` imports `domain/` only. Rows are mapped to entities inside the repository.
- Concrete classes are wired up only in `main.py` (`create_app`). Nothing else instantiates a repository or `Database`.

## SOLID, KISS, DRY (priority 2: apply where they keep the code readable)

- **Single responsibility:** routes handle HTTP, services handle rules, repositories handle persistence, schemas handle validation. If a function does two of these, split it along the layer line.
- **Open/closed:** extend by adding, not editing. A new storage backend is a new class in `infrastructure/` plus one changed line in `main.py`.
- **Liskov:** every repository honours the same contract. `get` returns `None` when missing, `delete` returns `bool`, `add` returns the entity with its `id` set.
- **Interface segregation:** keep `Repository[T]` small; put entity-specific queries in a narrow port (`TaskRepository`, `EventRepository`).
- **Dependency inversion:** services depend on ports, never on `Postgres*Repository`. Routes get services through FastAPI `Depends`.
- **KISS:** the simplest thing that works and reads clearly. Stdlib first; no new dependency unless the user asks or it removes real complexity. No speculative abstractions (base class, factory, config flag) until a second real use exists.
- **DRY, without over-abstracting:** one source of truth per concept (field limits in `api/schemas.py`, tables in `Database.__init__`, not-found handling via `NotFoundError`). Reuse what exists before writing new code. Rule of three: extract a shared helper the third time logic repeats, and only if the helper is easier to read than the copies.
- **Validate at the boundary** (Pydantic in `api/`, argument checks in `chat_tools.py`), then trust the types inside.
- **SQL safety:** always pass values as `%s` parameters, never f-string them into SQL.

## Adding a new entity (recipe)

1. `domain/models/<name>.py`: add a dataclass.
2. `infrastructure/postgres.py`: add a `CREATE TABLE IF NOT EXISTS` in `Database.__init__` (use `self.table(...)` so it lands in the right schema) and a `Postgres<Name>Repository` that builds entities from rows.
3. `api/schemas.py`: add `<Name>Create`, `<Name>Update` (partial, explicit null rejected for required fields) and `<Name>Out`.
4. `domain/repositories/<name>_repository.py`: add the port. `application/services/<name>_service.py`: add `class <Name>Service(CrudService[<Name>])` with `entity_name = "<Name>"`.
5. `api/controllers/<name>_controller.py`: add `router` plus a `get_<name>_service` dependency.
6. `main.py`: wire `app.state.<name>_service = <Name>Service(Postgres<Name>Repository(db))` and add the controller to the router loop.
7. `tests/test_<name>s.py` (like `test_tasks.py` / `test_events.py`): add one CRUD test and one validation test. Shared test helpers (`FakeLLM`, `ask`, seed data) live in `tests/helpers.py`.

External services (LLMs, email, etc.) follow the same shape: a Protocol port in `domain/`, an adapter in `infrastructure/` that translates provider errors into a domain error, a service in `application/services/`, and the choice of adapter made in `main.py`. Tests inject a fake through `create_app(...)`.

## Before you finish (checklist)

Readability first:
- [ ] Could someone new read each changed function once and understand it? If not, rename, split or add a *why* comment.
- [ ] Names are descriptive, functions are short, control flow is flat, and every signature has type hints.
- [ ] No abstraction, helper or indirection that's harder to read than the code it replaces.

Then the principles:
- [ ] No import points outward (domain ← application ← api; infrastructure → domain).
- [ ] No SQL outside `infrastructure/`, and no HTTP or Pydantic outside `api/`.
- [ ] No new dependency unless it's justified; no duplicated *logic* that already exists in a service, repository or schema.
- [ ] Input is validated at the boundary, and errors map to correct status codes (404, 422, 429, 503).
- [ ] Tests updated, and `cd backend; .\.venv\Scripts\python -m pytest -q` passes (tests use the `make_client` fixture: real Postgres, throwaway schema).
- [ ] In the summary, say which priority shaped any non-obvious decision, in one line.
