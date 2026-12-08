@echo off
setlocal
chcp 65001 >nul
title Pembukuan BOS PKPPS
cd /d "%~dp0"

echo.
echo   ==========================================
echo     PEMBUKUAN BOS PKPPS - aplikasi lokal
echo   ==========================================
echo.

rem --- 1. Pakai Python portabel di folder runtime (tidak perlu memasang Python)
set "PY="
if exist "%~dp0runtime\python.exe" set "PY=%~dp0runtime\python.exe"

rem --- 2. Bila runtime belum dibuat, pakai Python yang terpasang di komputer
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)

if not defined PY (
  echo   Python belum tersedia dan folder "runtime" belum ada.
  echo.
  echo   Di komputer ini, jalankan sekali:
  echo     powershell -ExecutionPolicy Bypass -File buat-runtime.ps1
  echo.
  echo   Setelah folder "runtime" dibuat, aplikasi bisa dijalankan di
  echo   komputer lain tanpa memasang Python.
  echo.
  pause
  exit /b 1
)

rem Cek openpyxl (hanya bila memakai Python sistem)
if /i not "%PY%"=="%~dp0runtime\python.exe" (
  "%PY%" -c "import openpyxl" >nul 2>nul
  if errorlevel 1 (
    echo   Memasang openpyxl sekali saja...
    "%PY%" -m pip install openpyxl
    if errorlevel 1 (
      echo.
      echo   Gagal memasang openpyxl. Periksa koneksi internet
      echo   atau jalankan buat-runtime.ps1 untuk memakai Python portabel.
      pause
      exit /b 1
    )
  )
)

rem --- Pulihkan pembaruan yang terhenti sebelum aplikasi dijalankan ---
if exist "%~dp0pulihkan_update.py" (
  "%PY%" "%~dp0pulihkan_update.py"
  if errorlevel 75 (
    echo.
    echo   Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai,
    echo   lalu jalankan aplikasi kembali.
    echo.
    pause
    exit /b 1
  )
)

rem Server berjalan di jendela terpisah; browser terbuka otomatis.
start "BOS PKPPS" /min "%PY%" "%~dp0app.py"

echo   Aplikasi sedang dijalankan. Browser akan terbuka otomatis.
echo   Untuk menghentikan: tutup jendela "BOS PKPPS" atau jalankan hentikan.bat
echo.
timeout /t 2 >nul
exit /b 0
