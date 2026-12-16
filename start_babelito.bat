@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Babelito no esta instalado todavia. Ejecuta primero "install_windows.bat".
    pause
    exit /b 1
)

echo Iniciando Babelito (motor + overlay de subtitulos en espanol)...
.venv\Scripts\python.exe -m babelito %*
