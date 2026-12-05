@echo off
setlocal
cd /d "%~dp0"
if not defined JALORA_HOST set "JALORA_HOST=127.0.0.1"
if not defined JALORA_PORT set "JALORA_PORT=8000"
python -m uvicorn app.main:app --reload --host "%JALORA_HOST%" --port "%JALORA_PORT%"
