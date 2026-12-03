# Kua Kidijitali frontend

The Next.js app for learners, tutors and the super admin. It talks to the FastAPI backend in
[`../backend`](../backend) through the shared contract in [`../docs/API_CONTRACT.md`](../docs/API_CONTRACT.md).
The interface is in Swahili by default with English behind the SW/EN switch in the header; code and identifiers are in English.

## Run it

Requires Node 20+ and pnpm, and the backend running on `http://localhost:8000`.

```bash
cd frontend
pnpm install
pnpm dev                 # http://localhost:3000
pnpm check               # lint + type-check + production build (what CI runs)
```

Demo data (3 invented courses, 5 learners, a tutor and an admin), then the real courses and cover photos:

```bash
cd ../backend && python scripts/seed_demo.py     # prints the demo accounts
python scripts/seed_catalogue.py --publish       # real courses from the git-ignored catalogue.local.json
python scripts/seed_covers.py                    # cover photos for every course
```

## Deploy on Vercel

The repository deploys as **one Vercel project with two services**, defined in the root
[`vercel.json`](../vercel.json):

| Service | Folder | Public path |
|---|---|---|
| `backend` (FastAPI) | `backend/` | `/api/*` |
| `frontend` (Next.js) | `frontend/` | everything else |

The browser calls `/api/v1/...` on the site's own domain and Vercel routes it to the backend
service, so there are no bindings: the frontend's server never calls the backend itself. Do not
set `API_ORIGIN` on Vercel; it is only for running the frontend against a backend hosted elsewhere.

1. Import the GitHub repository in Vercel. Leave **Root Directory** empty (the repository root),
   so the root `vercel.json` is used. Services are in Beta on Vercel.
2. Add the backend's environment variables in the project settings:
   - `ENVIRONMENT=production`
   - `DATABASE_URL`: the Neon connection string, written as `postgresql+psycopg://...`
   - `SECRET_KEY`: a random string of 32 characters or more
   - `COOKIE_SECURE=true`
   - `CORS_ORIGINS` and `PUBLIC_API_BASE_URL`: the site's public https origin. The backend checks
     the `Origin` of every session refresh against `CORS_ORIGINS`, so a domain that is not listed
     signs users out on each reload (this includes Vercel preview URLs).
   - `LOCAL_STORAGE_DIR=/tmp/kk-storage` (see the upload limit below)
   - the Snippe and AI keys when those are ready
3. Deploy, then check `https://<your-domain>/api/v1/health`.

Limits of running the backend on Vercel today:

- **Uploaded files do not last.** The backend stores uploads on local disk, and a Vercel function
  can only write to `/tmp`, which is emptied between invocations. Course covers, lesson files and
  learner submissions will go missing until an object-storage adapter replaces the local one
  (MEMORY.md, D13).
- **Request bodies are capped at 4.5 MB**, so larger uploads are rejected. Link lesson videos from
  YouTube or Drive.
- **The login rate limit is kept in memory per function instance**, so it is weaker than on a
  single server.
- The root `/health` route is not public; use `/api/v1/health`.

## How it connects to the backend

- **Same-origin API.** Locally, `next.config.ts` forwards `/api/v1/*` to `API_ORIGIN` (default
  `http://localhost:8000`); on Vercel the root `vercel.json` routes `/api/*` to the backend service. The browser only ever calls its own origin, so the HttpOnly refresh
  cookie and the CSRF cookie work without CORS. `API_ORIGIN` is server-side; nothing secret is
  in a `NEXT_PUBLIC_*` variable.
- **Auth** (`src/lib/api.ts`, `src/lib/auth.tsx`): the access token is kept in memory only. On
  load the app calls `POST /auth/refresh` with the `X-CSRF-Token` header, and any 401 triggers one
  refresh and one retry. Concurrent refreshes share a single request, because a replayed refresh
  token revokes the session.
- **Types** come straight from `../docs/api-types.d.ts` (`src/lib/types.ts`), so a contract change
  shows up as a type error here.
- **Errors**: the API's stable `error.code` values are translated in `src/lib/sw.ts`.
- **Two languages** (`src/lib/i18n.tsx`): write `tr("Kiswahili", "English")` wherever text is shown. The choice is saved in the browser. Do not put `tr()` results in module-level constants; they are evaluated once. Course content and AI answers are not translated.
- The frontend only routes by role. Every permission is enforced by the backend.

## Screens

| Path | Who | What |
|---|---|---|
| `/` , `/kozi`, `/kozi/[id]` | everyone | Home, catalogue (search, price and tag filters), course page with enrol or pay |
| `/kuhusu` | everyone | About: the platform, how it works, awards, team |
| `/ingia`, `/jisajili` | everyone | Log in, register |
| `/karibu` | learner | After sign-up: choose interests |
| `/jifunze` | learner | Dashboard: continue, work due, my courses, recommendations |
| `/tathmini` | learner | My assessments, with a status for each (outstanding required work in red with a label) |
| `/jifunze/[id]` | learner | Classroom: unit path with locks, lessons, quizzes, practical uploads, unit completion, course AI tutor |
| `/alama`, `/kazi`, `/msaidizi` | learner | Grades, portfolio, AI tutor across all owned courses |
| `/malipo/[id]` | learner | Payment status; polls until Snippe confirms (the redirect never unlocks) |
| `/studio` | staff | Analytics overview and course list, new course |
| `/studio/kozi/[id]` | staff | Course builder: units, lessons, assessments, details, publish, archive, new edition, AI index and test chat, tutor assignment (admin), learner roster with per-learner record and support notes, analytics |
| `/studio/mapitio` | staff | Review queue for practical work, filtered by status and course |
| `/studio/zana` | staff | External tool links; attached to units in the course builder |
| `/studio/watumiaji`, `/studio/mapato` | super admin | Users, revenue and payments |
| `/wasifu` | signed in | Profile and interests |

## Design

Built on [shadcn/ui](https://ui.shadcn.com) (Radix, Tailwind v4) in `src/components/ui`, themed with
the brand tokens from `MEMORY.md` in `src/app/globals.css`. Type is Bricolage Grotesque for
headings and Instrument Sans for text.

### Colours

The palette is kept on Coolors so it can be viewed, adjusted and exported in one place:
<https://coolors.co/palette/0866d9-16267e-4338ca-eff6ff-ffffff-111827>

| Token (`globals.css`) | Hex | Use |
|---|---|---|
| `--primary` | `#0866D9` | Buttons, links, progress |
| `--usiku` | `#16267E` | Headings, dark panels, footer |
| `--zambarau` | `#4338CA` | Accent for assessments and AI |
| `--anga` | `#EFF6FF` | Tinted section backgrounds |
| `--background` | `#FFFFFF` | Page background |
| `--foreground` | `#111827` | Body text |

Status colours are `--success #0F7B4F`, `--warning #A15C07` and `--destructive #C62828`, always
paired with a text label. Every text and background pair in use meets WCAG AA (4.5:1); the lowest
is blue on the pale tint at 4.9:1. To change a colour, edit it on Coolors, check contrast with its
contrast checker, then update the token in `src/app/globals.css` and the link above.

### Icons

Icons are [Hugeicons](https://hugeicons.com) (free set). They are all exported from
`src/components/icons.tsx`; add new ones there and import from `@/components/icons`.

The signature element is the **kanga**: every course without a thumbnail gets a cover drawn from
its ID in the three parts of a printed kanga (border, field and a saying), in the brand blues
(`src/components/kanga.tsx`).

## Interaction rules

Every screen follows these; keep to them when adding one.

1. **Immediate feedback.** Controls dip on press (`globals.css`). A button that starts a request takes `loading={busy}`: it shows a spinner and blocks a second click.
2. **Loading states.** Data screens render a `Skeleton` while fetching, and `ActivityBar` shows a bar at the top of the page while any request is in flight.
3. **Progress.** File uploads go through `upload()` in `src/lib/api.ts`, which reports a percentage; show it with `Progress`. Course progress and "n of m" step counts are shown in the classroom.
4. **Success.** Every completed action confirms with `toast.success(...)` naming what happened.
5. **Errors.** Request failures show `errorText(e)` (what went wrong and what to do) through `toast.error` or `ErrorState` with a retry button. `src/app/error.tsx` catches a crashed screen.

6. **Form validation.** Forms check their fields on submit with `src/lib/validate.ts` (`problems`, `required`, `email`, `minLength`, `httpsUrl`, `atLeast`). Each input has `data-field`, `aria-invalid` and a `FieldError`; focus moves to the first problem, and editing a field clears its message. Submit buttons stay enabled so pressing one shows what is missing. Common API field messages are translated in `fieldErrors()`.
7. **Consistency.** Colours and type come from the tokens in `globals.css`; buttons from `ui/button`; icons from `components/icons`; page frames from `Page` and `PageHeader`; filters from `Segmented`. Do not restyle these per screen.
8. **Responsive.** Every route is checked at 390, 768 and 1024 px for horizontal overflow. The header uses the compact menu below 1024 px; wide tables scroll inside their own box.
9. **Navigation.** `PageHeader` (or `usePageTitle`) names the browser tab. Detail screens have a back link, the current menu item is marked, and a skip link jumps to the content.
10. **No duplicate or accidental actions.** `loading` buttons block repeat clicks; payments and submissions send an `Idempotency-Key`. Deleting, archiving, starting an edition, suspending an account, and submitting a quiz with blanks or on the last attempt all ask first. Dialogs with forms do not close on an outside click, and `useUnsavedWarning` guards unsent quiz answers and uploads on reload.

## Not built yet

- No automated frontend tests or mock fixtures yet.
