# Installazione

Due modalità:

- **[Docker con Caddy + Authelia](#installazione-con-docker)** — consigliata, è quella di produzione
- **[Senza Docker](#installazione-senza-docker)** — Apache + MySQL + systemd, login LDAP dell'app

Prima di installare su un server nuovo si può analizzarlo in sola lettura:

```bash
sudo bash deploy/analisi_server.sh            # sistema, risorse, Python, Apache, MySQL, porte, rete verso il DC
sudo bash deploy/analisi_docker.sh            # container, reti, volumi, configurazione del proxy (segreti mascherati)
sudo DC_IP=10.0.0.10 DOMINIO=azienda.local bash deploy/analisi_server.sh   # indicando il domain controller
```

## Installazione con Docker

### Prerequisiti

| Requisito | Dettagli |
|---|---|
| Docker Engine + Compose v2 | testato con Docker 29 e Compose 5 |
| Stack del reverse proxy Caddy | in `/data/stacks/nobili-proxy`: crea la rete docker `proxy`, importa `sites/*.caddy` e definisce gli snippet `certificato`, `solo_lan`, `sicurezza`, `log_accessi`, `login_ad` |
| Stack Authelia | in `/data/stacks/nobili-authldap`, collegato ad Active Directory e raggiungibile da Caddy |
| DNS | record A del nome host scelto (es. `sicurezza.azienda.it`) verso il server |
| Gruppo AD | gruppo dei capireparto (default `Capireparto`) |
| Accesso a Internet dal server | Docker Hub (immagini `python:3.12-slim`, `mysql:8.4`) e PyPI durante la build |

### 1. Regola di accesso in Authelia

Nel `.env` dello stack Authelia:

```bash
SICUREZZA_HOST=sicurezza.azienda.it
```

In `config/configuration.yml`, sotto `access_control.rules` (con `default_policy: 'deny'`):

```yaml
    - domain: '{{ env "SICUREZZA_HOST" }}'
      policy: 'one_factor'
      subject:
        - 'group:Capireparto'
        - 'user:nome.amministratore'      # uno per ogni utente di ADMIN_UTENTI
```

Verifica e applicazione (dalla cartella dello stack Authelia):

```bash
docker compose run --rm --no-deps authelia authelia validate-config --config /config/configuration.yml
docker compose up -d --force-recreate     # non "restart": configuration.yml è montato come singolo file
docker compose logs --tail 30 authelia
```

> Riavviare Authelia disconnette gli utenti collegati (le sessioni sono in memoria).

### 2. Installazione dell'app

Sul server, dal repository clonato (o da un archivio estratto):

```bash
git clone <url-del-repository> ~/moduli-sicurezza
sudo APP_HOST=sicurezza.azienda.it ADMIN_UTENTI=nome.amministratore \
     bash ~/moduli-sicurezza/deploy/docker/installa_docker.sh [dump.sql]
```

Se `APP_HOST` o `ADMIN_UTENTI` non sono indicati, lo script li chiede. Il dump è facoltativo e serve solo alla
prima installazione per importare dati esistenti.

Cosa fa lo script, in 6 fasi:

1. crea `/data/stacks/nobili-infortuni` e copia il codice in `app/`
2. crea `.env` dal modello, ricava `AUTH_LOGOUT_URL` da `AUTH_HOST` dello stack del proxy, genera segreti casuali
   in `secrets/` (`db_password`, `db_root_password`, `secret_key`)
3. prepara il dump in `initdb/` se il database è ancora vuoto
4. costruisce l'immagine, avvia `nobili-infortuni` e `nobili-infortuni-db`, attende lo stato `healthy`,
   poi cancella il dump
5. genera `sites/nobili-infortuni.caddy` dal modello, lo valida con `caddy validate` e ricarica Caddy
   (se non è valido lo rimuove e lascia il proxy com'era)
6. pianifica il backup notturno (`/etc/cron.d/nobili-infortuni-backup`) e verifica DNS e risposta del proxy

Esito atteso al termine: `nobili-infortuni: healthy`, `Caddy ricaricato`, `Proxy OK ... (HTTP 302)`.

### Struttura sul server

```
/data/stacks/nobili-infortuni/
├── docker-compose.yml
├── .env                  configurazione (640)
├── secrets/              password generate (cartella 700)
├── app/                  codice e Dockerfile
├── data/mysql/           dati del database
├── initdb/               dump da importare al primo avvio (poi vuota)
├── backup/               backup notturni, 30 giorni
└── backup.sh
```

### Dump dei dati da un'installazione precedente

```bash
sudo mysqldump --single-transaction --no-tablespaces --set-gtid-purged=OFF nob_infortuni > ~/nob_infortuni.sql
```

Con MariaDB omettere `--set-gtid-purged=OFF`. Le schede senza `compilato_da` restano visibili solo agli amministratori.

## Installazione senza Docker

Per un server Ubuntu con Apache e MySQL già installati (anche condivisi con altre applicazioni):

```bash
sudo bash deploy/installa_server.sh [dump.sql]
```

- app in `/opt/nobili/infortuni`, utente di servizio `nobili`, virtualenv, servizio systemd `nobili-infortuni`
  (gunicorn su `127.0.0.1:8010`)
- Apache: aggiunge solo `conf-available/nobili-infortuni.conf` (proxy sul percorso `/infortuni/`) e ricarica dopo
  `configtest`; i VirtualHost esistenti non vengono toccati
- `.env` con chiave e password del database casuali, database e utente MySQL dedicati

Dopo l'installazione completare `/opt/nobili/infortuni/.env` con `AUTH_MODE=ldap`, `LDAP_*`, `ADMIN_UTENTI`,
`GRUPPO_CAPIREPARTO` (vedi [configurazione](configurazione.md)) e riavviare con
`sudo systemctl restart nobili-infortuni`. Account di emergenza:

```bash
cd /opt/nobili/infortuni && sudo -u nobili venv/bin/python crea_amministratore.py
```
