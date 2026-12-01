"""
Autenticazione:
  1. Active Directory via LDAP (dominio configurato in .env)
  2. Accesso di emergenza con gli account locali della tabella "amministratori"
     (provato se LDAP non riconosce l'utente o se il domain controller non risponde)

Esito di autentica():
  (utente, None)       -> login riuscito; utente è un dict
  (None, messaggio)    -> login fallito, messaggio da mostrare
"""

import logging
import ssl

from werkzeug.security import check_password_hash

import config

log = logging.getLogger("nobili.auth")

try:
    from ldap3 import Server, Connection, Tls, SIMPLE, SUBTREE
    from ldap3.core.exceptions import LDAPException, LDAPSocketOpenError, LDAPSocketReceiveError
    from ldap3.utils.conv import escape_filter_chars
    LDAP3_DISPONIBILE = True
except ImportError:  # pragma: no cover
    LDAP3_DISPONIBILE = False

# OID di Active Directory per verificare l'appartenenza anche a gruppi annidati
_IN_CHAIN = "1.2.840.113556.1.4.1941"

# Esiti interni del tentativo LDAP
OK, CREDENZIALI_ERRATE, NON_AUTORIZZATO, DC_NON_RAGGIUNGIBILE, NON_CONFIGURATO = range(5)


def crea_utente(username, nome, email, ruolo, origine):
    """ruolo: 'admin' (tutte le schede) | 'caporeparto' (solo le proprie) | None (nessun accesso)."""
    return {
        "username": username.lower(),
        "nome": nome or username,
        "email": email or "",
        "ruolo": ruolo,
        "admin": ruolo == "admin",
        "origine": origine,
    }


def normalizza_utente(nome):
    """'DOMINIO\\mario.rossi', 'mario.rossi@dominio.local', 'mario.rossi' -> 'mario.rossi'."""
    nome = (nome or "").strip()
    if "\\" in nome:
        nome = nome.split("\\", 1)[1]
    if "@" in nome:
        nome = nome.split("@", 1)[0]
    return nome.strip()


def _server():
    url = config.LDAP_SERVER
    usa_ssl = url.lower().startswith("ldaps://")
    tls = None
    if usa_ssl or config.LDAP_STARTTLS:
        tls = Tls(validate=ssl.CERT_REQUIRED if config.LDAP_VERIFICA_CERTIFICATO else ssl.CERT_NONE,
                  ca_certs_file=config.LDAP_CA_FILE or None)
    return Server(url, use_ssl=usa_ssl, tls=tls, connect_timeout=config.LDAP_TIMEOUT)


def _dn_gruppo(conn, gruppo):
    """Accetta il nome del gruppo (CN o sAMAccountName) oppure il DN completo."""
    if "=" in gruppo:
        return gruppo
    nome = escape_filter_chars(gruppo)
    conn.search(
        config.LDAP_BASE_DN,
        f"(&(objectClass=group)(|(cn={nome})(sAMAccountName={nome})))",
        SUBTREE,
        attributes=["distinguishedName"],
        size_limit=1,
    )
    if conn.entries:
        return conn.entries[0].entry_dn
    log.warning("Gruppo AD '%s' non trovato in %s", gruppo, config.LDAP_BASE_DN)
    return None


def _membro_di(conn, sam, gruppo):
    if not gruppo:
        return False
    dn = _dn_gruppo(conn, gruppo)
    if not dn:
        return False
    conn.search(
        config.LDAP_BASE_DN,
        f"(&(objectClass=user)(sAMAccountName={escape_filter_chars(sam)})"
        f"(memberOf:{_IN_CHAIN}:={escape_filter_chars(dn)}))",
        SUBTREE,
        attributes=["sAMAccountName"],
        size_limit=1,
    )
    return bool(conn.entries)


def _attributo(entry, nome):
    try:
        valore = entry[nome].value
    except (KeyError, IndexError, Exception):
        return ""
    return valore or ""


def autentica_ldap(username, password):
    """Ritorna (esito, utente|None)."""
    if not (config.LDAP_ATTIVO and LDAP3_DISPONIBILE and config.LDAP_SERVER and config.LDAP_DOMINIO):
        return NON_CONFIGURATO, None

    sam = normalizza_utente(username)
    # Password vuota = "bind anonimo": AD lo accetterebbe senza verificare nulla
    if not sam or not password:
        return CREDENZIALI_ERRATE, None

    upn = f"{sam}@{config.LDAP_DOMINIO}"
    try:
        conn = Connection(
            _server(),
            user=upn,
            password=password,
            authentication=SIMPLE,
            receive_timeout=config.LDAP_TIMEOUT,
            raise_exceptions=False,
        )
        conn.open()
        if config.LDAP_STARTTLS:
            conn.start_tls()
        if not conn.bind():
            descrizione = (conn.result or {}).get("description", "")
            if descrizione == "strongerAuthRequired":
                log.error("Il domain controller richiede LDAP firmato/cifrato: "
                          "imposta LDAP_SERVER=ldaps://... oppure LDAP_STARTTLS=1")
                return DC_NON_RAGGIUNGIBILE, None
            log.info("Login LDAP fallito per '%s': %s", sam, descrizione)
            return CREDENZIALI_ERRATE, None

        conn.search(
            config.LDAP_BASE_DN,
            f"(&(objectClass=user)(sAMAccountName={escape_filter_chars(sam)}))",
            SUBTREE,
            attributes=["displayName", "mail", "sAMAccountName"],
            size_limit=1,
        )
        nome = sam
        email = ""
        if conn.entries:
            voce = conn.entries[0]
            nome = _attributo(voce, "displayName") or sam
            email = _attributo(voce, "mail")
            sam = _attributo(voce, "sAMAccountName") or sam

        if sam.lower() in config.ADMIN_UTENTI:
            ruolo = "admin"
        elif _membro_di(conn, sam, config.GRUPPO_CAPIREPARTO):
            ruolo = "caporeparto"
        else:
            conn.unbind()
            log.info("Utente '%s' non è amministratore né nel gruppo %s", sam, config.GRUPPO_CAPIREPARTO)
            return NON_AUTORIZZATO, None
        conn.unbind()
        return OK, crea_utente(sam, nome, email, ruolo, "dominio")
    except (LDAPSocketOpenError, LDAPSocketReceiveError, OSError) as errore:
        log.error("Domain controller %s non raggiungibile: %s", config.LDAP_SERVER, errore)
        return DC_NON_RAGGIUNGIBILE, None
    except LDAPException as errore:
        log.error("Errore LDAP: %s", errore)
        return DC_NON_RAGGIUNGIBILE, None


def autentica_locale(db, username, password):
    if not config.ADMIN_LOCALI_ATTIVI or not username or not password:
        return None
    cursore = db.cursor(dictionary=True)
    cursore.execute("SELECT * FROM amministratori WHERE username = %s", (username.strip(),))
    riga = cursore.fetchone()
    cursore.close()
    if riga and check_password_hash(riga["password_hash"], password):
        return crea_utente(riga["username"], f"{riga['username']} (account locale)", "", "admin", "locale")
    return None


def autentica(db, username, password):
    esito, utente = autentica_ldap(username, password)
    if esito == OK:
        log.info("Login dominio: %s (ruolo=%s)", utente["username"], utente["ruolo"])
        return utente, None
    if esito == NON_AUTORIZZATO:
        return None, "Il tuo account di dominio non è abilitato a questo sito (riservato ai capireparto)."

    locale = autentica_locale(db, username, password)
    if locale:
        log.warning("Login con account locale di emergenza: %s", locale["username"])
        return locale, None

    if esito == DC_NON_RAGGIUNGIBILE:
        return None, ("Il server di dominio non risponde. Riprova tra poco "
                      "o usa un account di emergenza.")
    return None, "Nome utente o password non corretti."


# ======================================================================
# Login unico tramite reverse proxy + Authelia (AUTH_MODE=proxy)
# ======================================================================
import ipaddress
import socket
import time

_cache_proxy = {"quando": 0.0, "indirizzi": set()}


def _indirizzi_fidati():
    """Risolve i nomi in AUTH_TRUSTED_PROXIES (i container cambiano IP al riavvio). Cache di 60 s."""
    if time.time() - _cache_proxy["quando"] < 60:
        return _cache_proxy["indirizzi"]
    indirizzi = set()
    for voce in config.AUTH_TRUSTED_PROXIES:
        try:
            indirizzi.add(ipaddress.ip_network(voce, strict=False))
            continue
        except ValueError:
            pass
        try:
            for ip in socket.gethostbyname_ex(voce)[2]:
                indirizzi.add(ipaddress.ip_network(ip))
        except OSError:
            log.warning("AUTH_TRUSTED_PROXIES: impossibile risolvere '%s'", voce)
    _cache_proxy.update(quando=time.time(), indirizzi=indirizzi)
    return indirizzi


def proxy_fidato(indirizzo):
    try:
        ip = ipaddress.ip_address(indirizzo)
    except (TypeError, ValueError):
        return False
    return any(ip in rete for rete in _indirizzi_fidati())


def utente_da_intestazioni(intestazioni):
    """Costruisce l'utente dalle intestazioni Remote-* scritte da Authelia (None se mancano)."""
    username = (intestazioni.get("Remote-User") or "").strip()
    if not username:
        return None
    username = normalizza_utente(username).lower()
    gruppi = [g.strip().lower() for g in (intestazioni.get("Remote-Groups") or "").split(",") if g.strip()]
    capireparto = config.GRUPPO_CAPIREPARTO.lower()
    if "=" in capireparto:  # configurato come DN: confronta il solo CN
        capireparto = capireparto.split(",")[0].split("=", 1)[1]
    if username in config.ADMIN_UTENTI:
        ruolo = "admin"
    elif capireparto in gruppi:
        ruolo = "caporeparto"
    else:
        ruolo = None
    return crea_utente(username, (intestazioni.get("Remote-Name") or "").strip(),
                       (intestazioni.get("Remote-Email") or "").strip(), ruolo, "dominio")
