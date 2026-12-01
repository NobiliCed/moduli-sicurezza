#!/usr/bin/env bash
# Backup giornaliero del database dei moduli sicurezza (conserva 30 giorni)
# Pianificato da /etc/cron.d/nobili-infortuni-backup
set -euo pipefail
CARTELLA="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/backup"
mkdir -p "$CARTELLA"
chmod 700 "$CARTELLA"
FILE="$CARTELLA/nob_infortuni_$(date +%Y%m%d_%H%M).sql.gz"
docker exec nobili-infortuni-db sh -c 'exec mysqldump -uroot -p"$(cat /run/secrets/db_root_password)" --single-transaction --routines --triggers "$MYSQL_DATABASE"' 2>/dev/null | gzip > "$FILE"
[[ $(stat -c %s "$FILE") -gt 500 ]] || { echo "Backup vuoto o fallito: $FILE" >&2; exit 1; }
chmod 600 "$FILE"
find "$CARTELLA" -name 'nob_infortuni_*.sql.gz' -mtime +30 -delete
