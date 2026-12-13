-- Runs once, on first initialisation of the data volume (docker-entrypoint-initdb.d).
-- Phase 5 development databases (never the app's data): `cupid_bench` for `make matchmaking-bench`
-- and `cupid_e2e5` for `make matchmaking-e2e`; Phase 6: `cupid_e2e6` for `make evaluations-e2e`. Existing volumes: `make matchmaking-bench-db`.
SELECT format('CREATE DATABASE cupid_bench OWNER %I', current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'cupid_bench')\gexec
SELECT format('CREATE DATABASE cupid_e2e5 OWNER %I', current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'cupid_e2e5')\gexec
SELECT format('CREATE DATABASE cupid_e2e6 OWNER %I', current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'cupid_e2e6')\gexec
\connect cupid_bench
CREATE EXTENSION IF NOT EXISTS postgis;
\connect cupid_e2e5
CREATE EXTENSION IF NOT EXISTS postgis;
\connect cupid_e2e6
CREATE EXTENSION IF NOT EXISTS postgis;
