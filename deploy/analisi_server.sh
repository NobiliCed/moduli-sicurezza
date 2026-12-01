#!/usr/bin/env bash
# =====================================================================
#  Analisi del server prima di installare "Moduli sicurezza" NOBILI
#  SOLO LETTURA: non installa, non modifica e non riavvia nulla.
#
#  Uso:   sudo bash analisi_server.sh
#  Il report viene anche salvato in ~/analisi_server_AAAAMMGG_HHMM.txt
# =====================================================================

# Domain controller e dominio da verificare (passabili da riga di comando):
#   sudo DC_IP=10.0.0.10 DOMINIO=azienda.local bash analisi_server.sh
DC_IP=${DC_IP:-}
DOMINIO=${DOMINIO:-}
URL_PATH=/infortuni
PORTE_CANDIDATE="8000 8010"
APP_DIR=/opt/nobili/infortuni

UTENTE_REALE=${SUDO_USER:-$USER}
HOME_REALE=$(getent passwd "$UTENTE_REALE" | cut -d: -f6)
REPORT="${HOME_REALE:-/tmp}/analisi_server_$(date +%Y%m%d_%H%M).txt"

exec > >(tee "$REPORT") 2>&1

sez() { printf '\n==================== %s ====================\n' "$*"; }
ha()  { command -v "$1" >/dev/null 2>&1; }
esegui() { echo "\$ $*"; timeout 20 "$@" 2>&1 | sed 's/^/  /'; }

[[ $EUID -eq 0 ]] || echo "ATTENZIONE: lanciato senza sudo, alcune informazioni mancheranno."

echo "Analisi server - $(date '+%d/%m/%Y %H:%M') - utente $UTENTE_REALE"

# ---------------------------------------------------------------------
sez "SISTEMA"
esegui hostnamectl
ha lsb_release && esegui lsb_release -a
esegui uname -r
esegui uptime
esegui timedatectl
echo "Indirizzi IP:"; ip -4 -br addr 2>/dev/null | sed 's/^/  /'
echo "Gateway:"; ip route show default 2>/dev/null | sed 's/^/  /'
echo "DNS:"; (resolvectl dns 2>/dev/null || grep nameserver /etc/resolv.conf) | sed 's/^/  /'
ha aa-status && { echo "AppArmor:"; aa-status --enabled 2>/dev/null && echo "  attivo ($(aa-status 2>/dev/null | grep -m1 'profiles are in enforce' ))" || echo "  non attivo"; }

# ---------------------------------------------------------------------
sez "RISORSE: CPU, MEMORIA, DISCO"
echo "CPU: $(nproc) core - $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs)"
esegui free -h
esegui df -hT -x tmpfs -x devtmpfs -x squashfs -x overlay
echo "Spazio libero nei percorsi usati dall'app:"
for P in / /opt /var /var/lib/mysql /var/log /tmp "$HOME_REALE"; do
  [[ -e "$P" ]] && printf '  %-20s %s liberi (fs %s)\n' "$P" "$(df -h --output=avail "$P" | tail -1 | xargs)" "$(df --output=target "$P" | tail -1)"
done
esegui df -ih /
echo "Occupazione principali cartelle:"
for P in /var/lib/mysql /var/www /var/log /opt; do
  [[ -d "$P" ]] && printf '  %-18s %s\n' "$P" "$(du -sh "$P" 2>/dev/null | cut -f1)"
done
ha journalctl && esegui journalctl --disk-usage

# ---------------------------------------------------------------------
sez "PYTHON"
for B in python3 python3.12 python3.11 python3.10 pip3; do
  ha "$B" && echo "  $B -> $($B --version 2>&1) ($(command -v $B))"
done
python3 -c "import venv, ensurepip; print('  modulo venv + ensurepip: OK')" 2>/dev/null || echo "  venv/ensurepip: MANCANTE (serve il pacchetto python3-venv)"
python3 -c "import ssl; print('  OpenSSL:', ssl.OPENSSL_VERSION)" 2>/dev/null
echo "Pacchetti apt Python installati:"
dpkg -l 'python3-venv*' 'python3-pip' 'python3-dev' 2>/dev/null | awk '/^ii/{print "  "$2" "$3}'
echo "Disponibilità python3-venv nei repository:"
apt-cache policy python3-venv 2>/dev/null | head -3 | sed 's/^/  /'

# ---------------------------------------------------------------------
sez "APACHE"
if ha apache2ctl; then
  esegui apache2ctl -v
  echo "MPM: $(apache2ctl -V 2>/dev/null | grep -m1 "Server MPM" | cut -d: -f2 | xargs)"
  echo "\$ apache2ctl -S  (VirtualHost)"; apache2ctl -S 2>&1 | sed 's/^/  /'
  echo "Moduli rilevanti (proxy, headers, rewrite, ssl, php, mpm):"
  apache2ctl -M 2>/dev/null | grep -E 'proxy|headers|rewrite|ssl|php|mpm|fcgi' | sed 's/^/  /'
  echo "Siti abilitati:"; ls -l /etc/apache2/sites-enabled/ 2>/dev/null | sed 's/^/  /'
  echo "Configurazioni abilitate:"; ls /etc/apache2/conf-enabled/ 2>/dev/null | sed 's/^/  /'
  echo "DocumentRoot, Alias e ProxyPass configurati:"
  grep -rhn -E '^\s*(DocumentRoot|Alias|ProxyPass|ProxyPassMatch|RedirectMatch|<Location)' /etc/apache2/sites-enabled/ /etc/apache2/conf-enabled/ 2>/dev/null | sed 's/^/  /'
  echo "Uso del percorso $URL_PATH:"
  if grep -rqs "$URL_PATH" /etc/apache2/sites-enabled/ /etc/apache2/conf-enabled/; then
    grep -rn "$URL_PATH" /etc/apache2/sites-enabled/ /etc/apache2/conf-enabled/ | sed 's/^/  GIA USATO: /'
  else
    echo "  libero nella configurazione Apache"
  fi
  [[ -e "/var/www/html$URL_PATH" ]] && echo "  ATTENZIONE: esiste /var/www/html$URL_PATH" || echo "  /var/www/html$URL_PATH non esiste"
  echo "Contenuto di /var/www:"; ls -la /var/www/ 2>/dev/null | sed 's/^/  /'; ls /var/www/html 2>/dev/null | head -40 | sed 's/^/    html\//'
  esegui systemctl is-active apache2
  echo "\$ apache2ctl configtest"; apache2ctl configtest 2>&1 | sed 's/^/  /'
else
  echo "Apache NON installato"
fi
ha nginx && { echo "ATTENZIONE: presente anche nginx"; esegui nginx -v; esegui systemctl is-active nginx; }

# ---------------------------------------------------------------------
sez "PHP"
ha php && esegui php -v
systemctl list-units --type=service --no-legend 2>/dev/null | grep -E 'php.*fpm' | sed 's/^/  /'

# ---------------------------------------------------------------------
sez "MYSQL / MARIADB"
if ha mysql; then
  esegui mysql -V
  systemctl list-units --type=service --no-legend 2>/dev/null | grep -E 'mysql|mariadb' | sed 's/^/  /'
  if mysql -e 'SELECT 1' >/dev/null 2>&1; then
    echo "Accesso root via socket: OK (lo script di installazione può creare DB e utente)"
    mysql -t -e "SELECT VERSION() AS versione, @@datadir AS datadir, @@character_set_server AS charset, @@collation_server AS collation, @@max_connections AS max_conn, @@bind_address AS bind_address, @@sql_mode AS sql_mode" 2>&1 | sed 's/^/  /'
    echo "Database presenti (dimensione MB):"
    mysql -t -e "SELECT table_schema AS db, ROUND(SUM(data_length+index_length)/1024/1024,1) AS MB FROM information_schema.TABLES GROUP BY table_schema ORDER BY 1" 2>&1 | sed 's/^/  /'
    echo "nob_infortuni esiste già?  $(mysql -N -e "SELECT IF(COUNT(*),'SI','no') FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='nob_infortuni'")"
    echo "Utenti MySQL (senza password):"
    mysql -t -e "SELECT user, host, plugin FROM mysql.user ORDER BY user" 2>&1 | sed 's/^/  /'
    echo "Collation utf8mb4_0900_ai_ci supportata?  $(mysql -N -e "SELECT IF(COUNT(*),'si','NO (MariaDB: lo script la converte)') FROM information_schema.COLLATIONS WHERE COLLATION_NAME='utf8mb4_0900_ai_ci'")"
  else
    echo "Accesso root via socket NON riuscito: servirà la password di root di MySQL"
  fi
else
  echo "Client mysql NON installato"
fi

# ---------------------------------------------------------------------
sez "PORTE IN ASCOLTO E SERVIZI"
esegui ss -ltnp
for P in $PORTE_CANDIDATE; do
  if ss -ltn "( sport = :$P )" | grep -q LISTEN; then echo "  porta $P: OCCUPATA"; else echo "  porta $P: libera"; fi
done
echo "Servizi Python/Node/applicativi già presenti:"
systemctl list-units --type=service --state=running --no-legend 2>/dev/null | grep -i -E 'gunicorn|uwsgi|python|node|pm2|nobili|flask' | sed 's/^/  /' || true
pgrep -a -f 'gunicorn|uwsgi|flask' | sed 's/^/  processo: /' || true

# ---------------------------------------------------------------------
sez "UTENTI E CARTELLE DELL'APP"
id nobili 2>/dev/null && echo "  l'utente 'nobili' esiste già" || echo "  utente 'nobili' non esiste (lo crea lo script)"
[[ -e "$APP_DIR" ]] && { echo "  ATTENZIONE: $APP_DIR esiste già"; ls -la "$APP_DIR" | sed 's/^/    /'; } || echo "  $APP_DIR non esiste"
ls -ld /opt 2>/dev/null | sed 's/^/  /'
[[ -e /etc/systemd/system/nobili-infortuni.service ]] && echo "  ATTENZIONE: servizio nobili-infortuni già presente" || echo "  servizio nobili-infortuni non presente"

# ---------------------------------------------------------------------
sez "FIREWALL"
ha ufw && esegui ufw status verbose
ha iptables && { echo "\$ iptables -S (prime 30 righe)"; iptables -S 2>/dev/null | head -30 | sed 's/^/  /'; }
ha nft && { echo "\$ nft list ruleset (prime 30 righe)"; nft list ruleset 2>/dev/null | head -30 | sed 's/^/  /'; }

# ---------------------------------------------------------------------
sez "RETE VERSO DOMAIN CONTROLLER E INTERNET"
if [[ -z "$DC_IP" ]]; then
  DC_IP=$(resolvectl dns 2>/dev/null | grep -oE '([0-9]{1,3}\.){3}[0-9]{1,3}' | head -1)
  echo "DC_IP non indicato: provo il primo DNS del server ($DC_IP)"
fi
for P in 389 636 3268 3269; do
  if timeout 4 bash -c "</dev/tcp/$DC_IP/$P" 2>/dev/null; then echo "  $DC_IP:$P  raggiungibile"; else echo "  $DC_IP:$P  NON raggiungibile"; fi
done
if [[ -n "$DOMINIO" ]]; then
  echo "Risoluzione DNS del dominio $DOMINIO:"
  (getent hosts "$DOMINIO" || echo "  non risolto") | sed 's/^/  /'
fi
if ha openssl; then
  echo "Certificato LDAPS del DC ($DC_IP:636):"
  echo | timeout 6 openssl s_client -connect "$DC_IP:636" 2>/dev/null \
    | openssl x509 -noout -subject -issuer -enddate 2>/dev/null | sed 's/^/  /' || echo "  nessun certificato letto"
  echo -n "  verifica con le CA del server: "
  echo | timeout 6 openssl s_client -connect "$DC_IP:636" -verify_return_error 2>&1 | grep -m1 -E 'Verify return code' || echo "n/d"
fi
echo "Accesso a Internet per pip (pypi.org):"
CODE=$(timeout 10 curl -s -o /dev/null -w '%{http_code}' https://pypi.org/simple/flask/ 2>/dev/null || echo "errore")
echo "  HTTP $CODE $( [[ $CODE == 200 ]] && echo '(OK)' || echo '(pip non potrà scaricare: servirà un proxy o i pacchetti offline)')"
env | grep -i -E '^(http|https|no)_proxy=' | sed 's/^/  proxy: /' || true

# ---------------------------------------------------------------------
sez "AGGIORNAMENTI E MANUTENZIONE"
echo "Pacchetti aggiornabili: $(apt list --upgradable 2>/dev/null | grep -c upgradable)"
[[ -f /var/run/reboot-required ]] && echo "  RIAVVIO RICHIESTO dal sistema" || echo "  nessun riavvio richiesto"
systemctl is-enabled unattended-upgrades 2>/dev/null | sed 's/^/  unattended-upgrades: /'
echo "Backup pianificati (cron):"
ls /etc/cron.d/ /etc/cron.daily/ 2>/dev/null | sed 's/^/  /'
crontab -l 2>/dev/null | grep -v '^#' | sed 's/^/  root: /'

sez "FINE"
echo "Report salvato in: $REPORT"
[[ -n "$SUDO_USER" ]] && chown "$SUDO_USER" "$REPORT" 2>/dev/null
