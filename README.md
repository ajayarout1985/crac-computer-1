# CRAC COMPUTER

Institute website and management platform starter specification.

## Institute
- Name: CRAC COMPUTER
- Address: Agarapada, Bhadrak – 756115, Odisha, India

## Repository layout
- `frontend/` — Angular application (independent frontend)
- `backend/` — Python FastAPI application (independent REST API)
- `static/` — shared assets and generated public files
- `docs/` — architecture and operating documentation
- `CLAUDE.md` — full requirements, build phases and copy/paste Claude Code prompts

## Getting started with Claude Code
1. Open this repository in Claude Code.
2. Ask Claude to read `CLAUDE.md`.
3. Start with **Prompt 1 — Architecture and discovery**.
4. Complete one phase at a time and verify tests/builds before proceeding.

This starter package contains the specification and folder scaffold. It is not yet a deployed or production-ready application.

## Backend foundation

The FastAPI backend uses Pydantic Settings, SQLAlchemy 2, and Alembic. Follow
the setup, migration, run, and test instructions in [backend/README.md](backend/README.md).
The migrations include authentication sessions and the initial public course,
enquiry, certificate verification and rate-limit tables. SQLite is the
local/test default, while production configuration requires PostgreSQL.

Phase 3 adds server-side role checks, Argon2id passwords, short-lived JWT
access tokens, rotating HttpOnly refresh cookies, and a one-time super-admin
bootstrap command. See [backend/README.md](backend/README.md) for security and
authentication setup details.

The public Angular site includes institute information, API-managed courses,
admissions enquiries, certificate verification, contact, privacy and terms
pages. Official contact details, course content and legal policies must be
configured or reviewed by the institute before production.
