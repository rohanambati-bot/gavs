# PostgreSQL and Supabase

Run commands from `backend/`. SQLite remains the local default. The dedicated Supabase project is in Mumbai (`ap-south-1`). The [free plan](https://supabase.com/docs/guides/platform/billing-on-supabase) can [pause for inactivity](https://supabase.com/docs/guides/platform/free-project-pausing). Do not rely on this rehearsal project for customer records or uninterrupted service.

## Verify the hosted runtime

The operator files on the provisioning machine live under `~/.config/har-gram-hisab/` with private directory permissions. Each env file defines only `DATABASE_URL`. Keep the database owner password, migration login and application login separate. The application needs only `runtime.env` and the public root certificate. Neither credential belongs in the web app, Git or logs.

```bash
(
  set -a
  source ~/.config/har-gram-hisab/runtime.env
  set +a
  uv run python -m scripts.check_postgres_runtime
)
```

The script starts the backend context in production mode with integrations disabled, checks for dangerous event permissions, issues 62.400 g of 22K gold to a fictional worker inside one uncommitted transaction, checks deferred constraints, rebuilds the job and verifies the queued receipt. It rolls back and checks that the shop, issue, job and receipt are absent. No callbacks run. Never set `TEST_DATABASE_URL` to a hosted database. Fixtures erase rows and some tests disable triggers.

The hosted login uses the [IPv4-compatible session pooler](https://supabase.com/docs/guides/database/connecting-to-postgres) on port 5432 with a project-qualified username. The driver accepts `postgresql+psycopg://`, `postgresql://` or `postgres://`. Keep URL-encoded credentials, `sslmode=verify-full`, an absolute `sslrootcert` path and `connect_timeout=10`. Obtain the CA from [Supabase database settings](https://supabase.com/docs/guides/platform/ssl-enforcement). SSL enforcement is enabled on the provisioned project. Each SQLAlchemy process permits five pooled connections and up to five additional concurrent connections. Count every process when budgeting connections.

## Provisioning and upgrades

On an empty project create two independent login roles, `hgh_migrator` and `hgh_runtime`, with separate random passwords, no elevated memberships and no inherited permissions. As an administrator with permission to create schemas for the migration role, run the following once.

```sql
CREATE SCHEMA hgh AUTHORIZATION hgh_migrator;
REVOKE ALL ON SCHEMA hgh FROM PUBLIC;
GRANT USAGE ON SCHEMA hgh TO hgh_runtime;
ALTER ROLE hgh_migrator SET search_path TO hgh;
ALTER ROLE hgh_runtime SET search_path TO hgh;
```

On Supabase also revoke schema access from `anon`, `authenticated` and `service_role`. Keep `hgh` outside the exposed Data API schemas. Connect again and verify `SELECT current_user, current_schema()` for both roles. Use an existing installation's schema for upgrades so the migration finds the existing rows.

Before any upgrade, stop writers, preserve an encrypted backup and rehearse restoring it. Run this command using only the schema owner login.

```bash
(
  set -a
  source ~/.config/har-gram-hisab/migrator.env
  set +a
  uv run python -m app.cli init-db
)
```

Initialization takes a transaction-scoped advisory lock, creates missing tables and known columns, applies ordered SQL files listed in `app/db.py`, records versions in `hgh_migrations` and installs the append-only triggers. Failure rolls back the transaction. Migration 001 validates shop and worker references and defers the event-to-job check until commit because an issue event precedes its job projection. Investigate invalid historical references before retrying. Never edit event history to force an upgrade through.

Grant access as the schema owner after initialization and when adding tables or sequences.

```sql
BEGIN;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA hgh TO hgh_runtime;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA hgh TO hgh_runtime;
REVOKE UPDATE, DELETE, TRUNCATE ON hgh.events FROM hgh_runtime;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON hgh.hgh_migrations FROM hgh_runtime;
COMMIT;
```

For serving traffic use `APP_ENV=prod`, `DEMO_MODE=false`, the restricted runtime login and the remaining settings in `deploy/staging.env.example`. Leave `DATABASE_ADMIN_URL` unset. Production startup verifies tables, columns, migration history and triggers without running DDL. Shop read isolation is enforced by the backend. Composite foreign keys also prevent linking a job or event to a different shop's worker. The database login is shared across shops.

## Disposable recovery drill

```bash
POSTGRES_IMAGE=postgres:18-alpine bash scripts/check_postgres.sh
```

The script starts a new container with a random local port and a database named `hgh_test`. It exercises the gold lifecycle, concurrent issues, retries, shop isolation, integrity constraints, migration from a populated schema and webhook process crashes. It restarts PostgreSQL, dumps the synthetic database, restores it into a second database, reapplies limited grants, compares ordered event hashes and verifies each chain. It also recovers the original owner session, worker PIN, parchi link and scale photo digest from separate test files. The container and temporary files are removed on exit.

For a hosted recovery, use a compatible `pg_dump` with `--format=custom --schema=hgh --no-acl` and a protected libpq service file. Preserve uploads, signing key and PIN pepper separately. Restore to a clean target with `pg_restore --exit-on-error --no-owner --no-acl` as the designated schema owner with permission to create the schema. Reapply the role settings and grants, compare event counts, head hashes and independent receipt witnesses, verify each shop with `uv run python -m app.cli verify SHOP_ID` and check uploads before switching traffic. To roll back an incompatible release, point the previous build at the verified pre-upgrade restore while writers remain stopped. The local drill does not establish an off-site recovery time or a production backup schedule.
