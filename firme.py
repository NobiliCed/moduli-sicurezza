"""
Firme a schermo (firma elettronica semplice).

La firma è disegnata con il dito o il mouse su un riquadro della pagina e salvata
come immagine PNG, con nome del firmatario, data e ora, utente che l'ha raccolta e
l'impronta SHA-256 del contenuto firmato. Non vengono registrati dati biometrici
(pressione, velocità): non è una firma grafometrica.
"""

import base64
import binascii
import hashlib
import io
import json

from PIL import Image, UnidentifiedImageError

PREFISSO = "data:image/png;base64,"
MAX_BYTE = 400_000          # una firma normale pesa 5-40 kB
MAX_LATO = 3000

# campi della segnalazione (parte compilata dal caporeparto): la firma del
# segnalante copre solo questi, così il lavoro dell'RSPP non la invalida
CAMPI_SEGNALAZIONE = (
    "nominativo_coinvolto", "mansione", "reparto", "data_accaduto", "ora_accaduto",
    "tipo_lavorazione", "lavoro_abituale", "descrizione_accaduto", "lesioni",
    "abbandonato_posto", "pronto_soccorso", "medicato_azienda", "dpi_indossati",
    "dpi_quali", "personale_coinvolto", "note",
)


def crea_tabella(cursore):
    cursore.execute(
        """
        CREATE TABLE IF NOT EXISTS firme (
            id INT AUTO_INCREMENT PRIMARY KEY,
            modulo_id INT NOT NULL,
            ruolo VARCHAR(30) NOT NULL,
            indice INT NOT NULL DEFAULT 0,
            nome VARCHAR(255) NOT NULL,
            immagine MEDIUMTEXT NOT NULL,
            firmato_il VARCHAR(30) NOT NULL,
            raccolta_da VARCHAR(255) NOT NULL,
            impronta CHAR(64) NOT NULL,
            INDEX idx_firme_modulo (modulo_id),
            CONSTRAINT fk_firme_modulo FOREIGN KEY (modulo_id) REFERENCES moduli (id) ON DELETE CASCADE
        ) DEFAULT CHARSET=utf8mb4
        """
    )


def immagine_valida(valore):
    """Restituisce il PNG in base64 se il campo contiene una firma vera, altrimenti None."""
    if not valore or not valore.startswith(PREFISSO):
        return None
    b64 = valore[len(PREFISSO):]
    if len(b64) > MAX_BYTE * 4 // 3:
        return None
    try:
        dati = base64.b64decode(b64, validate=True)
        img = Image.open(io.BytesIO(dati))
        img.load()
    except (binascii.Error, UnidentifiedImageError, OSError, ValueError):
        return None
    if img.format != "PNG" or img.width > MAX_LATO or img.height > MAX_LATO:
        return None
    # riquadro lasciato vuoto: nessun pixel disegnato
    alfa = img.convert("RGBA").getchannel("A")
    if alfa.getbbox() is None:
        return None
    return b64


def impronta(tipo, ruolo, dati):
    """SHA-256 del contenuto coperto dalla firma."""
    if tipo == "infortuni" and ruolo == "segnalante":
        dati = {k: dati.get(k) for k in CAMPI_SEGNALAZIONE}
    testo = json.dumps(dati, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def salva(cursore, modulo_id, tipo, ruolo, nome, immagine_b64, raccolta_da, quando, dati, indice=0):
    cursore.execute("DELETE FROM firme WHERE modulo_id = %s AND ruolo = %s AND indice = %s",
                    (modulo_id, ruolo, indice))
    cursore.execute(
        "INSERT INTO firme (modulo_id, ruolo, indice, nome, immagine, firmato_il, raccolta_da, impronta) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (modulo_id, ruolo, indice, nome or "", immagine_b64, quando, raccolta_da, impronta(tipo, ruolo, dati)),
    )


def elimina(cursore, modulo_id, ruoli=None):
    if ruoli:
        segnaposto = ", ".join(["%s"] * len(ruoli))
        cursore.execute(f"DELETE FROM firme WHERE modulo_id = %s AND ruolo IN ({segnaposto})",
                        [modulo_id, *ruoli])
    else:
        cursore.execute("DELETE FROM firme WHERE modulo_id = %s", (modulo_id,))


def carica(cursore, modulo_id, tipo, dati):
    """Firme della scheda, con l'indicazione se il contenuto è cambiato dopo la firma."""
    cursore.execute("SELECT * FROM firme WHERE modulo_id = %s ORDER BY ruolo, indice", (modulo_id,))
    firme = cursore.fetchall()
    for f in firme:
        f["valida"] = f["impronta"] == impronta(tipo, f["ruolo"], dati)
    return firme


def immagine_bytes(firma):
    return base64.b64decode(firma["immagine"])
