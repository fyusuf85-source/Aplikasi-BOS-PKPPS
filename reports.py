"""
reports.py — Template HTML untuk semua laporan & lampiran SPJ (siap cetak).

Format mengikuti berkas "Aplikasi LPJ BOS v 1.26.xlsm":
  REKAP     -> BOS K-2 (BKU), K-3 (Pajak), K-4 (Kas), K-5 (Bank)
  KUITANSI  -> kuitansi / bukti penerimaan & pembayaran
  KOVER     -> halaman muka LPJ
  BOS_09    -> Surat Pernyataan Tanggung Jawab Belanja (SPTB)
  BOS_10    -> Laporan Pertanggungjawaban naratif
  PENGANTAR -> surat pengantar LPJ
  VERVAL    -> lembar verifikasi & validasi berkas
  RKAM_2    -> rencana kegiatan dan anggaran (RKAM)

Semua fungsi mengembalikan satu halaman HTML lengkap dengan tombol Cetak.
Angka diambil dari store.py supaya sama dengan yang tampil di aplikasi.
"""
from __future__ import annotations

import base64
import calendar
import hashlib
import io
import json
from datetime import date
import jinja2

import store

BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
         "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

NAMA_BULAN_EN = ["", "January", "February", "March", "April", "May", "June",
                 "July", "August", "September", "October", "November", "December"]

HARI = ["", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]



# ------------------------------------------------------------------ format ---
def rp(n) -> str:
    n = float(n or 0)
    return f"{n:,.0f}".replace(",", ".")


def tgl_id(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (ValueError, TypeError):
        return str(iso or "")
    return f"{d.day} {BULAN[d.month]} {d.year}"


def persen(n) -> str:
    return f"{float(n or 0) * 100:.1f}%".replace(".", ",")


def tgl_lengkap_id(iso: str) -> str:
    """Contoh: 'Selasa, 30 Juni 2026'."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (ValueError, TypeError):
        return str(iso or "")
    return f"{HARI[d.isoweekday()]}, {d.day} {BULAN[d.month]} {d.year}"


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


_ENV = jinja2.Environment(loader=jinja2.FileSystemLoader("templates"), autoescape=True)
for _fn in (rp, tgl_id, persen, tgl_lengkap_id):
    _ENV.globals[_fn.__name__] = _fn
_ENV.globals["BULAN"] = BULAN
_ENV.globals["date"] = date
_ENV.globals["enumerate"] = enumerate
_ENV.filters.update({n.__name__: n for n in (rp, tgl_id, persen, tgl_lengkap_id)})


def render_template(nama_template: str, lembaga: dict, tahun,
                    qr: dict | None = None, **ctx) -> str:
    ctx = {"lembaga": lembaga, "tahun": tahun, "qr": qr, **ctx}
    return _ENV.get_template(f"laporan/{nama_template}.j2").render(ctx)


# ------------------------------------------------------------- QR verifikasi ---
def basis_verifikasi(con, lembaga: dict, tahun, jenis: str) -> dict:
    """Basis deterministik untuk hash QR. Dipakai bersama oleh
    `generate_qr_data` (encode) & endpoint `/api/verifikasi/<payload>` (decode),
    sehingga logika hash identik di kedua sisi."""
    ringkas = store.ringkasan(con, tahun) if con else {}
    ident = {
        "jenis": jenis,
        "tahun": tahun,
        "npsn": (lembaga or {}).get("npsn") or "",
        "nama": (lembaga or {}).get("nama") or "",
    }
    angka = {k: float(v or 0) for k, v in ringkas.items() if k != "persen"}
    return {**ident, "angka": angka}


def _hash_basis(basis: dict) -> str:
    return hashlib.sha256(
        json.dumps(basis, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def generate_qr_data(con, lembaga: dict, tahun, jenis: str,
                     p: dict | None = None) -> dict:
    """Bangun tiket QR verifikasi sebuah laporan.

    Mengembalikan `{hash, url, payload, data_url}`. `data_url` kosong bila
    qrcode/PIL tak tersedia (tak crash). Endpoint verifikasi recompute hash
    dari basis data terkini lalu membandingkan dengan `hash` di payload.
    """
    basis = basis_verifikasi(con, lembaga, tahun, jenis)
    h = _hash_basis(basis)
    payload = base64.urlsafe_b64encode(
        json.dumps({"jenis": jenis, "tahun": tahun, "npsn": basis["npsn"],
                    "hash": h}, sort_keys=True).encode("utf-8")
    ).decode("ascii").rstrip("=")
    url = f"/api/verifikasi/{payload}"

    data_url = ""
    try:
        import qrcode
        buf = io.BytesIO()
        q = qrcode.QRCode(border=1)
        q.add_data(url)
        q.make()
        q.make_image().convert("RGB").save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        data_url = ""

    return {"hash": h, "url": url, "payload": payload, "data_url": data_url}


def _halaman_kosong(judul: str, pesan: str) -> str:
    """Fallback render untuk error/empty-state (pengganti bungkos)."""
    return render_template("halaman", {"nama": judul}, date.today().year,
                           judul=judul, pesan=pesan)



# --------------------------------------------------------------- identitas ---
def _lmbg(lembaga: dict) -> str:
    return (lembaga.get("jenjang") or "PKPPS").strip() or "PKPPS"


def _bops(lembaga: dict) -> str:
    return "BOP" if _lmbg(lembaga).upper().startswith("RA") else "BOS"


def _nama_bantuan(lembaga: dict) -> str:
    """Nama lengkap bantuan, mis. 'Bantuan Operasional Sekolah (BOS)'."""
    bops = _bops(lembaga)
    return ("Bantuan Operasional Pendidikan (BOP)" if bops == "BOP"
            else "Bantuan Operasional Sekolah (BOS)")


def _tahun(lembaga, p) -> int:
    return int(p.get("tahun") or lembaga.get("tahun") or date.today().year)


def _semester(lembaga, p) -> str:
    s = str(p.get("semester") or "").strip().upper()
    if s in ("2", "II", "SEMESTER II", "GENAP"):
        return "II"
    if s in ("1", "I", "SEMESTER I", "GANJIL"):
        return "I"
    # default: semester dari bulan transaksi terakhir
    return "II" if _bulan_default(None, _tahun(lembaga, p)) > 6 else "I"


def _periode(lembaga, p) -> str:
    th = _tahun(lembaga, p)
    if _semester(lembaga, p) == "I":
        return f"Januari s/d Juni {th} (Semester I)"
    return f"Juli s/d Desember {th} (Semester II)"


def _periode_pendek(lembaga, p) -> str:
    th = _tahun(lembaga, p)
    return f"Januari s/d Juni {th}" if _semester(lembaga, p) == "I" else f"Juli s/d Desember {th}"


def _tgl_laporan(lembaga, p) -> str:
    return tgl_id(p.get("tanggal") or date.today().isoformat())


def _bulan_default(con, tahun: int) -> int:
    if con is None:
        return date.today().month
    baris = [t["tanggal"] for t in store.daftar_transaksi(con, tahun)]
    if not baris:
        return date.today().month
    return max(int(t[5:7]) for t in baris)


def _bulan_teks(tahun: int, bulan: int) -> str:
    return f"{BULAN[bulan]} {tahun}"


def _saldo_akhir_bulan(con, tahun: int, bulan: int) -> dict:
    akhir = calendar.monthrange(tahun, bulan)[1]
    return store.saldo_posisi(con, f"{tahun}-{bulan:02d}-{akhir:02d}")


def _dalam_semester(t: dict, semester: str) -> bool:
    try:
        bulan = int(str(t.get("tanggal"))[5:7])
    except (ValueError, TypeError):
        return True
    return bulan <= 6 if semester == "I" else bulan >= 7


def _trx_periode(con, tahun: int, semester: str) -> list[dict]:
    return [t for t in store.daftar_transaksi(con, tahun)
            if _dalam_semester(t, semester)]


def _angka_periode(con, lembaga, p) -> dict:
    """Dana diterima, realisasi, dan sisa pada semester terpilih."""
    th = _tahun(lembaga, p)
    smt = _semester(lembaga, p)
    trx = _trx_periode(con, th, smt)
    dana = sum(float(t["nilai"] or 0) for t in trx if (t.get("dari") or "") == "Pemerintah")
    real = sum(float(t["realisasi"] or 0) for t in trx)
    return {"dana": dana, "realisasi": real, "sisa": dana - real,
            "persen": (real / dana) if dana else 0}


# ------------------------------------------------------------- buku/ledger ---



def _data_buku(con, lembaga, p, jenis: str) -> list[dict]:
    """Bangun LIST data_bulan untuk template buku (bku/bp_kas/bp_bank/bp_pajak)."""
    tahun = _tahun(lembaga, p)
    bulan = int(p.get("bulan") or _bulan_default(con, tahun))
    d = store.buku_bulanan(con, tahun, bulan, jenis)
    tahap = {tp["id"]: tp["nama"] for tp in store.daftar_tahap(con)}

    baris = []
    for b in d["baris"]:
        if jenis == "pajak":
            baris.append({
                "tanggal": tgl_id(b["tanggal"]),
                "no_bukti": b.get("no_bukti") or "",
                "uraian": b.get("uraian") or "",
                "jenis_pajak": b.get("jenis_pajak") or "",
                "ppn": float(b.get("ppn") or 0),
                "pph": float(b.get("potongan") or 0),
                "disetor": float(b.get("disetor") or 0),
                "saldo": float(b.get("saldo") or 0),
            })
        else:
            baris.append({
                "tanggal": tgl_id(b["tanggal"]),
                "no_bukti": b.get("no_bukti") or "",
                "uraian": (b.get("uraian") or "") + (
                    f" — {b['rincian']}" if b.get("rincian") else ""),
                "kode": b.get("kode") or "",
                "tahap": tahap.get(b.get("tahap_id"), b.get("kategori") or ""),
                "masuk": float(b.get("masuk") or 0),
                "keluar": float(b.get("keluar") or 0),
                "saldo": float(b.get("saldo") or 0),
            })

    bulan_data = {
        "bulan": bulan,
        "saldo_awal": float(d.get("saldo_awal") or 0),
        "baris": baris,
        "jumlah_masuk": float(d.get("jumlah_masuk") or 0),
        "jumlah_keluar": float(d.get("jumlah_keluar") or 0),
        "saldo_akhir": float(d.get("saldo_akhir") or 0),
    }
    if jenis == "pajak":
        bulan_data["total_ppn"] = sum(x["ppn"] for x in baris)
        bulan_data["total_pph"] = sum(x["pph"] for x in baris)
        bulan_data["jumlah_disetor"] = sum(x["disetor"] for x in baris)
    return [bulan_data]


def lap_bku(con, lembaga, p):
    return render_template("bku", lembaga, _tahun(lembaga, p),
                           data_bulan=_data_buku(con, lembaga, p, "umum"))


def lap_bp_kas(con, lembaga, p):
    return render_template("bp_kas", lembaga, _tahun(lembaga, p),
                           data_bulan=_data_buku(con, lembaga, p, "kas"))


def lap_bp_bank(con, lembaga, p):
    return render_template("bp_bank", lembaga, _tahun(lembaga, p),
                           data_bulan=_data_buku(con, lembaga, p, "bank"))


def lap_bp_pajak(con, lembaga, p):
    return render_template("bp_pajak", lembaga, _tahun(lembaga, p),
                           data_bulan=_data_buku(con, lembaga, p, "pajak"))


# --------------------------------------------------------------- kuitansi ---
def _sumber_dana(lembaga, p, t=None) -> str:
    if t and (t.get("nama_sumber") or "").lower().startswith("dana pihak"):
        return "Dana pihak ketiga"
    return f"Dana {_bops(lembaga)} periode {_periode_pendek(lembaga, p)}"



def _penerima(t, lembaga) -> str:
    """Nama penerima yang aman; kolom sumber kadang berisi angka."""
    nama = (t.get("penerima") or "").strip()
    if not nama or nama.isdigit():
        return lembaga.get("bendahara") or "................"
    return nama


def _nama_honor(t, h, lembaga) -> str:
    """Nama penerima honor; data migrasi kadang berisi angka '1'."""
    nama = (h.get("nama") or "").strip()
    if nama and not nama.isdigit():
        return nama
    return _penerima(t, lembaga)



def _kw_data(lembaga, t) -> dict:
    """Konversi transaksi t menjadi dict untuk template kuitansi."""
    return {
        "nomor": t.get("no_bukti") or "-",
        "tanggal": t.get("tanggal") or "",
        "penerima": _penerima(t, lembaga),
        "terbilang": store.terbilang(float(t.get("nilai") or 0) + float(t.get("ppn_hitung") or 0)),
        "uraian": (t.get("uraian") or "") + (f" — {t['rincian']}" if t.get("rincian") else ""),
        "jumlah": float(t.get("nilai") or 0) + float(t.get("ppn_hitung") or 0),
        "nip_penerima": t.get("penerima_nip") or "-",
    }


def lap_kuitansi(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return _halaman_kosong("Kuitansi", "Pilih salah satu transaksi.")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return _halaman_kosong("Kuitansi", "Transaksi tidak ditemukan.")
    return render_template("kuitansi", lembaga, _tahun(lembaga, p),
                           kuitansi=[_kw_data(lembaga, t)])


def lap_kuitansi_massal(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    dari = p.get("dari") or f"{tahun}-01-01"
    sampai = p.get("sampai") or f"{tahun}-12-31"
    tahap_id = p.get("tahap_id")
    data = [
        t for t in store.daftar_transaksi(con, tahun)
        if t["ke"] == "Belanja" and dari <= t["tanggal"] <= sampai
        and (not tahap_id or t.get("tahap_id") == tahap_id)
    ]
    if not data:
        return _halaman_kosong("Kuitansi Massal", "Tidak ada transaksi belanja.")
    return render_template("kuitansi_massal", lembaga, tahun,
                           kuitansi=[_kw_data(lembaga, t) for t in data])


def lap_sk_panitia(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return _halaman_kosong("SK Panitia", "Pilih transaksi yang punya SK Panitia.")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return _halaman_kosong("SK Panitia", "Transaksi tidak ditemukan.")
    sk_list = t.get("sk_panitia") or []
    if not sk_list:
        return _halaman_kosong("SK Panitia", f"Transaksi {t.get('no_bukti')} belum diaktifkan SK Panitianya.")

    sk = sk_list[0]
    anggota = sk.get("anggota") or []
    sk_ctx = {
        "nomor": sk.get("nomor") or "...",
        "tentang": sk.get("tentang") or t.get("uraian") or "...",
        "pejabat": {
            "nama": lembaga.get("kepala") or "...",
            "nip": lembaga.get("nip_kepala") or "...",
            "pangkat": lembaga.get("pangkat_kepala") or "",
            "jabatan": f"Kepala {lembaga.get('nama', '')}".strip(),
        },
        "mengingat": "1. Undang-Undang Nomor 20 Tahun 2003 tentang Sistem Pendidikan Nasional.",
        "nama_panitia": sk.get("nama_panitia") or "Pelaksana Kegiatan",
        "tahun": _tahun(lembaga, p),
        "anggota": [
            {"nama": a.get("nama") or "", "nip": a.get("nip") or "-",
             "jabatan": a.get("jabatan") or a.get("seksi") or ""}
            for a in anggota
        ],
        "nomor_tugas": t.get("no_surat_tugas") or "...",
        "tanggal_tugas": t.get("tgl_surat_tugas") or "",
        "mulai": t.get("st_mulai") or sk.get("mulai") or "",
        "selesai": t.get("st_selesai") or sk.get("selesai") or "",
        "tempat": lembaga.get("tempat") or "...",
        "tanggal": sk.get("tanggal") or "",
        "tembusan": [
            "Yayasan",
            "Bendahara",
            "Arsip",
        ],
    }
    return render_template("sk_panitia", lembaga, _tahun(lembaga, p), sk=sk_ctx)


def lap_surat_tugas(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return _halaman_kosong("Surat Tugas", "Pilih transaksi yang punya surat tugas.")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return _halaman_kosong("Surat Tugas", "Transaksi tidak ditemukan.")
    no_st = (t.get("no_surat_tugas") or "").strip()
    if not no_st:
        return _halaman_kosong("Surat Tugas",
                               f"Transaksi {t.get('no_bukti')} belum diaktifkan surat tugasnya.")

    tgl_st = (t.get("tgl_surat_tugas") or "").strip()
    kegiatan = (t.get("st_keperluan") or "").strip() or (t.get("uraian") or "")
    hari = (t.get("st_hari") or "").strip() or tgl_st
    tempat = (t.get("st_tempat") or "").strip() or lembaga.get("tempat") or "..."
    penerima_list = t.get("surat_tugas_penerima") or []

    surat_ctx = {
        "nomor": no_st,
        "pejabat": {
            "nama": lembaga.get("kepala") or "...",
            "nip": lembaga.get("nip_kepala") or "...",
            "pangkat": lembaga.get("pangkat_kepala") or "",
            "jabatan": f"Kepala {lembaga.get('nama', '')}".strip(),
        },
        "kegiatan": kegiatan,
        "tahun": _tahun(lembaga, p),
        "anggota": [
            {"nama": s.get("nama") or "", "nip": s.get("nip") or "-",
             "jabatan_panitia": s.get("jabatan") or ""}
            for s in penerima_list
        ] or [
            {"nama": t.get("penerima") or "...", "nip": "-", "jabatan_panitia": ""}
        ],
        "tugas": [f"Melaksanakan {kegiatan}"] if kegiatan else [],
        "mulai": hari,
        "selesai": (t.get("st_selesai") or hari),
        "tempat": tempat,
        "tanggal": tgl_st,
    }
    return render_template("surat_tugas", lembaga, _tahun(lembaga, p), surat=surat_ctx)


# ----------------------------------------------------------------- faktur ---
def lap_faktur(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return _halaman_kosong("Faktur", "Pilih salah satu transaksi yang punya rincian faktur.")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return _halaman_kosong("Faktur", "Transaksi tidak ditemukan.")
    tahun = _tahun(lembaga, p)
    item = t.get("faktur_item") or []
    no_st = (t.get("no_surat_tugas") or "").strip()
    if not item:
        if no_st:
            return lap_surat_tugas(con, lembaga, p)
        return _halaman_kosong(
            "Faktur",
            f"Transaksi {t.get('no_bukti') or ''} belum punya rincian faktur. "
            "Isi dulu di form transaksi (bagian Faktur/Nota).")
    rincian = [
        {"nama": i.get("nama") or "...",
         "jumlah": float(i.get("qty") or 0),
         "satuan": i.get("satuan") or "-",
         "harga": float(i.get("harga") or 0)}
        for i in item
    ]
    subtotal = sum(r["jumlah"] * r["harga"] for r in rincian)
    ppn = float(t.get("ppn_hitung") or 0)
    pph = float(t.get("potongan_hitung") or 0)
    faktur = {
        "nomor": (t.get("no_faktur") or "").strip() or f"......../FAKTUR/{tahun}",
        "tanggal": t.get("tanggal") or "",
        "tempo": "",
        "item": rincian,
        "subtotal": subtotal,
        "ppn": ppn,
        "ppn_persen": 11,
        "pph": pph,
        "pph_persen": 2,
        "total": subtotal,
        "penerima": t.get("penerima") or t.get("penyedia") or "...",
    }
    return render_template("faktur", lembaga, tahun, faktur=faktur)


# ------------------------------------------------------------ daftar honor ---
def lap_honor(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    tahap_id = p.get("tahap_id")
    data = [
        t for t in store.daftar_transaksi(con, tahun)
        if t.get("honor") and t["ke"] == "Belanja"
        and (not tahap_id or t.get("tahap_id") == tahap_id)
    ]
    if p.get("id"):
        satu = store.ambil_transaksi(con, int(p["id"]))
        if satu:
            data = [satu]
    else:
        data = [store.ambil_transaksi(con, t["id"]) for t in data]
        data = [t for t in data if t]
    if not data:
        return _halaman_kosong("Daftar Honorarium", "Belum ada transaksi honorarium yang ditandai.")

    # Ratakan honor_penerima per transaksi → flat list honor
    honor_flat = []
    total_semua = 0.0
    for t in data:
        penerima_list = t.get("honor_penerima") or [{
            "nama": _penerima(t, lembaga), "nip": "-", "jabatan": "",
            "volume": 1, "satuan": "OB",
            "bruto": t["bruto"], "potongan": t.get("potongan_hitung") or 0,
        }]
        for h in penerima_list:
            bruto = float(h["bruto"] or 0)
            pot = float(h["potongan"] or 0)
            vol = float(h.get("volume") or 1)
            besaran = bruto / vol if vol else bruto
            net = bruto - pot
            total_semua += net
            ket = f"{t.get('no_bukti') or ''} · {t.get('uraian') or ''}"
            if t.get("jenis_pajak"):
                ket += f" ({t['jenis_pajak']})"
            honor_flat.append({
                "nama": _nama_honor(t, h, lembaga),
                "nip": h.get("nip") or "-",
                "jabatan": h.get("jabatan") or "-",
                "hari": vol,
                "besaran": besaran,
                "jumlah": net,
                "ket": ket,
            })

    # Header halaman: ambil dari transaksi pertama
    t0 = data[0]
    kegiatan = t0.get("uraian") or "Kegiatan Honorarium"
    mulai = min(t.get("tanggal") for t in data)
    selesai = max(t.get("tanggal") for t in data)
    tempat = lembaga.get("tempat") or "..."
    sumber = _sumber_dana(lembaga, p, t0)

    return render_template("honor", lembaga, tahun,
                           kegiatan=kegiatan,
                           mulai=mulai,
                           selesai=selesai,
                           tempat=tempat,
                           sumber=sumber,
                           honor=honor_flat,
                           total=total_semua)


# --------------------------------------------------------- buku aset/inven ---
def lap_aset(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    data = store.daftar_aset(con)
    aset_list = []
    total = 0.0
    for a in data:
        jumlah = float(a["jumlah"])
        harga = float(a["harga"])
        total += jumlah * harga
        aset_list.append({
            "tanggal": a.get("tanggal"),
            "kode": a.get("kode"),
            "nama": a["nama"],
            "jumlah": jumlah,
            "satuan": a["satuan"],
            "harga": harga,
            "lokasi": a.get("lokasi"),
            "kondisi": a.get("kondisi"),
            "ket": a.get("ket"),
        })
    return render_template("aset", lembaga, tahun, aset=aset_list, total=total)


# ------------------------------------------------------------ checklist SPJ ---
def lap_checklist(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    trx = [t for t in store.daftar_transaksi(con, tahun) if t["ke"] == "Belanja"]
    tahap_id = p.get("tahap_id")
    if tahap_id:
        trx = [t for t in trx if t.get("tahap_id") == tahap_id]
    n_kuitansi = sum(1 for t in trx if t.get("kuitansi"))
    n_faktur = sum(1 for t in trx if t.get("faktur"))
    n_foto = sum(1 for t in trx if t.get("foto"))
    n_honor = sum(1 for t in trx if t.get("honor") and t["ke"] == "Belanja")
    n_sspd = len([t for t in store.daftar_transaksi(con, tahun) if t["ke"] == "Pajak"])
    pajak = store.pajak_terutang(con, tahun)
    sisa_pajak = sum(d["terutang"] for d in pajak)
    aset = len(store.daftar_aset(con))

    bops = _bops(lembaga)
    L = _lmbg(lembaga)
    checklist = [
        {"dokumen": "SK Penetapan Penerima Dana BOS", "ada": True, "ket": "Arsip sekolah"},
        {"dokumen": "Rencana Kegiatan dan Anggaran Sekolah (RKAS)", "ada": True, "ket": "Menu Anggaran"},
        {"dokumen": "Buku Kas Umum (BKU)", "ada": True, "ket": "Menu Laporan"},
        {"dokumen": "Buku Pembantu Kas Tunai", "ada": True, "ket": "Menu Laporan"},
        {"dokumen": "Buku Pembantu Bank", "ada": True, "ket": "Menu Laporan"},
        {"dokumen": "Buku Pembantu Pajak", "ada": True, "ket": "Menu Laporan"},
        {"dokumen": "Rekapitulasi Realisasi Anggaran", "ada": True, "ket": "Menu Laporan"},
        {"dokumen": "Bukti pengeluaran / kuitansi", "ada": n_kuitansi > 0, "ket": f"{n_kuitansi} dari {len(trx)} transaksi ditandai"},
        {"dokumen": "Faktur / nota toko", "ada": n_faktur > 0, "ket": f"{n_faktur} transaksi"},
        {"dokumen": "Daftar penerimaan honorarium", "ada": n_honor > 0, "ket": f"{n_honor} transaksi"},
        {"dokumen": "Bukti setor pajak (SSPD)", "ada": sisa_pajak <= 0.5 and n_sspd > 0, "ket": f"{n_sspd} setoran; terutang Rp {rp(sisa_pajak)}"},
        {"dokumen": "Buku aset / inventaris", "ada": aset > 0, "ket": f"{aset} barang"},
        {"dokumen": "Dokumentasi kegiatan (foto)", "ada": n_foto > 0, "ket": f"{n_foto} transaksi"},
        {"dokumen": "Laporan Pertanggungjawaban (LPJ)", "ada": True, "ket": "Cover + rekap + lampiran"},
    ]
    return render_template("checklist", lembaga, tahun, checklist=checklist)


# ------------------------------------------------------------------ rekap ---
def lap_rekap(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    tahap_id = p.get("tahap_id")

    # Fetch all needed data
    tahap_list = store.daftar_tahap(con)
    pohon = store.pohon_anggaran(con, tahun)
    rekap_tahap = store.rekap_per_tahap(con, tahun)
    rekap_kat = store.rekap_per_kategori(con, tahun, tahap_id)
    r = store.ringkasan(con, tahun)

    # Build total dicts keyed by tahap.id
    total_anggaran_tahap = {t["id"]: t["anggaran"] for t in rekap_tahap}
    total_realisasi_tahap = {t["id"]: t["realisasi"] for t in rekap_tahap}
    total_sisa_tahap = {t["id"]: t["sisa"] for t in rekap_tahap}

    return render_template(
        "rekap",
        lembaga, tahun,
        tahap=tahap_list,
        pohon=pohon,
        total_anggaran_tahap=total_anggaran_tahap,
        total_realisasi_tahap=total_realisasi_tahap,
        total_sisa_tahap=total_sisa_tahap,
        total_anggaran=r["total_pagu"],
        total_realisasi=r["total_realisasi"],
        total_sisa=r["sisa_pagu"],
        qr=generate_qr_data(con, lembaga, tahun, "rekap", p),
    )


# ------------------------------------------------------------------ cover ---
def lap_cover(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    return render_template("cover", lembaga, tahun)


# ------------------------------------------------------- surat pernyataan ---
def _identitas_surat(lembaga: dict) -> str:
    L = _lmbg(lembaga)
    alamat = ", ".join(x for x in [lembaga.get("alamat"), lembaga.get("desa"),
                                   lembaga.get("kecamatan"), lembaga.get("kabupaten")] if x)
    return f"""<table class="baris-info" style="margin-left:6mm;width:calc(100% - 6mm)">
      <tr><td style="width:44mm">Nama</td><td style="width:4mm">:</td>
          <td>{_esc(lembaga.get('kepala') or '..........................')}</td></tr>
      <tr><td>Jabatan</td><td>:</td><td>Kepala {_esc(L)}</td></tr>
      <tr><td>Nama Satuan Pendidikan</td><td>:</td>
          <td>{_esc(lembaga.get('nama') or '')}</td></tr>
      <tr><td>Alamat Satuan Pendidikan</td><td>:</td><td>{_esc(alamat)}</td></tr>
    </table>"""


def _paragraf_dana(lembaga, p, angka) -> str:
    satker = lembaga.get("satker") or "................"
    no_terima = lembaga.get("no_penerimaan") or "................"
    no_sppb = lembaga.get("no_sppb") or "................"
    dana = angka["dana"]
    return (f"Berdasarkan surat keputusan Pejabat Pembuat Komitmen Kantor Kementerian "
            f"Agama {_esc(satker)} Nomor {_esc(no_terima)} dan Perjanjian Kerja Sama antara "
            f"Kantor Kementerian Agama {_esc(satker)} dan {_esc(lembaga.get('nama') or '')} "
            f"nomor {_esc(no_sppb)} mendapatkan dana Bantuan Operasional "
            f"{'Pendidikan' if _bops(lembaga) == 'BOP' else 'Sekolah'} sebesar "
            f"Rp{rp(dana)},- ({_esc(store.terbilang(dana))}).")


def _paragraf_sisa(angka) -> str:
    sisa = max(float(angka.get("sisa") or 0), 0.0)
    if sisa <= 0.5:
        return ("Telah menyetorkan sisa dana bantuan ke Kas Negara sebesar Rp0,- "
                "(nol rupiah) sebagaimana Bukti Penerimaan Negara (BPN).")
    return (f"Sisa dana bantuan sebesar Rp{rp(sisa)},- "
            f"({_esc(store.terbilang(sisa))}) masih tersimpan dan akan "
            f"dipertanggungjawabkan pada laporan tahap berikutnya sesuai ketentuan.")


def _rincian_dana(lembaga, p, angka, dengan_kurung=False) -> str:
    dana = angka["dana"]
    real = angka["realisasi"]
    sisa = angka["sisa"]
    def rp_kurung(n):
        teks = f"Rp{rp(n)},-"
        return f"{teks}<br>({_esc(store.terbilang(n))})" if dengan_kurung else teks
    return f"""<table class="rincian">
      <tr><td style="width:6mm">a.</td><td style="width:78mm">Jumlah total dana yang telah diterima</td>
          <td style="width:4mm">:</td><td>{rp_kurung(dana)}</td></tr>
      <tr><td>b.</td><td>Jumlah total dana yang dipergunakan</td>
          <td>:</td><td>{rp_kurung(real)}</td></tr>
      <tr><td>c.</td><td>Jumlah total dana sisa</td>
          <td>:</td><td>{rp_kurung(sisa)}</td></tr>
    </table>"""


def lap_sptb(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    angka = _angka_periode(con, lembaga, p)
    smt = _semester(lembaga, p)
    bulan_akhir = "Juni" if smt == "I" else "Desember"
    tahap_romawi = "I (satu)" if smt == "I" else "II (dua)"
    bops = _bops(lembaga)

    # Fetch transaksi for rincian
    trx = _trx_periode(con, tahun, smt)
    trx_belanja = [t for t in trx if t["ke"] == "Belanja"]

    rincian = []
    total_anggaran = 0.0
    total_realisasi = 0.0
    for i, t in enumerate(trx_belanja, 1):
        anggaran = float(t.get("nilai") or 0)
        realisasi = float(t.get("realisasi") or 0)
        total_anggaran += anggaran
        total_realisasi += realisasi
        rincian.append({
            "kode": t.get("kode"),
            "uraian": t.get("uraian"),
            "anggaran": anggaran,
            "realisasi": realisasi,
            "sisa": anggaran - realisasi,
        })

    sptb = {
        "nomor": lembaga.get("no_sptb") or f"......../{bops}-09/{tahun}",
        "tanggal": _tgl_laporan(lembaga, p),
        "tahap": f"{tahap_romawi} ({bulan_akhir} {tahun})",
        "sumber": bops,
        "bendahara": lembaga.get("bendahara"),
        "nip_bendahara": lembaga.get("nip_bendahara"),
        "rincian": rincian,
        "total_anggaran": total_anggaran,
        "total_realisasi": total_realisasi,
        "total_sisa": total_anggaran - total_realisasi,
    }
    return render_template("sptb", lembaga, tahun, sptb=sptb,
                           qr=generate_qr_data(con, lembaga, tahun, "sptb", p))


def lap_lpj(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    angka = _angka_periode(con, lembaga, p)
    bops = _bops(lembaga)
    smt = _semester(lembaga, p)
    bulan_akhir = "Juni" if smt == "I" else "Desember"
    tahap_romawi = "I (satu)" if smt == "I" else "II (dua)"

    # Fetch transaksi for rincian
    trx = _trx_periode(con, tahun, smt)
    trx_belanja = [t for t in trx if t["ke"] == "Belanja"]

    rincian = []
    total_anggaran = 0.0
    total_realisasi = 0.0
    for i, t in enumerate(trx_belanja, 1):
        anggaran = float(t.get("nilai") or 0)
        realisasi = float(t.get("realisasi") or 0)
        total_anggaran += anggaran
        total_realisasi += realisasi
        sisa = anggaran - realisasi
        persen = (realisasi / anggaran * 100) if anggaran else 0
        rincian.append({
            "kode": t.get("kode"),
            "uraian": t.get("uraian"),
            "anggaran": anggaran,
            "realisasi": realisasi,
            "sisa": sisa,
            "persen": round(persen, 2),
        })

    # Pajak data
    pajak_data = store.pajak_terutang(con, tahun)
    ppn_dipungut = sum(d["dipungut"] for d in pajak_data if d["jenis"] == "PPN")
    pph_dipotong = sum(d["dipotong"] for d in pajak_data if d["jenis"] != "PPN")
    pajak_disetor = sum(d["disetor"] for d in pajak_data)
    pajak_terutang_total = sum(d["terutang"] for d in pajak_data)

    # Saldo posisi
    pos = store.saldo_posisi(con, f"{tahun}-{6 if smt == 'I' else 12}-30")
    saldo_kas = pos.get("kas", 0.0)
    saldo_bank = pos.get("bank", 0.0)

    lpj = {
        "nomor": lembaga.get("no_lpj") or f"......../{bops}-10/{tahun}",
        "tanggal": _tgl_laporan(lembaga, p),
        "tahap": f"{tahap_romawi} ({bulan_akhir} {tahun})",
        "sumber": bops,
        "kepala": lembaga.get("kepala"),
        "nip_kepala": lembaga.get("nip_kepala"),
        "bendahara": lembaga.get("bendahara"),
        "nip_bendahara": lembaga.get("nip_bendahara"),
        "total_pagu": angka["dana"],
        "total_realisasi": angka["realisasi"],
        "total_sisa": angka["sisa"],
        "dana_diterima": angka["dana"],
        "saldo_kas": saldo_kas,
        "saldo_bank": saldo_bank,
        "ppn_dipungut": ppn_dipungut,
        "pph_dipotong": pph_dipotong,
        "pajak_disetor": pajak_disetor,
        "pajak_terutang": pajak_terutang_total,
        "rincian": rincian,
        "total_anggaran": total_anggaran,
        "total_realisasi": total_realisasi,
        "total_sisa": total_anggaran - total_realisasi,
        "total_persen": round((total_realisasi / total_anggaran * 100) if total_anggaran else 0, 2),
    }
    return render_template("lpj", lembaga, tahun, lpj=lpj,
                           qr=generate_qr_data(con, lembaga, tahun, "lpj", p))


# -------------------------------------------------------- surat pengantar ---
def lap_pengantar(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    bops = _bops(lembaga)
    L = _lmbg(lembaga)
    nomor = lembaga.get("no_surat_pengantar") or f"......../{bops}/{tahun}"
    desk = (f"Laporan Pertanggungjawaban (LPJ) penggunaan dana {bops} reguler "
            f"{_periode_pendek(lembaga, p)} {lembaga.get('nama') or ''} "
            f"{lembaga.get('desa') or ''} Kecamatan {lembaga.get('kecamatan') or ''} "
            f"{lembaga.get('kabupaten') or ''}.")
    tempat = lembaga.get("tempat") or "..."
    tanggal = _tgl_laporan(lembaga, p)

    surat = {
        "nomor": nomor,
        "lampiran": "1 (Satu) Bendel",
        "perihal": desk,
        "kepada": f"Kepala Kantor Kementerian Agama {lembaga.get('satker') or '................'}",
        "alamat_tujuan": f"c.q. Pejabat Pembuat Komitmen {bops}, Kementerian Agama {lembaga.get('satker') or '................'}, di {tempat}",
        "tahun": tahun,
        "tempat": tempat,
        "tanggal": tanggal,
        "penandatangan": {
            "jabatan": f"Kepala {L}",
            "nama": lembaga.get("kepala") or "..........................",
            "nip": lembaga.get("nip_kepala") or "",
        },
        "tembusan": [
            f"Kepala Kantor Kementerian Agama {lembaga.get('satker') or '................'}",
            f"Pejabat Pembuat Komitmen {bops}",
            "Arsip",
        ],
    }
    return render_template("pengantar", lembaga, tahun, surat=surat)


# ------------------------------------------------------------------ verval ---
def lap_verval(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    trx = [t for t in store.daftar_transaksi(con, tahun) if t["ke"] == "Belanja"]
    bops = _bops(lembaga)

    # Build verval list
    verval_list = []
    for i, t in enumerate(trx, 1):
        anggaran = float(t.get("nilai") or 0)
        realisasi = float(t.get("realisasi") or 0)
        sisa = anggaran - realisasi
        # Determine status
        has_kuitansi = bool(t.get("kuitansi"))
        has_faktur = bool(t.get("faktur"))
        has_foto = bool(t.get("foto"))
        dokumen_lengkap = has_kuitansi and has_faktur and has_foto
        if realisasi > anggaran + 0.5:
            status = "tidak valid"
            ket = "Realisasi melebihi anggaran"
        elif not dokumen_lengkap:
            status = "kurang"
            ket = "Dokumen belum lengkap"
        else:
            status = "valid"
            ket = "Lengkap"

        # Get tahap name
        tahap_nama = ""
        if t.get("tahap_id"):
            for tp in store.daftar_tahap(con):
                if tp["id"] == t["tahap_id"]:
                    tahap_nama = tp["nama"]
                    break

        verval_list.append({
            "tanggal": tgl_id(t["tanggal"]),
            "no_bukti": t.get("no_bukti") or "",
            "uraian": t.get("uraian") or "",
            "kode": t.get("kode") or "",
            "tahap": tahap_nama,
            "anggaran": anggaran,
            "realisasi": realisasi,
            "sisa": sisa,
            "status": status,
            "ket": ket,
        })

    return render_template("verval", lembaga, tahun, verval=verval_list,
                       qr=generate_qr_data(con, lembaga, tahun, "verval", p))


# ------------------------------------------------------------------- RKAM ---
def lap_rkam(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    smt = _semester(lembaga, p)
    pagu_rows = store.daftar_pagu(con, tahun)
    trx = _trx_periode(con, tahun, smt)

    # Build rkam list from pagu rows
    rkam = []
    total_jumlah = 0.0
    total_anggaran = 0.0
    total_realisasi = 0.0
    for i, x in enumerate(pagu_rows, 1):
        anggaran = float(x["jumlah"] or 0)
        kode = x.get("kode")
        # Find realisasi for this rekening in current semester
        realisasi = 0.0
        for t in trx:
            if t["ke"] == "Belanja" and t.get("kode") == kode:
                realisasi += float(t.get("realisasi") or 0)
        sisa = anggaran - realisasi
        persen = (realisasi / anggaran * 100) if anggaran else 0
        # Get volume, satuan, harga from rekening if available
        # For now use defaults since we don't have those in pagu
        volume = 1
        satuan = "Paket"
        harga = anggaran
        jumlah = anggaran
        rkam.append({
            "kode": kode,
            "uraian": x.get("uraian") or x.get("nama_rekening") or "",
            "volume": volume,
            "satuan": satuan,
            "harga": harga,
            "jumlah": jumlah,
            "anggaran": anggaran,
            "realisasi": realisasi,
            "sisa": sisa,
            "persen": round(persen, 2),
        })
        total_jumlah += jumlah
        total_anggaran += anggaran
        total_realisasi += realisasi

    total_sisa = total_anggaran - total_realisasi
    total_persen = round((total_realisasi / total_anggaran * 100) if total_anggaran else 0, 2)

    return render_template(
        "rkam",
        lembaga, tahun,
        rkam=rkam,
        total_jumlah=total_jumlah,
        total_anggaran=total_anggaran,
        total_realisasi=total_realisasi,
        total_sisa=total_sisa,
        total_persen=total_persen,
        qr=generate_qr_data(con, lembaga, tahun, "rkam", p),
    )


# ------------------------------------------------------- daftar transaksi ---
def lap_daftar(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    dari = p.get("dari") or f"{tahun}-01-01"
    sampai = p.get("sampai") or f"{tahun}-12-31"
    data = [t for t in store.daftar_transaksi(con, tahun) if dari <= t["tanggal"] <= sampai]

    # Build transaksi list with all needed fields
    transaksi_list = []
    for t in data:
        # Get tahap name
        tahap_nama = ""
        if t.get("tahap_id"):
            for tp in store.daftar_tahap(con):
                if tp["id"] == t["tahap_id"]:
                    tahap_nama = tp["nama"]
                    break

        transaksi_list.append({
            "tanggal": tgl_id(t["tanggal"]),
            "no_bukti": t.get("no_bukti") or "",
            "uraian": t.get("uraian") or "",
            "nama_tahap": tahap_nama,
            "kode": t.get("kode") or "",
            "nilai": float(t.get("nilai") or 0),
            "ppn_hitung": float(t.get("ppn_hitung") or 0),
            "potongan_hitung": float(t.get("potongan_hitung") or 0),
            "realisasi": float(t.get("realisasi") or 0),
            "masuk_kas": float(t.get("masuk_kas") or 0),
            "keluar_kas": float(t.get("keluar_kas") or 0),
            "masuk_bank": float(t.get("masuk_bank") or 0),
            "keluar_bank": float(t.get("keluar_bank") or 0),
            "jenis_pajak": t.get("jenis_pajak") or "",
            "arah_pajak": t.get("arah_pajak") or "",
            "penerima": t.get("penerima") or "",
        })

    return render_template("daftar", lembaga, tahun, transaksi=transaksi_list)


RUTE = {
    "bku": lap_bku,
    "bp-kas": lap_bp_kas,
    "bp-bank": lap_bp_bank,
    "bp-pajak": lap_bp_pajak,
    "kuitansi": lap_kuitansi,
    "kuitansi-massal": lap_kuitansi_massal,
    "faktur": lap_faktur,
    "surat-tugas": lap_surat_tugas,
    "sk-panitia": lap_sk_panitia,
    "honor": lap_honor,
    "aset": lap_aset,
    "checklist": lap_checklist,
    "rekap": lap_rekap,
    "cover": lap_cover,
    "sptb": lap_sptb,
    "lpj": lap_lpj,
    "pengantar": lap_pengantar,
    "verval": lap_verval,
    "rkam": lap_rkam,
    "daftar": lap_daftar,
}


def render(con, jenis: str, p: dict) -> str:
    fn = RUTE.get(jenis)
    if not fn:
        return _halaman_kosong("Laporan tidak dikenal",
                               f"Jenis laporan '{_esc(jenis)}' tidak tersedia.")
    lembaga = store.ambil_lembaga(con)
    p = dict(p or {})
    if not p.get("semester"):
        th = _tahun(lembaga, p)
        p["semester"] = "II" if _bulan_default(con, th) > 6 else "I"
    return fn(con, lembaga, p)
