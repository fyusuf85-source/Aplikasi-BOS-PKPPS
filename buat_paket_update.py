"""buat_paket_update.py — pembuat paket pembaruan aplikasi BOS PKPPS.

Pemakaian:

    runtime\\python.exe buat_paket_update.py
    runtime\\python.exe buat_paket_update.py --versi 1.2.1 --min 1.1.0
    runtime\\python.exe buat_paket_update.py --changelog "Perbaikan laporan ..."

Hasil (default):
    release/Update_BOS_PKPPS_v<versi>.zip
    release/Update_BOS_PKPPS_v<versi>.zip.sha256

Paket lama tidak ditimpa. Gunakan ``--timpa`` hanya untuk membangun ulang
versi yang sama saat pengujian. Paket hanya berisi berkas program. Folder
``data/``, ``runtime/``, dan berkas pengguna TIDAK PERNAH disertakan.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
KELUARAN_DEFAULT = os.path.join(BASE, "release")
sys.path.insert(0, BASE)

import store  # noqa: E402
import update_system  # noqa: E402
import versi as modul_versi  # noqa: E402

BERKAS_PROGRAM = [
    "app.py",
    "store.py",
    "reports.py",
    "excel_export.py",
    "versi.py",
    "update_system.py",
    "updater.py",
    "buat_paket_update.py",
    "pulihkan_update.py",
    "migrate.py",
    "requirements.txt",
    "jalankan.bat",
    "hentikan.bat",
    "jalankan-tes.bat",
    "buat-runtime.ps1",
    "test_bos.py",
    "test_update.py",
    "README.md",
    "CHANGELOG.md",
    "PANDUAN_PEMASANGAN_DAN_UPDATE.md",
    "docs/AUDIT_SISTEM_PEMBARUAN.md",
]


# Daftar berkas akar yang dikenali sistem update aplikasi versi lama
# (1.2.1-1.6.0). Berkas akar baru di luar daftar ini akan membuat paket
# DITOLAK saat divalidasi aplikasi lama ("Berkas tidak diizinkan oleh sistem
# update"). Berkas baru sebaiknya diletakkan di bawah ``static/`` karena
# semua versi mengizinkan folder itu.
BERKAS_AKAR_LAMA = frozenset({
    "app.py", "store.py", "reports.py", "excel_export.py", "versi.py",
    "update_system.py", "updater.py", "buat_paket_update.py", "migrate.py",
    "pulihkan_update.py",
    "requirements.txt", "jalankan.bat", "hentikan.bat", "jalankan-tes.bat",
    "buat-runtime.ps1", "test_bos.py", "test_update.py",
    "README.md", "CHANGELOG.md", "PANDUAN_PEMASANGAN_DAN_UPDATE.md",
    "docs/AUDIT_SISTEM_PEMBARUAN.md",
})


def _diizinkan_versi_lama(rel: str) -> bool:
    """True bila path dikenal aturan izin aplikasi versi 1.2.1-1.6.0."""
    if rel in BERKAS_AKAR_LAMA:
        return True
    bagian = rel.split("/")
    return len(bagian) >= 2 and bagian[0] == "static" and len(bagian) <= 4


def _changelog_dari_file(versi: str) -> str | None:
    path = os.path.join(BASE, "CHANGELOG.md")
    if not os.path.isfile(path):
        return None
    try:
        teks = open(path, encoding="utf-8").read()
    except OSError:
        return None
    pola = re.compile(
        rf"^##\s*\[{re.escape(versi)}\][^\n]*\n(.*?)(?=^##\s*\[|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    m = pola.search(teks)
    if not m:
        return None
    isi = m.group(1).strip()
    isi = re.sub(r"\n---\s*$", "", isi).strip()
    return isi or None


def _kumpulkan_berkas() -> list[str]:
    hasil = []
    for nama in BERKAS_PROGRAM:
        if os.path.isfile(os.path.join(BASE, nama)):
            hasil.append(nama)
    folder_statis = os.path.join(BASE, "static")
    if os.path.isdir(folder_statis):
        for akar, dirs, files in os.walk(folder_statis):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for nama in sorted(files):
                if nama.endswith((".pyc", ".pyo")):
                    continue
                penuh = os.path.join(akar, nama)
                rel = os.path.relpath(penuh, BASE).replace("\\", "/")
                if update_system.path_diizinkan(rel):
                    hasil.append(rel)
    return sorted(set(hasil))


def buat_paket(keluaran: str, min_versi: str, changelog: str | None,
               tanggal: str | None, timpa: bool = False) -> tuple[str, dict]:
    v = modul_versi.VERSI
    if modul_versi.versi_tuple(min_versi) >= modul_versi.versi_tuple(v):
        raise SystemExit(
            f"Versi minimum ({min_versi}) harus lebih rendah dari versi paket ({v})."
        )

    daftar = _kumpulkan_berkas()
    if not daftar:
        raise SystemExit("Tidak ada berkas program yang bisa dipaketkan.")

    asing = [rel for rel in daftar if not _diizinkan_versi_lama(rel)]
    if asing:
        raise SystemExit(
            "Berkas berikut tidak dikenali sistem update aplikasi lama "
            "(1.2.1-1.6.0): " + ", ".join(asing) + "\n"
            "Paket akan ditolak saat dipasang di aplikasi lama. Letakkan "
            "berkas baru di bawah static/ atau tambahkan ke BERKAS_AKAR_LAMA."
        )

    file_manifest = []
    for rel in daftar:
        penuh = os.path.join(BASE, *rel.split("/"))
        file_manifest.append({
            "path": rel,
            "sha256": update_system.sha256_file(penuh),
            "ukuran": os.path.getsize(penuh),
        })

    isi_changelog = changelog or _changelog_dari_file(v) or f"Pembaruan versi {v}."
    manifest = {
        "format": 1,
        "aplikasi": "bos-pkpps",
        "versi": v,
        "versi_minimum": min_versi,
        "tanggal_rilis": tanggal or modul_versi.TANGGAL_RILIS,
        "changelog": isi_changelog,
        "skema_db": store.SKEMA_SAAT_INI,
        "file": file_manifest,
    }
    manifest["checksum_isi"] = update_system.checksum_isi(manifest)

    os.makedirs(keluaran, exist_ok=True)
    nama_paket = f"Update_BOS_PKPPS_v{v}.zip"
    path_paket = os.path.join(keluaran, nama_paket)
    if os.path.exists(path_paket) and not timpa:
        raise SystemExit(
            f"Paket sudah ada: {path_paket}\n"
            "Paket lama tidak ditimpa. Naikkan versi atau gunakan --timpa "
            "hanya untuk rebuild versi yang sama saat pengujian."
        )
    with zipfile.ZipFile(path_paket, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json",
                    json.dumps(manifest, ensure_ascii=False, indent=2))
        for rel in daftar:
            zf.write(os.path.join(BASE, *rel.split("/")), rel)

    data = open(path_paket, "rb").read()
    info = update_system.validasi_paket(data, min_versi, 0)
    hash_paket = update_system.sha256_bytes(data)
    with open(path_paket + ".sha256", "w", encoding="utf-8") as f:
        f.write(f"{hash_paket}  {nama_paket}\n")

    print("Paket pembaruan dibuat:")
    print(f"  Berkas   : {path_paket}")
    print(f"  SHA-256  : {hash_paket}")
    print(f"  Versi    : {v} (minimum {min_versi})")
    print(f"  Skema DB : {manifest['skema_db']}")
    print(f"  Isi      : {len(daftar)} berkas, {info['ukuran_total']} byte")
    print(f"  Changelog: {isi_changelog.splitlines()[0][:100]}")
    print()
    print("Salin file .zip (dan .sha256 bila perlu) ke komputer tujuan,")
    print("lalu pasang melalui menu Pengaturan -> Pembaruan Aplikasi.")
    return path_paket, manifest


def main() -> int:
    p = argparse.ArgumentParser(description="Buat paket pembaruan BOS PKPPS.")
    p.add_argument("--versi", help="versi paket (harus sama dengan versi.py)")
    p.add_argument("--min", default="1.1.0", help="versi aplikasi minimum (default 1.1.0)")
    p.add_argument("--changelog", help="teks changelog (default dari CHANGELOG.md)")
    p.add_argument("--tanggal", help="tanggal rilis YYYY-MM-DD (default dari versi.py)")
    p.add_argument("--keluaran", default=KELUARAN_DEFAULT,
                   help="folder hasil (default: release/)")
    p.add_argument("--timpa", action="store_true",
                   help="timpa paket versi yang sama (hanya untuk pengujian)")
    args = p.parse_args()

    if args.versi and args.versi != modul_versi.VERSI:
        print(f"Versi sumber ({modul_versi.VERSI}) berbeda dengan --versi ({args.versi}).")
        print("Perbarui versi.py terlebih dahulu agar versi aplikasi konsisten.")
        return 2

    buat_paket(args.keluaran, args.min, args.changelog, args.tanggal, args.timpa)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
