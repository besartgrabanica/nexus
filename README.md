# Nexus

Nexus is a standalone, self-hosted document repository — a professional DMS along the
lines of SharePoint, built as the single source of truth for documents that will
eventually be shared across internal tools (complAI, ProcessStream, and others). It
works two ways at once:

- **As a web app**: people log in directly (email + password) to browse, upload,
  preview, edit, and manage documents in folders, organized by a Department / Project /
  Division hierarchy with per-scope role-based access.
- **As an API**: other internal apps authenticate with a static service API key and
  create/read documents programmatically.

No cloud storage is used anywhere — files live on local disk under a configurable
storage root, referenced by path + sha256 checksum in Postgres. Versions are never
overwritten or hard-deleted.

Beyond core storage/versioning/RBAC, Nexus also has: folders, in-browser preview
(pdf/docx/xlsx/txt/md/xml/images), in-browser editing (Monaco for text formats,
Collabora Online for Office documents), full-text search over document content,
check-out/check-in locking, custom per-department/project metadata fields, a recycle
bin, retention policies + legal hold, an approval workflow, watch/notify subscriptions,
an audit log, and expiring external share links.

## Architecture at a glance

- **Backend**: FastAPI + SQLAlchemy + Alembic + PostgreSQL 16, UUID primary keys.
- **Frontend**: React + Vite + TypeScript + Tailwind, talking to the backend over `/api`.
- **Deployment**: Docker Compose — `db`, `backend`, `frontend`, and `collabora` containers.
- **Two auth systems, side by side**:
  1. Human users — JWT access/refresh tokens, invitation-only signup (no open
     self-registration), password reset via single-use token.
  2. Service API keys — one static, hashed key per consuming app, sent as
     `Authorization: Bearer <key>`, issued/revoked via `/admin/api-keys` which is
     protected by a **separate root key** (`NEXUS_ROOT_ADMIN_KEY`) — not even a
     Superadmin's JWT works there.
  3. Two more auth paths exist for narrow, non-Principal-based use cases: WOPI access
     tokens (server-to-server, Collabora ↔ backend only, see "Editing" below) and
     share-link tokens (fully unauthenticated by design, see "External share links").

## Local development setup

Prerequisites: Docker + Docker Compose, Python 3.11+, Node 20+.

```bash
cp .env.example .env                       # docker-compose's own Postgres credentials
cp backend/.env.example backend/.env        # the app's own settings
# Make sure POSTGRES_PASSWORD in .env matches the password embedded in
# backend/.env's DATABASE_URL — they're separate files describing the same DB.
# Fill in SECRET_KEY, NEXUS_ROOT_ADMIN_KEY, and NEXUS_BOOTSTRAP_ADMIN_EMAIL/PASSWORD.

docker compose up -d db
cd backend
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload          # backend on :8000

cd ../frontend
npm install
npm run dev                                       # frontend on :3000, proxies /api to :8000
```

Or skip the manual venv/npm steps entirely and run everything in Docker —
`docker-compose.override.yml` is auto-applied by `docker compose up` and gives you
hot-reload on both backend and frontend:

```bash
docker compose up --build
```

### Running the test suite

```bash
cd backend
docker run -d --name nexus_test_pg -e POSTGRES_USER=nexus_user -e POSTGRES_PASSWORD=nexus_pass \
  -e POSTGRES_DB=nexus_test -p 55432:5432 postgres:16-alpine
export DATABASE_URL=postgresql://nexus_user:nexus_pass@localhost:55432/nexus_test \
       SECRET_KEY=test-secret NEXUS_ROOT_ADMIN_KEY=test-root-key
.venv/bin/alembic upgrade head
.venv/bin/python -m pytest tests/ -q
```

## Environment variables

**Root `.env`** (read by `docker compose` itself, for the `db` container):

| Variable | Purpose |
|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Postgres credentials — must match `backend/.env`'s `DATABASE_URL` |
| `COLLABORA_WOPI_HOST_REGEX` | Collabora's own allowlist of trusted WOPI hosts — set to this deployment's public origin (same value as `backend/.env`'s `FRONTEND_URL`) |

**`backend/.env`** (read by the app):

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Full Postgres connection string |
| `SECRET_KEY` | JWT signing key |
| `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS` | JWT config |
| `PASSWORD_RESET_EXPIRE_HOURS`, `INVITATION_EXPIRE_DAYS` | Token lifetimes |
| `STORAGE_ROOT` | Filesystem root for document files (default `/var/nexus/storage`) |
| `MAX_UPLOAD_SIZE_MB` | Per-file upload cap |
| `NEXUS_ROOT_ADMIN_KEY` | **Required, separate from `SECRET_KEY`.** Only key that can call `/admin/api-keys` |
| `NEXUS_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD` / `_NAME` | Idempotently seeds one Superadmin on first startup — signup is invitation-only, so this is the only way to get the first account on a fresh instance. Leave blank to skip. |
| `SMTP_*` | Invitation/reset/approval/subscription emails. Leave `SMTP_HOST` blank for dry-run mode (logged, not sent) |
| `FRONTEND_URL` | Used to build invite/reset links, and the Collabora WOPISrc/iframe URL |
| `WOPI_TOKEN_TTL_MINUTES` | TTL for the short-lived, single-document-scoped token embedded in the Collabora editor iframe's URL (default 480) |

Business-tunable values that change more often than deploy-time config live in
`PlatformSettings` instead of env vars (`PUT /admin/platform-settings`, Superadmin-only):
`recycle_bin_retention_days`, `share_link_default_expiry_days`, `share_link_max_expiry_days`.

## Running the full stack via Docker

```bash
mkdir -p /var/nexus/storage           # the bind-mount source must pre-exist
docker compose up -d --build
```

Log in with your `NEXUS_BOOTSTRAP_ADMIN_EMAIL`/`_PASSWORD`, **rotate that password
immediately**, then use the Users page (or `POST /api/invitations`) to invite everyone
else — there's no other way to create accounts.

## Issuing a service API key for a consuming app

```bash
curl -X POST https://nexus-host/admin/api-keys \
  -H "Authorization: Bearer $NEXUS_ROOT_ADMIN_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name": "bpmn-assistant"}'
```

The response's `key` field is shown **exactly once** — store it in the consuming app's
own secret store immediately. Every document-mutating request from a service key must
include an `acting_user` field (the human inside the calling app who performed the
action) — Nexus stores it in `created_by` purely for audit; it is never authenticated.

A service key is treated as unrestricted **only on `/api/documents*` endpoints** — it
cannot touch org structure, users, grants, or `/admin/api-keys` itself, bounding the
blast radius of a leaked key.

## RBAC model summary

- **Department** and **Project** are both flat, top-level entities, linked
  many-to-many (a Project can belong to several Departments; new Projects
  default-link to a seeded "Operations" department).
- **Division** belongs to exactly one of {a Department, a Project}.
- Documents attach to exactly one scope node: a Department, a Project, or a Division.
- Roles (a **Grant** = one user + one role + one scope node): `viewer` (read+download),
  `uploader` (+ create new docs/versions), `editor` (full read/write on existing docs),
  `admin` (+ manages grants/users within their own scope, no privilege escalation).
  `Superadmin` is a separate global flag on the user, not a scoped grant.
- **Department↔Project linkage is filing/organizational metadata only — it is never a
  permission path**, in either direction. Don't "fix" this as a bug: a grant on a
  Department never reaches a Project linked to it, and vice versa.
- A Division inherits only from its own single direct parent.
- **The most specific applicable grant always wins, even if it's lower than what would
  otherwise be inherited** — a Viewer grant placed directly on a Division deliberately
  overrides an inherited Editor from its parent Department. This is intentional, not a
  bug: it lets an Admin lock down one sensitive division even for people with broad
  department access.

See `backend/app/core/permissions.py` for the reference implementation and
`backend/tests/test_permissions.py` for the behavior matrix.

`GET /api/users?department_id=...` (etc.) requires editor+, not admin — relaxed from
the original admin-only gate so that any editor can pick a fellow editor as an approver
when submitting a document for approval (see "Approval workflow" below).

## Storage layout

Files live under `STORAGE_ROOT/{document_id}/{version_id}_{original_filename}`. Nothing
is ever overwritten — `DELETE /documents/{id}` sets `deleted_at`/`deleted_by`/
`purge_after` (recycle bin) but **does not** change the `status` workflow field
(draft/in_review/approved/archived); the two are deliberately decoupled. Files stay on
disk and remain downloadable by direct ID until the recycle-bin retention window
elapses and `python -m app.scripts.purge_recycle_bin` actually removes them. Back up
the storage directory and the Postgres database **together** — the database rows
reference filesystem paths, so either one without the other is useless for recovery.

## Folders

Documents and folders live inside exactly one Department/Project/Division scope, same
as before — folders add hierarchy *within* a scope, not a new permission concept.
Folder access is resolved entirely from the existing scope-level grant (no folder-level
ACLs). Move a document between folders via `PATCH /api/documents/{id} {folder_id}`
(drag-and-drop in the UI maps directly onto this).

## Preview and in-browser editing

- **Preview** (pdf, docx, xlsx, txt, md, xml, images): `GET
  /api/documents/{id}/versions/{version_id}/content` — same RBAC as download, but
  `inline` disposition. Rendered client-side (`react-pdf`, `docx-preview`, `xlsx`,
  `react-markdown`, Monaco read-only) — no server-side conversion.
- **txt/md/xml editing**: Monaco in the browser, saves through the existing `PUT
  /api/documents/{id}` versioning endpoint — no new backend surface.
- **docx/xlsx/pptx editing**: via **Collabora Online** over WOPI. The `collabora`
  container is reached only through the frontend nginx proxy (`/browser/`, `/cool/`,
  `/wopi/` — see `frontend/nginx.conf`), so the editor iframe and all WOPI traffic stay
  same-origin; no CORS or cross-origin frame exception is needed. `POST
  /api/documents/{id}/collabora/session` mints a short-lived, single-document-scoped
  `wopi_access_tokens` row (hashed at rest, exactly like `ApiKey`); the WOPI host
  endpoints live at `backend/app/routers/wopi.py`, mounted at `/wopi`.
- Opening a document in Collabora and manually checking it out (below) share **one**
  lock table (`document_checkouts`) — a Collabora-sourced lock blocks *everyone*
  including its own owner from a concurrent manual upload, since the document is live
  in an editing session; a manual checkout only blocks other users, not its own owner.

## Full-text search

`GET /api/documents/search?q=` uses Postgres native full-text search
(`websearch_to_tsquery`/`ts_rank`/`ts_headline`) against a generated `tsvector` column
on `document_versions`. Text is extracted on upload via a `BackgroundTasks` job
(`app/services/text_extraction.py`, supports pdf/docx/xlsx/txt/md/xml/csv) — a
corrupt or unsupported file never fails the upload itself, it just leaves
`extraction_status` as `failed`/`unsupported`. Search result snippets are rendered as
plain text on the frontend (never `dangerouslySetInnerHTML`) since document content is
untrusted.

## Check-out / check-in

`POST /api/documents/{id}/checkout` / `.../checkin` — a manual, opt-in lock
(`document_checkouts`) that returns **423 Locked** (distinct from the existing 409
optimistic-version-conflict) on a conflicting manual upload. **Service-key writes from
the three consumer apps bypass this lock entirely** — those integrations have no
concept of checkout, and enforcing it against them would break them without their
consent. A scope admin can force-release someone else's checkout.

## Custom metadata fields

Departments/Projects can define typed custom fields (`POST /api/metadata-fields`,
admin-only) — text/number/date/boolean/select. A Division inherits its single parent's
field definitions. Required fields are enforced at **submit-for-approval** time, not at
upload time, since a field may be added after documents already exist.

## Recycle bin, retention, and legal hold

- `DELETE /api/documents/{id}` → recycle bin (`purge_after` computed from the
  `recycle_bin_retention_days` platform setting, default 30). `POST .../restore`
  reverses it. `python -m app.scripts.purge_recycle_bin` (host cron) permanently
  deletes anything past its window.
- `retention_policies` (per Department/Project, or global) can auto-transition
  documents: `retire_after_days` → `status=archived`, then `delete_after_days` → the
  recycle bin. Run via `python -m app.scripts.apply_retention_policies` on a schedule.
- **Legal hold** (`POST/DELETE /api/documents/{id}/legal-hold`, Superadmin-only) is the
  **one place in the entire system where the normal "Superadmin/service key always
  bypasses checks" rule does not apply** — a document under legal hold cannot be
  deleted or purged by anyone, including a Superadmin, until the hold is cleared. See
  `backend/tests/test_retention.py::test_legal_hold_blocks_delete_even_for_superadmin`.

## Approval workflow

`POST /api/documents/{id}/submit-for-approval {approver_user_ids}` (any editor;
approvers must themselves have editor+ on the document's scope) → parallel,
any-required-approver review. `POST .../approval/{request_id}/decide {decision,
comment}` — all-approved flips `status=approved`; any-rejected kicks it back to
`status=draft` with the comment surfaced. **Once this exists, `PATCH
/api/documents/{id} {status}` is tightened from editor to admin** — editors use the
guided submit/decide endpoints instead of free-form status edits.

## Subscriptions (watch/notify)

`POST /api/subscriptions {document_id | folder_id}` — folder subscriptions are
**recursive** (watching a folder also notifies for everything created/changed beneath
it). The acting user is never notified about their own change. Delivered via the
existing SMTP dry-run-capable `send_email` helper, dispatched from `BackgroundTasks` so
notification delivery never blocks the triggering request.

## Audit log

`GET /api/documents/{id}/audit` (editor+, not viewer — entries carry `ip_address`/
`user_agent`, which is personal data) records every view/download/preview/version
upload/status change/checkout/approval/share-link access, with the correct actor
attribution for all three caller types (human user, service key, or share link).

## External share links

`POST /api/documents/{id}/share-links` (editor+) mints an expiring, revocable,
view-only link — a deliberate, explicit step away from Nexus's otherwise 100%
grant-based access model, accepted for the convenience of sharing outside the org.
Security properties worth knowing about before relying on this:

- The raw token is shown **exactly once**, in the creation response — only its SHA-256
  hash is ever persisted (same pattern as `ApiKey`).
- Expiry is **mandatory** (no infinite links), capped by `share_link_max_expiry_days`.
- `/api/share/*` is deliberately unauthenticated (no `Principal`/JWT/service-key
  involved at all) and is rate-limited (`slowapi`, scoped only to this router) against
  enumeration.
- A share link only ever serves the inline-preview content path, never the
  attachment/download path — this limits casual redistribution, it is **not** DRM; a
  determined recipient can still screenshot or save what's rendered.
- Soft-deleting the underlying document immediately invalidates all its share links.
- **A bearer token embedded in a URL can leak via browser history, `Referer` headers,
  or access logs.** The share viewer page sets `Referrer-Policy: no-referrer`, but
  treat a leaked share-link URL as a security incident requiring immediate revocation
  (`DELETE /api/documents/{id}/share-links/{link_id}`) — don't rely on expiry alone.

## Wiki

Wiki pages are markdown stored in the database (`wiki_pages`), not file blobs. Each
page is filed under exactly one scope node (department / project / division) — the
same "spaces" documents use — and can be nested under a parent page in that space.

- **Permissions**: Viewer on the scope reads; **Editor** is required for every write
  (create, edit, move, delete, restore). Uploader is not enough to create a page.
  Pages have no per-page owner or direct share — access is purely scope-based, with
  the same inheritance rules as everything else. Human users only: service API keys
  are rejected on `/api/wiki/*`.
- **History**: every save appends an immutable revision (`wiki_page_revisions`).
  `GET .../revisions/{n}/diff` returns a line diff; restoring an old revision saves
  it as a *new* revision, so history is never rewritten.
- **Concurrent edits**: a save sends the `base_revision` it started from; if someone
  else saved in between, the API answers `409` instead of overwriting.
- **Links**: links in page content to `/wiki/<page id>` or `/documents/<document id>`
  are recorded in `wiki_page_links` on save, which is what powers "Linked from".
- **Delete** is soft (restorable from "Deleted pages" in the space sidebar) and is
  refused while a page still has sub-pages.
- **Search**: `GET /api/wiki/search?q=` — Postgres full-text over title + content,
  title matches ranked first.
- **Ask AI**: pages are chunked and embedded after each save (same provider settings
  as documents) and are retrieved alongside document chunks, under the same
  access-before-retrieval rule. `python -m app.scripts.backfill_embeddings` covers
  wiki pages too — run it after switching embedding provider.

The editor is a markdown source editor with a formatting toolbar and live preview;
unsaved work is kept as a draft in the browser's local storage.

## Production deployment checklist

- Put TLS termination (nginx/Caddy) in front of the compose stack — Nexus itself
  serves plain HTTP.
- Rotate `SECRET_KEY` and `NEXUS_ROOT_ADMIN_KEY` to long random values; never reuse the
  `.env.example` placeholders.
- `mkdir -p /var/nexus/storage` on the host before first `docker compose up` — the
  bind-mounted volume requires the source path to pre-exist.
- Set up a Postgres backup cadence (`pg_dump`) alongside a storage-directory backup —
  the new tables (folders, audit_events, share_links, etc.) live in the same database,
  so no separate backup process is needed for them.
- Monitor disk space under `STORAGE_ROOT` — version files accumulate forever by design.
- Set `COLLABORA_WOPI_HOST_REGEX` (root `.env`) to this deployment's real public
  origin — Collabora will reject WOPI requests from a host it doesn't recognize.
- Confirm nginx is actually proxying `/browser/`, `/cool/` (with the WebSocket
  `Upgrade`/`Connection` headers — see `frontend/nginx.conf`), and `/wopi/` — Collabora
  editing silently fails to load without all three.
- `audit_events` grows without bound by design (every view/download/preview is a row).
  Plan a retention/archival job for it before it becomes a real disk-space or query-
  performance problem — not built in this pass.
- Treat a leaked share-link URL as a security incident: revoke it immediately
  (`DELETE /api/documents/{id}/share-links/{link_id}`) rather than waiting for expiry.
- Schedule the two housekeeping scripts on host cron — neither runs on its own:
  `docker compose exec backend python -m app.scripts.purge_recycle_bin` and
  `docker compose exec backend python -m app.scripts.apply_retention_policies`.

## Roadmap

**Not built yet, intentionally deferred**: an AI document-querying feature (ask
questions over stored documents via an LLM, likely backed by a vector store for
retrieval). The `platform_settings` table and the Superadmin-gated
`/admin/platform-settings` endpoint exist as a reserved landing spot for its config
(e.g. which LLM model to use) — no behavior is built on top of them yet.
