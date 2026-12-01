"""
app.py — Server web lokal aplikasi pembukuan BOS PKPPS.

Jalankan:  python app.py
Buka     :  http://127.0.0.1:8765

Hanya memakai pustaka standar Python + openpyxl (untuk ekspor Excel).
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import store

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


class Api(Exception):
    def __init__(self, pesan: str, kode: int = 400, data: dict | None = None):
        self.pesan = pesan
        self.kode = kode
        self.data = data or {}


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


# ----------------------------------------------------------------- rute API ---
def api_bootstrap(con, q, body):
    tahun = _int(q, "tahun") or int(store.ambil_lembaga(con).get("tahun") or 0) or None
    r = store.ringkasan(con, tahun)
    return {
        "lembaga": store.ambil_lembaga(con),
        "tahap": store.daftar_tahap(con),
        "sumber": store.daftar_sumber(con),
        "ringkasan": r,
        "rekap_tahap": store.rekap_per_tahap(con, tahun),
        "rekap_kategori": store.rekap_per_kategori(con, tahun),
        "pajak": store.pajak_terutang(con, tahun),
        "rekanan": store.daftar_rekanan(con),
        "kategori": store.NAMA_KATEGORI,
        "tahun": sorted({t["tanggal"][:4] for t in store.daftar_transaksi(con) if t["tanggal"]}),
        "versi": "1.0",
    }


def api_ringkasan(con, q, body):
    tahun = _int(q, "tahun")
    return {
        "ringkasan": store.ringkasan(con, tahun),
        "rekap_tahap": store.rekap_per_tahap(con, tahun),
        "rekap_kategori": store.rekap_per_kategori(con, tahun, _int(q, "tahap_id")),
        "pajak": store.pajak_terutang(con, tahun),
    }


def api_transaksi(con, q, body, tid=None, metode="GET"):
    if metode == "GET":
        if tid:
            d = store.ambil_transaksi(con, int(tid))
            if not d:
                raise Api("Transaksi tidak ditemukan", 404)
            return d
        tahun = _int(q, "tahun")
        page = _int(q, "page") or 1
        size = _int(q, "size") or 50
        data = store.daftar_transaksi(con, tahun, page, size)
        bulan = _q(q, "bulan")
        if bulan:
            data = [t for t in data if t["tanggal"][5:7] == f"{int(bulan):02d}"]
        tahap = _int(q, "tahap_id")
        if tahap:
            data = [t for t in data if t.get("tahap_id") == tahap]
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
        try:
            return {"id": store.simpan_transaksi(con, body, int(tid))}
        except ValueError as e:
            raise Api(str(e))
    if metode == "DELETE":
        store.hapus_transaksi(con, int(tid))
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_transaksi_impor(con, q, body):
    """Impor transaksi dari file CSV (multipart/form-data atau text/plain)."""
    # Get tahun from query
    tahun = _int(q, "tahun") or int(store.ambil_lembaga(con).get("tahun") or 0) or 2026

    # Expect body to contain the CSV content
    if isinstance(body, dict) and "csv" in body:
        csv_konten = body["csv"]
    elif isinstance(body, str):
        csv_konten = body
    else:
        raise Api("Format tidak valid: kirim CSV sebagai field 'csv' atau body text/plain", 400)

    try:
        hasil = store.impor_transaksi_csv(con, csv_konten, tahun)
        return hasil
    except ValueError as e:
        raise Api(str(e), 400)


def api_nomor(con, q, body):
    return {"no_bukti": store.nomor_bukti_berikut(con, _q(q, "ke") or "Belanja")}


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
            store.backup_db("sebelum-hapus")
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
        store.simpan_pagu(con, baris, _int(q, "tahun"))
        return {"ok": True, "jumlah": len(baris)}
    if metode == "DELETE":
        pid = _int(q, "id")
        if pid:
            con.execute("DELETE FROM pagu WHERE id=?", (pid,))
        else:
            con.execute("DELETE FROM pagu WHERE tahap_id=? AND sumber_id=? AND tahun=?",
                        (_int(q, "tahap_id"), _int(q, "sumber_id"), _int(q, "tahun") or 2026))
        store.catat(con, "pagu", "Hapus pagu")
        con.commit()
        return {"ok": True}
    raise Api("Metode tidak dikenal", 405)


def api_salin_pagu(con, q, body):
    """Salin seluruh pagu dari satu tahap ke tahap lain."""
    dari = int(body.get("dari") or 0)
    ke = int(body.get("ke") or 0)
    if not dari or not ke or dari == ke:
        raise Api("Tahap asal dan tujuan harus berbeda")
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
    tahun = int(body.get("tahun") or 0) or None
    if not dari or not ke or dari == ke:
        raise Api("Tahap asal dan tujuan harus berbeda")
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
        jumlah = float(a.get("jumlah") or 0)
        if jumlah < 0:
            raise Api("Jumlah alokasi tidak boleh negatif")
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
    return store.buku_bulanan(con, tahun, bulan, jenis)


def api_backup(con, q, body):
    hasil = store.backup_db()
    store.catat(con, "backup", hasil or "gagal")
    con.commit()
    return {"berkas": hasil}


def api_log(con, q, body):
    return [dict(r) for r in con.execute("SELECT * FROM log ORDER BY id DESC LIMIT 200")]


def api_ekspor(con, q, body):
    import excel_export
    tahun = _int(q, "tahun")
    path = excel_export.buat(con, tahun)
    return {"berkas": path}


def api_verifikasi(con, payload: str):
    import reports
    import base64
    import json
    try:
        # Add padding if needed
        padding = '=' * (-len(payload) % 4)
        decoded = base64.urlsafe_b64decode(payload + padding)
        data = json.loads(decoded)
    except Exception as e:
        raise Api(f"Payload tidak valid: {e}", 400)

    jenis = data.get("jenis")
    tahun = data.get("tahun")
    npsn = data.get("npsn")
    expected_hash = data.get("hash")

    if not all([jenis, tahun, npsn, expected_hash]):
        raise Api("Payload tidak lengkap", 400)

    # Get lembaga
    lembaga = store.ambil_lembaga(con)
    if not lembaga:
        raise Api("Lembaga tidak ditemukan", 404)

    # Verify npsn matches
    if (lembaga.get("npsn") or "") != npsn:
        raise Api("NPSN tidak cocok", 404)

    # Recompute hash from current data
    basis = reports.basis_verifikasi(con, lembaga, tahun, jenis)
    computed_hash = reports._hash_basis(basis)

    valid = (computed_hash == expected_hash)

    return {
        "valid": valid,
        "hash": expected_hash,
        "computed_hash": computed_hash,
        "jenis": jenis,
        "tahun": tahun,
        "npsn": npsn,
        "match": valid,
    }


# --------------------------------------------------------------------- HTML ---
def halaman_cetak(con, jenis: str, q) -> str:
    import reports
    tahun = _int(q, "tahun")
    return reports.render(con, jenis, {
        "tahun": tahun,
        "bulan": _int(q, "bulan"),
        "tahap_id": _int(q, "tahap_id"),
        "id": _int(q, "id"),
        "dari": _q(q, "dari"),
        "sampai": _q(q, "sampai"),
        "kode": _q(q, "kode"),
        "semester": _q(q, "semester"),
        "tanggal": _q(q, "tanggal"),
    })


class Handler(BaseHTTPRequestHandler):
    server_version = "BOSPKPPS/1.0"

    def log_message(self, fmt, *args):  # ringkas di konsol
        if "/api/" in (args[0] if args else ""):
            sys.stdout.write(f"  {args[0]}\n")

    # ---- util ---------------------------------------------------------
    def kirim(self, kode: int, isi: bytes, tipe: str, ekstra: dict | None = None):
        self.send_response(kode)
        self.send_header("Content-Type", tipe)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        # Security Headers
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in (ekstra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(isi)

    def json(self, data, kode=200, ekstra=None):
        isi = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.kirim(kode, isi, "application/json; charset=utf-8", ekstra)

    def baca_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        raw = self.rfile.read(n)
        ctype = self.headers.get("Content-Type", "")
        if ctype.startswith("multipart/form-data"):
            return self._parse_multipart(raw, ctype)
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            # Coba decode sebagai text/plain (mis. CSV dikirim langsung)
            return raw.decode("utf-8")

    def _parse_multipart(self, raw: bytes, ctype: str) -> dict:
        """Parse multipart/form-data sederhana untuk file upload (tanpa cgi module)."""
        import re

        # Extract boundary from Content-Type
        m = re.search(r'boundary=([^;]+)', ctype)
        if not m:
            raise ValueError("Boundary tidak ditemukan di Content-Type")
        boundary = m.group(1).strip('"')

        # Split by boundary using regex (handles first boundary without \r\n prefix)
        pattern = rb'(?:^|\r\n)--' + re.escape(boundary.encode()) + rb'(?:--)?\r\n'
        parts = re.split(pattern, raw)
        hasil = {}

        for part in parts:
            if not part:
                continue

            # Parse headers and body
            header_end = part.find(b'\r\n\r\n')
            if header_end == -1:
                continue

            headers_raw = part[:header_end].decode('utf-8', errors='ignore')
            body = part[header_end + 4:]

            # Remove trailing \r\n from body if present
            if body.endswith(b'\r\n'):
                body = body[:-2]

            # Parse Content-Disposition
            name_match = re.search(r'name="([^"]+)"', headers_raw)
            if not name_match:
                continue
            name = name_match.group(1)

            # Check if file upload
            filename_match = re.search(r'filename="([^"]+)"', headers_raw)
            if filename_match:
                # File upload - decode body
                hasil[name] = body.decode('utf-8', errors='ignore')
            else:
                # Regular field
                hasil[name] = body.decode('utf-8', errors='ignore')

        return hasil

    def berkas_statis(self, path: str):
        if path in ("", "/"):
            path = "/index.html"
        akar = os.path.realpath(STATIC)
        # Strip /static/ prefix since STATIC is already the static folder
        if path.startswith("/static/"):
            path = path[7:]  # remove "/static"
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

    def proses(self, metode: str):
        urai = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(urai.path)
        q = urllib.parse.parse_qs(urai.query)
        try:
            if path.startswith("/cetak/"):
                jenis = path.split("/cetak/", 1)[1]
                con = store.koneksi()
                try:
                    html = halaman_cetak(con, jenis, q)
                finally:
                    con.close()
                self.kirim(200, html.encode("utf-8"), "text/html; charset=utf-8")
                return

            if path in ("/api/ekspor", "/api/ekspor/excel"):
                con = store.koneksi()
                try:
                    hasil = api_ekspor(con, q, {})
                finally:
                    con.close()
                # Proteksi path traversal
                berkas = os.path.basename(hasil["berkas"])
                path_full = os.path.join(store.DATA_DIR, berkas)
                with open(path_full, "rb") as f:
                    isi = f.read()
                self.kirim(200, isi,
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           {"Content-Disposition": f'attachment; filename="{berkas}"'})
                return

            if path == "/api/backup":
                if metode == "GET":
                    self.json({
                        "daftar": store.daftar_backup(),
                        "folder": store.BACKUP_DIR,
                    })
                    return
                if metode == "POST":
                    con = store.koneksi()
                    try:
                        hasil = api_backup(con, q, {})
                    finally:
                        con.close()
                    self.json(hasil)
                    return

            if path == "/api/backup/pulihkan" and metode == "POST":
                body = self.baca_body()
                berkas = os.path.basename(body.get("berkas", ""))
                try:
                    hasil = store.pulihkan_db(berkas)
                except (ValueError, FileNotFoundError) as e:
                    raise Api(str(e))
                self.json(hasil)
                return

            if path.startswith("/api/verifikasi/") and metode == "GET":
                payload = path[len("/api/verifikasi/"):]
                con = store.koneksi()
                try:
                    hasil = api_verifikasi(con, payload)
                finally:
                    con.close()
                self.json(hasil)
                return

            if not path.startswith("/api/"):
                self.berkas_statis(path)
                return

            body = self.baca_body() if metode in ("POST", "PUT", "PATCH") else {}
            con = store.koneksi()
            try:
                hasil = self.rute_api(con, path[5:], q, body, metode)
            finally:
                con.close()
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

        # Simpan cadangan sebelum data diubah (validasi hanya membaca).
        if metode in ("POST", "PUT", "PATCH", "DELETE") and kepala != "validasi":
            try:
                store.backup_otomatis()
            except OSError:
                pass

        if kepala == "bootstrap" and metode == "GET":
            return api_bootstrap(con, q, body)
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
        if kepala == "salin-pagu" and metode == "POST":
            return api_salin_pagu(con, q, body)
        if kepala == "sisa":
            if len(bagian) > 1 and bagian[1] == "lanjutkan" and metode == "POST":
                return api_lanjutkan_sisa(con, q, body)
            return api_sisa(con, q, body, metode)

        if kepala == "transaksi":
            if len(bagian) > 1 and bagian[1] == "impor" and metode == "POST":
                return api_transaksi_impor(con, q, body)
            tid = None
            if len(bagian) > 1:
                try:
                    tid = int(bagian[1])
                except ValueError:
                    tid = None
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
        raise Api(f"Rute /api/{rute} tidak dikenal", 404)


def _port_dipakai(port: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    baru = not os.path.exists(store.DB_PATH)
    store.init_db()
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
