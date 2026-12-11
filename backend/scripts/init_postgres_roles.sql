-- Idempotent role and database provisioning for SanMitra AgentCloud (PostgreSQL 16).
-- Run once as a PostgreSQL administrator (superuser) during environment setup.
-- Pass passwords via psql -v migrator_password=... -v app_password=... before running.

SELECT format(
    'CREATE ROLE agentcloud_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L',
    :'migrator_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_migrator')\gexec

SELECT format(
    'CREATE ROLE agentcloud_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L',
    :'app_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_app')\gexec

SELECT 'CREATE DATABASE agentcloud_dev OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_dev')\gexec

SELECT 'CREATE DATABASE agentcloud_test OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_test')\gexec

GRANT CONNECT ON DATABASE agentcloud_dev TO agentcloud_app;
GRANT CONNECT ON DATABASE agentcloud_test TO agentcloud_app;
