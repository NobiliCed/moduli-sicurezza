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
from werkzeug.middleware.proxy_fix import ProxyFix

import auth
import config
import etichette as E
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
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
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
            modificato_il VARCHAR(30) NULL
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
def errore_403(_):
    return render_template("errore.html", codice=403, titolo="Accesso non consentito",
                           messaggio="Il sito è riservato ai capireparto e agli amministratori della "
                                     "piattaforma. Se ti serve l'accesso, chiedi all'ufficio IT."), 403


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


def leggi_addestramento(form):
    lavoratori = _righe(form, {
        "nome": "lavoratore_nome[]",
        "data_assunzione": "lavoratore_assunzione[]",
        "note": "lavoratore_note[]",
        "conferma": "lavoratore_conferma[]",
    }, "nome")
    for l in lavoratori:
        l["conferma"] = l["conferma"] == "si"

    dati = {
        "data_compilazione": form.get("data_compilazione", ""),
        "reparto": form.get("reparto", "").strip(),
        "mansione": form.get("mansione", "").strip(),
        "lavoratori": lavoratori,
        "motivazione": form.getlist("motivazione"),
        "addestratore_nome": form.get("addestratore_nome", "").strip(),
        "addestratore_ruolo": form.get("addestratore_ruolo", ""),
        "addestratore_ruolo_altro": form.get("addestratore_ruolo_altro", "").strip(),
        "tipo_oggetto": form.getlist("tipo_oggetto"),
        "descrizione_oggetto": form.get("descrizione_oggetto", "").strip(),
        "data_inizio": form.get("data_inizio", ""),
        "ore_totali": form.get("ore_totali", ""),
        "note_addestramento": form.get("note_addestramento", "").strip(),
        "fasi_illustrate": {f: (f in form) for f in E.FASI_CHIAVI},
        "esito": form.get("esito", ""),
        "prescrizioni": form.get("prescrizioni", "").strip(),
        "conferma_addestratore": "conferma_addestratore" in form,
    }
    riepilogo = f"{len(lavoratori)} lavoratore/i - {dati['mansione']}"
    return dati, dati["data_compilazione"], dati["reparto"], riepilogo


def leggi_infortuni(form):
    personale = _righe(form, {
        "nominativo": "pc_nominativo[]",
        "reparto": "pc_reparto[]",
        "mansione": "pc_mansione[]",
        "ruolo": "pc_ruolo[]",
    }, "nominativo")
    azioni = _righe(form, {
        "descrizione": "az_descrizione[]",
        "tempi": "az_tempi[]",
        "responsabile": "az_responsabile[]",
    }, "descrizione")

    data_accaduto = form.get("data_accaduto", "")
    ora_accaduto = form.get("ora_accaduto", "")
    dati = {
        "infortunio": form.get("infortunio", ""),
        "quasi_infortunio": form.get("quasi_infortunio", ""),
        "incidente": form.get("incidente", ""),
        "malore": form.get("malore", ""),
        "incidente_ambientale": form.get("incidente_ambientale", ""),
        "data": form.get("data", ""),
        "tipologia_incidente": form.get("tipologia_incidente", "").strip(),
        "matrice_ambientale": form.getlist("matrice_ambientale"),
        "nominativo_coinvolto": form.get("nominativo_coinvolto", "").strip(),
        "mansione_reparto": form.get("mansione_reparto", "").strip(),
        "data_accaduto": data_accaduto,
        "ora_accaduto": ora_accaduto,
        "data_ora_accaduto": f"{data_accaduto} {ora_accaduto}".strip(),
        "luogo": form.get("luogo", "").strip(),
        "tipo_lavorazione": form.get("tipo_lavorazione", "").strip(),
        "lavoro_abituale": form.get("lavoro_abituale", ""),
        "descrizione_accaduto": form.get("descrizione_accaduto", "").strip(),
        "lesioni": form.get("lesioni", "").strip(),
        "giorni_infortunio": form.get("giorni_infortunio", ""),
        "abbandonato_posto": form.get("abbandonato_posto", ""),
        "pronto_soccorso": form.get("pronto_soccorso", ""),
        "medicato_azienda": form.get("medicato_azienda", ""),
        "dpi_indossati": form.get("dpi_indossati", ""),
        "dpi_quali": form.get("dpi_quali", "").strip(),
        "personale_coinvolto": personale,
        "azioni_correttive": azioni,
        "note": form.get("note", "").strip(),
        "datore_lavoro": form.get("datore_lavoro", "").strip(),
        "resp_personale": form.get("resp_personale", "").strip(),
        "dirigente": form.get("dirigente", "").strip(),
        "rspp": form.get("rspp", "").strip(),
        "rls": [r.strip() for r in form.getlist("rls[]")],
        "conferma_condivisione": "conferma_condivisione" in form,
    }
    riepilogo = ", ".join(E.tipi_evento(dati)) or dati["tipologia_incidente"] or "Evento"
    if dati["nominativo_coinvolto"]:
        riepilogo += f" - {dati['nominativo_coinvolto']}"
    return dati, dati["data"], dati["mansione_reparto"], riepilogo[:255]


LETTORI = {"addestramento": leggi_addestramento, "infortuni": leggi_infortuni}
TEMPLATE_FORM = {"addestramento": "form_addestramento.html", "infortuni": "form_infortuni.html"}


def _prepara_per_form(tipo, dati):
    """Adatta i dati salvati con versioni precedenti per ripopolare il form."""
    dati = dict(dati)
    if tipo == "infortuni" and "data_accaduto" not in dati:
        parti = (dati.get("data_ora_accaduto") or "").split(" ")
        if parti and len(parti[0]) == 10 and parti[0][4] == "-":
            dati["data_accaduto"] = parti[0]
            if len(parti) > 1 and ":" in parti[1]:
                dati["ora_accaduto"] = parti[1]
    return dati


def _ora():
    return adesso().isoformat(timespec="seconds")


def _salva_nuovo(tipo):
    dati, data_evento, reparto, riepilogo = LETTORI[tipo](request.form)
    u = utente_corrente()
    db = get_db()
    cursore = db.cursor()
    cursore.execute(
        "INSERT INTO moduli (tipo, data_invio, data_evento, reparto, riepilogo, dati, "
        "compilato_da, compilato_da_nome) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (tipo, _ora(), data_evento, reparto, riepilogo,
         json.dumps(dati, ensure_ascii=False), u["username"], u["nome"]),
    )
    db.commit()
    nuovo_id = cursore.lastrowid
    cursore.close()
    log.info("Scheda %s #%s inviata da %s", tipo, nuovo_id, u["username"])
    return nuovo_id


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
        nuovo_id = _salva_nuovo("addestramento")
        return redirect(url_for("index", inviato=nuovo_id))
    return render_template("form_addestramento.html", d={}, riga=None,
                           oggi=adesso().date().isoformat())


@app.route("/infortuni", methods=["GET", "POST"])
@login_required
def infortuni():
    if request.method == "POST":
        nuovo_id = _salva_nuovo("infortuni")
        return redirect(url_for("index", inviato=nuovo_id))
    return render_template("form_infortuni.html", d={}, riga=None,
                           oggi=adesso().date().isoformat())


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


@app.route("/archivio")
@login_required
def archivio():
    tipo_filtro = request.args.get("tipo", "")
    if tipo_filtro not in ("", "addestramento", "infortuni"):
        tipo_filtro = ""
    testo_filtro = request.args.get("q", "").strip()

    condizione, params = filtro_visibilita()
    query = f"SELECT * FROM moduli WHERE {condizione}"
    if tipo_filtro:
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

    trenta_giorni = (adesso() - timedelta(days=30)).isoformat(timespec="seconds")
    cursore.execute(
        "SELECT COUNT(*) AS totale, "
        "SUM(tipo = 'infortuni') AS infortuni, "
        "SUM(tipo = 'addestramento') AS addestramento, "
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
    return render_template("dettaglio.html", riga=riga, dati=dati,
                           messaggio=request.args.get("msg"))


@app.route("/archivio/<int:modulo_id>/modifica", methods=["GET", "POST"])
@login_required
def modifica(modulo_id):
    riga, dati = _carica(modulo_id)
    tipo = riga["tipo"]
    if tipo not in LETTORI:
        abort(404)

    if request.method == "POST":
        nuovi, data_evento, reparto, riepilogo = LETTORI[tipo](request.form)
        u = utente_corrente()
        db = get_db()
        cursore = db.cursor()
        cursore.execute(
            "UPDATE moduli SET data_evento = %s, reparto = %s, riepilogo = %s, dati = %s, "
            "modificato_da = %s, modificato_il = %s WHERE id = %s",
            (data_evento, reparto, riepilogo, json.dumps(nuovi, ensure_ascii=False),
             u["nome"], _ora(), modulo_id),
        )
        db.commit()
        cursore.close()
        log.info("Scheda #%s modificata da %s", modulo_id, u["username"])
        return redirect(url_for("dettaglio", modulo_id=modulo_id, msg="modificata"))

    return render_template(TEMPLATE_FORM[tipo], d=_prepara_per_form(tipo, dati), riga=riga,
                           oggi=adesso().date().isoformat())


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
    return Response(
        genera_pdf(riga, dati),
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

    output = io.StringIO()
    output.write("﻿")  # BOM: Excel apre correttamente le lettere accentate
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["id", "tipo", "data_invio", "data_evento", "reparto", "riepilogo",
                     "compilato_da", "modificato_da", "modificato_il", "dati_json"])
    for r in righe:
        writer.writerow([r["id"], r["tipo"], r["data_invio"], r["data_evento"], r["reparto"],
                         r["riepilogo"], r.get("compilato_da_nome") or r.get("compilato_da") or "",
                         r.get("modificato_da") or "", r.get("modificato_il") or "", r["dati"]])

    nome = f"archivio_moduli_{adesso():%Y%m%d}.csv"
    return Response(
        output.getvalue().encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={nome}"},
    )


if __name__ == "__main__":
    # Solo per prove in locale. In produzione si usa gunicorn (vedi servizio systemd).
    app.run(host="127.0.0.1", port=5000, debug=False)
