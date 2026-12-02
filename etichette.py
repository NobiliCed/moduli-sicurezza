"""Etichette leggibili dei codici salvati nei moduli e conversione delle schede delle versioni precedenti."""

# ----------------------------------------------------------------------
# DoAS 02-08 · Scheda di addestramento
# ----------------------------------------------------------------------
MOTIVAZIONI = {
    "nuova_assunzione": "Nuova assunzione",
    "cambio_mansione": "Cambio mansione",
    "nuova_attrezzatura": "Nuova attrezzatura o modifica di processo",
}

RUOLI_ADDESTRATORE = {
    "caporeparto": "Caporeparto/Preposto",
    "lavoratore_esperto": "Lavoratore esperto",
    "consulente": "Consulente",
    "altro": "Altro",
}

# "Si è provveduto a fornire l'addestramento per l'utilizzo di": righe tipo + descrizione
TIPI_OGGETTO = {
    "attrezzatura": "Attrezzatura",
    "macchina": "Macchina",
    "impianto": "Impianto",
    "dispositivo": "Dispositivo",
    "dpi": "DPI",
    "sostanza": "Sostanza",
}
# suggerimenti per la descrizione dei DPI (dal modulo cartaceo)
DPI_SUGGERITI = ["Guanti", "Otoprotettori", "Occhiali", "Mascherine"]

# cosa ha ricevuto il lavoratore (confermato con la firma)
CONTENUTI = {
    "addestramento": "Addestramento",
    "formazione": "Formazione",
    "informazione": "Informazione",
    "dpi": "Consegna DPI",
}

# (chiave, etichetta breve, etichetta estesa, gruppo)
FASI = [
    ("marcia_arresto", "Marcia/arresto", "Marcia ed arresto di macchinari o attrezzature", "Lavorazioni e operazioni"),
    ("caricamento_scaricamento", "Caricamento/scaricamento", "Caricamento/scaricamento", "Lavorazioni e operazioni"),
    ("manutenzione_pulizia", "Manutenzione/pulizia", "Manutenzione e pulizia (se previste dalla mansione)", "Lavorazioni e operazioni"),
    ("sicurezze", "Sicurezze", "Sicurezze: pulsanti di emergenza, microinterruttori, allarmi, interblocchi, segnalazioni, ecc.", "Uso corretto ed in sicurezza"),
    ("segnaletica", "Segnaletica", "Segnaletica e significato della stessa", "Uso corretto ed in sicurezza"),
    ("istruzioni_sicurezza", "Istruzioni di sicurezza", "Istruzioni specifiche di sicurezza", "Uso corretto ed in sicurezza"),
    ("messa_sicurezza", "Messa in sicurezza", "Messa in sicurezza dell'attrezzatura/macchina in condizioni normali e di emergenza", "Uso corretto ed in sicurezza"),
    ("dpi_obbligatori", "DPI obbligatori", "DPI obbligatori per la mansione", "DPI"),
    ("rischi_dpi", "Rischi legati ai DPI", "Rischi per i quali sono necessari i DPI", "DPI"),
    ("utilizzo_dpi", "Utilizzo DPI", "Utilizzo dei DPI", "DPI"),
    ("conservazione_dpi", "Conservazione DPI", "Modalità di conservazione e richiesta di sostituzione/integrazione dei DPI", "DPI"),
]
FASI_CHIAVI = [f[0] for f in FASI]
FASI_BREVI = {f[0]: f[1] for f in FASI}

VERIFICHE = {
    "osservazione": "Osservazione diretta sul campo",
    "prova_pratica": "Prova pratica",
    "colloquio": "Colloquio/domande",
}

ESITI = {
    "competente": "Competente a svolgere in autonomia la propria mansione",
    "non_competente": "Non ancora competente – addestramento da proseguire",
    "competente_prescrizioni": "Competente con le seguenti prescrizioni/limitazioni",
}
# codici della versione 1
_ESITI_V1 = {"idoneo": "competente", "non_idoneo": "non_competente", "idoneo_prescrizioni": "competente_prescrizioni"}

STATI_ADDESTRAMENTO = {"in_corso": "In corso", "terminato": "Terminato"}

# ----------------------------------------------------------------------
# DoAS 08-02 · Rilevazione infortuni, incidenti, quasi incidenti, malori
# ----------------------------------------------------------------------
TIPI_EVENTO = {
    "infortunio": "Infortunio",
    "quasi_infortunio": "Quasi infortunio (near miss)",
    "malore": "Malore",
    "incidente_ambientale": "Incidente ambientale",
    "incidente": "Incidente",          # solo schede della versione 1
}
TIPI_EVENTO_SCELTA = ["infortunio", "quasi_infortunio", "malore", "incidente_ambientale"]

MATRICI = {"aria": "Aria", "suolo": "Suolo", "acqua": "Acqua", "rifiuti": "Rifiuti"}

CAUSE = {
    "errore_procedurale": "Errore procedurale",
    "mancato_rispetto": "Mancato rispetto procedure",
    "guasto_macchina": "Guasto / Deficienza macchina",
    "dpi": "DPI (deficienza dispositivi di protezione individuale)",
    "condizioni_ambientali": "Condizioni ambientali (luce, scivolosità) / Layout / Ergonomia inadeguata",
    "altro": "Altro",
}

STATI_INFORTUNI = {"segnalata": "Segnalata", "in_analisi": "In analisi", "chiusa": "Chiusa"}

TIPI_MODULO = {
    "addestramento": ("DoAS 02-08", "Scheda di addestramento"),
    "infortuni": ("DoAS 08-02", "Rilevazione infortuni, incidenti, quasi incidenti, malori"),
}

# ruoli delle firme a schermo
RUOLI_FIRMA = {
    "lavoratore": "Lavoratore",
    "addestratore": "Addestratore",
    "segnalante": "Segnalante",
    "rspp": "RSPP",
}


def si_no(valore):
    if valore in (True, "si"):
        return "Sì"
    if valore in (False, "no"):
        return "No"
    return ""


def traduci(valore, dizionario):
    if isinstance(valore, (list, tuple)):
        return ", ".join(dizionario.get(v, v) for v in valore if v)
    return dizionario.get(valore, valore or "")


def stato_etichetta(tipo, stato):
    return (STATI_ADDESTRAMENTO if tipo == "addestramento" else STATI_INFORTUNI).get(stato, stato or "")


# ----------------------------------------------------------------------
# Schede delle versioni precedenti → struttura attuale (solo in lettura)
# ----------------------------------------------------------------------
def normalizza(tipo, dati):
    d = dict(dati or {})
    if tipo == "addestramento":
        if "oggetti" not in d:
            tipi = d.get("tipo_oggetto") or []
            descr = d.get("descrizione_oggetto", "")
            d["oggetti"] = [{"tipo": t, "descrizione": descr if i == 0 else ""} for i, t in enumerate(tipi)]
            if not tipi and descr:
                d["oggetti"] = [{"tipo": "", "descrizione": descr}]
        d["esito"] = _ESITI_V1.get(d.get("esito"), d.get("esito", ""))
        d.setdefault("contenuti", [])
        d.setdefault("verifica", [])
        d.setdefault("lavoratori", [])
        d.setdefault("fasi_illustrate", {})
    else:
        if "tipo_evento" not in d:
            d["tipo_evento"] = next((k for k in ("infortunio", "quasi_infortunio", "incidente", "malore", "incidente_ambientale")
                                     if d.get(k) == "si"), "")
        if "reparto" not in d and "mansione" not in d and d.get("mansione_reparto"):
            d["reparto"] = d["mansione_reparto"]
        if "data_accaduto" not in d:
            parti = (d.get("data_ora_accaduto") or "").split(" ")
            if parti and len(parti[0]) == 10 and parti[0][4] == "-":
                d["data_accaduto"] = parti[0]
                if len(parti) > 1 and ":" in parti[1]:
                    d["ora_accaduto"] = parti[1]
        d.setdefault("cause", [])
        d.setdefault("matrice_ambientale", [])
        d.setdefault("personale_coinvolto", [])
        d.setdefault("azioni_correttive", [])
        d.setdefault("rls", [])
    return d
