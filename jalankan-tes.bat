@echo off
setlocal
chcp 65001 >nul
title Tes BOS PKPPS
cd /d "%~dp0"

rem --- Pakai Python portabel bila ada, lalu Python sistem ---
set "PY="
if exist "%~dp0runtime\python.exe" set "PY=%~dp0runtime\python.exe"
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)

if not defined PY (
  echo Python tidak ditemukan. Jalankan buat-runtime.ps1 sekali saja.
  pause
  exit /b 1
)

echo.
echo   Menjalankan tes regresi BOS PKPPS...
echo   Database produksi tidak disentuh.
echo.
"%PY%" test_bos.py
if errorlevel 1 (
  echo.
  echo   TES GAGAL. Periksa pesan di atas.
  pause
  exit /b 1
)
echo.
echo   Menjalankan tes sistem pembaruan (skenario A-F)...
echo.
"%PY%" test_update.py
if errorlevel 1 (
  echo.
  echo   TES PEMBARUAN GAGAL. Periksa pesan di atas.
  pause
  exit /b 1
)
echo.
pause
