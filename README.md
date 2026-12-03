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
- **Deployment**: Docker Compose — `db`, `backend`, `frontend`, `collabora`, plus
  `proxy` (HTTPS front door) and `backup` (nightly backups) in production.
- **Two auth systems, side by side**:
  1. Human users — JWT access/refresh tokens, invitation-only signup (no open
     self-registration), password reset via single-use token. Optionally signed in
     through the company identity provider instead of a password (see
     "Single sign-on").
  2. Service API keys — one static, hashed key per consuming app, sent as
     `Authorization: Bearer <key>`, issued/revoked via `/admin/api-keys` which is
     protected by a **separate root key** (`NEXUS_ROOT_ADMIN_KEY`) — not even a
     Administrator's JWT works there.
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
| `NEXUS_DOMAIN` | Hostname the HTTPS proxy serves (default `localhost`) |
| `NEXUS_TLS` | Certificate source: `internal`, an email address (Let's Encrypt), or two `/certs/...` file paths — see "HTTPS" |
| `NEXUS_TLS_CERT_DIR`, `NEXUS_HTTP_PORT`, `NEXUS_HTTPS_PORT` | Optional: host directory with your own certificate files; host ports (default 80/443) |
| `NEXUS_BACKUP_DIR` | Host directory backups are written to (default `/var/nexus/backups`) |
| `BACKUP_TIME`, `BACKUP_RETENTION_DAYS`, `TZ` | Daily backup time (default `02:30`), days kept (default 14), timezone for the schedule |
| `BACKUP_PING_URL` | Optional monitoring URL pinged after each backup (`/fail` appended on failure) |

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
| `NEXUS_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD` / `_NAME` | Idempotently seeds one Administrator on first startup — signup is invitation-only, so this is the only way to get the first account on a fresh instance. Leave blank to skip. |
| `SMTP_*` | Invitation/reset/approval/subscription emails. Leave `SMTP_HOST` blank for dry-run mode (logged, not sent) |
| `FRONTEND_URL` | Used to build invite/reset links, and the Collabora WOPISrc/iframe URL |
| `WOPI_TOKEN_TTL_MINUTES` | TTL for the short-lived, single-document-scoped token embedded in the Collabora editor iframe's URL (default 480) |
| `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_SCOPES`, `OIDC_PROVIDER_NAME` | Single sign-on — see "Single sign-on". Off while issuer/client id are blank |
| `OIDC_AUTO_PROVISION`, `OIDC_ALLOWED_EMAIL_DOMAINS` | Whether a first SSO sign-in may create an account; optional email-domain allowlist |
| `PASSWORD_LOGIN_ENABLED` | `false` = SSO required for everyone except Administrators (default `true`) |

Business-tunable values that change more often than deploy-time config live in
`PlatformSettings` instead of env vars (`PUT /admin/platform-settings`, Administrator-only):
`recycle_bin_retention_days`, `share_link_default_expiry_days`, `share_link_max_expiry_days`.

## Running the full stack via Docker

```bash
mkdir -p /var/nexus/storage /var/nexus/backups   # bind-mount sources must pre-exist
# Root .env: set NEXUS_DOMAIN, NEXUS_TLS and COLLABORA_WOPI_HOST_REGEX=https://<NEXUS_DOMAIN>
# backend/.env: set FRONTEND_URL=https://<NEXUS_DOMAIN>
docker compose -f docker-compose.yml up -d --build
```

Pass `-f docker-compose.yml` explicitly on the server. A bare `docker compose up`
also applies `docker-compose.override.yml`, which is the *development* setup: hot
reload, directly published ports, and no HTTPS proxy or backups.

Nexus is then served at `https://<NEXUS_DOMAIN>`. Only the proxy publishes ports
(80 and 443); the backend and frontend containers are not reachable directly, so
consuming services call the API at `https://<NEXUS_DOMAIN>/api/...` too.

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
- **Roles inside a unit** (a **Grant** = one user or team + one role + one scope node):

  | Role | Can do in that unit |
  |---|---|
  | `reader` | See, read and download |
  | `author` | + add files and wiki pages, and change or remove the ones they added |
  | `editor` | + change, move and remove anyone's |
  | `manager` | + decide who has access, share documents, change status, configure the unit |

  An Author's hold on what they added is the Editor's abilities on those items only —
  not ownership: sharing and status stay with Managers. The names used before
  (`viewer`, `uploader`, `admin`) are still accepted on input.
- **Tool-wide roles** (`users.platform_role`, independent of any unit):

  | Role | Can do |
  |---|---|
  | `member` | Nothing by itself — only what unit roles give |
  | `auditor` | Read everything, including each document's audit trail and the access log; change nothing, except place or lift a legal hold |
  | `administrator` | Manage users, departments, projects, divisions, teams, grants, settings — **but not read content** |

  An Administrator has no access to documents, wiki pages, threads or AI answers unless
  a unit gives them a role like anyone else. They *can* give themselves such a role
  (someone has to be able to appoint a unit's first Manager) — which is why every
  change to access is written to the **access log** (`GET /api/access-log`,
  Administration → Access log), visible to Administrators and Auditors, with
  self-granted access flagged. The last active Administrator cannot be demoted or
  deactivated.
- **Department↔Project linkage is filing/organizational metadata only — it is never a
  permission path**, in either direction. Don't "fix" this as a bug: a grant on a
  Department never reaches a Project linked to it, and vice versa.
- A Division inherits only from its own single direct parent.
- **The most specific applicable grant always wins, even if it's lower than what would
  otherwise be inherited** — a Reader grant placed directly on a Division deliberately
  overrides an inherited Editor from its parent Department. This is intentional, not a
  bug: it lets a Manager lock down one sensitive division even for people with broad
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
- **Legal hold** (`POST/DELETE /api/documents/{id}/legal-hold`, Administrators and
  Auditors only) is the **one control no role or service key overrides** — a document
  under legal hold cannot be deleted or purged by anyone, including its unit's Manager,
  until the hold is cleared. See
  `backend/tests/test_retention.py::test_legal_hold_blocks_delete_even_for_manager`.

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

`GET /api/documents/{id}/audit` (Editor and up, or an Auditor; not Reader — entries carry `ip_address`/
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

## Access to folders, files and pages

One rule for the whole tree (`backend/app/core/permissions.py`, `_climb`): to decide
what someone may do with a folder, a document or a wiki page, start at the item and
walk up through its parents to the unit it lives in, adding up every grant that names
the person or one of their teams.

- **Grants on an item add.** A grant placed on a folder, document or page
  (`/api/access/{folder|document|page}/{id}/grants`) gives that role there and on
  everything beneath it, on top of whatever comes from the unit. It never lowers what
  someone already has. Document grants are the existing direct shares.
- **Restricting an item takes away.** `PUT /api/access/{kind}/{id}/restricted` cuts off
  everything that would have come from above: only the people listed on the item (or on
  something inside it) get in — the unit's own Managers included. Whoever restricts an
  item they manage is added to its list so they don't lock themselves out.
  Administrators can still edit the list (not open the content); Auditors still read it.
- **Download is its own right.** Every grant carries `can_download`. Without it a
  person can read and — with the role — edit, but `…/download` and the raw preview
  return 403 (`download_not_allowed`). They get server-rendered page images stamped
  with their name and the time instead (`…/protected-preview`), and the online editor
  hides export/print/copy and watermarks the document. This deters copying and makes
  a leaked screenshot traceable; it cannot stop someone photographing a screen.
  Office files are converted with LibreOffice if it is installed next to the backend,
  otherwise through Collabora (`COLLABORA_INTERNAL_URL`).
- **Nothing above a shared item is revealed.** Someone given one folder or page deep
  inside a unit sees it under "Shared with me" (`GET /api/access/shared-with-me`);
  breadcrumbs stop at the first parent they can't read, and lists, search, Ask AI and
  watch notifications all go through the same filter.
- Every change — grants, restriction, links — is written to the access log.
- **Administrators find items by name only.** `GET /api/access/directory` (unit, folder
  or page → what is directly inside) backs the "Item access" screen, so an
  Administrator can reach any folder, file or page's access list without being able
  to open it.

### One file in several folders

A document has one home (its unit and folder), which is what ownership, retention and
legal hold follow. A Manager of the document can **link** it into other folders or
other units' top level (`POST /api/documents/{id}/links`): nothing is copied, every
place shows the same versions, comments and audit trail. People in the destination get
the role they hold there, capped by the link's `max_role` (at most Editor) and its
`can_download`. Removing the link ends that access at once; an Editor of the
destination folder can remove it from their folder. Deleting the document at home
removes it everywhere.

Files are stored by content: `STORAGE_ROOT/blobs/<aa>/<bb>/<sha256><.ext>`. The same
bytes uploaded twice — by anyone, anywhere — are kept once, and a stored file is
removed only when the last version using it is purged. Files uploaded before this
change stay where they were (`STORAGE_ROOT/<document id>/…`) and keep working.
`POST /api/documents/check-duplicate` lets the upload dialog offer "link to the
existing file" when the uploader can already see an identical one.

## Wiki

Wiki pages are markdown stored in the database (`wiki_pages`), not file blobs. Each
page is filed under exactly one scope node (department / project / division) — the
same "spaces" documents use — and can be nested under a parent page in that space.

- **Permissions**: Reader on the scope reads; **Author** can create pages and edit,
  move, delete and restore the ones they created; **Editor** can do that to any page.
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

- **Comments** (`wiki_page_comments`): one level of threading (a comment and its
  replies) under `/api/wiki/pages/{id}/comments`. Anyone who can read a page can
  comment; authors edit their own; the author or an Editor of the page deletes
  (soft — replies stay) and resolves/reopens a thread. Auditors read comments but
  don't write them unless a unit has made them at least an Author.
- **Labels**: free-text, lower-cased, up to 20 per page (`PUT .../pages/{id}/labels`,
  by whoever can edit the page). `GET /api/wiki/labels` counts only pages the caller
  can read; `GET /api/wiki/pages?label=` filters; search also matches an exact label.
- **Templates** (`wiki_templates`): reusable page bodies — tool-wide (managed by
  Administrators) or per unit (managed by its Managers). `POST /api/wiki/pages`
  takes a `template_id`, used when `content` is empty. Three tool-wide templates
  are seeded by the migration.
- **Watching** (`wiki_page_watches`): `PUT/DELETE/GET .../pages/{id}/watch`,
  optionally including sub-pages; `GET /api/wiki/watches` lists your own. New
  revisions, new sub-pages and comments are mailed to watchers the same way
  document/folder subscriptions are — only to those who can still read the page at
  that moment, never to whoever made the change.
- **PDF export**: `GET .../pages/{id}/export.pdf` (reportlab, A4). It hands out a
  copy, so it needs the download right, like downloading a file does.
- **Embedded files**: `![[document:<id>]]` (current version) or
  `![[document:<id>@<version>]]` (pinned) in the markdown embeds a Nexus file by
  reference. Embeds are recorded in `wiki_page_links` like links
  (`GET /api/documents/{id}/wiki-pages` lists the pages using a file), and embedding
  never grants access: `POST /api/wiki/embeds/resolve` answers per caller, and
  "no access", "deleted" and "doesn't exist" look the same.
- **Child pages**: `GET .../pages/{id}/children` — readable direct sub-pages in order.

The editor is a markdown source editor with a formatting toolbar and live preview;
unsaved work is kept as a draft in the browser's local storage.

### Writing pages

Pages are stored as markdown; the editor adds a toolbar, an Insert menu and a live
preview. Three lines are filled in when the page is shown (and become plain lists in
the PDF export), always from what the reader is allowed to see:

- `{{toc}}` — table of contents from the headings
- `{{children}}` — the page's sub-pages
- `{{files:<folder id>}}` — the documents in a folder

`![[document:<id>]]` shows a file inside the page (add `@<version number>` to keep one
version). Embedding never gives access: readers without access to the file see a
neutral placeholder, readers without the download right see the watermarked preview.

## HTTPS

The `proxy` service (Caddy) terminates TLS, redirects HTTP to HTTPS, sends HSTS, and
forwards to the frontend container. TLS 1.2 and 1.3 only. Choose the certificate
source with `NEXUS_TLS` in the root `.env`:

| `NEXUS_TLS` | Use when | Notes |
|---|---|---|
| `internal` (default) | Internal host, no certificate yet | Caddy issues from its own local CA. Traffic is encrypted, but browsers warn until that CA is trusted on staff machines. Export it with `docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt .` |
| `you@example.com` | `NEXUS_DOMAIN` has public DNS and ports 80/443 are reachable from the internet | Free Let's Encrypt certificate, renewed automatically |
| `/certs/fullchain.pem /certs/privkey.pem` | You have a certificate from the company CA or a commercial one | Put the two files in `deploy/caddy/certs/` (or point `NEXUS_TLS_CERT_DIR` at their directory). Renewal is yours; `docker compose restart proxy` after replacing them |

Whatever the source, set `backend/.env`'s `FRONTEND_URL` and the root `.env`'s
`COLLABORA_WOPI_HOST_REGEX` to `https://<NEXUS_DOMAIN>`. Keep the `caddy_data` volume:
it holds the issued certificates and the local CA.

## Single sign-on

Optional OpenID Connect sign-in, for any standards-compliant provider (Microsoft
Entra ID, Google Workspace, Keycloak, Okta, ...).

1. At the provider, register a confidential "web" client with the redirect URI
   `https://<NEXUS_DOMAIN>/api/auth/sso/callback`.
2. In `backend/.env`, set `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` and
   `OIDC_PROVIDER_NAME`, then restart the backend. The login page shows
   "Sign in with <name>".

How accounts are matched:

- The first SSO sign-in links to the existing Nexus account with the same email
  (case-insensitive) and records the provider's stable subject id on it. Later
  sign-ins match on that id, not the email.
- No matching account: sign-in is refused, unless `OIDC_AUTO_PROVISION=true`, in which
  case an account is created with **no grants** — it sees nothing until an admin gives
  it access. `OIDC_ALLOWED_EMAIL_DOMAINS` restricts who may sign in at all.
- Deactivating a user in Nexus blocks SSO sign-in too. Nexus permissions are still
  managed in Nexus; groups/roles from the provider are not mapped.
- `PASSWORD_LOGIN_ENABLED=false` makes SSO mandatory. Administrators can still use a
  password, so there is a way in if the provider is down — keep one such account.

Microsoft Entra ID: use a single-tenant issuer
(`https://login.microsoftonline.com/<tenant-id>/v2.0`); the `common` multi-tenant
endpoint is not supported.

## Backups

The `backup` service takes one backup a day (`BACKUP_TIME`, default 02:30) into
`NEXUS_BACKUP_DIR`, and one immediately on a fresh install. Each backup is a
directory named by its UTC timestamp containing a `pg_dump` of the whole database
(checked for readability before it is kept), a snapshot of the document files, and a
`MANIFEST`. Unchanged files are hard-linked between snapshots, so every backup is
complete on its own but only new files take extra space. Backups older than
`BACKUP_RETENTION_DAYS` are removed, but the newest three are always kept.

```bash
docker compose exec backup nexus-backup list          # what exists
docker compose exec backup nexus-backup now           # take one right away
docker compose exec backup nexus-backup verify        # re-check the latest (or a named one)
```

**Restoring** replaces the whole database and copies the backed-up files back:

```bash
docker compose -f docker-compose.yml stop backend
docker compose -f docker-compose.yml run --rm restore latest --yes    # or a backup name
docker compose -f docker-compose.yml start backend
```

Without `--yes` it only explains what it would do. Files added after the chosen backup
are left in place (the restored database just doesn't reference them).

**Knowing when backups fail**: a failed run is logged, leaves the earlier backups
untouched, and turns the container `unhealthy` (`docker compose ps`), as does a last
success older than 26 hours. For an alert, set `BACKUP_PING_URL` to a
dead-man's-switch monitor.

**What this does not do**: copy backups off the server, or encrypt them. Point
`NEXUS_BACKUP_DIR` at storage that survives the loss of this host (a mounted NAS or
remote share), and rehearse a restore before relying on it.

## Production deployment checklist

- HTTPS: set `NEXUS_DOMAIN`/`NEXUS_TLS` (see "HTTPS") and make `FRONTEND_URL` and
  `COLLABORA_WOPI_HOST_REGEX` the matching `https://` origin.
- Start with `docker compose -f docker-compose.yml up -d`, never the bare command —
  the override file is for development.
- Rotate `SECRET_KEY` and `NEXUS_ROOT_ADMIN_KEY` to long random values; never reuse the
  `.env.example` placeholders.
- `mkdir -p /var/nexus/storage /var/nexus/backups` on the host before first
  `docker compose up` — the bind-mounted volumes require the source paths to pre-exist.
- Backups run nightly out of the box (see "Backups"). Put `NEXUS_BACKUP_DIR` on
  different storage than the data, set `BACKUP_PING_URL` or watch the container's
  health, and do one trial restore.
- Monitor disk space under `STORAGE_ROOT` — version files accumulate forever by design.
- Set `COLLABORA_WOPI_HOST_REGEX` (root `.env`) to this deployment's real public
  origin — Collabora will reject WOPI requests from a host it doesn't recognize.
- If single sign-on is on, keep at least one Administrator with a known password as the
  break-glass account.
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
retrieval). The `platform_settings` table and the Administrator-gated
`/admin/platform-settings` endpoint exist as a reserved landing spot for its config
(e.g. which LLM model to use) — no behavior is built on top of them yet.
