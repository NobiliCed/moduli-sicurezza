# Changelog

Formato basato su [Keep a Changelog](https://keepachangelog.com/it/1.1.0/); versioni secondo [SemVer](https://semver.org/lang/it/).

## [2.0.0] - 2026-12-01

Prima versione pubblicata nel repository.

### Aggiunto
- Login unico con Authelia dietro al reverse proxy Caddy (`AUTH_MODE=proxy`), con intestazioni `Remote-*`
  accettate solo dal proxy (`AUTH_TRUSTED_PROXIES`)
- Login diretto su Active Directory (`AUTH_MODE=ldap`, ldap3, LDAPS, gruppi annidati) con account locali di emergenza
- Ruoli: amministratori (`ADMIN_UTENTI`) con accesso a tutte le schede; capireparto (`GRUPPO_CAPIREPARTO`)
  limitati alle schede compilate da loro; nessun accesso per gli altri utenti
- Registrazione di chi compila e di chi modifica ogni scheda
- Modifica delle schede ed eliminazione (solo amministratori, conferma in due tocchi)
- Archivio con indicatori, filtro per tipo e ricerca
- PDF con impaginazione Nobili e caratteri Unicode (Liberation Sans); CSV con `;` e BOM per Excel
- Grafica del sistema Atlante (tema chiaro/scuro, uso da telefono)
- Orari salvati in Europe/Rome indipendentemente dal fuso del server
- Endpoint `/salute` per Docker e Caddy
- Stack Docker (app + MySQL 8.4 su rete interna), script di installazione/aggiornamento, backup notturno
- Installazione alternativa senza Docker (Apache + systemd) e script di analisi del server
- Test automatici (pytest) e GitHub Actions
- Documentazione completa in `docs/`

### Modificato
- Configurazione spostata da `app.py` a variabili d'ambiente / `.env` / file segreti
- Migrazione automatica delle colonne nuove della tabella `moduli`

### Sicurezza
- Rimosse dal codice le credenziali del database e la chiave di sessione
- Protezione CSRF su tutti i form, cookie di sessione `HttpOnly`/`SameSite`/`Secure`, redirect validati
- Password LDAP vuote rifiutate (bind anonimo), filtri LDAP con escape

## [1.0.0] - 2026-07

Versione iniziale (non versionata): moduli DoAS 02-08 e DoAS 08-02 compilabili senza login,
archivio per amministratori locali, PDF ed esportazione CSV.
