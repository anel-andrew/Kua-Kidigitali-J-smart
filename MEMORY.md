# MEMORY.md — Project memory & decision log

The project's long-lived memory: who owns what, what has been decided, what is still open, and what has not been verified. Read it before making a decision the specs leave to the developers. Update it when a decision is made.

> Source specs: `docs/Kua_Kidijitali_Backend_Engineering_Blueprint.docx` (v4, current) and `docs/Kua_Kidijitali_Backend_Implementation_Guide_v3.docx` (v3, superseded).

---

## Team & ownership

| Person | Role |
|---|---|
| Casto | Backend developer (FastAPI / PostgreSQL); author of the backend specs |
| Bryan | Second developer, presumably the frontend (Next.js); jointly owns integration with Casto |
| Product lead | Approves product behaviour; **no coding tasks are assigned to them** |

- The two developers jointly choose libraries, hosting, the auth implementation and the AI provider.
- Engineering choices need no founder sign-off.

---

## Settled decisions (from the specs: change only with agreement)

### Product rules
- **Roles:** `super_admin`, `tutor`, `learner`. The admin creates tutors; self-registration creates learners only.
- **Course structure:**
  - A *standalone* course has exactly one unit, with no visible modules.
  - A *modular* course has ordered units that unlock sequentially.
- **Completion** depends on required content and required assessments only. Optional activities never block it.
- **Assessments are configured by the tutor:**
  - whether an assessment exists at all
  - an optional pass mark (0–100)
  - an optional deadline
  - max attempts (a positive number)
- **Assessment types:**
  - **MCQ:** manually authored and auto-graded.
  - **Practical:** a file or link submission, with optional tutor review.
  - **Exercise:** optional, with no submission.
  - **Portfolio:** ungraded.
- **MCQ scoring:** a question earns its points only if the selected option set exactly equals the correct set. Score = earned points / total points × 100.
- **Course grade:** the equal-weight mean of graded assessment percentages.
  - Ungraded and pending items are excluded, and pending ones are shown separately.
  - The grade is `null` when there is nothing to average.
- **Enrolment and access:**
  - Free enrolment is immediate.
  - Paid access requires a **verified** Snippe payment.
  - Access is **one-time and permanent per version**.
- **Editing a version** preserves purchases, completed progress and historical assessment records.
- **New version (edition):**
  - It starts **blank**: parent ID plus a generated version number, nothing else.
  - Every resource, assessment, tool, the title, the thumbnail and the price must be re-added manually.
  - It has its own enrolments, progress, grades and AI corpus.
  - Older editions stay accessible to the people who bought them.
- **Content types:**
  - PDF
  - uploaded video
  - YouTube or Google Drive link
  - text or transcript
  - external tool links (Canva, Adobe, Office, Google Workspace)
- **AI:**
  - available globally and per course
  - grounded only in content the learner is entitled to
  - locked courses are recommended from public metadata only
- **Out of scope for this release:**
  - general messaging
  - OAuth tool integrations
  - AI-generated official assessments (ungraded in-chat KUA AI practice quizzes are allowed)

### Branding
- The UI is in Swahili. Developer identifiers stay in English.
- The primary colours are blue and white. Navy, near-black and blue-purple accents are allowed.
- **Proposed** tokens (not official sampled values): `#0866D9`, `#FFFFFF`, `#182578`, `#111827`, `#4338CA`, `#EFF6FF`.
- The supplied JSmart DigiTech logo variants must keep their proportions. Prefer SVG or a transparent PNG.
- Use accessible contrast, and pair every status colour with status text.

### Technical baseline (proposed defaults, adjustable jointly)
- Next.js → FastAPI → PostgreSQL. FastAPI uses adapters for Snippe, private object storage and the AI provider.
- **Auth transport:**
  - a short-lived Bearer access token, held in frontend memory
  - a revocable refresh token in a secure HttpOnly cookie
  - CSRF protection on cookie-authenticated actions
- **API conventions:** see `docs/API_CONTRACT.md`.

---

## Open decisions (delegated to developers: record the outcome here)

| # | Decision | Notes / default | Status |
|---|---|---|---|
| D1 | **Attempt-selection rule:** which attempt counts toward the grade (latest, best, first?) | **Best attempt:** the highest graded score counts, so a retry never lowers a grade. Only attempts against a graded revision count. An attempt returned with a revision request does not use up an attempt. Code: `app/modules/grading/policy.py` | Decided (2026-12-02) |
| D2 | **Pass-to-progress policy:** does failing a pass mark block unit completion? | **Must pass, until the learner can no longer submit.** A required assessment with a pass mark blocks completing its unit until the best score reaches the mark. Without a pass mark, any non-returned attempt (exercises: completion) meets it. It stops blocking, recorded as not passed, once every attempt is used **or the deadline has passed**, and no attempt is still awaiting review. Optional assessments never block. Code: `app/modules/grading/policy.py` | Decided (2026-12-02) |
| D3 | Hosting / deployment target | **Database:** Neon PostgreSQL 18 (`aws-eu-central-1`, project `kua-kidijitali`). App / frontend compute target still open | Partially decided (2026-12-05) |
| D4 | AI provider, embedding model, vector store (pgvector vs external) | **OpenRouter** open-source models by default (`AI_PROVIDER=openrouter`, `google/gemma-4-31b-it:free` for chat, falling back once to `openrouter/free` because free models are retired without notice, + `baai/bge-m3` embeddings, which are paid at about $0.01 per million tokens), with **Anthropic Claude + Voyage** kept as optional fallback (`AI_PROVIDER=anthropic`). Vectors are stored as JSON arrays in PostgreSQL (`knowledge_chunks`); Neon PostgreSQL 18 has `pgvector 0.8.7` ready when needed. Adapters: `app/integrations/ai/providers.py` | Decided (2026-12-05) |
| D5 | Snippe authentication and webhook signature scheme | Bearer `snp_…` API key; HMAC-SHA256 webhook signature (see "Payment provider: Snippe" below) | Decided (2026-12-01) |
| D6 | Auth library / password hash algorithm | Argon2id (`pwdlib[argon2]`), HS256 JWT access tokens (`PyJWT`), SHA-256 hashed refresh sessions (`kk_refresh_token` HttpOnly cookie), double-submit CSRF (`kk_csrf_token` cookie + `X-CSRF-Token` header), SQLAlchemy 2.0 async + `psycopg` v3 + Alembic | Decided (2026-12-01) |
| D7 | Definition of the "active learners" period for analytics | A learner with a learning action (enrolment, unit completion or submission) in the **last 30 days** (`ACTIVE_LEARNER_DAYS`). `from`/`to` on `GET /analytics/overview` replace the window | Decided (2026-12-02) |
| D8 | Catalogue default for older editions | Proposed: catalogue shows the latest published edition; older ones appear in My Courses; prior learners are notified | Proposed |
| D9 | Background job runner for `workers/` (file scanning, AI indexing, notifications) | Not specified | Open |
| D10 | Malware scanning approach for uploads ("scan or quarantine") | Interim (2026-12-01): size limits + type allow-list checked against real content (magic bytes); a no-op `FileScanner` hook in `app/modules/files/service.py` marks files `failed` once a real scanner is plugged in | Open (interim in place) |
| D11 | Snippe **Sessions** (hosted checkout) vs **Payments** API (own UI, one channel per call) | Proposed: Sessions, because the contract already returns a `checkout_url` and Snippe then handles the method choice (M-Pesa, Airtel, card, QR). **Implemented this way in Slice 4 (2026-12-02)** behind the `PaymentProvider` interface (`app/integrations/snippe/client.py`), so switching to the Payments API changes only the adapter | Implemented as proposed; confirm |
| D12 | Who may create courses (`POST /courses`) | super_admin **and** tutors; a tutor who creates a course is auto-assigned to it, and the admin can reassign with `PUT /courses/{id}/tutors` | Decided (2026-12-01) |
| D13 | File storage backend | Interim: `LocalDiskStorage` behind the `ObjectStorage` interface (`app/integrations/storage/local.py`), serving private files only through signed, short-lived `/files/{id}/content` links. Production on Vercel: `S3Storage` (`app/integrations/storage/s3.py`, `STORAGE_BACKEND=s3`) keeps objects in a Neon Object Storage bucket (S3-compatible, same Neon project as the database) and serves them through the same signed links, with a throwaway `/tmp` cache. Alternative kept in the code: `VercelBlobStorage` (`app/integrations/storage/vercel_blob.py`, `STORAGE_BACKEND=vercel_blob`) keeps objects in a private Vercel Blob store and serves them through the same signed links, with a throwaway `/tmp` cache. Vercel functions cap request bodies at about 4.5 MB, so larger uploads need direct-to-store uploads later | Decided: local for dev/test, Neon Object Storage in production |
| D14 | Video lesson hosting & non-YouTube courses | Video lessons come from **YouTube links** (`type="youtube"`, supporting `youtube.com`, `youtu.be`, `youtube-nocookie.com`); raw video file uploads (`video_upload` / MP4 / WebM) are disabled (`resource` uploads accept PDF up to 50 MB). Courses and units without YouTube links publish cleanly with PDF, text, Drive, or assessments alone | Decided (2026-12-05) |
| D15 | Individual module purchases vs Full Bundle | Units carry optional `price_tzs` (>= 500 TZS). `POST /payments` accepts optional `unit_id` (null = Full Bundle, set = Individual Module). Verified Snippe success grants a `unit_entitlements` row for that module without unlocking other modules; `GET /me/unit-entitlements` lists purchased modules | Decided (2026-12-05) |
| D16 | Auto-Certificate PDF generator | Reaching 100% completion on a full-course enrollment automatically issues a `certificates` record (`KK-YYYY-XXXXXXXX`) in the same transaction. `GET /me/certificates`, `GET /certificates/{id}/download` (ReportLab PDF), and public `GET /certificates/verify/{certificate_code}` | Decided (2026-12-05) |

When one of these is decided, change Status to `Decided (YYYY-MM-DD)`, add the outcome, and add a line to the Changelog. Decisions D1 and D2 also go in the README.

---

## Payment provider: Snippe (decided 2026-12-01)

The spec says "Snipe". The provider is **Snippe** (`https://api.snippe.sh`), a Tanzanian payments API for M-Pesa, Airtel Money, Mixx by Yas, Halotel, cards and QR. Canonical docs: `https://snippe.sh/docs/2026-01-25`.

| Topic | What the integration must do |
|---|---|
| API version | `2026-01-25` |
| Auth | `Authorization: Bearer snp_…` (`SNIPPE_API_KEY`). Give the key only the `collection:read` and `collection:create` scopes, since we never pay out |
| Endpoints | Sessions (hosted checkout) `/api/v1/sessions`; Payments `/v1/payments`; status / reconciliation `GET /v1/payments/{reference}` |
| Currency and amounts | **TZS only**, integer amounts. **Minimum 500 TZS**, so a paid version must have `price_tzs >= 500` |
| Idempotency | `Idempotency-Key` must be **at most 30 characters** (a longer key causes the cryptic `PAY_001` error). Derive it on the server, e.g. base64url of the payment UUID's 16 bytes, which is 22 characters. Never forward the client's key. Same key + same body returns the cached response for 24h; same key + different body returns 422 |
| Webhook signature | `X-Webhook-Signature` = hex(HMAC-SHA256(`SNIPPE_WEBHOOK_SECRET`, `"{X-Webhook-Timestamp}.{raw_body}"`)) |
| Webhook checks | Compare signatures in constant time; verify against the **raw** body; reject a timestamp older than 5 minutes; dedupe on the event `id`; the webhook secret is separate from the API key |
| Webhook payload | `data.amount` is an object `{value, currency}`, not an integer. Route on the verified payload's `type` (e.g. `payment.completed` / `payment.failed`), not on the `X-Webhook-Event` header |
| Webhook delivery | Respond 2xx within 30 s and process asynchronously. Retries come at 3 → 6 → 12 → 24 min and stop after 5 attempts, so reconciliation by polling is still needed |
| Limits | 60 requests/min (read the `X-Ratelimit-*` headers and back off on 429). Webhook and redirect URLs must be HTTPS and at most 500 characters. Payments expire after 4 hours |

## Unverified facts / risks

- **Snippe sandbox / test-mode access** has not been confirmed: whether test keys exist and how test payments are simulated. Confirm in the Snippe Dashboard before the payment slice. Never invent credentials or payload fields.
- **Snippe session webhooks (unverified):**
  - The docs list `payment.*` events, but they don't say whether a payment made through a hosted session echoes the session's `metadata` in `data.metadata`.
  - The handler finds the payment by `metadata.payment_id` first, then by `data.reference`.
  - Check this against a real sandbox event. If the metadata is not echoed, reconciliation (`scripts/reconcile_payments.py`) still settles the payment via `GET /api/v1/sessions/{reference}`.
- The brand HEX values and typography are provisional.
- The pilot needs demo content: 3 demo courses and 5 learners. It must not use real learner data.

---

## Glossary

| Term | Meaning |
|---|---|
| Course | Parent record that groups versions; owns the tutor assignments |
| Version / edition | A purchasable, independently enrolled snapshot of a course (`course_versions`). Has its own price, units, enrolments, grades and AI corpus |
| Unit | An ordered content block in a version. A standalone course has exactly one |
| Resource | A content item in a unit: `pdf`, `video_upload`, `youtube`, `drive` or `text` |
| Tool | An external tool link (Canva, Adobe…), attached to units N:M |
| Assessment / revision | An assessment points to its current immutable revision. Submissions reference the revision they answered |
| Entitlement | A learner's right to a version: an enrolment created by a free enrol or a verified payment |
| Lock | A unit is locked until the previous required units are complete |
| Portfolio | A learner's own practical submissions, regardless of grade |
| Review | A tutor's draft or published score and feedback on a submission |

---

## Changelog

- **2026-12-01**: Repository docs bootstrapped from Blueprint v4. Created CLAUDE.md, MEMORY.md, ARCHITECTURE.md, ROADMAP.md, SECURITY.md, docs/API_CONTRACT.md and backend/.env.example. No code scaffolded yet.
- **2026-12-01**: The payment provider is **Snippe** (the spec spelled it "Snipe"). Renamed the webhook route to `POST /payments/snippe/webhook`; it is provider-facing only, so no frontend impact. Renamed the env vars to `SNIPPE_API_KEY` / `SNIPPE_WEBHOOK_SECRET` and the adapter to `integrations/snippe/`. D5 decided; D11 added.
- **2026-12-01**: Implemented Slice 0 (Foundation) and Slice 1 (Identity `BE-01`) in `backend/`. Decided D6 (Argon2id via `pwdlib`, `PyJWT`, SHA-256 refresh sessions + double-submit CSRF, async SQLAlchemy 2.0 + `psycopg` v3 + Alembic). Committed `docs/openapi.json` and `docs/api-types.d.ts` (`npx openapi-typescript`). Added optional `password` to `POST /users` for admin-provisioned initial credentials while keeping `{name, email, role}` valid.
- **2026-12-01**: Code review of Slices 0-1, fixed and verified on SQLite **and** PostgreSQL 18:
  - DB commits now run before the response is sent (`DbSession`, `scope="function"`). Before, a failed commit still returned 2xx.
  - The API now runs on Windows: psycopg async needs `--loop asyncio:SelectorEventLoop`, and the app fails fast without it. Alembic switched to a sync engine; the tests use the selector loop.
  - Migration 0001 no longer creates duplicate unique indexes, and `alembic check` is clean.
  - Timestamps are always UTC: the Postgres session timezone is UTC and DTOs use `UTCDateTime`.
  - `SECRET_KEY` no longer has a hard-coded default; staging and production require an explicit value.
  - Refresh-token replay now revokes the whole session family, including access tokens of rotated sessions.
  - The auth rate limiter sweeps stale keys.
  - CLAUDE.md and README now list the real commands.
- **2026-12-01**: Implemented Slice 2 (Course): BE-02 courses, versions and tutor assignment; BE-03 units, resources and tools; BE-04 files; BE-08 free enrolment, sequential locks and unit completion. Migration 0002 was autogenerated against PostgreSQL and checked: upgrade, `alembic check`, downgrade, no leftover enums. Decided D12 (admins and tutors create courses; tutor creators are auto-assigned) and D13 (local disk storage adapter behind an interface). Interim D10: content-type sniffing, size limits and a no-op scanner hook. Contract clarifications are in `docs/API_CONTRACT.md` section 5a.
- **2026-12-02**: Decided D1 (best attempt) and D2 (must pass until attempts or the deadline run out). Implemented Slice 3 (Assessment): BE-05 assessments with immutable revisions, BE-06 submissions with exact-set MCQ grading, Idempotency-Key and an enrollment row lock on attempts, BE-07 review draft/publish/request-revision, BE-11 notifications (deduplicated events, targeted support, new-edition notices on publish), the gradebook and `grade_percent`. Unit completion now checks required assessments. Migration 0003 was checked on PostgreSQL like 0002. Implementation choices:
  - the current revision is the highest-numbered one (no `current_revision_id` column, which avoids a circular foreign key)
  - an edit updates the current revision in place until a submission references it, then creates a new one
  - fixed a latent bug from Slice 2: the race-recovery paths in enrolment and unit completion read ORM objects after `rollback()` expired them
  - contract notes are in `docs/API_CONTRACT.md` section 5b.
- **2026-12-02**: Implemented Slice 4 (Payment, BE-09): Snippe hosted checkout (D11 as proposed), and the `payments` and `payment_events` tables (migration 0004, which also adds notification type `access_granted`).
  - The webhook checks an HMAC-SHA256 signature over the raw body, compared in constant time, with a ±5-minute timestamp window, and drops repeated event IDs.
  - Access is granted only when the payment, amount and currency all match. A mismatch permanently blocks that payment.
  - The pending payment is committed before Snippe is called. An outage returns 503, and retrying with the same Idempotency-Key reopens the checkout.
  - `scripts/reconcile_payments.py` settles payments whose webhooks never arrive.
  - Tests use a fake provider; sandbox access is still unconfirmed.
- **2026-12-02**: Slice 5 (Versioning): no code changes were needed. The edition rules were already built in Slices 2–4: blank new editions, numbering under a parent row lock, separate enrolment and purchase, new-edition notices, and access kept on archive. Added `tests/test_versioning_slice.py`, which covers:
  - concurrent edition numbering (PostgreSQL)
  - separate purchase at the new edition's own price
  - earlier editions keeping access, completion, grades and submissions after a new edition is published and the old one archived
  - per-edition isolation of progress and grades

  Isolation of the AI corpus is checked in Slice 6.
- **2026-12-02**: Implemented Slice 6 (AI and analytics: BE-10, BE-12, BE-13). D4 and D7 decided.
  - **AI tutor:** `POST /ai/chat` retrieves only from the learner's owned versions and unlocked units; the scope is computed on the server before any provider call.
    - If no material matches, it returns a fixed Swahili answer and calls no provider.
    - A provider outage returns 503.
    - Sources come from Claude's document citations.
  - **Indexing:** staff call `POST /versions/{id}/knowledge-reindex` and `GET .../knowledge-status`. Indexing runs synchronously until D9 decides a job runner. Text resources and transcripts are indexed; PDFs are not yet (they are counted in `failed_count`).
  - **Recommendations:** `GET /recommendations` uses public metadata only.
  - **Analytics:** overview, per-version stats and revenue, scoped before aggregation, with `null` on zero denominators.
  - Migration 0005. `anthropic` added and `httpx` moved to runtime dependencies. Tests use fake providers; the real Anthropic and Voyage keys still need to be created.
- **2026-12-03**: Frontend added in `frontend/` (Next.js 16, shadcn/ui on Radix, Tailwind v4, TanStack Query), covering learner, tutor and admin screens against the unchanged API contract.
  - The browser calls `/api/v1` on the frontend origin and Next forwards it to `API_ORIGIN`, so the refresh and CSRF cookies are same-origin.
  - Types are imported from `docs/api-types.d.ts`.
  - Added `backend/scripts/seed_demo.py` (local only, synthetic data) for the pilot's 3 demo courses and 5 learners.
  - Not built yet: studio screens for tools, tutor assignment and targeted support; frontend tests and mock fixtures.
- **2026-12-03**: Frontend made bilingual (Swahili default, English via the SW/EN switch in the header; `frontend/src/lib/i18n.tsx`). Course content and AI answers stay in the language they were written in. Added the product team's "Kurasa za Mfumo" copy (Google Doc "website information kua kidijitali"): home headline and strengths, About page (`/kuhusu`) with how-it-works, awards and team, "Kua AI Mentor" naming and quick prompts. `backend/scripts/seed_catalogue.py` loads its four launch courses as drafts. **That document asks for things the Blueprint excludes or the API does not support; each needs a decision before it is built or promised in copy:**
  - **Certificates** (auto-generated PDF at 100%): out of scope for this release (CLAUDE.md rule 8). The frontend copy therefore leaves out every "pata cheti" promise.
  - **Buying a single module** of Digital Marketing: the API sells whole versions only; this is a contract and payment change.
  - **Kua AI Mentor system prompt** (business advice, course recommender, sales assistant): the tutor today answers only from lessons the learner has unlocked (rule 6). General business advice and selling are a product and backend decision.
  - **Testimonials page**: no testimonials supplied yet, so none are shown.
  - **Gaps in the document**: six Digital Marketing modules have no video link; Graphic Design modules 5 and 6 share one link; it says "6 modules" but lists 7; awards are numbered first and third with no second; no course prices.
- **2026-12-03**: Frontend checked against the Product Definition (30 Nov 2026) and the gaps the API supports were closed: interest selection after sign-up (`/karibu`), My Assessments (`/tathmini`), external tools (`/studio/zana` and per unit), tutor assignment by the super admin, an AI test chat in the course builder, and a course filter on the review queue. Still blocked on the backend: the learner roster and drill-down (`GET /versions/{id}/learners` is in the contract, not in the API), targeted support (needs that roster), and reading a course's current tutors (no GET). The Product Definition lists certificates and bundles under future development, which settles two of the open points above: they stay out of this release.
- **2026-12-03**: Backend caught up with the Product Definition's tutor and admin views. No schema change, so no migration.
  - `GET /versions/{id}/learners` and `GET /versions/{id}/learners/{learner_id}` (already in the contract) are implemented in `app/modules/analytics/` for course staff.
  - **New endpoint, a contract addition for both developers to confirm:** `GET /courses/{id}/tutors` (super admin or an assigned tutor).
  - `tests/test_roster.py` covers scope (other tutors and learners get 403, non-enrolled users 404). Suite run on SQLite and PostgreSQL; OpenAPI, TS types and Postman regenerated; `docs/API_CONTRACT.md` section 5e added.
  - The frontend now has a Learners tab in the course builder (roster, per-learner record, targeted support notes) and shows the current tutors when assigning.
  - Deliberately not changed: the AI tutor's grounding rule, certificates and single-module purchase (see the entry above).
- **2026-12-03**: Real course videos taken from the JSmart DigiTech YouTube channel (`@jsmartdigitech`, read 2026-12-03: 11 public videos, 1 short, plus the 7 unlisted lesson videos linked from the copy document). `backend/scripts/seed_catalogue.py` now builds the courses from them as YouTube-link lessons; no video file is copied.
  - Published locally as **free** because no prices have been given: Graphic Design (6 modules, with the final quiz and practical), Kuweka Malengo na Mikakati ya Biashara, Kutambua Fursa za Biashara. Set prices before production.
  - Drafts: Digital Marketing (modules 3, 6, 7, 8, 9 and 10 have no video on the channel yet) and an Artificial Intelligence course assembled from the channel's four AI videos, which is not in the product document's course list.
  - Graphic Design modules 5 and 6 are one video on the channel, so they are one module; that resolves the "6 modules but 7 listed" gap.
  - The goals and business-idea videos are on the Visionary Youth Organization channel, not JSmart's.
  - Almost none of the videos have captions, so the AI tutor has nothing to read for these lessons until transcripts or written descriptions are added to them.
  - The channel's profile picture is used as the official JSmart DigiTech logo (`frontend/public/images/jsmart-digitech.jpg`) in the footer and About page, and the UTV/Azam TV feature is embedded on the About page.
- **2026-12-03**: Pre-push audit (three independent reviews: frontend logic and security, UI and accessibility, backend and repository hygiene) and fixes.
  - Security: open redirect through `next` closed (`frontend/src/lib/safe-next.ts`); logout now ends the server session even after the access token has expired and always clears the browser's session hint; session refresh is serialised across tabs with a Web Lock (two tabs refreshing at once used to revoke every session); a temporary refresh failure no longer signs the user out; a tab follows the account that the shared cookie belongs to.
  - Repository: the real course catalogue (unlisted lesson video IDs) and the demo password moved to git-ignored files (`backend/scripts/catalogue.local.json`, `.demo-password`); seed scripts refuse to run unless the database and API are on this machine.
  - Deployment: `frontend/vercel.json`, security headers, a build-time check for `API_ORIGIN`, a frontend CI job, deployment notes in `frontend/README.md`.
  - Tests: `tests/test_roster.py` extended (removed tutor, other-course learner, paging).
  - Known and not fixed: quiz answers are lost when moving between classroom steps; tutor assignment lists only the first 100 users; roster DTO exposes learner email to tutors (contract decision); auth rate limit is per IP and would be shared behind the Vercel proxy; Details and review forms do not use the shared validator; button heights are still set per screen.
- **2026-12-03**: Database moved to **Neon** (project in us-east-2, PostgreSQL 18). All 26 tables copied from the local PostgreSQL with matching row counts; Alembic is at head there. `backend/.env` (git-ignored) uses Neon's **direct** endpoint, not the pooler, because the app sends a session time zone at connect and keeps its own pool. This settles the database part of D3; where the API itself runs is still open. Uploaded files are still on the local disk and were not moved. Requests are slower from Tanzania (about 230 ms per query to us-east-2).
- **2026-12-05**: Provisioned **Neon PostgreSQL 18** (`aws-eu-central-1`, project `kua-kidijitali`, databases `kua_kidijitali` and `kua_kidijitali_test`) for D3 database hosting, applied migrations `0001_identity` through `0005_ai_slice` (`alembic check` clean), and made `engine_kwargs_for` in `app/database/session.py` compatible with Neon `-pooler` endpoints (`prepare_threshold=None`).
- **2026-12-05**: Decided D14 (video lessons come from YouTube links only; courses without YouTube use PDF, text, Drive, or assessments). Disabled raw `video_upload` / MP4/WebM uploads on `POST /files` (`resource` accepts PDF up to 50 MB), added `youtube-nocookie.com` host support, and updated `POST /versions/{id}/publish` so units with assessments only (no video/resource) also publish cleanly.
- **2026-12-05**: Implemented **KUA AI** assistant upgrade on top of Slice 6: switched default `AI_PROVIDER=openrouter` (open-source chat + embeddings via OpenRouter, keeping Anthropic/Voyage optional), added 6 actor-scoped read-only tools (`get_platform_guide`, `search_platform_courses`, `get_my_learning_progress`, `get_my_assessments_and_grades`, `get_my_access_and_payments`, `search_my_unlocked_lessons`), added `pypdf` PDF lesson indexing, added ungraded conversational study-practice quizzes (respecting CLAUDE.md Rule 8), and persisted per-user `conversations` + `conversation_messages` (migration `0006_kua_ai_conversations`, endpoints `GET/DELETE /ai/conversations`).
- **2026-12-05**: Implemented Individual Module Purchases (`D15`), Auto-Certificate PDF generator (`D16`, migration `0007_modules_and_certificates`), seeded the 4 launch courses (`scripts/seed_courses.py`), added Admin Team Management (`app/modules/team/`, migration `0008_team_members`), and seeded the 5 members of **Timu ya Kua Kidijitali** (`scripts/seed_team.py`) into Neon PostgreSQL 18.
