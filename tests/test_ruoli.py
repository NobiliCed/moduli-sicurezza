"""Visibilità delle schede per ruolo."""
import re

from conftest import ADDESTRAMENTO, INFORTUNIO, id_inviato


def _tre_schede(browser):
    anna = browser("anna.capo", "Domain Users,Capireparto")
    bruno = browser("bruno.capo", "capireparto")
    a1 = id_inviato(anna.post("/infortuni", dict(INFORTUNIO, nominativo_coinvolto="Scheda Anna")))
    a2 = id_inviato(anna.post("/addestramento", dict(ADDESTRAMENTO, mansione="Addestramento Anna")))
    b1 = id_inviato(bruno.post("/infortuni", dict(INFORTUNIO, nominativo_coinvolto="Scheda Bruno")))
    return anna, bruno, a1, a2, b1


def test_caporeparto_vede_solo_le_proprie(browser):
    anna, _, a1, a2, b1 = _tre_schede(browser)
    html = anna.get("/archivio").get_data(as_text=True)
    assert "Scheda Anna" in html and "Addestramento Anna" in html and "Scheda Bruno" not in html
    assert re.search(r'Schede totali</span><span class="val num">2<', html)
    assert "Compilata da" not in html
    assert anna.get(f"/archivio/{a1}").status_code == 200


def test_scheda_altrui_risponde_404(browser):
    anna, _, _, _, b1 = _tre_schede(browser)
    for url in (f"/archivio/{b1}", f"/archivio/{b1}/pdf", f"/archivio/{b1}/modifica"):
        assert anna.get(url).status_code == 404
    assert anna.post(f"/archivio/{b1}/modifica", INFORTUNIO).status_code == 404


def test_caporeparto_modifica_ma_non_elimina(browser):
    anna, _, a1, _, _ = _tre_schede(browser)
    r = anna.post(f"/archivio/{a1}/modifica", dict(INFORTUNIO, nominativo_coinvolto="Anna corretto"))
    assert r.status_code == 302
    pagina = anna.get(f"/archivio/{a1}").get_data(as_text=True)
    assert "Anna corretto" in pagina and "Ultima modifica" in pagina and "Elimina" not in pagina
    assert anna.post(f"/archivio/{a1}/elimina").status_code == 403


def test_csv_del_caporeparto_contiene_solo_le_sue(browser):
    anna, *_ = _tre_schede(browser)
    csv = anna.get("/archivio/export.csv").get_data(as_text=True)
    assert "Scheda Anna" in csv and "Scheda Bruno" not in csv


def test_amministratore_vede_e_gestisce_tutto(browser):
    _, _, a1, _, b1 = _tre_schede(browser)
    admin = browser("admin.test")             # non serve essere nel gruppo
    html = admin.get("/archivio").get_data(as_text=True)
    assert all(t in html for t in ("Scheda Anna", "Addestramento Anna", "Scheda Bruno", "Compilata da"))
    assert "Elimina" in admin.get(f"/archivio/{b1}").get_data(as_text=True)
    assert admin.post(f"/archivio/{b1}/elimina").status_code == 302
    assert admin.get(f"/archivio/{b1}").status_code == 404


def test_schede_senza_autore_solo_amministratori(app, browser):
    conn = app._connetti()
    cursore = conn.cursor()
    cursore.execute("INSERT INTO moduli (tipo, data_invio, data_evento, reparto, riepilogo, dati) "
                    "VALUES ('infortuni', '2026-07-01T10:00:00', '2026-07-01', 'Vecchio', 'Storica', '{}')")
    conn.commit()
    vecchia = cursore.lastrowid
    conn.close()
    assert browser("anna.capo", "Capireparto").get(f"/archivio/{vecchia}").status_code == 404
    assert browser("admin.test").get(f"/archivio/{vecchia}").status_code == 200
