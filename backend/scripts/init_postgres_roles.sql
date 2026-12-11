-- Idempotent role and database provisioning for SanMitra AgentCloud (PostgreSQL 16).
-- Operates ONLY on dedicated AgentCloud roles and databases (agentcloud_dev, agentcloud_test).
-- Does NOT modify existing SanMitra product databases, pg_hba.conf, or administrator passwords.
-- Run once as a PostgreSQL administrator (superuser) via:
--   psql -h localhost -p 5432 -U postgres -d postgres -v ON_ERROR_STOP=1 -v migrator_password=... -v app_password=... -f backend/scripts/init_postgres_roles.sql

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

-- Dedicated NOLOGIN least-privilege owner for SECURITY DEFINER functions (SR-04).
SELECT 'CREATE ROLE agentcloud_security_definer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_security_definer')\gexec

-- Allow agentcloud_migrator to transfer function ownership (ALTER FUNCTION ... OWNER TO)
-- without inheriting privileges or allowing agentcloud_app access.
GRANT agentcloud_security_definer TO agentcloud_migrator WITH INHERIT FALSE, SET TRUE;

SELECT 'CREATE DATABASE agentcloud_dev OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_dev')\gexec

SELECT 'CREATE DATABASE agentcloud_test OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_test')\gexec

GRANT CONNECT ON DATABASE agentcloud_dev TO agentcloud_app;
GRANT CONNECT ON DATABASE agentcloud_test TO agentcloud_app;
