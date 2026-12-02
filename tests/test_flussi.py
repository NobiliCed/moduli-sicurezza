"""Percorsi delle schede: addestramento (in corso → terminato) e segnalazione (segnalata → in analisi → chiusa)."""
from conftest import ADDESTRAMENTO, INFORTUNIO, RSPP, TERMINE, firma_png, id_inviato
from test_moduli import riga_db


def _firme(app, modulo_id):
    conn = app._connetti()
    cursore = conn.cursor(dictionary=True)
    cursore.execute("SELECT ruolo, indice, nome, raccolta_da FROM firme WHERE modulo_id = %s ORDER BY ruolo, indice",
                    (modulo_id,))
    righe = cursore.fetchall()
    conn.close()
    return righe


# --------------------------- addestramento ---------------------------

def test_avvio_e_termine_con_firme(app, browser):
    anna = browser("anna.capo", "Capireparto", nome="Anna Capo")
    r = anna.post("/addestramento", ADDESTRAMENTO)
    a = id_inviato(r)
    assert "/archivio/" in r.location and riga_db(app, a)["stato"] == "in_corso"
    pagina = anna.get(f"/archivio/{a}").get_data(as_text=True)
    assert "Termina addestramento" in pagina and "In corso" in pagina

    # esito obbligatorio
    r = anna.post(f"/archivio/{a}/termina", dict(TERMINE, esito=""))
    assert r.status_code == 200 and "Indica l&#39;esito" in r.get_data(as_text=True)

    r = anna.post(f"/archivio/{a}/termina", dict(TERMINE, firma_lavoratore_0=firma_png(),
                                                 firma_lavoratore_1=firma_png(vuota=True),   # riquadro lasciato vuoto
                                                 firma_addestratore=firma_png()))
    assert r.status_code == 302
    riga = riga_db(app, a)
    assert riga["stato"] == "terminato" and riga["dati"]["data_fine"] and riga["dati"]["esito"] == "competente"
    assert riga["dati"]["terminato_da"] == "Anna Capo"
    firme = _firme(app, a)
    assert [(f["ruolo"], f["indice"], f["nome"]) for f in firme] == [("addestratore", 0, "Pippo"),
                                                                     ("lavoratore", 0, "Luca Verdi")]
    assert firme[0]["raccolta_da"] == "Anna Capo"
    pagina = anna.get(f"/archivio/{a}").get_data(as_text=True)
    assert "Marco Neri</b><br>da firmare a penna" in pagina and "Firmato il" in pagina
    assert "Termina addestramento" not in pagina


def test_addestramento_terminato_bloccato_e_riapertura(app, browser):
    anna = browser("anna.capo", "Capireparto")
    a = id_inviato(anna.post("/addestramento", ADDESTRAMENTO))
    anna.post(f"/archivio/{a}/termina", dict(TERMINE, firma_addestratore=firma_png()))
    assert anna.get(f"/archivio/{a}/modifica").status_code == 403
    assert anna.get(f"/archivio/{a}/termina").status_code == 403
    assert anna.post(f"/archivio/{a}/riapri").status_code == 403         # solo amministratori
    admin = browser("admin.test")
    assert admin.post(f"/archivio/{a}/riapri").status_code == 302
    riga = riga_db(app, a)
    assert riga["stato"] == "in_corso" and "data_fine" not in riga["dati"] and _firme(app, a) == []


def test_salva_e_termina_subito(browser):
    admin = browser("admin.test")                    # l'amministratore può compilare tutto da solo
    r = admin.post("/addestramento", dict(ADDESTRAMENTO, azione="termina"))
    assert r.status_code == 302 and r.location.endswith("/termina")


def test_firma_non_valida_ignorata(app, browser):
    anna = browser("anna.capo", "Capireparto")
    a = id_inviato(anna.post("/addestramento", ADDESTRAMENTO))
    anna.post(f"/archivio/{a}/termina", dict(TERMINE, firma_addestratore="data:image/png;base64,QUJD",
                                             firma_lavoratore_0="<script>"))
    assert _firme(app, a) == [] and riga_db(app, a)["stato"] == "terminato"


# --------------------------- segnalazioni ---------------------------

def test_segnalazione_analisi_e_chiusura(app, browser):
    anna = browser("anna.capo", "Capireparto", nome="Anna Capo")
    admin = browser("admin.test", nome="Admin Test")
    i = id_inviato(anna.post("/infortuni", dict(INFORTUNIO, firma_segnalante=firma_png())))
    assert [f["ruolo"] for f in _firme(app, i)] == ["segnalante"]

    # l'RSPP analizza senza chiudere: il caporeparto può ancora correggere la sua parte
    admin.post(f"/archivio/{i}/modifica", dict(INFORTUNIO, **RSPP, azione="salva", firma_segnalante=firma_png()))
    assert riga_db(app, i)["stato"] == "in_analisi"
    assert [f["raccolta_da"] for f in _firme(app, i)] == ["Anna Capo"]   # l'admin non firma al posto del segnalante
    anna.post(f"/archivio/{i}/modifica", dict(INFORTUNIO, lesioni="Taglio profondo"))
    dati = riga_db(app, i)["dati"]
    assert dati["lesioni"] == "Taglio profondo" and dati["azioni_correttive"][0]["descrizione"] == "Carter di protezione"
    pagina = anna.get(f"/archivio/{i}").get_data(as_text=True)
    assert "Carter di protezione" not in pagina and "Fretta" not in pagina      # parte RSPP invisibile
    assert "La scheda è cambiata dopo questa firma" in pagina                   # firma su versione precedente

    # chiusura con firma dell'RSPP
    admin.post(f"/archivio/{i}/modifica", dict(INFORTUNIO, lesioni="Taglio profondo", **RSPP,
                                               azione="chiudi", firma_rspp=firma_png()))
    riga = riga_db(app, i)
    assert riga["stato"] == "chiusa" and riga["dati"]["chiusa_da"] == "Admin Test"
    assert sorted(f["ruolo"] for f in _firme(app, i)) == ["rspp", "segnalante"]
    assert anna.get(f"/archivio/{i}/modifica").status_code == 403
    assert "Firmato il" in admin.get(f"/archivio/{i}").get_data(as_text=True)
    assert "RSPP · Ing. Verdi" not in anna.get(f"/archivio/{i}").get_data(as_text=True)  # firma RSPP nascosta

    # riapertura: torna in analisi, la firma dell'RSPP decade
    admin.post(f"/archivio/{i}/riapri")
    assert riga_db(app, i)["stato"] == "in_analisi"
    assert [f["ruolo"] for f in _firme(app, i)] == ["segnalante"]


def test_archivio_amministratore_con_evento(browser):
    anna = browser("anna.capo", "Capireparto")
    admin = browser("admin.test")
    i = id_inviato(anna.post("/infortuni", INFORTUNIO))
    admin.post(f"/archivio/{i}/modifica", dict(INFORTUNIO, **RSPP, azione="salva"))
    elenco = admin.get("/archivio").get_data(as_text=True)
    assert "<th>Evento</th>" in elenco and "Infortunio" in elenco and "In analisi" in elenco
    assert "<th>Evento</th>" not in anna.get("/archivio").get_data(as_text=True)


def test_eliminazione_cancella_anche_le_firme(app, browser):
    anna = browser("anna.capo", "Capireparto")
    i = id_inviato(anna.post("/infortuni", dict(INFORTUNIO, firma_segnalante=firma_png())))
    browser("admin.test").post(f"/archivio/{i}/elimina")
    assert _firme(app, i) == []
