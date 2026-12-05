# Kua Kidijitali

A Swahili-language learning platform that teaches **Tanzanian entrepreneurs digital skills**, by JSmart DigiTech.
- Learners enrol in free or paid courses, where each course edition is purchased once and owned permanently.
- They complete MCQ and practical assessments, build a portfolio, and ask an AI tutor that answers only from content they are entitled to.
- Tutors manage the courses assigned to them; a super admin manages the platform.

> **Status:** all six backend delivery slices are implemented in `backend/`: Foundation and Identity, Course, Assessment, Payment (Snippe), Versioning, and AI and analytics. Payments and the AI tutor are tested against fake providers until the Snippe sandbox and the Anthropic/Voyage keys are set up. Next are the pilot and handoff items in [ROADMAP.md](ROADMAP.md).

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, shadcn/ui and Tailwind, in [`frontend/`](frontend/); see [frontend/README.md](frontend/README.md) |
| Backend | FastAPI (Python 3.12+), async SQLAlchemy 2.0, psycopg 3, Alembic, in [`backend/`](backend/) |
| Database | Neon PostgreSQL 18 (`aws-eu-central-1`) |
| Integrations | Snippe payments · private file storage · Claude (answers) + Voyage (embeddings), each behind a backend adapter |

## Repository layout

```
.
├── backend/
│   ├── app/
│   │   ├── main.py              # app factory: middleware, error handlers, /api/v1 router
│   │   ├── api/v1/router.py     # mounts every module router
│   │   ├── core/                # settings, errors, auth/security, permissions, pagination, types
│   │   ├── database/            # engine + session (DbSession), base model, model registry
│   │   ├── integrations/        # adapters: snippe/ (payments), ai/ (Claude, Voyage), storage/
│   │   └── modules/             # one folder per domain: router.py, schemas.py, models.py, service.py
│   ├── migrations/              # Alembic migrations 0001-0005
│   ├── scripts/                 # export_openapi, export_postman, create_admin, seed_demo, seed_catalogue, seed_covers, reconcile_payments
│   ├── tests/                   # acceptance tests per slice (SQLite by default, PostgreSQL via env)
│   └── .env.example             # every setting, with placeholders only
├── frontend/                    # Next.js app (Swahili UI); proxies /api/v1 to the backend
├── docs/
│   ├── API_CONTRACT.md          # shared frontend/backend API contract
│   ├── openapi.json             # generated OpenAPI schema (checked by tests)
│   ├── api-types.d.ts           # generated TypeScript types for the frontend
│   ├── postman/                 # generated Postman collection + local environment
│   └── *.docx                   # specs: Blueprint v4 (current), Guide v3 (superseded)
├── ARCHITECTURE.md · MEMORY.md · ROADMAP.md · SECURITY.md · CLAUDE.md
```

## Setup

Requires Python 3.12+ and a Neon PostgreSQL 18 connection string (raw `postgresql://...` URLs from the Neon Console work directly and are normalized to `postgresql+psycopg://`).

```bash
cd backend
cp .env.example .env                       # set DATABASE_URL from Neon; never commit .env
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"      # Linux/macOS: .venv/bin/pip
alembic upgrade head                       # create the schema in DATABASE_URL
python scripts/create_admin.py --name "Jina Lako" --email admin@example.com   # first super admin
uvicorn app.main:app --reload --loop asyncio:SelectorEventLoop
                                           # API at http://localhost:8000/api/v1, docs at /api/v1/docs
```

- **Windows:** keep `--loop asyncio:SelectorEventLoop`, because psycopg's async driver cannot run on the default Windows event loop. The server refuses to start without it. Use `.venv\Scripts\python.exe` in place of `python`.
- **`SECRET_KEY`:** if unset in local development, a random key is generated on each start, so you are logged out on restart. Staging and production require an explicit strong key.
- **The first admin:** registration only creates learners, and only an admin can create tutors, so run `scripts/create_admin.py` once. It asks for the password in a hidden prompt.
- **Providers:** payments need `SNIPPE_*` and the AI tutor needs `ANTHROPIC_API_KEY` and `VOYAGE_API_KEY`. Without them those endpoints answer 503; everything else works. All settings are in [`backend/.env.example`](backend/.env.example).

### Tests and checks

```bash
pytest                                                          # all tests, in-memory SQLite
TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@ep-example.eu-central-1.aws.neon.tech/kua_kidijitali_test?sslmode=require" pytest   # same suite on Neon PostgreSQL 18
alembic check                                                   # models and migrations agree
ruff check . && ruff format --check .                           # lint and format
```

After any route or schema change, regenerate and commit the contract artifacts (tests fail if they are stale):

```bash
python scripts/export_openapi.py                                # docs/openapi.json
npx openapi-typescript@7.13.0 ../docs/openapi.json -o ../docs/api-types.d.ts
python scripts/export_postman.py                                # docs/postman/*.json
```

## Using the API

Every endpoint is under `/api/v1` and is documented interactively at `http://localhost:8000/api/v1/docs`.

- **Auth:** `POST /auth/login` returns an `access_token`. Send it as `Authorization: Bearer <token>`. The refresh token is an HttpOnly cookie; `POST /auth/refresh` also needs the `X-CSRF-Token` header copied from the `kk_csrf_token` cookie.
- **Shapes:** JSON in snake_case, UUID ids, UTC ISO 8601 times, integer TZS amounts. Lists are `{items, total, page, page_size}` with `?page=&page_size=`. Errors are `{error: {code, message, field_errors}}`, with stable `code`s the frontend translates. The full contract is in [docs/API_CONTRACT.md](docs/API_CONTRACT.md).

### Postman

1. Import [`docs/postman/kua-kidijitali.postman_collection.json`](docs/postman/kua-kidijitali.postman_collection.json) and [`docs/postman/local.postman_environment.json`](docs/postman/local.postman_environment.json), then select the **Kua Kidijitali (local)** environment.
2. In the environment, set `loginEmail` and `password` to your admin account.
3. In **02 auth**, send **Authenticate and issue access token…** (`POST /auth/login`). The token is saved to `accessToken` and used by every request.
4. Work through the folders in order. Requests that create things (course, unit, resource, assessment, submission, payment) save their IDs into collection variables, so the next requests already point at them. Change `loginEmail`/`password` and log in again to switch between admin, tutor and learner.
5. **Testing a paid course locally:** Snippe cannot reach `localhost`, so a payment stays `pending`. Set `snippeWebhookSecret` to your `SNIPPE_WEBHOOK_SECRET` and send **12 payments > Snippe event receiver…** (`POST /payments/snippe/webhook`); it signs the sample `payment.completed` event for `{{paymentId}}` like Snippe does.

### Walkthrough: one course end to end

| # | Who | Request | What happens |
|---|---|---|---|
| 1 | admin | `POST /auth/login` | Get a token |
| 2 | admin | `POST /users` with `role: tutor` | Create a tutor account |
| 3 | tutor | `POST /courses` | Creates the course and its first **draft** version (edition) |
| 4 | tutor | `POST /versions/{id}/units`, `POST /units/{id}/resources` | Add units and lessons (text, PDF, YouTube/Drive links) |
| 5 | tutor | `POST /units/{id}/assessments` | Optional MCQ, practical work or exercise |
| 6 | tutor | `POST /versions/{id}/publish` | Validated (title, price, units with content); appears in the catalogue |
| 7 | tutor | `POST /versions/{id}/knowledge-reindex` | Builds the AI tutor's index for this version |
| 8 | learner | `POST /auth/register`, then `POST /auth/login`, `GET /courses` | Sign up (returns the user, not a token), log in, and browse the catalogue |
| 9 | learner | `POST /versions/{id}/enroll` (free) or `POST /payments` (paid) | Free: immediate access. Paid: open `checkout_url`; access starts when Snippe confirms |
| 10 | learner | `GET /versions/{id}/units`, `GET /units/{id}/resources` | Units unlock in order; later units stay locked until earlier required ones are complete |
| 11 | learner | `POST /assessments/{id}/submissions` | MCQ is graded at once; practical work waits for review |
| 12 | tutor | `GET /review-queue`, `PATCH /submissions/{id}/review` | Draft privately, then publish a score and feedback, or request a revision |
| 13 | learner | `POST /units/{id}/complete`, `GET /me/grades` | Completes the unit once its required assessments are met |
| 14 | learner | `POST /ai/chat` | Answers come only from this learner's unlocked lessons |
| 15 | admin/tutor | `GET /analytics/overview`, `GET /versions/{id}/analytics` | Dashboards (tutors see only their courses; revenue is admin-only) |

## Code flow

### How a request is handled

```mermaid
flowchart LR
    C[Client] --> R["Router<br/>modules/*/router.py"]
    R --> D["Dependencies<br/>current user · DbSession · settings · provider adapters"]
    D --> S["Service<br/>modules/*/service.py<br/>role, ownership, entitlement, rules"]
    S --> M["ORM models / queries<br/>modules/*/models.py"]
    M --> DB[(PostgreSQL)]
    S --> A["Adapters<br/>integrations/snippe · ai · storage"]
    S -. AppError .-> E["Error handler<br/>core/errors.py → {error: ...}"]
    R --> O["Response DTO<br/>modules/*/schemas.py"]
```

1. The **router** validates the request with Pydantic schemas and resolves dependencies. `get_current_user` decodes the bearer token and loads an active user. `DbSession` opens one database session per request.
2. The **service** does the real work. It checks role, ownership, entitlement and unit locks on the server, then applies the business rules and reads or writes through the ORM models. Provider calls go through adapters (`integrations/`), so tests swap in fakes.
3. Problems raise `AppError(status, code, message)`. The handler in `core/errors.py` turns that into the shared error envelope.
4. `DbSession` **commits before the response is sent**, so a failed commit becomes a 500 instead of a false success. Multi-record changes (for example, payment + enrollment + notification) commit together or not at all.

### Modules

| Module (`backend/app/modules/`) | Spec | Responsibility |
|---|---|---|
| `auth` | BE-01 | Register, login, refresh rotation, CSRF, users and roles |
| `courses` | BE-02 | Courses, versions (editions), tutor assignment, catalogue, publish/archive |
| `content` | BE-03 | Units (order, required), resources, external tool links |
| `files` | BE-04 | Uploads with type sniffing and size limits, signed short-lived download links |
| `progress` | BE-08 | Enrolment, unit locks, unit completion, progress and grade on enrollments |
| `assessments` | BE-05 | MCQ/practical/exercise settings with immutable revisions |
| `submissions` | BE-06 | Attempts, MCQ grading, practical uploads/links, `/me/assessments`, portfolio |
| `grading` | BE-07 | Tutor review, review queue, gradebook; `policy.py` holds the attempt (D1) and pass-to-progress (D2) rules |
| `notifications` | BE-11 | In-app notices (deduplicated), targeted support |
| `payments` | BE-09 | Snippe checkout, signed webhook, reconciliation |
| `ai` | BE-10, BE-12 | Knowledge index, grounded tutor chat, recommendations |
| `analytics` | BE-13 | Scoped dashboards, per-version stats, revenue |

### Key flows

**Learning:** a learner owns a version through an enrollment, created by free enrolment or a confirmed payment. Units unlock in order; a unit is complete when its content is done and its required assessments are met (D2). The course grade is the mean of the best graded attempt per assessment (D1).

**Payment:**

```mermaid
sequenceDiagram
    participant L as Learner app
    participant API as Backend
    participant S as Snippe
    L->>API: POST /payments {version_id} + Idempotency-Key
    API->>API: save pending payment (price from DB)
    API->>S: create checkout session
    API-->>L: {status: pending, checkout_url}
    L->>S: pay on the hosted page (redirect back unlocks nothing)
    S->>API: POST /payments/snippe/webhook (HMAC-signed)
    API->>API: verify signature, amount, currency, dedupe event
    API->>API: payment succeeded + enrollment + notification (one transaction)
    L->>API: GET /payments/{id} → succeeded
```

If the webhook never arrives, `python scripts/reconcile_payments.py` asks Snippe for the status of pending payments.

**AI tutor:** `POST /ai/chat` first works out, on the server, which versions the learner owns and which units are unlocked. Only those lesson chunks are searched; the best matches go to Claude with an instruction to answer only from them. If nothing matches, the learner gets a fixed "not covered" answer and nothing is sent to the AI. Course staff rebuild a version's index with `POST /versions/{id}/knowledge-reindex` after editing its lessons.

### Scripts

| Script (`backend/scripts/`) | Use |
|---|---|
| `create_admin.py` | Create the first super admin |
| `export_openapi.py` | Regenerate `docs/openapi.json` |
| `export_postman.py` | Regenerate the Postman collection and environment |
| `seed_demo.py` | Local only: synthetic demo data (3 courses, 5 learners, a tutor, an admin) through the API. The demo password comes from `KK_DEMO_PASSWORD` or a generated, git-ignored `scripts/.demo-password` |
| `seed_catalogue.py` | Local only: loads real courses from the git-ignored `scripts/catalogue.local.json` (copy `catalogue.example.json`). `--publish` publishes complete ones, `--prune` deletes units not in the file |
| `seed_covers.py` | Local only: sets each course's cover photo from `scripts/assets/covers/` (credits in its `CREDITS.md`) |
| `reconcile_payments.py` | Settle pending payments whose webhook was missed (run on a schedule) |

## Documentation

| Read this | When |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Understanding the modules (BE-01 to BE-13), tables and core flows |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Building or consuming any endpoint |
| [ROADMAP.md](ROADMAP.md) | Picking up the next piece of work |
| [SECURITY.md](SECURITY.md) | Touching auth, payments, files, assessments or AI |
| [MEMORY.md](MEMORY.md) | Checking whether a decision has been made, or recording one |

## Working agreement

- The two developers jointly own integration and jointly choose libraries, hosting, the auth implementation and providers. Record each decision in [MEMORY.md](MEMORY.md).
- **The API contract changes only by agreement.** Update the OpenAPI JSON, the generated TypeScript types, the Postman collection, the mocks, the contract tests and [docs/API_CONTRACT.md](docs/API_CONTRACT.md) together.
- Build one vertical slice at a time, test it, then commit.
- Never commit secrets or real learner data. Never invent provider credentials.
- No unapproved features in this release: no general messaging, OAuth tool integrations, AI-generated assessments or certificates.

## Decisions to document here (from the spec)
- **Attempt-selection rule** (decided 2026-12-02, MEMORY D1): the **best** graded attempt counts, so retrying never lowers a grade. The course grade is the equal-weight mean of those scores, and `null` when there are none.
- **Pass-to-progress policy** (decided 2026-12-02, MEMORY D2): a required assessment with a pass mark blocks its unit until the learner passes. It stops blocking (recorded as not passed) once the learner has no attempts left or the deadline has passed. Optional work never blocks.
- **AI provider** (decided 2026-12-02, MEMORY D4): Claude (`claude-opus-5-5`) answers from Voyage (`voyage-4`) embeddings stored in PostgreSQL. Retrieval is limited to the learner's owned versions and unlocked units.
- **Active learners** (decided 2026-12-02, MEMORY D7): a learning action in the last 30 days.
- **Hosting (MEMORY D3):** Database on **Neon PostgreSQL 18** (`aws-eu-central-1`); app compute target _TBD_. **Snippe authentication:** decided, see MEMORY D5.
