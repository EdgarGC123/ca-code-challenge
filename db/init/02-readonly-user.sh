#!/bin/bash
# Creates the importer's SELECT-only MariaDB user (DEC-001, DEC-002).
# Runs once, on first boot of an empty db volume, after 01-dump.sql.
# Never touches db/dump.sql. The user gets SELECT on the WordPress database and nothing else.
set -euo pipefail

: "${MYSQL_ROOT_PASSWORD:?MYSQL_ROOT_PASSWORD must be set}"
: "${MYSQL_DATABASE:?MYSQL_DATABASE must be set}"
: "${LEGACY_DB_USER:?LEGACY_DB_USER must be set}"
: "${LEGACY_DB_PASSWORD:?LEGACY_DB_PASSWORD must be set}"

# Escape single quotes so the password cannot break out of the SQL string literal.
legacy_password_sql="${LEGACY_DB_PASSWORD//\'/\'\'}"

mariadb -uroot -p"$MYSQL_ROOT_PASSWORD" <<SQL
CREATE USER IF NOT EXISTS '$LEGACY_DB_USER'@'%' IDENTIFIED BY '$legacy_password_sql';
GRANT SELECT ON \`$MYSQL_DATABASE\`.* TO '$LEGACY_DB_USER'@'%';
SQL
