"""Etichette leggibili per i codici salvati nei moduli (usate da pagine, PDF e CSV)."""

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

TIPI_OGGETTO = {
    "attrezzatura": "Attrezzatura/e",
    "macchina": "Macchina/e",
    "impianto": "Impianto/i",
    "dispositivo": "Dispositivo/i",
    "dpi": "DPI",
    "sostanza": "Sostanza/e",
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

ESITI = {
    "idoneo": "Idoneo a svolgere in autonomia la propria mansione",
    "non_idoneo": "Non idoneo a svolgere in autonomia la propria mansione",
    "idoneo_prescrizioni": "Idoneo all'utilizzo con prescrizioni",
}

MATRICI = {"aria": "Aria", "suolo": "Suolo", "acqua": "Acqua", "rifiuti": "Rifiuti"}

TIPI_EVENTO = [
    ("infortunio", "Infortunio"),
    ("quasi_infortunio", "Quasi infortunio"),
    ("incidente", "Incidente"),
    ("malore", "Malore"),
    ("incidente_ambientale", "Incidente ambientale"),
]

TIPI_MODULO = {
    "addestramento": ("DoAS 02-08", "Scheda di addestramento"),
    "infortuni": ("DoAS 08-02", "Rilevazione infortuni, incidenti, quasi incidenti, malori"),
}


def si_no(valore):
    if valore in (True, "si"):
        return "Sì"
    if valore in (False, "no"):
        return "No"
    return ""


def traduci(valore, dizionario):
    if isinstance(valore, (list, tuple)):
        return ", ".join(dizionario.get(v, v) for v in valore)
    return dizionario.get(valore, valore or "")


def tipi_evento(dati):
    return [etichetta for chiave, etichetta in TIPI_EVENTO if dati.get(chiave) == "si"]
