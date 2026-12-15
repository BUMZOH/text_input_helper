@echo off
REM Run the application without a persistent console.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" app.pyw
