-- Da eseguire una sola volta come root di MySQL, su un server nuovo:
--   sudo mysql < setup_database.sql
-- Crea il database e l'utente applicativo. Sostituisci la password con quella
-- indicata in DB_PASSWORD nel file .env.
-- Le tabelle vengono create (e aggiornate) automaticamente all'avvio dell'app.

CREATE DATABASE IF NOT EXISTS nob_infortuni DEFAULT CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'nobili_app'@'localhost' IDENTIFIED BY 'METTI_QUI_LA_PASSWORD_DEL_FILE_ENV';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON nob_infortuni.* TO 'nobili_app'@'localhost';
FLUSH PRIVILEGES;
