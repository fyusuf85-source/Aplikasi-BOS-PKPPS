"""versi.py — sumber tunggal versi aplikasi.

Semua modul (server, pembuat paket, updater) membaca versi dari sini agar
tidak ada angka versi yang tertulis ganda di beberapa tempat.
"""
from __future__ import annotations

NAMA = "Pembukuan BOS PKPPS"
VERSI = "1.2.1"
TANGGAL_RILIS = "2026-12-08"


def versi_tuple(nilai: str | None = None) -> tuple[int, int, int]:
    """Ubah '1.2.3' menjadi (1, 2, 3); lempar ValueError bila tidak sah."""
    import re

    teks = (nilai if nilai is not None else VERSI).strip()
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)$", teks)
    if not m:
        raise ValueError(f"Versi tidak sah: {teks!r} (harus bentuk X.Y.Z)")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))
