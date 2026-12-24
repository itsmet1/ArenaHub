#!/bin/sh
# Bring the database up to the latest migration, then start the API (or run the given command,
# e.g. `python -m app.seed`). Set ARENAHUB_MIGRATE_ON_START=0 to migrate by hand instead.
set -e
if [ "${ARENAHUB_MIGRATE_ON_START:-1}" = "1" ]; then
  python -m alembic -c alembic.ini upgrade head
fi
exec "$@"
