-- Idempotent role and database provisioning for SanMitra AgentCloud (PostgreSQL 16).
-- Operates ONLY on dedicated AgentCloud roles and databases (agentcloud_dev, agentcloud_test).
-- Validates existing role attributes and database ownership; fails safely on unexpected state.
-- Does NOT modify existing SanMitra product databases, pg_hba.conf, or administrator passwords.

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

SELECT format(
    'CREATE ROLE agentcloud_auth_sync LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L',
    :'auth_sync_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_auth_sync')\gexec

-- Dedicated least-privilege operator role for commercial entitlement provisioning (ED-01).
SELECT format(
    'CREATE ROLE agentcloud_entitlement_ops LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L',
    :'entitlement_ops_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_entitlement_ops')\gexec

-- Dedicated NOLOGIN least-privilege owner for SECURITY DEFINER functions (SR-04).
SELECT 'CREATE ROLE agentcloud_security_definer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentcloud_security_definer')\gexec

-- FR-04: Validate existing role attributes so unexpected privileges cause a safe failure.
DO $$
DECLARE
    r RECORD;
BEGIN
    FOR r IN
        SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
          FROM pg_roles
         WHERE rolname IN (
             'agentcloud_migrator',
             'agentcloud_app',
             'agentcloud_auth_sync',
             'agentcloud_entitlement_ops',
             'agentcloud_security_definer'
         )
    LOOP
        IF r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolbypassrls THEN
            RAISE EXCEPTION 'Role % has unexpected elevated privileges', r.rolname;
        END IF;
        IF r.rolname = 'agentcloud_security_definer' AND r.rolcanlogin THEN
            RAISE EXCEPTION 'Role agentcloud_security_definer must be NOLOGIN';
        END IF;
        IF r.rolname <> 'agentcloud_security_definer' AND NOT r.rolcanlogin THEN
            RAISE EXCEPTION 'Role % must allow LOGIN', r.rolname;
        END IF;
    END LOOP;
END
$$;

-- Allow agentcloud_migrator to transfer function ownership (ALTER FUNCTION ... OWNER TO)
-- without inheriting privileges or allowing agentcloud_app/agentcloud_auth_sync access.
GRANT agentcloud_security_definer TO agentcloud_migrator WITH INHERIT FALSE, SET TRUE;

SELECT 'CREATE DATABASE agentcloud_dev OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_dev')\gexec

SELECT 'CREATE DATABASE agentcloud_test OWNER agentcloud_migrator'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agentcloud_test')\gexec

-- FR-04: Validate ownership of AgentCloud databases before granting access.
DO $$
DECLARE
    d RECORD;
BEGIN
    FOR d IN
        SELECT db.datname, pg_get_userbyid(db.datdba) AS owner_name
          FROM pg_database db
         WHERE db.datname IN ('agentcloud_dev', 'agentcloud_test')
    LOOP
        IF d.owner_name <> 'agentcloud_migrator' THEN
            RAISE EXCEPTION 'Database % has unexpected owner % (expected agentcloud_migrator)', d.datname, d.owner_name;
        END IF;
    END LOOP;
END
$$;

-- FR-04: Revoke default PUBLIC database connection privileges and grant explicitly.
REVOKE ALL ON DATABASE agentcloud_dev FROM PUBLIC;
REVOKE ALL ON DATABASE agentcloud_test FROM PUBLIC;

GRANT CONNECT ON DATABASE agentcloud_dev TO agentcloud_migrator, agentcloud_app, agentcloud_auth_sync, agentcloud_entitlement_ops;
GRANT CONNECT ON DATABASE agentcloud_test TO agentcloud_migrator, agentcloud_app, agentcloud_auth_sync, agentcloud_entitlement_ops;
