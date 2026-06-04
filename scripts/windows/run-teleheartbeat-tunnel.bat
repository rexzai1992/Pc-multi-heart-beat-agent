@echo off
setlocal

echo.
echo Starting Cloudflare Tunnel for Telegram webhook...
echo Public URL:
echo   https://teleheartbeat.izzul.xyz/telegram/webhook
echo Local target:
echo   http://127.0.0.1:8000
echo.

where cloudflared >nul 2>nul
if errorlevel 1 (
  echo cloudflared was not found.
  echo.
  echo Install it with:
  echo   winget install Cloudflare.cloudflared
  echo.
  pause
  exit /b 1
)

cloudflared tunnel run --url http://127.0.0.1:8000 tele-izzul-grok

endlocal

