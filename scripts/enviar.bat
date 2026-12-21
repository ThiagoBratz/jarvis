@echo off
rem Envia os ajustes ao GitHub (com trava contra segredos) e reinicia o JARVIS.
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0.."
set MSG=%~1
if "%MSG%"=="" set MSG=Ajustes finais antes da publicacao: card do Spotify centralizado e icone redondo da Alexa
"%LOCALAPPDATA%\OpenJarvis\src\.venv\Scripts\python.exe" scripts\etapa5.py --enviar "%MSG%"
if errorlevel 1 goto fim
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\reiniciar-jarvis.ps1 -Escondido
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*.exe' -and $_.CommandLine -match '-m hub\.bandeja' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
start "" "%LOCALAPPDATA%\OpenJarvis\src\.venv\Scripts\pythonw.exe" -m hub.bandeja --abrir
:fim
pause
