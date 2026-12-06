# ARCHITECTURE.md

The backend architecture of Kua Kidijitali, derived from *Backend Engineering Blueprint v4*.
- Field definitions are a **proposed** relational design. The ORM is not mandated.
- File and function names are **proposed** references; the API semantics are binding.
- For the API surface, see [docs/API_CONTRACT.md](docs/API_CONTRACT.md). For invariants, see [SECURITY.md](SECURITY.md).

## 1. System context

```mermaid
flowchart LR
    U["Learner / Tutor / Super admin (browser)"] --> FE[Next.js frontend]
    FE -- "HTTPS /api/v1 (Bearer + refresh cookie)" --> API[FastAPI backend]
    API --> DB[(PostgreSQL)]
    API --> SNIPPE[Snippe payments adapter]
    API --> STORE[Private object storage adapter]
    API --> AI["AI provider adapter (embeddings + chat)"]
    SNIPPE -. "webhook / callback" .-> API
    API --> W["Workers: file scan, AI indexing, notifications, reconciliation"]
    W --> DB
    W --> STORE
    W --> AI
```

- The frontend never talks to Snippe, storage or the AI provider directly, and never holds secrets.
- File downloads go through short-lived signed URLs issued by the backend.
- Provider adapters keep the backend's HTTP shape stable, so a provider can be swapped without a contract change.

## 2. Backend layout

Proposed layout, from the v4 implementation inventory:

```
backend/
  .env.example                 # placeholders only
  app/
    main.py                    # FastAPI bootstrap, middleware, health checks
    api/v1/router.py           # mounts the module routers under /api/v1
    core/
      config.py                # environment settings
      security.py              # hashing, tokens, sessions
      permissions.py           # shared authorization helpers (role / ownership / entitlement)
    database/
      session.py               # connection pool, transaction lifecycle
      base.py                  # declarative base / metadata
    modules/<module>/          # router.py, schemas.py, models.py, service.py, repository.py, permissions.py
    integrations/
      snippe/                   # payment adapter
      ai/                      # embeddings + chat adapter
      storage/                 # private object storage adapter
    workers/                   # durable background jobs
  migrations/                  # schema migrations
  tests/                       # unit + integration + contract tests
```

### Layer responsibilities

| Layer | Does | Does not |
|---|---|---|
| `router.py` | Parses and validates the request schema, resolves the actor, calls the service, serializes the shared API DTO, maps errors to the error envelope | Business rules, SQL |
| `service.py` | Permissions (role, ownership, entitlement, sequence), business rules, transaction boundaries, enqueueing jobs and notifications | HTTP concerns |
| `repository.py` | Queries that return domain records; row locks when the service asks for them | Authorization decisions |
| `integrations/*` | Talks to the provider; normalizes provider errors into typed results | Leaking provider shapes into the API |

The rule: **a mutation commits only after every invariant passes.** Operations return a typed result or a normalized error, and never fabricate success.

## 3. Module map

| ID | Module | Path | Tables | Service functions (proposed) | Key invariants / tests |
|---|---|---|---|---|---|
| BE-01 | Auth & roles | `modules/auth` | users, sessions | `register_learner`, `authenticate`, `refresh_session`, `revoke_session`, `require_role`, `create_tutor` | Normalized email; generic 401; 409 duplicate; rotated refresh tokens (test replay); a learner cannot self-promote; active user checked on every request |
| BE-02 | Courses & versioning | `modules/courses` | courses, course_versions, course_tutors | `create_course`, `create_version`, `update_version`, `publish_version`, `archive_version`, `assign_tutors` | Version number allocated under a parent lock, `unique(course_id, version_number)`; blank draft; paid price >= 500 TZS (Snippe minimum), free price = 0; archive hides a version from the catalogue but does not revoke entitlement; tutors cannot touch courses they are not assigned to |
| BE-03 | Units & resources | `modules/content` | units, resources, tools, unit_tools | `create_unit`, `reorder_units`, `save_resource`, `list_resources`, `attach_tools` | Standalone = exactly 1 unit at publish; `unique(version_id, position)`; resource-type discriminator; validated URLs; entitlement + sequence checked before any resource read; no cross-version IDs; no destructive delete of referenced history |
| BE-04 | Files | `modules/files` | files | `upload_file`, `validate_file`, `issue_access_url`, `cleanup_orphan` | Bounded streaming upload; real MIME sniffing; quarantine until ready; private bucket; access authorized by the owning resource or submission; short-lived URL; no cross-user access |
| BE-05 | Assessment config | `modules/assessments` | assessments, assessment_revisions, questions, options | `create_assessment`, `validate_settings`, `revise_assessment`, `get_assessment` | Pass mark 0–100; max attempts > 0; MCQ points > 0 with valid correct options; each published change creates an immutable revision; learner DTO has no correct flags |
| BE-06 | Submissions & auto-grading | `modules/submissions` | submissions, answers, submission_files | `submit_attempt`, `grade_mcq`, `store_practical`, `complete_exercise` | Locked attempt counter; entitlement, unlocked unit, deadline and remaining attempts checked in the transaction; `unique(assessment_id, learner_id, attempt)`; Idempotency-Key replay returns the original attempt; foreign question/option/file IDs rejected; stale `revision_id` → 409 |
| BE-07 | Review & feedback | `modules/grading` | reviews, submissions | `save_review_draft`, `publish_review`, `request_revision`, `recompute_grade` | Tutor scope; drafts are private; publishing score + feedback + notification is atomic; score 0–100; a repeat publish creates no duplicate notification |
| BE-08 | Enrolment & progress | `modules/progress` | enrollments, unit_progress | `enroll_free`, `grant_paid_entitlement`, `get_unit_locks`, `complete_unit`, `recompute_completion` | `unique(version_id, learner_id)`; free enrol is idempotent; paid access only after verified payment; locks come from previous required units; optional work never blocks; completion survives edits; grade is `null` when nothing is graded |
| BE-09 | Snippe payments | `modules/payments` | payments, payment_events | `initiate_payment`, `verify_snippe_event`, `apply_confirmation`, `reconcile_pending` | Price read from the DB; pending row stored before the provider call; unique learner + idempotency key; callback authenticated per the real docs; reference/amount/currency verified; `unique(provider_event_id)` makes replays safe; never unlock from a redirect; no new charge if the version is already owned |
| BE-10 | Analytics | `modules/analytics` | (reads) enrollments, submissions, users, course_versions, payments | `overview`, `version_analytics`, `learner_detail`, `revenue` | Scope applied *before* aggregation; distinct learners vs enrolments vs parent courses; `null` on a zero denominator; ungraded work excluded; question stats per revision; revenue counts verified success only; tutors cannot see platform revenue |
| BE-11 | Notifications & support | `modules/notifications` | notifications | `enqueue_notice`, `list_notices`, `mark_read`, `send_targeted` | Triggers: published feedback, revision request, verified access, configured tutor review alert, new version; dedupe key; targeted support only to the assigned roster; users read only their own notifications; no general messaging |
| BE-12 | Recommendations & portfolio | `modules/recommendations` | (reads) users, course_versions, submissions | `recommend_courses`, `list_portfolio` | Ranked by interest/tag overlap, with the full catalogue still available; archived and draft versions excluded; no protected content; empty interests fall back to the catalogue; the portfolio holds the learner's own practical work, including ungraded work |
| BE-13 | AI ingestion & retrieval | `modules/ai` | knowledge_chunks, conversations (optional) | `index_resource`, `resolve_allowed_versions`, `retrieve_chunks`, `answer_chat`, `reindex_version` | Corpus per version; filter by authorized versions and unlocked units **before** retrieval; course scope narrows the filter; answers cite source IDs; locked courses recommended from public metadata only; stale chunks discarded; provider outage → 503; no answer without support; tested against prompt injection |

## 4. Data model

Global rules:
- UUID primary keys, unless a composite key is specified
- UTC `timestamptz`
- every FK indexed
- migrations for all schema changes
- explicit transaction boundaries
- **restrict destructive deletion** of purchased or submitted history

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o{ enrollments : "learns via"
    users ||--o{ submissions : makes
    users ||--o{ payments : pays
    users ||--o{ notifications : receives
    users ||--o{ files : owns
    courses ||--o{ course_versions : "has editions"
    courses ||--o{ course_tutors : "assigned"
    users ||--o{ course_tutors : "tutors"
    course_versions ||--o{ units : contains
    course_versions ||--o{ enrollments : entitles
    course_versions ||--o{ payments : "sold as"
    course_versions ||--o{ knowledge_chunks : "AI corpus"
    units ||--o{ resources : holds
    units ||--o{ assessments : holds
    units ||--o{ unit_tools : uses
    tools ||--o{ unit_tools : "attached to"
    assessments ||--o{ assessment_revisions : "revised as"
    assessments ||--o{ submissions : receives
    assessment_revisions ||--o{ questions : has
    questions ||--o{ options : has
    submissions ||--o{ answers : has
    submissions ||--o{ reviews : "reviewed by"
    submissions ||--o{ submission_files : attaches
    files ||--o{ submission_files : "used in"
    enrollments ||--o{ unit_progress : tracks
    payments ||--o{ payment_events : "provider events"
```

### Tables

| Table | Fields | Constraints / notes |
|---|---|---|
| `users` | id, name, email, password_hash, role enum(`super_admin`,`tutor`,`learner`), active bool, interests text[] | `email` unique, stored normalized; hash never returned |
| `sessions` | id, user_id FK, token_hash, expires_at, revoked_at | Refresh sessions; rotated on refresh |
| `courses` | id, created_by FK | Parent of versions |
| `course_versions` | id, course_id FK, version_number int, title, description, thumbnail_file_id FK, tags text[], structure enum(`standalone`,`modular`), access_type enum(`free`,`paid`), price_tzs bigint, status enum(`draft`,`published`,`archived`), release_notes, published_at | `unique(course_id, version_number)`; paid → price >= 500 (Snippe minimum), free → price = 0 |
| `course_tutors` | course_id FK, tutor_id FK | PK(course_id, tutor_id) |
| `units` | id, version_id FK, title, position int, required bool | `unique(version_id, position)` |
| `resources` | id, unit_id FK, type enum(`pdf`,`video_upload`,`youtube`,`drive`,`text`), title, file_id FK null, url, text, transcript | Fields required per type |
| `tools` | id, name, url | |
| `unit_tools` | unit_id FK, tool_id FK | PK(unit_id, tool_id) |
| `files` | id, owner_id FK, object_key, name, mime_type, size_bytes bigint, purpose, status enum(`pending`,`ready`,`failed`), created_at | `object_key` unique; private storage |
| `assessments` | id, unit_id FK, current_revision_id FK | |
| `assessment_revisions` | id, assessment_id FK, type enum(`mcq`,`practical`,`exercise`), title, instructions, required, graded, review_required, notify_tutor bools, pass_mark numeric null, deadline timestamptz null, max_attempts int | Immutable once referenced by a submission; pass_mark 0–100; max_attempts > 0 |
| `questions` | id, revision_id FK, text, position, points numeric | points > 0 |
| `options` | id, question_id FK, text, correct bool | `correct` is visible to authorized staff only |
| `submissions` | id, assessment_id FK, revision_id FK, learner_id FK, attempt int, status enum, score_percent numeric null, feedback text, links text[], submitted_at | `unique(assessment_id, learner_id, attempt)`; status ∈ `submitted`,`awaiting_review`,`graded`,`stored_ungraded`,`revision_requested` |
| `answers` | submission_id FK, question_id FK, selected_option_ids UUID[] | |
| `submission_files` | submission_id FK, file_id FK | |
| `reviews` | id, submission_id FK, tutor_id FK, score_percent numeric null, feedback, state enum (draft / published / revision requested), published_at | score 0–100 |
| `enrollments` | id, version_id FK, learner_id FK, status enum(`active`,`completed`), enrolled_at, completed_at | `unique(version_id, learner_id)` |
| `unit_progress` | enrollment_id FK, unit_id FK, completed_at | PK(enrollment_id, unit_id) |
| `payments` | id, learner_id FK, version_id FK, amount_tzs bigint, currency char(3), provider, provider_reference null, status enum(`pending`,`succeeded`,`failed`,`cancelled`), idempotency_key, checkout_url, created_at, confirmed_at | `provider_reference` unique (nullable); unique(learner_id, idempotency_key) |
| `payment_events` | id, provider_event_id, payment_id FK, received_at, processing_status | `provider_event_id` unique (replay guard) |
| `notifications` | id, user_id FK, type, title, message, target_path, read_at, created_at, dedupe_key null | Dedupe on event notifications |
| `knowledge_chunks` | id, version_id FK, unit_id FK, resource_id FK, revision marker, text, embedding *or* external vector ref, status | Per-version corpus; stale chunks discarded |
| `conversations` *(optional)* | id, user_id FK, version_id null, created_at | Only if chat is persisted |

**Analytics:** no dedicated tables at first. Use scoped joins and aggregates, with indexes on `version_id`, `learner_id`, `assessment_id`, `status` and `created_at`.

## 5. Key workflows

### 5.1 Create a new version (edition)
1. The actor must be a super admin or a tutor assigned to the course.
2. Lock the parent `courses` row (`SELECT … FOR UPDATE`), then allocate `max(version_number) + 1`.
3. Insert a **blank** draft with the parent ID and version number only. Copy nothing.
4. To publish:
   - check structure (standalone = 1 unit), price rules, resources and assessment settings
   - set `published`
   - enqueue a "new edition" notification to prior learners in the same transaction
5. Prior editions stay accessible to their enrolled learners. Archiving removes a version from the catalogue only.

### 5.2 Paid enrolment (Snippe)

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as FastAPI
    participant DB as PostgreSQL
    participant SN as Snippe
    FE->>API: POST /payments {version_id} + Idempotency-Key
    API->>DB: read price from DB, reject if already owned
    API->>DB: insert payment (pending)
    API->>SN: create session or payment (Bearer key, Idempotency-Key of 30 chars or fewer)
    SN-->>API: reference, checkout_url
    API-->>FE: Payment {status: pending, checkout_url}
    FE->>SN: user pays (redirect back does NOT unlock)
    SN->>API: POST /payments/snippe/webhook
    API->>API: verify HMAC-SHA256 on the raw body + timestamp under 5 min
    API->>DB: insert payment_event (unique provider_event_id)
    API->>DB: verify reference, amount, currency, success
    API->>DB: TX: payment succeeded + enrollment + notification
    FE->>API: GET /payments/{id} (poll) returns succeeded
```

- The webhook handler acknowledges with 2xx within 30 s, then processes asynchronously. Snippe retries a failed delivery at 3/6/12/24 min and stops after 5 attempts.
- `reconcile_pending` polls `GET /v1/payments/{reference}` for stuck pending payments. Snippe payments expire after 4 hours.
- Snippe protocol details (TZS only, 500 TZS minimum, rate limits): [MEMORY.md](MEMORY.md#payment-provider-snippe-decided-2026-12-01).
- Must be tested: amount mismatch, replay, timeout or outage, and an already-owned version.

### 5.3 Submit an attempt
1. Begin a transaction and lock the learner's attempt counter for the assessment.
2. Check, in order:
   - entitlement
   - the unit is unlocked
   - the deadline has not passed
   - attempts remain
   - `revision_id` is current (otherwise 409)
3. If the Idempotency-Key was already used, return the original attempt.
4. Grade by type:
   - **MCQ:** validate every question and option ID against the revision; a question earns its points only if the selected set equals the correct set; `score = earned / total × 100`.
   - **Practical:** validate that the file IDs are the learner's own and `ready`, and store the links. Status becomes `awaiting_review` (if review is required) or `stored_ungraded`.
   - **Exercise:** `POST /assessments/{id}/complete` records completion with no submission.
5. Recompute progress and grade, then commit.

### 5.4 Review
- A draft review is saved separately and is never visible to the learner.
- Publish, atomically:
  - the score and feedback
  - the submission status
  - the notification (deduped)
  - a recompute of the grade, by the attempt-selection rule (MEMORY D1)
- `request_revision` records the request, sets `revision_requested`, and notifies the learner.

### 5.5 Locks & completion
- Unit *n* is unlocked when every **required** unit before it is complete.
- A unit completes when its required content is done and its required assessments are satisfied, under the pass-to-progress policy (MEMORY D2).
- An enrolment completes when all required units are complete. Completion is kept even if the version is edited later.

### 5.6 AI chat
1. `resolve_allowed_versions(actor, scope)`: the versions the actor is entitled to, narrowed to `version_id` if the chat is course-scoped.
2. Filter chunks to those versions **and** to units the actor has unlocked. This happens in the query, not in the prompt.
3. Retrieve, generate a grounded answer, and return `sources[]` (version, unit, resource, title).
4. Recommendations for locked courses use public metadata only.
5. If nothing relevant is found, return no answer rather than a guess. A provider outage returns 503.
6. Indexing:
   - extract PDF, text and transcripts, chunk them, and embed them through the adapter
   - track a revision marker per resource, and discard stale chunks on edit
   - `knowledge-status` and `knowledge-reindex` expose the corpus state

## 6. Cross-cutting concerns

- **Errors:** one error envelope, with stable codes for localization. Status codes are 400, 401, 403, 404, 409, 422, 429 and 503.
- **Authorization:** check role, ownership, entitlement and sequence on every request, before any mutation.
- **Idempotency:** the `Idempotency-Key` header on `POST /payments` and `POST /assessments/{id}/submissions`. Webhook replay is guarded by `provider_event_id`.
- **Concurrency:** row locks for version-number allocation and the attempt counter. Unique constraints are the last line of defence.
- **Files:** `pending → ready | failed`. Files are usable only when `ready`. The frontend polls `GET /files/{id}`. Storage sits behind the `ObjectStorage` interface; `LocalDiskStorage` (dev/test) and `S3Storage` (Neon Object Storage, production on Vercel; `VercelBlobStorage` is an alternative) all serve private files only via signed, expiring `/files/{id}/content` links (MEMORY D13).
- **Notifications:** created in the same transaction as the event that triggers them, deduped by `dedupe_key`, and retried on failure.
- **Logging:** no secrets, tokens, password hashes or raw private learner content.
- **OpenAPI:** generated from FastAPI. The OpenAPI JSON and the generated TypeScript types are committed to the repo.
