-- Idempotent role and database provisioning for SanMitra AgentCloud (PostgreSQL 16).
-- Run once as a PostgreSQL administrator (superuser) during environment setup.
-- Replace placeholder passwords via psql -v or secure local environment before running.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_migrator') THEN
        CREATE ROLE agentcloud_migrator
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOBYPASSRLS
            PASSWORD :'migrator_password';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_app') THEN
        CREATE ROLE agentcloud_app
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOBYPASSRLS
            PASSWORD :'app_password';
    END IF;
END
$$;

SELECT 'CREATE DATABASE agentcloud_dev OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_dev')\gexec

SELECT 'CREATE DATABASE agentcloud_test OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_test')\gexec

GRANT CONNECT ON DATABASE agentcloud_dev TO agentcloud_app;
GRANT CONNECT ON DATABASE agentcloud_test TO agentcloud_app;
