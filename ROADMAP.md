# ROADMAP.md — Delivery plan

The cross-layer delivery sequence from Blueprint v4.
- Build **one vertical slice at a time**: backend + contract + frontend integration + tests, then commit.
- Authentication comes first.
- The full approved scope stays in place, but demonstration-critical work comes first.

Legend: `[ ]` not started · `[~]` in progress · `[x]` done. Each item points back to its module ID in [ARCHITECTURE.md](ARCHITECTURE.md#3-module-map).

---

## Slice 0: Foundation
- [x] Scaffold `backend/`:
  - FastAPI app, `api/v1` router, health check
  - settings from env (`core/config.py`)
  - DB session and transaction lifecycle
  - migration tool
  - test runner
- [x] Error envelope + stable error codes; pagination envelope helper
- [x] Shared authorization helpers (`core/permissions.py`): role, ownership, entitlement, sequence
- [x] Generate and commit the OpenAPI JSON; agree the TS type-generation command with the frontend
- [x] Update `CLAUDE.md` and `README.md` with the real commands

## Slice 1: Identity (BE-01)
Frontend ↔ backend: register, login, refresh, role-based routing, tutor scope.
- [x] `users`, `sessions` tables + migration
- [x] `POST /auth/register|login|refresh|logout`, `GET/PATCH /me`, `GET/POST /users`, `PATCH /users/{id}`
- [x] Refresh rotation, HttpOnly cookie, CSRF, CORS
- **Acceptance tests**
  - [x] invalid credentials → generic 401; duplicate email → 409; role mismatch → 403
  - [x] a learner cannot self-promote (`PATCH /me` or `/users/{id}` with a role)
  - [x] refresh-token replay is rejected; an inactive user is denied
  - [x] only a super admin can create tutors

## Slice 2: Course (BE-02, BE-03, BE-04, BE-08 free path)
Create a draft → add units and resources → publish → catalogue preview → free enrolment → sequential completion.
- [x] `courses`, `course_versions`, `course_tutors`, `units`, `resources`, `tools`, `unit_tools`, `files`, `enrollments`, `unit_progress`
- [x] Course, version, unit, resource and tool endpoints; `GET /staff/courses`; `PUT /courses/{id}/tutors`
- [x] File upload → validation/quarantine → `ready`; `GET /files/{id}`; signed `GET /files/{id}/access`
- [x] `POST /versions/{id}/enroll` (free), `GET /me/enrollments`, `POST /units/{id}/complete`
- [x] Unit completion checks content only for now; required-assessment checks join in Slice 3. The `GET /versions/{id}/learners` staff views were added on 2026-12-03, in the analytics module (`tests/test_roster.py`)
- **Acceptance tests**
  - [x] standalone publishes only with exactly one unit; unique unit position per version
  - [x] unsupported resource type rejected; invalid URL rejected
  - [x] a direct request for a locked resource is denied
  - [x] a tutor cannot modify a course they are not assigned to
  - [x] foreign or unsafe file rejected; expired URL fails; no cross-learner file access
  - [x] free enrolment is idempotent; optional units never block completion

## Slice 3: Assessment (BE-05, BE-06, BE-07, BE-11)
MCQ correct-set grading, practical upload, review draft → publish, gradebook, notifications.
- [x] **Decide D1 (attempt selection) and D2 (pass-to-progress)** in [MEMORY.md](MEMORY.md) first: best attempt; must pass until attempts or the deadline run out
- [x] Assessment, revision, question and option tables; submission, answer and submission_file tables; reviews; notifications
- [x] Assessment CRUD (immutable revisions); `POST /assessments/{id}/submissions` (Idempotency-Key, revision_id); `POST /assessments/{id}/complete`
- [x] `GET /review-queue`, `PATCH /submissions/{id}/review`, `GET /submissions/{id}`
- [x] `GET /me/submissions|grades|assessments|portfolio`, notification endpoints, `POST /notifications/targeted`
- **Acceptance tests**
  - [x] the learner DTO never contains correct answers
  - [x] MCQ exact-set scoring; foreign question or option IDs rejected
  - [x] deadline and max attempts enforced; concurrent final attempt rejected; same Idempotency-Key returns the same attempt; stale revision → 409
  - [x] editing an assessment preserves original questions and historical grades
  - [x] review score outside 0–100 rejected; a draft is never visible to the learner; a duplicate publish sends no duplicate notification
  - [x] grade = equal-weight mean of graded items, `null` when there are none; pending items are shown separately
  - [x] targeted support only reaches learners on the assigned roster

## Slice 4: Payment (BE-09)
Sandbox initiation → pending → verified success; replay and amount mismatch; access per version.
- [ ] **Confirm Snippe sandbox / test-mode access** and create a key with collection scopes only (still open: the code is tested against a fake provider). D11 implemented as proposed (Sessions). See MEMORY, "Payment provider: Snippe"
- [x] `payments`, `payment_events`; `integrations/snippe/` adapter
- [x] `POST /payments`, `GET /payments/{id}`, `GET /payments`, `POST /payments/snippe/webhook`, reconciliation job
- **Acceptance tests**
  - [x] the redirect never unlocks; only a verified callback (or reconciliation) does
  - [x] amount, currency or reference mismatch → no unlock
  - [x] webhook replay → no double processing (`provider_event_id` unique)
  - [x] bad or missing signature, a timestamp over 5 min old, or a re-serialized body → rejected
  - [x] Snippe Idempotency-Key is at most 30 characters; a paid price below 500 TZS is rejected at publish
  - [x] provider timeout or outage is recoverable (pending → reconciled)
  - [x] an already-owned version → no new charge
  - [x] access stays permanent after a price edit

## Slice 5: Versioning (BE-02 editions)
Blank new edition, independent price, old grades and permanent access retained.
- [x] `POST /courses/{id}/versions` (parent lock), publish with a "new edition" notification
- **Acceptance tests**
  - [x] simultaneous version creation gives unique numbers
  - [x] the new edition is blank (nothing copied), has its own price, and must be bought separately
  - [x] old-edition learners keep access, progress and grades; archiving does not revoke entitlement
  - [x] enrolments, progress, grades and AI corpus are isolated per version (AI corpus: chunks are per version and retrieval is limited to owned versions, Slice 6)

## Slice 6: AI & analytics (BE-10, BE-12, BE-13)
Authorized retrieval, locked recommendations, real scoped metrics, portfolio and targeted support.
- [x] **Decide D4 (AI provider / vector store) and D7 (active-learner period)**: Claude + Voyage, JSON vectors in PostgreSQL for now; 30 days
- [x] `knowledge_chunks` (+ optional `conversations`); indexing worker; `POST /ai/chat`; knowledge status / reindex
- [x] `GET /recommendations`; analytics overview / version / revenue
- **Acceptance tests**
  - [x] retrieval excludes non-entitled versions and locked units; course scope narrows it
  - [x] prompt-injection attempts cannot reach other content; missing material → no answer; provider outage → 503
  - [x] recommendations use public metadata only, with no draft or archived leakage
  - [x] analytics: scope applied before aggregation, `null` on a zero denominator, mixed graded/ungraded handled, tutors get no platform revenue
  - [x] the portfolio includes ungraded practical work and nothing from other learners

---

## Cross-cutting acceptance (spec section 4)
Both developers run contract tests against the same OpenAPI and fixture data. The tests verify:
- role isolation
- free enrolment
- paid sandbox success, failure, replay and amount mismatch
- permanent access after a price edit
- a blank new edition with a separate purchase
- historical grades after an edit
- sequential locks and optional work
- deadlines and attempts
- MCQ grading
- practical review and notification
- portfolio
- analytics denominators
- signed file access
- global and course AI entitlement
- the Swahili UI

## Pilot targets
- [ ] 3 demo courses and 5 demo learners (synthetic data only)
- [ ] AI: at least **16 of 20** answers correct and grounded
- [ ] A learner can find a relevant lesson in **under 2 minutes**

## Handoff deliverables
- [ ] README with setup commands
- [ ] `backend/.env.example` (placeholders only)
- [ ] Migrations + seed data
- [ ] OpenAPI JSON + generated TS types committed
- [ ] Frontend mock fixtures
- [ ] Test commands documented
- [ ] Deployment notes
- [ ] Decisions D1–D10 recorded in MEMORY.md (D1/D2 also in the README)
