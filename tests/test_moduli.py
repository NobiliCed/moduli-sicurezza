"""Compilazione, modifica, PDF, CSV e compatibilità con le schede della versione 1."""
import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from conftest import ADDESTRAMENTO, INFORTUNIO, RSPP, id_inviato


def riga_db(app, modulo_id):
    conn = app._connetti()
    cursore = conn.cursor(dictionary=True)
    cursore.execute("SELECT * FROM moduli WHERE id = %s", (modulo_id,))
    riga = cursore.fetchone()
    conn.close()
    riga["dati"] = json.loads(riga["dati"])
    return riga


def inserisci_v1(app, tipo, dati, compilato_da=None):
    conn = app._connetti()
    cursore = conn.cursor()
    cursore.execute(
        "INSERT INTO moduli (tipo, data_invio, data_evento, reparto, riepilogo, dati, compilato_da, stato) "
        "VALUES (%s, '2026-07-23T09:24:21', '2026-06-30', 'Laghetto', 'Vecchia', %s, %s, %s)",
        (tipo, json.dumps(dati), compilato_da, "terminato" if tipo == "addestramento" else "chiusa"))
    conn.commit()
    nuovo = cursore.lastrowid
    conn.close()
    return nuovo


def test_segnalazione_salvata_con_autore_e_ora_italiana(app, browser):
    anna = browser("anna.capo", "Capireparto", nome="Anna Capo")
    nuovo = id_inviato(anna.post("/infortuni", INFORTUNIO))
    riga = riga_db(app, nuovo)
    assert riga["compilato_da"] == "anna.capo" and riga["compilato_da_nome"] == "Anna Capo"
    assert riga["stato"] == "segnalata"
    assert riga["riepilogo"] == "Niccolò D’Alessandro · Montaggio" and riga["data_evento"] == "2026-11-29"
    salvata = datetime.fromisoformat(riga["data_invio"])
    assert abs(datetime.now(ZoneInfo("Europe/Rome")).replace(tzinfo=None) - salvata) < timedelta(minutes=2)
    assert len(riga["dati"]["personale_coinvolto"]) == 1


def test_caporeparto_non_compila_la_parte_rspp(app, browser):
    anna = browser("anna.capo", "Capireparto")
    form = anna.get("/infortuni").get_data(as_text=True)
    assert "Analisi causa prevalente" not in form and 'name="tipo_evento"' not in form
    nuovo = id_inviato(anna.post("/infortuni", dict(INFORTUNIO, **RSPP)))   # campi RSPP forzati
    dati = riga_db(app, nuovo)["dati"]
    assert "tipo_evento" not in dati and "cause" not in dati and "azioni_correttive" not in dati


def test_amministratore_vede_e_compila_la_parte_rspp(app, browser):
    admin = browser("admin.test")
    assert "Analisi causa prevalente" in admin.get("/infortuni").get_data(as_text=True)
    nuovo = id_inviato(admin.post("/infortuni", dict(INFORTUNIO, **RSPP, azione="salva")))
    riga = riga_db(app, nuovo)
    assert riga["stato"] == "in_analisi" and riga["dati"]["cause"] == ["errore_procedurale", "altro"]
    pagina = admin.get(f"/archivio/{nuovo}").get_data(as_text=True)
    assert "Fretta di fine turno" in pagina and "Carter di protezione" in pagina


def test_matrice_solo_per_incidente_ambientale(app, browser):
    admin = browser("admin.test")
    nuovo = id_inviato(admin.post("/infortuni", dict(INFORTUNIO, **RSPP, matrice_ambientale=["aria"])))
    assert riga_db(app, nuovo)["dati"]["matrice_ambientale"] == []
    nuovo = id_inviato(admin.post("/infortuni", dict(INFORTUNIO, **dict(RSPP, tipo_evento="incidente_ambientale"),
                                                     matrice_ambientale=["aria"])))
    assert riga_db(app, nuovo)["dati"]["matrice_ambientale"] == ["aria"]


def test_form_di_modifica_ripopolato(browser):
    anna = browser("anna.capo", "Capireparto")
    i = id_inviato(anna.post("/infortuni", INFORTUNIO))
    a = id_inviato(anna.post("/addestramento", ADDESTRAMENTO))
    form = anna.get(f"/archivio/{i}/modifica").get_data(as_text=True)
    assert 'value="10:15"' in form and 'value="Anna Bianchi"' in form
    assert re.search(r'name="medicato_azienda" value="si" checked', form)
    form = anna.get(f"/archivio/{a}/modifica").get_data(as_text=True)
    assert 'value="Capoturno"' in form and 'value="Tornio CNC"' in form
    assert re.search(r'<option value="dpi" selected>', form)
    assert re.search(r'name="contenuti" value="dpi" checked', form)
    assert form.count('name="lavoratore_nome[]"') == 3          # due righe + modello per aggiungerne


def test_pdf(browser, app):
    from conftest import TERMINE, firma_png
    anna = browser("anna.capo", "Capireparto")
    admin = browser("admin.test")
    i = id_inviato(anna.post("/infortuni", dict(INFORTUNIO, firma_segnalante=firma_png())))
    a = id_inviato(anna.post("/addestramento", ADDESTRAMENTO))
    anna.post(f"/archivio/{a}/termina", dict(TERMINE, firma_lavoratore_0=firma_png(), firma_addestratore=firma_png()))
    for b, url in ((anna, f"/archivio/{i}/pdf"), (admin, f"/archivio/{i}/pdf"), (anna, f"/archivio/{a}/pdf")):
        r = b.get(url)
        assert r.status_code == 200 and r.data[:4] == b"%PDF"
    # il PDF del caporeparto è privo della parte RSPP (più corto di quello completo)
    assert len(anna.get(f"/archivio/{i}/pdf").data) < len(admin.get(f"/archivio/{i}/pdf").data)


def test_csv_per_excel_senza_parte_rspp_per_il_caporeparto(browser):
    anna = browser("anna.capo", "Capireparto")
    admin = browser("admin.test")
    i = id_inviato(anna.post("/infortuni", INFORTUNIO))
    admin.post(f"/archivio/{i}/modifica", dict(INFORTUNIO, **RSPP, azione="salva"))
    r = admin.get("/archivio/export.csv")
    assert r.data.startswith("﻿".encode()) and b";" in r.data and "Carter di protezione" in r.get_data(as_text=True)
    testo = anna.get("/archivio/export.csv").get_data(as_text=True)
    assert "Niccolò" in testo and "Carter di protezione" not in testo and "tipo_evento" not in testo


def test_schede_della_versione_1(app, browser):
    vecchio_add = inserisci_v1(app, "addestramento", {
        "data_compilazione": "2026-07-17", "reparto": "sdsds", "mansione": "Tornitore",
        "lavoratori": [{"nome": "Gianni", "data_assunzione": "2026-07-02", "note": "", "conferma": True}],
        "tipo_oggetto": ["impianto", "dpi"], "descrizione_oggetto": "muletto", "esito": "idoneo",
        "fasi_illustrate": {"sicurezze": True}})
    vecchio_inf = inserisci_v1(app, "infortuni", {
        "infortunio": "si", "quasi_infortunio": "no", "mansione_reparto": "Laghetto",
        "data_ora_accaduto": "2026-06-29 08:30", "nominativo_coinvolto": "Gigi Rossi"})
    admin = browser("admin.test")
    pagina = admin.get(f"/archivio/{vecchio_add}").get_data(as_text=True)
    assert "Competente a svolgere in autonomia" in pagina and "muletto" in pagina and "Conferma (v1)" in pagina
    pagina = admin.get(f"/archivio/{vecchio_inf}").get_data(as_text=True)
    assert "Infortunio" in pagina and "29/06/2026 ore 08:30" in pagina
    for url in (f"/archivio/{vecchio_add}/pdf", f"/archivio/{vecchio_inf}/pdf"):
        assert admin.get(url).data[:4] == b"%PDF"
    # le schede v1 risultano concluse: per modificarle vanno riaperte
    assert admin.get(f"/archivio/{vecchio_inf}/modifica").status_code == 403
    admin.post(f"/archivio/{vecchio_inf}/riapri")
    form = admin.get(f"/archivio/{vecchio_inf}/modifica").get_data(as_text=True)
    assert 'value="2026-06-29"' in form and 'value="08:30"' in form
    assert re.search(r'name="tipo_evento" value="infortunio" checked', form)


def test_filtri_archivio(browser):
    anna = browser("anna.capo", "Capireparto")
    anna.post("/addestramento", ADDESTRAMENTO)
    assert "Pulitore" in anna.get("/archivio?tipo=addestramento").get_data(as_text=True)
    assert "Pulitore" in anna.get("/archivio?tipo=aperte").get_data(as_text=True)
    assert "Nessuna scheda trovata" in anna.get("/archivio?q=zzzz").get_data(as_text=True)
