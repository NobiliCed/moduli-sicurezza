# Sicurezza e dati personali

## Dati trattati

Le schede contengono dati personali dei dipendenti (nominativi, mansioni, date di assunzione) e, nei moduli
infortuni, **dati relativi alla salute** (lesioni, giorni di infortunio o malattia, pronto soccorso), che il GDPR
considera categorie particolari (art. 9). L'accesso è quindi limitato per ruolo e ogni operazione è attribuita
a un utente nominativo.

## Controllo degli accessi

| Livello | Protezione |
|---|---|
| Rete | Caddy accetta solo indirizzi della rete aziendale (`solo_lan`); l'app e il database non pubblicano porte |
| Autenticazione | Authelia su Active Directory (`default_policy: deny`, regola per sito limitata a capireparto e amministratori) |
| Fiducia nel proxy | le intestazioni `Remote-*` sono accettate solo da `AUTH_TRUSTED_PROXIES`; Caddy elimina quelle inviate dal browser prima di inoltrare |
| Autorizzazione | ruoli calcolati dall'app a ogni richiesta; filtro SQL sulle schede visibili; schede altrui → 404; eliminazione solo amministratori |
| Database | rete docker `internal` raggiungibile solo dall'app; utente applicativo senza privilegi globali |

## Protezioni applicative

- Token CSRF su tutti i form (logout compreso), legato alla sessione e all'utente
- Cookie di sessione `HttpOnly`, `SameSite=Lax`, `Secure` in HTTPS; durata limitata (`SESSION_ORE`)
- Redirect dopo il login solo verso percorsi interni
- Query SQL sempre parametrizzate; filtri LDAP con escape
- Password LDAP vuote rifiutate (evita il "bind anonimo" accettato da Active Directory)
- Password degli account locali con hash scrypt (werkzeug)
- Intestazioni di sicurezza (HSTS, `nosniff`, `X-Frame-Options`, …) applicate da Caddy
- Container dell'app con utente non privilegiato; segreti in file montati in sola lettura, non in variabili
- Limite di 2 MB al corpo delle richieste

## Firme

Le firme a schermo sono firme elettroniche semplici (art. 20 CAD): immagine del tratto, firmatario, data e ora,
utente che le ha raccolte e impronta SHA-256 del contenuto. Non sono firme grafometriche e non contengono dati
biometrici, quindi non richiedono tablet dedicati né le cautele previste per i dati biometrici (art. 9 GDPR).
Una scheda conclusa non è modificabile; la riapertura (solo amministratori) annulla le firme dell'addestramento
e quella dell'RSPP. Le firme sono cancellate insieme alla scheda.

## Tracciabilità

Il log dell'app (`docker compose logs app`) registra login, invio, modifica ed eliminazione delle schede con il
nome utente, i tentativi con intestazioni non fidate e i token CSRF non validi. Sulle schede restano autore,
ultimo modificatore e data di modifica.

## Conservazione e backup

- Backup notturni conservati 30 giorni in una cartella accessibile solo a root; i file non sono cifrati,
  quindi le copie fuori dal server vanno conservate su supporti protetti
- Definire con il titolare del trattamento (e l'RSPP) il periodo di conservazione delle schede: l'app non
  cancella automaticamente le schede vecchie

## Segnalare un problema di sicurezza

Non aprire una issue pubblica: contattare direttamente l'ufficio IT.
