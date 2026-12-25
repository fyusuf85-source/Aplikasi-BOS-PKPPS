"""
app.py — Server web lokal aplikasi pembukuan BOS PKPPS.

Jalankan:  python app.py
Buka     :  http://127.0.0.1:8765

Hanya memakai pustaka standar Python + openpyxl (untuk ekspor Excel).
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import store
import update_system
import versi

BASE = store.BASE
STATIC = os.path.join(BASE, "static")
PORT = int(os.environ.get("BOS_PORT", "8765"))

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

# --- proteksi request lokal -------------------------------------------------
# Server hanya untuk 127.0.0.1/localhost. Header Host diperiksa agar domain
# asing (DNS rebinding) tidak bisa membaca API. Header X-BOS-API mewajibkan
# preflight untuk request lintas situs sehingga form/fetch sederhana ditolak.
API_HEADER = "X-BOS-API"
API_HEADER_VALUE = "1"
MAX_BODY = 25 * 1024 * 1024  # 25 MB; cukup untuk lampiran base64 maks. 10 MB
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
ALLOWED_ORIGINS = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}

# Penghitung penulisan data yang sedang berlangsung. Pembaruan aplikasi
# menolak berjalan bila masih ada penyimpanan data aktif.
_AKTIF_TULIS = 0
_KUNCI_TULIS = threading.Lock()
_UPDATE_DIMULAI = False
_PINDAH_DIMULAI = False


class Api(Exception):
    def __init__(self, pesan: str, kode: int = 400, data: dict | None = None):
        self.pesan = pesan
        self.kode = kode
        self.data = data or {}


def _host_diizinkan(host: str | None) -> bool:
    return bool(host) and host.strip().lower() in ALLOWED_HOSTS


def _origin_diizinkan(origin: str | None) -> bool:
    """Origin kosong diperbolehkan (request same-origin lama), origin asing tidak."""
    if not origin:
        return True
    return origin.strip().lower() in ALLOWED_ORIGINS


def _api_header_valid(nilai: str | None) -> bool:
    return (nilai or "").strip() == API_HEADER_VALUE


def _cek_ukuran_body(n) -> int:
    """Validasi Content-Length. Angka tidak sah atau terlalu besar ditolak."""
    try:
        panjang = int(n or 0)
    except (TypeError, ValueError):
        raise Api("Content-Length tidak sah", 400)
    if panjang < 0:
        raise Api("Content-Length tidak sah", 400)
    if panjang > MAX_BODY:
        raise Api("Permintaan terlalu besar", 413)
    return panjang


def _q(query: dict[str, list[str]], nama: str, default=None):
    v = query.get(nama)
    if not v:
        return default
    return v[0]


def _int(query, nama, default=None):
    v = _q(query, nama)
    try:
        return int(v) if v not in (None, "") else default
    except ValueError:
        return default


# --------------------------------------------------- deteksi folder cloud ---
# Pencocokan segmen path (bukan substring) supaya folder biasa seperti
# "NotOneDrive" atau "MEGA-data" tidak dianggap lokasi sinkronisasi.
_POLA_CLOUD = (
    ("OneDrive", re.compile(r"^onedrive(?: - .+| \([^)]*\)| for business)?$")),
    ("Google Drive", re.compile(r"^google[\s_-]?drive(?: \([^)]*\))?$")),
    ("MEGA", re.compile(r"^mega(?:sync)?(?: - .+| \([^)]*\))?$")),
    ("Dropbox", re.compile(r"^dropbox(?: \([^)]*\))?$")),
)


def deteksi_folder_cloud(path: str) -> dict:
    """Deteksi nama penyedia sinkronisasi cloud dari segmen path."""
    penyedia: list[str] = []
    segmen_cocok: list[str] = []
    for segmen in re.split(r"[\\/]+", str(path or "")):
        nama = segmen.strip()
        if not nama:
            continue
        kecil = nama.lower()
        for penyedia_nama, pola in _POLA_CLOUD:
            if pola.match(kecil):
                if penyedia_nama not in penyedia:
                    penyedia.append(penyedia_nama)
                segmen_cocok.append(nama)
                break
    return {
        "terdeteksi": bool(penyedia),
        "penyedia": penyedia,
        "segmen": segmen_cocok,
    }


def saran_lokasi_lokal() -> str:
    """Usulan folder lokal yang tidak berada di path sinkronisasi cloud."""
    kandidat = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        kandidat.append(os.path.join(local_app_data, "BOS-PKPPS"))
    if os.name == "nt":
        kandidat.append("C:\\BOS-PKPPS")
    else:
        kandidat.append(os.path.join(os.path.expanduser("~"), "BOS-PKPPS"))
    for path in kandidat:
        if not deteksi_folder_cloud(path)["terdeteksi"]:
            return path
    return kandidat[-1]


def status_folder_cloud() -> dict:
    lokasi = []
    penyedia: list[str] = []
    for jenis, path in (
        ("program", store.BASE),
        ("data", store.DATA_DIR),
        ("backup", store.BACKUP_DIR),
    ):
        hasil = deteksi_folder_cloud(path)
        if not hasil["terdeteksi"]:
            continue
        lokasi.append({
            "jenis": jenis,
            "path": path,
            "penyedia": hasil["penyedia"],
        })
        for nama in hasil["penyedia"]:
            if nama not in penyedia:
                penyedia.append(nama)
    return {
        "terdeteksi": bool(lokasi),
        "penyedia": penyedia,
        "lokasi": lokasi,
        "folder_program": store.BASE,
        "folder_data": store.DATA_DIR,
        "saran_lokasi": saran_lokasi_lokal(),
    }


# ----------------------------------------------------------------- rute API ---
def api_bootstrap(con, q, body):
    lembaga = store.ambil_lembaga(con)
    tahun = _int(q, "tahun") or int(lembaga.get("tahun") or 0) or None
    tahun_saldo = tahun or int(lembaga.get("tahun") or 0) or None
    r = store.ringkasan(con, tahun)
    return {
        "lembaga": lembaga,
        "tahap": store.daftar_tahap(con),
        "sumber": store.daftar_sumber(con),
        "ringkasan": r,
        "rekap_tahap": store.rekap_per_tahap(con, tahun),
        "rekap_kategori": store.rekap_per_kategori(con, tahun),
        "pajak": store.pajak_terutang(con, tahun),
        "rekanan": store.daftar_rekanan(con),
        "tarif_pajak": store.tarif_pajak(con),
        "kategori": store.NAMA_KATEGORI,
        "saldo_awal": store.ambil_saldo_awal(con, tahun_saldo) if tahun_saldo else None,
        "tahun_terkunci": store.tahun_terkunci(con, tahun),
        "tahun": sorted({t["tanggal"][:4] for t in store.daftar_transaksi(con) if t["tanggal"]}),
        "tahun_tersedia": store.daftar_tahun(con),
        "versi": versi.VERSI,
        "folder_cloud": status_folder_cloud(),
        "kesiapan_lpj": store.kesiapan_lpj(con, tahun, _q(q, "semester") or None),
    }


def api_ringkasan(con, q, body):
    tahun = _int(q, "tahun")
    if not tahun:
        tahun = int(store.ambil_lembaga(con).get("tahun") or 0) or None
    return {
        "ringkasan": store.ringkasan(con, tahun),
        "rekap_tahap": store.rekap_per_tahap(con, tahun),
        "rekap_kategori": store.rekap_per_kategori(con, tahun, _int(q, "tahap_id")),
        "pajak": store.pajak_terutang(con, tahun),
        "saldo_awal": store.ambil_saldo_awal(con, tahun) if tahun else None,
        "tahun_terkunci": store.tahun_terkunci(con, tahun),
        "kesiapan_lpj": store.kesiapan_lpj(
            con, tahun, _q(q, "semester") or None, _int(q, "tahap_id")
        ),
    }


def api_lpj_tenggat(con, q, body):
    tahun = int(
        (body or {}).get("tahun")
        or _int(q, "tahun")
        or store.ambil_lembaga(con).get("tahun")
        or date.today().year
    )
    semester = (body or {}).get("semester") if body else _q(q, "semester")
    tanggal = (body or {}).get("tanggal")
    try:
        store.simpan_tenggat_lpj(con, tahun, semester, tanggal)
    except ValueError as e:
        raise Api(str(e))
    k = store.kesiapan_lpj(con, tahun, store.norm_semester(semester))
    return {
        "ok": True,
        "tahun": tahun,
        "semester": k["semester"],
        "tenggat": k["tenggat"],
        "status_tenggat": k["status_tenggat"],
        "status_tenggat_teks": k["status_tenggat_teks"],
        "hari_ke_tenggat": k["hari_ke_tenggat"],
    }


def api_rekonsiliasi(con, q, body, bagian, metode):
    bagian = [str(b) for b in (bagian or []) if str(b)]
    sub = bagian[1] if len(bagian) > 1 else ""
    if metode == "GET":
        if not sub:
            return {"daftar": store.daftar_rekonsiliasi(con, _int(q, "tahun"))}
        try:
            sid = int(sub)
        except ValueError:
            raise Api("ID sesi rekonsiliasi tidak sah")
        try:
            return store.ambil_rekonsiliasi(con, sid)
        except ValueError as e:
            raise Api(str(e), 404)
    if metode == "POST":
        if not isinstance(body, dict):
            raise Api("Body JSON rekonsiliasi wajib berupa objek")
        if sub == "pratinjau":
            try:
                return store.pratinjau_rekonsiliasi(
                    body.get("nama_berkas"), body.get("data"),
                    body.get("pemetaan"), body.get("baris_header"),
                    body.get("tahun"),
                )
            except ValueError as e:
                raise Api(str(e))
        if sub == "pasangan":
            try:
                pasangan = store.tambah_pasangan_manual(
                    con, body.get("sesi_id"), body.get("baris_id"),
                    body.get("transaksi_id"), body.get("catatan") or "",
                )
            except ValueError as e:
                raise Api(str(e))
            return {
                "ok": True, "pasangan": pasangan,
                **store.ambil_rekonsiliasi(con, pasangan["sesi_id"]),
            }
        if sub == "selisih":
            try:
                selisih = store.setuju_selisih(con, body)
            except ValueError as e:
                raise Api(str(e))
            return {
                "ok": True, "selisih": selisih,
                **store.ambil_rekonsiliasi(con, selisih["sesi_id"]),
            }
        if not sub:
            try:
                sid = store.simpan_rekonsiliasi(con, body)
            except ValueError as e:
                raise Api(str(e))
            return {"ok": True, "id": sid, **store.ambil_rekonsiliasi(con, sid)}
        raise Api(f"Rute /api/rekonsiliasi/{sub} tidak dikenal", 404)
    raise Api("Metode tidak didukung untuk rekonsiliasi", 405)


def _validasi_keras(con, body, tid=None):
    """Tolak penyimpanan bila ada kesalahan fatal, bukan hanya peringatan.

    Validasi di layar hanya saran; server tetap harus menolak data yang
    melanggar aturan dasar supaya database tidak bisa diisi lewat jalan lain.
    """
    masalah = store.cek_validasi(con, body, tid)
    fatal = [m["pesan"] for m in masalah if m.get("level") == "error"]
    if fatal:
        raise Api("Data belum lengkap: " + " ".join(fatal), 422,
                  {"masalah": masalah})


def api_transaksi(con, q, body, tid=None, metode="GET"):
    if metode == "GET":
        if tid:
            d = store.ambil_transaksi(con, int(tid))
            if not d:
                raise Api("Transaksi tidak ditemukan", 404)
            return d
        tahun = _int(q, "tahun")
        data = store.daftar_transaksi(con, tahun)
        bulan = _q(q, "bulan")
        if bulan:
            data = [t for t in data if t["tanggal"][5:7] == f"{int(bulan):02d}"]
        tahap = _int(q, "tahap_id")
        if tahap:
            data = [t for t in data if t.get("tahap_id") == tahap]
        sumber = _int(q, "sumber_id")
        if sumber:
            data = [t for t in data if t.get("sumber_id") == sumber]
        kode = _q(q, "kode")
        if kode:
            data = [t for t in data if (t.get("kode") or "").startswith(kode)]
        cari = (_q(q, "q") or "").lower()
        if cari:
            data = [
                t for t in data
                if cari in (t.get("uraian") or "").lower()
                or cari in (t.get("no_bukti") or "").lower()
                or cari in (t.get("penerima") or "").lower()
                or cari in (t.get("nama_rekening") or "").lower()
            ]
        return data

    if metode == "POST":
        paksa = bool(body.pop("paksa_ganda", False))
        if not paksa:
            dup = store.cari_duplikat(con, body)
            if dup:
                raise Api(
                    "Transaksi serupa sudah ada. Periksa daftar berikut sebelum menyimpan.",
                    409,
                    {"duplikat": dup},
                )
        _validasi_keras(con, body)
        try:
            return {"id": store.simpan_transaksi(con, body)}
        except ValueError as e:
            raise Api(str(e))
    if metode == "PUT":
        if not tid:
            raise Api("ID transaksi wajib ada")
        if not store.ambil_transaksi(con, int(tid)):
            raise Api("Transaksi tidak ditemukan", 404)
        paksa = bool(body.pop("paksa_ganda", False))
        if not paksa:
            dup = store.cari_duplikat(con, body, int(tid))
            if dup:
                raise Api(
                    "Transaksi serupa sudah ada. Periksa daftar berikut sebelum menyimpan.",
                    409,
                    {"duplikat": dup},
                )
        _validasi_keras(con, body, int(tid))
        try:
            return {"id": store.simpan_transaksi(con, body, int(tid))}
        except ValueError as e:
            raise Api(str(e))
    if metode == "DELETE":
        if not tid:
            raise Api("ID transaksi wajib ada")
        try:
            store.hapus_transaksi(con, int(tid))
        except ValueError as e:
            raise Api(str(e))
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_nomor(con, q, body):
    ke = _q(q, "ke") or "Belanja"
    if ke == "Pajak":
        # Transaksi setor pajak tidak memakai nomor bukti (mengikuti BKU).
        return {"no_bukti": ""}
    return {"no_bukti": store.nomor_bukti_berikut(con, ke)}


def api_validasi(con, q, body):
    d = body or {}
    tid = d.get("id")
    return {"masalah": store.cek_validasi(con, d, int(tid) if tid else None)}


def api_anggaran(con, q, body):
    tahun = _int(q, "tahun")
    tahap_id = _int(q, "tahap_id")
    pohon = store.pohon_anggaran(con, tahun)
    if tahap_id:
        # hitung ulang khusus satu tahap
        pagu = [p for p in store.daftar_pagu(con) if p["tahap_id"] == tahap_id]
        rea = store.realisasi_per_rekening(con, tahun)
        per_kode: dict[str, tuple[float, float]] = {}
        for p in pagu:
            a, r = per_kode.get(p["kode"], (0.0, 0.0))
            per_kode[p["kode"]] = (a + float(p["jumlah"] or 0), r)
        for (kode, th, _s), v in rea.items():
            if th != tahap_id:
                continue
            a, r = per_kode.get(kode, (0.0, 0.0))
            per_kode[kode] = (a, r + v)
        anak = {}
        for kode in [p["kode"] for p in store.daftar_rekening(con)]:
            anak[kode] = [k for k in per_kode if k != kode and k.startswith(kode.rstrip(".") + ".")]
        for baris in pohon:
            if baris["jenis"] == "kelompok":
                a = sum(per_kode.get(k, (0.0, 0.0))[0] for k in anak[baris["kode"]])
                r = sum(per_kode.get(k, (0.0, 0.0))[1] for k in anak[baris["kode"]])
            else:
                a, r = per_kode.get(baris["kode"], (0.0, 0.0))
            baris["anggaran"], baris["realisasi"], baris["sisa"] = a, r, a - r
            baris["persen"] = (r / a) if a else 0
    return pohon


def api_rekening(con, q, body, metode="GET"):
    if metode == "GET":
        return store.daftar_rekening(con)
    if metode == "POST":
        if not isinstance(body, (dict, list)):
            raise Api("Format data rekening tidak sah")
        if isinstance(body, list) and not body:
            raise Api("Daftar rekening kosong.")
        daftar = body if isinstance(body, list) else [body]
        if len(daftar) == 1 and not isinstance(body, list):
            b = daftar[0]
            kode = str(b.get("kode") or "").strip()
            if not kode:
                raise Api("Kode rekening wajib diisi")
            urut = b.get("urut")
            if urut is None:
                urut = con.execute("SELECT COALESCE(MAX(urut),0)+1 FROM rekening").fetchone()[0]
            con.execute(
                """INSERT INTO rekening (kode, nama, urut) VALUES (?,?,?)
                   ON CONFLICT (kode) DO UPDATE SET nama=excluded.nama, urut=excluded.urut""",
                (kode, str(b.get("nama") or "").strip(), int(urut)),
            )
            store.catat(con, "rekening", f"Simpan rekening {kode}")
            con.commit()
            return {"ok": True, "kode": kode}
        if not all(isinstance(x, dict) for x in daftar):
            raise Api("Format baris rekening tidak sah")
        masalah = store.validasi_impor_rekening(con, daftar)
        if masalah["duplikat"]:
            raise Api(
                "Kode rekening ganda: " + ", ".join(masalah["duplikat"]),
                400, {"masalah": masalah},
            )
        if masalah["kosong"]:
            raise Api(
                f"Ada {masalah['kosong']} baris tanpa kode rekening.",
                400, {"masalah": masalah},
            )
        if masalah["terpakai"]:
            rinci = ", ".join(
                f"{x['kode']} ({x['transaksi']} transaksi, {x['pagu']} pagu)"
                for x in masalah["terpakai"]
            )
            raise Api(
                "Impor dibatalkan. Kode berikut masih dipakai dan wajib "
                "disertakan: " + rinci,
                409, {"masalah": masalah},
            )
        store.simpan_rekening(con, daftar)
        return {"ok": True, "jumlah": len(daftar)}
    if metode == "DELETE":
        kode = _q(q, "kode") or (body or {}).get("kode")
        if not kode:
            raise Api("Kode rekening wajib diisi")
        pakai = con.execute("SELECT COUNT(*) FROM transaksi WHERE kode=?", (kode,)).fetchone()[0]
        pagu = con.execute("SELECT COUNT(*) FROM pagu WHERE kode=?", (kode,)).fetchone()[0]
        if pakai or pagu:
            # Penghapusan paksa harus disengaja: paksa=1 + konfirmasi=hapus,
            # dan selalu membuat cadangan pengaman lebih dulu.
            if _q(q, "paksa") != "1" or _q(q, "konfirmasi") != "hapus":
                raise Api(
                    f"Rekening {kode} masih dipakai ({pakai} transaksi, {pagu} pagu). "
                    "Kirim paksa=1&konfirmasi=hapus untuk menghapus paksa beserta datanya."
                )
            tahun_terkunci = sorted({
                int(r["th"]) for r in con.execute(
                    "SELECT DISTINCT substr(tanggal,1,4) AS th FROM transaksi WHERE kode=?",
                    (kode,))
                if str(r["th"] or "").isdigit()
                and store.tahun_terkunci(con, int(r["th"]))
            })
            if tahun_terkunci:
                daftar = ", ".join(str(t) for t in tahun_terkunci)
                raise Api(f"Rekening {kode} dipakai transaksi tahun terkunci "
                          f"({daftar}). Buka kunci terlebih dahulu.")
            store.backup_db("sebelum-hapus")
            con.execute(
                "DELETE FROM aset WHERE transaksi_id IN "
                "(SELECT id FROM transaksi WHERE kode=?)", (kode,))
            con.execute("DELETE FROM transaksi WHERE kode=?", (kode,))
            con.execute("DELETE FROM pagu WHERE kode=?", (kode,))
            con.execute("DELETE FROM rekening WHERE kode=?", (kode,))
            store.catat(con, "rekening",
                        f"Hapus paksa rekening {kode}: {pakai} transaksi, {pagu} pagu")
            con.commit()
            return {"ok": True, "dipaksa": True, "transaksi": pakai, "pagu": pagu}
        con.execute("DELETE FROM rekening WHERE kode=?", (kode,))
        store.catat(con, "rekening", f"Hapus rekening {kode}")
        con.commit()
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_rekanan(con, q, body, metode="GET"):
    """Master toko/rekanan: pilih dari daftar, tambah baru dari form transaksi."""
    if metode == "GET":
        return store.daftar_rekanan(con, (_q(q, "q") or "").strip())
    if metode == "POST":
        try:
            rid = store.simpan_rekanan(con, body)
        except ValueError as e:
            raise Api(str(e))
        return {"id": rid, "rekanan": store.ambil_rekanan(con, rid)}
    if metode == "PUT":
        rid = int(body.get("id") or 0)
        if not rid or not store.ambil_rekanan(con, rid):
            raise Api("Rekanan tidak ditemukan", 404)
        try:
            store.simpan_rekanan(con, body, rid)
        except ValueError as e:
            raise Api(str(e))
        return {"id": rid, "rekanan": store.ambil_rekanan(con, rid)}
    if metode == "DELETE":
        rid = _int(q, "id") or int((body or {}).get("id") or 0)
        if not rid:
            raise Api("ID rekanan wajib diisi")
        try:
            store.hapus_rekanan(con, rid)
        except ValueError as e:
            raise Api(str(e))
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_pagu(con, q, body, metode="GET"):
    if metode == "GET":
        tahap_id = _int(q, "tahap_id")
        data = store.daftar_pagu(con)
        if tahap_id:
            data = [p for p in data if p["tahap_id"] == tahap_id]
        return data
    if metode == "POST":
        baris = body.get("baris") if isinstance(body, dict) else body
        if not baris:
            raise Api("Tidak ada baris pagu")
        try:
            store.simpan_pagu(con, baris, _int(q, "tahun"))
        except ValueError as e:
            raise Api(str(e))
        return {"ok": True, "jumlah": len(baris)}
    if metode == "DELETE":
        pid = _int(q, "id")
        try:
            if pid:
                row = con.execute("SELECT tahun FROM pagu WHERE id=?", (pid,)).fetchone()
                if row:
                    store.pastikan_tahun_terbuka(con, int(row["tahun"] or 2026))
            else:
                store.pastikan_tahun_terbuka(con, _int(q, "tahun") or 2026)
        except ValueError as e:
            raise Api(str(e))
        if pid:
            baris_lama = con.execute(
                "SELECT kode, tahap_id, sumber_id, jumlah, tahun FROM pagu WHERE id=?",
                (pid,),
            ).fetchall()
            con.execute("DELETE FROM pagu WHERE id=?", (pid,))
        else:
            baris_lama = con.execute(
                "SELECT kode, tahap_id, sumber_id, jumlah, tahun FROM pagu "
                "WHERE tahap_id=? AND sumber_id=? AND tahun=?",
                (_int(q, "tahap_id"), _int(q, "sumber_id"), _int(q, "tahun") or 2026),
            ).fetchall()
            con.execute("DELETE FROM pagu WHERE tahap_id=? AND sumber_id=? AND tahun=?",
                        (_int(q, "tahap_id"), _int(q, "sumber_id"), _int(q, "tahun") or 2026))
        for r in baris_lama:
            store.catat_detail(
                con,
                "pagu",
                f"Hapus pagu {r['kode']} {r['tahun']}",
                objek=f"pagu:{r['kode']}:{r['tahap_id']}:{r['sumber_id']}:{r['tahun']}",
                sebelum={"jumlah": r["jumlah"]},
                sesudah=None,
            )
        con.commit()
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_salin_pagu(con, q, body):
    """Salin seluruh pagu dari satu tahap ke tahap lain."""
    dari = int(body.get("dari") or 0)
    ke = int(body.get("ke") or 0)
    tahun = int(body.get("tahun") or 0) or int(
        store.ambil_lembaga(con).get("tahun") or 2026)
    if not dari or not ke or dari == ke:
        raise Api("Tahap asal dan tujuan harus berbeda")
    try:
        store.pastikan_tahun_terbuka(con, tahun)
    except ValueError as e:
        raise Api(str(e))
    n = con.execute(
        """INSERT INTO pagu (kode, tahap_id, sumber_id, jumlah, tahun)
           SELECT kode, ?, sumber_id, jumlah, ? FROM pagu WHERE tahap_id=? AND tahun=?
           ON CONFLICT (kode, tahap_id, sumber_id, tahun) DO UPDATE SET jumlah=excluded.jumlah""",
        (ke, tahun, dari, tahun),
    ).rowcount
    store.catat(con, "pagu", f"Salin pagu tahap {dari} ke {ke} {tahun}")
    con.commit()
    return {"ok": True, "jumlah": n}


def api_sisa(con, q, body, metode="GET"):
    """Ringkasan sisa per tahap, opsional rincian per rekening."""
    tahun = _int(q, "tahun")
    rekap = store.rekap_per_tahap(con, tahun)
    if metode != "GET":
        raise Api("Metode tidak didukung", 405)
    tid = _int(q, "tahap_id")
    if not tid:
        return {"rekap": rekap}
    th = next((x for x in rekap if x["id"] == tid), None)
    if not th:
        raise Api("Tahap tidak ditemukan", 404)
    return {
        "rekap": rekap,
        "tahap": th,
        "per_rekening": store.sisa_per_rekening(con, tahun, tid),
    }


def api_lanjutkan_sisa(con, q, body):
    """Tambahkan sisa pagu tahap asal ke rekening tujuan yang dipilih pengguna."""
    dari = int(body.get("dari") or 0)
    ke = int(body.get("ke") or 0)
    tahun = int(body.get("tahun") or 0) or int(
        store.ambil_lembaga(con).get("tahun") or 2026)
    if not dari or not ke or dari == ke:
        raise Api("Tahap asal dan tujuan harus berbeda")
    try:
        store.pastikan_tahun_terbuka(con, tahun)
    except ValueError as e:
        raise Api(str(e))
    tahap = {t["id"]: t["nama"] for t in store.daftar_tahap(con)}
    if dari not in tahap or ke not in tahap:
        raise Api("Tahap tidak ditemukan", 404)
    rincian = [x for x in store.sisa_per_rekening(con, tahun, dari) if x["sisa"] > 0.5]
    if not rincian:
        raise Api("Tidak ada sisa anggaran pada tahap ini")

    sumber_map = {(x["kode"], x["sumber_id"]): x for x in rincian}
    sumber_id = {x["sumber_id"] for x in rincian}
    rekening = {r["kode"]: r for r in store.daftar_rekening(con)}
    daftar = body.get("alokasi")
    if daftar is None:  # kompatibilitas dengan pemanggil lama
        daftar = [{
            "dari_kode": x["kode"], "dari_sumber_id": x["sumber_id"],
            "kode": x["kode"], "sumber_id": x["sumber_id"], "jumlah": x["sisa"],
        } for x in rincian]
    if not isinstance(daftar, list) or len(daftar) != len(rincian):
        raise Api(f"Jumlah baris alokasi harus {len(rincian)}")
    total_sisa = sum(x["sisa"] for x in rincian)
    dipakai: set[tuple[str, int]] = set()
    bersih = []
    for a in daftar:
        kunci = (str(a.get("dari_kode") or "").strip(), int(a.get("dari_sumber_id") or 0))
        if kunci not in sumber_map:
            raise Api("Baris alokasi tidak cocok dengan sisa tahap asal")
        if kunci in dipakai:
            raise Api("Satu baris sisa hanya boleh dialokasikan sekali")
        dipakai.add(kunci)
        kode = str(a.get("kode") or "").strip()
        if kode not in rekening or rekening[kode]["jenis"] != "rekening":
            raise Api(f"Rekening tujuan {kode or '(kosong)'} tidak valid")
        sid = int(a.get("sumber_id") or 0)
        if sid not in sumber_id:
            raise Api("Sumber dana tidak ditemukan")
        try:
            jumlah = store.rupiah(a.get("jumlah"))
        except ValueError as e:
            raise Api(str(e))
        bersih.append((kode, sid, jumlah))
    if len(dipakai) != len(rincian):
        raise Api("Semua baris sisa harus dialokasikan")
    total = sum(x[2] for x in bersih)
    if abs(total - total_sisa) > 0.5:
        uang = f"{total:,.0f}".replace(",", ".")
        wajar = f"{total_sisa:,.0f}".replace(",", ".")
        raise Api(f"Total alokasi Rp{uang} harus sama dengan sisa Rp{wajar}")

    rekap = store.rekap_per_tahap(con, tahun)
    sebelum = next(x["anggaran"] for x in rekap if x["id"] == ke)
    with con:
        for kode, sid, jumlah in bersih:
            if jumlah <= 0:
                continue
            con.execute(
                """INSERT INTO pagu (kode, tahap_id, sumber_id, jumlah, tahun) VALUES (?,?,?,?,?)
                   ON CONFLICT (kode, tahap_id, sumber_id, tahun)
                   DO UPDATE SET jumlah = pagu.jumlah + excluded.jumlah""",
                (kode, ke, sid, jumlah, tahun or 2026),
            )
        tujuan = sorted({x[0] for x in bersih if x[2] > 0})
        ringkas = ", ".join(tujuan[:8]) + ("…" if len(tujuan) > 8 else "")
        uang = f"{total:,.0f}".replace(",", ".")
        store.catat(con, "pagu",
                    f"Lanjutkan sisa {tahap[dari]} ke {tahap[ke]}: Rp{uang} "
                    f"({len(bersih)} baris → {len(tujuan)} rekening tujuan: {ringkas})")
    sesudah = next(x["anggaran"] for x in store.rekap_per_tahap(con, tahun) if x["id"] == ke)
    return {
        "ok": True, "dari": dari, "ke": ke,
        "nama_dari": tahap[dari], "nama_ke": tahap[ke],
        "jumlah": total, "rekening": len(bersih), "tujuan": tujuan,
        "sebelum": sebelum, "sesudah": sesudah,
    }


def api_tahap(con, q, body, metode="GET"):
    if metode == "GET":
        return store.daftar_tahap(con)
    if metode == "POST":
        nama = str(body.get("nama") or "").strip()
        if not nama:
            raise Api("Nama tahap wajib diisi")
        urut = int(body.get("urut") or con.execute(
            "SELECT COALESCE(MAX(urut),0)+1 FROM tahap").fetchone()[0])
        cur = con.execute("INSERT INTO tahap (nama, urut, ket) VALUES (?,?,?)",
                          (nama, urut, str(body.get("ket") or "")))
        store.catat(con, "tahap", f"Tambah {nama}")
        con.commit()
        return {"id": cur.lastrowid}
    if metode == "PUT":
        tid = int(body.get("id") or 0)
        if not tid:
            raise Api("ID tahap wajib diisi")
        con.execute("UPDATE tahap SET nama=?, urut=?, ket=? WHERE id=?",
                    (str(body.get("nama") or "").strip(), int(body.get("urut") or 0),
                     str(body.get("ket") or ""), tid))
        store.catat(con, "tahap", f"Ubah tahap #{tid}")
        con.commit()
        return {"ok": True}
    if metode == "DELETE":
        tid = _int(q, "id")
        pakai = con.execute("SELECT COUNT(*) FROM transaksi WHERE tahap_id=?", (tid,)).fetchone()[0]
        if pakai:
            raise Api(f"Tahap masih dipakai {pakai} transaksi.")
        con.execute("DELETE FROM pagu WHERE tahap_id=?", (tid,))
        con.execute("DELETE FROM tahap WHERE id=?", (tid,))
        store.catat(con, "tahap", f"Hapus tahap #{tid}")
        con.commit()
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_sumber(con, q, body, metode="GET"):
    if metode == "GET":
        return store.daftar_sumber(con)
    if metode == "POST":
        nama = str(body.get("nama") or "").strip()
        if not nama:
            raise Api("Nama sumber dana wajib diisi")
        urut = int(body.get("urut") or con.execute(
            "SELECT COALESCE(MAX(urut),0)+1 FROM sumber").fetchone()[0])
        cur = con.execute("INSERT INTO sumber (nama, urut) VALUES (?,?)", (nama, urut))
        store.catat(con, "sumber", f"Tambah sumber {nama}")
        con.commit()
        return {"id": cur.lastrowid}
    if metode == "PUT":
        sid = int(body.get("id") or 0)
        con.execute("UPDATE sumber SET nama=?, urut=? WHERE id=?",
                    (str(body.get("nama") or "").strip(), int(body.get("urut") or 0), sid))
        store.catat(con, "sumber", f"Ubah sumber #{sid}")
        con.commit()
        return {"ok": True}
    if metode == "DELETE":
        sid = _int(q, "id")
        pakai = con.execute("SELECT COUNT(*) FROM transaksi WHERE sumber_id=?", (sid,)).fetchone()[0]
        if pakai:
            raise Api(f"Sumber dana masih dipakai {pakai} transaksi.")
        con.execute("DELETE FROM pagu WHERE sumber_id=?", (sid,))
        con.execute("DELETE FROM sumber WHERE id=?", (sid,))
        store.catat(con, "sumber", f"Hapus sumber #{sid}")
        con.commit()
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_lembaga(con, q, body, metode="GET"):
    if metode == "GET":
        return store.ambil_lembaga(con)
    store.simpan_lembaga(con, body)
    return {"ok": True}


def api_aset(con, q, body, metode="GET"):
    if metode == "GET":
        return store.daftar_aset(con)
    if metode == "POST":
        return {"id": store.simpan_aset(con, body)}
    if metode == "DELETE":
        store.hapus_aset(con, _int(q, "id"))
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_buku(con, q, body):
    tahun = _int(q, "tahun") or 2026
    bulan = _int(q, "bulan") or 1
    jenis = _q(q, "jenis") or "umum"
    sumber_id = _int(q, "sumber_id")
    return store.buku_bulanan(con, tahun, bulan, jenis, sumber_id=sumber_id)


def api_saldo_awal(con, q, body, metode="GET"):
    tahun = (_int(q, "tahun") or int((body or {}).get("tahun") or 0)
             or int(store.ambil_lembaga(con).get("tahun") or 0))
    if not tahun:
        raise Api("Tahun wajib diisi")
    if metode == "GET":
        d = store.ambil_saldo_awal(con, tahun)
        r = store.ringkasan(con, tahun)
        return {**d,
                "saldo_akhir_kas": r["saldo_kas"],
                "saldo_akhir_bank": r["saldo_bank"],
                "saldo_akhir_total": r["saldo_kas"] + r["saldo_bank"],
                "pajak_terutang": r["pajak_terutang"],
                "jumlah_transaksi": r["jumlah_transaksi"]}
    if metode == "POST":
        try:
            return store.simpan_saldo_awal(con, tahun, body or {})
        except ValueError as e:
            raise Api(str(e))
    raise Api("Metode tidak dikenal", 405)


def api_tutup_tahun(con, q, body):
    tahun = int((body or {}).get("tahun") or 0)
    if not tahun:
        raise Api("Tahun wajib diisi")
    try:
        return store.tutup_tahun(con, tahun)
    except ValueError as e:
        raise Api(str(e))


def api_buka_tahun(con, q, body):
    tahun = int((body or {}).get("tahun") or 0)
    if not tahun:
        raise Api("Tahun wajib diisi")
    if (body or {}).get("konfirmasi") != "buka":
        raise Api("Kirim konfirmasi='buka' untuk membuka kunci tahun.")
    try:
        return store.buka_tahun(con, tahun)
    except ValueError as e:
        raise Api(str(e))


def api_backup(con, q, body):
    awalan = str((body or {}).get("awalan") or "bos")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,40}", awalan):
        raise Api("Awalan cadangan tidak sah.")
    hasil = store.backup_db(awalan)
    info = {
        "ok": bool(hasil),
        "berkas": hasil,
        "integritas": None,
        "ukuran": None,
        "waktu": None,
        "diperiksa": None,
    }
    if hasil:
        rel = os.path.relpath(hasil, store.BACKUP_DIR).replace(os.sep, "/")
        try:
            periksa = store.periksa_backup(rel)
            info.update({
                "ok": periksa["ok"],
                "integritas": periksa["integritas"],
                "ukuran": periksa["ukuran"],
                "waktu": periksa["waktu"],
                "diperiksa": periksa["diperiksa"],
            })
        except (ValueError, FileNotFoundError, OSError) as e:
            info["integritas"] = f"gagal memeriksa: {e}"
    store.catat(con, "backup", hasil or "gagal")
    con.commit()
    return info


def api_backup_interval(con, q, body):
    hari = (body or {}).get("hari")
    try:
        interval = store.simpan_interval_backup_terjadwal(con, hari)
    except ValueError as e:
        raise Api(str(e))
    jadwal = store.backup_terjadwal(con)
    return {"ok": True, "interval_hari": interval, "jadwal": jadwal}


def api_backup_periksa(con, q, body):
    nama = (body or {}).get("berkas")
    if not nama:
        nama = _q(q, "nama")
    try:
        hasil = store.periksa_backup(nama)
    except ValueError as e:
        raise Api(str(e))
    except FileNotFoundError as e:
        raise Api(str(e), 404)
    store.catat(con, "backup-periksa",
                f"{hasil['berkas']}: {hasil['integritas']}")
    con.commit()
    return hasil


def _path_di_dalam(anak: str, induk: str) -> bool:
    """True bila ``anak`` sama dengan atau berada di bawah ``induk``."""
    try:
        return os.path.commonpath([anak, induk]) == induk
    except ValueError:
        return False


def _salin_data_pendukung(data_sumber: str, tujuan_data: str, db_path: str) -> int:
    """Salin berkas data non-database (lampiran, cadangan, dsb.).

    Database aktif dan sidecar WAL/SHM/journal tidak disalin di sini karena
    harus memakai API backup SQLite agar konsisten.
    """
    jumlah = 0
    db_abs = os.path.normcase(os.path.abspath(db_path))
    lewati = {db_abs, db_abs + "-wal", db_abs + "-shm", db_abs + "-journal"}
    for akar, dirs, files in os.walk(data_sumber):
        rel = os.path.relpath(akar, data_sumber)
        rel_norm = "" if rel == "." else os.path.normcase(rel)
        if rel_norm == os.path.normcase("update"):
            dirs[:] = [d for d in dirs if d.lower() not in ("staging", "rollback")]
        tujuan_akar = tujuan_data if rel == "." else os.path.join(tujuan_data, rel)
        for nama in files:
            sumber = os.path.join(akar, nama)
            if os.path.normcase(os.path.abspath(sumber)) in lewati:
                continue
            os.makedirs(tujuan_akar, exist_ok=True)
            shutil.copy2(sumber, os.path.join(tujuan_akar, nama))
            jumlah += 1
    return jumlah


def _salin_database_sqlite(db_sumber: str, db_tujuan: str) -> None:
    os.makedirs(os.path.dirname(db_tujuan), exist_ok=True)
    sumber = sqlite3.connect(db_sumber, timeout=10)
    try:
        tujuan = sqlite3.connect(db_tujuan)
        try:
            sumber.backup(tujuan)
        finally:
            tujuan.close()
    finally:
        sumber.close()


def _integritas_database(path: str) -> str:
    con = sqlite3.connect(path)
    try:
        baris = con.execute("PRAGMA integrity_check").fetchone()
        return str(baris[0]) if baris else ""
    finally:
        con.close()


def api_pindah_cloud(con, q, body):
    """Salin folder data ke lokasi lokal yang aman tanpa menghapus sumber.

    Pemindahan otomatis dibatasi pada folder ``data/``. Folder program
    disalin manual setelah server dihentikan karena ``runtime\\python.exe``
    di Windows dapat mengunci berkas program yang sedang berjalan.
    """
    global _PINDAH_DIMULAI
    data = body or {}
    if data.get("konfirmasi") != "pindah":
        raise Api("Kirim konfirmasi='pindah' untuk memulai pemindahan data.", 400)
    tujuan_mentah = str(data.get("tujuan") or "").strip().strip('"')
    if not tujuan_mentah:
        raise Api("Folder tujuan wajib diisi.", 400)
    if "\x00" in tujuan_mentah:
        raise Api("Folder tujuan tidak sah.", 400)
    if not os.path.isabs(tujuan_mentah):
        raise Api(r"Gunakan path lengkap folder tujuan, misalnya C:\BOS-PKPPS.", 400)
    tujuan_abs = os.path.abspath(os.path.expandvars(os.path.expanduser(tujuan_mentah)))
    tujuan_nyata = os.path.realpath(tujuan_abs)
    if (deteksi_folder_cloud(tujuan_abs)["terdeteksi"]
            or deteksi_folder_cloud(tujuan_nyata)["terdeteksi"]):
        raise Api("Folder tujuan masih berada di lokasi sinkronisasi cloud. Pilih folder lokal.", 400)

    base_abs = os.path.abspath(store.BASE)
    data_abs = os.path.abspath(store.DATA_DIR)
    norm = lambda p: os.path.normcase(os.path.realpath(p))  # noqa: E731
    tujuan_norm, base_norm, data_norm = norm(tujuan_abs), norm(base_abs), norm(data_abs)
    if _path_di_dalam(tujuan_norm, base_norm) or _path_di_dalam(tujuan_norm, data_norm):
        raise Api("Folder tujuan harus berbeda dari folder aplikasi dan folder data sumber.", 400)
    if _path_di_dalam(base_norm, tujuan_norm) or _path_di_dalam(data_norm, tujuan_norm):
        raise Api("Folder tujuan tidak boleh berisi folder aplikasi atau data sumber.", 400)

    # Kunci yang sama dengan pembaruan: tolak penulisan baru, tunggu proses
    # simpan yang sedang berjalan selesai, lalu kunci selama penyalinan.
    batas = time.time() + 10.0
    while True:
        with _KUNCI_TULIS:
            if _UPDATE_DIMULAI:
                raise Api("Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai.", 409)
            if _PINDAH_DIMULAI:
                raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
            if _AKTIF_TULIS == 0:
                _PINDAH_DIMULAI = True
                break
        if time.time() >= batas:
            raise Api("Masih ada proses penyimpanan data. Tunggu sebentar lalu coba lagi.", 409)
        time.sleep(0.05)

    dibuat_tujuan = False
    staging = None
    try:
        if not os.path.isfile(store.DB_PATH):
            raise Api("Database sumber tidak ditemukan.", 404)
        if os.path.exists(tujuan_abs):
            if not os.path.isdir(tujuan_abs):
                raise Api("Folder tujuan bukan folder yang sah.", 400)
            if os.listdir(tujuan_abs):
                raise Api("Folder tujuan harus kosong atau belum ada agar data lain tidak tertimpa.", 409)
        else:
            os.makedirs(tujuan_abs, exist_ok=True)
            dibuat_tujuan = True

        # Koneksi request ditutup sebelum menyalin; database disalin lewat API
        # backup SQLite sehingga isi WAL ikut konsisten.
        try:
            con.close()
        except Exception:  # noqa: BLE001
            pass

        try:
            rel_db = os.path.relpath(store.DB_PATH, store.DATA_DIR)
        except ValueError:
            rel_db = os.path.basename(store.DB_PATH)
        if rel_db.startswith(".." + os.sep) or rel_db == ".." or os.path.isabs(rel_db):
            rel_db = os.path.basename(store.DB_PATH)

        staging = tempfile.mkdtemp(prefix=".bos-pindah-", dir=tujuan_abs)
        jumlah_berkas = _salin_data_pendukung(store.DATA_DIR, staging, store.DB_PATH)
        db_tujuan = os.path.join(staging, rel_db)
        _salin_database_sqlite(store.DB_PATH, db_tujuan)
        if not os.path.isfile(db_tujuan):
            raise Api("Salinan database tidak ditemukan setelah penyalinan.", 500)
        integritas = _integritas_database(db_tujuan)
        if integritas != "ok":
            raise Api(f"Salinan database gagal pemeriksaan integritas: {integritas}", 500)

        tujuan_data = os.path.join(tujuan_abs, "data")
        os.rename(staging, tujuan_data)
        staging = None
        db_final = os.path.join(tujuan_data, rel_db)
        langkah = [
            "Tutup aplikasi yang sedang berjalan (jalankan hentikan.bat di folder lama).",
            f"Salin seluruh berkas dan folder program dari {base_abs} ke {tujuan_abs}, KECUALI folder data.",
            f"Buka {os.path.join(tujuan_abs, 'jalankan.bat')} untuk menjalankan aplikasi dari lokasi baru.",
            "Pastikan aplikasi di lokasi baru berjalan normal sebelum menghapus folder lama.",
        ]
        return {
            "ok": True,
            "status": "data-tersalin",
            "sumber": data_abs,
            "tujuan": tujuan_abs,
            "tujuan_data": tujuan_data,
            "database": db_final,
            "integritas": "ok",
            "berkas": jumlah_berkas + 1,
            "pesan": "Data berhasil disalin dan lolos pemeriksaan integritas. Folder program belum dipindahkan otomatis.",
            "langkah": langkah,
        }
    except Api:
        if staging and os.path.exists(staging):
            shutil.rmtree(staging, ignore_errors=True)
        if dibuat_tujuan and os.path.isdir(tujuan_abs):
            try:
                if not os.listdir(tujuan_abs):
                    os.rmdir(tujuan_abs)
            except OSError:
                pass
        raise
    except Exception as e:  # noqa: BLE001
        if staging and os.path.exists(staging):
            shutil.rmtree(staging, ignore_errors=True)
        if dibuat_tujuan and os.path.isdir(tujuan_abs):
            try:
                if not os.listdir(tujuan_abs):
                    os.rmdir(tujuan_abs)
            except OSError:
                pass
        raise Api(f"Pemindahan data gagal: {e}. Data sumber tidak diubah.", 500)
    finally:
        with _KUNCI_TULIS:
            _PINDAH_DIMULAI = False


def _status_update(con) -> dict:
    """Informasi versi + riwayat pembaruan untuk menu Pembaruan Aplikasi."""
    try:
        update_system.proses_hasil_update(con)
    except Exception:  # noqa: BLE001 — riwayat tidak boleh menggagalkan halaman
        pass
    return {
        "versi": versi.VERSI,
        "nama": versi.NAMA,
        "skema": store.SKEMA_SAAT_INI,
        "skema_tersimpan": store.skema_tersimpan(con),
        "riwayat": store.daftar_riwayat_update(con, 20),
        "folder_update": update_system.UPDATE_DIR,
        "sedang_proses": bool(_UPDATE_DIMULAI),
    }


def api_update(con, q, body, metode="GET"):
    if metode == "GET":
        return _status_update(con)
    raise Api("Metode tidak didukung", 405)


def api_update_validasi(con, q, body):
    """Validasi paket ZIP dan simpan ke staging (belum dipasang)."""
    if _PINDAH_DIMULAI:
        raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
    b64 = (body or {}).get("zip_data")
    if not b64:
        raise Api("Berkas paket pembaruan wajib dipilih", 400)
    try:
        data = base64.b64decode(str(b64), validate=True) if isinstance(b64, str) else bytes(b64)
    except Exception:  # noqa: BLE001
        raise Api("Isi paket tidak valid (base64 rusak)", 400)
    try:
        info = update_system.validasi_paket(data, versi.VERSI, store.SKEMA_SAAT_INI)
        token = update_system.siapkan_staging(data, info)
    except update_system.UpdateError as e:
        raise Api(str(e), 400)
    return {
        "valid": True,
        "token": token,
        "versi": info["versi"],
        "versi_minimum": info["versi_minimum"],
        "versi_saat_ini": versi.VERSI,
        "tanggal_rilis": info["tanggal_rilis"],
        "changelog": info["changelog"],
        "skema_db": info["skema_db"],
        "skema_saat_ini": store.SKEMA_SAAT_INI,
        "jumlah_file": info["jumlah_file"],
        "ukuran_total": info["ukuran_total"],
        "sha256_paket": info["sha256_paket"],
        "file": info["file"],
    }


def api_update_terapkan(con, q, body):
    """Buat cadangan, catat riwayat, lalu jalankan updater terpisah."""
    global _UPDATE_DIMULAI
    if (body or {}).get("konfirmasi") != "pasang":
        raise Api("Kirim konfirmasi='pasang' untuk memulai pembaruan.", 400)
    token = str((body or {}).get("token") or "")
    try:
        info = update_system.verifikasi_staging(token, versi.VERSI, store.SKEMA_SAAT_INI)
    except update_system.UpdateError as e:
        raise Api(str(e), 400)

    # Kunci penulisan secara atomik: tidak boleh ada penyimpanan yang sedang
    # berjalan, dan setelah ini semua penulisan baru ditolak sampai updater
    # mematikan server.
    with _KUNCI_TULIS:
        if _UPDATE_DIMULAI:
            raise Api("Pembaruan aplikasi sedang berjalan.", 409)
        if _PINDAH_DIMULAI:
            raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
        if _AKTIF_TULIS:
            raise Api("Masih ada proses penyimpanan data. Tunggu sebentar lalu coba lagi.", 409)
        _UPDATE_DIMULAI = True

    riwayat_id = 0
    try:
        if not update_system.cek_ruang(info["ukuran_total"]):
            raise Api("Ruang penyimpanan tidak cukup untuk pembaruan.", 409)

        backup = store.backup_db("sebelum-update")
        if not backup:
            raise Api("Gagal membuat cadangan database; pembaruan dibatalkan.", 500)

        riwayat_id = store.mulai_riwayat_update(
            con, versi.VERSI, info["versi"], info.get("changelog", ""),
            os.path.basename(backup),
        )
        job_path, job = update_system.buat_job(
            versi_asal=versi.VERSI,
            versi_tujuan=info["versi"],
            skema_tujuan=info["skema_db"],
            token=token,
            riwayat_id=riwayat_id,
            pid=os.getpid(),
            port=PORT,
            db_backup=backup,
        )
        updater_pid = update_system.jalankan_updater(job_path)
        update_system.catat_updater_pid(job_path, updater_pid)
    except Api:
        _UPDATE_DIMULAI = False
        raise
    except Exception as e:  # noqa: BLE001
        if riwayat_id:
            store.selesai_riwayat_update(
                con, riwayat_id, "gagal", f"Gagal menjalankan updater: {e}"
            )
        _UPDATE_DIMULAI = False
        raise Api(f"Gagal menjalankan proses pembaruan: {e}", 500)

    return {
        "status": "menunggu-restart",
        "riwayat_id": riwayat_id,
        "versi": info["versi"],
        "backup": os.path.basename(backup),
        "pesan": "Paket siap dipasang. Aplikasi akan ditutup dan dibuka kembali otomatis.",
    }


def api_update_riwayat(con, q, body):
    update_system.proses_hasil_update(con)
    return {"riwayat": store.daftar_riwayat_update(con, 50)}


def api_kesehatan(con, q, body):
    """Endpoint ringan untuk health check setelah pembaruan."""
    return {
        "ok": True,
        "versi": versi.VERSI,
        "skema": store.SKEMA_SAAT_INI,
        "waktu": store.sekarang(),
    }


def api_log(con, q, body):
    tid = _int(q, "id")
    if tid:
        row = con.execute("SELECT * FROM log WHERE id=?", (tid,)).fetchone()
        if not row:
            raise Api("Log tidak ditemukan", 404)
        return dict(row)
    return [dict(r) for r in con.execute("SELECT * FROM log ORDER BY id DESC LIMIT 200")]


def api_tarif_pajak(con, q, body, metode="GET"):
    if metode == "POST":
        jenis = (body.get("jenis") or "").strip()
        tarif = body.get("tarif")
        if not jenis:
            raise Api("Jenis pajak harus diisi")
        try:
            tarif = float(tarif)
        except (TypeError, ValueError):
            raise Api("Tarif harus angka")
        try:
            store.set_tarif_pajak(con, jenis, tarif)
        except ValueError as e:
            raise Api(str(e), 400)
        return {"ok": True, "jenis": jenis, "tarif": tarif}
    return store.tarif_pajak(con)


def api_diagnostik(con, q, body):
    return store.cek_kesehatan_data(con)


def api_lampiran(con, q, body, metode="GET"):
    if metode == "GET":
        tid = _int(q, "transaksi_id")
        if not tid:
            raise Api("ID transaksi wajib")
        return {"lampiran": store.daftar_lampiran(con, tid)}
    if metode == "POST":
        return {"id": store.simpan_lampiran(con, body["transaksi_id"], body["nama"],
                                          body["tipe"], int(body["ukuran"]), body["data"])}
    if metode == "DELETE":
        lid = _int(q, "id")
        if not lid:
            raise Api("ID lampiran wajib")
        store.hapus_lampiran(con, lid)
        return {"ok": True}
    raise Api("Metode tidak didukung", 405)


def api_ekspor(con, q, body):
    import excel_export
    tahun = _int(q, "tahun")
    path = excel_export.buat(con, tahun)
    return {"berkas": path}


# --------------------------------------------------------------------- HTML ---
def halaman_cetak(con, jenis: str, q) -> str:
    import reports
    tahun = _int(q, "tahun")
    return reports.render(con, jenis, {
        "tahun": tahun,
        "bulan": _int(q, "bulan"),
        "tahap_id": _int(q, "tahap_id"),
        "sumber_id": _int(q, "sumber_id"),
        "id": _int(q, "id"),
        "dari": _q(q, "dari"),
        "sampai": _q(q, "sampai"),
        "kode": _q(q, "kode"),
        "semester": _q(q, "semester"),
        "tanggal": _q(q, "tanggal"),
    })


class Handler(BaseHTTPRequestHandler):
    server_version = f"BOSPKPPS/{versi.VERSI}"

    def log_message(self, fmt, *args):  # ringkas di konsol
        if "/api/" in (args[0] if args else ""):
            sys.stdout.write(f"  {args[0]}\n")

    # ---- util ---------------------------------------------------------
    def kirim(self, kode: int, isi: bytes, tipe: str, ekstra: dict | None = None):
        self.send_response(kode)
        self.send_header("Content-Type", tipe)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        for k, v in (ekstra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(isi)

    def json(self, data, kode=200, ekstra=None):
        isi = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.kirim(kode, isi, "application/json; charset=utf-8", ekstra)

    def baca_body(self):
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            raise Api("Transfer-Encoding tidak didukung", 400)
        try:
            n = _cek_ukuran_body(self.headers.get("Content-Length"))
        except Api:
            # Jangan biarkan sisa body dibaca sebagai request berikutnya.
            self.close_connection = True
            raise
        if not n:
            return {}
        raw = self.rfile.read(n)
        if len(raw) != n:
            self.close_connection = True
            raise Api("Body permintaan tidak lengkap", 400)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise Api("Format JSON tidak sah")

    def berkas_statis(self, path: str):
        if path in ("", "/"):
            path = "/index.html"
        akar = os.path.realpath(STATIC)
        penuh = os.path.realpath(os.path.join(akar, path.lstrip("/")))
        # Tolak path absolut (mis. /C:/Windows/...) dan keluar dari folder static.
        if penuh != akar and not penuh.startswith(akar + os.sep):
            raise Api("Akses ditolak", 403)
        if not os.path.isfile(penuh):
            raise Api("Halaman tidak ditemukan", 404)
        with open(penuh, "rb") as f:
            isi = f.read()
        tipe = MIME.get(os.path.splitext(penuh)[1].lower()) or \
            mimetypes.guess_type(penuh)[0] or "application/octet-stream"
        self.kirim(200, isi, tipe)

    # ---- GET ----------------------------------------------------------
    def do_GET(self):
        self.proses("GET")

    def do_HEAD(self):
        self.proses("GET")

    def do_POST(self):
        self.proses("POST")

    def do_PUT(self):
        self.proses("PUT")

    def do_DELETE(self):
        self.proses("DELETE")

    def do_OPTIONS(self):
        # Aplikasi tidak memakai CORS. Preflight lintas situs selalu ditolak.
        self.kirim(403, b"Preflight tidak diizinkan", "text/plain; charset=utf-8")

    def proses(self, metode: str):
        global _AKTIF_TULIS
        urai = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(urai.path)
        q = urllib.parse.parse_qs(urai.query)
        try:
            if not _host_diizinkan(self.headers.get("Host")):
                raise Api("Host tidak diizinkan", 403)

            if path.startswith("/api/"):
                if not _api_header_valid(self.headers.get(API_HEADER)):
                    raise Api("Permintaan API tidak sah", 403)
                if not _origin_diizinkan(self.headers.get("Origin")):
                    raise Api("Origin tidak diizinkan", 403)
                if metode in ("POST", "PUT", "PATCH"):
                    tipe = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                    if tipe != "application/json":
                        raise Api("Content-Type harus application/json", 415)

            if path.startswith("/cetak/"):
                jenis = path.split("/cetak/", 1)[1]
                con = store.koneksi()
                try:
                    html = halaman_cetak(con, jenis, q)
                finally:
                    con.close()
                self.kirim(200, html.encode("utf-8"), "text/html; charset=utf-8")
                return

            if path == "/api/ekspor":
                con = store.koneksi()
                try:
                    hasil = api_ekspor(con, q, {})
                finally:
                    con.close()
                nama = os.path.basename(hasil["berkas"])
                with open(hasil["berkas"], "rb") as f:
                    isi = f.read()
                self.kirim(200, isi,
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           {"Content-Disposition": f'attachment; filename="{nama}"'})
                return

            if path == "/api/pdf":
                if metode != "POST":
                    raise Api("Metode tidak diizinkan untuk /api/pdf", 405)
                body = self.baca_body()
                if not isinstance(body, dict):
                    raise Api("Body JSON PDF wajib berupa objek")
                params = body.get("params")
                if not isinstance(params, dict):
                    params = {}
                from static import pdf_export
                import reports
                semua = str(body.get("semua") or "").strip().lower()
                jenis = str(body.get("jenis") or "").strip()
                if semua != "lpj":
                    if not jenis:
                        raise Api("Jenis laporan PDF wajib diisi", 400)
                    if jenis not in reports.RUTE:
                        raise Api(f"Jenis laporan tidak dikenal: {jenis}", 400)
                base = f"http://127.0.0.1:{self.server.server_address[1]}"
                with _KUNCI_TULIS:
                    if _UPDATE_DIMULAI:
                        raise Api("Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai.", 409)
                    if _PINDAH_DIMULAI:
                        raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
                    _AKTIF_TULIS += 1
                try:
                    try:
                        if semua == "lpj":
                            hasil = pdf_export.buat_zip_lpj(base, params)
                        else:
                            hasil = pdf_export.buat_pdf(base, jenis, params)
                    except pdf_export.GalatPdf as e:
                        raise Api(str(e), 503)
                    con = store.koneksi()
                    try:
                        store.catat(con, "ekspor-pdf", os.path.basename(hasil["berkas"]))
                        con.commit()
                    finally:
                        con.close()
                finally:
                    with _KUNCI_TULIS:
                        _AKTIF_TULIS -= 1
                self.kirim(200, hasil["isi"], hasil["tipe"],
                           {"Content-Disposition": f'attachment; filename="{hasil["nama"]}"'})
                return

            if path == "/api/backup/unduh" and metode == "GET":
                try:
                    penuh = store.berkas_backup(_q(q, "nama"))
                except ValueError as e:
                    raise Api(str(e))
                except FileNotFoundError as e:
                    raise Api(str(e), 404)
                with open(penuh, "rb") as f:
                    isi = f.read()
                con = store.koneksi()
                try:
                    store.catat(con, "backup-unduh", os.path.basename(penuh))
                    con.commit()
                finally:
                    con.close()
                nama = os.path.basename(penuh)
                self.kirim(200, isi, "application/x-sqlite3",
                           {"Content-Disposition": f'attachment; filename="{nama}"'})
                return

            if path == "/api/backup":
                if metode == "GET":
                    con = store.koneksi()
                    try:
                        jadwal = None
                        if not _UPDATE_DIMULAI and not _PINDAH_DIMULAI:
                            try:
                                jadwal = store.backup_terjadwal(con)
                            except Exception:  # noqa: BLE001
                                traceback.print_exc()
                        daftar = store.daftar_backup()
                        status_jadwal = store.status_backup_terjadwal(con)
                        self.json({
                            "daftar": daftar,
                            "folder": store.BACKUP_DIR,
                            "terakhir_unduh": store.terakhir_unduh_backup(con),
                            "folder_terjadwal": status_jadwal["folder"],
                            "interval_hari": status_jadwal["interval_hari"],
                            "batas_terjadwal": status_jadwal["batas"],
                            "jumlah": len(daftar),
                            "jumlah_terjadwal": status_jadwal["jumlah"],
                            "jadwal": jadwal,
                            "terakhir_terjadwal": status_jadwal["terakhir"],
                            "berikutnya_terjadwal": status_jadwal["berikutnya"],
                        })
                    finally:
                        con.close()
                    return
                if metode == "POST":
                    body = self.baca_body()
                    with _KUNCI_TULIS:
                        if _UPDATE_DIMULAI:
                            raise Api("Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai.", 409)
                        if _PINDAH_DIMULAI:
                            raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
                    con = store.koneksi()
                    try:
                        hasil = api_backup(con, q, body)
                    finally:
                        con.close()
                    self.json(hasil)
                    return

            if path == "/api/backup/interval" and metode == "POST":
                body = self.baca_body()
                with _KUNCI_TULIS:
                    if _UPDATE_DIMULAI:
                        raise Api("Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai.", 409)
                    if _PINDAH_DIMULAI:
                        raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
                con = store.koneksi()
                try:
                    hasil = api_backup_interval(con, q, body)
                finally:
                    con.close()
                self.json(hasil)
                return

            if path == "/api/backup/periksa" and metode == "POST":
                body = self.baca_body()
                with _KUNCI_TULIS:
                    if _UPDATE_DIMULAI:
                        raise Api("Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai.", 409)
                    if _PINDAH_DIMULAI:
                        raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
                con = store.koneksi()
                try:
                    hasil = api_backup_periksa(con, q, body)
                finally:
                    con.close()
                self.json(hasil)
                return

            if path == "/api/backup/pulihkan" and metode == "POST":
                body = self.baca_body()
                with _KUNCI_TULIS:
                    if _UPDATE_DIMULAI:
                        raise Api("Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai.", 409)
                    if _PINDAH_DIMULAI:
                        raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
                try:
                    hasil = store.pulihkan_db(body.get("berkas"))
                except (ValueError, FileNotFoundError) as e:
                    raise Api(str(e))
                self.json(hasil)
                return

            if not path.startswith("/api/"):
                self.berkas_statis(path)
                return

            body = self.baca_body() if metode in ("POST", "PUT", "PATCH") else {}
            hitung_tulis = (
                metode in ("POST", "PUT", "PATCH", "DELETE")
                and path[5:].split("/")[0] not in ("update", "validasi", "pindah-cloud")
            )
            if hitung_tulis:
                with _KUNCI_TULIS:
                    if _UPDATE_DIMULAI:
                        raise Api("Pembaruan aplikasi sedang berjalan. Tunggu sampai selesai.", 409)
                    if _PINDAH_DIMULAI:
                        raise Api("Pemindahan data sedang berjalan. Tunggu sampai selesai.", 409)
                    _AKTIF_TULIS += 1
            con = store.koneksi()
            try:
                hasil = self.rute_api(con, path[5:], q, body, metode)
            finally:
                con.close()
                if hitung_tulis:
                    with _KUNCI_TULIS:
                        _AKTIF_TULIS -= 1
            self.json(hasil)
        except Api as e:
            self.json({"error": e.pesan, **e.data}, e.kode)
        except BrokenPipeError:
            pass
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.json({"error": f"Kesalahan server: {e}"}, 500)

    def rute_api(self, con, rute: str, q, body, metode: str):
        bagian = [b for b in rute.split("/") if b]
        if not bagian:
            raise Api("Rute kosong", 404)
        kepala = bagian[0]

        # Simpan cadangan sebelum data diubah (validasi/update/pindah hanya membaca).
        if (metode in ("POST", "PUT", "PATCH", "DELETE")
                and kepala not in ("validasi", "update", "kesehatan", "pindah-cloud")):
            try:
                store.backup_otomatis()
            except OSError:
                pass

        if kepala == "kesehatan" and metode == "GET":
            return api_kesehatan(con, q, body)

        if kepala == "pindah-cloud" and metode == "POST":
            return api_pindah_cloud(con, q, body)
        if kepala == "bootstrap" and metode == "GET":
            return api_bootstrap(con, q, body)
        if kepala == "saldo-awal":
            return api_saldo_awal(con, q, body, metode)
        if kepala == "tutup-tahun" and metode == "POST":
            return api_tutup_tahun(con, q, body)
        if kepala == "buka-tahun" and metode == "POST":
            return api_buka_tahun(con, q, body)
        if kepala == "ringkasan" and metode == "GET":
            return api_ringkasan(con, q, body)
        if kepala == "validasi" and metode == "POST":
            return api_validasi(con, q, body)
        if kepala == "anggaran" and metode == "GET":
            return api_anggaran(con, q, body)
        if kepala == "nomor" and metode == "GET":
            return api_nomor(con, q, body)
        if kepala == "buku" and metode == "GET":
            return api_buku(con, q, body)
        if kepala == "log" and metode == "GET":
            return api_log(con, q, body)
        if kepala == "tarif-pajak":
            return api_tarif_pajak(con, q, body, metode)
        if kepala == "update":
            if len(bagian) == 1 and metode == "GET":
                return api_update(con, q, body, metode)
            if len(bagian) == 2 and bagian[1] == "validasi" and metode == "POST":
                return api_update_validasi(con, q, body)
            if len(bagian) == 2 and bagian[1] == "terapkan" and metode == "POST":
                return api_update_terapkan(con, q, body)
            if len(bagian) == 2 and bagian[1] == "riwayat" and metode == "GET":
                return api_update_riwayat(con, q, body)
            raise Api("Rute pembaruan tidak dikenal", 404)
        if kepala == "salin-pagu" and metode == "POST":
            return api_salin_pagu(con, q, body)
        if kepala == "sisa":
            if len(bagian) > 1 and bagian[1] == "lanjutkan" and metode == "POST":
                return api_lanjutkan_sisa(con, q, body)
            return api_sisa(con, q, body, metode)

        if kepala == "transaksi":
            tid = int(bagian[1]) if len(bagian) > 1 else None
            return api_transaksi(con, q, body, tid, metode)
        if kepala == "rekening":
            if len(bagian) > 1 and bagian[1] == "impor" and metode == "POST":
                return api_rekening(con, q, body, "POST")
            return api_rekening(con, q, body, metode)
        if kepala == "rekanan":
            return api_rekanan(con, q, body, metode)
        if kepala == "pagu":
            return api_pagu(con, q, body, metode)
        if kepala == "tahap":
            return api_tahap(con, q, body, metode)
        if kepala == "sumber":
            return api_sumber(con, q, body, metode)
        if kepala == "lembaga":
            return api_lembaga(con, q, body, metode)
        if kepala == "aset":
            return api_aset(con, q, body, metode)
        if kepala == "lampiran":
            return api_lampiran(con, q, body, metode)
        if kepala == "rekonsiliasi":
            return api_rekonsiliasi(con, q, body, bagian, metode)
        if kepala == "lpj" and len(bagian) == 2 and bagian[1] == "tenggat" and metode == "POST":
            return api_lpj_tenggat(con, q, body)
        if kepala == "diagnostik":
            return api_diagnostik(con, q, body)
        raise Api(f"Rute /api/{rute} tidak dikenal", 404)


def _port_dipakai(port: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    baru = not os.path.exists(store.DB_PATH)
    store.init_db()
    # Impor hasil pembaruan yang tertunda dan bersihkan staging lama.
    try:
        con = store.koneksi()
        try:
            update_system.proses_hasil_update(con)
            try:
                store.backup_terjadwal(con)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        finally:
            con.close()
        update_system.bersihkan_staging()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    url = f"http://127.0.0.1:{PORT}"
    if _port_dipakai(PORT):
        print(f"Port {PORT} sudah dipakai.")
        print("Kemungkinan aplikasi sudah berjalan. Membuka browser...")
        if "--no-buka" not in sys.argv:
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001
                pass
        return
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        print(f"Tidak bisa membuka port {PORT}: {e}")
        return
    print("=" * 58)
    print("  Pembukuan BOS PKPPS - server lokal")
    print(f"  Buka di browser: {url}")
    print("  Tekan Ctrl+C untuk berhenti")
    print("=" * 58)
    if baru:
        print("  Database masih kosong. Impor data Excel dengan:")
        print('    python migrate.py "path\\ke\\Pembukuan BOS PKPPS 2026.xlsm"')
    if "--no-buka" not in sys.argv:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")


if __name__ == "__main__":
    main()
