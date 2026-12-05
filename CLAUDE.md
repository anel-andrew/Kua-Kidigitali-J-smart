# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

**Kua Kidijitali** (by JSmart DigiTech) is a learning platform that teaches Tanzanian entrepreneurs digital skills in Swahili. Learners take free or paid courses, complete assessments, build a portfolio, and ask an AI tutor that is grounded only in content they are entitled to.

- **Stack:** Next.js (frontend) → **FastAPI** (backend, Python) → **Neon PostgreSQL 18**. The backend has adapters for **Snippe** (payments), private object storage and an AI provider.
- **Roles:**
  - `super_admin` manages everything.
  - `tutor` manages only assigned courses and their learners.
  - `learner` sees only their own records.
- **This repo:** the backend lives in `backend/` and the Next.js frontend in `frontend/` (commands and structure: [frontend/README.md](frontend/README.md)). They share the API contract in [docs/API_CONTRACT.md](docs/API_CONTRACT.md).

## Source of truth

The specs are in `docs/`:

| File | Status |
|---|---|
| `docs/Kua_Kidijitali_Backend_Engineering_Blueprint.docx` | **v4 (current).** Contains all of v3, plus the implementation inventory, API extensions and delivery sequence. |
| `docs/Kua_Kidijitali_Backend_Implementation_Guide_v3.docx` | v3 (older). Its "integration gaps" list is superseded by v4's extensions. |

The Markdown docs in this repo are derived from v4. If they conflict with the v4 .docx, the .docx wins; fix the Markdown.

The specs mark several technical defaults as *proposed* and leave some decisions to the developers. Check [MEMORY.md](MEMORY.md) for what has been decided and what is still open before choosing for yourself.

To read a .docx as text, extract it with unzip:
`unzip -p docs/<file>.docx word/document.xml | sed -e 's/<\/w:p>/\n/g' -e 's/<[^>]*>//g'`

## Status and commands

Slices 0 (Foundation), 1 (Identity, BE-01) 2 (Course: BE-02, BE-03, BE-04, BE-08 free path) 3 (Assessment: BE-05, BE-06, BE-07, BE-11) 4 (Payment: BE-09, Snippe sessions) 5 (Versioning: BE-02 editions) and 6 (AI and analytics: BE-10, BE-12, BE-13) are implemented in `backend/`: FastAPI on Python 3.12+, async SQLAlchemy 2.0, psycopg v3, Alembic, pytest and ruff. Run everything from `backend/`. On Windows, use `.venv\Scripts\python.exe` in place of `python`.

```bash
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"   # setup (Linux/macOS: .venv/bin/pip)
alembic upgrade head                                            # apply migrations (uses DATABASE_URL)
alembic check                                                   # fail if models and migrations drift
uvicorn app.main:app --reload --loop asyncio:SelectorEventLoop  # dev server at /api/v1 (docs: /api/v1/docs)
pytest                                                          # all tests (in-memory SQLite by default)
pytest tests/test_auth_acceptance.py::test_learner_cannot_self_promote   # a single test
TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@ep-example.eu-central-1.aws.neon.tech/kua_kidijitali_test?sslmode=require" pytest  # same suite on Neon PostgreSQL 18
ruff check . && ruff format --check .                           # lint + format
python scripts/export_openapi.py                                # regenerate docs/openapi.json
npx openapi-typescript@7.13.0 ../docs/openapi.json -o ../docs/api-types.d.ts   # regenerate TS types
python scripts/export_postman.py                                # regenerate docs/postman/*.json
python scripts/create_admin.py --name "..." --email ...         # first super admin (hidden password prompt)
```

Gotchas:
- **Windows and psycopg async:** psycopg cannot use the Windows default `ProactorEventLoop`, so always pass `--loop asyncio:SelectorEventLoop` to uvicorn (it is harmless elsewhere). The app refuses to start on the wrong loop. Alembic uses a sync engine and the tests pick the selector loop in `conftest.py`, so neither needs a flag.
- **SQLite is not enough:** the default test run uses SQLite. Before committing schema or query changes, also run the suite against PostgreSQL (`TEST_DATABASE_URL`) and run `alembic check`.
- **Keep the OpenAPI snapshot current:** `tests/test_foundation.py` fails if `docs/openapi.json` does not match the live app, or if `docs/postman/` does not match it. After any route or schema change, re-export OpenAPI, regenerate the TS types, then re-run `scripts/export_postman.py`.
- **Database sessions:** always depend on `DbSession` from `app/database/session.py`, never `Depends(get_db)`. Its `scope="function"` makes the commit run before the response is sent; the default scope would return a 2xx even when the commit fails.
- **Timestamps:** use `UTCDateTime` (`app/core/types.py`) for every DTO timestamp.

## Doc index

| Doc | What it holds |
|---|---|
| [README.md](README.md) | Overview, repo layout, setup |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System context, backend layers, module map (BE-01 to BE-13), data model, key workflows |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Shared frontend ↔ backend contract: conventions, shapes, enums, endpoints |
| [ROADMAP.md](ROADMAP.md) | Delivery slices, with acceptance tests and pilot targets |
| [SECURITY.md](SECURITY.md) | Security invariants that every change must keep |
| [MEMORY.md](MEMORY.md) | Decisions log, open questions, unverified facts, glossary, changelog |

## Non-negotiable rules

The detail is in [SECURITY.md](SECURITY.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

1. **Enforce role, ownership, entitlement and unit sequence on every request**, on the server. Never trust the client or a prompt.
2. **Never unlock paid content from a payment redirect.** Access comes only from a verified provider callback (or reconciliation) whose reference, amount and currency match.
3. **New course versions start blank.** They keep only the parent ID and get a generated version number. Never copy resources, assessments, tools, title, thumbnail or price.
4. **Preserve history.** Edits never break purchases, completed progress, submissions, or the assessment revisions that submissions reference. Purchased or submitted history is never hard-deleted.
5. **Never expose correct MCQ answers to learners**, and never show draft reviews to learners.
6. **AI retrieval filters by authorized versions and unlocked units *before* calling the provider.** Locked courses are recommended from public metadata only.
7. **No secrets in logs, in code, or in `NEXT_PUBLIC_*` variables.** Never invent provider credentials. Never put real learner data in the repo.
8. **No unapproved features.** This release has no general messaging, no OAuth tool integrations, and no AI-generated official assessments. (Individual module purchases and Auto-Certificate PDFs were approved on 2026-12-05.)

## Conventions

- **API:**
  - base URL `/api/v1`, JSON in snake_case
  - UUID string IDs, ISO 8601 UTC timestamps, integer TZS amounts, percentages 0–100, `null` for absent values
  - lists use `{items,total,page,page_size}`
  - errors use `{error:{code,message,field_errors}}`, with stable codes so the frontend can localize them
  - full contract: [docs/API_CONTRACT.md](docs/API_CONTRACT.md)
- **Module layout:** `backend/app/modules/<module>/` contains `router.py`, `schemas.py`, `models.py`, `service.py`, `repository.py` and `permissions.py`; split further only as complexity warrants.
  - The repository returns domain records.
  - The service applies permissions and business rules.
  - The router serializes the shared API DTO.
- **Transactions:** a multi-record mutation commits only after every invariant passes. For example, a payment success writes the entitlement and the notification in the same transaction.
- **Data:**
  - UUID primary keys, unless a composite key is specified
  - UTC timestamps
  - indexed foreign keys
  - schema changes only through migrations
- **Language:** the UI is in Swahili. Developer identifiers, codes and enums stay in English.

## How to work here

- Build **one vertical slice at a time**, in [ROADMAP.md](ROADMAP.md) order: Identity → Course → Assessment → Payment → Versioning → AI and analytics. For each slice: implement, run the tests, commit, then move on.
- **Never change the shared API contract silently.** A change needs both developers to agree, then regenerated OpenAPI JSON and TypeScript types, updated mocks and contract tests, and an updated [docs/API_CONTRACT.md](docs/API_CONTRACT.md).
- When a delegated decision is made (attempt rule, pass-to-progress, hosting, AI provider, Snippe auth, and so on), record it in [MEMORY.md](MEMORY.md) and in the README.
- **Payments use Snippe** (`api.snippe.sh`, API `2026-01-25`). The spec's "Snipe" means Snippe. The integration rules are in [MEMORY.md](MEMORY.md#payment-provider-snippe-decided-2026-12-01): TZS only, 500 TZS minimum, an Idempotency-Key of at most 30 characters, and an HMAC-SHA256 webhook check on the raw body. Use the `snippe-integration` skill when building BE-09. Sandbox access is still unconfirmed, so never invent keys or payload fields.
- Keep this file current: when the backend is scaffolded, replace the planned commands with the real ones.
