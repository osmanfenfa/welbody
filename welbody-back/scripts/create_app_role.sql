-- Creates the role the API connects as. Row-level security only applies to roles
-- that are neither superusers nor BYPASSRLS, so the app must not use the owner/superuser.
--
-- Run once as a superuser (or the database owner), connected to the Welbody database:
--   psql "$OWNER_DATABASE_URL" -v app_password="'a-strong-password'" -f scripts/create_app_role.sql
--
-- Then:
--   alembic upgrade head        -> keep running migrations with the OWNER url
--   DATABASE_URL for the API    -> postgresql://welbody_app:<password>@host:5432/<db>

CREATE ROLE welbody_app LOGIN PASSWORD :app_password NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;

GRANT CONNECT ON DATABASE :"DBNAME" TO welbody_app;
GRANT USAGE ON SCHEMA public TO welbody_app;

-- Data access only: no CREATE, ALTER, DROP or TRUNCATE.
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO welbody_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO welbody_app;

-- Tables and sequences that future migrations create (as the current role) get the same grants.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO welbody_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO welbody_app;
