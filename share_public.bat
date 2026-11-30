@echo off
cd /d "%~dp0"
echo Starting Rased Public Tunnel (Cloudflare)...
start "Rased Server" /min ".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
timeout /t 3 /nobreak >nul
echo Wait for the https://....trycloudflare.com link below and share it with anyone:
"tools\cloudflared.exe" tunnel --url http://127.0.0.1:8000
pause
