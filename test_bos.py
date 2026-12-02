import sys
sys.path.insert(0, r"D:\OneDrive\Documents\Default Project\bos-pkpps")
import store

def test_terbilang():
    assert store.terbilang(0) == "nol rupiah"
    assert "seratus" in store.terbilang(100000)

def test_aliran():
    t = {"nilai": 100000, "potongan": 5000, "arah_pajak": "Potong", "dari": "Bank", "ke": "Belanja"}
    res = store.aliran(t)
    assert res["keluar_bank"] == 95000
    assert res["realisasi"] == 100000

def test_database():
    con = store.koneksi()
    assert con.execute("pragma integrity_check").fetchone()[0] == "ok"
    r = store.ringkasan(con, 2026)
    assert r["total_pagu"] == 50715000.0
    con.close()

if __name__ == "__main__":
    test_terbilang()
    test_aliran()
    test_database()
    print("Semua tes berhasil!")
