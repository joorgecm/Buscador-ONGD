@echo off
rem Arranca la BD y las 5 APIs del back-end en 4 ventanas:
rem   8000 carga y busqueda (misma aplicacion), 8001 wrapper CV, 8002 wrapper CAT, 8003 wrapper CAN.
rem Para pararlas, cierra las ventanas (o pulsa Ctrl+C en cada una).
set BACKEND=%~dp0backend

rem Libera los puertos de las APIs por si quedo alguna encendida de antes.
for %%P in (8000 8001 8002 8003) do (
    for /f "tokens=5" %%I in ('netstat -ano ^| findstr /R /C:":%%P .*LISTENING"') do (
        echo Cerrando proceso %%I que ocupaba el puerto %%P
        taskkill /F /PID %%I >nul 2>&1
    )
)

docker compose -f "%~dp0docker-compose.yml" up -d --wait

rem schema.sql solo se ejecuta al crear la BD: aqui se activa unaccent en las que ya existian.
docker exec buscador_ongd_db sh -c "psql -q -h 127.0.0.1 -U $POSTGRES_USER -d $POSTGRES_DB -c 'CREATE EXTENSION IF NOT EXISTS unaccent;'"
if errorlevel 1 echo AVISO: no se pudo activar unaccent; la busqueda por texto fallara.

start "Wrapper CV (8001)"  cmd /k "cd /d %BACKEND% && uv run fastapi run app/api/wrapper_cv.py --host 127.0.0.1 --port 8001"
start "Wrapper CAT (8002)" cmd /k "cd /d %BACKEND% && uv run fastapi run app/api/wrapper_cat.py --host 127.0.0.1 --port 8002"
start "Wrapper CAN (8003)" cmd /k "cd /d %BACKEND% && uv run fastapi run app/api/wrapper_can.py --host 127.0.0.1 --port 8003"
start "API de carga y busqueda (8000)" cmd /k "cd /d %BACKEND% && uv run fastapi run app/main.py --host 127.0.0.1 --port 8000"

echo APIs arrancando. Documentacion de carga y busqueda: http://127.0.0.1:8000/docs
