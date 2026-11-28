@echo off
setlocal
chcp 65001 >nul
title Hentikan BOS PKPPS

echo.
echo   Menghentikan server Pembukuan BOS PKPPS...
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$p = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*bos-pkpps*app.py*' }; if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Write-Host '  Server dihentikan.' -ForegroundColor Green } else { Write-Host '  Server tidak sedang berjalan.' -ForegroundColor Yellow }"

echo.
timeout /t 2 >nul
exit /b 0
