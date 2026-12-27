@echo off
rem Apaga las 5 APIs del back-end (carga y busqueda comparten el puerto 8000) y para la BD (los datos cargados se conservan).

for %%P in (8000 8001 8002 8003) do (
    for /f "tokens=5" %%I in ('netstat -ano ^| findstr /R /C:":%%P .*LISTENING"') do (
        echo Cerrando proceso %%I que ocupaba el puerto %%P
        taskkill /F /PID %%I >nul 2>&1
    )
)

docker compose -f "%~dp0docker-compose.yml" stop

echo APIs apagadas y base de datos parada.
