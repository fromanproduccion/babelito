@echo off
setlocal
chcp 65001 >nul
echo ============================================================
echo   Babelito - Instalador para VLC Player (Windows)
echo ============================================================
echo.

cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] No se encontro Python en tu sistema.
    echo Descargalo gratis desde https://www.python.org/downloads/
    echo (Recorda marcar "Add Python to PATH" al instalar).
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [1/3] Creando entorno virtual Python...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] No se pudo crear el entorno virtual.
        pause
        exit /b 1
    )
)

echo [2/3] Instalando dependencias de Babelito (puede tardar 1-2 minutos la primera vez)...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -e .
if errorlevel 1 (
    echo [ERROR] Fallo la instalacion de dependencias.
    pause
    exit /b 1
)

echo [3/3] Instalando extension babelito.lua en VLC Player...
python -m babelito --install-vlc
if errorlevel 1 (
    echo [ERROR] No se pudo copiar babelito.lua a VLC.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   Instalacion completada con exito!
echo   1. Ejecuta "start_babelito.bat"
echo   2. Abri tu video en VLC Player
echo   3. En VLC anda a: Ver -^> Babelito -^> Iniciar subtitulos
echo ============================================================
pause
