"""Autenticazione tramite reverse proxy (Authelia) e protezioni di base."""


def test_salute_senza_login(app):
    r = app.app.test_client().get("/salute")
    assert r.status_code == 200 and r.data == b"ok"


def test_intestazioni_da_indirizzo_non_fidato_rifiutate(browser):
    falso = browser("admin.test", ip="172.30.2.99")
    assert falso.get("/").status_code == 401
    assert falso.get("/archivio").status_code == 401


def test_senza_remote_user_rifiutato(app):
    r = app.app.test_client().get("/", environ_base={"REMOTE_ADDR": "10.9.0.4"})
    assert r.status_code == 401


def test_utente_senza_ruolo_non_entra(browser):
    b = browser("gina.neri", "Domain Users")
    for url in ("/", "/infortuni", "/addestramento", "/archivio"):
        assert b.get(url).status_code == 403
    pagina = b.get("/").get_data(as_text=True)
    assert "riservato ai capireparto" in pagina
    assert "Scheda addestramento" not in pagina and "Esci" in pagina      # niente menu, ma si può uscire


def test_pagina_login_non_usata_in_modalita_proxy(browser):
    assert browser("anna.capo", "Capireparto").get("/login").status_code == 302


def test_csrf_obbligatorio(browser):
    b = browser("anna.capo", "Capireparto")
    assert b.post("/infortuni", {"data": "2026-11-30"}, token=False).status_code == 400


def test_token_csrf_non_vale_per_un_altro_utente(app, browser):
    anna = browser("anna.capo", "Capireparto")
    token = anna.token()
    anna.intestazioni["Remote-User"] = "bruno.capo"   # stesso browser, altro utente
    r = anna.client.post("/infortuni", data={"csrf_token": token}, headers=anna.intestazioni,
                         environ_base=anna.ambiente)
    assert r.status_code == 400


def test_logout_porta_al_portale(browser):
    r = browser("anna.capo", "Capireparto").post("/logout")
    assert r.status_code == 302 and r.location == "https://auth.esempio.test/logout"


def test_amministratore_scritto_con_dominio_e_maiuscole(browser):
    html = browser("secondo.admin").get("/").get_data(as_text=True)
    assert "amministratore" in html and "Apri archivio" in html
