#!/bin/bash
# Database initialization script for Docker entrypoint
# Runs on container startup to apply migrations

set -e

echo "Waiting for PostgreSQL to be ready..."
until pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"; do
    sleep 1
done

echo "PostgreSQL is ready. Running Alembic migrations..."

# Run alembic upgrade head
cd /alembic
alembic upgrade head

echo "Migrations completed successfully!"