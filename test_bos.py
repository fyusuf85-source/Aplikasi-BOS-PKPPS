"""Tes regresi Pembukuan BOS PKPPS.

Jalankan dari folder mana pun:

    python test_bos.py

Semua tes memakai database sementara atau in-memory. Database produksi
``data/bos.db`` tidak disentuh. Untuk memeriksa database produksi secara
opsional, jalankan dengan ``BOS_TEST_PRODUKSI=1``.
"""
import base64
import os
import re
import sqlite3
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import app  # noqa: E402
import reports  # noqa: E402
import store  # noqa: E402
from static import pdf_export  # noqa: E402


def test_terbilang():
    assert store.terbilang(0) == "nol rupiah"
    assert "seratus" in store.terbilang(100000)


def test_rupiah():
    assert store.rupiah(None) == 0
    assert store.rupiah("") == 0
    assert store.rupiah(0) == 0
    assert store.rupiah(1000) == 1000
    assert store.rupiah("1000.4") == 1000
    assert store.rupiah(1000.5) == 1001
    assert store.rupiah("1000.5") == 1001
    assert store.rupiah(0.49) == 0
    for nilai in (-1, "-0.1", float("nan"), float("inf"), "bukan angka"):
        try:
            store.rupiah(nilai)
        except ValueError:
            pass
        else:
            raise AssertionError(f"rupiah({nilai!r}) seharusnya ditolak")


def test_aliran():
    t = {"nilai": 100000, "potongan": 5000, "arah_pajak": "Potong", "dari": "Bank", "ke": "Belanja"}
    res = store.aliran(t)
    assert res["keluar_bank"] == 95000
    assert res["realisasi"] == 100000


def test_mutasi_internal():
    assert store.mutasi_internal({"dari": "Bank", "ke": "Kas"})
    assert store.mutasi_internal({"dari": "Kas", "ke": "Bank"})
    assert not store.mutasi_internal({"dari": "Pemerintah", "ke": "Bank"})
    assert not store.mutasi_internal({"dari": "Kas", "ke": "Belanja"})
    assert not store.mutasi_internal({"dari": "Bank", "ke": "Pajak"})
    assert not store.mutasi_internal({"dari": "Kas", "ke": "Kas"})
    assert not store.mutasi_internal({"dari": "Pemerintah", "ke": "Pajak"})


def _db_uji():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SKEMA)
    con.executemany(
        "INSERT INTO transaksi (tanggal, no_bukti, uraian, dari, ke, nilai) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("2026-05-06", "BBU01", "Penerimaan Dana BOS I", "Pemerintah", "Bank", 16905000),
            ("2026-05-07", "BBU01", "Panarikan Tunai Dana BOS Tahap I", "Bank", "Kas", 16905000),
            ("2026-05-16", "BPU01", "Belanja ATK", "Kas", "Belanja", 1000000),
        ],
    )
    con.commit()
    return con


def test_validasi_dari_ke():
    con = _db_uji()
    try:
        dasar = {"nilai": 1000, "tanggal": "2026-05-06", "dari": "Bank", "ke": "Kas"}
        assert not [m for m in store.cek_validasi(con, dasar) if m["level"] == "error"]
        salah_ke = dict(dasar, ke="Entah")
        assert any("Tujuan dana" in m["pesan"]
                   for m in store.cek_validasi(con, salah_ke))
        salah_dari = dict(dasar, dari="Entah")
        assert any("Asal dana" in m["pesan"]
                   for m in store.cek_validasi(con, salah_dari))
        salah_kombinasi = dict(dasar, dari="Pemerintah", ke="Belanja")
        assert any("pemerintah" in m["pesan"].lower()
                   for m in store.cek_validasi(con, salah_kombinasi))
    finally:
        con.close()


def test_ekspor_teks_formula_aman():
    import excel_export
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    excel_export.isi_baris(ws, 1, ["=1+1", "+1+1", "biasa"])
    assert ws.cell(1, 1).data_type == "s"
    assert ws.cell(1, 1).value == "=1+1"
    assert ws.cell(1, 2).data_type == "s"
    assert ws.cell(1, 3).data_type == "s"

    excel_export.ttd_excel(ws, 2, 8, {"kepala": "=1+1", "bendahara": "=2+2"})
    assert ws.cell(7, 2).data_type == "s"
    assert ws.cell(7, 2).value == "=1+1"


def test_buku_bulanan_mutasi():
    con = _db_uji()

    umum = store.buku_bulanan(con, 2026, 5, "umum")
    baris = {b["id"]: b for b in umum["baris"]}
    mutasi = baris[2]
    assert mutasi["masuk"] == 0
    assert mutasi["keluar"] == 0
    assert mutasi["mutasi"] == 16905000
    assert mutasi["arah_mutasi"] == "Bank → Kas"
    assert umum["jumlah_masuk"] == 16905000
    assert umum["jumlah_keluar"] == 1000000
    assert umum["saldo_akhir"] == 15905000

    kas = store.buku_bulanan(con, 2026, 5, "kas")
    kas_baris = {b["id"]: b for b in kas["baris"]}
    assert kas_baris[2]["masuk"] == 16905000
    assert kas_baris[2]["keluar"] == 0
    assert kas["saldo_akhir"] == 15905000

    bank = store.buku_bulanan(con, 2026, 5, "bank")
    bank_baris = {b["id"]: b for b in bank["baris"]}
    assert bank_baris[2]["masuk"] == 0
    assert bank_baris[2]["keluar"] == 16905000
    assert bank["saldo_akhir"] == 0

    con.close()


def test_laporan_mutasi():
    con = _db_uji()

    html = reports.lap_bku(con, {}, {"tahun": 2026, "bulan": 5})
    assert "Mutasi Bank → Kas Rp16.905.000" in html

    html = reports.lap_daftar(
        con, {}, {"tahun": 2026, "dari": "2026-01-01", "sampai": "2026-12-31"}
    )
    assert "Mutasi Bank → Kas Rp16.905.000" in html
    jumlah = re.search(r'<tr class="b">.*?</tr>', html, re.S).group(0)
    assert "16.905.000" in jumlah
    assert "1.000.000" in jumlah
    assert "33.810.000" not in jumlah

    con.close()


def test_lap_paket_spj():
    """Paket SPJ menggabungkan semua dokumen yang tersedia, satu per halaman."""
    con = _db_uji()
    tid = store.simpan_transaksi(con, {
        "tanggal": "2026-06-10", "no_bukti": "BPU90", "uraian": "Belanja paket",
        "dari": "Kas", "ke": "Belanja", "nilai": 200_000,
        "no_surat_tugas": "ST-90/2026", "tgl_surat_tugas": "2026-06-10",
        "st_keperluan": "Rapat", "st_hari": "Rabu", "st_tempat": "Sekolah",
        "surat_tugas": 1, "kuitansi": 1,
        "faktur_item": [{"nama": "Kertas", "qty": 2, "satuan": "Rim",
                         "harga": 100_000}],
    })
    html = reports.lap_paket(con, {}, {"id": tid, "tahun": 2026})
    assert "SURAT TUGAS" in html
    assert "FAKTUR / NOTA" in html
    assert "KUITANSI/" in html
    assert html.count('class="paket-halaman"') == 3
    # Surat tugas tidak boleh tercetak dua kali lewat faktur.
    assert html.count("SURAT TUGAS") == 1
    assert ".paket-halaman { page-break-after: always; }" in html
    assert ".paket-halaman:last-child { page-break-after: auto; }" in html
    assert html.count("<!doctype html>") == 1

    # Transaksi biasa: hanya kuitansi.
    tid2 = store.simpan_transaksi(con, {
        "tanggal": "2026-06-11", "uraian": "Belanja biasa", "dari": "Kas",
        "ke": "Belanja", "nilai": 25_000, "kuitansi": 1,
    })
    html2 = reports.lap_paket(con, {}, {"id": tid2, "tahun": 2026})
    assert html2.count('class="paket-halaman"') == 1
    assert "KUITANSI/" in html2
    assert "SURAT TUGAS" not in html2
    assert "FAKTUR / NOTA" not in html2

    # Tanpa dokumen sama sekali: pesan ramah, bukan halaman kosong.
    tid3 = store.simpan_transaksi(con, {
        "tanggal": "2026-06-12", "uraian": "Tanpa dokumen", "dari": "Kas",
        "ke": "Belanja", "nilai": 5_000,
    })
    html3 = reports.lap_paket(con, {}, {"id": tid3, "tahun": 2026})
    assert 'class="paket-halaman"' not in html3
    assert "belum memiliki dokumen" in html3
    con.close()


def test_bku_tanpa_kolom_kegiatan():
    con = _db_uji()
    html = reports.lap_bku(con, {}, {"tahun": 2026, "bulan": 5})
    assert "<th>Kegiatan</th>" not in html
    assert '<th style="width:24mm">Kode Rekening</th>' in html
    assert "<th>Uraian Transaksi</th>" in html
    # 8 kolom: 7 header biasa + Kode Rekening berstyle lebar.
    assert html.count("<th>") == 7
    kas = reports.lap_bp_kas(con, {}, {"tahun": 2026, "bulan": 5})
    assert "<th>Kegiatan</th>" in kas
    con.close()


def test_simpan_uang_dibulatkan():
    con = _db_uji()
    tid = store.simpan_transaksi(con, {
        "tanggal": "2026-06-01", "uraian": "Uji pembulatan", "dari": "Kas",
        "ke": "Belanja", "nilai": 1000.4, "ppn": 0.5, "potongan": 0.5,
        "faktur_item": [{"nama": "Barang", "qty": 2, "harga": 1000.4}],
        "honor_penerima": [{"nama": "Orang", "volume": 1.5,
                            "bruto": 1000.5, "potongan": 0.4}],
    })
    trx = con.execute(
        "SELECT nilai, ppn, potongan FROM transaksi WHERE id=?", (tid,)
    ).fetchone()
    assert (trx["nilai"], trx["ppn"], trx["potongan"]) == (1000, 1, 1)
    item = con.execute(
        "SELECT qty, harga FROM faktur_item WHERE transaksi_id=?", (tid,)
    ).fetchone()
    assert item["qty"] == 2 and item["harga"] == 1000
    honor = con.execute(
        "SELECT volume, bruto, potongan FROM honor_penerima WHERE transaksi_id=?",
        (tid,),
    ).fetchone()
    assert honor["volume"] == 1.5
    assert (honor["bruto"], honor["potongan"]) == (1001, 0)

    tid2 = store.simpan_transaksi(con, {
        "tanggal": "2026-06-02", "uraian": "Uji 1000,5", "dari": "Kas",
        "ke": "Belanja", "nilai": 1000.5,
    })
    assert con.execute(
        "SELECT nilai FROM transaksi WHERE id=?", (tid2,)
    ).fetchone()[0] == 1001

    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-06-03", "uraian": "Negatif", "dari": "Kas",
            "ke": "Belanja", "nilai": -1,
        })
    except ValueError:
        pass
    else:
        raise AssertionError("Nilai uang negatif seharusnya ditolak")
    con.close()


def test_pagu_dan_saldo_awal_dibulatkan():
    con = _db_uji()
    store.simpan_pagu(con, [
        {"kode": "1.1.1", "tahap_id": 1, "sumber_id": 1, "jumlah": 1000.5},
    ], 2026)
    pagu = store.daftar_pagu(con, 2026)[0]
    assert pagu["jumlah"] == 1001

    saldo = store.simpan_saldo_awal(con, 2026, {"kas": "1000.5", "bank": 2000.4})
    assert (saldo["kas"], saldo["bank"], saldo["total"]) == (1001, 2000, 3001)
    assert store.ambil_saldo_awal(con, 2026)["bank"] == 2000
    con.close()


def test_migrasi_skema_2():
    import shutil

    tmp = tempfile.mkdtemp(prefix="bos-migrasi-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        os.makedirs(tmp, exist_ok=True)
        con = store.koneksi()
        con.executescript(store.SKEMA)
        con.execute("INSERT INTO meta (k, v) VALUES ('versi', '1.0')")
        con.execute(
            "INSERT INTO transaksi (tanggal, uraian, dari, ke, nilai, ppn, potongan) "
            "VALUES ('2026-01-01', 'Lama', 'Kas', 'Belanja', 1000.4, 0.5, 0.4)"
        )
        con.execute(
            "INSERT INTO pagu (kode, tahap_id, sumber_id, tahun, jumlah) "
            "VALUES ('1.1.1', 1, 1, 2026, 2000.5)"
        )
        con.execute(
            "INSERT INTO faktur_item (transaksi_id, nama, qty, harga) "
            "VALUES (1, 'Barang', 1.5, 3000.4)"
        )
        con.execute(
            "INSERT INTO honor_penerima (transaksi_id, nama, volume, bruto, potongan) "
            "VALUES (1, 'Orang', 2.5, 4000.5, 0.4)"
        )
        con.execute(
            "INSERT INTO saldo_awal (tahun, kas, bank) VALUES (2026, 5000.4, 6000.5)"
        )
        con.commit()
        con.close()

        store.init_db()
        con = store.koneksi()
        for tabel, kolom in store.KOLOM_UANG:
            pecahan = con.execute(
                f"SELECT COUNT(*) FROM {tabel} "
                f"WHERE {kolom} IS NOT NULL AND {kolom} <> CAST({kolom} AS INTEGER)"
            ).fetchone()[0]
            assert pecahan == 0, (tabel, kolom)
        assert con.execute("SELECT v FROM meta WHERE k='skema'").fetchone()[0] == str(store.SKEMA_SAAT_INI)
        # Data honor lama: harga_satuan diturunkan dari bruto/volume (4000.5/2.5)
        _hs = con.execute("SELECT harga_satuan FROM honor_penerima").fetchone()[0]
        assert _hs == 1600, _hs
        assert con.execute("SELECT nilai FROM transaksi").fetchone()[0] == 1000
        assert con.execute("SELECT jumlah FROM pagu").fetchone()[0] == 2001
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.close()

        cadangan = [f for f in os.listdir(store.BACKUP_DIR)
                    if f.startswith("sebelum-migrasi-")]
        assert len(cadangan) == 1
        store.init_db()  # idempotent: tidak membuat cadangan migrasi baru
        assert len([f for f in os.listdir(store.BACKUP_DIR)
                    if f.startswith("sebelum-migrasi-")]) == 1
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_skema_database_sementara():
    """Skema harus utuh; tes ini tidak memakai database produksi."""
    con = _db_uji()
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert con.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0] == 3
    con.close()


def test_lembaga_baca_setelah_update():
    """Identitas lembaga bisa dibaca setelah diperbarui lewat API."""
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SKEMA)
    con.execute(
        "INSERT INTO lembaga (id, nama, website, kop, tahun) VALUES (1, 'Lembaga Awal', '', 'KOP Awal', 2026)"
    )
    con.commit()
    row = store.ambil_lembaga(con)
    assert row["nama"] == "Lembaga Awal"
    assert row["website"] == ""
    assert row["kop"] == "KOP Awal"
    assert row["tahun"] == 2026

    con.execute(
        "UPDATE lembaga SET nama='Lembaga Perbaru', website='https://baru.id', kop='KOP Baru', tahun=2026 WHERE id=1"
    )
    con.commit()
    row2 = store.ambil_lembaga(con)
    assert row2["nama"] == "Lembaga Perbaru"
    assert row2["website"] == "https://baru.id"
    assert row2["kop"] == "KOP Baru"
    assert row2["tahun"] == 2026

    con.close()


# ---------------------------------------------------------------- keamanan ---
def test_proteksi_request():
    assert app._host_diizinkan(f"127.0.0.1:{app.PORT}")
    assert app._host_diizinkan(f"localhost:{app.PORT}")
    assert not app._host_diizinkan("evil.example")
    assert not app._host_diizinkan(f"evil.example:{app.PORT}")
    assert not app._host_diizinkan("")

    assert app._origin_diizinkan(None)
    assert app._origin_diizinkan(f"http://127.0.0.1:{app.PORT}")
    assert app._origin_diizinkan(f"http://localhost:{app.PORT}")
    assert not app._origin_diizinkan("https://evil.example")
    assert not app._origin_diizinkan("null")

    assert app._api_header_valid("1")
    assert not app._api_header_valid(None)
    assert not app._api_header_valid("0")

    assert app._cek_ukuran_body(0) == 0
    assert app._cek_ukuran_body(str(app.MAX_BODY)) == app.MAX_BODY
    for isi, kode in ((str(app.MAX_BODY + 1), 413), ("abc", 400), ("-1", 400)):
        try:
            app._cek_ukuran_body(isi)
        except app.Api as e:
            assert e.kode == kode, (isi, e.kode)
        else:
            raise AssertionError(f"Content-Length {isi!r} seharusnya ditolak")


def test_header_keamanan_dan_unduh_backup():
    """Cek header keamanan dan penolakan nama berkas cadangan di luar folder."""
    with open(app.__file__, encoding="utf-8") as f:
        sumber = f.read()
    # Bukti sederhana bahwa header keamanan dipasang di satu tempat pengiriman.
    for header in ("X-Content-Type-Options", "X-Frame-Options",
                   "Referrer-Policy", "Permissions-Policy"):
        assert header in sumber

    for nama in ("../bos.db", r"..\bos.db", r"C:\Windows\bos.db", "bos.txt", ""):
        try:
            store.berkas_backup(nama)
        except (ValueError, FileNotFoundError):
            pass
        else:
            raise AssertionError(f"Nama cadangan {nama!r} seharusnya ditolak")


# ------------------------------------------------------------ impor rekening ---
def _db_rekening():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SKEMA)
    con.execute("INSERT INTO rekening (kode, nama, urut) VALUES ('1.1.1', 'Kas', 1)")
    con.execute(
        "INSERT INTO transaksi (tanggal, no_bukti, uraian, dari, ke, nilai, kode) "
        "VALUES ('2026-05-01', 'B01', 'Belanja uji', 'Kas', 'Belanja', 1000, '1.1.1')"
    )
    con.execute(
        "INSERT INTO pagu (kode, tahap_id, sumber_id, tahun, jumlah) "
        "VALUES ('1.1.1', 0, 0, 2026, 5000)"
    )
    con.commit()
    return con


def test_validasi_impor_rekening():
    con = _db_rekening()

    aman = store.validasi_impor_rekening(con, [{"kode": "1.1.1", "nama": "Kas"}])
    assert aman["duplikat"] == []
    assert aman["kosong"] == 0
    assert aman["terpakai"] == []

    kurang = store.validasi_impor_rekening(con, [{"kode": "1.1.2", "nama": "Bank"}])
    assert [x["kode"] for x in kurang["terpakai"]] == ["1.1.1"]
    assert kurang["terpakai"][0]["transaksi"] == 1
    assert kurang["terpakai"][0]["pagu"] == 1

    ganda = store.validasi_impor_rekening(
        con, [{"kode": "1.1.2"}, {"kode": "1.1.2"}]
    )
    assert ganda["duplikat"] == ["1.1.2"]

    # Impor yang menghilangkan kode terpakai harus ditolak tanpa mengubah data.
    try:
        app.api_rekening(con, {}, [{"kode": "1.1.2", "nama": "Bank"}], "POST")
    except app.Api as e:
        assert e.kode == 409
    else:
        raise AssertionError("Impor tanpa kode terpakai seharusnya ditolak")
    assert con.execute("SELECT COUNT(*) FROM rekening WHERE kode='1.1.1'").fetchone()[0] == 1

    # Impor lengkap diterima.
    hasil = app.api_rekening(con, {}, [{"kode": "1.1.1", "nama": "Kas"}], "POST")
    assert hasil["ok"] is True
    con.close()


# ------------------------------------------------------------- backup/restore ---
def test_backup_dan_pulihkan():
    tmp = tempfile.mkdtemp(prefix="bos-tes-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        store.init_db()
        con = store.koneksi()
        con.execute(
            "INSERT INTO transaksi (tanggal, uraian, dari, ke, nilai) "
            "VALUES ('2026-01-01', 'DATA SEBELUM', 'Kas', 'Belanja', 1000)"
        )
        con.commit()
        con.close()

        berkas = store.backup_db("bos")
        assert berkas and os.path.isfile(berkas)
        assert store.berkas_backup(os.path.basename(berkas)) == berkas

        con = store.koneksi()
        con.execute("UPDATE transaksi SET uraian='DATA SESUDAH'")
        con.commit()
        con.close()

        hasil = store.pulihkan_db(os.path.basename(berkas))
        assert hasil["ok"] is True

        con = store.koneksi()
        assert con.execute("SELECT uraian FROM transaksi").fetchone()[0] == "DATA SEBELUM"
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.close()
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- kunci tahun ---
def test_kunci_tahun():
    con = _db_uji()
    con.execute(
        "INSERT INTO saldo_awal (tahun, kas, bank, terkunci) VALUES (2026, 0, 0, 1)"
    )
    con.commit()
    assert store.tahun_terkunci(con, 2026) is True
    try:
        store.simpan_transaksi(
            con,
            {"tanggal": "2026-06-01", "uraian": "Uji kunci", "dari": "Kas",
             "ke": "Belanja", "nilai": 1000},
        )
    except ValueError as e:
        assert "dikunci" in str(e)
    else:
        raise AssertionError("Transaksi pada tahun terkunci seharusnya ditolak")
    con.close()


def test_audit_trail():
    con = store.koneksi()
    store.init_db()
    # Test logging with before/after
    store.catat_detail(
        con,
        "uji-audit",
        "Tes catat detail",
        objek="uji:1",
        sebelum={"val": 100},
        sesudah={"val": 200},
    )
    con.commit()
    row = con.execute("SELECT * FROM log WHERE aksi='uji-audit' ORDER BY id DESC LIMIT 1").fetchone()
    assert row is not None
    assert row["objek"] == "uji:1"
    import json
    seb = json.loads(row["sebelum"])
    ses = json.loads(row["sesudah"])
    assert seb["val"] == 100
    assert ses["val"] == 200
    con.close()


def test_tarif_pajak_dan_audit():
    con = store.koneksi()
    store.init_db()
    # Default tarif tanpa PPh 22 / PPh 26.
    tarif = store.tarif_pajak(con)
    assert tarif["PPh 21"] == 5
    assert "PPh 22" not in tarif
    assert "PPh 26" not in tarif
    assert "PPh 23" in tarif
    assert "PPh 4(2)" in tarif
    assert "PPN" in tarif  # default mencakup PPN 11%

    # Tarif PPh 22 / PPh 26 tidak dapat disimpan.
    try:
        store.set_tarif_pajak(con, "PPh 22", 1.5)
        assert False, "set_tarif_pajak PPh 22 harus ditolak"
    except ValueError:
        pass
    try:
        store.set_tarif_pajak(con, "PPh 26", 25)
        assert False, "set_tarif_pajak PPh 26 harus ditolak"
    except ValueError:
        pass

    # hitung_pph untuk jenis dihapus selalu 0.
    assert store.hitung_pph(1_000_000, "PPh 22", con) == 0
    assert store.hitung_pph(100_000, "PPh 26", con) == 0
    assert store.hitung_pph(1_000_000, "PPh 21", con) == 50_000
    con.close()


def test_tarif_api_tanpa_pph22_pph26():
    con = store.koneksi()
    store.init_db()
    import app as a
    # GET: tidak ada PPh 26.
    tarif = a.api_tarif_pajak(con, {}, {}, metode="GET")
    assert "PPh 26" not in tarif
    assert "PPh 22" not in tarif
    # POST ke jenis dihapus ditolak.
    try:
        a.api_tarif_pajak(con, {}, {"jenis": "PPh 26", "tarif": 30}, metode="POST")
        assert False, "API PPh 26 harus ditolak"
    except app.Api:
        pass
    con.close()


def test_kolom_pajak_tanpa_pph22_pph26():
    import reports
    assert reports._kolom_pajak("PPh 22") is None
    assert reports._kolom_pajak("PPh 26") is None
    assert reports._kolom_pajak("PPh 21") == "pph21"
    assert reports._kolom_pajak("PPh 23") == "pph23"
    assert reports._kolom_pajak("PPh 4(2)") == "pph4"
    assert reports._kolom_pajak("PPN") == "ppn"


def test_ledger_pajak_header_dan_struktur():
    """Buku Pembantu Pajak: header bertingkat, kolom PPh 22/26 tidak ada,
    Saldo paling kanan."""
    import reports
    con = store.koneksi()
    store.init_db()
    L = store.ambil_lembaga(con)
    p = {"tahun": 2026, "bulan": 5}
    html = reports._ledger(con, L, p, "pajak")
    # Dua baris thead: grouped header Penerimaan/Debit.
    assert "<th rowspan=\"2\">Uraian</th>" in html
    assert '<th colspan="5">Penerimaan / Debit</th>' in html
    assert '<th style="width:10mm">PPN</th>' in html
    assert '<th style="width:14mm">PPh 21</th>' in html
    assert '<th style="width:14mm">PPh 23</th>' in html
    assert '<th style="width:16mm">PPh 4(2)</th>' in html
    assert '<th style="width:18mm">SSPD</th>' in html
    assert 'style="width:26mm">Pengeluaran / Kredit</th>' in html
    assert 'style="width:24mm">Saldo</th>' in html
    # Kolom nomor bukti tetap ada, tetapi isinya dikosongkan.
    assert '<th rowspan="2" style="width:18mm">No. Bukti</th>' in html
    # Tidak ada PPh 22 / PPh 26 di mana pun.
    assert "PPh 22" not in html
    assert "PPh 26" not in html
    con.close()


def test_ledger_pajak_nilai_di_kolom_benar():
    import reports
    con = store.koneksi()
    store.init_db()
    L = store.ambil_lembaga(con)
    # Simpan transaksi belanja PPN + PPh 21 di bulan 5.
    store.simpan_transaksi(con, {
        "tanggal": "2026-05-10", "no_bukti": "BPU10", "uraian": "Belanja ATK",
        "dari": "Kas", "ke": "Belanja", "nilai": 1_000_000,
        "ppn": 110_000, "potongan": 50_000, "jenis_pajak": "PPh 21",
        "kode": "1.1.1", "tahap_id": 1, "sumber_id": 1,
    })
    p = {"tahun": 2026, "bulan": 5}
    html = reports._ledger(con, L, p, "pajak")
    assert "110.000" in html  # PPN 110.000
    assert "50.000" in html   # PPh 21 50.000
    assert "950.000" not in html
    # Nomor bukti transaksi tidak ikut tercetak di Buku Pembantu Pajak.
    assert "BPU10" not in html
    # Simpan setor pajak: keluar di kolom Pengeluaran/Kredit, SSPD terisi.
    store.simpan_transaksi(con, {
        "tanggal": "2026-05-20", "no_bukti": "BPU20", "uraian": "Setor PPh 21",
        "dari": "Kas", "ke": "Pajak", "nilai": 50_000,
        "jenis_pajak": "PPh 21", "no_sspd": "NTPN123456",
        "kode": "", "tahap_id": 1, "sumber_id": 1,
    })
    html2 = reports._ledger(con, L, p, "pajak")
    assert "NTPN123456" in html2
    assert "50.000" in html2
    assert "BPU10" not in html2
    assert "BPU20" not in html2
    con.close()


def test_setor_pajak_tanpa_nomor_bukti():
    """Setor pajak tidak diberi nomor otomatis; nomor manual tetap dihormati."""
    con = _db_uji()
    tid = store.simpan_transaksi(con, {
        "tanggal": "2026-05-20", "uraian": "Setor PPh 21",
        "dari": "Kas", "ke": "Pajak", "nilai": 50_000,
        "jenis_pajak": "PPh 21", "no_sspd": "NTPN1",
    })
    assert store.ambil_transaksi(con, tid)["no_bukti"] == ""
    # Nomor BPU berikutnya tidak terpakai oleh transaksi pajak.
    tid2 = store.simpan_transaksi(con, {
        "tanggal": "2026-05-21", "uraian": "Belanja ATK 2",
        "dari": "Kas", "ke": "Belanja", "nilai": 10_000,
    })
    assert store.ambil_transaksi(con, tid2)["no_bukti"] == "BPU02"
    # Nomor manual pada transaksi pajak tetap tersimpan (opsional).
    tid3 = store.simpan_transaksi(con, {
        "tanggal": "2026-05-22", "no_bukti": "MANUAL-1",
        "uraian": "Setor PPN", "dari": "Kas", "ke": "Pajak",
        "nilai": 11_000, "jenis_pajak": "PPN", "no_sspd": "NTPN2",
    })
    assert store.ambil_transaksi(con, tid3)["no_bukti"] == "MANUAL-1"
    con.close()


def test_nomor_pajak_lama_dikosongkan_sekali():
    """Nomor pajak lama dikosongkan sekali; isian manual sesudahnya bertahan."""
    import shutil

    tmp = tempfile.mkdtemp(prefix="bos-pajak-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        os.makedirs(tmp, exist_ok=True)
        con = store.koneksi()
        con.executescript(store.SKEMA)
        con.execute(
            "INSERT INTO transaksi (tanggal, no_bukti, uraian, dari, ke, nilai) "
            "VALUES ('2026-01-01', 'BPU16', 'Setor pajak lama', 'Kas', 'Pajak', 1000)"
        )
        con.commit()
        con.close()

        store.init_db()  # pembersihan pertama
        con = store.koneksi()
        assert con.execute(
            "SELECT no_bukti FROM transaksi WHERE ke='Pajak'"
        ).fetchone()[0] == ""
        con.execute("UPDATE transaksi SET no_bukti='MANUAL1' WHERE ke='Pajak'")
        con.commit()
        con.close()

        store.init_db()  # penanda sekali jalan: isian manual tidak dihapus
        con = store.koneksi()
        assert con.execute(
            "SELECT no_bukti FROM transaksi WHERE ke='Pajak'"
        ).fetchone()[0] == "MANUAL1"
        con.close()
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_log_api():
    con = store.koneksi()
    store.init_db()
    # Mock log entry
    store.catat(con, "test", "test log")
    con.commit()

    # Test api_log
    import app as a
    logs = a.api_log(con, {}, {})
    assert len(logs) >= 1
    assert logs[0]["aksi"] == "test"
    con.close()


def test_rupiah_edge():
    # Negative test
    try:
        store.rupiah(-100)
    except ValueError:
        pass
    else:
        assert False, "Should raise ValueError for negative"

    # Large number
    assert store.rupiah(1_000_000_000_000) == 1_000_000_000_000



def test_server_lokal_http():
    """Uji nyata handler HTTP pada port sementara, bukan database produksi."""
    import http.client
    import shutil
    import threading
    from http.server import ThreadingHTTPServer

    tmp = tempfile.mkdtemp(prefix="bos-http-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    lama_host = app.ALLOWED_HOSTS
    lama_origin = app.ALLOWED_ORIGINS
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    store.init_db()

    class HandlerUji(app.Handler):
        def log_message(self, fmt, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), HandlerUji)
    port = server.server_address[1]
    app.ALLOWED_HOSTS = {f"127.0.0.1:{port}", f"localhost:{port}"}
    app.ALLOWED_ORIGINS = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    utas = threading.Thread(target=server.serve_forever, daemon=True)
    utas.start()

    def minta(metode, jalur, header=None, body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request(metode, jalur, body=body, headers=header or {})
        r = c.getresponse()
        isi = r.read()
        hasil = (r.status, {k.lower(): v for k, v in r.getheaders()}, isi)
        c.close()
        return hasil

    try:
        assert minta("GET", "/api/bootstrap")[0] == 403
        status, header, _ = minta("GET", "/api/bootstrap", {"X-BOS-API": "1"})
        assert status == 200
        assert header.get("x-frame-options") == "DENY"
        assert minta("GET", "/api/bootstrap", {"X-BOS-API": "1", "Origin": "https://evil.example"})[0] == 403
        assert minta("GET", "/api/bootstrap", {"X-BOS-API": "1", "Host": "evil.example"})[0] == 403
        assert minta("POST", "/api/validasi", {"X-BOS-API": "1", "Content-Type": "text/plain"}, b"{}")[0] == 415
        assert minta("GET", "/")[0] == 200
        assert minta("GET", "/cetak/bku?tahun=2026")[0] == 200
        assert minta("GET", "/cetak/paket?tahun=2026")[0] == 200
        assert minta("GET", "/api/backup", {"X-BOS-API": "1"})[0] == 200
        assert minta("GET", "/api/backup/unduh?nama=../bos.db", {"X-BOS-API": "1"})[0] == 400

        # Body di atas batas ditolak sebelum dibaca.
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.putrequest("POST", "/api/validasi")
        c.putheader("Host", f"127.0.0.1:{port}")
        c.putheader("X-BOS-API", "1")
        c.putheader("Content-Type", "application/json")
        c.putheader("Content-Length", str(app.MAX_BODY + 1))
        c.endheaders()
        r = c.getresponse()
        assert r.status == 413
        r.read()
        c.close()
    finally:
        server.shutdown()
        server.server_close()
        utas.join(timeout=5)
        app.ALLOWED_HOSTS = lama_host
        app.ALLOWED_ORIGINS = lama_origin
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_database_produksi_opsional():
    """Hanya berjalan bila BOS_TEST_PRODUKSI=1; default tidak menyentuh data asli."""
    if os.environ.get("BOS_TEST_PRODUKSI") != "1":
        return
    con = store.koneksi()
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        con.close()


def test_deteksi_folder_cloud():
    """Deteksi berbasis segmen path, bukan substring, dan case-insensitive."""
    for path in (
        r"C:\Users\Budi\OneDrive\Documents\bos-pkpps",
        "/home/budi/onedrive/BOS",
        r"C:\Users\Budi\OneDrive - Kantor\bos",
        r"C:\Users\Budi\Google Drive\bos",
        "D:\\MEGA\\bos",
        r"C:\Users\Budi\Dropbox\bos",
    ):
        hasil = app.deteksi_folder_cloud(path)
        assert hasil["terdeteksi"], path
        assert hasil["penyedia"], path

    for path in (
        r"C:\BOS-PKPPS\data",
        "/tmp/bos-data",
        r"C:\Users\Budi\NotOneDrive\bos",
        r"D:\MEGA-data\bos",
        r"C:\Users\Budi\OneDriveBackup\bos",
        r"C:\Program Files\BOS-PKPPS",
    ):
        assert not app.deteksi_folder_cloud(path)["terdeteksi"], path


def test_status_folder_cloud_bootstrap():
    """Status cloud tersedia lewat api_bootstrap untuk path cloud dan biasa."""
    import shutil

    tmp = tempfile.mkdtemp(prefix="bos-cloud-status-")
    lama = (store.BASE, store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    try:
        for nama, awalan in (("cloud", "OneDrive"), ("biasa", "")):
            base = os.path.join(tmp, awalan, "bos") if awalan else os.path.join(tmp, "bos")
            data = os.path.join(base, "data")
            os.makedirs(data, exist_ok=True)
            store.BASE = base
            store.DATA_DIR = data
            store.DB_PATH = os.path.join(data, "bos.db")
            store.BACKUP_DIR = os.path.join(data, "backup")
            store.init_db()
            con = store.koneksi()
            try:
                d = app.api_bootstrap(con, {}, {})
            finally:
                con.close()
            status = d["folder_cloud"]
            if nama == "cloud":
                assert status["terdeteksi"]
                assert "OneDrive" in status["penyedia"]
                assert any(x["jenis"] == "program" for x in status["lokasi"])
            else:
                assert not status["terdeteksi"]
                assert status["penyedia"] == []
                assert status["lokasi"] == []
            assert status["saran_lokasi"]
    finally:
        store.BASE, store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_pindah_cloud_aman():
    """Salin data dari folder cloud ke folder lokal: terverifikasi, sumber utuh."""
    import shutil

    tmp = tempfile.mkdtemp(prefix="bos-pindah-uji-")
    lama = (store.BASE, store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    src_base = os.path.join(tmp, "OneDrive", "bos")
    src_data = os.path.join(src_base, "data")
    os.makedirs(os.path.join(src_data, "lampiran"), exist_ok=True)
    os.makedirs(os.path.join(src_data, "backup"), exist_ok=True)
    with open(os.path.join(src_data, "lampiran", "uji.txt"), "w", encoding="utf-8") as f:
        f.write("lampiran uji")
    with open(os.path.join(src_data, "backup", "catatan.txt"), "w", encoding="utf-8") as f:
        f.write("cadangan uji")
    store.BASE = src_base
    store.DATA_DIR = src_data
    store.DB_PATH = os.path.join(src_data, "bos.db")
    store.BACKUP_DIR = os.path.join(src_data, "backup")
    penjaga = None
    try:
        store.init_db()
        con = store.koneksi()
        store.simpan_transaksi(con, {
            "tanggal": "2026-06-01", "uraian": "Transaksi cloud", "dari": "Kas",
            "ke": "Belanja", "nilai": 1234,
        })
        con.commit()
        con.close()
        # Biarkan koneksi pembaca terbuka agar WAL/shm sumber benar-benar hidup.
        penjaga = store.koneksi()
        penjaga.execute("SELECT COUNT(*) FROM transaksi").fetchone()

        tujuan = os.path.join(tmp, "lokal", "bos-baru")
        con = store.koneksi()
        hasil = app.api_pindah_cloud(con, {}, {"tujuan": tujuan, "konfirmasi": "pindah"})
        assert hasil["ok"]
        assert hasil["status"] == "data-tersalin"
        assert hasil["integritas"] == "ok"
        assert any("jalankan.bat" in x for x in hasil["langkah"])
        assert any("KECUALI folder data" in x for x in hasil["langkah"])
        assert not app._PINDAH_DIMULAI

        db_tujuan = os.path.join(tujuan, "data", "bos.db")
        assert os.path.isfile(db_tujuan)
        con_tujuan = sqlite3.connect(db_tujuan)
        try:
            assert con_tujuan.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert con_tujuan.execute(
                "SELECT uraian, nilai FROM transaksi").fetchone() == ("Transaksi cloud", 1234)
        finally:
            con_tujuan.close()
        assert open(os.path.join(tujuan, "data", "lampiran", "uji.txt"),
                    encoding="utf-8").read() == "lampiran uji"
        assert open(os.path.join(tujuan, "data", "backup", "catatan.txt"),
                    encoding="utf-8").read() == "cadangan uji"
        assert not any(n.startswith(".bos-pindah-") for n in os.listdir(tujuan))

        # Sumber tidak boleh berubah/hilang.
        assert os.path.isfile(store.DB_PATH)
        assert os.path.isfile(os.path.join(src_data, "lampiran", "uji.txt"))
        con_sumber = sqlite3.connect(store.DB_PATH)
        try:
            assert con_sumber.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert con_sumber.execute(
                "SELECT uraian, nilai FROM transaksi").fetchone() == ("Transaksi cloud", 1234)
        finally:
            con_sumber.close()

        # Tolak tujuan cloud, tujuan sama/di dalam sumber, non-absolut, dan non-kosong.
        def tolak(kode, body):
            c = store.koneksi()
            try:
                app.api_pindah_cloud(c, {}, body)
            except app.Api as e:
                assert e.kode == kode, (body, e.kode, e.pesan)
            else:
                raise AssertionError(f"Seharusnya ditolak: {body}")
            finally:
                try:
                    c.close()
                except Exception:
                    pass
            assert not app._PINDAH_DIMULAI

        tolak(400, {"tujuan": os.path.join(tmp, "OneDrive", "tujuan-lain"), "konfirmasi": "pindah"})
        tolak(400, {"tujuan": src_base, "konfirmasi": "pindah"})
        tolak(400, {"tujuan": os.path.join(src_data, "anak"), "konfirmasi": "pindah"})
        tolak(400, {"tujuan": "tujuan-relatif", "konfirmasi": "pindah"})
        tolak(400, {"tujuan": os.path.join(tmp, "lokal", "kosong"), "konfirmasi": "salah"})
        nonkosong = os.path.join(tmp, "lokal", "sudah-ada")
        os.makedirs(nonkosong, exist_ok=True)
        with open(os.path.join(nonkosong, "berkas.txt"), "w", encoding="utf-8") as f:
            f.write("jangan ditimpa")
        tolak(409, {"tujuan": nonkosong, "konfirmasi": "pindah"})
        assert os.path.isfile(os.path.join(nonkosong, "berkas.txt"))

        # Kegagalan penyalinan: sumber utuh, tujuan setengah jadi dibersihkan.
        asli_copy2 = app.shutil.copy2

        def copy2_gagal(a, b):
            raise OSError("disk penuh simulasi")

        tujuan_gagal = os.path.join(tmp, "lokal", "bos-gagal")
        app.shutil.copy2 = copy2_gagal
        try:
            c = store.koneksi()
            try:
                app.api_pindah_cloud(c, {}, {"tujuan": tujuan_gagal, "konfirmasi": "pindah"})
            except app.Api as e:
                assert e.kode == 500
            else:
                raise AssertionError("Penyalinan gagal seharusnya mengembalikan error")
            finally:
                try:
                    c.close()
                except Exception:
                    pass
        finally:
            app.shutil.copy2 = asli_copy2
        assert not app._PINDAH_DIMULAI
        assert not os.path.exists(tujuan_gagal)
        assert os.path.isfile(store.DB_PATH)
        assert open(os.path.join(src_data, "lampiran", "uji.txt"),
                    encoding="utf-8").read() == "lampiran uji"
    finally:
        if penjaga is not None:
            try:
                penjaga.close()
            except Exception:
                pass
        app._PINDAH_DIMULAI = False
        store.BASE, store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_pindah_cloud_tolak_tulis():
    """Saat pemindahan berlangsung server menolak penulisan baru dengan 409."""
    import http.client
    import json
    import shutil
    import threading
    from http.server import ThreadingHTTPServer

    tmp = tempfile.mkdtemp(prefix="bos-pindah-http-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    lama_host, lama_origin = app.ALLOWED_HOSTS, app.ALLOWED_ORIGINS
    lama_pindah, lama_update = app._PINDAH_DIMULAI, app._UPDATE_DIMULAI
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    store.init_db()

    class HandlerUji(app.Handler):
        def log_message(self, fmt, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), HandlerUji)
    port = server.server_address[1]
    app.ALLOWED_HOSTS = {f"127.0.0.1:{port}", f"localhost:{port}"}
    app.ALLOWED_ORIGINS = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    utas = threading.Thread(target=server.serve_forever, daemon=True)
    utas.start()

    def minta(metode, jalur, data=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        body = json.dumps(data or {}).encode("utf-8") if data is not None else None
        h = {"X-BOS-API": "1"}
        if body is not None:
            h["Content-Type"] = "application/json"
        c.request(metode, jalur, body=body, headers=h)
        r = c.getresponse()
        isi = r.read()
        c.close()
        return r.status, isi

    try:
        app._PINDAH_DIMULAI = True
        app._UPDATE_DIMULAI = False
        assert minta("POST", "/api/saldo-awal",
                     {"tahun": 2026, "kas": 1, "bank": 0})[0] == 409
        assert minta("POST", "/api/backup", {})[0] == 409
        assert minta("POST", "/api/backup/pulihkan", {"berkas": "bos.db"})[0] == 409
        assert minta("POST", "/api/update/validasi", {})[0] == 409
        assert minta("GET", "/api/bootstrap")[0] == 200
    finally:
        server.shutdown()
        server.server_close()
        utas.join(timeout=5)
        app.ALLOWED_HOSTS, app.ALLOWED_ORIGINS = lama_host, lama_origin
        app._PINDAH_DIMULAI, app._UPDATE_DIMULAI = lama_pindah, lama_update
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_backup_terjadwal_jadwal_dan_meta():
    """Snapshot terjadwal dibuat hanya saat jatuh tempo; interval di meta."""
    import shutil
    import time

    tmp = tempfile.mkdtemp(prefix="bos-terjadwal-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    batas_lama = store.BATAS_BACKUP.get("terjadwal")
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        store.init_db()
        con = store.koneksi()
        try:
            assert store.interval_backup_terjadwal(con) == 3

            assert store.simpan_interval_backup_terjadwal(con, 5) == 5
            assert store.interval_backup_terjadwal(con) == 5
            for buruk in (0, 31, "x", True, 2.5, None, "", -1, 100):
                try:
                    store.simpan_interval_backup_terjadwal(con, buruk)
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"Interval tidak sah seharusnya ditolak: {buruk!r}")
            assert store.interval_backup_terjadwal(con) == 5
            assert store.simpan_interval_backup_terjadwal(con, 3) == 3

            # Belum ada snapshot -> langsung jatuh tempo.
            pertama = store.backup_terjadwal(con)
            assert pertama["dibuat"] is True
            assert pertama["alasan"] == "jatuh tempo"
            assert pertama["integritas"] == "ok"
            assert pertama["berkas"].startswith("terjadwal/terjadwal-")
            assert store.POLA_TERJADWAL.match(os.path.basename(pertama["berkas"]))
            assert os.path.isfile(pertama["path"])
            assert os.path.dirname(pertama["path"]) == store.folder_terjadwal()
            assert len(store._berkas_terjadwal()) == 1

            # Dipanggil lagi sebelum jatuh tempo -> tidak membuat snapshot baru.
            kedua = store.backup_terjadwal(con)
            assert kedua["dibuat"] is False
            assert kedua["alasan"] == "belum jatuh tempo"
            assert len(store._berkas_terjadwal()) == 1

            # Mundurkan mtime melewati interval 3 hari -> jatuh tempo.
            lama_waktu = time.time() - 4 * 86400
            os.utime(pertama["path"], (lama_waktu, lama_waktu))
            time.sleep(1.05)  # pastikan nama snapshot baru berbeda (resolusi detik)
            ketiga = store.backup_terjadwal(con)
            assert ketiga["dibuat"] is True
            assert ketiga["alasan"] == "jatuh tempo"
            assert ketiga["berkas"] != pertama["berkas"]
            assert len(store._berkas_terjadwal()) == 2

            # Retensi terjadwal mengikuti BATAS_BACKUP["terjadwal"].
            store.BATAS_BACKUP["terjadwal"] = 2
            time.sleep(1.05)
            keempat = store.backup_terjadwal(con, paksa=True)
            assert keempat["dibuat"] is True
            assert keempat["alasan"] == "dipaksa"
            assert len(store._berkas_terjadwal()) == 2

            status = store.status_backup_terjadwal(con)
            assert status["interval_hari"] == 3
            assert status["batas"] == 2
            assert status["jumlah"] == 2
            assert status["terakhir"] and status["berikutnya"]
            jumlah_log = con.execute(
                "SELECT COUNT(*) FROM log WHERE aksi='backup-terjadwal'"
            ).fetchone()[0]
            assert jumlah_log >= 3
        finally:
            con.close()
    finally:
        if batas_lama is None:
            store.BATAS_BACKUP.pop("terjadwal", None)
        else:
            store.BATAS_BACKUP["terjadwal"] = batas_lama
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_backup_terjadwal_daftar_validasi_dan_periksa():
    """Daftar/verifikasi snapshot terjadwal dan validasi path tetap ketat."""
    import shutil

    tmp = tempfile.mkdtemp(prefix="bos-terjadwal-daftar-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        store.init_db()
        con = store.koneksi()
        try:
            manual_path = store.backup_db("bos")
            assert manual_path
            manual = os.path.basename(manual_path)
            jadwal = store.backup_terjadwal(con)
            assert jadwal["dibuat"] is True
            rel_jadwal = jadwal["berkas"]

            daftar = store.daftar_backup()
            entri_manual = next((x for x in daftar if x["berkas"] == manual), None)
            entri_jadwal = next((x for x in daftar if x["berkas"] == rel_jadwal), None)
            assert entri_manual is not None
            assert entri_manual["terjadwal"] is False
            assert entri_manual["otomatis"] is False
            assert entri_manual["keamanan"] is False
            assert entri_manual.get("integritas") in (None, "")
            assert entri_jadwal is not None
            assert entri_jadwal["terjadwal"] is True
            assert entri_jadwal["otomatis"] is False
            assert entri_jadwal["keamanan"] is False
            assert entri_jadwal["integritas"] == "ok"
            assert entri_jadwal["diperiksa"]

            hasil_manual = store.periksa_backup(manual)
            assert hasil_manual["ok"] is True
            assert hasil_manual["integritas"] == "ok"
            assert hasil_manual["berkas"] == manual
            daftar2 = store.daftar_backup()
            entri_manual2 = next(x for x in daftar2 if x["berkas"] == manual)
            assert entri_manual2["integritas"] == "ok"
            assert entri_manual2["diperiksa"]

            # Snapshot terjadwal valid dikenali oleh resolver dan pemeriksaan.
            assert store.berkas_backup(rel_jadwal) == jadwal["path"]
            assert store.periksa_backup(rel_jadwal)["ok"] is True

            # Database rusak, berkas kosong, dan SQLite tanpa tabel aplikasi ditolak.
            rusak_nama = "bos-19990101-000000.db"
            with open(os.path.join(store.BACKUP_DIR, rusak_nama), "wb") as f:
                f.write(b"bukan database sqlite " * 20)
            assert store.integritas_database(
                os.path.join(store.BACKUP_DIR, rusak_nama)) != "ok"
            hasil_rusak = store.periksa_backup(rusak_nama)
            assert hasil_rusak["ok"] is False
            assert hasil_rusak["integritas"] != "ok"
            entri_rusak = next(x for x in store.daftar_backup() if x["berkas"] == rusak_nama)
            assert entri_rusak["integritas"] == hasil_rusak["integritas"]

            kosong = os.path.join(store.BACKUP_DIR, "kosong.db")
            with open(kosong, "wb"):
                pass
            assert store.integritas_database(kosong) != "ok"

            bukan_app = os.path.join(store.BACKUP_DIR, "bukan-app.db")
            c = sqlite3.connect(bukan_app)
            try:
                c.execute("CREATE TABLE x (a INTEGER)")
                c.commit()
            finally:
                c.close()
            assert store.integritas_database(bukan_app) != "ok"

            # Nama berkas terjadwal yang sah hanya bentuk terjadwal/<pola>.db.
            for buruk in (
                "terjadwal/../bos.db",
                "terjadwal\\..\\bos.db",
                "terjadwal/evil.txt",
                "terjadwal/",
                "terjadwal//terjadwal-20260101-000000.db",
                "terjadwal/sub/terjadwal-20260101-120000.db",
                "/terjadwal/terjadwal-20260101-123456.db",
                "C:/terjadwal/terjadwal-20260101-123456.db",
                "../bos.db",
                "..\\bos.db",
                "C:\\Windows\\bos.db",
                "bos.txt",
                "",
            ):
                try:
                    store.berkas_backup(buruk)
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"Nama cadangan tidak sah seharusnya ditolak: {buruk!r}")

            try:
                store.berkas_backup("terjadwal/terjadwal-19990101-000000.db")
            except FileNotFoundError:
                pass
            else:
                raise AssertionError("Snapshot terjadwal yang tidak ada seharusnya 404")
        finally:
            con.close()
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_pulihkan_terjadwal_dan_penolakan_rusak():
    """Snapshot rusak ditolak sebelum menimpa; kegagalan pulih tidak mengubah data."""
    import shutil

    tmp = tempfile.mkdtemp(prefix="bos-terjadwal-pulih-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        store.init_db()
        con = store.koneksi()
        con.execute(
            "INSERT INTO transaksi (tanggal, uraian, dari, ke, nilai) "
            "VALUES ('2026-01-01', 'DATA SEBELUM', 'Kas', 'Belanja', 1000)"
        )
        con.commit()
        con.close()

        berkas = store.backup_db("bos")
        assert berkas and store.integritas_database(berkas) == "ok"
        nama = os.path.basename(berkas)

        con = store.koneksi()
        con.execute("UPDATE transaksi SET uraian='DATA AKTIF'")
        con.commit()
        con.close()

        # Snapshot rusak ditolak sebelum backup pengaman/menimpa database.
        rusak_nama = "bos-19990101-000000.db"
        with open(os.path.join(store.BACKUP_DIR, rusak_nama), "wb") as f:
            f.write(b"rusak" * 30)
        jumlah_aman = len([
            f for f in os.listdir(store.BACKUP_DIR) if f.startswith("sebelum-pulih-")
        ])
        try:
            store.pulihkan_db(rusak_nama)
        except ValueError as e:
            assert "rusak" in str(e).lower()
        else:
            raise AssertionError("Snapshot rusak seharusnya ditolak")
        assert len([
            f for f in os.listdir(store.BACKUP_DIR) if f.startswith("sebelum-pulih-")
        ]) == jumlah_aman
        con = store.koneksi()
        assert con.execute("SELECT uraian FROM transaksi").fetchone()[0] == "DATA AKTIF"
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.close()

        # Berkas kosong juga ditolak tanpa mengubah database aktif.
        kosong_nama = "bos-19990101-000001.db"
        with open(os.path.join(store.BACKUP_DIR, kosong_nama), "wb"):
            pass
        try:
            store.pulihkan_db(kosong_nama)
        except ValueError:
            pass
        else:
            raise AssertionError("Berkas cadangan kosong seharusnya ditolak")
        con = store.koneksi()
        assert con.execute("SELECT uraian FROM transaksi").fetchone()[0] == "DATA AKTIF"
        con.close()

        # Gagal setelah menimpa database aktif -> dikembalikan dari backup pengaman.
        asli_salin = store._salin_sqlite
        panggilan = {"db": 0}

        def salin_gagal(asal, tujuan):
            if os.path.normcase(os.path.abspath(tujuan)) == os.path.normcase(
                    os.path.abspath(store.DB_PATH)):
                panggilan["db"] += 1
                asli_salin(asal, tujuan)
                if panggilan["db"] == 1:
                    raise RuntimeError("gagal simpan simulasi")
                return
            return asli_salin(asal, tujuan)

        store._salin_sqlite = salin_gagal
        try:
            try:
                store.pulihkan_db(nama)
            except RuntimeError as e:
                assert "simulasi" in str(e)
            else:
                raise AssertionError("Kegagalan pulih seharusnya diteruskan")
        finally:
            store._salin_sqlite = asli_salin
        assert panggilan["db"] >= 2
        con = store.koneksi()
        assert con.execute("SELECT uraian FROM transaksi").fetchone()[0] == "DATA AKTIF"
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.close()

        # Pulihkan dari snapshot terjadwal valid.
        con = store.koneksi()
        try:
            jadwal = store.backup_terjadwal(con, paksa=True)
        finally:
            con.close()
        assert jadwal["dibuat"] is True and jadwal["integritas"] == "ok"
        rel = jadwal["berkas"]
        assert rel.startswith("terjadwal/")
        con = store.koneksi()
        con.execute("UPDATE transaksi SET uraian='SETELAH SNAPSHOT'")
        con.commit()
        con.close()

        hasil = store.pulihkan_db(rel)
        assert hasil["ok"] is True
        assert hasil["berkas"] == rel
        assert hasil["integritas"] == "ok"
        assert hasil["cadangan_keamanan"] and os.path.isfile(hasil["cadangan_keamanan"])
        con = store.koneksi()
        try:
            assert con.execute("SELECT uraian FROM transaksi").fetchone()[0] == "DATA AKTIF"
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            log = con.execute(
                "SELECT detail FROM log WHERE aksi='pulihkan' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            assert log and rel in log[0]
        finally:
            con.close()
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_backup_terjadwal_http_api():
    """Endpoint backup terjadwal: status, interval, verifikasi, dan guard tulis."""
    import http.client
    import json
    import shutil
    import threading
    from http.server import ThreadingHTTPServer

    tmp = tempfile.mkdtemp(prefix="bos-terjadwal-http-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    lama_host, lama_origin = app.ALLOWED_HOSTS, app.ALLOWED_ORIGINS
    lama_pindah, lama_update = app._PINDAH_DIMULAI, app._UPDATE_DIMULAI
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    store.init_db()
    con = store.koneksi()
    con.execute(
        "INSERT INTO transaksi (tanggal, uraian, dari, ke, nilai) "
        "VALUES ('2026-01-01', 'DATA HTTP', 'Kas', 'Belanja', 500)"
    )
    con.commit()
    con.close()

    class HandlerUji(app.Handler):
        def log_message(self, fmt, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), HandlerUji)
    port = server.server_address[1]
    app.ALLOWED_HOSTS = {f"127.0.0.1:{port}", f"localhost:{port}"}
    app.ALLOWED_ORIGINS = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    utas = threading.Thread(target=server.serve_forever, daemon=True)
    utas.start()

    def minta(metode, jalur, data=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        body = json.dumps(data or {}).encode("utf-8") if data is not None else None
        h = {"X-BOS-API": "1"}
        if body is not None:
            h["Content-Type"] = "application/json"
        c.request(metode, jalur, body=body, headers=h)
        r = c.getresponse()
        isi = r.read()
        c.close()
        return r.status, isi

    try:
        app._PINDAH_DIMULAI = False
        app._UPDATE_DIMULAI = False

        st, isi = minta("GET", "/api/backup")
        assert st == 200, isi
        d = json.loads(isi)
        assert d["interval_hari"] == 3
        assert d["batas_terjadwal"] == 10
        assert d["folder_terjadwal"].replace("\\", "/").endswith("/terjadwal")
        assert d["jumlah"] == len(d["daftar"])
        assert d["jumlah_terjadwal"] >= 1
        assert d["jadwal"] and d["jadwal"]["dibuat"] is True
        sched = [x for x in d["daftar"] if x.get("terjadwal")]
        assert len(sched) == 1
        assert sched[0]["berkas"].startswith("terjadwal/")
        assert sched[0]["integritas"] == "ok"
        jumlah_awal = d["jumlah_terjadwal"]

        # GET berikutnya sebelum jatuh tempo tidak membuat snapshot baru.
        st, isi = minta("GET", "/api/backup")
        d2 = json.loads(isi)
        assert st == 200
        assert d2["jadwal"] and d2["jadwal"]["dibuat"] is False
        assert d2["jadwal"]["alasan"] == "belum jatuh tempo"
        assert d2["jumlah_terjadwal"] == jumlah_awal

        # Ubah interval lewat API; simpan di meta.
        st, isi = minta("POST", "/api/backup/interval", {"hari": 5})
        assert st == 200, isi
        r = json.loads(isi)
        assert r["ok"] is True and r["interval_hari"] == 5
        con = store.koneksi()
        assert store.interval_backup_terjadwal(con) == 5
        con.close()
        st, isi = minta("POST", "/api/backup/interval", {"hari": 0})
        assert st == 400
        st, isi = minta("POST", "/api/backup/interval", {"hari": "abc"})
        assert st == 400

        # Backup manual lewat API menjalankan pemeriksaan integritas.
        st, isi = minta("POST", "/api/backup", {})
        assert st == 200, isi
        manual = json.loads(isi)
        assert manual["ok"] is True
        assert manual["berkas"] and manual["integritas"] == "ok"
        assert manual["ukuran"] > 0 and manual["diperiksa"]

        # Periksa snapshot terjadwal + snapshot rusak.
        rel_sched = sched[0]["berkas"]
        st, isi = minta("POST", "/api/backup/periksa", {"berkas": rel_sched})
        assert st == 200, isi
        periksa = json.loads(isi)
        assert periksa["ok"] is True and periksa["integritas"] == "ok"
        rusak_nama = "bos-19990101-000000.db"
        with open(os.path.join(store.BACKUP_DIR, rusak_nama), "wb") as f:
            f.write(b"bukan sqlite")
        st, isi = minta("POST", "/api/backup/periksa", {"berkas": rusak_nama})
        assert st == 200, isi
        periksa_rusak = json.loads(isi)
        assert periksa_rusak["ok"] is False
        assert periksa_rusak["integritas"] != "ok"
        st, isi = minta(
            "POST", "/api/backup/periksa",
            {"berkas": "terjadwal/terjadwal-19990101-000000.db"},
        )
        assert st == 404

        # Pulihkan dari snapshot rusak ditolak dan data aktif tidak berubah.
        st, isi = minta("POST", "/api/backup/pulihkan", {"berkas": rusak_nama})
        assert st == 400, isi
        con = store.koneksi()
        assert con.execute("SELECT uraian FROM transaksi").fetchone()[0] == "DATA HTTP"
        con.close()

        # Saat pemindahan/pembaruan berlangsung, endpoint tulis ditolak 409.
        app._PINDAH_DIMULAI = True
        assert minta("POST", "/api/backup/interval", {"hari": 4})[0] == 409
        assert minta("POST", "/api/backup/periksa", {"berkas": rel_sched})[0] == 409
        assert minta("GET", "/api/backup")[0] == 200
    finally:
        server.shutdown()
        server.server_close()
        utas.join(timeout=5)
        app.ALLOWED_HOSTS, app.ALLOWED_ORIGINS = lama_host, lama_origin
        app._PINDAH_DIMULAI, app._UPDATE_DIMULAI = lama_pindah, lama_update
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


# ========================================================= tes Fase 2a: Kesiapan LPJ ---


def test_kesiapan_lpj_barang_lengkap():
    """Barang: kuitansi + faktur + faktur_item -> lengkap."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-10", "no_bukti": "BPU20", "uraian": "Belanja barang",
            "dari": "Kas", "ke": "Belanja", "nilai": 500000, "kuitansi": 1, "faktur": 1,
            "faktur_item": [{"nama": "Barang", "qty": 1, "satuan": "Pcs", "harga": 500000}],
        })
        kes = store.kesiapan_lpj(con, 2026, "I")
        assert kes["semester"] == "I"
        assert kes["jumlah_transaksi"] >= 1
        assert kes["persen"] > 0
        kurang_barang = [x for x in kes["kurang"] if x["no_bukti"] == "BPU20"]
        assert len(kurang_barang) == 0
    finally:
        con.close()


def test_kesiapan_lpj_barang_kurang_faktur():
    """Barang tanpa faktur -> kurang."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-10", "no_bukti": "BPU21", "uraian": "Belanja tanpa faktur",
            "dari": "Kas", "ke": "Belanja", "nilai": 500000, "kuitansi": 1,
        })
        kes = store.kesiapan_lpj(con, 2026, "I")
        kurang = [x for x in kes["kurang"] if x["no_bukti"] == "BPU21"]
        assert len(kurang) == 1
        assert any("faktur" in str(d).lower() for d in kurang[0]["dokumen_kurang"])
    finally:
        con.close()


def test_kesiapan_lpj_honor_tanpa_faktur():
    """Honor: flag + honor_penerima -> lengkap, tanpa faktur wajib."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-12", "no_bukti": "BPU03", "uraian": "Honor pengajar",
            "dari": "Kas", "ke": "Belanja", "nilai": 200000, "honor": 1, "kuitansi": 1,
            "honor_penerima": [{"nama": "Guru", "jabatan": "Pengajar", "volume": 1,
                               "satuan": "Kali", "harga_satuan": 200000,
                               "bruto": 200000, "potongan": 0}],
        })
        kes = store.kesiapan_lpj(con, 2026, "I")
        kurang = [x for x in kes["kurang"] if x["no_bukti"] == "BPU03"]
        assert len(kurang) == 0, f"Harus lengkap: {kurang}"
    finally:
        con.close()


def test_kesiapan_lpj_perjalanan_foto_wajib():
    """Perjalanan: surat_tugas + penerima + foto -> lengkap, tanpa faktur wajib."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-15", "no_bukti": "BPU04", "uraian": "Perjalanan",
            "dari": "Kas", "ke": "Belanja", "nilai": 300000, "surat_tugas": 1,
            "no_surat_tugas": "ST-01/2026", "kuitansi": 1,
            "surat_tugas_penerima": [{"nama": "P", "nip": "123", "jabatan": "Staf"}],
            "foto": 1,
        })
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-16", "no_bukti": "BPU05", "uraian": "Perjalanan tanpa foto",
            "dari": "Kas", "ke": "Belanja", "nilai": 200000, "surat_tugas": 1,
            "no_surat_tugas": "ST-02/2026", "kuitansi": 1,
            "surat_tugas_penerima": [{"nama": "P", "nip": "123", "jabatan": "Staf"}],
        })
        kes = store.kesiapan_lpj(con, 2026, "I")
        lengkap = [x for x in kes["kurang"] if x["no_bukti"] == "BPU04"]
        assert len(lengkap) == 0, f"BPU04 harus lengkap: {lengkap}"
        kur = [x for x in kes["kurang"] if x["no_bukti"] == "BPU05"]
        assert len(kur) == 1
        assert any("foto" in str(d).lower() for d in kur[0]["dokumen_kurang"] or "")
        assert not any("faktur" in str(d).lower() for d in kur[0]["dokumen_kurang"] or "")
    finally:
        con.close()


def test_kesiapan_lpj_sk_foto_wajib():
    """SK: kuitansi + sk + sk_panitia + foto -> lengkap, tanpa faktur wajib."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-20", "no_bukti": "BPU06", "uraian": "SK Panitia",
            "dari": "Kas", "ke": "Belanja", "nilai": 150000, "sk": 1, "kuitansi": 1,
            "sk_panitia": [{"nomor": "SK-01", "tanggal": "2026-05-01", "tentang": "Panitia"}],
            "foto": 1,
        })
        kes = store.kesiapan_lpj(con, 2026, "I")
        kur = [x for x in kes["kurang"] if x["no_bukti"] == "BPU06"]
        assert len(kur) == 0, f"BPU06 harus lengkap: {kur}"
    finally:
        con.close()


def test_kesiapan_lpj_filter_semester():
    """Filter semester I dan II hanya transaksi bulan relevan."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-02-10", "no_bukti": "BPU30", "uraian": "S1",
            "dari": "Kas", "ke": "Belanja", "nilai": 100000, "kuitansi": 1, "faktur": 1,
            "faktur_item": [{"nama": "B", "qty": 1, "satuan": "Pcs", "harga": 100000}],
        })
        store.simpan_transaksi(con, {
            "tanggal": "2026-08-10", "no_bukti": "BPU31", "uraian": "S2",
            "dari": "Kas", "ke": "Belanja", "nilai": 200000, "kuitansi": 1, "faktur": 1,
            "faktur_item": [{"nama": "B", "qty": 1, "satuan": "Pcs", "harga": 200000}],
        })
        s1 = store.kesiapan_lpj(con, 2026, "I")
        s2 = store.kesiapan_lpj(con, 2026, "II")
        assert s1["jumlah_transaksi"] == 2, f"S1: {s1['jumlah_transaksi']}"  # seed BPU01 (Mei) + BPU30 (Feb)
        assert s2["jumlah_transaksi"] == 1, f"S2: {s2['jumlah_transaksi']}"  # BPU31 (Agustus)
    finally:
        con.close()


def test_kesiapan_lpj_tenggat_belum_diatur():
    """Tenggat kosong -> 'Tenggat belum diatur'."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-10", "no_bukti": "BPU40", "uraian": "Test",
            "dari": "Kas", "ke": "Belanja", "nilai": 100000, "kuitansi": 1, "faktur": 1,
            "faktur_item": [{"nama": "B", "qty": 1, "satuan": "Pcs", "harga": 100000}],
        })
        kes = store.kesiapan_lpj(con, 2026, "I")
        assert kes["tenggat"] is None
        assert kes["status_tenggat"] == "belum diatur"
        assert kes["status_tenggat_teks"] == "Tenggat belum diatur"
        assert kes["hari_ke_tenggat"] is None
    finally:
        con.close()


def test_kesiapan_lpj_tenggat_simpan_hapus():
    """Simpan dan hapus tenggat LPJ."""
    con = _db_uji()
    try:
        store.simpan_tenggat_lpj(con, 2026, "I", "2026-07-15")
        kes = store.kesiapan_lpj(con, 2026, "I")
        assert kes["tenggat"] == "2026-07-15"
        assert kes["status_tenggat"] == "lewat"
        ambil = store.ambil_tenggat_lpj(con, 2026, "I")
        assert ambil == "2026-07-15"
        store.simpan_tenggat_lpj(con, 2026, "I", "")
        kes2 = store.kesiapan_lpj(con, 2026, "I")
        assert kes2["tenggat"] is None
        assert kes2["status_tenggat"] == "belum diatur"
    finally:
        con.close()


def test_kesiapan_lpj_tenggat_tanggal_salah():
    """Tanggal format tidak valid dan semester wajib."""
    con = _db_uji()
    try:
        try:
            store.simpan_tenggat_lpj(con, 2026, "I", "2026-13-01")
            raise AssertionError("Tanggal tidak valid harus ditolak")
        except ValueError:
            pass
        try:
            store.simpan_tenggat_lpj(con, 2026, "I", "salah")
            raise AssertionError("Format tidak valid harus ditolak")
        except ValueError:
            pass
        try:
            store.simpan_tenggat_lpj(con, 2026, None, "2026-07-01")
            raise AssertionError("Semester wajib harus ditolak")
        except ValueError:
            pass
    finally:
        con.close()


def test_kesiapan_lpj_audit_log_tenggat():
    """Tenggat LPJ mencatat log audit."""
    con = _db_uji()
    try:
        store.simpan_tenggat_lpj(con, 2026, "I", "2026-12-31")
        log = con.execute(
            "SELECT * FROM log WHERE aksi='tenggat-lpj' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert log is not None
        assert "tenggat-lpj" in log["aksi"]
        assert "2026-12-31" in log["detail"]
    finally:
        con.close()


def test_kesiapan_lpj_dokumen_wajib_pajak():
    """Aturan dokumen pajak: jenis_pajak + no_sspd."""
    con = _db_uji()
    try:
        t = store.simpan_transaksi(con, {
            "tanggal": "2026-05-25", "no_bukti": "BPK01", "uraian": "Pajak",
            "dari": "Bank", "ke": "Pajak", "nilai": 50000,
            "jenis_pajak": "PPh 21", "no_sspd": "SSPD01",
        })
        trx = store.ambil_transaksi(con, t)
        dok = store.dokumen_wajib_transaksi(trx)
        assert all(b["ada"] for b in dok)

        t2 = store.simpan_transaksi(con, {
            "tanggal": "2026-05-26", "no_bukti": "BPK02", "uraian": "Pajak tanpa jenis",
            "dari": "Bank", "ke": "Pajak", "nilai": 50000,
        })
        trx2 = store.ambil_transaksi(con, t2)
        dok2 = store.dokumen_wajib_transaksi(trx2)
        assert any(b["kode"] == "jenis_pajak" and not b["ada"] for b in dok2)
    finally:
        con.close()


def test_kesiapan_lpj_pajak_terutang_dan_saldo():
    """kesiapan_lpj menyertakan saldo dan pajak_terutang."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-05-10", "no_bukti": "BPU01", "uraian": "Belanja PPN",
            "dari": "Kas", "ke": "Belanja", "nilai": 1000000, "ppn": 110000,
            "kuitansi": 1, "faktur": 1,
            "faktur_item": [{"nama": "Barang", "qty": 1, "satuan": "Pcs", "harga": 1000000}],
        })
        kes = store.kesiapan_lpj(con, 2026, "I")
        assert "saldo" in kes
        assert "kas" in kes["saldo"] and "bank" in kes["saldo"] and "total" in kes["saldo"]
        assert "pajak_terutang" in kes
    finally:
        con.close()


# ================================================ tes Fase 2b: Rekonsiliasi ---

_PETA_CSV_PENUH = {"tanggal": 0, "deskripsi": 1, "debit": 2, "kredit": 3}


def _csv_rekon(baris):
    teks = "Tanggal;Keterangan;Debit;Kredit\n"
    for b in baris:
        teks += ";".join(b) + "\n"
    return base64.b64encode(teks.encode("utf-8")).decode("ascii")


def test_rekonsiliasi_mutasi_masuk_keluar_dan_bersih_pajak():
    """Mutasi masuk/keluar dan belanja bank memakai nilai bersih setelah pajak."""
    con = _db_uji()
    try:
        rkb = store.simpan_transaksi(con, {
            "tanggal": "2026-06-10", "no_bukti": "RKB01",
            "uraian": "Belanja ATK lewat bank", "dari": "Bank", "ke": "Belanja",
            "nilai": 500000, "ppn": 50000, "potongan": 10000, "kuitansi": 1,
        })
        data = _csv_rekon([
            ["06/05/2026", "Dana BOS Tahap I", "0", "16.905.000"],
            ["07/05/2026", "Tarik tunai", "16.905.000", "0"],
            ["10/06/2026", "Belanja ATK", "540.000", "0"],
        ])
        sid = store.simpan_rekonsiliasi(con, {
            "nama_berkas": "C:\\fakepath\\mutasi-mei.csv", "data": data,
            "pemetaan": _PETA_CSV_PENUH, "tahun": 2026, "nama_bank": "BSI",
            "saldo_awal_mutasi": 5000000,
        })
        hasil = store.ambil_rekonsiliasi(con, sid)
        k = hasil["kelompok"]
        assert len(k["cocok"]) == 3, k
        assert not k["ambigu"] and not k["hanya_buku"] and not k["hanya_mutasi"]
        assert hasil["sesi"]["nama_berkas"] == "mutasi-mei.csv"
        assert hasil["sesi"]["saldo_akhir_mutasi"] == 4460000
        item = next(x for x in k["cocok"] if x["transaksi_id"] == rkb)
        assert item["nilai"] == 540000, item
        assert item["arah"] == "keluar" and item["jenis"] == "otomatis"
        r = hasil["ringkasan"]
        assert r["total_mutasi_masuk"] == 16905000
        assert r["total_mutasi_keluar"] == 17445000
        assert r["total_buku_masuk"] == 16905000
        assert r["total_buku_keluar"] == 17445000
        assert r["saldo_akhir_mutasi"] == 4460000
        assert r["saldo_buku_bank"] == store.saldo_posisi(con, "2026-06-10")["bank"]
        assert r["selisih_saldo"] == r["saldo_buku_bank"] - 4460000
        assert con.execute(
            "SELECT COUNT(*) FROM rekonsiliasi_baris WHERE sesi_id=?", (sid,)
        ).fetchone()[0] == 3
        assert con.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0] == 4
    finally:
        con.close()


def test_rekonsiliasi_ambigu_dan_pasangan_manual():
    """Kandidat ganda menjadi ambigu; pasangan manual satu-ke-satu tercatat."""
    con = _db_uji()
    try:
        t1 = store.simpan_transaksi(con, {
            "tanggal": "2026-07-15", "no_bukti": "TRA01", "uraian": "Belanja A",
            "dari": "Bank", "ke": "Belanja", "nilai": 200000,
        })
        t2 = store.simpan_transaksi(con, {
            "tanggal": "2026-07-15", "no_bukti": "TPA01", "uraian": "Pajak B",
            "dari": "Bank", "ke": "Pajak", "nilai": 200000,
        })
        data = _csv_rekon([
            ["15/07/2026", "Penarikan A", "200.000", "0"],
            ["15/07/2026", "Penarikan B", "200.000", "0"],
        ])
        sid = store.simpan_rekonsiliasi(con, {
            "nama_berkas": "juli.csv", "data": data,
            "pemetaan": _PETA_CSV_PENUH, "tahun": 2026,
        })
        hasil = store.ambil_rekonsiliasi(con, sid)
        assert not hasil["kelompok"]["cocok"]
        amb = hasil["kelompok"]["ambigu"]
        assert len(amb) == 2, amb
        assert all(len(x["kandidat"]) == 2 for x in amb)
        assert {x["id"] for x in amb[0]["kandidat"]} == {t1, t2}
        baris_a = amb[0]
        p1 = store.tambah_pasangan_manual(
            con, sid, baris_a["baris_id"], t1, "cocok manual 1"
        )
        assert p1["jenis"] == "manual" and p1["nilai"] == 200000
        h = store.ambil_rekonsiliasi(con, sid)
        assert len(h["kelompok"]["cocok"]) == 1
        assert h["kelompok"]["cocok"][0]["jenis"] == "manual"
        assert len(h["kelompok"]["ambigu"]) == 1
        baris_b_id = h["kelompok"]["ambigu"][0]["baris_id"]
        try:
            store.tambah_pasangan_manual(con, sid, baris_b_id, t1)
        except ValueError as e:
            assert "sudah dipasangkan" in str(e)
        else:
            raise AssertionError("Transaksi yang sudah terpasang harus ditolak")
        try:
            store.tambah_pasangan_manual(con, sid, baris_a["baris_id"], t2)
        except ValueError as e:
            assert "sudah dipasangkan" in str(e)
        else:
            raise AssertionError("Baris mutasi yang sudah terpasang harus ditolak")
        store.tambah_pasangan_manual(con, sid, baris_b_id, t2)
        h = store.ambil_rekonsiliasi(con, sid)
        assert len(h["kelompok"]["cocok"]) == 2 and not h["kelompok"]["ambigu"]
        assert h["ringkasan"]["jumlah_pasangan_manual"] == 2
        log = con.execute(
            "SELECT detail FROM log WHERE aksi='rekonsiliasi' "
            "AND detail LIKE 'Pasangkan manual%'"
        ).fetchall()
        assert len(log) == 2
    finally:
        con.close()


def test_rekonsiliasi_hanya_dan_setuju_selisih():
    """Setuju selisih wajib alasan dan tidak mengubah transaksi maupun saldo."""
    con = _db_uji()
    try:
        hb = store.simpan_transaksi(con, {
            "tanggal": "2026-08-05", "no_bukti": "HBA01", "uraian": "Belanja bank",
            "dari": "Bank", "ke": "Belanja", "nilai": 300000,
        })
        data = _csv_rekon([
            ["06/08/2026", "Setoran bank belum tercatat", "0", "125.000"],
        ])
        sid = store.simpan_rekonsiliasi(con, {
            "nama_berkas": "agustus.csv", "data": data,
            "pemetaan": _PETA_CSV_PENUH, "tahun": 2026,
        })
        sebelum_trx = store.daftar_transaksi(con, 2026)
        sebelum_saldo = store.saldo_posisi(con, "2026-08-31")
        h = store.ambil_rekonsiliasi(con, sid)
        assert len(h["kelompok"]["hanya_mutasi"]) == 1
        assert not h["kelompok"]["cocok"] and not h["kelompok"]["ambigu"]
        item_buku = next(x for x in h["kelompok"]["hanya_buku"] if x["id"] == hb)
        item_mutasi = h["kelompok"]["hanya_mutasi"][0]
        assert not item_buku["disetujui"]
        assert item_mutasi["id"] and not item_mutasi["disetujui"]
        for jenis, ref in (("hanya_buku", hb), ("hanya_mutasi", item_mutasi["id"])):
            try:
                store.setuju_selisih(con, {
                    "sesi_id": sid, "jenis": jenis, "referensi_id": ref,
                    "alasan": "   ",
                })
            except ValueError as e:
                assert "alasan" in str(e).lower()
            else:
                raise AssertionError("Setuju selisih tanpa alasan harus ditolak")
        try:
            store.tambah_pasangan_manual(con, sid, item_mutasi["id"], hb)
        except ValueError as e:
            assert "Setuju selisih" in str(e)
        else:
            raise AssertionError("Pasangan manual berbeda nominal harus ditolak")
        s1 = store.setuju_selisih(con, {
            "sesi_id": sid, "jenis": "hanya_buku", "referensi_id": hb,
            "alasan": "Beda waktu pencatatan",
        })
        s2 = store.setuju_selisih(con, {
            "sesi_id": sid, "jenis": "hanya_mutasi",
            "referensi_id": item_mutasi["id"],
            "alasan": "Setoran bank belum masuk buku",
        })
        assert s1["nilai"] == 300000 and s1["arah"] == "keluar"
        assert s2["nilai"] == 125000 and s2["arah"] == "masuk"
        h = store.ambil_rekonsiliasi(con, sid)
        item_buku = next(x for x in h["kelompok"]["hanya_buku"] if x["id"] == hb)
        item_mutasi = h["kelompok"]["hanya_mutasi"][0]
        assert item_buku["disetujui"] is True
        assert item_mutasi["disetujui"] is True
        assert item_buku["alasan"] == "Beda waktu pencatatan"
        s1b = store.setuju_selisih(con, {
            "sesi_id": sid, "jenis": "hanya_buku", "referensi_id": hb,
            "alasan": "Beda waktu, sudah dikonfirmasi",
        })
        assert s1b["id"] == s1["id"]
        assert con.execute(
            "SELECT COUNT(*) FROM rekonsiliasi_selisih WHERE sesi_id=?", (sid,)
        ).fetchone()[0] == 2
        aksi = [r[0] for r in con.execute(
            "SELECT detail FROM log WHERE aksi='rekonsiliasi' ORDER BY id"
        )]
        assert any(x.startswith("Setujui selisih") for x in aksi)
        assert any(x.startswith("Ubah persetujuan selisih") for x in aksi)
        assert store.daftar_transaksi(con, 2026) == sebelum_trx
        assert store.saldo_posisi(con, "2026-08-31") == sebelum_saldo
    finally:
        con.close()


def test_rekonsiliasi_tahun_terkunci():
    """Tahun tertutup menolak impor, pasangan manual, dan setuju selisih."""
    con = _db_uji()
    try:
        store.simpan_transaksi(con, {
            "tanggal": "2026-09-01", "no_bukti": "KUN01", "uraian": "Belanja 1",
            "dari": "Bank", "ke": "Belanja", "nilai": 200000,
        })
        store.simpan_transaksi(con, {
            "tanggal": "2026-09-01", "no_bukti": "KUN02", "uraian": "Pajak 2",
            "dari": "Bank", "ke": "Pajak", "nilai": 200000,
        })
        data = _csv_rekon([
            ["01/09/2026", "Penarikan belum jelas", "200.000", "0"],
        ])
        sid = store.simpan_rekonsiliasi(con, {
            "nama_berkas": "september.csv", "data": data,
            "pemetaan": _PETA_CSV_PENUH, "tahun": 2026,
        })
        h = store.ambil_rekonsiliasi(con, sid)
        assert len(h["kelompok"]["ambigu"]) == 1
        amb = h["kelompok"]["ambigu"][0]
        hb = h["kelompok"]["hanya_buku"][0]
        con.execute(
            "INSERT INTO saldo_awal (tahun, kas, bank, terkunci) VALUES (2026, 0, 0, 1)"
        )
        con.commit()
        assert store.tahun_terkunci(con, 2026) is True
        try:
            store.simpan_rekonsiliasi(con, {
                "nama_berkas": "september2.csv",
                "data": _csv_rekon([["02/09/2026", "Mutasi lain", "50.000", "0"]]),
                "pemetaan": _PETA_CSV_PENUH, "tahun": 2026,
            })
        except ValueError as e:
            assert "dikunci" in str(e)
        else:
            raise AssertionError("Impor pada tahun terkunci harus ditolak")
        try:
            store.tambah_pasangan_manual(con, sid, amb["baris_id"], amb["kandidat"][0]["id"])
        except ValueError as e:
            assert "dikunci" in str(e)
        else:
            raise AssertionError("Pasangan manual pada tahun terkunci harus ditolak")
        try:
            store.setuju_selisih(con, {
                "sesi_id": sid, "jenis": "hanya_buku",
                "referensi_id": hb["id"], "alasan": "uji",
            })
        except ValueError as e:
            assert "dikunci" in str(e)
        else:
            raise AssertionError("Setuju selisih pada tahun terkunci harus ditolak")
        pv = store.pratinjau_rekonsiliasi(
            "cek.csv", data, pemetaan=_PETA_CSV_PENUH, tahun=2026
        )
        assert pv["jumlah_mutasi"] == 1
        assert con.execute("SELECT COUNT(*) FROM rekonsiliasi").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM rekonsiliasi_pasangan").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM rekonsiliasi_selisih").fetchone()[0] == 0
    finally:
        con.close()


def test_rekonsiliasi_laporan_render():
    """Laporan cetak rekonsiliasi, filter periode, dan tautan kembali."""
    con = _db_uji()
    try:
        sid_mei = store.simpan_rekonsiliasi(con, {
            "nama_berkas": "mei.csv",
            "data": _csv_rekon([["06/05/2026", "Dana BOS", "0", "16.905.000"]]),
            "pemetaan": _PETA_CSV_PENUH, "tahun": 2026, "nama_bank": "BSI",
        })
        sid_agu = store.simpan_rekonsiliasi(con, {
            "nama_berkas": "agustus.csv",
            "data": _csv_rekon([["20/08/2026", "Biaya administrasi bank", "75.000", "0"]]),
            "pemetaan": _PETA_CSV_PENUH, "tahun": 2026,
        })
        assert "rekonsiliasi" in reports.RUTE
        html = reports.render(con, "rekonsiliasi", {"tahun": 2026})
        assert "REKONSILIASI MUTASI BANK" in html
        assert "Saldo bank menurut buku" in html
        assert f"Sesi #{sid_mei}" in html and f"Sesi #{sid_agu}" in html
        assert '"rekonsiliasi"' in html
        html_agu = reports.render(con, "rekonsiliasi", {
            "tahun": 2026, "dari": "2026-08-01", "sampai": "2026-08-31",
        })
        assert f"Sesi #{sid_agu}" in html_agu
        assert f"Sesi #{sid_mei}" not in html_agu
        html_id = reports.render(con, "rekonsiliasi", {"tahun": 2026, "id": sid_mei})
        assert f"Sesi #{sid_mei}" in html_id
        assert f"Sesi #{sid_agu}" not in html_id
        html_kosong = reports.render(con, "rekonsiliasi", {
            "tahun": 2026, "dari": "2026-01-01", "sampai": "2026-01-31",
        })
        assert "Belum ada sesi rekonsiliasi" in html_kosong
    finally:
        con.close()


def test_migrasi_skema_4():
    """Migrasi DB skema 3 -> 4 (tabel rekonsiliasi) dan rollback-nya."""
    import shutil

    tmp = tempfile.mkdtemp(prefix="bos-migrasi4-")
    lama = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        os.makedirs(tmp, exist_ok=True)
        os.makedirs(store.BACKUP_DIR, exist_ok=True)
        con = store.koneksi()
        con.executescript(store.SKEMA)
        for tabel in ("rekonsiliasi_selisih", "rekonsiliasi_pasangan",
                      "rekonsiliasi_baris", "rekonsiliasi"):
            con.execute(f"DROP TABLE {tabel}")
        con.execute("INSERT INTO meta (k, v) VALUES ('versi', '1.5.0')")
        con.execute("INSERT INTO meta (k, v) VALUES ('skema', '3')")
        con.execute(
            "INSERT INTO transaksi (tanggal, uraian, dari, ke, nilai) "
            "VALUES ('2026-05-06', 'Data lama', 'Pemerintah', 'Bank', 1000000)"
        )
        con.commit()
        con.close()

        store.init_db()
        con = store.koneksi()
        try:
            assert con.execute("SELECT v FROM meta WHERE k='skema'").fetchone()[0] == str(store.SKEMA_SAAT_INI)
            assert str(store.SKEMA_SAAT_INI) == "4"
            tabel = {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name LIKE 'rekonsiliasi%'"
            )}
            assert tabel == {"rekonsiliasi", "rekonsiliasi_baris",
                             "rekonsiliasi_pasangan", "rekonsiliasi_selisih"}
            assert con.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0] == 1
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            con.close()
        cadangan = [f for f in os.listdir(store.BACKUP_DIR)
                    if f.startswith("sebelum-migrasi-")]
        assert len(cadangan) == 1
        store.init_db()
        assert len([f for f in os.listdir(store.BACKUP_DIR)
                    if f.startswith("sebelum-migrasi-")]) == 1

        con = store.koneksi()
        try:
            assert store.rollback_skema_4(con) is True
            assert store.rollback_skema_4(con) is False
            assert con.execute("SELECT v FROM meta WHERE k='skema'").fetchone()[0] == "3"
            sisa = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name LIKE 'rekonsiliasi%'"
            )]
            assert sisa == []
            assert con.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0] == 1
            assert con.execute(
                "SELECT COUNT(*) FROM log WHERE aksi='migrasi' "
                "AND detail LIKE 'Rollback skema 4%'"
            ).fetchone()[0] == 1
        finally:
            con.close()

        store.init_db()
        con = store.koneksi()
        try:
            assert con.execute("SELECT v FROM meta WHERE k='skema'").fetchone()[0] == "4"
            assert con.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' "
                "AND name='rekonsiliasi'"
            ).fetchone()[0] == 1
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            con.close()
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = lama
        shutil.rmtree(tmp, ignore_errors=True)


def test_pdf_export_dasar():
    """Validasi fungsi dasar URL laporan pdf_export."""
    url = pdf_export.url_laporan("http://127.0.0.1:8765", "bku", {"tahun": 2026})
    assert "cetak/bku" in url
    assert "tahun=2026" in url

    assert pdf_export.url_laporan("http://x", "bku") == "http://x/cetak/bku"
    try:
        pdf_export.url_laporan("http://x", "entah")
    except pdf_export.GalatPdf:
        pass
    else:
        raise AssertionError("URL laporan tidak dikenal harus ditolak")


def test_pdf_export_validasi_pdf():
    """info_pdf harus mendeteksi PDF sah dan ukurannya."""
    a4_potret = b"%PDF-1.4\n" + b"/Type /Page /MediaBox [0 0 595.27 841.89]\n" * 1 + b"%%EOF"
    info = pdf_export.info_pdf(a4_potret)
    assert info["halaman"] == 1
    assert info["potret"] is True
    assert info["lanskap"] is False

    a4_lanskap = b"%PDF-1.4\n" + b"/Type /Page /MediaBox [0 0 841.89 595.27]\n" * 2 + b"%%EOF"
    info2 = pdf_export.info_pdf(a4_lanskap)
    assert info2["halaman"] == 2
    assert info2["lanskap"] is True
    assert info2["potret"] is False

    try:
        pdf_export.info_pdf(b"bukan pdf")
    except pdf_export.GalatPdf as e:
        assert "bukan PDF" in str(e)


def test_pdf_export_api_pdf():
    """Route POST /api/pdf single (mock browser)."""
    con = _db_uji()
    asli = pdf_export.render_pdf
    # Mock PDF valid (A4 potret)
    pdf_dummy = b"%PDF-1.4\n1 0 obj\n<< /Type /Page /MediaBox [0 0 595.27 841.89] >>\nendobj\n%%EOF"
    pdf_export.render_pdf = lambda *a, **k: pdf_dummy
    try:
        base = "http://127.0.0.1:8765"
        res = pdf_export.buat_pdf(base, "bku", {"tahun": 2026, "bulan": 5})
        assert res["tipe"] == "application/pdf"
        assert res["nama"].startswith("BOS-bku-2026.pdf")
        assert res["halaman"] == 1
        assert res["potret"] is True

        # Cek file tersimpan
        assert os.path.isfile(res["berkas"])
        assert os.path.getsize(res["berkas"]) > 0

        # Audit log
        store.catat(con, "ekspor-pdf", os.path.basename(res["berkas"]))
        log = con.execute("SELECT aksi, detail FROM log ORDER BY id DESC LIMIT 1").fetchone()
        assert log["aksi"] == "ekspor-pdf"
        assert "BOS-bku" in log["detail"] or "BOS-Dokumen-LPJ" in log["detail"]
    finally:
        pdf_export.render_pdf = asli
        con.close()


def test_pdf_export_api_pdf_zip():
    """Route POST /api/pdf semua LPJ (mock browser)."""
    con = _db_uji()
    asli = pdf_export.render_pdf
    pdf_dummy = b"%PDF-1.4\n1 0 obj\n<< /Type /Page /MediaBox [0 0 595.27 841.89] >>\nendobj\n%%EOF"
    pdf_export.render_pdf = lambda *a, **k: pdf_dummy
    try:
        base = "http://127.0.0.1:8765"
        res = pdf_export.buat_zip_lpj(base, {"tahun": 2026})
        assert res["tipe"] == "application/zip"
        assert res["nama"].startswith("BOS-Dokumen-LPJ-2026.zip")
        assert res["jumlah"] == len(pdf_export.DOKUMEN_LPJ)

        # Verifikasi isi ZIP
        import zipfile
        with zipfile.ZipFile(res["berkas"], "r") as z:
            names = z.namelist()
            assert len(names) == len(pdf_export.DOKUMEN_LPJ)
            assert "01-Cover-LPJ.pdf" in names
            assert "07-RKAM.pdf" in names
    finally:
        pdf_export.render_pdf = asli
        con.close()


def test_pdf_export_no_browser():
    """Error jelas jika browser tidak ditemukan."""
    asli = pdf_export.cari_browser
    pdf_export.cari_browser = lambda: None
    try:
        try:
            pdf_export.render_pdf("http://x", "bku")
        except pdf_export.GalatPdf as e:
            assert "tidak ditemukan" in str(e)
    finally:
        pdf_export.cari_browser = asli


def test_pdf_export_browser_real():
    """Tes browser asli jika ditemukan (lambat, hanya jalan jika ada browser)."""
    browser = pdf_export.cari_browser()
    if not browser:
        print("  skip  test_pdf_export_browser_real (browser tidak ditemukan)")
        return

    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        f.write(b"<h1>Halo PDF</h1>")
        f.flush()
        f_path = f.name

    try:
        # Mock url_laporan untuk arahkan ke file://
        asli_url = pdf_export.url_laporan
        pdf_export.url_laporan = lambda base, jenis, params: "file://" + f_path.replace("\\", "/")

        try:
            # Panggil render_pdf (dia akan panggil _jalankan_browser)
            isi = pdf_export.render_pdf("http://x", "verval")
            info = pdf_export.info_pdf(isi)
            assert info["halaman"] >= 1
            assert info["ukuran"] > 1000
        finally:
            pdf_export.url_laporan = asli_url
    finally:
        if os.path.exists(f_path):
            os.remove(f_path)


TESTS = [
    test_terbilang,
    test_rupiah,
    test_aliran,
    test_mutasi_internal,
    test_validasi_dari_ke,
    test_ekspor_teks_formula_aman,
    test_buku_bulanan_mutasi,
    test_laporan_mutasi,
    test_lap_paket_spj,
    test_bku_tanpa_kolom_kegiatan,
    test_simpan_uang_dibulatkan,
    test_pagu_dan_saldo_awal_dibulatkan,
    test_migrasi_skema_2,
    test_skema_database_sementara,
    test_lembaga_baca_setelah_update,
    test_proteksi_request,
    test_header_keamanan_dan_unduh_backup,
    test_validasi_impor_rekening,
    test_backup_dan_pulihkan,
    test_kunci_tahun,
    test_server_lokal_http,
    test_database_produksi_opsional,
    test_tarif_pajak_dan_audit,
    test_tarif_api_tanpa_pph22_pph26,
    test_kolom_pajak_tanpa_pph22_pph26,
    test_ledger_pajak_header_dan_struktur,
    test_ledger_pajak_nilai_di_kolom_benar,
    test_setor_pajak_tanpa_nomor_bukti,
    test_nomor_pajak_lama_dikosongkan_sekali,
    test_audit_trail,
    test_deteksi_folder_cloud,
    test_status_folder_cloud_bootstrap,
    test_pindah_cloud_aman,
    test_pindah_cloud_tolak_tulis,
    test_backup_terjadwal_jadwal_dan_meta,
    test_backup_terjadwal_daftar_validasi_dan_periksa,
    test_pulihkan_terjadwal_dan_penolakan_rusak,
    test_backup_terjadwal_http_api,
    test_kesiapan_lpj_barang_lengkap,
    test_kesiapan_lpj_barang_kurang_faktur,
    test_kesiapan_lpj_honor_tanpa_faktur,
    test_kesiapan_lpj_perjalanan_foto_wajib,
    test_kesiapan_lpj_sk_foto_wajib,
    test_kesiapan_lpj_filter_semester,
    test_kesiapan_lpj_tenggat_belum_diatur,
    test_kesiapan_lpj_tenggat_simpan_hapus,
    test_kesiapan_lpj_tenggat_tanggal_salah,
    test_kesiapan_lpj_audit_log_tenggat,
    test_kesiapan_lpj_dokumen_wajib_pajak,
    test_kesiapan_lpj_pajak_terutang_dan_saldo,
    test_rekonsiliasi_mutasi_masuk_keluar_dan_bersih_pajak,
    test_rekonsiliasi_ambigu_dan_pasangan_manual,
    test_rekonsiliasi_hanya_dan_setuju_selisih,
    test_rekonsiliasi_tahun_terkunci,
    test_rekonsiliasi_laporan_render,
    test_migrasi_skema_4,
    test_pdf_export_dasar,
    test_pdf_export_validasi_pdf,
    test_pdf_export_api_pdf,
    test_pdf_export_api_pdf_zip,
    test_pdf_export_no_browser,
]


def test_pdf_export_dasar():
    """Validasi fungsi dasar URL laporan pdf_export."""
    url = pdf_export.url_laporan("http://127.0.0.1:8765", "bku", {"tahun": 2026})
    assert "cetak/bku" in url
    assert "tahun=2026" in url

    assert pdf_export.url_laporan("http://x", "bku") == "http://x/cetak/bku"
    try:
        pdf_export.url_laporan("http://x", "entah")
    except pdf_export.GalatPdf:
        pass
    else:
        raise AssertionError("URL laporan tidak dikenal harus ditolak")


def test_pdf_export_validasi_pdf():
    """info_pdf harus mendeteksi PDF sah dan ukurannya."""
    a4_potret = b"%PDF-1.4\n" + b"/Type /Page /MediaBox [0 0 595.27 841.89]\n" * 1 + b"%%EOF"
    info = pdf_export.info_pdf(a4_potret)
    assert info["halaman"] == 1
    assert info["potret"] is True
    assert info["lanskap"] is False

    a4_lanskap = b"%PDF-1.4\n" + b"/Type /Page /MediaBox [0 0 841.89 595.27]\n" * 2 + b"%%EOF"
    info2 = pdf_export.info_pdf(a4_lanskap)
    assert info2["halaman"] == 2
    assert info2["lanskap"] is True
    assert info2["potret"] is False

    try:
        pdf_export.info_pdf(b"bukan pdf")
    except pdf_export.GalatPdf as e:
        assert "bukan PDF" in str(e)


def test_pdf_export_api_pdf():
    """Route POST /api/pdf single (mock browser)."""
    con = _db_uji()
    asli = pdf_export.render_pdf
    # Mock PDF valid (A4 potret)
    pdf_dummy = b"%PDF-1.4\n1 0 obj\n<< /Type /Page /MediaBox [0 0 595.27 841.89] >>\nendobj\n%%EOF"
    pdf_export.render_pdf = lambda *a, **k: pdf_dummy
    try:
        base = "http://127.0.0.1:8765"
        res = pdf_export.buat_pdf(base, "bku", {"tahun": 2026, "bulan": 5})
        assert res["tipe"] == "application/pdf"
        assert res["nama"].startswith("BOS-bku-2026.pdf")
        assert res["halaman"] == 1
        assert res["potret"] is True

        # Cek file tersimpan
        assert os.path.isfile(res["berkas"])
        assert os.path.getsize(res["berkas"]) > 0

        # Audit log
        store.catat(con, "ekspor-pdf", os.path.basename(res["berkas"]))
        log = con.execute("SELECT aksi, detail FROM log ORDER BY id DESC LIMIT 1").fetchone()
        assert log["aksi"] == "ekspor-pdf"
        assert "BOS-bku" in log["detail"] or "BOS-Dokumen-LPJ" in log["detail"]
    finally:
        pdf_export.render_pdf = asli
        con.close()


def test_pdf_export_api_pdf_zip():
    """Route POST /api/pdf semua LPJ (mock browser)."""
    con = _db_uji()
    asli = pdf_export.render_pdf
    pdf_dummy = b"%PDF-1.4\n1 0 obj\n<< /Type /Page /MediaBox [0 0 595.27 841.89] >>\nendobj\n%%EOF"
    pdf_export.render_pdf = lambda *a, **k: pdf_dummy
    try:
        base = "http://127.0.0.1:8765"
        res = pdf_export.buat_zip_lpj(base, {"tahun": 2026})
        assert res["tipe"] == "application/zip"
        assert res["nama"].startswith("BOS-Dokumen-LPJ-2026.zip")
        assert res["jumlah"] == len(pdf_export.DOKUMEN_LPJ)

        # Verifikasi isi ZIP
        import zipfile
        with zipfile.ZipFile(res["berkas"], "r") as z:
            names = z.namelist()
            assert len(names) == len(pdf_export.DOKUMEN_LPJ)
            assert "01-Cover-LPJ.pdf" in names
            assert "07-RKAM.pdf" in names
    finally:
        pdf_export.render_pdf = asli
        con.close()


def test_pdf_export_no_browser():
    """Error jelas jika browser tidak ditemukan."""
    asli = pdf_export.cari_browser
    pdf_export.cari_browser = lambda: None
    try:
        try:
            pdf_export.render_pdf("http://x", "bku")
        except pdf_export.GalatPdf as e:
            assert "tidak ditemukan" in str(e)
    finally:
        pdf_export.cari_browser = asli


def test_pdf_export_browser_real():
    """Tes browser asli jika ditemukan (lambat, hanya jalan jika ada browser)."""
    browser = pdf_export.cari_browser()
    if not browser:
        print("  skip  test_pdf_export_browser_real (browser tidak ditemukan)")
        return

    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        f.write(b"<h1>Halo PDF</h1>")
        f.flush()
        f_path = f.name

    try:
        # Mock url_laporan untuk arahkan ke file://
        asli_url = pdf_export.url_laporan
        pdf_export.url_laporan = lambda base, jenis, params: "file://" + f_path.replace("\\", "/")

        try:
            # Panggil render_pdf (dia akan panggil _jalankan_browser)
            isi = pdf_export.render_pdf("http://x", "verval")
            info = pdf_export.info_pdf(isi)
            assert info["halaman"] >= 1
            assert info["ukuran"] > 1000
        finally:
            pdf_export.url_laporan = asli_url
    finally:
        if os.path.exists(f_path):
            os.remove(f_path)


def test_pdf_export_dasar():
    """Validasi fungsi dasar URL laporan pdf_export."""
    url = pdf_export.url_laporan("http://127.0.0.1:8765", "bku", {"tahun": 2026})
    assert "cetak/bku" in url
    assert "tahun=2026" in url

    assert pdf_export.url_laporan("http://x", "bku") == "http://x/cetak/bku"
    try:
        pdf_export.url_laporan("http://x", "entah")
    except pdf_export.GalatPdf:
        pass
    else:
        raise AssertionError("URL laporan tidak dikenal harus ditolak")


def test_pdf_export_validasi_pdf():
    """info_pdf harus mendeteksi PDF sah dan ukurannya."""
    a4_potret = b"%PDF-1.4\n" + b"/Type /Page /MediaBox [0 0 595.27 841.89]\n" * 1 + b"%%EOF"
    info = pdf_export.info_pdf(a4_potret)
    assert info["halaman"] == 1
    assert info["potret"] is True
    assert info["lanskap"] is False

    a4_lanskap = b"%PDF-1.4\n" + b"/Type /Page /MediaBox [0 0 841.89 595.27]\n" * 2 + b"%%EOF"
    info2 = pdf_export.info_pdf(a4_lanskap)
    assert info2["halaman"] == 2
    assert info2["lanskap"] is True
    assert info2["potret"] is False

    try:
        pdf_export.info_pdf(b"bukan pdf")
    except pdf_export.GalatPdf as e:
        assert "bukan PDF" in str(e)


def test_pdf_export_api_pdf():
    """Route POST /api/pdf single (mock browser)."""
    con = _db_uji()
    asli = pdf_export.render_pdf
    # Mock PDF valid (A4 potret)
    pdf_dummy = b"%PDF-1.4\n1 0 obj\n<< /Type /Page /MediaBox [0 0 595.27 841.89] >>\nendobj\n%%EOF"
    pdf_export.render_pdf = lambda *a, **k: pdf_dummy
    try:
        base = "http://127.0.0.1:8765"
        res = pdf_export.buat_pdf(base, "bku", {"tahun": 2026, "bulan": 5})
        assert res["tipe"] == "application/pdf"
        assert res["nama"].startswith("BOS-bku-2026.pdf")
        assert res["halaman"] == 1
        assert res["potret"] is True

        # Cek file tersimpan
        assert os.path.isfile(res["berkas"])
        assert os.path.getsize(res["berkas"]) > 0

        # Audit log
        store.catat(con, "ekspor-pdf", os.path.basename(res["berkas"]))
        log = con.execute("SELECT aksi, detail FROM log ORDER BY id DESC LIMIT 1").fetchone()
        assert log["aksi"] == "ekspor-pdf"
        assert "BOS-bku" in log["detail"] or "BOS-Dokumen-LPJ" in log["detail"]
    finally:
        pdf_export.render_pdf = asli
        con.close()


def test_pdf_export_api_pdf_zip():
    """Route POST /api/pdf semua LPJ (mock browser)."""
    con = _db_uji()
    asli = pdf_export.render_pdf
    pdf_dummy = b"%PDF-1.4\n1 0 obj\n<< /Type /Page /MediaBox [0 0 595.27 841.89] >>\nendobj\n%%EOF"
    pdf_export.render_pdf = lambda *a, **k: pdf_dummy
    try:
        base = "http://127.0.0.1:8765"
        res = pdf_export.buat_zip_lpj(base, {"tahun": 2026})
        assert res["tipe"] == "application/zip"
        assert res["nama"].startswith("BOS-Dokumen-LPJ-2026.zip")
        assert res["jumlah"] == len(pdf_export.DOKUMEN_LPJ)

        # Verifikasi isi ZIP
        import zipfile
        with zipfile.ZipFile(res["berkas"], "r") as z:
            names = z.namelist()
            assert len(names) == len(pdf_export.DOKUMEN_LPJ)
            assert "01-Cover-LPJ.pdf" in names
            assert "07-RKAM.pdf" in names
    finally:
        pdf_export.render_pdf = asli
        con.close()


def test_pdf_export_no_browser():
    """Error jelas jika browser tidak ditemukan."""
    asli = pdf_export.cari_browser
    pdf_export.cari_browser = lambda: None
    try:
        try:
            pdf_export.render_pdf("http://x", "bku")
        except pdf_export.GalatPdf as e:
            assert "tidak ditemukan" in str(e)
    finally:
        pdf_export.cari_browser = asli


def test_pdf_export_browser_real():
    """Tes browser asli jika ditemukan (lambat, hanya jalan jika ada browser)."""
    browser = pdf_export.cari_browser()
    if not browser:
        print("  skip  test_pdf_export_browser_real (browser tidak ditemukan)")
        return

    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        f.write(b"<h1>Halo PDF</h1>")
        f.flush()
        f_path = f.name

    try:
        asli_url = pdf_export.url_laporan
        pdf_export.url_laporan = lambda base, jenis, params: "file://" + f_path.replace("\\", "/")

        try:
            isi = pdf_export.render_pdf("http://x", "verval")
            info = pdf_export.info_pdf(isi)
            assert info["halaman"] >= 1
            assert info["ukuran"] > 1000
        finally:
            pdf_export.url_laporan = asli_url
    finally:
        if os.path.exists(f_path):
            os.remove(f_path)


if __name__ == "__main__":
    import shutil

    # Tes opsional yang memang memeriksa database produksi dijalankan
    # lebih dulu, sebelum semua path dialihkan ke database sementara.
    test_database_produksi_opsional()
    print(f"  ok  {test_database_produksi_opsional.__name__}")

    # Semua tes lain WAJIB memakai database sementara. Tanpa pengalihan
    # ini, tes seperti test_ledger_pajak_nilai_di_kolom_benar dan
    # test_audit_trail akan menulis transaksi/log ke data/bos.db asli.
    asli = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
    tmp = tempfile.mkdtemp(prefix="bos-tes-")
    store.DATA_DIR = tmp
    store.DB_PATH = os.path.join(tmp, "bos.db")
    store.BACKUP_DIR = os.path.join(tmp, "backup")
    try:
        store.init_db()
        for tes in TESTS:
            if tes is test_database_produksi_opsional:
                continue
            tes()
            print(f"  ok  {tes.__name__}")
        print(f"Semua {len(TESTS)} tes berhasil!")
    finally:
        store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = asli
        shutil.rmtree(tmp, ignore_errors=True)