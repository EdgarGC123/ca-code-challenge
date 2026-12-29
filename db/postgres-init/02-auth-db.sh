#!/bin/bash
# Creates the auth service's database and login on the Postgres container (DEC-027, DEC-033).
# Runs once, on first boot of an empty pg_data volume, after 01-app-db.sh. Creates only `auth`.
# CREATEDB lets pytest create its test database (DEC-027 / B55 acceptance).
set -euo pipefail

: "${AUTH_DB_NAME:?AUTH_DB_NAME must be set}"
: "${AUTH_DB_USER:?AUTH_DB_USER must be set}"
: "${AUTH_DB_PASSWORD:?AUTH_DB_PASSWORD must be set}"

# psql variables quote identifiers (:"name") and literals (:'name') safely, so no manual escaping is needed.
psql -v ON_ERROR_STOP=1 \
  -v auth_db_name="$AUTH_DB_NAME" \
  -v auth_db_user="$AUTH_DB_USER" \
  -v auth_db_password="$AUTH_DB_PASSWORD" \
  --username "$POSTGRES_USER" --dbname postgres <<'SQL'
CREATE ROLE :"auth_db_user" LOGIN CREATEDB PASSWORD :'auth_db_password';
CREATE DATABASE :"auth_db_name" OWNER :"auth_db_user";
SQL
