"""pulihkan_update.py — pemulihan otomatis bila pembaruan terhenti.

Dijalankan oleh ``jalankan.bat`` **sebelum** ``app.py``. Bila menemukan job
pembaruan yang belum menghasilkan status (mis. listrik mati atau jendela
updater ditutup paksa), skrip ini:

- memeriksa apakah semua berkas target sudah terpasang lengkap;
- bila lengkap, menjalankan migrasi database dan mencatat hasil;
- bila belum lengkap, mengembalikan berkas program dan database dari
  cadangan rollback;
- mencatat hasilnya ke riwayat pembaruan.

Tanpa job tertunda, skrip tidak melakukan apa pun.
"""
from __future__ import annotations

import json
import os
import socket
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import store  # noqa: E402
import update_system  # noqa: E402


def _port_terpakai(port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.4)
    try:
        return s.connect_ex(("127.0.0.1", int(port))) == 0
    except OSError:
        return False
    finally:
        s.close()


def _baca_json(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _ada_updater_hidup(folder: str) -> bool:
    if not os.path.isdir(folder):
        return False
    for nama in os.listdir(folder):
        if not (nama.startswith("job-") and nama.endswith(".json")):
            continue
        job = _baca_json(os.path.join(folder, nama)) or {}
        pid = int(job.get("updater_pid") or 0)
        if pid and update_system._proses_hidup(pid):
            return True
    return False


def _cocok_target(base: str, job: dict) -> bool:
    """True bila semua berkas di manifest sudah terpasang dengan hash benar."""
    try:
        manifest, _ = update_system.baca_staging(
            str(job.get("token") or ""), os.path.join(base, "data", "update")
        )
    except Exception:  # noqa: BLE001
        return False
    daftar = manifest.get("file") or []
    if not daftar:
        return False
    for entri in daftar:
        rel = str(entri.get("path") or "").replace("\\", "/")
        penuh = os.path.join(base, *rel.split("/"))
        if not os.path.isfile(penuh):
            return False
        if update_system.sha256_file(penuh) != str(entri.get("sha256") or "").lower():
            return False
    return True


def _perbarui_riwayat(base: str, update_dir: str) -> None:
    asli = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    try:
        store.DATA_DIR = os.path.join(base, "data")
        store.DB_PATH = os.path.join(store.DATA_DIR, "bos.db")
        store.BACKUP_DIR = os.path.join(store.DATA_DIR, "backup")
        store.init_db()
        con = store.koneksi()
        try:
            update_system.proses_hasil_update(con, update_dir)
        finally:
            con.close()
    except Exception as e:  # noqa: BLE001
        print(f"  [peringatan] riwayat pembaruan tidak dapat diperbarui: {e}")
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = asli


def pulihkan(base: str = BASE, port: int | None = None) -> list[str]:
    """Periksa job yang belum selesai dan pulihkan. Mengembalikan tindakan."""
    base = os.path.abspath(base)
    port = int(port if port is not None else os.environ.get("BOS_PORT", "8765"))
    folder = os.path.join(base, "data", "update")
    if not os.path.isdir(folder):
        return []
    # Jangan menyentuh apa pun bila aplikasi/updater masih berjalan.
    if _port_terpakai(port):
        return []
    if _ada_updater_hidup(folder):
        return []

    tindakan: list[str] = []
    for nama in sorted(os.listdir(folder)):
        if not (nama.startswith("job-") and nama.endswith(".json")):
            continue
        path = os.path.join(folder, nama)
        job = _baca_json(path)
        if not job or not job.get("id"):
            continue
        if os.path.isfile(os.path.join(folder, f"hasil-{job['id']}.json")):
            continue
        pid = int(job.get("updater_pid") or 0)
        if pid and update_system._proses_hidup(pid):
            continue

        lengkap = _cocok_target(base, job)
        daftar_rollback = os.path.join(
            folder, "rollback", str(job["id"]), "daftar.json"
        )
        if lengkap:
            ok, keluaran = update_system.jalankan_migrasi(job)
            pesan = (
                "Pemasangan sudah lengkap; hasil dicatat saat menjalankan aplikasi."
                if ok
                else f"Pemasangan lengkap, tetapi migrasi database gagal: {keluaran}"
            )
            update_system.tulis_hasil(job, "berhasil" if ok else "gagal", pesan)
            tindakan.append(
                f"{job['id']}: berkas lengkap, status "
                f"{'berhasil' if ok else 'gagal'}"
            )
        elif os.path.isfile(daftar_rollback):
            try:
                update_system.kembalikan_rollback(job)
                db_ok = update_system.pulihkan_database(job)
                pesan = (
                    "Proses pembaruan terhenti; berkas program dan database "
                    "dikembalikan ke kondisi sebelum pembaruan."
                )
                update_system.tulis_hasil(
                    job, "rollback", pesan,
                    rollback=True, database_dipulihkan=db_ok,
                )
                tindakan.append(
                    f"{job['id']}: rollback berkas"
                    + (" + database" if db_ok else "")
                )
            except Exception as e:  # noqa: BLE001
                update_system.tulis_hasil(
                    job, "gagal", f"Pemulihan otomatis gagal: {e}"
                )
                tindakan.append(f"{job['id']}: gagal dipulihkan ({e})")
        else:
            pesan = (
                "Proses pembaruan terhenti sebelum pemasangan; "
                "tidak ada berkas program yang diubah."
            )
            update_system.tulis_hasil(job, "gagal", pesan)
            tindakan.append(f"{job['id']}: dibatalkan sebelum pemasangan")

        try:
            os.replace(path, path + ".selesai")
        except OSError:
            pass

    if tindakan:
        _perbarui_riwayat(base, folder)
    return tindakan


def main() -> int:
    folder = os.path.join(BASE, "data", "update")
    port = int(os.environ.get("BOS_PORT", "8765"))
    if not _port_terpakai(port) and _ada_updater_hidup(folder):
        print("  Pembaruan aplikasi sedang berjalan.")
        print("  Tunggu sampai jendela PEMBARUAN APLIKASI selesai.")
        return 75
    tindakan = pulihkan()
    if tindakan:
        print("Pemulihan pembaruan yang terhenti:")
        for baris in tindakan:
            print("  -", baris)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
