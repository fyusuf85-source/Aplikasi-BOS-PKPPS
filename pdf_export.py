"""Ekspor laporan HTML menjadi PDF memakai browser Edge/Chromium headless.

Tidak menambah dependensi Python: browser dijalankan sebagai proses terpisah
dengan profil sementara yang unik, timeout, dan pembersihan berkas sementara.
Sesi browser pengguna tidak disentuh. Hasil disimpan di ``data/ekspor``.

Definisi PDF valid yang dipakai modul ini dan tes: berkas diawali ``%PDF-``,
diakhiri ``%%EOF``, memiliki sedikitnya satu halaman dengan ``/MediaBox``
berukuran A4 (portrait atau lanskap).
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import zipfile
from datetime import datetime

import reports
import store

TIMEOUT_DETIK = 90
PARAM_DIIZINKAN = (
    "tahun", "bulan", "tahap_id", "sumber_id", "id",
    "dari", "sampai", "kode", "semester", "tanggal",
)

# Daftar "Semua dokumen LPJ" untuk ekspor ZIP: (jenis laporan, nama berkas, judul).
DOKUMEN_LPJ = (
    ("cover", "01-Cover-LPJ", "Cover LPJ"),
    ("pengantar", "02-Surat-Pengantar", "Surat Pengantar LPJ"),
    ("sptb", "03-SPTB", "SPTB"),
    ("lpj", "04-LPJ", "LPJ"),
    ("rekap", "05-Rekapitulasi-Realisasi", "Rekapitulasi Realisasi"),
    ("verval", "06-Lembar-Verifikasi", "Lembar Verifikasi"),
    ("rkam", "07-RKAM", "RKAM"),
)

_A4_LEBAR = 595.0
_A4_TINGGI = 842.0
_TOLERANSI_PT = 6.0


class GalatPdf(ValueError):
    """Kesalahan yang pesannya bisa ditindaklanjuti pengguna."""


# ------------------------------------------------------------- cari browser ---
def _browser_dari_registry():
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    akar = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
    )
    for exe in ("msedge.exe", "chrome.exe", "chromium.exe"):
        for hive, basis in akar:
            try:
                with winreg.OpenKey(hive, basis + "\\" + exe) as kunci:
                    nilai, _ = winreg.QueryValueEx(kunci, "")
            except OSError:
                continue
            nilai = str(nilai or "").strip().strip('"')
            if nilai and os.path.isfile(nilai):
                return nilai
    return None


def _kandidat_path():
    daftar = []
    for var in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
        basis = os.environ.get(var)
        if not basis:
            continue
        daftar.extend([
            os.path.join(basis, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(basis, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(basis, "Chromium", "Application", "chrome.exe"),
        ])
    daftar.extend([
        "/usr/bin/microsoft-edge",
        "/usr/bin/microsoft-edge-stable",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/snap/bin/chromium",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ])
    return daftar


def cari_browser():
    """Kembalikan path browser Edge/Chromium yang ada, atau None.

    Urutan: override ``BOS_PDF_BROWSER``, PATH (shutil.which), lokasi umum,
    lalu registry Windows App Paths. Tidak bergantung pada ``msedge`` di PATH.
    """
    khusus = (os.environ.get("BOS_PDF_BROWSER") or "").strip().strip('"')
    if khusus and os.path.isfile(khusus):
        return khusus
    for nama in (
        "msedge", "msedge.exe", "microsoft-edge", "microsoft-edge-stable",
        "chrome", "chrome.exe", "google-chrome", "google-chrome-stable",
        "chromium", "chromium-browser", "chromium.exe",
    ):
        ketemu = shutil.which(nama)
        if ketemu and os.path.isfile(ketemu):
            return ketemu
    for kandidat in _kandidat_path():
        if kandidat and os.path.isfile(kandidat):
            return kandidat
    return _browser_dari_registry()


# -------------------------------------------------------------- PDF valid ---
def _dekat(nilai: float, target: float) -> bool:
    return abs(nilai - target) <= _TOLERANSI_PT


def info_pdf(isi: bytes) -> dict:
    """Validasi PDF tanpa pustaka tambahan dan kembalikan informasi dasarnya."""
    if not isinstance(isi, (bytes, bytearray)) or not isi:
        raise GalatPdf("Berkas PDF kosong.")
    data = bytes(isi)
    if not data.startswith(b"%PDF-"):
        raise GalatPdf("Berkas bukan PDF yang sah (awalan %PDF- tidak ada).")
    if b"%%EOF" not in data[-2048:]:
        raise GalatPdf("Berkas PDF tidak lengkap (penanda %%EOF tidak ada).")
    halaman = len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", data))
    if halaman < 1:
        raise GalatPdf("Berkas PDF tidak memiliki halaman.")
    kotak = []
    for m in re.finditer(
        rb"/MediaBox\s*\[\s*([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+"
        rb"([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s*\]",
        data,
    ):
        x1, y1, x2, y2 = (float(v) for v in m.groups())
        kotak.append((abs(x2 - x1), abs(y2 - y1)))
    if not kotak:
        raise GalatPdf("Ukuran halaman PDF (/MediaBox) tidak ditemukan.")
    potret = all(_dekat(w, _A4_LEBAR) and _dekat(h, _A4_TINGGI) for w, h in kotak)
    lanskap = all(_dekat(w, _A4_TINGGI) and _dekat(h, _A4_LEBAR) for w, h in kotak)
    if not (potret or lanskap):
        contoh = kotak[0]
        raise GalatPdf(
            "Ukuran halaman PDF tidak sesuai A4 "
            f"({contoh[0]:.1f} x {contoh[1]:.1f} pt)."
        )
    return {
        "ukuran": len(data),
        "halaman": halaman,
        "media": kotak,
        "potret": potret,
        "lanskap": lanskap,
    }


# ------------------------------------------------------------------ URL ---
def url_laporan(base: str, jenis: str, params=None) -> str:
    jenis = str(jenis or "").strip()
    if jenis not in reports.RUTE:
        raise GalatPdf(f"Jenis laporan tidak dikenal: {jenis or '(kosong)'}.")
    pasangan = []
    if isinstance(params, dict):
        for kunci in PARAM_DIIZINKAN:
            nilai = params.get(kunci)
            if nilai is None or isinstance(nilai, bool):
                continue
            teks = str(nilai).strip()
            if not teks:
                continue
            pasangan.append((kunci, teks))
    query = urllib.parse.urlencode(pasangan)
    alamat = f"{str(base).rstrip('/')}/cetak/{urllib.parse.quote(jenis, safe='-')}"
    return alamat + ("?" + query if query else "")


# -------------------------------------------------------------- browser ---
def _jalankan_browser(url: str, keluar: str, browser: str, timeout: int):
    profil = tempfile.mkdtemp(prefix="bos-pdf-profil-")
    args = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-pdf-header-footer",
        f"--user-data-dir={profil}",
        f"--print-to-pdf={keluar}",
        url,
    ]
    flags = 0
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        flags = subprocess.CREATE_NO_WINDOW
    try:
        return subprocess.run(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout,
            creationflags=flags,
        )
    finally:
        for _ in range(3):
            try:
                shutil.rmtree(profil, ignore_errors=False)
                break
            except OSError:
                time.sleep(0.2)
        else:
            shutil.rmtree(profil, ignore_errors=True)


def render_pdf(base: str, jenis: str, params=None, timeout: int = TIMEOUT_DETIK) -> bytes:
    """Render ``/cetak/<jenis>`` melalui browser headless dan kembalikan bytes PDF."""
    url = url_laporan(base, jenis, params)
    browser = cari_browser()
    if not browser:
        raise GalatPdf(
            "Microsoft Edge atau Chromium tidak ditemukan di komputer ini. "
            "Pasang Microsoft Edge, atau gunakan tombol Cetak / Simpan PDF pada laporan. "
            "Bila browser terpasang di lokasi lain, atur variabel lingkungan "
            "BOS_PDF_BROWSER ke path browser tersebut."
        )
    tmp = tempfile.mkdtemp(prefix="bos-pdf-")
    keluar = os.path.join(tmp, "hasil.pdf")
    try:
        try:
            proses = _jalankan_browser(url, keluar, browser, timeout)
        except subprocess.TimeoutExpired:
            raise GalatPdf(
                f"Pembuatan PDF melewati batas waktu {timeout} detik. "
                "Coba lagi atau gunakan tombol Cetak / Simpan PDF."
            )
        except OSError as e:
            raise GalatPdf(
                f"Browser tidak dapat dijalankan ({browser}): {e}. "
                "Gunakan tombol Cetak / Simpan PDF."
            )
        for _ in range(20):
            if os.path.isfile(keluar) and os.path.getsize(keluar) > 0:
                break
            time.sleep(0.1)
        if not os.path.isfile(keluar) or os.path.getsize(keluar) == 0:
            galat = (proses.stderr or b"").decode("utf-8", "replace").strip()
            baris = galat.splitlines()[-1] if galat else ""
            rincian = f"kode keluar {proses.returncode}"
            if baris:
                rincian += f": {baris[:200]}"
            raise GalatPdf(
                f"Browser berjalan tetapi berkas PDF tidak terbentuk ({rincian}). "
                "Coba lagi atau gunakan tombol Cetak / Simpan PDF."
            )
        with open(keluar, "rb") as f:
            isi = f.read()
        info_pdf(isi)
        return isi
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------- ekspor ---
def folder_ekspor() -> str:
    """Folder hasil ekspor (dihitung ulang dari ``store.DATA_DIR``)."""
    folder = os.path.join(store.DATA_DIR, "ekspor")
    os.makedirs(folder, exist_ok=True)
    return folder


def _label_tahun(params) -> str:
    if isinstance(params, dict):
        teks = str(params.get("tahun") or "").strip()
        if re.fullmatch(r"\d{4}", teks):
            return teks
    return ""


def _simpan_ekspor(nama: str, isi: bytes) -> str:
    folder = folder_ekspor()
    dasar, ext = os.path.splitext(nama)
    stempel = datetime.now().strftime("%Y%m%d-%H%M%S")
    kandidat = os.path.join(folder, f"{dasar}-{stempel}{ext}")
    n = 2
    while os.path.exists(kandidat):
        kandidat = os.path.join(folder, f"{dasar}-{stempel}-{n}{ext}")
        n += 1
    sementara = kandidat + ".tmp"
    try:
        with open(sementara, "wb") as f:
            f.write(isi)
            f.flush()
            os.fsync(f.fileno())
        os.replace(sementara, kandidat)
    finally:
        if os.path.exists(sementara):
            try:
                os.remove(sementara)
            except OSError:
                pass
    return kandidat


def buat_pdf(base: str, jenis: str, params=None, simpan: bool = True) -> dict:
    """Buat satu PDF laporan, validasi, dan simpan di ``data/ekspor``."""
    jenis = str(jenis or "").strip()
    if jenis not in reports.RUTE:
        raise GalatPdf(f"Jenis laporan tidak dikenal: {jenis or '(kosong)'}.")
    isi = render_pdf(base, jenis, params)
    info = info_pdf(isi)
    tahun = _label_tahun(params)
    nama = f"BOS-{jenis}" + (f"-{tahun}" if tahun else "") + ".pdf"
    berkas = _simpan_ekspor(nama, isi) if simpan else ""
    return {
        "nama": nama,
        "isi": isi,
        "berkas": berkas,
        "tipe": "application/pdf",
        "halaman": info["halaman"],
        "ukuran": info["ukuran"],
        "lanskap": info["lanskap"],
        "potret": info["potret"],
    }


def buat_zip_lpj(base: str, params=None, simpan: bool = True) -> dict:
    """Buat ZIP berisi PDF terpisah untuk semua dokumen LPJ."""
    bagian = []
    for jenis, nama_dasar, judul in DOKUMEN_LPJ:
        try:
            isi = render_pdf(base, jenis, params)
        except GalatPdf as e:
            raise GalatPdf(f"Gagal membuat PDF {judul}: {e}")
        info_pdf(isi)
        bagian.append((nama_dasar + ".pdf", isi))
    penampung = io.BytesIO()
    with zipfile.ZipFile(penampung, "w", zipfile.ZIP_DEFLATED) as z:
        for nama_anggota, isi in bagian:
            z.writestr(nama_anggota, isi)
    isi_zip = penampung.getvalue()
    tahun = _label_tahun(params)
    nama = "BOS-Dokumen-LPJ" + (f"-{tahun}" if tahun else "") + ".zip"
    berkas = _simpan_ekspor(nama, isi_zip) if simpan else ""
    return {
        "nama": nama,
        "isi": isi_zip,
        "berkas": berkas,
        "tipe": "application/zip",
        "jumlah": len(bagian),
    }
