@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0.."
rem Etapa 5: instala, configura, testa, publica e liga. Pode rodar de novo.
"%LOCALAPPDATA%\OpenJarvis\src\.venv\Scripts\python.exe" scripts\etapa5.py
echo.
pause
