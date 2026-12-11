#!/bin/bash
# Replica en streaming: clona el primario la primera vez y arranca en modo hot_standby
set -e
export PGDATA=${PGDATA:-/var/lib/postgresql/data}

until pg_isready -h db-primary -U postgres -d streamflix; do
  echo "Esperando al primario..."; sleep 2
done

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "Clonando el primario con pg_basebackup..."
  mkdir -p "$PGDATA"
  chown -R postgres:postgres "$PGDATA"
  chmod 700 "$PGDATA"
  PGPASSWORD="$REPLICATION_PASSWORD" gosu postgres pg_basebackup \
    -h db-primary -U replicator -D "$PGDATA" -R -X stream -P
fi

exec docker-entrypoint.sh postgres -c hot_standby=on
