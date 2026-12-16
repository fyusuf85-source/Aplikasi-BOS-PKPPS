"""Tes regresi Pembukuan BOS PKPPS.

Jalankan dari folder mana pun:

    python test_bos.py

Semua tes memakai database sementara atau in-memory. Database produksi
``data/bos.db`` tidak disentuh. Untuk memeriksa database produksi secara
opsional, jalankan dengan ``BOS_TEST_PRODUKSI=1``.
"""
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
        assert con.execute("SELECT v FROM meta WHERE k='skema'").fetchone()[0] == "3"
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
]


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
