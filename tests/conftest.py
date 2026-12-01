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
    return int(re.search(r"inviato=(\d+)", risposta.location).group(1))


INFORTUNIO = {
    "data": "2026-11-30", "infortunio": "si", "quasi_infortunio": "no",
    "nominativo_coinvolto": "Niccolò D’Alessandro", "mansione_reparto": "Montaggio",
    "data_accaduto": "2026-11-29", "ora_accaduto": "10:15",
    "descrizione_accaduto": "Taglio al dito – costo stimato 50 € “urgente”",
    "matrice_ambientale": ["aria", "acqua"],
    "pc_nominativo[]": ["Anna Bianchi", ""], "pc_reparto[]": ["Collaudo", ""],
    "pc_mansione[]": ["Operatrice", ""], "pc_ruolo[]": ["Testimone", ""],
    "az_descrizione[]": ["Carter di protezione"], "az_tempi[]": ["30 gg"], "az_responsabile[]": ["RSPP"],
    "rls[]": ["R1", "", ""], "conferma_condivisione": "on",
}

ADDESTRAMENTO = {
    "data_compilazione": "2026-11-30", "reparto": "Pulitura", "mansione": "Pulitore",
    "lavoratore_nome[]": ["Luca Verdi", "Marco Neri"], "lavoratore_assunzione[]": ["2026-10-01", ""],
    "lavoratore_note[]": ["", ""], "lavoratore_conferma[]": ["si", "no"],
    "motivazione": ["nuova_assunzione"], "addestratore_nome": "Pippo",
    "addestratore_ruolo": "altro", "addestratore_ruolo_altro": "Capoturno",
    "tipo_oggetto": ["macchina"], "ore_totali": "40", "sicurezze": "on", "dpi_obbligatori": "on",
    "esito": "idoneo", "conferma_addestratore": "on",
}
