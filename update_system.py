"""update_system.py — inti sistem pembaruan aplikasi BOS PKPPS.

Modul ini menangani:
- validasi paket update (.zip + manifest.json + checksum SHA-256),
- pemeriksaan kompatibilitas versi dan skema database,
- penyiapan staging (ekstrak aman, tanpa eksekusi),
- pembuatan "job" pembaruan dan peluncuran ``updater.py`` terpisah,
- pencatatan hasil pembaruan ke tabel ``riwayat_update``.

Prinsip utama:
- folder ``data/`` (database, upload, konfigurasi) TIDAK PERNAH ditimpa
  oleh paket update;
- semua berkas program dicadangkan sebelum diganti;
- bila pembaruan gagal, berkas lama dan database dipulihkan (rollback).
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime

import versi

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
UPDATE_DIR = os.path.join(DATA_DIR, "update")
STAGING_DIR = os.path.join(UPDATE_DIR, "staging")
ROLLBACK_DIR = os.path.join(UPDATE_DIR, "rollback")

# Berkas program yang boleh diganti oleh paket update. Folder ``static/``
# boleh berisi berkas baru (aset) selama tidak keluar dari folder tersebut.
FILE_ROOT = {
    "app.py", "store.py", "reports.py", "excel_export.py", "pdf_export.py", "versi.py",
    "update_system.py", "updater.py", "buat_paket_update.py", "migrate.py",
    "pulihkan_update.py",
    "requirements.txt", "jalankan.bat", "hentikan.bat", "jalankan-tes.bat",
    "buat-runtime.ps1", "test_bos.py", "test_update.py",
    "README.md", "CHANGELOG.md", "PANDUAN_PEMASANGAN_DAN_UPDATE.md",
    "docs/AUDIT_SISTEM_PEMBARUAN.md",
}
MAKS_UKURAN_PAKET = 200 * 1024 * 1024      # 200 MB sebelum ekstrak
MAKS_UKURAN_BERKAS = 60 * 1024 * 1024      # 60 MB per berkas
MARGIN_RUANG = 120 * 1024 * 1024           # 120 MB ruang bebas cadangan
TOKEN_POLA = re.compile(r"^[a-f0-9]{32}$")
POLA_VERSI = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


class UpdateError(Exception):
    """Kesalahan yang aman ditampilkan ke pengguna."""


# ------------------------------------------------------------------ util ---
def sekarang() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for potong in iter(lambda: f.read(1024 * 1024), b""):
            h.update(potong)
    return h.hexdigest()


def _versi_tuple(nilai: str) -> tuple[int, int, int]:
    m = POLA_VERSI.match((nilai or "").strip())
    if not m:
        raise UpdateError(f"Versi tidak sah: {nilai!r} (harus bentuk X.Y.Z)")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def path_diizinkan(path: str) -> bool:
    """Apakah berkas boleh ditulis oleh paket update?"""
    p = path.replace("\\", "/").strip()
    if not p or p.startswith("/") or ".." in p.split("/") or ":" in p:
        return False
    if p in FILE_ROOT:
        return True
    bagian = p.split("/")
    return len(bagian) >= 2 and bagian[0] == "static" and len(bagian) <= 4


def _tulis_atomik(tujuan: str, data: bytes) -> None:
    folder = os.path.dirname(tujuan)
    if folder:
        os.makedirs(folder, exist_ok=True)
    sementara = tujuan + ".baru"
    with open(sementara, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(sementara, tujuan)


def _cek_ukuran(zf: zipfile.ZipFile, info_zip: list[zipfile.ZipInfo]) -> None:
    total = 0
    for zi in info_zip:
        if zi.is_dir():
            continue
        if zi.file_size > MAKS_UKURAN_BERKAS:
            raise UpdateError(f"Berkas terlalu besar di paket: {zi.filename}")
        total += zi.file_size
        if zi.compress_size > 0 and zi.file_size / zi.compress_size > 1000:
            raise UpdateError(f"Rasio kompresi mencurigakan: {zi.filename}")
    if total > MAKS_UKURAN_PAKET:
        raise UpdateError("Ukuran isi paket melebihi batas aman.")


def checksum_isi(manifest: dict) -> str:
    """Checksum kanonik atas isi manifest (deteksi manifest rusak/diubah)."""
    inti = {
        "format": manifest.get("format", 1),
        "aplikasi": manifest.get("aplikasi", ""),
        "versi": manifest.get("versi", ""),
        "versi_minimum": manifest.get("versi_minimum", ""),
        "tanggal_rilis": manifest.get("tanggal_rilis", ""),
        "changelog": manifest.get("changelog", ""),
        "skema_db": manifest.get("skema_db", 0),
        "file": [
            {"path": f.get("path"), "sha256": f.get("sha256"), "ukuran": f.get("ukuran")}
            for f in manifest.get("file", [])
        ],
    }
    teks = json.dumps(inti, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256_bytes(teks.encode("utf-8"))


# -------------------------------------------------------------- validasi ---
def validasi_paket(
    zip_bytes: bytes,
    versi_saat_ini: str,
    skema_saat_ini: int,
) -> dict:
    """Validasi paket update tanpa menulis apa pun ke folder program.

    Mengembalikan ringkasan paket; melempar :class:`UpdateError` bila tidak
    valid. Semua pemeriksaan dilakukan sebelum instalasi.
    """
    if not zip_bytes:
        raise UpdateError("Berkas paket kosong.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile:
        raise UpdateError("Paket bukan berkas ZIP yang sah atau rusak.")

    with zf:
        if zf.testzip() is not None:
            raise UpdateError("Paket ZIP rusak (checksum internal tidak cocok).")

        info_zip = zf.infolist()
        _cek_ukuran(zf, info_zip)

        nama_manifest = None
        for zi in info_zip:
            polos = zi.filename.replace("\\", "/")
            if polos.strip("/").lower() == "manifest.json" and polos.count("/") == 0:
                nama_manifest = zi.filename
                break
        if not nama_manifest:
            raise UpdateError("Manifest.json tidak ditemukan di akar paket.")

        try:
            manifest = json.loads(zf.read(nama_manifest).decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise UpdateError("Manifest.json tidak dapat dibaca (JSON rusak).")

        for field in ("format", "aplikasi", "versi", "versi_minimum",
                      "tanggal_rilis", "changelog", "skema_db", "file"):
            if field not in manifest:
                raise UpdateError(f"Field manifest wajib tidak ada: {field}")

        if manifest.get("aplikasi") != "bos-pkpps":
            raise UpdateError("Paket ini bukan untuk aplikasi BOS PKPPS.")
        if int(manifest.get("format") or 0) != 1:
            raise UpdateError(f"Format paket tidak didukung: {manifest.get('format')}")

        v_tujuan = _versi_tuple(str(manifest.get("versi")))
        v_min = _versi_tuple(str(manifest.get("versi_minimum")))
        v_ini = _versi_tuple(versi_saat_ini)

        if v_tujuan <= v_ini:
            raise UpdateError(
                f"Versi paket ({manifest['versi']}) harus lebih tinggi dari "
                f"versi aplikasi saat ini ({versi_saat_ini})."
            )
        if v_ini < v_min:
            raise UpdateError(
                f"Paket memerlukan aplikasi versi minimal {manifest['versi_minimum']}; "
                f"versi terpasang {versi_saat_ini}. Perbarui bertahap."
            )

        try:
            skema_tujuan = int(manifest.get("skema_db"))
        except (TypeError, ValueError):
            raise UpdateError("skema_db pada manifest tidak sah.")
        if skema_tujuan < int(skema_saat_ini):
            raise UpdateError(
                f"Skema database paket ({skema_tujuan}) lebih lama dari skema "
                f"terpasang ({skema_saat_ini}); penurunan versi tidak didukung."
            )

        daftar_file = manifest.get("file")
        if not isinstance(daftar_file, list) or not daftar_file:
            raise UpdateError("Daftar berkas pada manifest kosong/tidak sah.")

        isi_zip = {
            zi.filename.replace("\\", "/"): zi
            for zi in info_zip
            if not zi.is_dir()
        }
        terpakai: set[str] = set()
        file_valid: list[dict] = []
        for entri in daftar_file:
            if not isinstance(entri, dict):
                raise UpdateError("Entri berkas manifest tidak sah.")
            path = str(entri.get("path") or "").replace("\\", "/")
            if not path_diizinkan(path):
                raise UpdateError(f"Berkas tidak diizinkan oleh sistem update: {path}")
            if path in terpakai:
                raise UpdateError(f"Berkas ganda pada manifest: {path}")
            terpakai.add(path)
            zi = isi_zip.get(path)
            if zi is None:
                raise UpdateError(f"Berkas '{path}' dinyatakan di manifest tetapi tidak ada di paket.")
            data = zf.read(zi)
            hash_asli = sha256_bytes(data)
            hash_manifest = str(entri.get("sha256") or "").lower()
            if hash_asli != hash_manifest:
                raise UpdateError(f"Checksum berkas '{path}' tidak cocok (paket rusak/diubah).")
            ukuran = int(entri.get("ukuran") or len(data))
            if ukuran != len(data):
                raise UpdateError(f"Ukuran berkas '{path}' tidak cocok dengan manifest.")
            file_valid.append({"path": path, "sha256": hash_asli, "ukuran": len(data)})

        # Tolak berkas tak dikenal agar isi paket tidak diselundupkan.
        for nama in isi_zip:
            if nama == nama_manifest or nama in terpakai:
                continue
            raise UpdateError(f"Berkas tidak dikenal di dalam paket: {nama}")

        checksum_manifest = str(manifest.get("checksum_isi") or "")
        if checksum_manifest and checksum_manifest != checksum_isi(manifest):
            raise UpdateError("Checksum manifest tidak cocok (manifest diubah).")

        return {
            "valid": True,
            "versi": str(manifest["versi"]),
            "versi_minimum": str(manifest["versi_minimum"]),
            "tanggal_rilis": str(manifest.get("tanggal_rilis") or ""),
            "changelog": str(manifest.get("changelog") or ""),
            "skema_db": skema_tujuan,
            "jumlah_file": len(file_valid),
            "ukuran_total": sum(f["ukuran"] for f in file_valid),
            "sha256_paket": sha256_bytes(zip_bytes),
            "file": file_valid,
            "manifest": manifest,
        }


# --------------------------------------------------------------- staging ---
def siapkan_staging(zip_bytes: bytes, info: dict, update_dir: str | None = None) -> str:
    """Ekstrak paket yang sudah divalidasi ke folder staging aman."""
    akar = update_dir or UPDATE_DIR
    token = secrets.token_hex(16)
    folder = os.path.join(akar, "staging", token)
    if os.path.exists(folder):
        raise UpdateError("Token staging bentrok; ulangi validasi.")
    os.makedirs(os.path.join(folder, "paket"), exist_ok=True)
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            for entri in info["file"]:
                path = entri["path"]
                data = zf.read(path)
                if sha256_bytes(data) != entri["sha256"]:
                    raise UpdateError(f"Checksum berubah saat staging: {path}")
                _tulis_atomik(os.path.join(folder, "paket", *path.split("/")), data)
        with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(info["manifest"], f, ensure_ascii=False, indent=2)
        with open(os.path.join(folder, "info.json"), "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in info.items() if k != "manifest"},
                      f, ensure_ascii=False, indent=2)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return token


def baca_staging(token: str, update_dir: str | None = None) -> tuple[dict, str]:
    if not TOKEN_POLA.match(str(token or "")):
        raise UpdateError("Token paket tidak sah.")
    akar = update_dir or UPDATE_DIR
    folder = os.path.join(akar, "staging", token)
    path_manifest = os.path.join(folder, "manifest.json")
    if not os.path.isfile(path_manifest):
        raise UpdateError("Paket staging tidak ditemukan; ulangi pemeriksaan paket.")
    try:
        with open(path_manifest, encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, json.JSONDecodeError):
        raise UpdateError("Manifest staging rusak; ulangi pemeriksaan paket.")
    return manifest, folder


def verifikasi_staging(
    token: str,
    versi_saat_ini: str,
    skema_saat_ini: int,
    update_dir: str | None = None,
) -> dict:
    """Periksa ulang paket yang sudah di-staging sebelum dipasang."""
    manifest, folder = baca_staging(token, update_dir)
    file_valid = []
    for entri in manifest.get("file", []):
        rel = str(entri.get("path") or "").replace("\\", "/")
        if not path_diizinkan(rel):
            raise UpdateError(f"Berkas tidak diizinkan: {rel}")
        penuh = os.path.join(folder, "paket", *rel.split("/"))
        if not os.path.isfile(penuh):
            raise UpdateError(f"Berkas staging hilang: {rel}")
        if sha256_file(penuh) != str(entri.get("sha256") or "").lower():
            raise UpdateError(f"Checksum berkas staging berubah: {rel}")
        file_valid.append({"path": rel, "sha256": entri.get("sha256"),
                           "ukuran": os.path.getsize(penuh)})
    v_tujuan = _versi_tuple(str(manifest.get("versi")))
    v_min = _versi_tuple(str(manifest.get("versi_minimum")))
    v_ini = _versi_tuple(versi_saat_ini)
    if v_tujuan <= v_ini:
        raise UpdateError("Versi paket tidak lebih baru dari versi terpasang.")
    if v_ini < v_min:
        raise UpdateError(
            f"Paket memerlukan versi minimal {manifest.get('versi_minimum')}."
        )
    skema_tujuan = int(manifest.get("skema_db") or 0)
    if skema_tujuan < int(skema_saat_ini):
        raise UpdateError("Skema paket lebih lama; penurunan versi tidak didukung.")
    return {
        "versi": str(manifest.get("versi")),
        "versi_minimum": str(manifest.get("versi_minimum")),
        "tanggal_rilis": str(manifest.get("tanggal_rilis") or ""),
        "changelog": str(manifest.get("changelog") or ""),
        "skema_db": skema_tujuan,
        "jumlah_file": len(file_valid),
        "ukuran_total": sum(f["ukuran"] for f in file_valid),
        "file": file_valid,
        "manifest": manifest,
        "folder": folder,
    }


def bersihkan_staging(hari: int = 7, update_dir: str | None = None) -> int:
    """Hapus staging lama. Mengembalikan jumlah folder yang dihapus."""
    akar = os.path.join(update_dir or UPDATE_DIR, "staging")
    if not os.path.isdir(akar):
        return 0
    batas = time.time() - hari * 86400
    jumlah = 0
    for nama in os.listdir(akar):
        penuh = os.path.join(akar, nama)
        if not os.path.isdir(penuh):
            continue
        try:
            if os.path.getmtime(penuh) < batas:
                shutil.rmtree(penuh, ignore_errors=True)
                jumlah += 1
        except OSError:
            pass
    return jumlah


# ------------------------------------------------------------- job/updater ---
def cek_ruang(butuh: int, base: str | None = None) -> bool:
    tujuan = base or BASE
    try:
        bebas = shutil.disk_usage(tujuan).free
    except OSError:
        return False
    return bebas >= int(butuh) * 2 + MARGIN_RUANG


def python_updater(base: str | None = None) -> str:
    akar = base or BASE
    for nama in ("python.exe", "pythonw.exe"):
        p = os.path.join(akar, "runtime", nama)
        if os.path.isfile(p):
            return p
    return sys.executable


def buat_job(
    *,
    versi_asal: str,
    versi_tujuan: str,
    skema_tujuan: int,
    token: str,
    riwayat_id: int,
    pid: int,
    port: int,
    db_backup: str,
    base: str | None = None,
    tunggu_detik: float = 3.0,
) -> tuple[str, dict]:
    akar = base or BASE
    folder_update = os.path.join(akar, "data", "update")
    os.makedirs(folder_update, exist_ok=True)
    job_id = f"{int(time.time())}-{secrets.token_hex(4)}"
    job = {
        "id": job_id,
        "riwayat_id": int(riwayat_id),
        "token": token,
        "versi_asal": versi_asal,
        "versi_tujuan": versi_tujuan,
        "skema_tujuan": int(skema_tujuan),
        "pid": int(pid),
        "port": int(port),
        "base": os.path.abspath(akar),
        "staging": os.path.join(folder_update, "staging", token),
        "db_backup": os.path.abspath(db_backup) if db_backup else "",
        "python": python_updater(akar),
        "dibuat": sekarang(),
        "tunggu_detik": float(tunggu_detik),
    }
    path = os.path.join(folder_update, f"job-{job_id}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    return path, job


def jalankan_updater(job_path: str, base: str | None = None) -> int:
    akar = base or BASE
    python = python_updater(akar)
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
    proses = subprocess.Popen(
        [python, os.path.join(akar, "updater.py"), job_path],
        cwd=akar,
        creationflags=flags,
        close_fds=True,
    )
    return proses.pid


def catat_updater_pid(job_path: str, pid: int) -> None:
    """Simpan PID updater agar pemulihan startup tidak bentrok."""
    try:
        with open(job_path, encoding="utf-8") as f:
            job = json.load(f)
        job["updater_pid"] = int(pid)
        sementara = job_path + ".baru"
        with open(sementara, "w", encoding="utf-8") as f:
            json.dump(job, f, ensure_ascii=False, indent=2)
        os.replace(sementara, job_path)
    except (OSError, ValueError, json.JSONDecodeError):
        pass


# ------------------------------------------------------- hasil & riwayat ---
def tulis_hasil(job: dict, status: str, pesan: str = "", **tambahan) -> str:
    folder = os.path.join(job["base"], "data", "update")
    os.makedirs(folder, exist_ok=True)
    hasil = {
        "riwayat_id": job.get("riwayat_id"),
        "versi_asal": job.get("versi_asal"),
        "versi_tujuan": job.get("versi_tujuan"),
        "status": status,
        "pesan": pesan,
        "waktu": sekarang(),
        "backup_db": job.get("db_backup", ""),
    }
    hasil.update(tambahan or {})
    path = os.path.join(folder, f"hasil-{job.get('id')}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(hasil, f, ensure_ascii=False, indent=2)
    return path


def proses_hasil_update(con, update_dir: str | None = None) -> int:
    """Baca berkas hasil dari updater dan perbarui riwayat di database."""
    import store

    akar = update_dir or UPDATE_DIR
    if not os.path.isdir(akar):
        return 0
    jumlah = 0
    for nama in sorted(os.listdir(akar)):
        if not (nama.startswith("hasil-") and nama.endswith(".json")):
            continue
        penuh = os.path.join(akar, nama)
        try:
            with open(penuh, encoding="utf-8") as f:
                hasil = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        rid = hasil.get("riwayat_id")
        try:
            rid = int(rid)
        except (TypeError, ValueError):
            rid = 0
        status = str(hasil.get("status") or "tidak diketahui")
        pesan = str(hasil.get("pesan") or "")
        terpengaruh = 0
        if rid:
            terpengaruh = store.selesai_riwayat_update(
                con, rid, status, pesan,
                backup_program=hasil.get("backup_program"),
            )
        if not rid or not terpengaruh:
            # Baris riwayat hilang (mis. database dipulihkan saat rollback).
            baru = store.mulai_riwayat_update(
                con, hasil.get("versi_asal") or "", hasil.get("versi_tujuan") or "?",
                "", hasil.get("backup_db") or "",
            )
            store.selesai_riwayat_update(
                con, baru, status, pesan,
                backup_program=hasil.get("backup_program"),
            )
        jumlah += 1
        try:
            os.replace(penuh, penuh + ".selesai")
        except OSError:
            pass
    if jumlah:
        con.commit()
    return jumlah


# ------------------------------------------------------ operasi pemasangan ---
def _proses_hidup(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes

    proses_kueri = 0x1000
    masih_aktif = 259
    handle = ctypes.windll.kernel32.OpenProcess(proses_kueri, False, pid)
    if not handle:
        return False
    try:
        kode = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(kode))
        return bool(ok) and kode.value == masih_aktif
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def hentikan_proses(pid: int, timeout: float = 20.0) -> None:
    if not _proses_hidup(pid):
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
            )
        else:
            os.kill(pid, 15)
    except (OSError, subprocess.SubprocessError):
        pass
    batas = time.time() + timeout
    while time.time() < batas:
        if not _proses_hidup(pid):
            return
        time.sleep(0.3)


def cadangkan_program(job: dict) -> str:
    """Zip semua berkas program saat ini sebelum diganti."""
    base = job["base"]
    daftar = [f["path"] for f in baca_staging(job["token"], os.path.join(base, "data", "update"))[0]["file"]]
    folder = os.path.join(base, "data", "backup")
    os.makedirs(folder, exist_ok=True)
    nama = f"program-sebelum-update-{job['versi_asal']}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
    tujuan = os.path.join(folder, nama)
    with zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in daftar:
            penuh = os.path.join(base, *rel.split("/"))
            if os.path.isfile(penuh):
                zf.write(penuh, rel)
    return tujuan


def siapkan_rollback(job: dict) -> str:
    """Salin berkas lama ke folder rollback agar bisa dikembalikan."""
    base = job["base"]
    folder = os.path.join(base, "data", "update", "rollback", job["id"])
    os.makedirs(folder, exist_ok=True)
    manifest, _ = baca_staging(job["token"], os.path.join(base, "data", "update"))
    daftar: dict[str, str] = {}
    for entri in manifest["file"]:
        rel = entri["path"]
        sumber = os.path.join(base, *rel.split("/"))
        tujuan = os.path.join(folder, "file", *rel.split("/"))
        if os.path.isfile(sumber):
            os.makedirs(os.path.dirname(tujuan), exist_ok=True)
            shutil.copy2(sumber, tujuan)
            daftar[rel] = "lama"
        else:
            daftar[rel] = "baru"
    with open(os.path.join(folder, "daftar.json"), "w", encoding="utf-8") as f:
        json.dump(daftar, f, ensure_ascii=False, indent=2)
    # Simpan juga konfigurasi pengguna bila ada (tidak pernah ditimpa).
    for nama in ("pengaturan.json", "settings.json", "config.json"):
        asal = os.path.join(base, "data", nama)
        if os.path.isfile(asal):
            shutil.copy2(asal, os.path.join(folder, nama))
    return folder


def pasang_file(job: dict, kunci: str = "paket") -> list[str]:
    """Pasang berkas dari staging ke folder program secara atomik."""
    base = job["base"]
    update_dir_base = os.path.join(base, "data", "update")
    manifest, folder_staging = baca_staging(job["token"], update_dir_base)
    terpasang = []
    for entri in manifest["file"]:
        rel = entri["path"]
        asal = os.path.join(folder_staging, kunci, *rel.split("/"))
        if not os.path.isfile(asal):
            raise UpdateError(f"Berkas staging hilang: {rel}")
        data = open(asal, "rb").read()
        if sha256_bytes(data) != entri["sha256"]:
            raise UpdateError(f"Checksum berkas staging berubah: {rel}")
        _tulis_atomik(os.path.join(base, *rel.split("/")), data)
        terpasang.append(rel)
    return terpasang


def kembalikan_rollback(job: dict) -> None:
    """Kembalikan berkas program dari folder rollback."""
    base = job["base"]
    folder = os.path.join(base, "data", "update", "rollback", job["id"])
    path_daftar = os.path.join(folder, "daftar.json")
    if not os.path.isfile(path_daftar):
        raise UpdateError("Data rollback tidak ditemukan.")
    with open(path_daftar, encoding="utf-8") as f:
        daftar = json.load(f)
    for rel, status in daftar.items():
        tujuan = os.path.join(base, *rel.split("/"))
        if status == "baru":
            try:
                if os.path.isfile(tujuan):
                    os.remove(tujuan)
            except OSError:
                pass
            continue
        asal = os.path.join(folder, "file", *rel.split("/"))
        if not os.path.isfile(asal):
            continue
        os.makedirs(os.path.dirname(tujuan), exist_ok=True)
        shutil.copy2(asal, tujuan)


def pulihkan_database(job: dict) -> bool:
    """Kembalikan database dari cadangan yang dibuat sebelum update."""
    db = os.path.join(job["base"], "data", "bos.db")
    cadangan = job.get("db_backup") or ""
    if not cadangan or not os.path.isfile(cadangan):
        return False
    for akhiran in ("-wal", "-shm"):
        try:
            os.remove(db + akhiran)
        except OSError:
            pass
    shutil.copy2(cadangan, db)
    return True


def jalankan_migrasi(job: dict, timeout: int = 300) -> tuple[bool, str]:
    base = job["base"]
    python = job.get("python") or python_updater(base)
    try:
        hasil = subprocess.run(
            [python, "-c", "import store; store.init_db(); print('MIGRASI-OK')"],
            cwd=base, capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, "Migrasi database melebihi batas waktu."
    kecuali = (hasil.stdout or "") + (hasil.stderr or "")
    if hasil.returncode != 0 or "MIGRASI-OK" not in (hasil.stdout or ""):
        return False, kecuali.strip()[-2000:] or f"Kode keluar {hasil.returncode}"
    return True, kecuali.strip()[-1000:]


def mulai_aplikasi(job: dict) -> subprocess.Popen:
    base = job["base"]
    pythonw = os.path.join(base, "runtime", "pythonw.exe")
    python = pythonw if os.path.isfile(pythonw) else (job.get("python") or python_updater(base))
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(
        [python, os.path.join(base, "app.py")],
        cwd=base, creationflags=flags, close_fds=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def cek_kesehatan(port: int, versi_target: str, timeout: float = 60.0) -> tuple[bool, dict]:
    import urllib.request

    batas = time.time() + timeout
    while time.time() < batas:
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/kesehatan",
                headers={"X-BOS-API": "1", "Host": f"127.0.0.1:{port}"},
            )
            with urllib.request.urlopen(req, timeout=2) as r:
                data = json.loads(r.read().decode("utf-8"))
            if data.get("ok"):
                return data.get("versi") == versi_target, data
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    return False, {}


def jalankan_update(job: dict, log=print) -> int:
    """Orkestrasi pembaruan oleh ``updater.py``. Mengembalikan kode keluar."""
    base = job["base"]
    log(f"[1/8] Menunggu aplikasi berhenti (PID {job['pid']}) ...")
    time.sleep(max(0.0, float(job.get("tunggu_detik") or 0)))
    hentikan_proses(int(job.get("pid") or 0))
    if _proses_hidup(int(job.get("pid") or 0)):
        pesan = "Aplikasi masih berjalan; pembaruan dibatalkan agar aman."
        tulis_hasil(job, "gagal", pesan)
        log(pesan)
        return 1

    backup_program = ""
    db_dipulihkan = False
    app_baru = None
    try:
        log("[2/8] Mencadangkan berkas program ...")
        backup_program = cadangkan_program(job)
        log(f"      cadangan program: {backup_program}")

        log("[3/8] Menyiapkan rollback ...")
        siapkan_rollback(job)

        log("[4/8] Memasang berkas versi baru ...")
        terpasang = pasang_file(job)
        log(f"      {len(terpasang)} berkas dipasang.")

        log("[5/8] Menjalankan migrasi database ...")
        ok, keluaran = jalankan_migrasi(job)
        if not ok:
            raise UpdateError(f"Migrasi database gagal: {keluaran}")
        log("      migrasi selesai.")

        log("[6/8] Menjalankan aplikasi versi baru ...")
        app_baru = mulai_aplikasi(job)

        log("[7/8] Pemeriksaan kesehatan aplikasi ...")
        sehat, info = cek_kesehatan(
            int(job.get("port") or 8765),
            job["versi_tujuan"],
            timeout=float(job.get("health_timeout") or 60),
        )
        if not sehat:
            raise UpdateError(
                "Aplikasi baru tidak merespons dengan versi yang benar "
                f"(versi terdeteksi: {info.get('versi') or 'tidak merespons'})."
            )

        log("[8/8] Pembaruan berhasil.")
        tulis_hasil(
            job, "berhasil",
            f"Berhasil memperbarui {job['versi_asal']} -> {job['versi_tujuan']}.",
            backup_program=backup_program, rollback=False,
        )
        return 0
    except Exception as e:  # noqa: BLE001
        pesan = str(e) if isinstance(e, UpdateError) else f"Kegagalan tak terduga: {e}"
        log(f"[!] GAGAL: {pesan}")
        log("[rollback] Mengembalikan berkas dan database ...")
        try:
            if app_baru is not None:
                hentikan_proses(int(app_baru.pid or 0), timeout=10)
            kembalikan_rollback(job)
            db_dipulihkan = pulihkan_database(job)
            log("           rollback berkas selesai" + (" + database dipulihkan" if db_dipulihkan else ""))
        except Exception as re:  # noqa: BLE001
            log(f"[rollback] Gagal: {re}")
        try:
            mulai_aplikasi(job)
        except Exception as re:  # noqa: BLE001
            log(f"[rollback] Aplikasi lama gagal dijalankan: {re}")
        tulis_hasil(
            job, "rollback", pesan,
            backup_program=backup_program, rollback=True,
            database_dipulihkan=db_dipulihkan,
        )
        return 2
    finally:
        # Catat juga ke log aplikasi bila database bisa dibuka.
        try:
            job_hasil = os.path.join(base, "data", "update", f"hasil-{job['id']}.json")
            if os.path.isfile(job_hasil):
                with open(job_hasil, encoding="utf-8") as f:
                    hasil = json.load(f)
                import sqlite3
                con = sqlite3.connect(os.path.join(base, "data", "bos.db"), timeout=5)
                try:
                    kursor = con.execute(
                        """UPDATE riwayat_update
                           SET selesai=?, status=?, pesan=?, backup_program=?
                           WHERE id=?""",
                        (hasil.get("waktu"), hasil.get("status"), hasil.get("pesan"),
                         hasil.get("backup_program"), job.get("riwayat_id")),
                    )
                    if not kursor.rowcount:
                        # Database dipulihkan saat rollback: buat baris baru.
                        con.execute(
                            """INSERT INTO riwayat_update
                               (waktu, selesai, versi_asal, versi_tujuan, status,
                                backup_db, backup_program, changelog, pesan)
                               VALUES (?,?,?,?,?,?,?,?,?)""",
                            (job.get("dibuat") or hasil.get("waktu"),
                             hasil.get("waktu"),
                             hasil.get("versi_asal") or "",
                             hasil.get("versi_tujuan") or "",
                             hasil.get("status") or "tidak diketahui",
                             hasil.get("backup_db") or "",
                             hasil.get("backup_program") or "",
                             "", hasil.get("pesan") or ""),
                        )
                    con.commit()
                finally:
                    con.close()
        except Exception:  # noqa: BLE001
            pass
