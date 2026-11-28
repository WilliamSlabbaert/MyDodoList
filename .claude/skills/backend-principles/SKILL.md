---
name: backend-principles
description: Rules for any change to the FastAPI backend in backend/ (new endpoint, entity, field, repository, service, schema, test, refactor or bug fix). Applies SOLID, KISS and DRY to this project's layered architecture. Use it before writing or editing any file under backend/, and re-check the diff against it before finishing.
---

# Backend principles: SOLID, KISS, DRY

Applies to every change under `backend/`. Read the files you're about to touch first, then make the change fit the layers below. Before finishing, run the checklist at the end against your diff.

## The layers (dependencies point inward only)

```
api/controllers/<name>_controller.py → HTTP routes (one router per resource), DTO ↔ entity mapping
api/schemas.py                       → Pydantic DTOs + validation
application/services/<name>_service.py → use cases: TodoService, EventService, ChatService
application/services/crud_service.py → CrudService[T] base the entity services extend
application/errors.py                → NotFoundError (mapped to 404 in main.py)
domain/         → entities, ports (Repository, LLMClient), domain errors; imports nothing from other layers
infrastructure/ → adapters: Postgres repositories (psycopg pool), LiteLLMClient
main.py         → composition root: the ONLY place concrete classes are wired together
```

Naming: services and controllers are named after what they serve (`TodoService` / `todo_controller`), never a generic `services.py` or `routes.py`.

- `domain/` imports no FastAPI, Pydantic, psycopg or other layers.
- `application/` imports `domain/` only. It never sees HTTP types or SQL.
- `api/` maps DTO ↔ entity and calls services. It holds no business rules or SQL.
- `infrastructure/` imports `domain/` only. Rows are mapped to entities inside the repository.
- Concrete classes are wired up only in `main.py` (`create_app`). Nothing else instantiates a repository or `Database`.

## SOLID, applied here

- **S (single responsibility):** routes handle HTTP, services handle rules, repositories handle persistence, schemas handle validation. If a function does two of these, split it along the layer line.
- **O (open/closed):** extend by adding, not editing. A new storage backend (Postgres, SQLAlchemy) is a new class in `infrastructure/` that satisfies `Repository[T]`, plus one changed line in `main.py`. Services and routes don't change.
- **L (Liskov substitution):** every repository honours the same contract. `get` returns `None` when missing, never raises. `delete` returns `bool`. `add` returns the entity with its `id` set. Ordering follows what the API documents.
- **I (interface segregation):** keep `Repository[T]` small. If a feature needs one extra query (say, search), add a narrow protocol for it rather than growing the base one for every entity.
- **D (dependency inversion):** services depend on the `Repository` protocol, never on `Postgres*Repository`. Routes get services through FastAPI `Depends`, never by importing globals.

## KISS

- Choose the simplest thing that works and reads clearly. Stdlib first (`dataclasses`, `datetime`), and no new dependency unless the user asks or it removes real complexity.
- No speculative abstractions. That means no base class, factory, plugin system or config flag until a second real use exists. Shared CRUD lives once in `CrudService[T]`. Entity-specific rules go in that entity's subclass (`TodoService`, `EventService`), never in the base.
- Plain functions and flat control flow beat clever metaprogramming.
- Validate at the boundary (Pydantic schemas in `api/`), then trust the types inside.

## DRY (without over-abstracting)

- One source of truth per concept:
  - field limits and validation live in `api/schemas.py`;
  - the table schema lives in `Database.__init__` in `infrastructure/postgres.py`;
  - not-found handling is `NotFoundError` plus the single handler in `main.py`.
- Reuse what exists before writing new code: `CrudService`, `Repository[T]`, `LLMClient`, `Database.query/execute/table`, the `Title` type.
- Rule of three: extract a shared helper the third time logic repeats, not the second. Two similar repositories (task/event) are fine. Duplication is cheaper than the wrong abstraction.
- Don't copy a block between routes. If routes for a new entity mirror the existing ones exactly, that's acceptable boilerplate; shared *logic* belongs in the service.

## Adding a new entity (recipe)

1. `domain/models.py`: add a dataclass.
2. `infrastructure/postgres.py`: add a `CREATE TABLE IF NOT EXISTS` in `Database.__init__` (use `self.table(...)` so it lands in the right schema) and a `Postgres<Name>Repository` that builds entities with `<Name>(**row)`. Always pass values as `%s` params, never f-string them into SQL.
3. `api/schemas.py`: add `<Name>Create`, `<Name>Update` (partial, explicit null rejected for required fields) and `<Name>Out`.
4. `application/services/<name>_service.py`: add `class <Name>Service(CrudService[<Name>])` with `entity_name = "<Name>"`.
5. `api/controllers/<name>_controller.py`: add `router` plus a `get_<name>_service` dependency, using `Depends` to get the service.
6. `main.py`: wire `app.state.<name>_service = <Name>Service(Postgres<Name>Repository(db))` and add the controller to the router loop.
7. `tests/test_api.py`: add one CRUD test and one validation test.

External services (LLMs, email, etc.) follow the same shape: a Protocol port in `domain/`, an adapter in `infrastructure/` that translates provider errors into a domain error, a service in `application/services/`, and the choice of adapter made in `main.py`. Tests inject a fake through `create_app(...)`.

## Before you finish (checklist)

- [ ] No import points outward (domain ← application ← api; infrastructure → domain).
- [ ] No SQL outside `infrastructure/`, and no HTTP or Pydantic outside `api/`.
- [ ] No new abstraction without a second real caller. No new dependency unless it's justified.
- [ ] No duplicated logic that already exists in a service, repository or schema.
- [ ] Input is validated at the API boundary, and errors map to correct status codes (404, 422).
- [ ] Tests updated, and `cd backend; .\.venv\Scripts\python -m pytest -q` passes (tests use the `make_client` fixture: real Postgres, throwaway schema).
- [ ] In the summary, say which principle shaped any non-obvious decision. Keep it to one line, not an essay.
