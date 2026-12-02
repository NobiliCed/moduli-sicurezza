#!/usr/bin/env bash
# =====================================================================
#  Installazione / aggiornamento "Moduli sicurezza" NOBILI su Ubuntu
#  (server con Apache e MySQL già usati da altre applicazioni PHP)
#
#  Uso (dalla cartella estratta del pacchetto):
#     sudo bash deploy/installa_server.sh                 # installa o aggiorna
#     sudo bash deploy/installa_server.sh dump.sql        # ...e importa i dati
#
#  Lo script si può rilanciare: aggiorna il codice, mantiene .env e dati.
#  Non modifica i VirtualHost esistenti: aggiunge solo un file in conf-available.
# =====================================================================
set -euo pipefail

# --- Parametri ---------------------------------------------------------
APP_DIR=/opt/nobili/infortuni          # fuori da /var/www: Apache non può servire .env o i sorgenti
APP_USER=nobili
SERVICE=nobili-infortuni
PORT=8010                              # porta interna di gunicorn (solo 127.0.0.1)
URL_PATH=/infortuni                    # http://<server>/infortuni/
DB_NAME=nob_infortuni
DB_USER=nobili_app
DC_IP=${DC_IP:-}                       # domain controller da verificare (facoltativo)
# ----------------------------------------------------------------------

DUMP="${1:-}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

verde()  { printf '\033[32m%s\033[0m\n' "$*"; }
giallo() { printf '\033[33m%s\033[0m\n' "$*"; }
rosso()  { printf '\033[31m%s\033[0m\n' "$*" >&2; }
passo()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }

[[ $EUID -eq 0 ]] || { rosso "Esegui con sudo."; exit 1; }
[[ -f "$SRC/app.py" && -f "$SRC/.env.example" ]] || { rosso "Non trovo app.py in $SRC"; exit 1; }
[[ -z "$DUMP" || -f "$DUMP" ]] || { rosso "File di dump non trovato: $DUMP"; exit 1; }
command -v mysql >/dev/null || { rosso "MySQL/MariaDB non trovato: questo script usa quello già presente sul server."; exit 1; }
command -v apache2ctl >/dev/null || { rosso "Apache non trovato."; exit 1; }

# ----------------------------------------------------------------------
passo "1/8 Pacchetti di sistema (solo Python, nessun impatto su PHP)"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv python3-pip rsync curl netcat-openbsd >/dev/null
python3 --version

# ----------------------------------------------------------------------
passo "2/8 Utente di servizio '$APP_USER' e cartella $APP_DIR"
if ! id "$APP_USER" >/dev/null 2>&1; then
  useradd --system --home-dir "$APP_DIR" --no-create-home --shell /usr/sbin/nologin "$APP_USER"
  verde "Creato utente $APP_USER"
fi
mkdir -p "$APP_DIR"
rsync -a --delete \
  --exclude '.env' --exclude 'venv/' --exclude '__pycache__/' --exclude '_non_pubblicare/' \
  --exclude 'deploy/' --exclude '*.bat' --exclude 'backup_nobili.sql' --exclude 'ps.txt' \
  --exclude '.git/' --exclude '.github/' --exclude 'tests/' --exclude 'docs/' --exclude '.pytest_cache/' \
  "$SRC"/ "$APP_DIR"/
verde "Codice copiato in $APP_DIR"

# ----------------------------------------------------------------------
passo "3/8 Ambiente Python (venv) e librerie"
[[ -x "$APP_DIR/venv/bin/python" ]] || python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install -q --upgrade pip
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"
"$APP_DIR/venv/bin/pip" list 2>/dev/null | grep -i -E '^(flask|gunicorn|ldap3|fpdf2|mysql-connector-python) '

# ----------------------------------------------------------------------
passo "4/8 Configurazione .env"
ENV="$APP_DIR/.env"
if [[ ! -f "$ENV" ]]; then
  cp "$APP_DIR/.env.example" "$ENV"
  SK=$(python3 -c "import secrets;print(secrets.token_hex(32))")
  DBP=$(python3 -c "import secrets,string;a=string.ascii_letters+string.digits;print(''.join(secrets.choice(a) for _ in range(32)))")
  sed -i -e "s|^SECRET_KEY=.*|SECRET_KEY=$SK|" \
         -e "s|^DB_PASSWORD=.*|DB_PASSWORD=$DBP|" \
         -e "s|^DB_NAME=.*|DB_NAME=$DB_NAME|" \
         -e "s|^DB_USER=.*|DB_USER=$DB_USER|" "$ENV"
  verde "Creato $ENV con chiave di sessione e password database casuali"
else
  giallo "$ENV esiste già: lo mantengo"
fi
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
chmod 600 "$ENV"
DB_PASSWORD=$(grep -E '^DB_PASSWORD=' "$ENV" | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//")

# ----------------------------------------------------------------------
passo "5/8 Database $DB_NAME e utente $DB_USER"
DBP_SQL=${DB_PASSWORD//\'/\'\'}
mysql <<SQL
CREATE DATABASE IF NOT EXISTS \`$DB_NAME\` DEFAULT CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS '$DB_USER'@'localhost' IDENTIFIED BY '$DBP_SQL';
ALTER USER '$DB_USER'@'localhost' IDENTIFIED BY '$DBP_SQL';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON \`$DB_NAME\`.* TO '$DB_USER'@'localhost';
FLUSH PRIVILEGES;
SQL
verde "Database e utente pronti"

if [[ -n "$DUMP" ]]; then
  RIGHE=$(mysql -N -e "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='$DB_NAME' AND TABLE_NAME='moduli'")
  if [[ "$RIGHE" != "0" ]] && [[ "$(mysql -N -e "SELECT COUNT(*) FROM \`$DB_NAME\`.moduli")" != "0" ]]; then
    giallo "La tabella moduli contiene già dati: import del dump SALTATO (per non sovrascrivere)."
  else
    TMP=$(mktemp)
    cp "$DUMP" "$TMP"
    if mysql -V | grep -qi mariadb; then
      # i dump di MySQL 8 usano una collation che MariaDB non conosce
      sed -i 's/utf8mb4_0900_ai_ci/utf8mb4_unicode_ci/g' "$TMP"
    fi
    mysql "$DB_NAME" < "$TMP"
    rm -f "$TMP"
    verde "Dump importato: $(mysql -N -e "SELECT COUNT(*) FROM \`$DB_NAME\`.moduli") schede, $(mysql -N -e "SELECT COUNT(*) FROM \`$DB_NAME\`.amministratori") account locali"
  fi
fi

# ----------------------------------------------------------------------
passo "6/8 Servizio systemd $SERVICE (gunicorn su 127.0.0.1:$PORT)"
if ss -ltn "( sport = :$PORT )" | grep -q LISTEN && ! systemctl is-active --quiet "$SERVICE"; then
  rosso "La porta $PORT è già usata da un altro programma: cambia PORT in cima allo script."; exit 1
fi
cat > /etc/systemd/system/$SERVICE.service <<UNIT
[Unit]
Description=Gunicorn - NOBILI moduli infortuni/addestramento
After=network.target mysql.service mariadb.service

[Service]
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_DIR
Environment="PATH=$APP_DIR/venv/bin"
ExecStart=$APP_DIR/venv/bin/gunicorn --workers 2 --bind 127.0.0.1:$PORT --access-logfile - app:app
Restart=always
RestartSec=3
NoNewPrivileges=true
ProtectSystem=full
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable -q "$SERVICE"
systemctl restart "$SERVICE"
sleep 3
systemctl is-active --quiet "$SERVICE" || { rosso "Il servizio non parte. Log:"; journalctl -u "$SERVICE" -n 40 --no-pager; exit 1; }
verde "Servizio attivo"

# ----------------------------------------------------------------------
passo "7/8 Apache: proxy su $URL_PATH/"
CONF=/etc/apache2/conf-available/$SERVICE.conf
if [[ ! -f "$CONF" ]] && grep -rqs -E "^[^#]*(Alias|ProxyPass|Location)[[:space:]]+\"?$URL_PATH" /etc/apache2/sites-enabled/ /etc/apache2/conf-enabled/; then
  rosso "Il percorso $URL_PATH è già usato nella configurazione di Apache:"; grep -rn "$URL_PATH" /etc/apache2/sites-enabled/ /etc/apache2/conf-enabled/; exit 1
fi
if [[ -d "/var/www/html${URL_PATH}" ]]; then
  giallo "Attenzione: esiste /var/www/html${URL_PATH}; il proxy ha la precedenza su quella cartella."
fi
cat > "$CONF" <<APACHE
# Moduli sicurezza NOBILI (Flask/gunicorn) - generato da installa_server.sh
RedirectMatch ^$URL_PATH\$ $URL_PATH/
<Location $URL_PATH/>
    RequestHeader set X-Forwarded-Prefix "$URL_PATH"
    ProxyPass http://127.0.0.1:$PORT/
    ProxyPassReverse http://127.0.0.1:$PORT/
</Location>
APACHE
a2enmod -q proxy proxy_http headers >/dev/null
a2enconf -q "$SERVICE" >/dev/null
if apache2ctl configtest 2>&1 | grep -q "Syntax OK"; then
  systemctl reload apache2
  verde "Apache ricaricato (configtest OK)"
else
  rosso "configtest di Apache fallito: disattivo la configurazione appena aggiunta."
  a2disconf -q "$SERVICE"; apache2ctl configtest || true; exit 1
fi

# ----------------------------------------------------------------------
passo "8/8 Verifiche"
CODE=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/login" || true)
[[ "$CODE" == 200 ]] && verde "gunicorn risponde (HTTP $CODE)" || rosso "gunicorn: HTTP $CODE"
CODE=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1$URL_PATH/login" || true)
[[ "$CODE" == 200 ]] && verde "Apache -> app OK (HTTP $CODE)" || giallo "Via Apache su localhost: HTTP $CODE (se usi VirtualHost per nome, prova dal browser)"
for P in 636 389; do
  [[ -n "$DC_IP" ]] || break
  if nc -z -w 3 "$DC_IP" "$P" 2>/dev/null; then verde "Domain controller $DC_IP porta $P raggiungibile"; else giallo "Domain controller $DC_IP porta $P NON raggiungibile"; fi
done

cat <<FINE

$(verde "Installazione completata.")
  Sito:            http://$(hostname -I | awk '{print $1}')$URL_PATH/
  Configurazione:  $ENV   (LDAP, gruppo archivio, ecc.)
  Log:             sudo journalctl -u $SERVICE -f
  Riavvio:         sudo systemctl restart $SERVICE
  Account locale di emergenza:
                   cd $APP_DIR && sudo -u $APP_USER venv/bin/python crea_amministratore.py
FINE
