"""updater.py — proses pembaruan terpisah dari aplikasi utama.

Dijalankan otomatis oleh server (menu Pembaruan Aplikasi) setelah paket
divalidasi dan dicadangkan. Tugasnya:

1. menunggu/menghentikan aplikasi utama,
2. mencadangkan berkas program,
3. menyiapkan rollback,
4. memasang berkas versi baru,
5. menjalankan migrasi database,
6. menjalankan kembali aplikasi,
7. memeriksa kesehatan aplikasi,
8. mencatat hasil (berhasil / rollback).

Jalankan manual (bila perlu):

    runtime\\python.exe updater.py data\\update\\job-<id>.json
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import update_system  # noqa: E402


def _catat_log(base: str, job_id: str, pesan: str) -> None:
    folder = os.path.join(base, "data", "update")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"log-{job_id}.txt")
    baris = f"[{datetime.now().strftime('%H:%M:%S')}] {pesan}"
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(baris + "\n")
    except OSError:
        pass
    print(baris, flush=True)


def main() -> int:
    if len(sys.argv) < 2:
        print("Pemakaian: python updater.py <job.json>")
        return 64
    path_job = os.path.abspath(sys.argv[1])
    try:
        with open(path_job, encoding="utf-8") as f:
            job = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"Job pembaruan tidak dapat dibaca: {e}")
        return 65

    base = job.get("base") or BASE
    job_id = str(job.get("id") or "tanpa-id")

    def log(pesan: str) -> None:
        _catat_log(base, job_id, pesan)

    print("=" * 60, flush=True)
    print("  PEMBARUAN APLIKASI BOS PKPPS", flush=True)
    print(f"  {job.get('versi_asal')}  ->  {job.get('versi_tujuan')}", flush=True)
    print("  Jangan tutup jendela ini sampai proses selesai.", flush=True)
    print("=" * 60, flush=True)

    try:
        kode = update_system.jalankan_update(job, log=log)
    except Exception as e:  # noqa: BLE001
        log(f"Kesalahan fatal: {e}")
        try:
            update_system.tulis_hasil(job, "gagal", f"Kesalahan fatal: {e}")
        except Exception:  # noqa: BLE001
            pass
        kode = 3

    print("=" * 60, flush=True)
    if kode == 0:
        print("  SELESAI. Aplikasi sudah berjalan dengan versi baru.", flush=True)
    else:
        print("  PEMBARUAN TIDAK BERHASIL. Aplikasi dikembalikan ke versi lama.", flush=True)
        print("  Periksa log di folder data\\update\\ untuk keterangan.", flush=True)
    print("  Jendela ini menutup otomatis dalam 10 detik.", flush=True)
    print("=" * 60, flush=True)
    import time
    time.sleep(10)
    return kode


if __name__ == "__main__":
    raise SystemExit(main())
