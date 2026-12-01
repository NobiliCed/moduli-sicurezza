"""
Crea o aggiorna un account LOCALE di emergenza (tabella "amministratori").

L'accesso normale avviene con le credenziali di dominio Windows: questi account
servono solo se il domain controller non risponde. Gli account locali vedono l'archivio.

Uso sul server:  cd /var/www/html/infortuni && sudo -u nobili venv/bin/python crea_amministratore.py
"""
import getpass
from datetime import datetime

import mysql.connector
from werkzeug.security import generate_password_hash

import config
from app import init_db


def main():
    print("Account locale di emergenza per il sito Moduli sicurezza NOBILI")
    print("---------------------------------------------------------------")
    init_db()
    username = input("Nome utente: ").strip()
    if not username:
        print("Il nome utente non può essere vuoto. Uscita.")
        return
    password = getpass.getpass("Password: ")
    conferma = getpass.getpass("Ripeti la password: ")
    if password != conferma:
        print("Le due password non coincidono. Riprova.")
        return
    if len(password) < 12:
        print("Usa una password di almeno 12 caratteri. Riprova.")
        return

    conn = mysql.connector.connect(
        host=config.DB_HOST, port=config.DB_PORT,
        user=config.DB_USER, password=config.DB_PASSWORD, database=config.DB_NAME,
    )
    cursore = conn.cursor()
    cursore.execute(
        """
        INSERT INTO amministratori (username, password_hash, creato_il)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE password_hash = VALUES(password_hash)
        """,
        (username, generate_password_hash(password), datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    cursore.close()
    conn.close()
    print(f"Fatto: l'utente '{username}' può accedere all'archivio in caso di emergenza.")


if __name__ == "__main__":
    main()
