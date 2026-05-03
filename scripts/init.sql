-- PostgreSQL init: extensions and tuning
CREATE EXTENSION IF NOT EXISTS pgcrypto;
ALTER SYSTEM SET autovacuum_vacuum_scale_factor = '0.05';
SELECT pg_reload_conf();
