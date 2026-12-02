# Configurazione

La configurazione arriva da variabili d'ambiente. In ordine di priorità:

1. variabili già impostate nel processo (docker `env_file`/`environment`, systemd)
2. file `.env` nella cartella dell'app (solo esecuzione senza Docker)
3. per i segreti, file indicato da `NOME_FILE` (es. `DB_PASSWORD_FILE=/run/secrets/db_password`)

Modelli: [`deploy/docker/.env.example`](../deploy/docker/.env.example) per Docker,
[`.env.example`](../.env.example) per l'esecuzione senza Docker.
Il file `.env` contiene dati riservati: non va mai inserito nel repository (è in `.gitignore`).

## Generali

| Variabile | Default | Descrizione |
|---|---|---|
| `SECRET_KEY` / `SECRET_KEY_FILE` | — (obbligatoria) | chiave di firma delle sessioni; cambiarla disconnette tutti |
| `FUSO_ORARIO` | `Europe/Rome` | fuso degli orari salvati (indipendente da quello del server) |
| `SESSION_COOKIE_SECURE` | `0` | `1` se il sito è in HTTPS (in Docker: `1`) |
| `SESSION_ORE` | `8` | ore di inattività prima che la sessione dell'app scada |
| `APP_HOST` | — | (solo stack Docker) nome host pubblicato da Caddy, usato dallo script di installazione |
| `TZ` | `Europe/Rome` | (solo stack Docker) fuso del container MySQL |

## Autenticazione e ruoli

| Variabile | Default | Descrizione |
|---|---|---|
| `AUTH_MODE` | `ldap` | `proxy` = login Authelia tramite reverse proxy; `ldap` = pagina di login dell'app |
| `ADMIN_UTENTI` | vuoto | amministratori: nomi utente di dominio separati da virgola. Accetta anche `DOMINIO\utente` e `utente@dominio`; maiuscole indifferenti |
| `GRUPPO_CAPIREPARTO` | `Capireparto` | gruppo AD dei capireparto (nome o DN completo) |
| `AUTH_TRUSTED_PROXIES` | vuoto | (`proxy`) nomi host o reti CIDR da cui accettare le intestazioni `Remote-*`, es. `nobili-proxy` o `172.30.2.0/24`. Vuoto = nessuno: l'app risponde 401 a tutto |
| `AUTH_LOGOUT_URL` | vuoto | (`proxy`) pagina di logout del portale Authelia, es. `https://auth.azienda.it/logout` |

Con `AUTH_MODE=proxy` gli utenti senza ruolo ricevono 403 anche se Authelia li ha fatti passare. È comunque
consigliato limitare l'accesso anche nella regola di Authelia (vedi [installazione](installazione.md)).

## Database

| Variabile | Default | Descrizione |
|---|---|---|
| `DB_HOST` | `localhost` | in Docker è `db` (impostato dal compose) |
| `DB_PORT` | `3306` | |
| `DB_NAME` | `nob_infortuni` | |
| `DB_USER` | — (obbligatoria) | |
| `DB_PASSWORD` / `DB_PASSWORD_FILE` | — (obbligatoria) | |

L'utente del database ha bisogno di `SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES` sul proprio schema
(`ALTER` serve alla migrazione automatica delle colonne, `REFERENCES` alla tabella delle firme).

## LDAP (solo `AUTH_MODE=ldap`)

| Variabile | Default | Descrizione |
|---|---|---|
| `LDAP_ATTIVO` | `1` in modalità ldap | |
| `LDAP_SERVER` | — | `ldaps://dc01.azienda.local` (consigliato) oppure `ldap://…` |
| `LDAP_DOMINIO` | — | dominio per il bind UPN (`utente@dominio`) |
| `LDAP_BASE_DN` | ricavato dal dominio | base delle ricerche |
| `LDAP_NETBIOS` | prima parte del dominio | accettato nel formato `NETBIOS\utente` |
| `LDAP_CA_FILE` | vuoto (CA di sistema) | file PEM con CA radice + intermedia del certificato LDAPS |
| `LDAP_VERIFICA_CERTIFICATO` | `1` | `0` solo per prove: accetta qualsiasi certificato |
| `LDAP_STARTTLS` | `0` | STARTTLS sulla porta 389 in alternativa a `ldaps://` |
| `LDAP_TIMEOUT` | `5` | secondi |
| `ADMIN_LOCALI_ATTIVI` | `1` in modalità ldap | account locali di emergenza (tabella `amministratori`) |

Se il domain controller richiede LDAP firmato/cifrato il log riporta `strongerAuthRequired`: usare `ldaps://`
o `LDAP_STARTTLS=1`.

## Segreti dello stack Docker

| File | Usato da |
|---|---|
| `secrets/db_password.txt` | app (`DB_PASSWORD_FILE`) e MySQL (`MYSQL_PASSWORD_FILE`) |
| `secrets/db_root_password.txt` | MySQL, healthcheck e `backup.sh` |
| `secrets/secret_key.txt` | app (`SECRET_KEY_FILE`) |

Sono generati da `installa_docker.sh` solo se mancano. La cartella è `700` (root); i file sono leggibili dai
container, che girano con utenti non privilegiati.
