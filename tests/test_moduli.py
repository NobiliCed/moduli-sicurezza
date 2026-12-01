"""Compilazione, modifica, PDF, CSV."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from conftest import ADDESTRAMENTO, INFORTUNIO, id_inviato


def _riga(app, modulo_id):
    conn = app._connetti()
    cursore = conn.cursor(dictionary=True)
    cursore.execute("SELECT * FROM moduli WHERE id = %s", (modulo_id,))
    riga = cursore.fetchone()
    conn.close()
    return riga


def test_infortunio_salvato_con_autore_e_ora_italiana(app, browser):
    anna = browser("anna.capo", "Capireparto", nome="Anna Capo")
    nuovo = id_inviato(anna.post("/infortuni", INFORTUNIO))
    riga = _riga(app, nuovo)
    assert riga["compilato_da"] == "anna.capo" and riga["compilato_da_nome"] == "Anna Capo"
    assert riga["riepilogo"].startswith("Infortunio - Niccolò")
    salvata = datetime.fromisoformat(riga["data_invio"])
    adesso = datetime.now(ZoneInfo("Europe/Rome")).replace(tzinfo=None)
    assert abs(adesso - salvata) < timedelta(minutes=2)


def test_righe_vuote_ignorate(app, browser):
    import json
    nuovo = id_inviato(browser("anna.capo", "Capireparto").post("/infortuni", INFORTUNIO))
    dati = json.loads(_riga(app, nuovo)["dati"])
    assert len(dati["personale_coinvolto"]) == 1 and dati["matrice_ambientale"] == ["aria", "acqua"]


def test_dettaglio_e_form_di_modifica_ripopolato(browser):
    anna = browser("anna.capo", "Capireparto")
    i = id_inviato(anna.post("/infortuni", INFORTUNIO))
    a = id_inviato(anna.post("/addestramento", ADDESTRAMENTO))
    assert "Niccolò D’Alessandro" in anna.get(f"/archivio/{i}").get_data(as_text=True)
    form = anna.get(f"/archivio/{i}/modifica").get_data(as_text=True)
    assert 'value="10:15"' in form and 'value="Carter di protezione"' in form
    assert re.search(r'name="infortunio" value="si" checked', form)
    form = anna.get(f"/archivio/{a}/modifica").get_data(as_text=True)
    assert 'value="Capoturno"' in form and 'name="sicurezze" checked' in form
    assert form.count('name="lavoratore_nome[]"') == 3   # due righe + modello per aggiungerne


def test_pdf_con_caratteri_speciali(browser):
    anna = browser("anna.capo", "Capireparto")
    for dati, url in ((INFORTUNIO, "/infortuni"), (ADDESTRAMENTO, "/addestramento")):
        nuovo = id_inviato(anna.post(url, dati))
        r = anna.get(f"/archivio/{nuovo}/pdf")
        assert r.status_code == 200 and r.data[:4] == b"%PDF"


def test_csv_per_excel(browser):
    admin = browser("admin.test")
    id_inviato(browser("anna.capo", "Capireparto").post("/infortuni", INFORTUNIO))
    r = admin.get("/archivio/export.csv")
    assert r.data.startswith("﻿".encode()) and b";" in r.data


def test_scheda_della_versione_precedente_modificabile(app, browser):
    conn = app._connetti()
    cursore = conn.cursor()
    cursore.execute(
        "INSERT INTO moduli (tipo, data_invio, data_evento, reparto, riepilogo, dati, compilato_da) "
        "VALUES ('infortuni', '2026-07-23T09:24:21', '2026-06-30', 'Laghetto', 'Vecchia', %s, 'anna.capo')",
        ('{"data": "2026-06-30", "data_ora_accaduto": "2026-06-29 08:30", "rls": ["A"]}',))
    conn.commit()
    vecchia = cursore.lastrowid
    conn.close()
    form = browser("anna.capo", "Capireparto").get(f"/archivio/{vecchia}/modifica").get_data(as_text=True)
    assert 'value="2026-06-29"' in form and 'value="08:30"' in form


def test_filtri_archivio(browser):
    anna = browser("anna.capo", "Capireparto")
    anna.post("/addestramento", ADDESTRAMENTO)
    assert "Pulitore" in anna.get("/archivio?tipo=addestramento").get_data(as_text=True)
    assert "Nessuna scheda trovata" in anna.get("/archivio?q=zzzz").get_data(as_text=True)
