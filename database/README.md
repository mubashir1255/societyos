# Database and private file storage

Local SQLite is generated at `database/local.sqlite3`. Private uploads live under `database/private_media/tenants/<society-id>/…`. Neither is included in the source ZIP. Do not expose this directory from a web server. Django authorizes every file download.

The authoritative schema remains in `backend/apps/*/migrations/`; this preserves Django's app labels and the existing database migration history. No destructive schema rewrite was introduced. Use `backend/manage.py migrate` rather than manually creating tables.

## Existing installations

1. Back up the existing database, original environment settings and entire media directory. Verify the backup can be restored in an isolated staging environment.
2. Copy this project into a separate directory. Configure `backend/.env` using the existing database engine and credentials. Retain the existing `SECRET_KEY` if you need session continuity; the new cookie names intentionally require browser sign-in again.
3. For MySQL, install `backend/requirements-production.txt`, set `DB_ENGINE=mysql`, and preserve DB_NAME/DB_USER/DB_PASSWORD/DB_HOST/DB_PORT. Do not run demo seeding against an existing real database.
4. Copy the existing media tree into `database/private_media/` **without changing relative paths** (or set MEDIA_ROOT to the existing absolute media path). Database file fields store those relative paths.
5. Run `manage.py migrate --plan`, review it, then run `manage.py migrate`. Run the application on staging and compare record counts, invoice balances, file access and permissions before switching traffic.
6. Set `PUBLIC_ORIGIN` to the new frontend URL. Previously issued QR images contain the old URL; regenerate them or keep a compatible redirect on the old hostname. API tokens now expire after 24 hours and rotate at sign-in; mobile clients must handle reauthentication.

SQLite is suitable for a local demonstration. Production settings require MySQL for transaction and row-lock behavior. Do not treat SQLite as the concurrency validation environment.

For production backups, use consistent MySQL snapshots/dumps plus a matching private media snapshot. Encrypt backups, retain multiple generations off-server, limit access and schedule restore drills. Do not copy a live MySQL data volume as if it were a single file. For horizontal workers on multiple hosts, provide a shared private filesystem with reliable locking and consistent paths, or implement and test an object-storage adapter **together with storage-quota accounting**. The existing quota accounting deliberately uses filesystem size and cannot simply be switched to S3 unchanged.
