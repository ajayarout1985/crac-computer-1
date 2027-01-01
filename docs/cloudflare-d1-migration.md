# Cloudflare D1 migration notes

## Current state

- D1 schema files are under `backend/migrations/versions/d1/`. They are
  separate from, and do not replace, the existing Alembic revisions.
- `backend/scripts/generate_d1_migrations.py` compiles the current SQLAlchemy
  metadata into four SQLite-compatible D1 migrations.
- The source schema was inspected at Alembic revision
  `0009_phase9_certificates`; its model table names, columns, indexes and
  foreign keys match the local database. No source records were copied.
- `backend/app/repositories/d1/` uses D1 prepared statements and atomic
  `batch()` writes. It does not expose a SQLAlchemy-compatible connection.
- Financial data in D1 is integer paise. Existing SQLite/SQLAlchemy data uses
  rupee `Numeric` columns; amounts must be converted exactly by multiplying
  `Decimal` rupees by 100. Float conversion is not allowed.
- Existing FastAPI endpoints and business services still receive SQLAlchemy
  sessions. The D1 repositories are not yet wired as a drop-in backend for
  those services.

## Local schema verification

Generate and run the migrations only against a disposable/local D1 database:

```powershell
cd backend
python scripts\generate_d1_migrations.py
npx wrangler d1 migrations apply crac-computer-db --local
npx wrangler d1 execute crac-computer-db --local --command "PRAGMA foreign_key_check"
python -m pytest tests\test_d1_migrations.py tests\test_d1_repositories.py tests\test_d1_backup_verifier.py
```

The tests execute the SQL in SQLite, compare tables and columns against the
current model metadata, verify foreign keys, exercise immutability and
allocation limits, and check paise conversion and bound D1 parameters.

After creating a protected, separate backup of the source SQLite database,
verify it read-only against the source before planning any data import:

```powershell
python scripts\verify_d1_backup.py --source ..\crac_computer.db --backup <protected-backup-path>
```

The verifier requires a matching schema at the current Alembic revision,
compares row counts and SHA-256 fingerprints of every application table, checks
integrity/foreign keys and validates exact paise conversion plus payment,
adjustment and installment allocation totals. It prints no row data and does
not write to either database.

## Production data gate (not performed)

Do not run a remote D1 migration or data import until each item is complete:

1. Freeze writes to the source during the final snapshot.
2. Create a separate SQLite backup using SQLite's online backup API (or a
   coordinated database backup) and store it outside the repository in
   approved protected storage.
3. Verify the backup opens read-only, passes `PRAGMA integrity_check` and
   `PRAGMA foreign_key_check`, and has matching schema revision, table counts,
   and financial ledger totals versus the frozen source.
4. Apply the D1 schema to a disposable database and verify the same foreign
   keys, uniqueness constraints, indexes, triggers, and migration history.
5. Test a dry-run data conversion on synthetic records and verify every money
   value is an exact integer number of paise. Reconcile payment allocations,
   adjustments/refunds, installment balances, receipts, and outstanding totals
   against the source in integer paise.
6. Complete and test a D1-aware API/service integration. Existing SQLAlchemy
   services must not be pointed at the D1 binding as if it were a SQLAlchemy
   connection.
7. Approve a cutover and rollback plan, then import through a reviewed
   parameterized D1 transfer process. Preserve posted payments and their
   allocation/adjustment history; do not update or replace posted rows.

This repository change does not perform steps 1–7 and has not run any remote
Wrangler commands. The uncommitted/source `crac_computer.db` remains the
authoritative source until the gate is completed.
