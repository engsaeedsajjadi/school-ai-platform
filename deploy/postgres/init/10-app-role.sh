#!/bin/sh
# Runs once, when the PostgreSQL data volume is first created (docker-entrypoint-initdb.d).
# Creates the runtime role the API connects as. It is not a superuser and cannot bypass
# row-level security, so tenant isolation policies apply to every API query.
# Table privileges are granted after migrations by `school-api grant-app-role`.
set -eu

: "${SCHOOL_APP_DB_USER:?set SCHOOL_APP_DB_USER}"
: "${SCHOOL_APP_DB_PASSWORD:?set SCHOOL_APP_DB_PASSWORD}"

# psql variables are quoted by psql itself (:"name" for identifiers, :'name' for literals).
psql -v ON_ERROR_STOP=1 \
  -v app_user="$SCHOOL_APP_DB_USER" \
  -v app_password="$SCHOOL_APP_DB_PASSWORD" \
  -v db_name="$POSTGRES_DB" \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE :"app_user" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD :'app_password';
GRANT CONNECT ON DATABASE :"db_name" TO :"app_user";
SQL
