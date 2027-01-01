# Backend

FastAPI service for CRAC COMPUTER. Run commands from this directory.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-sqlalchemy.txt
```

The SQLAlchemy/PostgreSQL backend dependencies are kept separately because
Cloudflare Python Workers use `pyproject.toml` and reject a sibling
`requirements.txt`. The Worker environment is managed with `uv` below.

Copy the repository `.env.example` to `.env` at the repository root or set
environment variables directly. Development and tests default to SQLite;
production settings require a PostgreSQL `DATABASE_URL` and a secret key of at
least 32 characters. PostgreSQL is available locally through the root
`docker-compose.yml`.

## Migrations

```powershell
alembic upgrade head
alembic downgrade -1
```

The revisions establish the baseline, add user accounts and rotating refresh
sessions, public course, enquiry, certificate-verification, and rate-limit
tables, then institute settings and audit records. Migrations use the SQLAlchemy metadata in
`app.core.dependencies.Base`.

## Authentication

- `POST /api/v1/auth/login` returns a short-lived bearer access token and sets
  HttpOnly refresh and CSRF cookies.
- `GET /api/v1/auth/csrf` provides the CSRF token needed to restore a browser
  session after a page reload.
- `POST /api/v1/auth/refresh` rotates the refresh token. It requires the
  matching `crac_csrf` cookie and `X-CSRF-Token` header.
- `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, and
  `POST /api/v1/auth/password-change` provide session and account operations.
- `GET/POST /api/v1/auth/users` and
  `PATCH /api/v1/auth/users/{user_id}/active` are super-admin-only.
- Access tokens are not stored in the database; refresh tokens are stored only
  as SHA-256 hashes. Passwords are hashed with Argon2id.

Create the first super-admin on the server after applying migrations:

```powershell
python -m app.cli bootstrap-admin
```

The command prompts for the email and password without accepting passwords as
command-line arguments. It refuses to run once any account exists.

Browser clients should keep access and CSRF tokens in memory, send the access
token as a bearer token, and send the CSRF token in `X-CSRF-Token` for refresh
and logout. The HttpOnly cookies and CSRF bootstrap endpoint support separate
frontend/API hosts on the same site. Configure `CORS_ORIGINS` explicitly and
use HTTPS in production.

## Public website API

- `GET /api/v1/public/institute` returns configured institute identity and
  address. Phone, email and website remain unset until official details are
  supplied.
- `GET /api/v1/public/courses` and
  `GET /api/v1/public/courses/{slug}` return published, active courses only.
  The catalogue is empty until courses are created and published.
- `POST /api/v1/public/enquiries` validates and stores enquiries with explicit
  consent. It allows five requests per client IP per hour.
- `POST /api/v1/public/certificate-verification` accepts a verification token
  and returns only approved minimal fields for issued certificates. It allows
  30 requests per client IP per minute; verification tokens are stored as
  SHA-256 hashes.

Rate-limit keys are HMACed with `SECRET_KEY`. Do not trust proxy-supplied
client IP headers unless the deployment proxy is explicitly configured.
The website's privacy and terms pages are clearly marked drafts and must be
reviewed with the institute before production.

## Management API

- `GET /api/v1/dashboard/summary?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD`
  returns role-scoped aggregates derived from existing courses, enquiries,
  certificates, and accounts. Date bounds default to the current month through
  today and cannot span more than 366 days. Unsupported student, attendance,
  batch, or financial metrics are not reported until those records exist.
- `GET /api/v1/settings/institute` is available to admins and super admins.
  `PUT` is restricted to super admins and persists the official institute
  name, address, phone, email, and website; the public institute endpoint reads
  the saved profile when configured.
- `GET /api/v1/audit` is available to admins and super admins. Institute
  profile updates and account creation/activation changes are recorded without
  storing passwords, tokens, or account email addresses in audit summaries.

Dashboard role scope: administrators see course, enquiry, certificate, and
active-account counts; accountants see enquiry counts; teachers and students
see only the published-course count. Recent activity excludes personal enquiry
details and is limited to the caller's permitted activity.

Creation APIs generate identifiers when the caller omits one, using
`PREFIX-CRAC-YEAR-INCREMENT` (for example, `ADM-CRAC-2027-000001` for an
admission). Prefixes are `ADM`, `CRS`, `BAT`, `TCH`, `STF`, `PAY`, `REC`,
`ADJ`, and `CERT`. Counters are database-backed and atomic per prefix/year;
database uniqueness constraints remain the final safeguard. Existing API
clients may continue supplying identifiers, while the management forms assign
them automatically. Academic records use the current UTC year; payments,
adjustments, and certificates use their effective transaction or issue year.

## Run and test

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
python -m pytest
```

The API is versioned under `/api/v1`; Swagger UI is at `/api/v1/docs` and
ReDoc is at `/api/v1/redoc`. `/api/v1/health` checks database readiness and
`/api/v1/version` reports the service and API versions.

## Cloudflare D1 schema and repositories

The separate Cloudflare D1 schema lives in
`migrations/versions/d1/`; the existing Alembic Python revisions in
`migrations/versions/` are retained and remain the source for SQLAlchemy
deployments. The four D1 SQL files are generated from the current SQLAlchemy
models by:

```powershell
python scripts\generate_d1_migrations.py
```

The generator was checked against the local `crac_computer.db` schema at
Alembic revision `0009_phase9_certificates`. It intentionally omits the
Alembic bookkeeping table. D1 migrations use SQLite-compatible SQL and store
all currency amounts as integer paise. Use the async, prepared-statement
repositories in `app/repositories/d1/`; do not pass a D1 binding through
SQLAlchemy or a PostgreSQL connection URL.

Apply and verify the schema only against the local Wrangler database while
developing:

```powershell
npx wrangler d1 migrations apply crac-computer-db --local
npx wrangler d1 execute crac-computer-db --local --command "PRAGMA foreign_key_check"
```

The D1 repository layer is not a transparent replacement for the existing
request-scoped SQLAlchemy `Session`: API services and endpoints still use
SQLAlchemy. Do not switch production traffic or run a remote data copy until
the API/service integration is completed, a verified backup exists, and the
data conversion and reconciliation procedure in
`../docs/cloudflare-d1-migration.md` has passed. No production data was copied
by generating or testing these schema files.

## Cloudflare Worker migration (local bootstrap)

`src/worker.py` is the Cloudflare Python Worker entry point and serves a
temporary D1-backed health/version API from `app/cloudflare/d1_app.py`. It is
deliberately separate from `app.main`: business routes still use SQLAlchemy
and are not available through this Worker until their services are migrated
to D1 repositories.

Use Python 3.13, `uv`, and Node.js. From this directory:

```powershell
uv lock
uv run pywrangler d1 migrations apply crac-computer-db --local
uv run pywrangler dev
```

On Windows, if the repository drive differs from uv's default cache/runtime
drive, set both uv directories to locations on the repository drive before
running these commands. For example:

```powershell
$env:UV_CACHE_DIR = "D:\Temp\crac-computer-uv\cache"
$env:UV_PYTHON_INSTALL_DIR = "D:\Temp\crac-computer-uv\python"
```

The local Worker listens on `http://localhost:8787`; check
`/api/v1/health`, `/api/v1/version`, and `/api/v1/docs`. This does not deploy
or modify the remote D1 database. Do not run remote migrations or deploy until
the remaining API routes are migrated and tested.
