"""test_update.py — pengujian sistem pembaruan aplikasi (skenario A–F).

Jalankan:

    runtime\\python.exe test_update.py

Tes memakai folder sementara; database produksi ``data/bos.db`` tidak disentuh.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import store  # noqa: E402
import pulihkan_update  # noqa: E402
import reports  # noqa: E402
import update_system  # noqa: E402


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def buat_paket_uji(
    files: dict[str, bytes],
    *,
    versi: str = "9.9.9",
    min_versi: str = "1.0.0",
    skema: int = 2,
    isi_zip: dict[str, bytes] | None = None,
    manifest_ubah: dict | None = None,
) -> bytes:
    daftar = [
        {"path": p, "sha256": _hash(d), "ukuran": len(d)}
        for p, d in sorted(files.items())
    ]
    manifest = {
        "format": 1,
        "aplikasi": "bos-pkpps",
        "versi": versi,
        "versi_minimum": min_versi,
        "tanggal_rilis": "2026-12-08",
        "changelog": "Paket uji",
        "skema_db": skema,
        "file": daftar,
    }
    if manifest_ubah:
        manifest.update(manifest_ubah)
    manifest["checksum_isi"] = update_system.checksum_isi(manifest)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        for path, data in (isi_zip or files).items():
            zf.writestr(path, data)
    return buf.getvalue()


def _instalasi_lama(tmp: str) -> dict:
    """Buat folder aplikasi lama + database berisi data pengguna."""
    os.makedirs(os.path.join(tmp, "static"), exist_ok=True)
    os.makedirs(os.path.join(tmp, "data", "backup"), exist_ok=True)
    with open(os.path.join(tmp, "app.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# app lama\n")
    with open(os.path.join(tmp, "store.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# store lama\n")
    with open(os.path.join(tmp, "static", "app.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write("// js lama\n")
    db = os.path.join(tmp, "data", "bos.db")
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE catatan (id INTEGER PRIMARY KEY, isi TEXT)")
    con.execute("INSERT INTO catatan (isi) VALUES ('data pengguna')")
    con.commit()
    con.close()
    return {"db": db, "sha_db": _hash(open(db, "rb").read())}


def _info_dan_token(tmp: str, paket: bytes, versi_lama: str = "1.0.0"):
    info = update_system.validasi_paket(paket, versi_lama, 2)
    update_dir = os.path.join(tmp, "data", "update")
    token = update_system.siapkan_staging(paket, info, update_dir)
    return info, token, update_dir


def _job(tmp: str, token: str, info: dict, db_backup: str = "") -> dict:
    path, job = update_system.buat_job(
        versi_asal="1.0.0",
        versi_tujuan=info["versi"],
        skema_tujuan=info["skema_db"],
        token=token,
        riwayat_id=1,
        pid=999999,
        port=1,
        db_backup=db_backup,
        base=tmp,
    )
    assert os.path.isfile(path)
    return job


def _potret_pembukuan(con) -> dict:
    """Rekam angka pembukuan yang wajib sama sebelum dan sesudah update."""
    return {
        "ringkasan": store.ringkasan(con, 2026),
        "buku_bulanan": store.buku_bulanan(con, 2026, 1, "umum"),
        "rekap_tahap": store.rekap_per_tahap(con, 2026),
        "rekap_kategori": store.rekap_per_kategori(con, 2026),
        "transaksi": [
            (
                r["id"], r["tanggal"], r["no_bukti"], r["uraian"],
                r["nilai"], r["ppn"], r["potongan"],
                r["masuk_kas"], r["masuk_bank"],
                r["keluar_kas"], r["keluar_bank"], r["realisasi"],
            )
            for r in store.daftar_transaksi(con, 2026)
        ],
        "lampiran": [
            tuple(r) for r in con.execute(
                "SELECT transaksi_id, nama, tipe, ukuran, data "
                "FROM transaksi_lampiran ORDER BY id"
            )
        ],
        "laporan_bku": reports.lap_bku(con, {}, {"tahun": 2026, "bulan": 1}),
        "laporan_daftar": reports.lap_daftar(
            con, {}, {"tahun": 2026, "dari": "2026-01-01", "sampai": "2026-12-31"}
        ),
    }


def _isi_pembukuan_lengkap(con) -> None:
    """Data contoh dengan penerimaan, belanja, pajak, mutasi, dan lampiran."""
    con.executescript(store.SKEMA)
    con.execute(
        "INSERT INTO lembaga (id, nama, tahun, kepala, bendahara) "
        "VALUES (1, 'PKPPS Uji', 2026, 'Kepala Uji', 'Bendahara Uji')"
    )
    con.execute("INSERT INTO tahap (id, nama, urut) VALUES (1, 'Tahap I', 1)")
    con.execute("INSERT INTO sumber (id, nama, urut) VALUES (1, 'BOS', 1)")
    con.execute(
        "INSERT INTO rekening (kode, nama, urut) VALUES ('1.1.1', 'Alat Tulis Kantor', 1)"
    )
    con.execute(
        "INSERT INTO pagu (kode, tahap_id, sumber_id, tahun, jumlah) "
        "VALUES ('1.1.1', 1, 1, 2026, 10000000)"
    )
    con.execute(
        "INSERT INTO saldo_awal (tahun, kas, bank) VALUES (2026, 5000000, 10000000)"
    )
    con.executemany(
        "INSERT INTO transaksi "
        "(tanggal, no_bukti, uraian, kode, tahap_id, sumber_id, dari, ke, "
        " nilai, ppn, potongan, jenis_pajak, arah_pajak) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            ("2026-01-05", "BBU01", "Penerimaan Dana BOS", "", None, None,
             "Pemerintah", "Bank", 50000000, 0, 0, "", ""),
            ("2026-01-06", "BBU02", "Penarikan tunai", "", None, None,
             "Bank", "Kas", 20000000, 0, 0, "", ""),
            ("2026-01-10", "BPU01", "Belanja ATK", "1.1.1", 1, 1,
             "Kas", "Belanja", 2000000, 220000, 100000, "PPN", "Pungut"),
            ("2026-01-15", "BPU02", "Belanja honor", "1.1.1", 1, 1,
             "Bank", "Belanja", 3000000, 330000, 150000, "PPh 21", "Potong"),
            # Baris setor pajak mengikuti BKU resmi: tanpa nomor bukti.
            ("2026-01-20", "", "Setor pajak", "", None, None,
             "Bank", "Pajak", 500000, 0, 0, "", ""),
        ],
    )
    con.execute(
        "INSERT INTO faktur_item (transaksi_id, nama, qty, satuan, harga, urut) "
        "VALUES (3, 'Alat tulis', 2, 'Pcs', 1000000, 0)"
    )
    con.execute(
        "INSERT INTO transaksi_lampiran "
        "(transaksi_id, nama, tipe, ukuran, data, dibuat) "
        "VALUES (3, 'bukti.txt', 'text/plain', 5, 'YnVrdGk=', '2026-01-10 10:00:00')"
    )
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('skema', ?) "
        "ON CONFLICT (k) DO UPDATE SET v=excluded.v",
        (str(store.SKEMA_SAAT_INI),),
    )
    con.commit()


# --------------------------------------------------------------- skenario A ---
def test_a_update_normal_data_tetap():
    with tempfile.TemporaryDirectory() as tmp:
        lama = _instalasi_lama(tmp)
        files = {
            "app.py": b"# app baru\n",
            "store.py": b"# store baru\n",
            "static/app.js": b"// js baru\n",
        }
        paket = buat_paket_uji(files)
        info, token, _ = _info_dan_token(tmp, paket)
        job = _job(tmp, token, info, lama["db"])
        backup_program = update_system.cadangkan_program(job)
        assert os.path.isfile(backup_program)
        update_system.siapkan_rollback(job)
        terpasang = update_system.pasang_file(job)
        assert len(terpasang) == 3
        assert open(os.path.join(tmp, "app.py"), "rb").read() == b"# app baru\n"
        assert open(os.path.join(tmp, "static", "app.js"), "rb").read() == b"// js baru\n"
        assert _hash(open(lama["db"], "rb").read()) == lama["sha_db"], "database berubah!"


# --------------------------------------------------------------- skenario B ---
def test_b_update_tanpa_perubahan_database():
    with tempfile.TemporaryDirectory() as tmp:
        lama = _instalasi_lama(tmp)
        files = {"static/app.js": b"// hanya tampilan berubah\n"}
        paket = buat_paket_uji(files)
        info, token, _ = _info_dan_token(tmp, paket)
        job = _job(tmp, token, info, lama["db"])
        update_system.siapkan_rollback(job)
        update_system.pasang_file(job)
        assert _hash(open(lama["db"], "rb").read()) == lama["sha_db"]
        assert open(os.path.join(tmp, "static", "app.js"), "rb").read() == b"// hanya tampilan berubah\n"


# --------------------------------------------------------------- skenario C ---
def test_c_migrasi_database_data_lama_tetap():
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
        db = os.path.join(tmp, "data", "bos.db")
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        con.executescript(store.SKEMA)
        con.execute(
            "INSERT INTO lembaga (id, nama, tahun) VALUES (1, 'Lembaga Lama', 2026)"
        )
        con.execute(
            "INSERT INTO transaksi (tanggal, uraian, dari, ke, nilai) "
            "VALUES ('2026-01-01', 'Data lama', 'Kas', 'Belanja', 1000.4)"
        )
        con.execute("DELETE FROM meta WHERE k='skema'")
        con.commit()
        con.close()

        asli = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
        try:
            store.DATA_DIR = os.path.join(tmp, "data")
            store.DB_PATH = db
            store.BACKUP_DIR = os.path.join(tmp, "data", "backup")
            store.init_db()
        finally:
            store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = asli

        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        try:
            assert con.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0] == 1
            nilai = con.execute("SELECT nilai FROM transaksi").fetchone()[0]
            assert int(nilai) == 1000, f"nilai tidak dinormalisasi: {nilai}"
            lembaga = con.execute("SELECT nama FROM lembaga WHERE id=1").fetchone()[0]
            assert lembaga == "Lembaga Lama"
            skema = con.execute("SELECT v FROM meta WHERE k='skema'").fetchone()[0]
            assert int(skema) == store.SKEMA_SAAT_INI
        finally:
            con.close()


def test_validasi_pembukuan_setelah_update():
    """Angka pembukuan dan laporan wajib identik sebelum vs sesudah update."""
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "static"), exist_ok=True)
        os.makedirs(os.path.join(tmp, "data", "backup"), exist_ok=True)
        for nama, isi in (
            ("app.py", b"# app lama\n"),
            ("store.py", b"# store lama\n"),
            ("static/app.js", b"// js lama\n"),
        ):
            with open(os.path.join(tmp, nama), "wb") as f:
                f.write(isi)

        db = os.path.join(tmp, "data", "bos.db")
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        try:
            _isi_pembukuan_lengkap(con)
            sebelum = _potret_pembukuan(con)
        finally:
            con.close()

        cadangan = os.path.join(tmp, "data", "backup", "sebelum-update-uji.db")
        shutil.copy2(db, cadangan)

        files = {
            "app.py": b"# app baru\n",
            "store.py": b"# store baru\n",
            "static/app.js": b"// js baru\n",
        }
        paket = buat_paket_uji(files)
        info, token, _ = _info_dan_token(tmp, paket)
        job = _job(tmp, token, info, cadangan)
        backup_program = update_system.cadangkan_program(job)
        assert os.path.isfile(backup_program)
        update_system.siapkan_rollback(job)
        update_system.pasang_file(job)

        asli = (store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR)
        try:
            store.DATA_DIR = os.path.join(tmp, "data")
            store.DB_PATH = db
            store.BACKUP_DIR = os.path.join(tmp, "data", "backup")
            store.init_db()
        finally:
            store.DATA_DIR, store.DB_PATH, store.BACKUP_DIR = asli

        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        try:
            sesudah = _potret_pembukuan(con)
            assert sesudah == sebelum, "angka pembukuan berubah setelah update"
            angka = sesudah["ringkasan"]
            assert angka["jumlah_transaksi"] == 5
            assert angka["total_pagu"] == 10000000
            assert angka["total_realisasi"] == 5550000
            assert angka["sisa_pagu"] == 4450000
            assert angka["saldo_kas"] == 22880000
            assert angka["saldo_bank"] == 36320000
            assert angka["dana_diterima"] == 50000000
            assert angka["pajak_dipungut"] == 550000
            assert angka["pajak_dipotong"] == 250000
            assert angka["pajak_disetor"] == 500000
            assert angka["pajak_terutang"] == 300000
            assert sesudah["lampiran"] == sebelum["lampiran"]
        finally:
            con.close()

        assert open(os.path.join(tmp, "app.py"), "rb").read() == b"# app baru\n"
        assert os.path.isfile(cadangan)


# --------------------------------------------------------------- skenario D ---
def test_d_paket_rusak_ditolak():
    paket = buat_paket_uji({"app.py": b"# ok\n"})

    # ZIP rusak
    try:
        update_system.validasi_paket(b"bukan zip", "1.0.0", 2)
        raise AssertionError("zip rusak seharusnya ditolak")
    except update_system.UpdateError:
        pass

    # Berkas di manifest tidak ada di paket
    info_manifest = {
        "format": 1, "aplikasi": "bos-pkpps", "versi": "9.9.9",
        "versi_minimum": "1.0.0", "tanggal_rilis": "2026-12-08",
        "changelog": "x", "skema_db": 2,
        "file": [{"path": "app.py", "sha256": _hash(b"# ok\n"), "ukuran": 5}],
    }
    info_manifest["checksum_isi"] = update_system.checksum_isi(info_manifest)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", json.dumps(info_manifest))
    try:
        update_system.validasi_paket(buf.getvalue(), "1.0.0", 2)
        raise AssertionError("paket tidak lengkap seharusnya ditolak")
    except update_system.UpdateError:
        pass

    # Checksum berkas salah
    rusak = buat_paket_uji(
        {"app.py": b"# asli\n"},
        isi_zip={"app.py": b"# diubah\n"},
    )
    try:
        update_system.validasi_paket(rusak, "1.0.0", 2)
        raise AssertionError("checksum salah seharusnya ditolak")
    except update_system.UpdateError:
        pass

    # Path berbahaya
    jahat = buat_paket_uji({"../evil.py": b"# jahat\n"})
    try:
        update_system.validasi_paket(jahat, "1.0.0", 2)
        raise AssertionError("path traversal seharusnya ditolak")
    except update_system.UpdateError:
        pass

    # Paket valid tetap diterima
    info = update_system.validasi_paket(paket, "1.0.0", 2)
    assert info["versi"] == "9.9.9"


# --------------------------------------------------------------- skenario E ---
def test_e_gagal_pasang_rollback():
    with tempfile.TemporaryDirectory() as tmp:
        lama = _instalasi_lama(tmp)
        files = {"app.py": b"# app baru\n", "store.py": b"# store baru\n"}
        paket = buat_paket_uji(files)
        info, token, _ = _info_dan_token(tmp, paket)
        job = _job(tmp, token, info, lama["db"])
        update_system.siapkan_rollback(job)

        # Rusak berkas kedua agar pemasangan gagal setelah berkas pertama diganti.
        staging_store = os.path.join(tmp, "data", "update", "staging", token, "paket", "store.py")
        os.remove(staging_store)
        try:
            update_system.pasang_file(job)
            raise AssertionError("pemasangan seharusnya gagal")
        except update_system.UpdateError:
            pass
        assert open(os.path.join(tmp, "app.py"), "rb").read() == b"# app baru\n"

        update_system.kembalikan_rollback(job)
        assert open(os.path.join(tmp, "app.py"), "rb").read() == b"# app lama\n"
        assert open(os.path.join(tmp, "store.py"), "rb").read() == b"# store lama\n"
        assert _hash(open(lama["db"], "rb").read()) == lama["sha_db"]

        # Pulihkan database dari cadangan (salinan kondisi sebelum update).
        cadangan = os.path.join(tmp, "data", "backup", "sebelum.db")
        shutil.copy2(lama["db"], cadangan)
        con = sqlite3.connect(cadangan)
        con.execute("CREATE TABLE tanda (x TEXT)")
        con.execute("INSERT INTO tanda VALUES ('cadangan asli')")
        con.commit()
        con.close()
        job["db_backup"] = cadangan
        con = sqlite3.connect(lama["db"])
        con.execute("DELETE FROM catatan")
        con.commit()
        con.close()
        assert update_system.pulihkan_database(job)
        con = sqlite3.connect(lama["db"])
        try:
            assert con.execute("SELECT isi FROM catatan").fetchone()[0] == "data pengguna"
            assert con.execute("SELECT x FROM tanda").fetchone()[0] == "cadangan asli"
        finally:
            con.close()


# --------------------------------------------------------------- skenario F ---
def test_f_versi_lama_dan_minimum():
    paket = buat_paket_uji({"app.py": b"# baru\n"}, versi="9.9.9", min_versi="1.2.0")
    # aplikasi saat ini lebih baru dari paket
    try:
        update_system.validasi_paket(paket, "10.0.0", 2)
        raise AssertionError("paket lebih lama seharusnya ditolak")
    except update_system.UpdateError:
        pass
    # aplikasi saat ini di bawah versi minimum
    try:
        update_system.validasi_paket(paket, "1.0.0", 2)
        raise AssertionError("versi minimum tidak terpenuhi seharusnya ditolak")
    except update_system.UpdateError:
        pass
    # skema lebih lama
    try:
        update_system.validasi_paket(
            buat_paket_uji({"app.py": b"# baru\n"}, skema=1), "1.0.0", 2
        )
        raise AssertionError("skema lebih lama seharusnya ditolak")
    except update_system.UpdateError:
        pass
    # versi minimum terpenuhi
    info = update_system.validasi_paket(paket, "1.2.0", 2)
    assert info["versi"] == "9.9.9"


# ------------------------------------------------------- riwayat & manifest ---
def test_riwayat_update():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SKEMA)
    rid = store.mulai_riwayat_update(con, "1.1.0", "1.2.0", "changelog", "bos.db")
    assert rid > 0
    store.selesai_riwayat_update(con, rid, "berhasil", "ok", backup_program="prog.zip")
    daftar = store.daftar_riwayat_update(con)
    assert daftar[0]["status"] == "berhasil"
    assert daftar[0]["backup_program"] == "prog.zip"
    con.close()


def test_proses_hasil_update():
    with tempfile.TemporaryDirectory() as tmp:
        update_dir = os.path.join(tmp, "update")
        os.makedirs(update_dir, exist_ok=True)
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.executescript(store.SKEMA)
        rid = store.mulai_riwayat_update(con, "1.1.0", "1.2.0")
        with open(os.path.join(update_dir, "hasil-uji.json"), "w", encoding="utf-8") as f:
            json.dump({
                "riwayat_id": rid, "versi_asal": "1.1.0", "versi_tujuan": "1.2.0",
                "status": "berhasil", "pesan": "selesai", "waktu": "2026-12-08 10:00:00",
                "backup_program": "prog.zip",
            }, f)
        jumlah = update_system.proses_hasil_update(con, update_dir)
        assert jumlah == 1
        row = store.daftar_riwayat_update(con)[0]
        assert row["status"] == "berhasil"
        assert row["pesan"] == "selesai"
        assert not os.path.isfile(os.path.join(update_dir, "hasil-uji.json"))
        con.close()


def test_pemulihan_update_terhenti():
    """Updater terhenti di tengah pemasangan: jalankan.bat memulihkan otomatis."""
    with tempfile.TemporaryDirectory() as tmp:
        lama = _instalasi_lama(tmp)
        cadangan = os.path.join(tmp, "data", "backup", "sebelum.db")
        shutil.copy2(lama["db"], cadangan)
        files = {"app.py": b"# app baru\n", "store.py": b"# store baru\n"}
        paket = buat_paket_uji(files)
        info, token, _ = _info_dan_token(tmp, paket)
        job = _job(tmp, token, info, cadangan)
        update_system.siapkan_rollback(job)
        update_system.pasang_file(job)
        # Simulasikan pemasangan terhenti sebelum semua berkas selesai.
        os.remove(os.path.join(tmp, "store.py"))
        aksi = pulihkan_update.pulihkan(tmp, port=1)
        assert aksi and "rollback" in aksi[0], aksi
        assert open(os.path.join(tmp, "app.py"), "rb").read() == b"# app lama\n"
        assert open(os.path.join(tmp, "store.py"), "rb").read() == b"# store lama\n"
        con = sqlite3.connect(lama["db"])
        try:
            assert con.execute("SELECT isi FROM catatan").fetchone()[0] == "data pengguna"
            status = [r[0] for r in con.execute(
                "SELECT status FROM riwayat_update ORDER BY id")]
            assert "rollback" in status
        finally:
            con.close()


def test_manifest_diubah_ditolak():
    files = {"app.py": b"# ok\n"}
    paket = buat_paket_uji(files, manifest_ubah=None)
    # Ubah manifest tanpa memperbarui checksum_isi
    with zipfile.ZipFile(io.BytesIO(paket)) as zf:
        data = {n: zf.read(n) for n in zf.namelist()}
    manifest = json.loads(data["manifest.json"])
    manifest["versi_minimum"] = "1.0.0"
    manifest["changelog"] = "diubah"
    data["manifest.json"] = json.dumps(manifest).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n, d in data.items():
            zf.writestr(n, d)
    try:
        update_system.validasi_paket(buf.getvalue(), "1.0.0", 2)
        raise AssertionError("manifest yang diubah seharusnya ditolak")
    except update_system.UpdateError:
        pass


def test_kompatibilitas_file_baru_versi_lama():
    """Semua berkas paket harus dikenali sistem update aplikasi lama (1.2.1-1.6.0)."""
    import buat_paket_update

    daftar = buat_paket_update._kumpulkan_berkas()
    assert "static/pdf_export.py" in daftar
    assert "pdf_export.py" not in daftar
    assert not any("__pycache__" in r or r.endswith((".pyc", ".pyo"))
                   for r in daftar), daftar
    for rel in daftar:
        assert buat_paket_update._diizinkan_versi_lama(rel), rel
        assert update_system.path_diizinkan(rel), rel
    # Berkas akar baru di luar daftar lama harus ditolak guard.
    assert not buat_paket_update._diizinkan_versi_lama("modul_baru.py")
    assert buat_paket_update._diizinkan_versi_lama("static/x/y/z.js")
    assert not buat_paket_update._diizinkan_versi_lama("static/x/y/z/w.js")


TESTS = [
    test_a_update_normal_data_tetap,
    test_b_update_tanpa_perubahan_database,
    test_c_migrasi_database_data_lama_tetap,
    test_validasi_pembukuan_setelah_update,
    test_d_paket_rusak_ditolak,
    test_e_gagal_pasang_rollback,
    test_f_versi_lama_dan_minimum,
    test_pemulihan_update_terhenti,
    test_riwayat_update,
    test_proses_hasil_update,
    test_manifest_diubah_ditolak,
    test_kompatibilitas_file_baru_versi_lama,
]


def main() -> int:
    gagal = 0
    for tes in TESTS:
        try:
            tes()
            print(f"  ok  {tes.__name__}")
        except Exception as e:  # noqa: BLE001
            gagal += 1
            print(f"  GAGAL  {tes.__name__}: {e}")
    if gagal:
        print(f"\n{gagal} tes GAGAL.")
        return 1
    print(f"\nSemua {len(TESTS)} tes pembaruan berhasil!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
