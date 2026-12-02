# Sviluppo

## Ambiente locale

Requisiti: Python 3.12, un MySQL 8.4 o MariaDB locale.

```bash
python -m venv venv && . venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env                               # SECRET_KEY, DB_*, AUTH_MODE=ldap e LDAP_* (o account locali)
python app.py                                      # http://127.0.0.1:5000
python crea_amministratore.py                      # account locale per entrare senza Active Directory
```

Su Windows `avvia.bat` installa le dipendenze e avvia l'app.

Per provare la modalità `proxy` senza Authelia si possono simulare le intestazioni, ad esempio con un'estensione
del browser o con `curl`, impostando `AUTH_TRUSTED_PROXIES=127.0.0.1`:

```bash
curl -H 'Remote-User: mario.rossi' -H 'Remote-Groups: Capireparto' -H 'Remote-Name: Mario Rossi' http://127.0.0.1:5000/
```

## Test

I test usano un database MySQL dedicato (il nome deve contenere `test`) che viene svuotato a ogni test.

```bash
docker run -d --name mysql-test -e MYSQL_ROOT_PASSWORD=test -e MYSQL_DATABASE=moduli_test -p 3306:3306 mysql:8.4
DB_USER=root DB_PASSWORD=test pytest -q
```

| File | Copre |
|---|---|
| `tests/test_accesso.py` | intestazioni Authelia, proxy non fidato, utenti senza ruolo, CSRF, logout |
| `tests/test_ruoli.py` | visibilità per amministratori e capireparto, 404 sulle schede altrui, eliminazione |
| `tests/test_moduli.py` | salvataggio, parte RSPP nascosta ai capireparto, ora italiana, modifica, compatibilità con le schede della versione 1, PDF, CSV |
| `tests/test_flussi.py` | avvio e termine dell'addestramento, firme a schermo, segnalazione → analisi → chiusura, riapertura |
| `tests/test_ldap.py` | modalità ldap con Active Directory simulato (ldap3 MOCK), account di emergenza |

GitHub Actions (`.github/workflows/ci.yml`) esegue a ogni push e pull request: test con MySQL 8.4,
`shellcheck` sugli script e build dell'immagine Docker.

## Aggiungere o modificare un campo di un modulo

I dati di ogni scheda sono salvati in JSON (colonna `dati`): non servono modifiche al database.

1. **Form** — `templates/form_infortuni.html` o `form_addestramento.html`. Usare le macro di `templates/_campi.html`
   (`testo`, `area`, `sino`, `spunta`, `scelta`): ripopolano il valore anche nella pagina di modifica.
2. **Lettura** — in `app.py`: `leggi_addestramento()` (avvio) o `leggi_termine()` (termine) per la scheda di
   addestramento; `leggi_segnalazione()` (caporeparto) o `leggi_rspp()` (solo amministratore, aggiungere la chiave
   anche a `CAMPI_RSPP` così resta nascosta ai capireparto) per il modulo infortuni. Se il campo è coperto dalla firma
   del segnalante, aggiungerlo anche a `CAMPI_SEGNALAZIONE` in `firme.py`.
3. **Etichette** — se il campo usa codici (scelte multiple), aggiungere il dizionario in `etichette.py`.
4. **Dettaglio** — `templates/dettaglio.html`, con la macro `kv`.
5. **PDF** — `_infortuni()` o `_addestramento()` in `pdf_export.py`.
6. **Test** — aggiornare i dati di esempio in `tests/conftest.py` e, se serve, `tests/test_moduli.py`.

Le schede già salvate non avranno la nuova chiave: usare sempre `dati.get(...)` e gestire il valore mancante.

## Grafica

- `static/atlante.css` è il foglio di stile del sistema grafico *Atlante* (stesso file del CRM): **non modificarlo**;
  per aggiornarlo si copia la versione nuova.
- Le aggiunte specifiche vanno in `static/app.css`, usando solo i token (`var(--ink)`, `var(--peach)`, …), così il
  tema scuro funziona senza altro lavoro.
- Regole principali: una sola azione primaria (`.btn.primary`) per schermata, etichette maiuscole spaziate,
  rosso solo per allarmi e azioni distruttive (con conferma in due tocchi), righe di tabella cliccabili.
- Logo: `logo-dark.png` su fondo chiaro, `logo-light.png` su fondo scuro (scelto automaticamente).

## Rilasci

1. Aggiornare `CHANGELOG.md` (nuova sezione con data)
2. Commit e tag: `git tag -a v2.1.0 -m "v2.1.0" && git push --follow-tags`
3. Sul server: `git pull` e `installa_docker.sh` (vedi [operazioni](operazioni.md))

Convenzioni: codice, commenti, messaggi e documentazione in italiano; nessun segreto o dato reale nei commit.
