@echo off
rem Apaga las 5 APIs del back-end (carga y busqueda comparten el puerto 8000) y BORRA la BD.
rem Los datos cargados se pierden: el siguiente arranque empieza con el almacen vacio.

rem Cierra las ventanas que abrio arrancar-apis.bat, con la API que corre en cada una.
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*uv run fastapi run app/*' } | ForEach-Object { taskkill /F /T /PID $_.ProcessId }" >nul 2>&1

rem Libera los puertos si alguna API se arranco de otra forma.
for %%P in (8000 8001 8002 8003) do (
    for /f "tokens=5" %%I in ('netstat -ano ^| findstr /R /C:":%%P .*LISTENING"') do (
        echo Cerrando proceso %%I que ocupaba el puerto %%P
        taskkill /F /PID %%I >nul 2>&1
    )
)

rem -v elimina tambien el volumen con los datos; schema.sql crea las tablas de nuevo al arrancar.
docker compose -f "%~dp0docker-compose.yml" down -v
if errorlevel 1 (
    echo AVISO: no se pudo borrar la base de datos. Comprueba que Docker esta encendido.
) else (
    echo APIs apagadas y base de datos borrada.
)
