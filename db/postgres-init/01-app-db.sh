#!/bin/bash
# Creates Django's app database and login on the Postgres container (DEC-027, DEC-033).
# Runs once, on first boot of an empty pg_data volume. Creates only `app`; `auth` comes in its own slice.
# CREATEDB lets pytest create its test database (DEC-027 / B03 acceptance).
set -euo pipefail

: "${APP_DB_NAME:?APP_DB_NAME must be set}"
: "${APP_DB_USER:?APP_DB_USER must be set}"
: "${APP_DB_PASSWORD:?APP_DB_PASSWORD must be set}"

# psql variables quote identifiers (:"name") and literals (:'name') safely, so no manual escaping is needed.
psql -v ON_ERROR_STOP=1 \
  -v app_db_name="$APP_DB_NAME" \
  -v app_db_user="$APP_DB_USER" \
  -v app_db_password="$APP_DB_PASSWORD" \
  --username "$POSTGRES_USER" --dbname postgres <<'SQL'
CREATE ROLE :"app_db_user" LOGIN CREATEDB PASSWORD :'app_db_password';
CREATE DATABASE :"app_db_name" OWNER :"app_db_user";
SQL
