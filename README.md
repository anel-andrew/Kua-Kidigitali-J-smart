# Kua Kidijitali

A Swahili-language learning platform that teaches **Tanzanian entrepreneurs digital skills**, by JSmart DigiTech.
- Learners enrol in free or paid courses, where each course edition is purchased once and owned permanently.
- They complete MCQ and practical assessments, build a portfolio, and ask an AI tutor that answers only from content they are entitled to.
- Tutors manage the courses assigned to them; a super admin manages the platform.

> **Status:** Slices 0 (Foundation), 1 (Identity / auth) 2 (Course: catalogue, versions, content, files, free enrolment) 3 (Assessment: MCQ and practical work, review, gradebook, notifications) and 4 (Payment: Snippe hosted checkout, verified webhooks, reconciliation; tested against a fake provider until sandbox access is confirmed) are implemented in `backend/`, Slice 5 (Versioning) is covered by acceptance tests, and Slice 6 (AI tutor, recommendations, analytics) is implemented against fake AI providers until real keys are added. All six delivery slices are done; next are the pilot and handoff items in ROADMAP.md. See [ROADMAP.md](ROADMAP.md).

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (separate developer; consumes the shared API contract) |
| Backend | FastAPI (Python), in [`backend/`](backend/) |
| Database | PostgreSQL |
| Integrations | Snippe payments · private object storage · AI provider (embeddings + chat), all behind backend adapters |

## Repository layout

```
.
├── backend/                 # FastAPI service: app/, migrations/, tests/, scripts/, .env.example
├── docs/
│   ├── Kua_Kidijitali_Backend_Engineering_Blueprint.docx      # v4: current spec
│   ├── Kua_Kidijitali_Backend_Implementation_Guide_v3.docx    # v3: superseded
│   ├── API_CONTRACT.md      # shared frontend/backend API contract
│   ├── openapi.json         # generated OpenAPI schema (committed; checked by tests)
│   └── api-types.d.ts       # generated TypeScript types for the frontend
├── ARCHITECTURE.md          # system design, modules, data model, workflows
├── MEMORY.md                # decisions log, open questions, glossary
├── ROADMAP.md               # delivery slices + acceptance tests
├── SECURITY.md              # security invariants
└── CLAUDE.md                # guidance for Claude Code
```

## Documentation

| Read this | When |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Understanding the modules (BE-01 to BE-13), tables and core flows |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Building or consuming any endpoint |
| [ROADMAP.md](ROADMAP.md) | Picking up the next slice of work |
| [SECURITY.md](SECURITY.md) | Touching auth, payments, files, assessments or AI |
| [MEMORY.md](MEMORY.md) | Checking whether a decision has been made, or recording one |

## Setup

Requires Python 3.12+ and PostgreSQL.

```bash
cd backend
cp .env.example .env                       # fill in local values; never commit .env
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"      # Linux/macOS: .venv/bin/pip
alembic upgrade head                       # create the schema in DATABASE_URL
uvicorn app.main:app --reload --loop asyncio:SelectorEventLoop
                                           # API at http://localhost:8000/api/v1, docs at /api/v1/docs
pytest                                     # tests on in-memory SQLite
TEST_DATABASE_URL=postgresql+psycopg://USER@localhost:5432/kk_test pytest   # tests on PostgreSQL
ruff check . && ruff format --check .
```

- **Windows:** keep `--loop asyncio:SelectorEventLoop`, because psycopg's async driver cannot run on the default Windows event loop. The server refuses to start without it.
- **`SECRET_KEY`:** if unset in local development, a random key is generated on each start, so you are logged out on restart. Staging and production require an explicit strong key.
- **API contract artifacts:** after any API change, run `python scripts/export_openapi.py`, then `npx openapi-typescript@7.13.0 ../docs/openapi.json -o ../docs/api-types.d.ts`, and commit both [`docs/openapi.json`](docs/openapi.json) and [`docs/api-types.d.ts`](docs/api-types.d.ts).

Required environment variables are listed in [`backend/.env.example`](backend/.env.example).

## Working agreement

- The two developers jointly own integration and jointly choose libraries, hosting, the auth implementation and providers. Record each decision in [MEMORY.md](MEMORY.md).
- **The API contract changes only by agreement.** Update the OpenAPI JSON, the generated TypeScript types, the mocks, the contract tests and [docs/API_CONTRACT.md](docs/API_CONTRACT.md) together.
- Build one vertical slice at a time, test it, then commit.
- Never commit secrets or real learner data. Never invent provider credentials.
- No unapproved features in this release: no general messaging, OAuth tool integrations, AI-generated assessments or certificates.

## Decisions to document here (from the spec)
- **Attempt-selection rule** (decided 2026-12-02, MEMORY D1): the **best** graded attempt counts, so retrying never lowers a grade. The course grade is the equal-weight mean of those scores, and `null` when there are none.
- **Pass-to-progress policy** (decided 2026-12-02, MEMORY D2): a required assessment with a pass mark blocks its unit until the learner passes. It stops blocking (recorded as not passed) once the learner has no attempts left or the deadline has passed. Optional work never blocks.
- **AI provider** (decided 2026-12-02, MEMORY D4): Claude (`claude-opus-5-5`) answers from Voyage (`voyage-4`) embeddings stored in PostgreSQL. Retrieval is limited to the learner's owned versions and unlocked units.
- **Active learners** (decided 2026-12-02, MEMORY D7): a learning action in the last 30 days.
- **Hosting:** _TBD, see MEMORY D3_. **Snippe authentication:** decided, see MEMORY D5.
