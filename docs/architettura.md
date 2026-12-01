# Architettura

## Componenti

```mermaid
flowchart LR
    U[Browser<br/>rete aziendale] -->|HTTPS| C[Caddy<br/>nobili-proxy]
    C -->|forward_auth| A[Authelia<br/>nobili-auth]
    A -->|LDAPS| AD[(Active Directory)]
    C -->|HTTP + Remote-User / Remote-Groups| APP[App Flask + gunicorn<br/>nobili-infortuni :8000]
    APP -->|rete docker interna| DB[(MySQL 8.4<br/>nobili-infortuni-db)]
    B[backup.sh<br/>cron 01:30] -.->|mysqldump| DB
```

| Componente | Stack / container | Ruolo |
|---|---|---|
| Reverse proxy | `nobili-proxy` / Caddy | HTTPS con certificati Let's Encrypt (verifica DNS su Cloudflare), accesso solo dalla rete aziendale, intestazioni di sicurezza, un file per sito in `sites/` |
| Login unico | `nobili-authldap` / Authelia | autenticazione su Active Directory e regole di accesso per sito (`access_control`) |
| Applicazione | questo repository / `nobili-infortuni` | moduli, archivio, ruoli, PDF e CSV |
| Database | questo repository / `nobili-infortuni-db` | MySQL 8.4 raggiungibile solo dall'app |

I tre stack si trovano in `/data/stacks/<nome>` sul server e condividono la rete docker `proxy`.
L'app non pubblica porte sul server: è raggiungibile solo da Caddy.

## Flusso di una richiesta

1. Il browser apre `https://<APP_HOST>/`. Caddy rifiuta gli indirizzi esterni alla rete aziendale.
2. Caddy chiede ad Authelia se la sessione è valida (`forward_auth`). Se non lo è, l'utente va al portale di login.
3. Authelia applica la regola del sito: entrano solo i membri di `Capireparto` e gli amministratori elencati.
4. Caddy rimuove eventuali intestazioni `Remote-*` arrivate dal browser e aggiunge quelle vere di Authelia,
   poi inoltra all'app.
5. L'app accetta le intestazioni solo se la richiesta arriva da `AUTH_TRUSTED_PROXIES` (il container di Caddy),
   calcola il ruolo dell'utente e filtra le schede visibili.

In modalità `AUTH_MODE=ldap` (installazione senza Authelia) i passi 2–4 sono sostituiti dalla pagina di login
dell'app, che verifica le credenziali direttamente su Active Directory.

## Ruoli

| Ruolo | Come si ottiene | Vede | Modifica | Elimina | PDF / CSV |
|---|---|---|---|---|---|
| Amministratore | nome utente in `ADMIN_UTENTI` (o account locale di emergenza in modalità ldap) | tutte le schede | tutte | sì | tutte |
| Caporeparto | membro del gruppo AD `GRUPPO_CAPIREPARTO` | solo le proprie | solo le proprie | no | solo le proprie |
| Altri | — | nessun accesso | — | — | — |

"Proprie" significa con `compilato_da` uguale al nome utente. Le schede altrui rispondono 404 (non si rivela
che esistono); le schede storiche senza autore sono visibili solo agli amministratori.

## Modello dati

```mermaid
erDiagram
    moduli {
        int id PK
        varchar tipo "addestramento | infortuni"
        varchar data_invio "ISO, ora italiana"
        varchar data_evento
        varchar reparto
        varchar riepilogo
        longtext dati "JSON con tutti i campi del modulo"
        varchar compilato_da "nome utente"
        varchar compilato_da_nome
        varchar modificato_da
        varchar modificato_il
    }
    amministratori {
        int id PK
        varchar username UK
        varchar password_hash "scrypt (werkzeug)"
        varchar creato_il
    }
```

- I campi comuni stanno in colonne (filtri, ordinamenti, visibilità); il contenuto completo del modulo è JSON
  nella colonna `dati`. Aggiungere o modificare campi dei form non richiede modifiche al database.
- All'avvio `init_db()` crea tabelle e colonne mancanti: gli aggiornamenti non richiedono script SQL manuali.
- `amministratori` contiene solo gli account locali di emergenza della modalità ldap.

## Moduli Python

| File | Responsabilità |
|---|---|
| `config.py` | legge `.env`, variabili d'ambiente e file segreti (`NOME_FILE`); definisce ruoli e parametri |
| `auth.py` | `autentica()` per LDAP + account locali; `utente_da_intestazioni()` e `proxy_fidato()` per Authelia |
| `app.py` | rotte, `filtro_visibilita()`, CSRF, lettura dei form, archivio, CSV, `/salute`, migrazione |
| `pdf_export.py` | impaginazione PDF (fpdf2, Liberation Sans) |
| `etichette.py` | dizionari codice → testo usati da pagine, PDF e CSV |
