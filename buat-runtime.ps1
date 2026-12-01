# buat-runtime.ps1
# Membuat folder "runtime" berisi Python portabel + openpyxl.
# Setelah folder ini ada, aplikasi bisa dijalankan di komputer yang
# TIDAK memasang Python: cukup salin seluruh folder bos-pkpps.
#
# Jalankan sekali di komputer yang masih memiliki Python 3.10+:
#   powershell -ExecutionPolicy Bypass -File .\buat-runtime.ps1
#
# Opsi:
#   -Python "C:\Python315"   lokasi Python yang dipakai sebagai sumber
#   -Paksa                   buat ulang walau folder runtime sudah ada

param(
    [string]$Python = "C:\Python315",
    [switch]$Paksa
)

$ErrorActionPreference = "Stop"
$akar = Split-Path -Parent $MyInvocation.MyCommand.Path
$tujuan = Join-Path $akar "runtime"
$pyExe = Join-Path $Python "python.exe"

Write-Host ""
Write-Host "  Membuat runtime Python portabel untuk BOS PKPPS"
Write-Host "  Sumber : $Python"
Write-Host "  Tujuan : $tujuan"
Write-Host ""

if (-not (Test-Path $pyExe)) {
    Write-Host "  Python tidak ditemukan di: $pyExe" -ForegroundColor Red
    Write-Host "  Jalankan ulang dengan, misalnya:"
    Write-Host '    powershell -ExecutionPolicy Bypass -File .\buat-runtime.ps1 -Python "C:\Python312"'
    exit 1
}

if ((Test-Path $tujuan) -and -not $Paksa) {
    Write-Host "  Folder runtime sudah ada. Gunakan -Paksa untuk membuat ulang." -ForegroundColor Yellow
    exit 0
}

if (Test-Path $tujuan) {
    Remove-Item -LiteralPath $tujuan -Recurse -Force
}
New-Item -ItemType Directory -Path $tujuan | Out-Null

# --- berkas inti Python -----------------------------------------------------
foreach ($pola in @("python.exe", "pythonw.exe", "python3*.dll", "vcruntime*.dll")) {
    Get-ChildItem $Python -Filter $pola -File -ErrorAction SilentlyContinue |
        ForEach-Object { Copy-Item $_.FullName $tujuan -Force }
}

# --- modul biner (.pyd) -----------------------------------------------------
robocopy (Join-Path $Python "DLLs") (Join-Path $tujuan "DLLs") /E /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Gagal menyalin folder DLLs (kode $LASTEXITCODE)." }

# --- pustaka standar (tanpa bagian yang tidak dipakai) ----------------------
$kecuali = @("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "venv",
             "pydoc_data", "lib2to3", "site-packages", "__pycache__")
$arg = @((Join-Path $Python "Lib"), (Join-Path $tujuan "Lib"),
         "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/XF", "*.pyc", "/XD") + $kecuali
& robocopy @arg | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Gagal menyalin pustaka standar (kode $LASTEXITCODE)." }

# --- paket pihak ketiga yang dipakai aplikasi -------------------------------
$site = & $pyExe -c "import openpyxl, os; print(os.path.dirname(os.path.dirname(openpyxl.__file__)))"
if ($LASTEXITCODE -ne 0 -or -not $site) {
    throw "openpyxl belum terpasang di Python sumber. Jalankan: python -m pip install openpyxl"
}
$siteTujuan = Join-Path $tujuan "Lib\site-packages"
New-Item -ItemType Directory -Force -Path $siteTujuan | Out-Null
foreach ($paket in @("openpyxl", "et_xmlfile", "jinja2", "markupsafe", "qrcode", "PIL")) {
    $asal = Join-Path $site $paket
    if (Test-Path $asal) {
        Copy-Item $asal $siteTujuan -Recurse -Force
    } else {
        throw "Paket $paket tidak ditemukan di $site."
    }
}

# --- uji tanpa memakai pustaka Python yang terpasang di komputer ------------
$env:PYTHONNOUSERSITE = "1"
& (Join-Path $tujuan "python.exe") -c "import sqlite3, http.server, openpyxl, et_xmlfile, jinja2, markupsafe, qrcode, PIL; print('runtime siap:', openpyxl.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Runtime tidak lolos uji." }

$ukuran = (Get-ChildItem $tujuan -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ""
Write-Host ("  Selesai. Ukuran runtime: {0:N1} MB" -f $ukuran) -ForegroundColor Green
Write-Host "  Jalankan aplikasi dengan: jalankan.bat"
Write-Host ""
