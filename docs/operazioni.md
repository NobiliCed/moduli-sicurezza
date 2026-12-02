# Operazioni

Comandi riferiti allo stack Docker in `/data/stacks/nobili-infortuni`.

## Stato e log

```bash
cd /data/stacks/nobili-infortuni
docker compose ps                       # stato dei container (atteso: healthy)
docker compose logs -f app              # log dell'app: accessi, login, schede inviate/modificate/eliminate
docker compose logs --tail 50 db        # log del database
docker exec nobili-infortuni python -c \
  "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/salute').read())"   # atteso: b'ok'
```

L'app registra nei log: login, schede inviate, modificate ed eliminate (con l'utente), richieste rifiutate
perché non provenienti dal proxy, token CSRF non validi.

## Aggiornare l'applicazione

```bash
cd ~/moduli-sicurezza && git pull
sudo bash deploy/docker/installa_docker.sh
```

Lo script ricostruisce l'immagine e riavvia l'app; configurazione, segreti e dati restano invariati. Le colonne
nuove del database vengono aggiunte automaticamente all'avvio. Prima di aggiornamenti importanti eseguire un
backup manuale.

Aggiornare l'immagine di MySQL (versioni patch 8.4.x) senza toccare l'app:

```bash
docker compose pull db && docker compose up -d db
```

## Riaprire una scheda conclusa

Dal dettaglio della scheda un amministratore usa **Riapri** (conferma in due tocchi):
- addestramento terminato → torna "in corso", data di fine e **tutte le firme** vengono annullate (andranno raccolte di nuovo);
- segnalazione chiusa → torna "in analisi", decade la sola firma dell'RSPP.

## Amministratori

1. Aggiungere/togliere il nome utente in `ADMIN_UTENTI` nel file `.env` dello stack (separati da virgola)
2. Aggiornare la regola di Authelia (`- 'user:nome.cognome'`) se l'utente non è nel gruppo dei capireparto
3. Applicare:

```bash
cd /data/stacks/nobili-infortuni && docker compose up -d       # ricrea il container con il nuovo .env
```

I capireparto si gestiscono solo in Active Directory (gruppo `GRUPPO_CAPIREPARTO`): non serve toccare il server.
L'utente vede il nuovo ruolo dopo un nuovo login su Authelia.

## Backup

- Automatico ogni notte alle 01:30 (`/etc/cron.d/nobili-infortuni-backup`), file
  `backup/nob_infortuni_AAAAMMGG_HHMM.sql.gz`, conservati 30 giorni, log in `/var/log/nobili-infortuni-backup.log`
- Manuale: `sudo /data/stacks/nobili-infortuni/backup.sh`

I backup contengono dati sanitari: la cartella è `700` e i file `600`. Copiarli fuori dal server solo su
supporti protetti; includere la cartella `backup/` nel backup del server.

## Ripristino

```bash
cd /data/stacks/nobili-infortuni
sudo ./backup.sh                                            # copia di sicurezza dello stato attuale
gunzip -c backup/nob_infortuni_AAAAMMGG_HHMM.sql.gz | \
  docker exec -i nobili-infortuni-db sh -c 'exec mysql -uroot -p"$(cat /run/secrets/db_root_password)" "$MYSQL_DATABASE"'
docker compose restart app
```

## Ruotare i segreti

- **Chiave di sessione**: scrivere un nuovo valore in `secrets/secret_key.txt` e `docker compose up -d app`
  (tutti gli utenti devono rientrare nell'app; il login Authelia resta valido).
- **Password del database**: cambiarla in MySQL e in `secrets/db_password.txt`, poi riavviare l'app:

```bash
NUOVA=$(python3 -c "import secrets,string;a=string.ascii_letters+string.digits;print(''.join(secrets.choice(a) for _ in range(32)))")
docker exec nobili-infortuni-db sh -c "mysql -uroot -p\"\$(cat /run/secrets/db_root_password)\" -e \"ALTER USER '\$MYSQL_USER'@'%' IDENTIFIED BY '$NUOVA'\""
echo "$NUOVA" | sudo tee secrets/db_password.txt >/dev/null
docker compose up -d app
```

## Risoluzione problemi

| Sintomo | Causa probabile | Cosa fare |
|---|---|---|
| Pagina Authelia "403 Forbidden" | utente non previsto dalla regola `access_control` | aggiungerlo al gruppo AD o alla regola; attenzione a maiuscole/minuscole del nome utente |
| Dopo il login si finisce su un'altra app | la pagina di login è stata aperta direttamente (preferito o link al portale, senza `?rd=` nell'indirizzo) e Authelia usa `default_redirection_url` | aprire sempre l'indirizzo del sito, non quello del portale di login |
| L'app risponde "Accesso tramite portale aziendale" (401) | richiesta non arrivata da Caddy, o `AUTH_TRUSTED_PROXIES` errato | aprire il sito dal suo nome host; verificare che il container del proxy si chiami come indicato |
| L'app risponde "Accesso non consentito" (403) | utente senza ruolo | aggiungerlo al gruppo dei capireparto o ad `ADMIN_UTENTI` |
| Un caporeparto non vede una sua vecchia scheda | scheda importata senza autore | è visibile agli amministratori; se serve, impostare `compilato_da` nel database |
| "Richiesta non valida" (400) all'invio | sessione scaduta o cambio utente nello stesso browser | ricaricare la pagina e reinviare |
| Tutti disconnessi improvvisamente | riavvio di Authelia (sessioni in memoria) | rifare il login |
| `nobili-infortuni` non diventa healthy | database non raggiungibile o non ancora pronto | `docker compose logs db app`; al primo avvio l'import del dump può richiedere tempo |
| Caddy non accetta il sito | snippet mancanti nel Caddyfile del proxy | vedere i prerequisiti in [installazione](installazione.md) |
| Orari sbagliati di un'ora | `FUSO_ORARIO` non impostato | verificare `.env` (default `Europe/Rome`) |
| (modalità ldap) "Il server di dominio non risponde" | DC irraggiungibile o LDAP firmato richiesto | verificare porte 389/636; usare `ldaps://`; nel frattempo account di emergenza |
