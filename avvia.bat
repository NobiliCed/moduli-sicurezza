@echo off
rem Avvio di prova su un PC Windows (in produzione si usa gunicorn sul server Linux).
rem Richiede il file .env compilato (copia .env.example in .env).
cd /d %~dp0
echo Installazione delle librerie necessarie (solo la prima volta puo' richiedere qualche minuto)...
py -m pip install -r requirements.txt
echo.
echo Avvio del sito NOBILI su http://127.0.0.1:5000 ...
echo Per fermarlo, chiudi questa finestra oppure premi CTRL+C.
echo.
py app.py
pause
