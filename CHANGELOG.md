# Changelog

Formato basato su [Keep a Changelog](https://keepachangelog.com/it/1.1.0/); versioni secondo [SemVer](https://semver.org/lang/it/).

## [2.1.1] - 2026-12-02

### Modificato
- Pagina "Accesso non consentito" senza menu per chi non ha un ruolo
- Nel log, quando l'accesso viene negato, l'elenco dei gruppi ricevuti da Authelia
- Documentazione: caso "dopo il login si finisce su un'altra app" (pagina di login aperta senza `?rd=`)

## [2.1.0] - 2026-12-02

Campi allineati ai moduli in uso e percorsi di compilazione.

### Aggiunto
- **Scheda di addestramento a due fasi**: apertura (dati generali, lavoratori, contenuti ricevuti, addestratore,
  "per l'utilizzo di") e **Termina addestramento** (fasi illustrate, ore, valutazione della competenza, firme);
  la data di fine si registra in automatico. Pulsante "Salva e termina ora" per compilare tutto in una volta.
- "Per l'utilizzo di" come righe ripetibili tipo (attrezzatura, macchina, impianto, dispositivo, DPI, sostanza) + descrizione
- Contenuti ricevuti dal lavoratore (addestramento, formazione, informazione, consegna DPI), confermati con la firma
- Valutazione della competenza: verifica (osservazione, prova pratica, colloquio) ed esiti del modulo in uso
- **Segnalazione infortuni a due fasi**: il caporeparto segnala; l'amministratore (RSPP) compila tipologia evento,
  matrice ambientale, giorni di infortunio, **analisi causa prevalente**, azioni correttive, riferimenti aziendali e chiude.
  Stati: segnalata → in analisi → chiusa. La parte dell'RSPP non è visibile ai capireparto (pagine, PDF, CSV).
- **Firme a schermo** (firma elettronica semplice, senza dati biometrici): lavoratori e addestratore al termine
  dell'addestramento, segnalante e RSPP sulle segnalazioni. Ogni firma registra data, ora, chi l'ha raccolta e
  l'impronta SHA-256 del contenuto firmato; se la scheda cambia dopo la firma viene segnalato.
- PDF con le firme raccolte e riquadri vuoti per quelle da apporre a penna
- Riapertura delle schede concluse (solo amministratori); archivio con stato, filtro "Aperte" e, per l'amministratore,
  tipologia dell'evento

### Modificato
- Rimossi i campi "data compilazione" e la conferma con spunta per lavoratore
- Mansione e reparto del coinvolto in due campi distinti; data dell'accaduto obbligatoria
- Le schede della versione 2.0 restano leggibili e modificabili (conversione automatica in lettura)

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
