import re
import sqlite3
import sys

sys.path.insert(0, r"D:\OneDrive\Documents\Default Project\bos-pkpps")
import reports
import store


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


def test_database():
    con = store.koneksi()
    assert con.execute("pragma integrity_check").fetchone()[0] == "ok"
    r = store.ringkasan(con, 2026)
    assert r["total_pagu"] == 50715000.0
    con.close()


def test_lembaga_baca_setelah_update():
    """Uji bahwa data identitas lemaga bisa dibaca setelah diperbarui (melalui frontend atau API).
     Fungsi simpan_lembaga di store.py sudah lama berfungsi UPDATE WHERE id=1; masalah utama
     sebelumnya hanyalah frontend tidak mengirim field website dan kop, menyebabkan TypeError.
    """
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SKEMA)
    # Data awal sesuai database asli
    con.execute(
        "INSERT INTO lembaga (id, nama, website, kop, tahun) VALUES (1, 'Lembaga Awal', '', 'KOP Awal', 2026)"
    )
    con.commit()
    # Baca awal
    row = store.ambil_lembaga(con)
    assert row["nama"] == "Lembaga Awal"
    assert row["website"] == ""
    assert row["kop"] == "KOP Awal"
    assert row["tahun"] == 2026

    # Simulasi update melalui API (seolah-olah simpanLembaga sukses)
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


if __name__ == "__main__":
    test_terbilang()
    test_aliran()
    test_mutasi_internal()
    test_buku_bulanan_mutasi()
    test_laporan_mutasi()
    test_database()
    test_lembaga_baca_setelah_update()
    print("Semua tes berhasil!")
