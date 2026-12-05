# Shared API Contract (frontend ↔ backend)

This is the **initial baseline** that both developers build against. It comes from Blueprint v4, section 3, plus the "Shared integration extensions", which supersede v3's gap list.

Before building screens, both developers commit the generated **OpenAPI JSON** and **TypeScript types** to the repo. Any change needs agreement from both, regenerated types, updated mocks and contract tests, and an update to this file.

## 1. Conventions

| Topic | Rule |
|---|---|
| Base URL | `/api/v1`. The frontend sets `NEXT_PUBLIC_API_BASE_URL` to the backend origin + `/api/v1` |
| Casing | JSON keys in `snake_case` |
| IDs | UUID strings |
| Time | ISO 8601, UTC |
| Money | Integer TZS (`price_tzs`, `amount_tzs`) |
| Percentages | Numbers from 0 to 100 |
| Absent optional values | `null` |
| List response | `{ "items": [], "total": 0, "page": 1, "page_size": 20 }`, with query params `page`, `page_size` and `search` where relevant |
| Single response | The object itself, with no wrapper |
| Error response | `{ "error": { "code": "STABLE_CODE", "message": "…", "field_errors": {} } }`. Codes are stable so the frontend can localize them into Swahili |

### HTTP status codes

| Code | Meaning |
|---|---|
| 200 | Read / update |
| 201 | Create |
| 204 | Delete / logout |
| 400 | Invalid operation |
| 401 | Unauthenticated |
| 403 | Forbidden (role / scope) |
| 404 | Missing |
| 409 | Conflict (duplicate, stale revision, already owned…) |
| 422 | Validation |
| 429 | Rate limit |
| 503 | Provider unavailable (Snippe / storage / AI) |

## 2. Authentication baseline

- Requests send `Authorization: Bearer <access_token>`.
- `login` and `refresh` return `{ access_token, expires_in, user }`.
- The refresh token lives in a **secure HttpOnly cookie** (`kk_refresh_token`, scoped to `/api/v1/auth`). `logout` revokes the session and clears auth cookies.
- A readable CSRF cookie (`kk_csrf_token`) is issued alongside the refresh cookie; `POST /auth/refresh` must send the matching value in the `X-CSRF-Token` header.
- The frontend keeps the access token **in memory only**. It refreshes on page reload, and retries once on a 401.
- Security requirements:
  - HTTPS everywhere
  - explicit CORS origins
  - credentialed requests for refresh
  - CSRF protection on cookie-authenticated actions
- Never put a secret in a `NEXT_PUBLIC_*` variable.
- The backend enforces role, ownership, entitlement and sequence on **every** request.
- The developers may agree to replace this transport, but only if the contract and the security tests are updated with it.

## 3. Object shapes

These are minimum fields. Persisted records also carry IDs and timestamps.

```text
User          {id, name, email, role, active, interests: [], created_at}
Course        {id, title, latest_version_id}
Version       {id, course_id, version_number, title, description, thumbnail_file_id,
               access_type: free|paid, price_tzs, status: draft|published|archived,
               tags: [], structure: standalone|modular, release_notes}
VersionSummary  (catalogue / lists) Version fields + owned, public_outline, thumbnail_url      [v4 ext]
Unit          {id, version_id, title, position, required, locked, completed}
Resource      {id, unit_id, type: pdf|video_upload|youtube|drive|text, title, file_id, url, text, transcript}
Tool          {id, name, url}
Assessment    {id, unit_id, title, type: mcq|practical|exercise, required, graded, review_required,
               notify_tutor, pass_mark, deadline, max_attempts, instructions, questions: []}
  learner DTO adds: revision_id, attempts_remaining, can_submit,
                    allowed_mime_types, max_file_bytes                                        [v4 ext]
Question      {id, text, options: [{id, text}], points}
  learner DTO adds: selection_mode                                                            [v4 ext]
  staff only:       correct_option_ids
Submission    {id, assessment_id, learner_id, attempt, status, answers: [], file_ids: [],
               links: [], score_percent, feedback}
Enrollment    {id, version_id, learner_id, status, progress_percent, grade_percent}
Payment       {id, version_id, amount_tzs, status, provider_reference, checkout_url}
  authorized view adds: learner_id, created_at, confirmed_at                                  [v4 ext]
Notification  {id, type, title, message, target_path, read_at, created_at}
File          {id, name, mime_type, size_bytes, status}
Chat          {id, answer, sources: [{version_id, unit_id, resource_id, title}],
               recommendations: [{version_id, title, price_tzs}]}
AuthResponse  {access_token, expires_in, user: User}
```

> **Never** send `correct_option_ids` or option `correct` flags to a learner before permitted feedback.

## 4. Status enums

| Entity | Values |
|---|---|
| Enrollment | `active`, `completed` |
| Payment | `pending`, `succeeded`, `failed`, `cancelled` |
| Submission | `submitted`, `awaiting_review`, `graded`, `stored_ungraded`, `revision_requested` |
| File | `pending`, `ready`, `failed` |
| Version | `draft`, `published`, `archived` |

The UI derives *outstanding*, *overdue* and *optional* from the assessment's requirements, its deadline and the submissions.

## 5. Endpoint inventory

All paths are relative to `/api/v1`. GET endpoints take query parameters. Lists use the pagination envelope. **[v4]** marks an extension from the Blueprint v4 "Shared integration extensions".

### Auth & users (BE-01)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `POST /auth/register` | name, email, password | User | Public; creates **learners only** |
| `POST /auth/login` | email, password | AuthResponse | Public |
| `POST /auth/refresh` | refresh cookie | AuthResponse | Cookie holder |
| `POST /auth/logout` | none | 204 | Authenticated |
| `GET /me` | none | User | Self |
| `PATCH /me` | name, interests | User | Self |
| `GET /users` | page, page_size, search | paged User | Super admin |
| `POST /users` | name, email, role, optional password | User | Super admin (creates tutors) |
| `PATCH /users/{id}` | name, role, active | User | Super admin |

### Courses & versions (BE-02)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `GET /courses` | search, tag, access_type | paged public VersionSummary | Public / learner catalogue |
| `POST /courses` | Version fields | Version (creates the parent and the first draft) | Staff |
| `GET /staff/courses` **[v4]** | page, page_size, search, status | paged VersionSummary, including drafts | Staff, scoped to assignments |
| `GET /courses/{id}/tutors` **[new 2026-12-03, not in Blueprint v4; awaiting confirmation by both developers]** | none | User[] (the assigned tutors, by name) | Super admin / assigned tutor |
| `PUT /courses/{id}/tutors` **[v4]** | `{tutor_ids: UUID[]}` | User[] | Super admin |
| `GET /courses/{id}/versions` | none | paged authorized VersionSummary | Authorized |
| `POST /courses/{id}/versions` | none | blank draft Version (parent ID + version number) | Super admin / assigned tutor |
| `GET /versions/{id}` | none | Version | Authorized |
| `PATCH /versions/{id}` | editable Version fields | Version | Super admin / assigned tutor |
| `POST /versions/{id}/publish` | none | Version | Super admin / assigned tutor |
| `POST /versions/{id}/archive` | none | Version (catalogue only; entitlements kept) | Super admin / assigned tutor |

### Units, resources, tools (BE-03)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `GET /versions/{id}/units` | none | Unit[] with `locked` / `completed` for learners | Entitled / staff |
| `POST /versions/{id}/units` | title, position, required | Unit | Staff |
| `PATCH /units/{id}` | editable Unit fields | Unit | Staff |
| `DELETE /units/{id}` | none | 204 | Staff (blocked if history references it) |
| `GET /units/{id}/resources` | none | Resource[] | Entitled + unlocked / staff |
| `POST /units/{id}/resources` | Resource fields | Resource | Staff |
| `PATCH /resources/{id}` | Resource fields | Resource | Staff |
| `DELETE /resources/{id}` | none | 204 | Staff |
| `GET /tools` | none | Tool[] | Authenticated |
| `POST /tools` | name, url | Tool | Staff |
| `PATCH /tools/{id}` | name, url | Tool | Staff |
| `DELETE /tools/{id}` | none | 204 | Staff |
| `GET /units/{id}/tools` | none | Tool[] | Entitled / staff |
| `PUT /units/{id}/tools` | `{tool_ids: []}` | Tool[] | Staff |

### Files (BE-04)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `POST /files` | multipart `file`, `purpose` | File (`pending`) | Authenticated |
| `GET /files/{id}` **[v4]** | none | File (poll until `ready` / `failed`) | Uploader / authorized viewer |
| `GET /files/{id}/access` | none | `{url, expires_at}` short-lived signed URL | Authorized by relationship |

### Assessments (BE-05)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `GET /units/{id}/assessments` | none | Assessment[] (learner DTO for learners) | Entitled / staff |
| `POST /units/{id}/assessments` | Assessment fields; questions with `correct_option_ids` | Assessment | Staff |
| `GET /assessments/{id}` | none | Assessment (learner DTO hides correct answers) | Entitled / staff |
| `PATCH /assessments/{id}` | Assessment fields | Assessment (new immutable revision) | Staff |
| `DELETE /assessments/{id}` | none | 204 | Staff (blocked if submissions exist) |

### Submissions & review (BE-06, BE-07)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `POST /assessments/{id}/submissions` | `Idempotency-Key` header **[v4]**; `revision_id` **[v4]**, `answers: [{question_id, option_ids: []}]`, `file_ids: []`, `links: []` | Submission. A stale revision returns **409** **[v4]**; a retry with the same key returns the original attempt | Learner |
| `POST /assessments/{id}/complete` **[v4]** | none | `{assessment status, enrollment}`. Exercise type only | Learner |
| `GET /assessments/{id}/submissions` | none | paged Submission | Authorized scope |
| `GET /submissions/{id}` **[v4]** | none | Submission + authorized revision + review detail | Owner / assigned staff |
| `GET /me/submissions` | status, version_id | paged Submission | Self |
| `GET /review-queue` | version_id, status | paged Submission | Assigned staff |
| `PATCH /submissions/{id}/review` | score_percent, feedback, `action: draft\|publish\|request_revision` | Submission | Assigned staff |

### Enrolment, progress, learners (BE-08)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `POST /versions/{id}/enroll` | none | Enrollment (**free versions only**; idempotent) | Learner |
| `GET /me/enrollments` | none | paged Enrollment | Self |
| `POST /units/{id}/complete` | none | Enrollment (backend validates requirements) | Learner |
| `GET /versions/{id}/learners` | none | paged `{user, enrollment}` | Assigned staff |
| `GET /versions/{id}/learners/{learner_id}` | none | `{user, enrollment, units, submissions}` | Assigned staff |
| `GET /me/grades` | none | paged `{version_id, grade_percent, assessments: [{assessment_id, score_percent, status}]}` | Self |
| `GET /me/assessments` | none | paged `{assessment, version_id, latest_submission, locked}` | Self |

### Payments (BE-09)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `POST /payments` | `version_id`; `Idempotency-Key` header | Payment (`pending`, `checkout_url`) | Learner |
| `GET /payments/{id}` | none | Payment | Owner / super admin |
| `GET /payments` | status, version_id | paged Payment | Super admin |
| `POST /payments/snippe/webhook` | Snippe event JSON + `X-Webhook-Timestamp`, `X-Webhook-Signature` headers | 2xx within 30 s | Snippe only (HMAC-SHA256 verified). Renamed from the spec's `/payments/snipe/webhook`; provider-facing, so the frontend is unaffected |

### Analytics (BE-10)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `GET /analytics/overview` | optional `from`, `to` (UTC) **[v4]** | `{learners, courses, enrollments, active_learners, completions, pending_reviews, average_grade, completion_rate}` + **[v4]** `tutors, pending_submissions, graded_count, trend: [{date, enrollments}]` | Scoped (admin: platform; tutor: assigned) |
| `GET /versions/{id}/analytics` | none | `{enrollments, completion_rate, submission_rate, average_grade, graded_count, assessments: [{assessment_id, average_grade, graded_count, pass_rate, questions: []}]}` | Assigned staff |
| `GET /analytics/revenue` | optional `from`, `to` (UTC) **[v4]** | `{revenue_tzs, succeeded, pending, failed, by_version: [{version_id, title, revenue_tzs}]}` | **Super admin only** |

Rates and averages are `null` when the denominator is zero.

### Notifications & support (BE-11)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `GET /notifications` | none | paged Notification | Self |
| `PATCH /notifications/{id}` | `{read: true}` | Notification | Self (own record only) |
| `POST /notifications/targeted` | version_id, learner_ids: [], title, message | `{sent_count}` | Assigned staff; recipients must be enrolled in that version |

### Recommendations & portfolio (BE-12)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `GET /recommendations` | none | paged VersionSummary (public metadata only) | Authenticated |
| `GET /me/portfolio` | none | paged Submission (own practical work, including ungraded) | Self |

### AI (BE-13)
| Method & path | Request | Response | Scope |
|---|---|---|---|
| `POST /ai/chat` | message, `version_id: null \| UUID`, `conversation_id: null \| UUID` | Chat | Authenticated; retrieval limited to entitled + unlocked content |
| `GET /versions/{id}/knowledge-status` | none | `{status, ready_count, failed_count}` | Staff |
| `POST /versions/{id}/knowledge-reindex` | none | `{status}` | Staff |

## 5a. Implementation notes (Slice 2, backend)

These clarify behaviour the frontend relies on. They add no new request or response fields beyond the contract above; `docs/openapi.json` is the exact schema.

- **Auth on reads:** `GET /courses` and `GET /versions/{id}` work without a token (public catalogue). With a token, `owned` reflects the caller's enrollments.
- **`GET /versions/{id}`** returns a `VersionSummary` (Version + `owned`, `public_outline`, `thumbnail_url`). Drafts, and archived versions the caller does not own, answer **404**.
- **Catalogue:** `GET /courses` lists the latest published edition of each course. Older editions stay reachable through `GET /courses/{id}/versions` and the learner's enrollments.
- **Tags** are stored lower-cased and de-duplicated. `?tag=` matching is case-insensitive.
- **Prices:** free versions must have `price_tzs` 0. Paid versions need `price_tzs` >= 500 (the Snippe minimum). This is checked on create, on every edit and at publish.
- **Publish (`POST /versions/{id}/publish`)** fails with 422 `PUBLISH_VALIDATION_FAILED`, with `field_errors` keyed by `title`, `price_tzs`, `units` or `resources`. It needs:
  - a title
  - a valid price
  - at least one unit (exactly one if `standalone`)
  - at least one resource or assessment in every unit
- **Units:** `position` is unique per version. Creating a unit at a taken position returns 409. `PATCH /units/{id}` with a new `position` moves the unit and shifts the units in between. A unit with learner progress cannot be deleted (409).
- **Resource fields by type:**
  - `pdf` needs `file_id` (a ready PDF the caller uploaded)
  - `video_upload` is disabled (422); video lessons come from YouTube links (`youtube`) instead
  - `youtube` needs an https `url` on `youtube.com`, `youtu.be`, or `youtube-nocookie.com`
  - `drive` needs an https `url` on `drive.google.com` or `docs.google.com`
  - `text` needs `text`
  - `transcript` is allowed only on video link types (`youtube`, `drive`)
  - fields that do not apply to the type are rejected with 422
- **Files (`POST /files`, multipart `file` + `purpose`):**
  - `thumbnail` (staff): PNG, JPEG or WebP, up to 5 MB
  - `resource` (staff): PDF only, up to 50 MB (video lessons use YouTube links, not uploaded video files)
  - `submission` (learner): PDF, PNG, JPEG or WebP, up to 25 MB
  - The type is detected from the file content, not its name. Failures return 422 `UNSUPPORTED_FILE_TYPE` or `FILE_TOO_LARGE`.
  - Files are `ready` immediately for now (no async scan yet, MEMORY D10).
- **Signed links:** `GET /files/{id}/access` returns a URL that expires after 5 minutes. With the local storage backend it points at `/api/v1/files/{id}/content?expires=...&signature=...`, which is not part of the documented schema and needs no auth header. Unknown and unauthorized files both answer 404.
- **Enrolment:** `POST /versions/{id}/enroll` returns **201** when it creates the enrollment and **200** when it already exists. Errors:
  - a paid version returns 400 `PAYMENT_REQUIRED`
  - an archived version returns 400 `INVALID_OPERATION`
  - only learners can enrol (403)
- **Locks:** a unit is locked until every *required* unit before it is complete. Locked content (`/units/{id}/resources`, `/units/{id}/tools`, `/units/{id}/complete`) answers 403 `UNIT_LOCKED`.
- **Progress:** `progress_percent` is the share of required units completed (all units if none are required). `grade_percent` is defined in section 5b. Once an enrollment is `completed` it stays completed.
- **New error codes:** `PAYMENT_REQUIRED`, `PUBLISH_VALIDATION_FAILED`, `UNIT_LOCKED`, `FILE_TOO_LARGE`, `UNSUPPORTED_FILE_TYPE`.

## 5b. Implementation notes (Slice 3, backend)

These are additive to sections 3–5. `docs/openapi.json` is the exact schema; please review the new fields before building screens on them.

- **Two assessment views.** Course staff get `Assessment`: questions with `correct_option_ids`, plus `revision_number` and `submission_count`. Learners get `LearnerAssessment`, which never contains correct answers and adds:
  - `attempts_used`, `attempts_remaining`, `can_submit`
  - `allowed_mime_types`, `max_file_bytes`
  - `best_score_percent`, `passed`, `requirement_met`, `locked`

  Both carry `revision_id` and `version_id`. Each question has `selection_mode` (`single` or `multiple`).
- **Creating assessments (`POST /units/{id}/assessments`):**
  - Options are sent as `questions: [{text, points, options: [{text, correct}]}]`.
  - Type rules:
    - `mcq`: at least one question, each with 2–10 options and at least one correct; `graded` defaults to true.
    - `practical`: no questions; a graded practical needs `review_required`.
    - `exercise`: not graded, not reviewed, no attempt limit.
  - `pass_mark` (0–100) needs `graded`. `deadline` must be in the future. `max_attempts` is null for unlimited.
- **Editing (`PATCH /assessments/{id}`):** the type cannot change, and `questions` replaces all questions. While no submission references the current revision, the edit updates it in place (same `revision_id`). After that, an edit creates a new revision with a new `revision_id`, new question and option IDs, and `revision_number + 1`. Old submissions and grades keep pointing at their revision.
- **Deleting:** an assessment, or a unit whose assessments have submissions, cannot be deleted (409).
- **Submitting (`POST /assessments/{id}/submissions`):**
  - The `Idempotency-Key` header is required (1–100 chars). Repeating a key returns the original attempt with **200** instead of 201.
  - `revision_id` must be current, else 409 `STALE_REVISION`: reload and resubmit.
  - `mcq`: `answers` only. Unanswered questions score 0. Unknown question or option IDs, or two options on a `single` question, return 422.
  - `practical`: at least one ready `submission` file you uploaded, or an https link (max 10 each).
  - Errors: 409 `ATTEMPTS_EXHAUSTED`, 409 `DEADLINE_PASSED`, 403 `UNIT_LOCKED`/`FORBIDDEN` (not entitled), 400 for exercises.
  - MCQ is scored exact-set: a question earns its points only if the selected set equals the correct set. Score = earned / total × 100, two decimals.
- **Exercises:** `POST /assessments/{id}/complete` returns `{assessment, submission, enrollment}` and is idempotent. The submission status is `submitted`.
- **Submission statuses:**
  - `graded`: an MCQ, or a published review
  - `awaiting_review`: a practical with `review_required`
  - `stored_ungraded`: a practical without review
  - `revision_requested`: returned by the tutor; does not use up an attempt
- **`GET /submissions/{id}`** returns `{submission, assessment, review}`. `assessment` is the revision that was answered, in the caller's view. `review`, including drafts, is staff-only and always `null` for learners. Other learners get 404.
- **Review (`PATCH /submissions/{id}/review`)**, practical submissions only, course staff only:
  - `draft` stays private.
  - `publish` sets `graded` with `score_percent` (required if graded, must be null if not) and `feedback`. Re-publishing updates the result but never sends a second notification.
  - `request_revision` needs `feedback`.
  - A score outside 0–100 returns 422. A returned (revision-requested) submission returns 409.
- **`GET /review-queue`:** defaults to `status=awaiting_review`, oldest first. Tutors see only their assigned courses.
- **Grades (MEMORY D1):** each assessment's score is the learner's **best** graded attempt. `Enrollment.grade_percent` is the equal-weight mean of those scores over graded assessments (round-half-up to 2 decimals), or `null` when there are none.
- **`GET /me/grades`** returns per enrollment `{enrollment_id, version_id, grade_percent, pending_count, assessments: [{assessment_id, title, required, score_percent, status, pending, passed}]}`. Only graded assessments are listed.
- **`GET /me/assessments`** returns `{assessment, version_id, latest_submission, locked}`. Locked entries have `questions: []` and `can_submit: false`.
- **Unit completion (MEMORY D2):** `POST /units/{id}/complete` answers 409 `ASSESSMENTS_INCOMPLETE` while a required assessment in the unit is unmet. `field_errors.assessment_ids` lists them, comma-separated. A required assessment is met when:
  - with a pass mark: the best score ≥ the pass mark
  - otherwise: any non-returned attempt (exercise: completed)

  It also stops blocking once the learner can no longer submit (attempts used or deadline passed) and nothing is awaiting review.
- **Notifications:** `GET /notifications?unread_only=true`. `PATCH /notifications/{id}` with `{read: true|false}`; another user's notification returns 404.
  - `type` is one of `feedback_published`, `revision_requested`, `submission_received` (to assigned tutors when `notify_tutor`), `new_version` (to learners of earlier editions on publish) and `targeted_support`.
  - Event titles and messages are in Swahili. `target_path` is `/submissions/{id}` or `/versions/{id}`.
  - `POST /notifications/targeted` returns 422 if any recipient is not enrolled in that version, and 403 for unassigned tutors.
- **Submission files:** visible to their owner, admins and staff of the course that received them; other learners get 404.
- **New error codes:** `ATTEMPTS_EXHAUSTED`, `DEADLINE_PASSED`, `ASSESSMENTS_INCOMPLETE`.

## 5c. Implementation notes (Slice 4, backend)

- **`POST /payments`:**
  - Requires the `Idempotency-Key` header (1–100 chars) and a body of `{version_id, unit_id?}`. Omit `unit_id` to buy the **Full Bundle**, or pass `unit_id` to buy one **Individual Module** (requires `unit.price_tzs >= 500`).
  - Returns **201** with `status: pending` and `checkout_url` (Snippe hosted checkout). Open that URL to pay.
  - Repeating the same key returns the same payment with **200**. If the first attempt hit an outage, the repeat also reopens the checkout.
- **Individual module access & certificates:**
  - `public_outline` on `VersionSummary` includes `{unit_id, position, title, price_tzs}` so the catalogue can render *"Lipia Kozi Nzima"* and *"Lipia Moduli Hii Pekee"* buttons.
  - `GET /me/unit-entitlements`: paged list of individually purchased modules owned by the caller.
  - `GET /me/certificates`: paged list of graduation certificates automatically issued at 100% course completion.
  - `GET /certificates/{id}/download`: downloads the branded PDF certificate (`application/pdf`, owner or course staff; 404 for others).
  - `GET /certificates/verify/{certificate_code}`: public verification returning `{valid, certificate_code, learner_name, course_title, issued_at}` (404 if unknown).
- **Team management (`Timu ya Kua Kidijitali`):**
  - `GET /team`: public list of active team members ordered by `position` (`{id, name, title, bio, photo_file_id, photo_url, user_id, position, active, created_at, updated_at}`).
  - `GET /admin/team?search=&active=&page=&page_size=`, `POST /admin/team`, `PATCH /admin/team/{id}`, `DELETE /admin/team/{id}`: **super admin only** CRUD for managing team members.
- **Amounts and fields:** the amount is always the version's current database price. The Payment DTO adds `currency` (`TZS`) and `created_at`, and `learner_id` and `confirmed_at` are always present.
- **`POST /payments` errors:**
  - 409 `ALREADY_OWNED`: the learner already has access, so there is no new charge
  - 400 `INVALID_OPERATION`: a free version (use enrol instead) or an unpublished one
  - 403: the caller is not a learner
  - 503 `PROVIDER_UNAVAILABLE`: Snippe is down. The pending payment is kept, so retry with the same key.
  - 502 `PROVIDER_UNAVAILABLE`: Snippe refused the request. The payment is marked `failed`.
- **The checkout redirect never unlocks anything.** After it, poll `GET /payments/{id}` until `status` is `succeeded`, `failed` or `cancelled`. Access is granted only when Snippe confirms the payment to the server (webhook or reconciliation). The learner then gets an `access_granted` notification, and the version shows `owned: true`.
- **Access stays permanent** after price edits or archiving.
- **Who can see payments:** `GET /payments/{id}` is for the owner or the super admin; anyone else gets 404. `GET /payments` (super admin) filters by `status` and `version_id`.
- **`POST /payments/snippe/webhook`** is provider-facing only and answers `{status}`. A bad signature returns 401 `INVALID_SIGNATURE`.
- **New error code:** `INVALID_SIGNATURE`. **New notification type:** `access_granted`.

## 5d. Implementation notes (Slice 6, backend)

- **`POST /ai/chat` (KUA AI):**
  - Request: `{message (1–2000 chars), version_id?, conversation_id?}`. Passing `conversation_id` continues an existing thread owned by the caller (404 if foreign).
  - Response: `{id, conversation_id, answer, sources: [{version_id, unit_id, resource_id, title}], recommendations: [{version_id, title, price_tzs}], suggested_actions: [{label, target_path, kind}]}`.
  - KUA AI can answer platform/onboarding questions, search and compare free vs paid published courses (public metadata only), report the learner's own progress/grades/assessments/payments, run ungraded conversational study-practice quizzes, and answer lesson questions grounded strictly in versions the learner owns and units they have unlocked.
  - When a lesson question has no matching material and is not a platform/progress/catalogue/quiz query, `answer` is a fixed Swahili "not covered" message and `sources` is `[]`.
  - 503 `PROVIDER_UNAVAILABLE` means the AI provider (OpenRouter or Anthropic/Voyage) is down or unconfigured; retry later.
  - Staff may ask within a version they teach (pass `version_id`).
- **KUA AI conversations (self-scoped):**
  - `GET /ai/conversations?version_id=&page=&page_size=`: paged list of the caller's threads (`{id, version_id, title, created_at, updated_at}`).
  - `GET /ai/conversations/{id}`: full message history for one thread (`404` for other users).
  - `DELETE /ai/conversations/{id}`: deletes one thread (`204`; `404` for other users).
- **Knowledge index (staff):**
  - `POST /versions/{id}/knowledge-reindex` returns `{status}`. It runs synchronously and indexes text resources, PDFs (`pypdf`), and video transcripts.
  - `GET /versions/{id}/knowledge-status` returns `{status: pending|ready|failed, ready_count, failed_count, indexed_at}`. `failed_count` counts resources that could not be indexed.
  - Reindex after editing a version's content.
- **`GET /recommendations`:** paged `VersionSummary` with the latest published editions the caller does not own, ranked by the caller's `interests` and tags. Public metadata only.
- **`GET /analytics/overview?from&to`** (super admin: platform; tutor: assigned courses):
  - Fields: `window_start`, `window_end`, `learners`, `courses`, `tutors`, `enrollments`, `active_learners`, `completions`, `completion_rate`, `pending_reviews` (draft reviews), `pending_submissions` (awaiting review), `graded_count`, `average_grade`, `trend: [{date, enrollments}]`.
  - Without `from`/`to`, the window is the last 30 days for `active_learners` and `trend`, and the counts are all-time.
  - Rates are null on a zero denominator. `from` after `to` returns 422.
- **`GET /versions/{id}/analytics`** (course staff):
  - Fields: `enrollments`, `completion_rate`, `submission_rate` (required submissions made ÷ learners × required assessments), `average_grade`, `graded_count`.
  - Plus `assessments: [{assessment_id, title, average_grade, graded_count, pass_rate, questions: [{question_id, text, answered_count, correct_rate}]}]`. Question stats cover the current revision only.
- **`GET /analytics/revenue?from&to`** (super admin only): `{revenue_tzs, succeeded, pending, failed, cancelled, by_version: [{version_id, title, revenue_tzs, payments}]}`.

## 5e. Implementation notes (roster and tutors, 2026-12-03)

- **`GET /versions/{id}/learners`** (course staff): paged `{user, enrollment}`, newest enrolment first. `enrollment` is the usual Enrollment DTO, so it carries `progress_percent` and `grade_percent`. Learners and tutors of other courses get 403; an unknown version 404.
- **`GET /versions/{id}/learners/{learner_id}`** (course staff): `{user, enrollment, units, submissions}`.
  - `units` are the version's units with `locked` and `completed` as that learner sees them.
  - `submissions` are every attempt that learner made in this version, newest first, as Submission DTOs. Draft reviews are not included; use `GET /submissions/{id}` for review detail.
  - A user who is not enrolled in this version answers 404, the same as an unknown user.
- **`GET /courses/{id}/tutors`** is new (not in Blueprint v4): the tutors assigned to a course, readable by the super admin and by tutors assigned to it. It lets the admin screen show the current assignment before replacing it with `PUT`.
- These lists give the IDs that `POST /notifications/targeted` needs.

## 6. Contract change process

1. Propose the change to the other developer and agree on the exact schema.
2. Update the FastAPI schemas, then regenerate the OpenAPI JSON and the TypeScript client types.
3. Update the frontend mock fixtures and the contract tests.
4. Update this document, and add a line to the [MEMORY.md](../MEMORY.md) changelog.
5. Commit everything together. Never change the contract silently.
