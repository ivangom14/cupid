-- Runs once, on first initialisation of the data volume.
-- Test database used by the API test-suite (TEST_DATABASE_URL). Owned by the POSTGRES_USER role.
SELECT format('CREATE DATABASE cupid_test OWNER %I', current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'cupid_test')\gexec
