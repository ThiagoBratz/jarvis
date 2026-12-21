@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0.."
"%LOCALAPPDATA%\OpenJarvis\src\.venv\Scripts\python.exe" -m hub.nuvem --codigo
pause
