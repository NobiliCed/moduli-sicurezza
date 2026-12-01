"""
Configurazione dell'applicativo.

Tutti i valori sensibili (password del database, chiave di sessione,
parametri LDAP) stanno nel file ".env" nella cartella dell'app, NON nel codice.
Copia ".env.example" in ".env" e compila i valori.

Le variabili d'ambiente già impostate (es. da systemd con EnvironmentFile=)
hanno la precedenza sul file .env.
"""

import os
from datetime import timedelta

CARTELLA_APP = os.path.dirname(os.path.abspath(__file__))


def _carica_env(percorso):
    """Legge un file .env (CHIAVE=valore) senza dipendenze esterne."""
    if not os.path.exists(percorso):
        return
    with open(percorso, encoding="utf-8") as f:
        for riga in f:
            riga = riga.strip()
            if not riga or riga.startswith("#") or "=" not in riga:
                continue
            chiave, valore = riga.split("=", 1)
            chiave = chiave.strip()
            valore = valore.strip()
            if len(valore) >= 2 and valore[0] == valore[-1] and valore[0] in "\"'":
                valore = valore[1:-1]
            os.environ.setdefault(chiave, valore)


_carica_env(os.path.join(CARTELLA_APP, ".env"))


def _bool(nome, predefinito=False):
    valore = os.environ.get(nome)
    if valore is None:
        return predefinito
    return valore.strip().lower() in ("1", "true", "si", "sì", "yes", "on")


def _leggi(nome, predefinito=""):
    """Valore da variabile d'ambiente oppure da file indicato in NOME_FILE (docker secrets)."""
    valore = os.environ.get(nome)
    if valore:
        return valore
    percorso = os.environ.get(f"{nome}_FILE")
    if percorso and os.path.exists(percorso):
        with open(percorso, encoding="utf-8") as f:
            return f.read().strip()
    return predefinito


def _obbligatoria(nome):
    valore = _leggi(nome)
    if not valore:
        raise RuntimeError(
            f"Variabile di configurazione mancante: {nome}. "
            f"Controlla il file .env in {CARTELLA_APP}"
        )
    return valore


# --- Fuso orario delle date salvate (il server può essere in UTC) --------
FUSO_ORARIO = os.environ.get("FUSO_ORARIO", "Europe/Rome")

# --- Autenticazione ----------------------------------------------------
#  ldap  = pagina di login dell'app, verifica su Active Directory (server senza Authelia)
#  proxy = login unico Authelia davanti all'app: utente e gruppi arrivano dal reverse proxy
#          nelle intestazioni Remote-User / Remote-Name / Remote-Email / Remote-Groups
AUTH_MODE = os.environ.get("AUTH_MODE", "ldap").strip().lower()
# Da chi accettare le intestazioni Remote-*: nomi host o reti (es. "nobili-proxy" o "172.30.2.0/24")
AUTH_TRUSTED_PROXIES = [v.strip() for v in os.environ.get("AUTH_TRUSTED_PROXIES", "").split(",") if v.strip()]
# Dove mandare l'utente con "Esci" in modalità proxy (logout del portale Authelia)
AUTH_LOGOUT_URL = os.environ.get("AUTH_LOGOUT_URL", "")

# --- Ruoli -------------------------------------------------------------
#  amministratori: vedono, modificano, eliminano ed esportano TUTTE le schede
#  capireparto:    compilano e vedono/modificano solo le schede compilate da loro
#  altri utenti:   nessun accesso
def _elenco(nome, predefinito=""):
    return [v.strip() for v in os.environ.get(nome, predefinito).split(",") if v.strip()]


# Nomi utente di dominio degli amministratori (es. "mario.rossi,anna.bianchi")
ADMIN_UTENTI = {v.split("\\")[-1].split("@")[0].lower() for v in _elenco("ADMIN_UTENTI")}
# Gruppo AD dei capireparto (nome del gruppo o DN completo)
GRUPPO_CAPIREPARTO = os.environ.get("GRUPPO_CAPIREPARTO", "Capireparto")

# --- Flask -------------------------------------------------------------
SECRET_KEY = _obbligatoria("SECRET_KEY")
# Metti 1 solo se il sito è servito in HTTPS: il cookie di sessione viaggerà solo cifrato.
SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)
# Dopo quante ore di inattività bisogna rifare il login
SESSION_ORE = int(os.environ.get("SESSION_ORE", "8"))
SESSION_DURATA = timedelta(hours=SESSION_ORE)

# --- Database MySQL ----------------------------------------------------
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_USER = _obbligatoria("DB_USER")
DB_PASSWORD = _obbligatoria("DB_PASSWORD")
DB_NAME = os.environ.get("DB_NAME", "nob_infortuni")

# --- LDAP / Active Directory (solo AUTH_MODE=ldap) ----------------------
LDAP_ATTIVO = _bool("LDAP_ATTIVO", AUTH_MODE == "ldap")
# es. ldaps://dc01.esempio.local (consigliato) oppure ldap://10.0.0.10
LDAP_SERVER = os.environ.get("LDAP_SERVER", "")
LDAP_DOMINIO = os.environ.get("LDAP_DOMINIO", "")
LDAP_BASE_DN = os.environ.get(
    "LDAP_BASE_DN",
    ",".join(f"DC={parte}" for parte in LDAP_DOMINIO.split(".") if parte),
)
# Nome breve del dominio (NetBIOS) accettato nel formato DOMINIO\utente
LDAP_NETBIOS = os.environ.get("LDAP_NETBIOS", LDAP_DOMINIO.split(".")[0]).upper()
LDAP_TIMEOUT = int(os.environ.get("LDAP_TIMEOUT", "5"))
# Con ldaps:// su certificato interno non riconosciuto metti 0 (accetta qualsiasi certificato)
LDAP_VERIFICA_CERTIFICATO = _bool("LDAP_VERIFICA_CERTIFICATO", True)
# File con le CA (radice + intermedia) che firmano il certificato LDAPS; vuoto = CA di sistema
LDAP_CA_FILE = os.environ.get("LDAP_CA_FILE", "")
# Usa STARTTLS sulla porta 389 (alternativa a ldaps://)
LDAP_STARTTLS = _bool("LDAP_STARTTLS", False)

# --- Accesso di emergenza (solo AUTH_MODE=ldap) ------------------------
# Gli account della tabella "amministratori" (ruolo amministratore) vengono provati
# se LDAP non riconosce l'utente o se il domain controller non risponde.
ADMIN_LOCALI_ATTIVI = _bool("ADMIN_LOCALI_ATTIVI", AUTH_MODE == "ldap")
