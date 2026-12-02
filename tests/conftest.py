"""
Configurazione dei test.

Serve un MySQL/MariaDB raggiungibile; i parametri si passano con variabili d'ambiente
(DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME). Il database DB_NAME (default
"moduli_test") viene creato se manca e SVUOTATO prima di ogni test: non usare mai
il database di produzione.

    DB_USER=root DB_PASSWORD=... pytest -q
"""
import os
import pathlib
import re
import sys

import pytest

RADICE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE))

# valori di prova (le variabili già impostate hanno la precedenza)
for chiave, valore in {
    "SECRET_KEY": "chiave-di-test",
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "3306",
    "DB_USER": "root",
    "DB_PASSWORD": "test",
    "DB_NAME": "moduli_test",
}.items():
    os.environ.setdefault(chiave, valore)
os.environ.update({
    "AUTH_MODE": "proxy",
    "AUTH_TRUSTED_PROXIES": "10.9.0.0/24",
    "AUTH_LOGOUT_URL": "https://auth.esempio.test/logout",
    "ADMIN_UTENTI": "admin.test,DOMINIO\\Secondo.Admin",
    "GRUPPO_CAPIREPARTO": "Capireparto",
    "FUSO_ORARIO": "Europe/Rome",
})
assert "test" in os.environ["DB_NAME"], "Per sicurezza i test girano solo su un database con 'test' nel nome"

import app as modulo_app  # noqa: E402  (dopo l'impostazione delle variabili)

IP_PROXY = "10.9.0.4"


@pytest.fixture(scope="session")
def app():
    modulo_app.init_db()
    modulo_app.app.config["TESTING"] = True
    return modulo_app


@pytest.fixture(autouse=True)
def database_vuoto(app):
    conn = app._connetti()
    cursore = conn.cursor()
    cursore.execute("DELETE FROM moduli")
    cursore.execute("DELETE FROM amministratori")
    conn.commit()
    cursore.close()
    conn.close()
    yield


class Browser:
    """Client di prova che si presenta come il reverse proxy con l'utente indicato."""

    def __init__(self, app, utente, gruppi="Domain Users", nome=None, ip=IP_PROXY):
        self.client = app.app.test_client()
        self.intestazioni = {"Remote-User": utente, "Remote-Groups": gruppi,
                             "Remote-Name": nome or utente, "Remote-Email": f"{utente}@esempio.test"}
        self.ambiente = {"REMOTE_ADDR": ip}

    def get(self, url):
        return self.client.get(url, headers=self.intestazioni, environ_base=self.ambiente)

    def token(self):
        html = self.get("/").get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def post(self, url, dati=None, token=True):
        dati = dict(dati or {})
        if token:
            dati["csrf_token"] = self.token()
        return self.client.post(url, data=dati, headers=self.intestazioni, environ_base=self.ambiente)


@pytest.fixture
def browser(app):
    def crea(utente, gruppi="Domain Users", **kw):
        return Browser(app, utente, gruppi, **kw)
    return crea


def id_inviato(risposta):
    """Numero della scheda appena creata, dal redirect (home con ?inviato=N oppure dettaglio)."""
    trovato = re.search(r"inviato=(\d+)", risposta.location) or re.search(r"/archivio/(\d+)", risposta.location)
    return int(trovato.group(1))


def firma_png(vuota=False):
    """Data URL di una firma finta disegnata con Pillow."""
    import base64
    import io
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
    if not vuota:
        ImageDraw.Draw(img).line([(20, 90), (80, 30), (140, 80), (220, 25), (280, 70)], fill=(12, 11, 11, 255), width=4)
    buffer = io.BytesIO()
    img.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


# parte compilata da chi segnala (i campi RSPP inviati da un caporeparto devono essere ignorati)
INFORTUNIO = {
    "nominativo_coinvolto": "Niccolò D’Alessandro", "mansione": "Operatore", "reparto": "Montaggio",
    "data_accaduto": "2026-11-29", "ora_accaduto": "10:15", "tipo_lavorazione": "Assemblaggio",
    "lavoro_abituale": "si", "descrizione_accaduto": "Taglio al dito – costo stimato 50 € “urgente”",
    "lesioni": "Taglio superficiale", "abbandonato_posto": "no", "pronto_soccorso": "no",
    "medicato_azienda": "si", "dpi_indossati": "no", "dpi_quali": "Guanti",
    "pc_nominativo[]": ["Anna Bianchi", ""], "pc_reparto[]": ["Collaudo", ""],
    "pc_mansione[]": ["Operatrice", ""], "pc_ruolo[]": ["Testimone", ""],
    "note": "Nota del segnalante",
}

RSPP = {
    "tipo_evento": "infortunio", "giorni_infortunio": "3",
    "cause": ["errore_procedurale", "altro"], "causa_altro": "Fretta di fine turno",
    "az_descrizione[]": ["Carter di protezione"], "az_tempi[]": ["30 gg"], "az_responsabile[]": ["Manutenzione"],
    "note_rspp": "Analisi completata", "datore_lavoro": "Carlo Rossi", "rspp": "Ing. Verdi",
    "rls[]": ["R1", "", ""], "conferma_condivisione": "on",
}

ADDESTRAMENTO = {
    "reparto": "Pulitura", "mansione": "Pulitore", "data_inizio": "2026-11-30",
    "lavoratore_nome[]": ["Luca Verdi", "Marco Neri"], "lavoratore_assunzione[]": ["2026-10-01", ""],
    "lavoratore_note[]": ["", ""], "motivazione": ["nuova_assunzione"], "contenuti": ["addestramento", "dpi"],
    "addestratore_nome": "Pippo", "addestratore_ruolo": "altro", "addestratore_ruolo_altro": "Capoturno",
    "ogg_tipo[]": ["macchina", "dpi"], "ogg_descrizione[]": ["Tornio CNC", "Guanti antitaglio"],
    "note_addestramento": "Turno del mattino",
}

TERMINE = {
    "ore_totali": "40", "sicurezze": "on", "dpi_obbligatori": "on",
    "verifica": ["osservazione", "prova_pratica"], "esito": "competente", "prescrizioni": "",
}
