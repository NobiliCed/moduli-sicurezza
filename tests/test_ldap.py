"""Modalità AUTH_MODE=ldap: login dell'app su Active Directory (simulato) e account di emergenza."""
import re
from datetime import datetime

import pytest
from ldap3 import MOCK_SYNC, OFFLINE_AD_2012_R2, Connection, Server
from werkzeug.security import generate_password_hash

import auth
import config

BASE = "DC=esempio,DC=local"
GRUPPO = f"CN=Capireparto,OU=Gruppi,{BASE}"


def _directory():
    conn = Connection(Server("dc.finto", get_info=OFFLINE_AD_2012_R2),
                      user=f"CN=admin,{BASE}", password="x", client_strategy=MOCK_SYNC)
    utenti = [("Mario Rossi", "mario.rossi", "Segreta1", [GRUPPO]),
              ("Gina Neri", "gina.neri", "Segreta2", []),
              ("Admin Test", "admin.test", "Segreta3", [])]
    for nome, sam, pwd, gruppi in utenti:
        conn.strategy.add_entry(f"CN={nome},OU=Utenti,{BASE}", {
            "objectClass": ["top", "person", "user"], "sAMAccountName": sam,
            "userPrincipalName": f"{sam}@esempio.local", "userPassword": pwd,
            "displayName": nome, "memberOf": gruppi})
    conn.strategy.add_entry(GRUPPO, {"objectClass": ["top", "group"], "cn": "Capireparto",
                                     "sAMAccountName": "Capireparto"})
    return conn


class ConnessioneFinta:
    """Sostituisce ldap3.Connection: bind via UPN e ricerche sul directory simulato."""

    def __init__(self, server, user, password, **kw):
        self.c, self.user, self.password, self.result = _directory(), user, password, None

    def open(self):
        pass

    def start_tls(self):
        pass

    def bind(self):
        self.c.bind()
        self.c.search(BASE, f"(userPrincipalName={self.user})", attributes=["userPassword"])
        ok = bool(self.c.entries) and self.password and \
            self.c.entries[0].userPassword.value in (self.password, self.password.encode())
        self.result = {"description": "success" if ok else "invalidCredentials"}
        return bool(ok)

    def search(self, base, filtro, scope=None, attributes=None, size_limit=0):
        # il simulatore non conosce la regola "in chain" di AD: equivale a memberOf diretto
        return self.c.search(base, filtro.replace(":1.2.840.113556.1.4.1941:=", "="),
                             attributes=attributes or [])

    @property
    def entries(self):
        return self.c.entries

    def unbind(self):
        self.c.unbind()


@pytest.fixture
def modalita_ldap(app, monkeypatch):
    monkeypatch.setattr(app, "MODALITA_PROXY", False)
    for nome, valore in {"LDAP_ATTIVO": True, "LDAP_SERVER": "ldap://dc.finto", "LDAP_DOMINIO": "esempio.local",
                         "LDAP_BASE_DN": BASE, "ADMIN_LOCALI_ATTIVI": True}.items():
        monkeypatch.setattr(config, nome, valore)
    monkeypatch.setattr(auth, "Connection", ConnessioneFinta)
    return app


def _accedi(app, utente, password, prossima=""):
    c = app.app.test_client()
    token = re.search(r'name="csrf_token" value="([^"]+)"', c.get("/login").get_data(as_text=True)).group(1)
    return c, c.post("/login", data={"username": utente, "password": password,
                                     "csrf_token": token, "next": prossima})


def test_caporeparto_da_ad(modalita_ldap):
    u, errore = auth.autentica(None, "ESEMPIO\\mario.rossi", "Segreta1")
    assert u and u["ruolo"] == "caporeparto" and u["nome"] == "Mario Rossi", errore


def test_utente_fuori_gruppo_rifiutato(modalita_ldap):
    u, errore = auth.autentica(None, "gina.neri@esempio.local", "Segreta2")
    assert u is None and "capireparto" in errore


def test_amministratore_da_elenco(modalita_ldap):
    u, _ = auth.autentica(None, "admin.test", "Segreta3")
    assert u and u["admin"]


def test_password_vuota_e_sbagliata(modalita_ldap, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_LOCALI_ATTIVI", False)
    assert auth.autentica(None, "mario.rossi", "")[0] is None
    u, errore = auth.autentica(None, "mario.rossi", "sbagliata")
    assert u is None and "non corretti" in errore


def test_login_web_e_redirect_esterno_bloccato(modalita_ldap):
    c, r = _accedi(modalita_ldap, "mario.rossi", "Segreta1", "https://sito-esterno.example/")
    assert r.status_code == 302 and r.location == "/"
    assert "Le mie schede" in c.get("/").get_data(as_text=True)


def test_account_di_emergenza_se_dc_non_risponde(modalita_ldap, monkeypatch):
    monkeypatch.setattr(auth, "Connection", Connection)          # connessione vera...
    monkeypatch.setattr(config, "LDAP_SERVER", "ldap://127.0.0.1:1")  # ...verso un DC inesistente
    monkeypatch.setattr(config, "LDAP_TIMEOUT", 1)
    conn = modalita_ldap._connetti()
    cursore = conn.cursor()
    cursore.execute("INSERT INTO amministratori (username, password_hash, creato_il) VALUES (%s, %s, %s)",
                    ("emergenza", generate_password_hash("Emergenza-2026!"), datetime.now().isoformat()))
    conn.commit()
    conn.close()
    c, r = _accedi(modalita_ldap, "emergenza", "Emergenza-2026!", "/archivio")
    assert r.status_code == 302 and r.location.endswith("/archivio")
    assert "accesso di emergenza" in c.get("/archivio").get_data(as_text=True)
    _, r = _accedi(modalita_ldap, "emergenza", "sbagliata")
    assert "non risponde" in r.get_data(as_text=True)
