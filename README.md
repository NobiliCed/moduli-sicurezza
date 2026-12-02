# Moduli sicurezza e ambiente

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Applicazione web interna di Carlo Nobili S.p.A. Rubinetterie per compilare e archiviare i moduli del sistema
di gestione integrato ambiente, salute e sicurezza (UNI EN ISO 14001 e UNI ISO 45001):

| Modulo | Contenuto |
|---|---|
| **DoAS 02-08** · Scheda di addestramento | formazione sul lavoro: lavoratori, affiancamento, attrezzature, fasi illustrate, esito (art. 37 c. 5 D.Lgs. 81/08) |
| **DoAS 08-02** · Rilevazione infortuni | infortuni, incidenti, quasi incidenti, malori, incidenti ambientali, personale coinvolto, azioni correttive |

Python 3.12 · Flask · gunicorn · MySQL 8.4 · Docker · reverse proxy Caddy · login unico Authelia su Active Directory.

## In breve

- **Accesso con l'utente Windows** tramite il portale Authelia (oppure login LDAP diretto, per installazioni senza Authelia)
- **Ruoli**: gli *amministratori* vedono e gestiscono tutte le schede; i *capireparto* vedono e correggono solo quelle che hanno compilato; gli altri utenti non accedono
- **Addestramento in due fasi** (avvio → *Termina addestramento* con data automatica) e **segnalazioni in due fasi**
  (il caporeparto segnala, l'RSPP analizza le cause, definisce le azioni correttive e chiude)
- **Firme a schermo** di lavoratori, addestratore, segnalante e RSPP, riportate nel PDF
- Ogni scheda registra chi l'ha compilata e chi l'ha modificata
- Archivio con indicatori e ricerca, **PDF** della scheda, esportazione **CSV** per Excel
- Grafica del sistema *Atlante* degli strumenti interni Nobili, tema chiaro/scuro, utilizzabile da telefono
- Installazione con un comando sul server Docker, backup notturno del database

## Avvio rapido

**Produzione** (server Docker con gli stack `nobili-proxy` e `nobili-authldap` già attivi):

```bash
git clone <url-del-repository> moduli-sicurezza
sudo APP_HOST=sicurezza.azienda.it ADMIN_UTENTI=nome.cognome \
     bash moduli-sicurezza/deploy/docker/installa_docker.sh
```

**Sviluppo** in locale:

```bash
cp .env.example .env            # compila SECRET_KEY, DB_*, LDAP_*
pip install -r requirements.txt -r requirements-dev.txt
python app.py                   # http://127.0.0.1:5000
pytest -q                       # serve un MySQL di prova, vedi docs/sviluppo.md
```

## Documentazione

| Documento | Contenuto |
|---|---|
| [Architettura](docs/architettura.md) | componenti, flusso di una richiesta, ruoli, modello dati |
| [Installazione](docs/installazione.md) | prerequisiti, Docker con Caddy + Authelia, installazione senza Docker |
| [Configurazione](docs/configurazione.md) | tutte le variabili d'ambiente e i file segreti |
| [Operazioni](docs/operazioni.md) | aggiornamenti, amministratori, backup e ripristino, log, risoluzione problemi |
| [Sviluppo](docs/sviluppo.md) | struttura del codice, test, come aggiungere un campo ai moduli, grafica |
| [Sicurezza](docs/sicurezza.md) | modello di accesso, protezioni, dati personali e sanitari |
| [Changelog](CHANGELOG.md) | versioni |

## Struttura del repository

```
app.py               rotte, ruoli e visibilità, archivio, CSV, migrazione del database
auth.py              autenticazione: proxy (Authelia) e LDAP diretto
config.py            configurazione da variabili d'ambiente / .env / file segreti
pdf_export.py        PDF delle schede
etichette.py         testi leggibili dei codici salvati
templates/ static/   pagine Jinja, foglio di stile Atlante, logo, font
Dockerfile           immagine dell'app
deploy/docker/       stack Docker: compose, modello del sito Caddy, installazione, backup
deploy/*.sh          installazione senza Docker e analisi del server
tests/               test automatici (pytest)
docs/                documentazione
```

Le note con indirizzi e nomi dell'infrastruttura aziendale non sono nel repository.

---
© Carlo Nobili S.p.A. Rubinetterie — uso interno, vedi [LICENSE](LICENSE).
