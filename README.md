# Kua Kidijitali

A Swahili-language learning platform that teaches **Tanzanian entrepreneurs digital skills**, by JSmart DigiTech.
- Learners enrol in free or paid courses, where each course edition is purchased once and owned permanently.
- They complete MCQ and practical assessments, build a portfolio, and ask an AI tutor that answers only from content they are entitled to.
- Tutors manage the courses assigned to them; a super admin manages the platform.

> **Status:** specification complete, backend not yet scaffolded. See [ROADMAP.md](ROADMAP.md).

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
├── backend/                 # FastAPI service (to be scaffolded); .env.example
├── docs/
│   ├── Kua_Kidijitali_Backend_Engineering_Blueprint.docx      # v4: current spec
│   ├── Kua_Kidijitali_Backend_Implementation_Guide_v3.docx    # v3: superseded
│   └── API_CONTRACT.md      # shared frontend/backend API contract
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

_To be completed when the backend is scaffolded (ROADMAP Slice 0)._ The planned flow:

```bash
cd backend
cp .env.example .env            # fill in local values; never commit .env
# create a virtualenv and install dependencies (tooling TBD)
alembic upgrade head            # apply migrations (planned)
uvicorn app.main:app --reload   # run the API at http://localhost:8000/api/v1 (planned)
pytest                          # run tests (planned)
```

Required environment variables are listed in [`backend/.env.example`](backend/.env.example).

## Working agreement

- The two developers jointly own integration and jointly choose libraries, hosting, the auth implementation and providers. Record each decision in [MEMORY.md](MEMORY.md).
- **The API contract changes only by agreement.** Update the OpenAPI JSON, the generated TypeScript types, the mocks, the contract tests and [docs/API_CONTRACT.md](docs/API_CONTRACT.md) together.
- Build one vertical slice at a time, test it, then commit.
- Never commit secrets or real learner data. Never invent provider credentials.
- No unapproved features in this release: no general messaging, OAuth tool integrations, AI-generated assessments or certificates.

## Decisions to document here (from the spec)
- **Attempt-selection rule** (which attempt counts toward the grade): _TBD, see MEMORY D1_
- **Pass-to-progress policy** (does failing a pass mark block progress?): _TBD, see MEMORY D2_
- **Hosting, AI provider, Snippe authentication:** _TBD, see MEMORY D3–D5_
