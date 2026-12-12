#!/bin/sh
# Runs once, when the PostgreSQL data volume is first created (docker-entrypoint-initdb.d).
# pgvector stores the embeddings of the AI knowledge index (ADR-0021). Migration 0014 also
# runs CREATE EXTENSION IF NOT EXISTS, which needs no privilege once the extension exists, so
# a managed database where the migrator is not allowed to create extensions works when an
# administrator has run this once.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -c "CREATE EXTENSION IF NOT EXISTS vector"
