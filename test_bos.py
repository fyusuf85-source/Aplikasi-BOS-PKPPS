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
    test_aliran,
    test_mutasi_internal,
    test_buku_bulanan_mutasi,
    test_laporan_mutasi,
    test_skema_database_sementara,
    test_lembaga_baca_setelah_update,
    test_proteksi_request,
    test_header_keamanan_dan_unduh_backup,
    test_validasi_impor_rekening,
    test_backup_dan_pulihkan,
    test_kunci_tahun,
    test_server_lokal_http,
    test_database_produksi_opsional,
]


if __name__ == "__main__":
    for tes in TESTS:
        tes()
        print(f"  ok  {tes.__name__}")
    print(f"Semua {len(TESTS)} tes berhasil!")
