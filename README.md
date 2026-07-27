# Nexus

Nexus is a standalone, self-hosted document repository — the single source of truth for
documents that will eventually be shared across internal tools (complAI, ProcessStream,
and others). It works two ways at once:

- **As a web app**: people log in directly (email + password) to browse, upload, and
  manage documents, organized by a Department / Project / Division hierarchy with
  per-scope role-based access.
- **As an API**: other internal apps authenticate with a static service API key and
  create/read documents programmatically.

No cloud storage is used anywhere — files live on local disk under a configurable
storage root, referenced by path + sha256 checksum in Postgres. Versions are never
overwritten or hard-deleted.

## Architecture at a glance

- **Backend**: FastAPI + SQLAlchemy + Alembic + PostgreSQL 16, UUID primary keys.
- **Frontend**: React + Vite + TypeScript + Tailwind, talking to the backend over `/api`.
- **Deployment**: Docker Compose — a `db`, `backend`, and `frontend` container.
- **Two auth systems, side by side**:
  1. Human users — JWT access/refresh tokens, invitation-only signup (no open
     self-registration), password reset via single-use token.
  2. Service API keys — one static, hashed key per consuming app, sent as
     `Authorization: Bearer <key>`, issued/revoked via `/admin/api-keys` which is
     protected by a **separate root key** (`NEXUS_ROOT_ADMIN_KEY`) — not even a
     Superadmin's JWT works there.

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
| `SMTP_*` | Invitation/reset emails. Leave `SMTP_HOST` blank for dry-run mode (logged, not sent) |
| `FRONTEND_URL` | Used to build invite/reset links |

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

## Storage layout

Files live under `STORAGE_ROOT/{document_id}/{version_id}_{original_filename}`. Nothing
is ever overwritten or hard-deleted — `DELETE /documents/{id}` only flips
`status=archived` and sets `deleted_at`; the files stay on disk and remain downloadable
by direct ID. Back up the storage directory and the Postgres database **together** —
the database rows reference filesystem paths, so either one without the other is
useless for recovery.

## Production deployment checklist

- Put TLS termination (nginx/Caddy) in front of the compose stack — Nexus itself
  serves plain HTTP.
- Rotate `SECRET_KEY` and `NEXUS_ROOT_ADMIN_KEY` to long random values; never reuse the
  `.env.example` placeholders.
- `mkdir -p /var/nexus/storage` on the host before first `docker compose up` — the
  bind-mounted volume requires the source path to pre-exist.
- Set up a Postgres backup cadence (`pg_dump`) alongside a storage-directory backup.
- Monitor disk space under `STORAGE_ROOT` — version files accumulate forever by design.

## Roadmap

**Not built yet, intentionally deferred**: an AI document-querying feature (ask
questions over stored documents via an LLM, likely backed by a vector store for
retrieval). The `platform_settings` table and the Superadmin-gated
`/admin/platform-settings` endpoint exist as a reserved landing spot for its config
(e.g. which LLM model to use) — no behavior is built on top of them yet.
