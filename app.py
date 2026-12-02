"""
Sito interno NOBILI per la compilazione online dei moduli del sistema di
gestione integrato ambiente, salute e sicurezza:
 - DoAS 02-08: Scheda di addestramento (formazione on the job)
 - DoAS 08-02: Rilevazione infortuni/incidenti/quasi incidenti/malori

Accesso con le credenziali di dominio Windows, in due modalità (AUTH_MODE):
 - proxy: login unico Authelia davanti all'app (server Docker con Caddy)
 - ldap:  pagina di login dell'app + account locali di emergenza
Ruoli: amministratori (ADMIN_UTENTI) vedono e gestiscono tutte le schede;
capireparto (gruppo AD GRUPPO_CAPIREPARTO) compilano e vedono/modificano solo le proprie.

Configurazione: file .env (vedi .env.example).
"""

import csv
import hmac
import io
import json
import logging
import secrets
from datetime import datetime, timedelta
from functools import wraps
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import mysql.connector
from flask import (Flask, Response, abort, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.exceptions import Forbidden
from werkzeug.middleware.proxy_fix import ProxyFix

import auth
import config
import etichette as E
import firme as F
from pdf_export import data_it, genera_pdf

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nobili")

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
app.config.update(
    SECRET_KEY=config.SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=config.SESSION_COOKIE_SECURE,
    SESSION_COOKIE_NAME="nobili_ssl",
    PERMANENT_SESSION_LIFETIME=config.SESSION_DURATA,
    MAX_CONTENT_LENGTH=6 * 1024 * 1024,   # le firme a schermo viaggiano come immagini
)


# ======================================================================
# Database
# ======================================================================

def _connetti(con_database=True):
    parametri = dict(host=config.DB_HOST, port=config.DB_PORT,
                     user=config.DB_USER, password=config.DB_PASSWORD)
    if con_database:
        parametri["database"] = config.DB_NAME
    return mysql.connector.connect(**parametri)


def get_db():
    if "db" not in g:
        g.db = _connetti()
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# Colonne aggiunte rispetto alla prima versione: vengono create in automatico
_COLONNE_NUOVE = {
    "compilato_da": "VARCHAR(150) NULL",
    "compilato_da_nome": "VARCHAR(255) NULL",
    "modificato_da": "VARCHAR(150) NULL",
    "modificato_il": "VARCHAR(30) NULL",
    "stato": "VARCHAR(20) NULL",
}


def init_db():
    """Crea database e tabelle se mancano e aggiunge le colonne nuove. Idempotente."""
    try:
        conn = _connetti(con_database=False)
        cursore = conn.cursor()
        cursore.execute(f"CREATE DATABASE IF NOT EXISTS `{config.DB_NAME}` "
                        "DEFAULT CHARACTER SET utf8mb4")
        cursore.close()
        conn.close()
    except mysql.connector.Error as errore:
        # l'utente applicativo potrebbe non avere il permesso CREATE DATABASE: non è un problema
        log.debug("CREATE DATABASE non eseguito: %s", errore)

    conn = _connetti()
    cursore = conn.cursor()
    cursore.execute(
        """
        CREATE TABLE IF NOT EXISTS moduli (
            id INT AUTO_INCREMENT PRIMARY KEY,
            tipo VARCHAR(50) NOT NULL,
            data_invio VARCHAR(30) NOT NULL,
            data_evento VARCHAR(30),
            reparto VARCHAR(255),
            riepilogo VARCHAR(255),
            dati LONGTEXT NOT NULL,
            compilato_da VARCHAR(150) NULL,
            compilato_da_nome VARCHAR(255) NULL,
            modificato_da VARCHAR(150) NULL,
            modificato_il VARCHAR(30) NULL,
            stato VARCHAR(20) NULL
        ) DEFAULT CHARSET=utf8mb4
        """
    )
    cursore.execute(
        """
        CREATE TABLE IF NOT EXISTS amministratori (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(100) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            creato_il VARCHAR(30) NOT NULL
        ) DEFAULT CHARSET=utf8mb4
        """
    )
    cursore.execute(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'moduli'",
        (config.DB_NAME,),
    )
    esistenti = {r[0] for r in cursore.fetchall()}
    for colonna, definizione in _COLONNE_NUOVE.items():
        if colonna not in esistenti:
            try:
                cursore.execute(f"ALTER TABLE moduli ADD COLUMN {colonna} {definizione}")
                log.info("Aggiunta colonna moduli.%s", colonna)
            except mysql.connector.Error as errore:
                if errore.errno != 1060:  # 1060 = colonna già esistente (altro worker)
                    raise
    # schede delle versioni precedenti: considerate concluse
    cursore.execute("UPDATE moduli SET stato = 'terminato' WHERE stato IS NULL AND tipo = 'addestramento'")
    cursore.execute("UPDATE moduli SET stato = 'chiusa' WHERE stato IS NULL AND tipo = 'infortuni'")
    F.crea_tabella(cursore)
    conn.commit()
    cursore.close()
    conn.close()


try:
    init_db()
except Exception as errore:  # il sito parte comunque: l'errore comparirà alla prima richiesta
    log.error("Inizializzazione database non riuscita: %s", errore)


# ======================================================================
# Sessione, permessi, CSRF
# ======================================================================

FUSO = ZoneInfo(config.FUSO_ORARIO)
MODALITA_PROXY = config.AUTH_MODE == "proxy"


def adesso():
    """Data e ora locali (Europe/Rome) anche se il server è in UTC."""
    return datetime.now(FUSO).replace(tzinfo=None)


def utente_corrente():
    if MODALITA_PROXY:
        return g.get("utente")
    return session.get("utente")


@app.before_request
def carica_utente_da_proxy():
    """In modalità proxy l'utente arriva da Authelia nelle intestazioni Remote-*."""
    if not MODALITA_PROXY or request.endpoint in ("static", "salute"):
        return None
    # indirizzo di chi ci ha chiamato davvero (prima che ProxyFix lo sostituisca con il client)
    origine = request.environ.get("werkzeug.proxy_fix.orig", {}).get("REMOTE_ADDR", request.remote_addr)
    if not auth.proxy_fidato(origine):
        log.warning("Richiesta non passata dal reverse proxy (da %s): rifiutata", origine)
        abort(401)
    utente = auth.utente_da_intestazioni(request.headers)
    if not utente:
        abort(401)
    g.utente = utente
    if not utente["ruolo"]:
        log.info("Accesso negato a '%s': non amministratore, gruppi ricevuti da Authelia: %s",
                 utente["username"], request.headers.get("Remote-Groups") or "(nessuno)")
        abort(403)
    if session.get("utente_proxy") != utente["username"]:
        session.clear()
        session.permanent = True
        session["utente_proxy"] = utente["username"]
    return None


def login_required(funzione):
    @wraps(funzione)
    def wrapper(*args, **kwargs):
        if not utente_corrente():
            return redirect(url_for("login", next=request.script_root + request.full_path.rstrip("?")))
        return funzione(*args, **kwargs)
    return wrapper


def admin_required(funzione):
    @wraps(funzione)
    @login_required
    def wrapper(*args, **kwargs):
        if not utente_corrente().get("admin"):
            abort(403)
        return funzione(*args, **kwargs)
    return wrapper


def filtro_visibilita():
    """Condizione SQL sulle schede visibili: tutte per gli amministratori, le proprie per gli altri."""
    u = utente_corrente()
    if u.get("admin"):
        return "1=1", []
    return "compilato_da = %s", [u["username"]]


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


@app.before_request
def verifica_csrf():
    if request.method == "POST":
        atteso = session.get("csrf", "")
        ricevuto = request.form.get("csrf_token", "")
        if not atteso or not hmac.compare_digest(atteso, ricevuto):
            log.warning("Token CSRF non valido da %s su %s", request.remote_addr, request.path)
            abort(400)


@app.context_processor
def variabili_template():
    return {
        "csrf_token": csrf_token,
        "utente": utente_corrente(),
        "E": E,
    }


app.add_template_filter(data_it, "data_it")
app.add_template_filter(E.si_no, "si_no")


@app.template_filter("traduci")
def _filtro_traduci(valore, nome_dizionario):
    return E.traduci(valore, getattr(E, nome_dizionario))


def _destinazione_sicura(destinazione):
    if not destinazione:
        return None
    parti = urlparse(destinazione)
    if parti.scheme or parti.netloc or not destinazione.startswith("/") or destinazione.startswith("//"):
        return None
    return destinazione


# ======================================================================
# Accesso
# ======================================================================

@app.route("/salute")
def salute():
    """Controllo di funzionamento per Docker e Caddy (nessun dato, nessun login)."""
    try:
        cursore = get_db().cursor()
        cursore.execute("SELECT 1")
        cursore.fetchall()
        cursore.close()
        return "ok", 200, {"Content-Type": "text/plain"}
    except Exception as errore:
        log.error("Controllo salute fallito: %s", errore)
        return "database non raggiungibile", 503, {"Content-Type": "text/plain"}


@app.route("/login", methods=["GET", "POST"])
def login():
    if MODALITA_PROXY:
        return redirect(url_for("index"))
    destinazione = _destinazione_sicura(request.values.get("next"))
    if utente_corrente() and request.method == "GET":
        return redirect(destinazione or url_for("index"))

    errore = None
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        utente, errore = auth.autentica(get_db(), username, password)
        if utente:
            session.clear()
            session.permanent = True
            session["utente"] = utente
            csrf_token()
            return redirect(destinazione or url_for("index"))

    return render_template("login.html", errore=errore, username=username,
                           destinazione=destinazione or "")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    if MODALITA_PROXY:
        return redirect(config.AUTH_LOGOUT_URL or url_for("index"))
    return redirect(url_for("login"))


@app.errorhandler(401)
def errore_401(_):
    return render_template("errore.html", codice=401, titolo="Accesso tramite portale aziendale",
                           messaggio="Apri il sito dal suo indirizzo aziendale: il login avviene "
                                     "con le credenziali Windows sul portale di accesso."), 401


@app.errorhandler(400)
def errore_400(_):
    return render_template("errore.html", codice=400, titolo="Richiesta non valida",
                           messaggio="La pagina era aperta da troppo tempo o la sessione è scaduta. "
                                     "Torna indietro, ricarica la pagina e riprova."), 400


@app.errorhandler(403)
def errore_403(errore):
    messaggio = ("Il sito è riservato ai capireparto e agli amministratori della "
                 "piattaforma. Se ti serve l'accesso, chiedi all'ufficio IT.")
    if errore.description and errore.description != Forbidden.description:
        messaggio = errore.description
    return render_template("errore.html", codice=403, titolo="Operazione non consentita"
                           if utente_corrente() and utente_corrente().get("ruolo") else "Accesso non consentito",
                           messaggio=messaggio), 403


@app.errorhandler(404)
def errore_404(_):
    return render_template("errore.html", codice=404, titolo="Pagina non trovata",
                           messaggio="La scheda o la pagina richiesta non esiste."), 404


# ======================================================================
# Lettura dei form
# ======================================================================

def _righe(form, campi, obbligatorio):
    """Ricompone le righe delle tabelle dinamiche (campi con nome[])."""
    colonne = {chiave: form.getlist(nome) for chiave, nome in campi.items()}
    righe = []
    for i, valore in enumerate(colonne[obbligatorio]):
        if valore.strip() == "":
            continue
        righe.append({chiave: (valori[i].strip() if i < len(valori) else "")
                      for chiave, valori in colonne.items()})
    return righe


def _t(form, nome):
    return form.get(nome, "").strip()


# --- DoAS 02-08 -------------------------------------------------------

def leggi_addestramento(form):
    """Parte compilata all'apertura dell'addestramento."""
    dati = {
        "reparto": _t(form, "reparto"),
        "mansione": _t(form, "mansione"),
        "lavoratori": _righe(form, {
            "nome": "lavoratore_nome[]",
            "data_assunzione": "lavoratore_assunzione[]",
            "note": "lavoratore_note[]",
        }, "nome"),
        "motivazione": form.getlist("motivazione"),
        "contenuti": [c for c in form.getlist("contenuti") if c in E.CONTENUTI],
        "addestratore_nome": _t(form, "addestratore_nome"),
        "addestratore_ruolo": form.get("addestratore_ruolo", ""),
        "addestratore_ruolo_altro": _t(form, "addestratore_ruolo_altro"),
        "oggetti": _righe(form, {"descrizione": "ogg_descrizione[]", "tipo": "ogg_tipo[]"}, "descrizione"),
        "data_inizio": form.get("data_inizio", ""),
        "note_addestramento": _t(form, "note_addestramento"),
    }
    return dati


def leggi_termine(form):
    """Parte compilata con «Termina addestramento»."""
    return {
        "ore_totali": form.get("ore_totali", ""),
        "fasi_illustrate": {f: (f in form) for f in E.FASI_CHIAVI},
        "verifica": [v for v in form.getlist("verifica") if v in E.VERIFICHE],
        "esito": form.get("esito", "") if form.get("esito") in E.ESITI else "",
        "prescrizioni": _t(form, "prescrizioni"),
    }


def colonne_addestramento(dati):
    n = len(dati.get("lavoratori", []))
    riepilogo = f"{n} lavoratore/i - {dati.get('mansione') or dati.get('reparto') or 'addestramento'}"
    return dati.get("data_inizio", ""), dati.get("reparto", ""), riepilogo[:255]


# --- DoAS 08-02 -------------------------------------------------------

def leggi_segnalazione(form):
    """Parte compilata da chi segnala l'evento (caporeparto o amministratore)."""
    return {
        "nominativo_coinvolto": _t(form, "nominativo_coinvolto"),
        "mansione": _t(form, "mansione"),
        "reparto": _t(form, "reparto"),
        "data_accaduto": form.get("data_accaduto", ""),
        "ora_accaduto": form.get("ora_accaduto", ""),
        "tipo_lavorazione": _t(form, "tipo_lavorazione"),
        "lavoro_abituale": form.get("lavoro_abituale", ""),
        "descrizione_accaduto": _t(form, "descrizione_accaduto"),
        "lesioni": _t(form, "lesioni"),
        "abbandonato_posto": form.get("abbandonato_posto", ""),
        "pronto_soccorso": form.get("pronto_soccorso", ""),
        "medicato_azienda": form.get("medicato_azienda", ""),
        "dpi_indossati": form.get("dpi_indossati", ""),
        "dpi_quali": _t(form, "dpi_quali"),
        "personale_coinvolto": _righe(form, {
            "nominativo": "pc_nominativo[]",
            "reparto": "pc_reparto[]",
            "mansione": "pc_mansione[]",
            "ruolo": "pc_ruolo[]",
        }, "nominativo"),
        "note": _t(form, "note"),
    }


CAMPI_RSPP = ("tipo_evento", "matrice_ambientale", "giorni_infortunio", "cause", "causa_altro",
              "azioni_correttive", "note_rspp", "datore_lavoro", "resp_personale", "dirigente",
              "rspp", "rls", "conferma_condivisione")


def leggi_rspp(form):
    """Parte riservata all'RSPP (amministratore)."""
    tipo = form.get("tipo_evento", "")
    return {
        "tipo_evento": tipo if tipo in E.TIPI_EVENTO_SCELTA else "",
        "matrice_ambientale": form.getlist("matrice_ambientale") if tipo == "incidente_ambientale" else [],
        "giorni_infortunio": form.get("giorni_infortunio", ""),
        "cause": [c for c in form.getlist("cause") if c in E.CAUSE],
        "causa_altro": _t(form, "causa_altro") if "altro" in form.getlist("cause") else "",
        "azioni_correttive": _righe(form, {
            "descrizione": "az_descrizione[]",
            "tempi": "az_tempi[]",
            "responsabile": "az_responsabile[]",
        }, "descrizione"),
        "note_rspp": _t(form, "note_rspp"),
        "datore_lavoro": _t(form, "datore_lavoro"),
        "resp_personale": _t(form, "resp_personale"),
        "dirigente": _t(form, "dirigente"),
        "rspp": _t(form, "rspp"),
        "rls": [r.strip() for r in form.getlist("rls[]")],
        "conferma_condivisione": "conferma_condivisione" in form,
    }


def ha_dati_rspp(dati):
    return any(dati.get(k) for k in CAMPI_RSPP)


def colonne_infortuni(dati):
    parti = [p for p in (dati.get("nominativo_coinvolto"), dati.get("reparto")) if p]
    riepilogo = " · ".join(parti) or "Segnalazione"
    return dati.get("data_accaduto", ""), dati.get("reparto", ""), riepilogo[:255]


def vista_per(utente, tipo, dati):
    """Dati mostrabili all'utente: ai capireparto non arriva la parte dell'RSPP."""
    if tipo == "infortuni" and not utente.get("admin"):
        return {k: v for k, v in dati.items()
                if k not in CAMPI_RSPP and k not in ("infortunio", "quasi_infortunio", "incidente",
                                                     "malore", "incidente_ambientale", "tipologia_incidente")}
    return dati


# ======================================================================
# Permessi sulle schede
# ======================================================================

def _proprietario(riga):
    return riga.get("compilato_da") == utente_corrente()["username"]


def chiusa(riga):
    return (riga["tipo"] == "addestramento" and riga.get("stato") == "terminato") or \
           (riga["tipo"] == "infortuni" and riga.get("stato") == "chiusa")


def puo_modificare(riga):
    if chiusa(riga):
        return False          # prima va riaperta dall'amministratore
    return utente_corrente().get("admin") or _proprietario(riga)


def puo_terminare(riga):
    return riga["tipo"] == "addestramento" and riga.get("stato") == "in_corso" and \
        (utente_corrente().get("admin") or _proprietario(riga))


@app.context_processor
def permessi_template():
    return {"puo_modificare": puo_modificare, "puo_terminare": puo_terminare, "chiusa": chiusa}


# ======================================================================
# Salvataggio
# ======================================================================

def _ora():
    return adesso().isoformat(timespec="seconds")


def _firma_dal_form(nome_campo):
    return F.immagine_valida(request.form.get(nome_campo, ""))


def _inserisci(tipo, stato, dati, colonne):
    u = utente_corrente()
    data_evento, reparto, riepilogo = colonne
    cursore = get_db().cursor()
    cursore.execute(
        "INSERT INTO moduli (tipo, data_invio, data_evento, reparto, riepilogo, dati, "
        "compilato_da, compilato_da_nome, stato) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (tipo, _ora(), data_evento, reparto, riepilogo,
         json.dumps(dati, ensure_ascii=False), u["username"], u["nome"], stato),
    )
    nuovo_id = cursore.lastrowid
    cursore.close()
    log.info("Scheda %s #%s creata da %s", tipo, nuovo_id, u["username"])
    return nuovo_id


def _aggiorna(modulo_id, stato, dati, colonne):
    u = utente_corrente()
    data_evento, reparto, riepilogo = colonne
    cursore = get_db().cursor()
    cursore.execute(
        "UPDATE moduli SET data_evento = %s, reparto = %s, riepilogo = %s, dati = %s, stato = %s, "
        "modificato_da = %s, modificato_il = %s WHERE id = %s",
        (data_evento, reparto, riepilogo, json.dumps(dati, ensure_ascii=False), stato,
         u["nome"], _ora(), modulo_id),
    )
    cursore.close()


def _salva_firma(modulo_id, tipo, ruolo, nome, dati, nome_campo, indice=0):
    immagine = _firma_dal_form(nome_campo)
    if not immagine:
        return False
    cursore = get_db().cursor()
    F.salva(cursore, modulo_id, tipo, ruolo, nome, immagine, utente_corrente()["nome"], _ora(), dati, indice)
    cursore.close()
    return True


def _stato_infortunio(dati, chiudi):
    if chiudi:
        return "chiusa"
    return "in_analisi" if ha_dati_rspp(dati) else "segnalata"


# ======================================================================
# Pagine
# ======================================================================

@app.route("/")
@login_required
def index():
    return render_template("index.html", inviato=request.args.get("inviato"))


@app.route("/addestramento", methods=["GET", "POST"])
@login_required
def addestramento():
    if request.method == "POST":
        dati = leggi_addestramento(request.form)
        nuovo_id = _inserisci("addestramento", "in_corso", dati, colonne_addestramento(dati))
        get_db().commit()
        if request.form.get("azione") == "termina":
            return redirect(url_for("termina", modulo_id=nuovo_id))
        return redirect(url_for("dettaglio", modulo_id=nuovo_id, msg="creata"))
    return render_template("form_addestramento.html", d={"data_inizio": adesso().date().isoformat()}, riga=None)


@app.route("/infortuni", methods=["GET", "POST"])
@login_required
def infortuni():
    u = utente_corrente()
    if request.method == "POST":
        dati = leggi_segnalazione(request.form)
        chiudi = False
        if u["admin"]:
            dati.update(leggi_rspp(request.form))
            chiudi = request.form.get("azione") == "chiudi"
        if chiudi:
            dati.update(chiusa_il=_ora(), chiusa_da=u["nome"])
        nuovo_id = _inserisci("infortuni", _stato_infortunio(dati, chiudi), dati, colonne_infortuni(dati))
        _salva_firma(nuovo_id, "infortuni", "segnalante", u["nome"], dati, "firma_segnalante")
        if chiudi:
            _salva_firma(nuovo_id, "infortuni", "rspp", dati.get("rspp") or u["nome"], dati, "firma_rspp")
        get_db().commit()
        return redirect(url_for("index", inviato=nuovo_id))
    return render_template("form_infortuni.html",
                           d={"data_accaduto": adesso().date().isoformat()}, riga=None, firme_scheda=[])


def _carica(modulo_id):
    """Scheda visibile all'utente corrente, altrimenti 404 (non si rivela che esiste)."""
    condizione, params = filtro_visibilita()
    cursore = get_db().cursor(dictionary=True)
    cursore.execute(f"SELECT * FROM moduli WHERE id = %s AND {condizione}", [modulo_id] + params)
    riga = cursore.fetchone()
    cursore.close()
    if riga is None:
        abort(404)
    return riga, json.loads(riga["dati"])


def _firme(riga, dati):
    cursore = get_db().cursor(dictionary=True)
    elenco = F.carica(cursore, riga["id"], riga["tipo"], dati)
    cursore.close()
    if riga["tipo"] == "infortuni" and not utente_corrente().get("admin"):
        elenco = [f for f in elenco if f["ruolo"] != "rspp"]
    return elenco


@app.route("/archivio")
@login_required
def archivio():
    tipo_filtro = request.args.get("tipo", "")
    if tipo_filtro not in ("", "addestramento", "infortuni", "aperte"):
        tipo_filtro = ""
    testo_filtro = request.args.get("q", "").strip()

    condizione, params = filtro_visibilita()
    query = f"SELECT * FROM moduli WHERE {condizione}"
    if tipo_filtro == "aperte":
        query += " AND stato IN ('in_corso', 'segnalata', 'in_analisi')"
    elif tipo_filtro:
        query += " AND tipo = %s"
        params.append(tipo_filtro)
    if testo_filtro:
        query += " AND (reparto LIKE %s OR riepilogo LIKE %s OR compilato_da_nome LIKE %s)"
        params += [f"%{testo_filtro}%"] * 3
    query += " ORDER BY id DESC"

    db = get_db()
    cursore = db.cursor(dictionary=True)
    cursore.execute(query, params)
    righe = cursore.fetchall()
    if utente_corrente().get("admin"):
        for r in righe:   # tipologia dell'evento: colonna riservata all'amministratore
            if r["tipo"] == "infortuni":
                r["evento"] = E.traduci(E.normalizza("infortuni", json.loads(r["dati"])).get("tipo_evento"),
                                        E.TIPI_EVENTO)

    trenta_giorni = (adesso() - timedelta(days=30)).isoformat(timespec="seconds")
    cursore.execute(
        "SELECT COUNT(*) AS totale, "
        "SUM(tipo = 'infortuni' AND stato <> 'chiusa') AS infortuni_aperti, "
        "SUM(tipo = 'addestramento' AND stato = 'in_corso') AS addestramenti_in_corso, "
        f"SUM(data_invio >= %s) AS recenti FROM moduli WHERE {condizione}",
        [trenta_giorni] + filtro_visibilita()[1],
    )
    kpi = {k: int(v or 0) for k, v in cursore.fetchone().items()}
    cursore.close()

    return render_template("archivio.html", righe=righe, kpi=kpi,
                           tipo_filtro=tipo_filtro, testo_filtro=testo_filtro,
                           messaggio=request.args.get("msg"))


@app.route("/archivio/<int:modulo_id>")
@login_required
def dettaglio(modulo_id):
    riga, dati = _carica(modulo_id)
    d = E.normalizza(riga["tipo"], dati)
    return render_template("dettaglio.html", riga=riga, dati=vista_per(utente_corrente(), riga["tipo"], d),
                           firme_scheda=_firme(riga, dati), messaggio=request.args.get("msg"))


@app.route("/archivio/<int:modulo_id>/modifica", methods=["GET", "POST"])
@login_required
def modifica(modulo_id):
    riga, dati = _carica(modulo_id)
    tipo = riga["tipo"]
    if not puo_modificare(riga):
        abort(403, "La scheda è conclusa: per modificarla un amministratore deve prima riaprirla."
              if chiusa(riga) else None)
    u = utente_corrente()

    if request.method == "POST":
        if tipo == "addestramento":
            nuovi = dict(dati)
            nuovi.update(leggi_addestramento(request.form))
            for vecchio in ("tipo_oggetto", "descrizione_oggetto", "data_compilazione"):
                nuovi.pop(vecchio, None)
            _aggiorna(modulo_id, riga["stato"], nuovi, colonne_addestramento(nuovi))
            get_db().commit()
            if request.form.get("azione") == "termina":
                return redirect(url_for("termina", modulo_id=modulo_id))
        else:
            nuovi = dict(dati)                         # la parte dell'RSPP resta com'è...
            nuovi.update(leggi_segnalazione(request.form))
            chiudi = False
            if u["admin"]:                             # ...a meno che modifichi l'amministratore
                nuovi.update(leggi_rspp(request.form))
                chiudi = request.form.get("azione") == "chiudi"
            if chiudi:
                nuovi.update(chiusa_il=_ora(), chiusa_da=u["nome"])
            _aggiorna(modulo_id, _stato_infortunio(nuovi, chiudi), nuovi, colonne_infortuni(nuovi))
            if _proprietario(riga):                    # la firma del segnalante la mette solo lui
                _salva_firma(modulo_id, tipo, "segnalante", u["nome"], nuovi, "firma_segnalante")
            if chiudi:
                _salva_firma(modulo_id, tipo, "rspp", nuovi.get("rspp") or u["nome"], nuovi, "firma_rspp")
            get_db().commit()
        log.info("Scheda #%s modificata da %s", modulo_id, u["username"])
        return redirect(url_for("dettaglio", modulo_id=modulo_id, msg="modificata"))

    d = E.normalizza(tipo, dati)
    if tipo == "addestramento":
        return render_template("form_addestramento.html", d=d, riga=riga)
    return render_template("form_infortuni.html", d=vista_per(u, tipo, d), riga=riga,
                           firme_scheda=_firme(riga, dati))


@app.route("/archivio/<int:modulo_id>/termina", methods=["GET", "POST"])
@login_required
def termina(modulo_id):
    riga, dati = _carica(modulo_id)
    if not puo_terminare(riga):
        abort(403, "Questo addestramento è già terminato." if chiusa(riga) else None)
    d = E.normalizza("addestramento", dati)
    errore = None
    if request.method == "POST":
        termine = leggi_termine(request.form)
        if not termine["esito"]:
            errore = "Indica l'esito dell'addestramento."
            d.update(termine)
        else:
            u = utente_corrente()
            d.update(termine)
            d.update(data_fine=adesso().date().isoformat(), terminato_da=u["nome"])
            _aggiorna(modulo_id, "terminato", d, colonne_addestramento(d))
            firmate = 0
            for i, lav in enumerate(d.get("lavoratori", [])):
                firmate += _salva_firma(modulo_id, "addestramento", "lavoratore", lav.get("nome"), d,
                                        f"firma_lavoratore_{i}", indice=i)
            firmate += _salva_firma(modulo_id, "addestramento", "addestratore",
                                    d.get("addestratore_nome") or "Addestratore", d, "firma_addestratore")
            get_db().commit()
            log.info("Addestramento #%s terminato da %s (%s firme)", modulo_id, u["username"], firmate)
            return redirect(url_for("dettaglio", modulo_id=modulo_id, msg="terminato"))
    return render_template("termina_addestramento.html", riga=riga, d=d, errore=errore,
                           oggi=adesso().date().isoformat())


@app.route("/archivio/<int:modulo_id>/riapri", methods=["POST"])
@admin_required
def riapri(modulo_id):
    riga, dati = _carica(modulo_id)
    if not chiusa(riga):
        return redirect(url_for("dettaglio", modulo_id=modulo_id))
    cursore = get_db().cursor()
    if riga["tipo"] == "addestramento":
        for k in ("data_fine", "terminato_da"):
            dati.pop(k, None)
        F.elimina(cursore, modulo_id)               # le firme valevano per la versione chiusa
        stato = "in_corso"
    else:
        for k in ("chiusa_il", "chiusa_da"):
            dati.pop(k, None)
        F.elimina(cursore, modulo_id, ["rspp"])
        stato = "in_analisi"
    cursore.close()
    _aggiorna(modulo_id, stato, dati,
              colonne_addestramento(dati) if riga["tipo"] == "addestramento" else colonne_infortuni(dati))
    get_db().commit()
    log.warning("Scheda #%s riaperta da %s", modulo_id, utente_corrente()["username"])
    return redirect(url_for("dettaglio", modulo_id=modulo_id, msg="riaperta"))


@app.route("/archivio/<int:modulo_id>/elimina", methods=["POST"])
@admin_required
def elimina(modulo_id):
    _carica(modulo_id)
    db = get_db()
    cursore = db.cursor()
    cursore.execute("DELETE FROM moduli WHERE id = %s", (modulo_id,))
    db.commit()
    cursore.close()
    log.warning("Scheda #%s eliminata da %s", modulo_id, utente_corrente()["username"])
    return redirect(url_for("archivio", msg="eliminata"))


@app.route("/archivio/<int:modulo_id>/pdf")
@login_required
def esporta_pdf(modulo_id):
    riga, dati = _carica(modulo_id)
    u = utente_corrente()
    d = vista_per(u, riga["tipo"], E.normalizza(riga["tipo"], dati))
    return Response(
        genera_pdf(riga, d, _firme(riga, dati), completo=u.get("admin", False)),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=scheda_{modulo_id}.pdf"},
    )


@app.route("/archivio/export.csv")
@login_required
def esporta_csv():
    condizione, params = filtro_visibilita()
    cursore = get_db().cursor(dictionary=True)
    cursore.execute(f"SELECT * FROM moduli WHERE {condizione} ORDER BY id DESC", params)
    righe = cursore.fetchall()
    cursore.close()
    u = utente_corrente()

    output = io.StringIO()
    output.write("﻿")  # BOM: Excel apre correttamente le lettere accentate
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["id", "tipo", "stato", "data_invio", "data_evento", "reparto", "riepilogo",
                     "compilato_da", "modificato_da", "modificato_il", "dati_json"])
    for r in righe:
        dati = vista_per(u, r["tipo"], json.loads(r["dati"]))
        writer.writerow([r["id"], r["tipo"], E.stato_etichetta(r["tipo"], r.get("stato")), r["data_invio"],
                         r["data_evento"], r["reparto"], r["riepilogo"],
                         r.get("compilato_da_nome") or r.get("compilato_da") or "",
                         r.get("modificato_da") or "", r.get("modificato_il") or "",
                         json.dumps(dati, ensure_ascii=False)])

    nome = f"archivio_moduli_{adesso():%Y%m%d}.csv"
    return Response(
        output.getvalue().encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={nome}"},
    )


if __name__ == "__main__":
    # Solo per prove in locale. In produzione si usa gunicorn (vedi Dockerfile / servizio systemd).
    app.run(host="127.0.0.1", port=5000, debug=False)
