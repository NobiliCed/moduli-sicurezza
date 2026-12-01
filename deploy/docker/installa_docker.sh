#!/usr/bin/env bash
# =====================================================================
#  Moduli sicurezza e ambiente — installazione / aggiornamento
#  su server Docker con reverse proxy Caddy + login unico Authelia
#
#  Uso (dalla cartella estratta del pacchetto "infortuni"):
#     sudo bash deploy/docker/installa_docker.sh                   # installa o aggiorna
#     sudo bash deploy/docker/installa_docker.sh ~/nob_infortuni.sql   # prima installazione con i dati
#
#  Alla prima installazione chiede nome host e amministratori (oppure:
#     sudo APP_HOST=sicurezza.azienda.it ADMIN_UTENTI=mario.rossi bash deploy/docker/installa_docker.sh)
#
#  Si può rilanciare: aggiorna il codice e ricostruisce l'immagine,
#  mantiene .env, segreti e database.
# =====================================================================
set -euo pipefail

STACK=/data/stacks/nobili-infortuni
PROXY_STACK=/data/stacks/nobili-proxy
AUTH_STACK=/data/stacks/nobili-authldap
SITO=nobili-infortuni.caddy

DUMP="${1:-}"
PKG="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DOCKER_DIR="$PKG/deploy/docker"
PROPRIETARIO="${SUDO_USER:-root}"

verde()  { printf '\033[32m%s\033[0m\n' "$*"; }
giallo() { printf '\033[33m%s\033[0m\n' "$*"; }
rosso()  { printf '\033[31m%s\033[0m\n' "$*" >&2; }
passo()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }

[[ $EUID -eq 0 ]] || { rosso "Esegui con sudo."; exit 1; }
[[ -f "$PKG/app.py" && -f "$PKG/Dockerfile" ]] || { rosso "Pacchetto incompleto in $PKG"; exit 1; }
[[ -z "$DUMP" || -f "$DUMP" ]] || { rosso "Dump non trovato: $DUMP"; exit 1; }
docker network inspect proxy >/dev/null 2>&1 || { rosso "Rete docker 'proxy' assente: avvia prima lo stack nobili-proxy."; exit 1; }
[[ -d "$PROXY_STACK/sites" ]] || { rosso "Non trovo $PROXY_STACK/sites"; exit 1; }

# ----------------------------------------------------------------------
passo "1/6 Cartelle dello stack in $STACK"
mkdir -p "$STACK"/{app,initdb,data/mysql,secrets,backup}
rsync -a --delete \
  --exclude '.env' --exclude 'venv/' --exclude '__pycache__/' --exclude '_non_pubblicare/' \
  --exclude 'deploy/' --exclude '*.bat' --exclude 'backup_nobili.sql' --exclude 'ps.txt' \
  --exclude '.git/' --exclude '.github/' --exclude 'tests/' --exclude 'docs/' --exclude '.pytest_cache/' \
  "$PKG"/ "$STACK/app/"
cp "$DOCKER_DIR/docker-compose.yml" "$DOCKER_DIR/.env.example" "$DOCKER_DIR/backup.sh" "$STACK/"
chmod 750 "$STACK/backup.sh"
verde "Codice aggiornato in $STACK/app"

# ----------------------------------------------------------------------
passo "2/6 Configurazione e segreti"
if [[ ! -f "$STACK/.env" ]]; then
  cp "$STACK/.env.example" "$STACK/.env"
  AUTH_HOST=$(grep -E '^AUTH_HOST=' "$PROXY_STACK/.env" 2>/dev/null | cut -d= -f2- | tr -d '"'"'" || true)
  if [[ -n "$AUTH_HOST" ]]; then
    sed -i "s|^AUTH_LOGOUT_URL=.*|AUTH_LOGOUT_URL=https://$AUTH_HOST/logout|" "$STACK/.env"
    verde "Logout verso il portale https://$AUTH_HOST/logout"
  else
    giallo "AUTH_HOST non trovato: imposta AUTH_LOGOUT_URL in $STACK/.env"
  fi
  verde "Creato $STACK/.env"
else
  giallo "$STACK/.env esiste già: lo mantengo"
fi
valore_env() { { grep -E "^$1=" "$STACK/.env" || true; } | tail -1 | cut -d= -f2- | tr -d "\"'" ; }
imposta_env() { if grep -qE "^$1=" "$STACK/.env"; then sed -i "s|^$1=.*|$1=$2|" "$STACK/.env"; else echo "$1=$2" >> "$STACK/.env"; fi; }

HOST_APP=$(valore_env APP_HOST)
if [[ -z "$HOST_APP" ]]; then
  HOST_APP="${APP_HOST:-}"
  [[ -n "$HOST_APP" ]] || read -r -p "Nome host del sito (es. sicurezza.azienda.it): " HOST_APP
  [[ "$HOST_APP" =~ ^[A-Za-z0-9.-]+$ ]] || { rosso "Nome host non valido"; exit 1; }
  imposta_env APP_HOST "$HOST_APP"
fi
ADMIN=$(valore_env ADMIN_UTENTI)
if [[ -z "$ADMIN" ]]; then
  ADMIN="${ADMIN_UTENTI:-}"
  [[ -n "$ADMIN" ]] || read -r -p "Amministratori (utenti di dominio separati da virgola, es. mario.rossi): " ADMIN
  if [[ -n "$ADMIN" ]]; then imposta_env ADMIN_UTENTI "${ADMIN// /}"; else giallo "Nessun amministratore: nessuno vedrà tutte le schede finché non imposti ADMIN_UTENTI in $STACK/.env"; fi
fi
verde "Sito: https://$HOST_APP/   Amministratori: $(valore_env ADMIN_UTENTI)"

genera() {  # genera un segreto solo se manca
  local F="$STACK/secrets/$1"
  if [[ ! -s "$F" ]]; then
    python3 -c "import secrets,string;a=string.ascii_letters+string.digits;print(''.join(secrets.choice(a) for _ in range($2)))" > "$F"
    verde "Generato secrets/$1"
  fi
}
genera db_password.txt 32
genera db_root_password.txt 32
genera secret_key.txt 64
# la cartella è chiusa sul server; i file devono essere leggibili dai container (utente mysql e app)
chmod 700 "$STACK/secrets"; chmod 644 "$STACK"/secrets/*.txt; chown root:root -R "$STACK/secrets"

# ----------------------------------------------------------------------
passo "3/6 Dati iniziali"
if [[ -n "$DUMP" ]]; then
  if [[ -n "$(ls -A "$STACK/data/mysql" 2>/dev/null)" ]]; then
    giallo "Il database esiste già: dump IGNORATO (si importa solo alla prima installazione)."
  else
    cp "$DUMP" "$STACK/initdb/01-dati.sql"
    chmod 644 "$STACK/initdb/01-dati.sql"
    verde "Dump pronto: verrà importato al primo avvio del database"
  fi
fi

chown -R "$PROPRIETARIO": "$STACK/app" "$STACK/initdb" "$STACK/docker-compose.yml" "$STACK/.env.example" "$STACK/backup.sh" "$STACK/backup"
chown "$PROPRIETARIO": "$STACK" "$STACK/.env"; chmod 640 "$STACK/.env"

# ----------------------------------------------------------------------
passo "4/6 Build e avvio dei container"
cd "$STACK"
docker compose build --pull app
docker compose up -d
echo "Attendo che app e database siano pronti (al primo avvio l'import può richiedere un minuto)..."
for _ in $(seq 1 60); do
  STATO=$(docker inspect -f '{{.State.Health.Status}}' nobili-infortuni 2>/dev/null || echo "?")
  [[ "$STATO" == "healthy" ]] && break
  sleep 5
done
if [[ "$STATO" == "healthy" ]]; then
  verde "nobili-infortuni: healthy"
else
  rosso "L'app non risulta pronta (stato: $STATO). Ultimi log:"
  docker compose logs --tail 40 app db
  exit 1
fi
# il dump serve solo al primo avvio: non lasciarlo sul disco
if [[ -f "$STACK/initdb/01-dati.sql" ]]; then
  rm -f "$STACK/initdb/01-dati.sql"
  verde "Dump importato e rimosso da initdb/"
fi
docker exec nobili-infortuni-db sh -c 'mysql -N -uroot -p"$(cat /run/secrets/db_root_password)" "$MYSQL_DATABASE" -e "SELECT CONCAT(COUNT(*), \" schede nel database\") FROM moduli"' 2>/dev/null || true

# ----------------------------------------------------------------------
passo "5/6 Reverse proxy Caddy ($HOST_APP)"
DEST="$PROXY_STACK/sites/$SITO"
NUOVO=$(mktemp)
sed "s|__APP_HOST__|$HOST_APP|g" "$DOCKER_DIR/sites/sito.caddy.template" > "$NUOVO"
if [[ -f "$DEST" ]] && ! cmp -s "$NUOVO" "$DEST"; then
  cp "$DEST" "$DEST.bak.$(date +%Y%m%d%H%M)"; giallo "Salvata copia del vecchio $SITO"
fi
mv "$NUOVO" "$DEST"; chmod 644 "$DEST"
chown --reference="$PROXY_STACK/sites" "$DEST" 2>/dev/null || true
if docker compose -f "$PROXY_STACK/docker-compose.yml" exec -T caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/tmp/caddy_validate.log 2>&1; then
  docker compose -f "$PROXY_STACK/docker-compose.yml" exec -T caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
  verde "Caddy ricaricato con il sito $HOST_APP"
else
  rosso "Configurazione Caddy non valida: tolgo $SITO e lascio il proxy com'era."
  tail -20 /tmp/caddy_validate.log >&2
  rm -f "$DEST"; exit 1
fi

# ----------------------------------------------------------------------
passo "6/6 Backup giornaliero e verifiche"
cat > /etc/cron.d/nobili-infortuni-backup <<CRON
# Backup database Moduli sicurezza NOBILI (conserva 30 giorni in $STACK/backup)
30 1 * * * root $STACK/backup.sh >> /var/log/nobili-infortuni-backup.log 2>&1
CRON
verde "Backup pianificato ogni notte alle 01:30 in $STACK/backup"

if getent hosts "$HOST_APP" >/dev/null; then
  verde "DNS: $HOST_APP -> $(getent hosts "$HOST_APP" | awk '{print $1}' | head -1)"
else
  giallo "DNS: $HOST_APP non risolve ancora: aggiungi nel DNS aziendale il record A verso questo server ($(hostname -I | awk '{print $1}'))"
fi
CODE=$(curl -sk -o /dev/null -w '%{http_code}' --resolve "$HOST_APP:443:127.0.0.1" "https://$HOST_APP/" || true)
case "$CODE" in
  302|303|401) verde "Proxy OK: senza login si viene mandati al portale Authelia (HTTP $CODE)";;
  200) giallo "HTTP 200 senza login: controlla che il sito importi 'login_ad'";;
  403) giallo "HTTP 403: Authelia nega l'accesso. Aggiungi la regola per $HOST_APP (vedi LEGGIMI)";;
  *)   giallo "Risposta HTTP $CODE (il certificato potrebbe essere ancora in emissione: riprova tra un minuto)";;
esac

if [[ -f "$AUTH_STACK/config/configuration.yml" ]] \
   && ! grep -qs "$HOST_APP" "$AUTH_STACK/config/configuration.yml" "$AUTH_STACK/.env"; then
  giallo "Authelia: $HOST_APP non compare né in configuration.yml né nel .env di $AUTH_STACK (manca la regola di accesso?)"
fi

cat <<FINE

$(verde "Fatto.")
  Sito:        https://$HOST_APP/
  Stack:       $STACK   (docker compose logs -f app)
  Config:      $STACK/.env      Segreti: $STACK/secrets/
  Backup:      $STACK/backup    (manuale: sudo $STACK/backup.sh)
FINE
