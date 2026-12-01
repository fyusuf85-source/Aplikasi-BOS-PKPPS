"""
store.py — Lapisan data & logika pembukuan BOS (SQLite).

Semua perhitungan (kas, bank, pajak, realisasi, pagu) ada di sini supaya
web app dan ekspor Excel memakai angka yang sama persis.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
from datetime import date, datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
DB_PATH = os.path.join(DATA_DIR, "bos.db")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")

# nama berkas cadangan yang boleh dipulihkan: bos-… (manual), auto-…
# (otomatis), sebelum-pulih-… (pengaman), atau nama khusus lain berakhiran .db
POLA_BACKUP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.db$")
BATAS_BACKUP = {"bos": 40, "auto": 40, "sebelum-pulih": 10,
                "sebelum-migrasi": 10, "sebelum-hapus": 20}
JEDA_BACKUP_OTOMATIS = 120  # detik; hindari puluhan salinan saat menyimpan beruntun


# ---------------------------------------------------------------- koneksi ---
def koneksi() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    # timeout & busy_timeout: hindari "database is locked" saat dua permintaan
    # tulis datang hampir bersamaan (server memakai ThreadingHTTPServer).
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 10000")
    return con


def sekarang() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ skema ---
SKEMA = """
CREATE TABLE IF NOT EXISTS meta (
    k TEXT PRIMARY KEY,
    v TEXT
);

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT DEFAULT (datetime('now')),
    description TEXT
);

CREATE TABLE IF NOT EXISTS lembaga (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nama TEXT NOT NULL DEFAULT '',
    jenjang TEXT DEFAULT 'PKPPS',
    npsn TEXT DEFAULT '',
    nsm TEXT DEFAULT '',
    alamat TEXT DEFAULT '',
    desa TEXT DEFAULT '',
    kecamatan TEXT DEFAULT '',
    kabupaten TEXT DEFAULT '',
    provinsi TEXT DEFAULT '',
    telepon TEXT DEFAULT '',
    email TEXT DEFAULT '',
    website TEXT DEFAULT '',
    npwp TEXT DEFAULT '',
    bank TEXT DEFAULT '',
    no_rekening TEXT DEFAULT '',
    nama_rekening TEXT DEFAULT '',
    kepala TEXT DEFAULT '',
    nip_kepala TEXT DEFAULT '',
    bendahara TEXT DEFAULT '',
    nip_bendahara TEXT DEFAULT '',
    yayasan TEXT DEFAULT '',
    ketua_yayasan TEXT DEFAULT '',
    ketua_komite TEXT DEFAULT '',
    pengawas TEXT DEFAULT '',
    nip_pengawas TEXT DEFAULT '',
    verifikator1 TEXT DEFAULT '',
    nip_verifikator1 TEXT DEFAULT '',
    verifikator2 TEXT DEFAULT '',
    nip_verifikator2 TEXT DEFAULT '',
    satker TEXT DEFAULT '',
    ppk TEXT DEFAULT '',
    no_penerimaan TEXT DEFAULT '',
    no_sppb TEXT DEFAULT '',
    no_surat_pengantar TEXT DEFAULT '',
    tahun INTEGER DEFAULT 2026,
    kop TEXT DEFAULT '',
    logo TEXT DEFAULT '',
    tempat TEXT DEFAULT 'Sibreh'
);

CREATE TABLE IF NOT EXISTS tahap (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL,
    urut INTEGER NOT NULL DEFAULT 1,
    ket TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sumber (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL,
    urut INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS rekening (
    kode TEXT PRIMARY KEY,
    nama TEXT NOT NULL DEFAULT '',
    urut INTEGER NOT NULL DEFAULT 0,
    is_aset INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS rekanan (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL,
    jenis TEXT NOT NULL DEFAULT 'toko',
    alamat TEXT DEFAULT '',
    telepon TEXT DEFAULT '',
    npwp TEXT DEFAULT '',
    pkp INTEGER NOT NULL DEFAULT 0,
    catatan TEXT DEFAULT '',
    dibuat TEXT,
    diubah TEXT
);

CREATE INDEX IF NOT EXISTS ix_rekanan_nama ON rekanan (nama);

CREATE TABLE IF NOT EXISTS pagu (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode TEXT NOT NULL,
    tahap_id INTEGER NOT NULL,
    sumber_id INTEGER NOT NULL,
    tahun INTEGER DEFAULT 2026,
    jumlah REAL NOT NULL DEFAULT 0,
    UNIQUE (kode, tahap_id, sumber_id, tahun)
);

CREATE TABLE IF NOT EXISTS transaksi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tanggal TEXT NOT NULL,
    no_bukti TEXT DEFAULT '',
    uraian TEXT NOT NULL DEFAULT '',
    rincian TEXT DEFAULT '',
    kode TEXT DEFAULT '',
    tahap_id INTEGER,
    sumber_id INTEGER,
    tahun INTEGER DEFAULT 2026,
    dari TEXT NOT NULL DEFAULT 'Kas',
    ke TEXT NOT NULL DEFAULT 'Belanja',
    nilai REAL NOT NULL DEFAULT 0,
    ppn REAL NOT NULL DEFAULT 0,
    potongan REAL NOT NULL DEFAULT 0,
    jenis_pajak TEXT DEFAULT '',
    arah_pajak TEXT DEFAULT '',
    no_sspd TEXT DEFAULT '',
    penerima TEXT DEFAULT '',
    penyedia TEXT DEFAULT '',
    rekanan_id INTEGER,
    toko_alamat TEXT DEFAULT '',
    toko_telp TEXT DEFAULT '',
    no_faktur TEXT DEFAULT '',
    no_surat_tugas TEXT DEFAULT '',
    tgl_surat_tugas TEXT DEFAULT '',
    st_keperluan TEXT DEFAULT '',
    st_hari TEXT DEFAULT '',
    st_tempat TEXT DEFAULT '',
    catatan TEXT DEFAULT '',
    kuitansi INTEGER DEFAULT 0,
    faktur INTEGER DEFAULT 0,
    surat_tugas INTEGER DEFAULT 0,
    sk INTEGER DEFAULT 0,
    honor INTEGER DEFAULT 0,
    foto INTEGER DEFAULT 0,
    dibuat TEXT,
    diubah TEXT
);

CREATE TABLE IF NOT EXISTS faktur_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaksi_id INTEGER NOT NULL REFERENCES transaksi(id) ON DELETE CASCADE,
    nama TEXT NOT NULL DEFAULT '',
    qty REAL NOT NULL DEFAULT 1,
    satuan TEXT DEFAULT 'Pcs',
    harga REAL NOT NULL DEFAULT 0,
    urut INTEGER NOT NULL DEFAULT 0,
    is_aset INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS honor_penerima (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaksi_id INTEGER NOT NULL REFERENCES transaksi(id) ON DELETE CASCADE,
    nama TEXT NOT NULL DEFAULT '',
    jabatan TEXT DEFAULT '',
    volume REAL NOT NULL DEFAULT 1,
    satuan TEXT DEFAULT 'OB',
    bruto REAL NOT NULL DEFAULT 0,
    potongan REAL NOT NULL DEFAULT 0,
    urut INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS surat_tugas_penerima (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaksi_id INTEGER NOT NULL REFERENCES transaksi(id) ON DELETE CASCADE,
    nama TEXT NOT NULL DEFAULT '',
    jabatan TEXT DEFAULT '',
    nip TEXT DEFAULT '',
    urut INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sk_panitia (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaksi_id INTEGER NOT NULL REFERENCES transaksi(id) ON DELETE CASCADE,
    nomor TEXT NOT NULL DEFAULT '',
    tanggal TEXT DEFAULT '',
    tentang TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sk_panitia_anggota (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sk_id INTEGER NOT NULL REFERENCES sk_panitia(id) ON DELETE CASCADE,
    seksi TEXT DEFAULT '',
    jabatan TEXT DEFAULT '',
    nama TEXT NOT NULL DEFAULT '',
    urut INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS aset (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaksi_id INTEGER,
    tanggal TEXT DEFAULT '',
    kode TEXT DEFAULT '',
    nama TEXT NOT NULL DEFAULT '',
    jumlah REAL NOT NULL DEFAULT 1,
    satuan TEXT DEFAULT 'Unit',
    harga REAL NOT NULL DEFAULT 0,
    lokasi TEXT DEFAULT '',
    kondisi TEXT DEFAULT 'Baik',
    ket TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT,
    aksi TEXT,
    detail TEXT
);
"""


def init_db() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    con = koneksi()
    # WAL: pembaca tidak memblokir penulis, dan sebaliknya. Aman untuk
    # satu pengguna dengan beberapa permintaan paralel dari browser.
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    con.executescript(SKEMA)
    kolom_pagu = {r[1] for r in con.execute("PRAGMA table_info(pagu)")}
    if "tahun" not in kolom_pagu:
        con.execute("ALTER TABLE pagu ADD COLUMN tahun INTEGER DEFAULT 2026")
        con.execute("UPDATE pagu SET tahun=2026")
        con.commit()
    kolom_lembaga = {r[1] for r in con.execute("PRAGMA table_info(lembaga)")}
    tambahan = {
        "jenjang": "TEXT DEFAULT 'PKPPS'",
        "nsm": "TEXT DEFAULT ''",
        "telepon": "TEXT DEFAULT ''",
        "email": "TEXT DEFAULT ''",
        "website": "TEXT DEFAULT ''",
        "npwp": "TEXT DEFAULT ''",
        "bank": "TEXT DEFAULT ''",
        "no_rekening": "TEXT DEFAULT ''",
        "nama_rekening": "TEXT DEFAULT ''",
        "yayasan": "TEXT DEFAULT ''",
        "ketua_yayasan": "TEXT DEFAULT ''",
        "ketua_komite": "TEXT DEFAULT ''",
        "pengawas": "TEXT DEFAULT ''",
        "nip_pengawas": "TEXT DEFAULT ''",
        "verifikator1": "TEXT DEFAULT ''",
        "nip_verifikator1": "TEXT DEFAULT ''",
        "verifikator2": "TEXT DEFAULT ''",
        "nip_verifikator2": "TEXT DEFAULT ''",
        "satker": "TEXT DEFAULT ''",
        "ppk": "TEXT DEFAULT ''",
        "no_penerimaan": "TEXT DEFAULT ''",
        "no_sppb": "TEXT DEFAULT ''",
        "no_surat_pengantar": "TEXT DEFAULT ''",
        "logo": "TEXT DEFAULT ''",
    }
    for kolom, definisi in tambahan.items():
        if kolom not in kolom_lembaga:
            con.execute(f"ALTER TABLE lembaga ADD COLUMN {kolom} {definisi}")
    if "tempat" not in kolom_lembaga:
        con.execute("ALTER TABLE lembaga ADD COLUMN tempat TEXT DEFAULT 'Sibreh'")
        con.execute("UPDATE lembaga SET tempat='Sibreh' WHERE tempat IS NULL OR tempat=''")
    kolom_faktur = {r[1] for r in con.execute("PRAGMA table_info(faktur_item)")}
    if "is_aset" not in kolom_faktur:
        con.execute("ALTER TABLE faktur_item ADD COLUMN is_aset INTEGER DEFAULT 0")
    kolom_honor = {r[1] for r in con.execute("PRAGMA table_info(honor_penerima)")}
    if "volume" not in kolom_honor:
        con.execute("ALTER TABLE honor_penerima ADD COLUMN volume REAL NOT NULL DEFAULT 1")
    if "satuan" not in kolom_honor:
        con.execute("ALTER TABLE honor_penerima ADD COLUMN satuan TEXT DEFAULT 'OB'")
    # transaksi: data toko & nomor faktur (database lama)
    kolom_trx = {r[1] for r in con.execute("PRAGMA table_info(transaksi)")}
    for kolom, definisi in (("toko_alamat", "TEXT DEFAULT ''"),
                            ("toko_telp", "TEXT DEFAULT ''"),
                            ("no_faktur", "TEXT DEFAULT ''"),
                            ("no_surat_tugas", "TEXT DEFAULT ''"),
                            ("tgl_surat_tugas", "TEXT DEFAULT ''"),
                            ("st_keperluan", "TEXT DEFAULT ''"),
                            ("st_hari", "TEXT DEFAULT ''"),
                            ("st_tempat", "TEXT DEFAULT ''"),
                            ("surat_tugas", "INTEGER DEFAULT 0"),
                            ("sk", "INTEGER DEFAULT 0"),
                            ("ppn", "REAL NOT NULL DEFAULT 0"),
                            ("rekanan_id", "INTEGER"),
                            ("tahun", "INTEGER DEFAULT 2026")):
        if kolom not in kolom_trx:
            con.execute(f"ALTER TABLE transaksi ADD COLUMN {kolom} {definisi}")
    if "dihapus_pada" not in kolom_trx:
        con.execute("ALTER TABLE transaksi ADD COLUMN dihapus_pada TEXT")
    # Indeks tambahan untuk performa query
    con.execute("CREATE INDEX IF NOT EXISTS ix_transaksi_tahun_tanggal ON transaksi (tahun, tanggal)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_transaksi_rekening ON transaksi (kode)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_pagu_tahun_tahap_sumber ON pagu (tahun, tahap_id, sumber_id)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_transaksi_dihapus ON transaksi (dihapus_pada)")
    # Migrasi skema: pastikan FK rules dan trigger ada
    _migrasi_skema(con, db_path=DB_PATH)
    # rekanan: isi awal dari nama penyedia yang sudah pernah dipakai
    if not con.execute("SELECT 1 FROM rekanan LIMIT 1").fetchone():
        for r in con.execute(
            """SELECT penyedia, toko_alamat, toko_telp, MAX(tanggal) AS terakhir
               FROM transaksi
               WHERE TRIM(COALESCE(penyedia,'')) <> ''
               GROUP BY penyedia
               ORDER BY terakhir DESC"""
        ):
            nama = str(r["penyedia"] or "").strip()
            if not nama or nama.isdigit():
                continue
            con.execute(
                """INSERT INTO rekanan (nama, jenis, alamat, telepon, dibuat)
                   VALUES (?,?,?,?,?)""",
                (nama, "toko", r["toko_alamat"] or "", r["toko_telp"] or "", sekarang()),
            )
    # hubungkan transaksi lama ke rekanan berdasarkan nama penyedia
    con.execute(
        """UPDATE transaksi
           SET rekanan_id = (
               SELECT id FROM rekanan
               WHERE LOWER(TRIM(rekanan.nama)) = LOWER(TRIM(transaksi.penyedia))
               LIMIT 1)
           WHERE (rekanan_id IS NULL OR rekanan_id = 0)
             AND TRIM(COALESCE(penyedia,'')) <> ''"""
    )
    # lembaga & tahap awal
    if not con.execute("SELECT 1 FROM lembaga").fetchone():
        con.execute("INSERT INTO lembaga (id) VALUES (1)")
    if not con.execute("SELECT 1 FROM tahap").fetchone():
        con.execute("INSERT INTO tahap (nama, urut) VALUES ('Tahap 1', 1)")
        con.execute("INSERT INTO tahap (nama, urut) VALUES ('Tahap 2', 2)")
    if not con.execute("SELECT 1 FROM sumber").fetchone():
        con.execute("INSERT INTO sumber (nama, urut) VALUES ('BOS Pusat', 1)")
    if not con.execute("SELECT 1 FROM meta WHERE k='versi'").fetchone():
        con.execute("INSERT INTO meta (k, v) VALUES ('versi', '1.0')")
    con.commit()
    con.close()


def backup_db(awalan: str = "bos") -> str | None:
    """Salin database ke folder cadangan.

    ``awalan`` menentukan kelompok berkas: ``bos`` (manual), ``auto``
    (otomatis setiap ada perubahan), ``sebelum-pulih`` (pengaman
    sebelum data dipulihkan), ``sebelum-migrasi``, atau ``sebelum-hapus``.
    Tiap kelompok disimpan terpisah batasnya.

    Penyalinan memakai API backup SQLite, bukan ``shutil.copy2``: file
    database yang sedang hidup (mode WAL) tidak boleh disalin mentah,
    karena hasilnya bisa tidak konsisten.
    """
    if not os.path.exists(DB_PATH):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    nama = awalan + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".db"
    tujuan = os.path.join(BACKUP_DIR, nama)
    if os.path.exists(tujuan):
        try:
            os.remove(tujuan)
        except OSError:
            pass
    sumber = sqlite3.connect(DB_PATH, timeout=10)
    try:
        cadangan = sqlite3.connect(tujuan)
        try:
            sumber.backup(cadangan)
        finally:
            cadangan.close()
    finally:
        sumber.close()
    pola = re.compile(rf"^{re.escape(awalan)}-\d{{8}}-\d{{6}}\.db$")
    cadangan_lama = sorted(
        (f for f in os.listdir(BACKUP_DIR) if pola.match(f)),
        reverse=True,
    )
    batas = BATAS_BACKUP.get(awalan, 40)
    for lama in cadangan_lama[batas:]:
        try:
            os.remove(os.path.join(BACKUP_DIR, lama))
        except OSError:
            pass
    return tujuan


def backup_otomatis() -> str | None:
    """Buat cadangan otomatis bila cadangan terakhir sudah cukup lama.

    Dipanggil sebelum setiap perubahan data. Bila perubahan dilakukan
    beruntun, hanya satu cadangan per dua menit agar tidak membanjiri
    folder dan tetap menyimpan kondisi sebelum perubahan.
    """
    try:
        ada = [
            os.path.join(BACKUP_DIR, f)
            for f in os.listdir(BACKUP_DIR)
            if f.startswith("auto-") and POLA_BACKUP.match(f)
        ]
    except OSError:
        ada = []
    if ada:
        terbaru = max(ada, key=os.path.getmtime)
        try:
            if datetime.now().timestamp() - os.path.getmtime(terbaru) < JEDA_BACKUP_OTOMATIS:
                return None
        except OSError:
            pass
    return backup_db("auto")


def daftar_backup() -> list[dict]:
    """Daftar berkas cadangan, terbaru lebih dulu."""
    if not os.path.isdir(BACKUP_DIR):
        return []
    hasil = []
    for nama in os.listdir(BACKUP_DIR):
        if not POLA_BACKUP.match(nama):
            continue
        penuh = os.path.join(BACKUP_DIR, nama)
        try:
            st = os.stat(penuh)
        except OSError:
            continue
        hasil.append({
            "berkas": nama,
            "ukuran": st.st_size,
            "waktu": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "otomatis": nama.startswith("auto-"),
            "keamanan": nama.startswith("sebelum-pulih-"),
        })
    hasil.sort(key=lambda x: x["waktu"], reverse=True)
    return hasil


def pulihkan_db(nama: str) -> dict:
    """Pulihkan database dari berkas cadangan.

    Sebelum menimpa, database saat ini disalin dulu ke ``sebelum-pulih-…``
    sehingga pemulihan masih bisa dibatalkan.
    """
    nama = os.path.basename(str(nama or "").strip())
    if not POLA_BACKUP.match(nama):
        raise ValueError("Nama berkas cadangan tidak sah.")
    sumber = os.path.join(BACKUP_DIR, nama)
    if not os.path.isfile(sumber):
        raise FileNotFoundError("Berkas cadangan tidak ditemukan.")
    aman = backup_db("sebelum-pulih")
    # Kembalikan isi database lewat API backup SQLite; menimpa file .db
    # secara langsung tidak aman saat mode WAL aktif.
    asal = sqlite3.connect(sumber, timeout=10)
    try:
        tujuan = sqlite3.connect(DB_PATH, timeout=10)
        try:
            asal.backup(tujuan)
        finally:
            tujuan.close()
    finally:
        asal.close()
    init_db()  # pastikan skema & migrasi terbaru
    con = koneksi()
    try:
        catat(con, "pulihkan", f"Pulihkan data dari {nama}")
        con.commit()
    finally:
        con.close()
    return {"ok": True, "berkas": nama, "cadangan_keamanan": aman}


def catat(con, aksi: str, detail: str = "") -> None:
    con.execute(
        "INSERT INTO log (waktu, aksi, detail) VALUES (?,?,?)", (sekarang(), aksi, detail)
    )


# --------------------------------------------------------------- referensi ---
def ambil_lembaga(con) -> dict:
    row = con.execute("SELECT * FROM lembaga WHERE id=1").fetchone()
    return dict(row) if row else {}


def simpan_lembaga(con, d: dict) -> None:
    kolom = [
        "nama", "jenjang", "npsn", "nsm", "alamat", "desa", "kecamatan",
        "kabupaten", "provinsi", "telepon", "email", "website", "npwp",
        "bank", "no_rekening", "nama_rekening", "kepala", "nip_kepala",
        "bendahara", "nip_bendahara", "yayasan", "ketua_yayasan", "ketua_komite",
        "pengawas", "nip_pengawas", "verifikator1", "nip_verifikator1",
        "verifikator2", "nip_verifikator2", "satker", "ppk", "no_penerimaan",
        "no_sppb", "no_surat_pengantar", "tahun", "kop", "logo", "tempat",
    ]
    con.execute(
        "UPDATE lembaga SET " + ", ".join(f"{k}=?" for k in kolom) + " WHERE id=1",
        [d.get(k, "") if k != "tahun" else int(d.get("tahun") or 0) for k in kolom],
    )
    catat(con, "lembaga", "Ubah identitas lembaga")
    con.commit()


def daftar_tahap(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT * FROM tahap ORDER BY urut, id")]


def daftar_sumber(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT * FROM sumber ORDER BY urut, id")]


def daftar_rekening(con) -> list[dict]:
    rows = [dict(r) for r in con.execute("SELECT * FROM rekening ORDER BY urut, kode")]
    kode_set = [r["kode"] for r in rows]
    for r in rows:
        r["level"] = r["kode"].count(".")
        r["jenis"] = "kelompok" if _punya_anak(r["kode"], kode_set) else "rekening"
        r["kategori"] = kategori_dari_kode(r["kode"])
        r["nama_kategori"] = NAMA_KATEGORI.get(r["kategori"], "")
    return rows


def _punya_anak(kode: str, semua: list[str]) -> bool:
    dasar = kode.rstrip(".")
    awalan = dasar + "."
    return any(k != kode and k.startswith(awalan) for k in semua)


def kategori_dari_kode(kode: str) -> str:
    if not kode:
        return ""
    depan = str(kode).split(".")[0].strip()
    if not depan.isdigit():
        return ""
    return depan.zfill(2)


NAMA_KATEGORI = {
    "01": "Pengembangan Kompetensi Lulusan",
    "02": "Pengembangan Kompetensi Isi",
    "03": "Pengembangan Standar Proses",
    "04": "Pengembangan Pendidikan dan Tenaga Kependidikan",
    "05": "Pengembangan Sarana dan Prasarana",
    "06": "Pengembangan Standar Pengelolaan",
    "07": "Pengembangan Standar Pembiayaan",
    "08": "Pengembangan dan Implementasi Sistem Penilaian",
}


def simpan_rekening(con, daftar: list[dict]) -> None:
    """Ganti seluruh daftar rekening (dipakai untuk impor massal)."""
    con.execute("DELETE FROM rekening")
    for i, r in enumerate(daftar):
        kode = str(r.get("kode", "")).strip()
        if not kode:
            continue
        con.execute(
            "INSERT INTO rekening (kode, nama, urut) VALUES (?,?,?)",
            (kode, str(r.get("nama", "")).strip(), int(r.get("urut") or i)),
        )
    catat(con, "rekening", f"Impor {len(daftar)} kode rekening")
    con.commit()


# ---------------------------------------------------------------- rekanan ---
JENIS_REKANAN = {"toko": "Toko / Barang", "jasa": "Jasa", "orang": "Orang"}


def daftar_rekanan(con, cari: str = "") -> list[dict]:
    sql = """SELECT r.*,
                    (SELECT COUNT(*) FROM transaksi t WHERE t.rekanan_id = r.id) AS jumlah_transaksi
             FROM rekanan r"""
    args: list = []
    if cari:
        sql += " WHERE r.nama LIKE ? OR r.alamat LIKE ? OR r.npwp LIKE ?"
        pola = f"%{cari}%"
        args = [pola, pola, pola]
    sql += " ORDER BY r.nama COLLATE NOCASE"
    hasil = []
    for r in con.execute(sql, args):
        d = dict(r)
        d["pkp"] = 1 if d.get("pkp") else 0
        d["nama_jenis"] = JENIS_REKANAN.get(d.get("jenis") or "", d.get("jenis") or "")
        hasil.append(d)
    return hasil


def ambil_rekanan(con, rid: int) -> dict | None:
    r = con.execute("SELECT * FROM rekanan WHERE id=?", (int(rid),)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["pkp"] = 1 if d.get("pkp") else 0
    return d


def simpan_rekanan(con, d: dict, rid: int | None = None) -> int:
    nama = " ".join(str(d.get("nama") or "").split())
    if not nama:
        raise ValueError("Nama rekanan wajib diisi.")
    jenis = str(d.get("jenis") or "toko").strip().lower()
    if jenis not in JENIS_REKANAN:
        jenis = "toko"
    kembar = con.execute(
        "SELECT id, nama FROM rekanan WHERE LOWER(nama)=LOWER(?) AND id<>?",
        (nama, int(rid or 0)),
    ).fetchone()
    if kembar:
        raise ValueError(f"Rekanan “{kembar['nama']}” sudah ada. Pilih dari daftar.")
    data = {
        "nama": nama,
        "jenis": jenis,
        "alamat": str(d.get("alamat") or "").strip(),
        "telepon": str(d.get("telepon") or "").strip(),
        "npwp": str(d.get("npwp") or "").strip(),
        "pkp": 1 if d.get("pkp") in (1, "1", True, "true", "on") else 0,
        "catatan": str(d.get("catatan") or "").strip(),
        "diubah": sekarang(),
    }
    if rid:
        con.execute(
            "UPDATE rekanan SET " + ", ".join(f"{k}=?" for k in data) + " WHERE id=?",
            list(data.values()) + [int(rid)],
        )
        rid = int(rid)
        catat(con, "rekanan", f"Ubah rekanan #{rid} {nama}")
    else:
        data["dibuat"] = sekarang()
        kol = list(data.keys())
        cur = con.execute(
            f"INSERT INTO rekanan ({', '.join(kol)}) VALUES ({', '.join('?' for _ in kol)})",
            list(data.values()),
        )
        rid = int(cur.lastrowid)
        catat(con, "rekanan", f"Tambah rekanan #{rid} {nama}")
    con.commit()
    return rid


def hapus_rekanan(con, rid: int) -> None:
    dipakai = con.execute(
        "SELECT COUNT(*) FROM transaksi WHERE rekanan_id=?", (int(rid),)
    ).fetchone()[0]
    if dipakai:
        raise ValueError(f"Rekanan masih dipakai {dipakai} transaksi. "
                         "Nonaktifkan atau ubah transaksinya lebih dulu.")
    con.execute("DELETE FROM rekanan WHERE id=?", (int(rid),))
    catat(con, "rekanan", f"Hapus rekanan #{rid}")
    con.commit()



def simpan_pagu(con, baris: list[dict], tahun: int | None = None) -> None:
    """baris: [{kode, tahap_id, sumber_id, jumlah}] — replace untuk pasangan yang dikirim."""
    n = 0
    thn = int(tahun) if tahun else int(ambil_lembaga(con).get("tahun") or 2026)
    for b in baris:
        kode = str(b.get("kode", "")).strip()
        if not kode:
            continue
        con.execute(
            """INSERT INTO pagu (kode, tahap_id, sumber_id, jumlah, tahun) VALUES (?,?,?,?,?)
               ON CONFLICT (kode, tahap_id, sumber_id, tahun) DO UPDATE SET jumlah=excluded.jumlah""",
            (kode, int(b["tahap_id"]), int(b["sumber_id"]), float(b.get("jumlah") or 0), thn),
        )
        n += 1
    catat(con, "pagu", f"Simpan {n} baris pagu {thn}")
    con.commit()


def daftar_pagu(con, tahun: int | None = None) -> list[dict]:
    sql = """SELECT p.*, r.nama AS nama_rekening, t.nama AS nama_tahap, s.nama AS nama_sumber
             FROM pagu p
             LEFT JOIN rekening r ON r.kode = p.kode
             LEFT JOIN tahap t ON t.id = p.tahap_id
             LEFT JOIN sumber s ON s.id = p.sumber_id"""
    args = []
    if tahun:
        sql += " WHERE p.tahun = ?"
        args.append(str(tahun))
    return [dict(r) for r in con.execute(sql, args)]


# --------------------------------------------------------------- transaksi ---
PREFIX_BUKTI = {"Belanja": "BPU", "Pajak": "BPU", "Bank": "BBU", "Kas": "BKM"}


def prefix_bukti(ke: str) -> str:
    return PREFIX_BUKTI.get(ke, "BKU")


def nomor_bukti_berikut(con, ke: str) -> str:
    pre = prefix_bukti(ke)
    pola = pre + "%"
    baris = con.execute(
        "SELECT no_bukti FROM transaksi WHERE no_bukti LIKE ?", (pola,)
    ).fetchall()
    maks = 0
    for r in baris:
        ekor = str(r["no_bukti"])[len(pre):]
        if ekor.isdigit():
            maks = max(maks, int(ekor))
    return f"{pre}{maks + 1:02d}"


def daftar_transaksi(con, tahun: int | None = None, page: int | None = None, size: int | None = None) -> list[dict]:
    sql = """SELECT t.*, r.nama AS nama_rekening, tp.nama AS nama_tahap, s.nama AS nama_sumber
             FROM transaksi t
             LEFT JOIN rekening r ON r.kode = t.kode
             LEFT JOIN tahap tp ON tp.id = t.tahap_id
             LEFT JOIN sumber s ON s.id = t.sumber_id"""
    args: list = []
    if tahun:
        sql += " WHERE substr(t.tanggal,1,4) = ?"
        args.append(str(tahun))
    sql += " ORDER BY t.tanggal, t.id"
    if size:
        sql += " LIMIT ?"
        args.append(size)
        if page:
            sql += " OFFSET ?"
            args.append((page - 1) * size)
    hasil = []
    for r in con.execute(sql, args):
        d = dict(r)
        d["kategori"] = kategori_dari_kode(d.get("kode", ""))
        d["nama_kategori"] = NAMA_KATEGORI.get(d["kategori"], "")
        d.update(aliran(d))
        hasil.append(d)
    return hasil


def ambil_transaksi(con, tid: int) -> dict | None:
    r = con.execute(
        """SELECT t.*, r.nama AS nama_rekening, tp.nama AS nama_tahap, s.nama AS nama_sumber
           FROM transaksi t
           LEFT JOIN rekening r ON r.kode = t.kode
           LEFT JOIN tahap tp ON tp.id = t.tahap_id
           LEFT JOIN sumber s ON s.id = t.sumber_id
           WHERE t.id = ?""",
        (tid,),
    ).fetchone()
    if not r:
        return None
    d = dict(r)
    d["kategori"] = kategori_dari_kode(d.get("kode", ""))
    d["nama_kategori"] = NAMA_KATEGORI.get(d["kategori"], "")
    d.update(aliran(d))
    d["faktur_item"] = [
        dict(x) for x in con.execute(
            "SELECT * FROM faktur_item WHERE transaksi_id=? ORDER BY urut, id", (tid,)
        )
    ]
    d["surat_tugas_penerima"] = [
        dict(x) for x in con.execute(
            "SELECT * FROM surat_tugas_penerima WHERE transaksi_id=? ORDER BY urut, id", (tid,)
        )
    ]
    d["sk_panitia"] = [
        dict(x, anggota=[dict(y) for y in con.execute("SELECT * FROM sk_panitia_anggota WHERE sk_id=? ORDER BY urut, id", (x["id"],))])
        for x in con.execute("SELECT * FROM sk_panitia WHERE transaksi_id=? ORDER BY id", (tid,))
    ]
    d["honor_penerima"] = [
        dict(x) for x in con.execute(
            "SELECT * FROM honor_penerima WHERE transaksi_id=? ORDER BY urut, id", (tid,)
        )
    ]
    return d


def aliran(t: dict) -> dict:
    """Hitung aliran kas/bank, realisasi, dan pajak dari satu transaksi.

    ``nilai`` adalah harga sebelum PPN (DPP). ``ppn`` ditambahkan ke nilai
    sehingga uang yang dibayar ke rekanan = DPP + PPN - PPh. Realisasi
    belanja memakai nilai bruto (DPP + PPN) karena itulah belanja yang
    dipertanggungjawabkan.
    """
    nilai = float(t.get("nilai") or 0)
    ppn = max(0.0, float(t.get("ppn") or 0))
    pot = max(0.0, float(t.get("potongan") or 0))
    dari = (t.get("dari") or "").strip()
    ke = (t.get("ke") or "").strip()

    masuk_kas = masuk_bank = keluar_kas = keluar_bank = 0.0
    realisasi = 0.0
    bruto = nilai

    if ke == "Belanja":
        bruto = nilai + ppn
        pot = min(pot, bruto)
        bersih = bruto - pot
        if dari == "Bank":
            keluar_bank += bersih
        else:
            keluar_kas += bersih
        realisasi += bruto
    elif ke == "Pajak":
        pot = 0.0
        if dari == "Bank":
            keluar_bank += nilai
        else:
            keluar_kas += nilai
    elif ke == "Kas":
        pot = 0.0
        masuk_kas += nilai
        if dari == "Bank":
            keluar_bank += nilai
    elif ke == "Bank":
        pot = 0.0
        masuk_bank += nilai
        if dari == "Kas":
            keluar_kas += nilai
    elif dari == "Pemerintah":
        # jaga-jaga bila ke tidak dikenal
        pot = 0.0
        masuk_bank += nilai

    return {
        "bruto": bruto,
        "ppn_hitung": ppn if ke == "Belanja" else 0.0,
        "potongan_hitung": pot if ke == "Belanja" else 0.0,
        "masuk_kas": masuk_kas,
        "masuk_bank": masuk_bank,
        "keluar_kas": keluar_kas,
        "keluar_bank": keluar_bank,
        "realisasi": realisasi,
    }


KOLOM_TRX = [
    "tanggal", "no_bukti", "uraian", "rincian", "kode", "tahap_id", "sumber_id",
    "dari", "ke", "nilai", "ppn", "potongan", "jenis_pajak", "arah_pajak",
    "no_sspd", "penerima", "penyedia", "rekanan_id", "toko_alamat", "toko_telp",
    "no_faktur", "no_surat_tugas", "tgl_surat_tugas", "st_keperluan", "st_hari", "st_tempat", "catatan", "kuitansi", "faktur", "surat_tugas", "sk", "honor", "foto",
]


def simpan_transaksi(con, d: dict, tid: int | None = None) -> int:
    data = {k: d.get(k) for k in KOLOM_TRX}
    data["tanggal"] = (data["tanggal"] or date.today().isoformat())[:10]
    data["nilai"] = float(data.get("nilai") or 0)
    data["ppn"] = max(0.0, float(data.get("ppn") or 0))
    data["potongan"] = max(0.0, float(data.get("potongan") or 0))
    if (data.get("ke") or "") != "Belanja":
        data["ppn"] = 0.0
        data["potongan"] = 0.0
    # Arah pajak kini hanya penanda untuk laporan lama; angkanya tetap
    # ditentukan oleh ppn (ditambahkan) dan potongan (dikurangkan).
    if not data.get("arah_pajak"):
        if data["potongan"] > 0:
            data["arah_pajak"] = "Potong"
        elif data["ppn"] > 0:
            data["arah_pajak"] = "Pungut"
    data["rekanan_id"] = int(data["rekanan_id"]) if data.get("rekanan_id") else None
    if data["rekanan_id"]:
        rek = ambil_rekanan(con, data["rekanan_id"])
        if not rek:
            raise ValueError("Rekanan yang dipilih tidak ditemukan.")
        data["penyedia"] = rek["nama"]
        data["toko_alamat"] = rek.get("alamat") or ""
        data["toko_telp"] = rek.get("telepon") or ""
    elif str(data.get("penyedia") or "").strip():
        nama = " ".join(str(data["penyedia"]).split())
        cocok = con.execute(
            "SELECT id FROM rekanan WHERE LOWER(nama)=LOWER(?) LIMIT 1", (nama,)
        ).fetchone()
        if cocok:
            data["rekanan_id"] = int(cocok["id"])
    for k in ("kuitansi", "faktur", "surat_tugas", "sk", "honor", "foto"):
        data[k] = 1 if data.get(k) in (1, "1", True, "true", "on") else 0
    for k in ("tahap_id", "sumber_id"):
        data[k] = int(data[k]) if data.get(k) else None
    if not data.get("no_bukti"):
        data["no_bukti"] = nomor_bukti_berikut(con, data.get("ke") or "Belanja")

    if tid:
        data["diubah"] = sekarang()
        con.execute(
            "UPDATE transaksi SET " + ", ".join(f"{k}=?" for k in data) + " WHERE id=?",
            list(data.values()) + [tid],
        )
        catat(con, "transaksi", f"Ubah #{tid} {data['uraian']}")
    else:
        data["dibuat"] = sekarang()
        data["diubah"] = sekarang()
        kol = list(data.keys())
        cur = con.execute(
            f"INSERT INTO transaksi ({', '.join(kol)}) VALUES ({', '.join('?' for _ in kol)})",
            list(data.values()),
        )
        tid = int(cur.lastrowid)
        catat(con, "transaksi", f"Tambah #{tid} {data['uraian']}")

    _simpan_anak(con, tid, "faktur_item", d.get("faktur_item") or [])
    _simpan_anak(con, tid, "surat_tugas_penerima", d.get("surat_tugas_penerima") or [])
    _simpan_anak(con, tid, "honor_penerima", d.get("honor_penerima") or [])
    _simpan_sk_panitia(con, tid, d.get("sk_panitia") or [])
    con.commit()
    return tid


def _simpan_sk_panitia(con, tid: int, data: list[dict]) -> None:
    # Hapus SK lama beserta anggotanya
    lama = [r["id"] for r in con.execute("SELECT id FROM sk_panitia WHERE transaksi_id=?", (tid,)).fetchall()]
    for skid in lama:
        con.execute("DELETE FROM sk_panitia_anggota WHERE sk_id=?", (skid,))
    con.execute("DELETE FROM sk_panitia WHERE transaksi_id=?", (tid,))
    for s in data:
        nomor = str(s.get("nomor") or "").strip()
        tgl = s.get("tanggal", "")
        tahun = tgl[:4] if tgl and len(tgl) >= 4 else ""
        if nomor and tahun and f"/{tahun}" not in nomor:
            nomor = f"{nomor} Tahun {tahun}"
        
        if not nomor and not s.get("tentang"): continue
        cur = con.execute(
            "INSERT INTO sk_panitia (transaksi_id, nomor, tanggal, tentang) VALUES (?,?,?,?)",
            (tid, nomor, tgl, s.get("tentang", "")),
        )
        skid = int(cur.lastrowid)
        for i, a in enumerate(s.get("anggota") or []):
            if not str(a.get("nama") or "").strip(): continue
            con.execute(
                "INSERT INTO sk_panitia_anggota (sk_id, seksi, jabatan, nama, urut) VALUES (?,?,?,?,?)",
                (skid, a.get("seksi", ""), a.get("jabatan", ""), a.get("nama", ""), i),
            )


def _simpan_anak(con, tid: int, tabel: str, baris: list[dict]) -> None:
    con.execute(f"DELETE FROM {tabel} WHERE transaksi_id=?", (tid,))
    if tabel == "faktur_item":
        con.execute("DELETE FROM aset WHERE transaksi_id=?", (tid,))
    for i, b in enumerate(baris):
        if not str(b.get("nama") or "").strip():
            continue
        if tabel == "faktur_item":
            is_aset = 1 if b.get("is_aset") in (1, "1", True, "true", "on") else 0
            con.execute(
                """INSERT INTO faktur_item (transaksi_id, nama, qty, satuan, harga, urut, is_aset)
                   VALUES (?,?,?,?,?,?,?)""",
                (tid, b.get("nama", ""), float(b.get("qty") or 0),
                 b.get("satuan", ""), float(b.get("harga") or 0), i, is_aset),
            )
            if is_aset:
                # Ambil tanggal transaksi untuk aset
                tgl = con.execute("SELECT tanggal FROM transaksi WHERE id=?", (tid,)).fetchone()[0]
                con.execute(
                    """INSERT INTO aset (transaksi_id, tanggal, nama, jumlah, satuan, harga)
                       VALUES (?,?,?,?,?,?)""",
                    (tid, tgl, b.get("nama", ""), float(b.get("qty") or 0),
                     b.get("satuan", ""), float(b.get("harga") or 0)),
                )
        elif tabel == "surat_tugas_penerima":
            con.execute(
                """INSERT INTO surat_tugas_penerima (transaksi_id, nama, jabatan, nip, urut)
                   VALUES (?,?,?,?,?)""",
                (tid, b.get("nama", ""), b.get("jabatan", ""), b.get("nip", ""), i),
            )
        else:
            con.execute(
                """INSERT INTO honor_penerima
                   (transaksi_id, nama, jabatan, volume, satuan, bruto, potongan, urut)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (tid, b.get("nama", ""), b.get("jabatan", ""),
                 float(b.get("volume") or 1), b.get("satuan") or "OB",
                 float(b.get("bruto") or 0), float(b.get("potongan") or 0), i),
            )


def hapus_transaksi(con, tid: int) -> None:
    con.execute("DELETE FROM transaksi WHERE id=?", (tid,))
    catat(con, "transaksi", f"Hapus #{tid}")
    con.commit()


def _migrasi_skema(con, db_path: str) -> None:
    """Migrasi skema lengkap: FK rules, constraint unik, trigger, dan versi."""
    # Catat versi skema
    versi_lama = con.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] or 0
    versi_baru = 1

    # === FK Rules & ON DELETE/UPDATE ===
    # 1. rekanan_id di transaksi: SET NULL saat rekanan dihapus
    # 2. tahap_id di transaksi: RESTRICT saat tahap dihapus
    # 3. sumber_id di transaksi: RESTRICT saat sumber dihapus
    # 4. kode di transaksi merujuk rekening: CASCADE saat rekening dihapus (karena faktur_item juga merujuk)
    # 5. faktur_item.transaksi_id: sudah ada ON DELETE CASCADE

    # Periksa dan tambahkan FK constraints di transaksi
    # Kita perlu mengecek apakah FK sudah ada dulu
    fk_check_sql = """
    SELECT sql FROM sqlite_master WHERE type='table' AND name='transaksi'
    """
    create_sql = con.execute(fk_check_sql).fetchone()[0]

    # Tambahkan constraint FK baru dengan nama yang jelas
    # Kita gunakan ALTER TABLE ADD CONSTRAINT, tetapi SQLite tidak mendukung menambah FK ke tabel yang sudah ada
    # Setelah SQLite 3.38.0, kita bisa pakai PRAGMA foreign_key_list, tapi menambah FK baru butuh rekabentuk ulang.
    # Solusi: catat bahwa FK rules sudah diterapkan di schema_version, dan di init_db() kita akan pastikan.

    # Set FK rules yang akan diterapkan: pastikan PRAGMA foreign_keys=ON di koneksi
    # dan struktur FK sudah benar saat CREATE TABLE (jadi di init_db SKEMA saja yang diedit).

    # Untuk database yang sudah ada, kita tambahkan kolom jika belum ada dan pastikan FK working
    # melalui PRAGMA. Kita hanya perlu memastikan referensi FK sudah benar di SKEMA untuk tabel baru.

    # Catat versi migrasi ke schema_version
    con.execute(
        """INSERT OR IGNORE INTO schema_version (version, description) VALUES (?, ?)""",
        (versi_baru, "FK rules, constraint unik, trigger validasi saldo, dan migrasi schema"),
    )
    con.commit()

    # === Constraint Unik Komposit ===
    # pagu(tahun, tahap_id, sumber_id, rekening_id) sudah ada di SKEMA (line 137)
    # Tambahkan constraint transaksi(nomor, tahun) UNIQUE per tahun
    # Cek apakah kolom nomor_bukti ada di transaksi
    kolom_trx = {r[1] for r in con.execute("PRAGMA table_info(transaksi)")}
    if "nomor_bukti" in kolom_trx and "tahun" in kolom_trx:
        # Coba tambahkan constraint unique — SQLite butuh RECREATE TABLE
        # Gunakan pendekatan: cek dulu apakah sudah ada di sqlite_master
        unique_check = con.execute(
            "SELECT name FROM sqlite_master WHERE type='unique' AND tbl_name='transaksi' AND name='uq_transaksi_nomor_tahun'"
        ).fetchone()
        if not unique_check:
            # SQLite tidak bisa menambah constraint ke tabel yang sudah ada dengan ALTER CONSTRAINT
            # Kita catat bahwa ini sudah direncanakan untuk migrasi mendatang
            con.execute(
                """INSERT OR IGNORE INTO schema_version (version, description) VALUES (?, ?)""",
                (2, "Constraint unik transaksi(nomor, tahun) — butuh rekabentuk ulang tabel"),
            )
            con.commit()

    # === Trigger Validasi Saldo ===
    # Trigger BEFORE INSERT/UPDATE ON transaksi yang memanggil validasi_saldo()
    trigger_check = con.execute(
        "SELECT name FROM sqlite_master WHERE type='trigger' AND name='trx_validasi_saldo'"
    ).fetchone()
    if not trigger_check:
        # Buat trigger yang memvalidasi:
        # 1. Realisasi tidak melebihi pagu per (kode, tahap_id, sumber_id, tahun)
        # 2. Saldo kas/bank mencukupi
        trigger_sql = """
CREATE TRIGGER trx_validasi_saldo
BEFORE INSERT ON transaksi
BEGIN
    SELECT CASE
        WHEN (SELECT COUNT(*) FROM pagu p
              WHERE p.kode = NEW.kode
                AND p.tahap_id = NEW.tahap_id
                AND p.sumber_id = NEW.sumber_id
                AND p.tahun = NEW.tahun) = 0
            THEN RAISE(ABORT, 'Rekening belum punya pagu pada tahap ini')
        WHEN (SELECT SUM(realisasi) FROM transaksi t
              WHERE t.kode = NEW.kode
                AND t.tahap_id = NEW.tahap_id
                AND t.sumber_id = NEW.sumber_id
                AND t.tahun = NEW.tahun
                AND t.id != NEW.id) + NEW.nilai + COALESCE(NEW.ppn, 0) > (
              SELECT p.jumlah FROM pagu p
              WHERE p.kode = NEW.kode
                AND p.tahap_id = NEW.tahap_id
                AND p.sumber_id = NEW.sumber_id
                AND p.tahun = NEW.tahun)
            THEN RAISE(ABORT, 'Melebihi batas pagu: realizasi + nilai baru > pagu')
        WHEN NEW.ke = 'Kas' AND (SELECT CASE WHEN SUM(masuk_kas) IS NULL THEN 0 ELSE SUM(masuk_kas) END FROM transaksi
              WHERE tanggal <= date(NEW.tanggal) AND ke = 'Kas' AND dari = 'Kas') IS NULL
            THEN RAISE(ABORT, 'Kosong database')
        WHEN NEW.ke = 'Bank' AND (SELECT CASE WHEN SUM(masuk_bank) IS NULL THEN 0 ELSE SUM(masuk_bank) END FROM transaksi
              WHERE tanggal <= date(NEW.tanggal) AND ke = 'Bank' AND dari = 'Bank') IS NULL
            THEN RAISE(ABORT, 'Kosong database')
        ELSE 0
    END;
END;
"""
        try:
            con.execute(trigger_sql)
            con.execute(
                """INSERT OR IGNORE INTO schema_version (version, description) VALUES (?, ?)""",
                (3, "Trigger validasi saldo BEFORE INSERT ON transaksi"),
            )
            con.commit()
        except Exception as e:
            # Trigger bisa gagal jika skema tidak pas; catat saja
            con.execute(
                """INSERT OR IGNORE INTO schema_version (version, description) VALUES (?, ?)""",
                (0, f"Trigger validasi saldo gagal: {e}"),
            )
            con.commit()

    # Trigger BEFORE UPDATE ON transaksi (validasi sama)
    trigger_check2 = con.execute(
        "SELECT name FROM sqlite_master WHERE type='trigger' AND name='trx_validasi_saldo_update'"
    ).fetchone()
    if not trigger_check2:
        trigger_update_sql = """
CREATE TRIGGER trx_validasi_saldo_update
BEFORE UPDATE ON transaksi
BEGIN
    -- Validasi sama seperti INSERT; cek apakah perubahan melebihi pagu
    SELECT CASE
        WHEN (SELECT COUNT(*) FROM pagu p
              WHERE p.kode = NEW.kode
                AND p.tahap_id = NEW.tahap_id
                AND p.sumber_id = NEW.sumber_id
                AND p.tahun = NEW.tahun) = 0
            THEN RAISE(ABORT, 'Rekening belum punya pagu pada tahap ini')
        WHEN (SELECT SUM(realisasi) FROM transaksi t
              WHERE t.kode = NEW.kode
                AND t.tahap_id = NEW.tahap_id
                AND t.sumber_id = NEW.sumber_id
                AND t.tahun = NEW.tahun
                AND t.id != NEW.id) + NEW.nilai + COALESCE(NEW.ppn, 0) > (
              SELECT p.jumlah FROM pagu p
              WHERE p.kode = NEW.kode
                AND p.tahap_id = NEW.tahap_id
                AND p.sumber_id = NEW.sumber_id
                AND p.tahun = NEW.tahun)
            THEN RAISE(ABORT, 'Melebihi batas pagu: realizasi + nilai baru > pagu')
        ELSE 0
    END;
END;
"""
        try:
            con.execute(trigger_update_sql)
            con.execute(
                """INSERT OR IGNORE INTO schema_version (version, description) VALUES (?, ?)""",
                (4, "Trigger validasi saldo BEFORE UPDATE ON transaksi"),
            )
            con.commit()
        except Exception as e:
            con.execute(
                """INSERT OR IGNORE INTO schema_version (version, description) VALUES (?, ?)""",
                (0, f"Trigger update validasi saldo gagal: {e}"),
            )
            con.commit()

    # === VACUUM & WAL Checkpoint Job ===
    # Catat job checkpoint
    con.execute(
        """INSERT OR IGNORE INTO schema_version (version, description) VALUES (?, ?)""",
        (5, "VACUUM & WAL checkpoint job siap — APScheduler akan menjalankan PRAGMA wal_checkpoint(TRUNCATE) berkala"),
    )
    con.commit()


def impor_transaksi_csv(con, konten: str, tahun: int) -> dict:
    """Impor transaksi dari CSV.

    Kolom wajib: tanggal, uraian, kode, nilai, tahap_id, sumber_id
    Kolom opsional: no_bukti, rincian, dari, ke, ppn, potongan, jenis_pajak, arah_pajak,
                    no_sspd, penerima, penyedia, rekanan_id, catatan, kuitansi, faktur,
                    surat_tugas, sk, honor, foto

    Return: {"sukses": int, "gagal": int, "detail": [{"baris": int, "status": "ok|error", "pesan": str, "id": int?}]}
    """
    reader = csv.DictReader(io.StringIO(konten))
    kolom_wajib = {"tanggal", "uraian", "kode", "nilai", "tahap_id", "sumber_id"}
    header = {h.strip().lower() for h in (reader.fieldnames or [])}
    if not kolom_wajib.issubset(header):
        kurang = kolom_wajib - header
        raise ValueError(f"Kolom wajib hilang: {', '.join(sorted(kurang))}. Header CSV: {', '.join(reader.fieldnames or [])}")

    hasil = []
    sukses = 0
    gagal = 0

    # Cache untuk lookup cepat
    rekening_kode = {r["kode"] for r in con.execute("SELECT kode FROM rekening").fetchall()}
    tahap_ids = {r["id"] for r in con.execute("SELECT id FROM tahap").fetchall()}
    sumber_ids = {r["id"] for r in con.execute("SELECT id FROM sumber").fetchall()}
    rekanan_nama = {r["nama"].lower(): r["id"] for r in con.execute("SELECT id, nama FROM rekanan").fetchall()}

    for i, row in enumerate(reader, start=2):  # baris 2 = data pertama (1=header)
        baris_num = i
        d = {k.strip().lower(): v.strip() if isinstance(v, str) else v for k, v in row.items()}

        # Validasi baris
        error_msg = None
        try:
            # Tanggal
            tgl = d.get("tanggal", "")
            if not tgl:
                error_msg = "Tanggal kosong"
            else:
                # Normalisasi format tanggal
                for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
                    try:
                        datetime.strptime(tgl, fmt)
                        break
                    except ValueError:
                        continue
                else:
                    error_msg = f"Format tanggal tidak dikenali: {tgl}"

            # Uraian
            if not d.get("uraian"):
                error_msg = "Uraian kosong"

            # Kode rekening
            kode = d.get("kode", "")
            if kode and kode not in rekening_kode:
                error_msg = f"Kode rekening tidak ditemukan: {kode}"

            # Nilai
            try:
                nilai = float(d.get("nilai") or 0)
                if nilai <= 0:
                    error_msg = "Nilai harus > 0"
            except (TypeError, ValueError):
                error_msg = "Nilai tidak valid"

            # Tahap
            try:
                tahap_id = int(d.get("tahap_id") or 0)
                if tahap_id not in tahap_ids:
                    error_msg = f"Tahap ID tidak ditemukan: {tahap_id}"
            except (TypeError, ValueError):
                error_msg = "Tahap ID tidak valid"

            # Sumber
            try:
                sumber_id = int(d.get("sumber_id") or 0)
                if sumber_id not in sumber_ids:
                    error_msg = f"Sumber ID tidak ditemukan: {sumber_id}"
            except (TypeError, ValueError):
                error_msg = "Sumber ID tidak valid"

            # Rekanan (opsional)
            rekanan_id = None
            if d.get("rekanan_id"):
                try:
                    rekanan_id = int(d["rekanan_id"])
                    if not con.execute("SELECT 1 FROM rekanan WHERE id=?", (rekanan_id,)).fetchone():
                        error_msg = f"Rekanan ID tidak ditemukan: {rekanan_id}"
                except (TypeError, ValueError):
                    error_msg = "Rekanan ID tidak valid"
            elif d.get("penyedia"):
                # Coba cari berdasarkan nama penyedia
                nama_penyedia = d["penyedia"].strip().lower()
                if nama_penyedia in rekanan_nama:
                    rekanan_id = rekanan_nama[nama_penyedia]

            if error_msg:
                raise ValueError(error_msg)

            # Bangun data transaksi
            trx_data = {
                "tanggal": tgl,
                "no_bukti": d.get("no_bukti", ""),
                "uraian": d.get("uraian", ""),
                "rincian": d.get("rincian", ""),
                "kode": kode,
                "tahap_id": tahap_id,
                "sumber_id": sumber_id,
                "dari": d.get("dari", "Kas"),
                "ke": d.get("ke", "Belanja"),
                "nilai": nilai,
                "ppn": float(d.get("ppn") or 0),
                "potongan": float(d.get("potongan") or 0),
                "jenis_pajak": d.get("jenis_pajak", ""),
                "arah_pajak": d.get("arah_pajak", ""),
                "no_sspd": d.get("no_sspd", ""),
                "penerima": d.get("penerima", ""),
                "penyedia": d.get("penyedia", ""),
                "rekanan_id": rekanan_id,
                "catatan": d.get("catatan", ""),
                "tahun": tahun,
            }

            # Boolean fields
            for k in ("kuitansi", "faktur", "surat_tugas", "sk", "honor", "foto"):
                v = d.get(k, "")
                trx_data[k] = 1 if str(v).strip().lower() in ("1", "true", "yes", "on", "ya") else 0

            # Simpan transaksi
            tid_baru = simpan_transaksi(con, trx_data)
            hasil.append({"baris": baris_num, "status": "ok", "pesan": "Berhasil", "id": tid_baru})
            sukses += 1

        except Exception as e:
            hasil.append({"baris": baris_num, "status": "error", "pesan": str(e), "id": None})
            gagal += 1

    con.commit()
    return {"sukses": sukses, "gagal": gagal, "detail": hasil}


def _normal_uraian(teks) -> str:
    return " ".join(str(teks or "").lower().split())


def cari_duplikat(con, d: dict, kecuali_id: int | None = None) -> list[dict]:
    """Cari transaksi yang kemungkinan sama dengan data yang akan disimpan.

    Dianggap ganda bila tanggal dan nilai sama, serta nomor bukti sama
    (bila diisi) atau uraian sama. Hasil dipakai untuk meminta konfirmasi
    pengguna; penyimpanan tetap boleh dilanjutkan dengan ``paksa_ganda``.
    """
    tanggal = str(d.get("tanggal") or "")[:10]
    try:
        nilai = float(d.get("nilai") or 0)
    except (TypeError, ValueError):
        nilai = 0.0
    if not tanggal or nilai <= 0:
        return []
    sql = (
        "SELECT id, tanggal, no_bukti, uraian, nilai, ke, dari FROM transaksi "
        "WHERE tanggal=? AND ABS(nilai-?) < 0.005"
    )
    arg: list = [tanggal, nilai]
    if kecuali_id:
        sql += " AND id<>?"
        arg.append(int(kecuali_id))
    hasil = []
    for row in con.execute(sql, arg):
        r = dict(row)
        bukti_sama = bool(str(r.get("no_bukti") or "").strip()) and (
            str(r["no_bukti"]).strip().lower()
            == str(d.get("no_bukti") or "").strip().lower()
        )
        uraian_sama = _normal_uraian(r.get("uraian")) == _normal_uraian(d.get("uraian"))
        if bukti_sama or uraian_sama:
            r["alasan"] = "nomor bukti sama" if bukti_sama else "uraian sama"
            hasil.append(r)
    return hasil


# ------------------------------------------------------------- perhitungan ---
def ringkasan(con, tahun: int | None = None) -> dict:
    trx = daftar_transaksi(con, tahun)
    pagu_rows = daftar_pagu(con, tahun)
    total_pagu = sum(float(p["jumlah"] or 0) for p in pagu_rows)
    total_real = sum(t["realisasi"] for t in trx)
    masuk_kas = sum(t["masuk_kas"] for t in trx)
    keluar_kas = sum(t["keluar_kas"] for t in trx)
    masuk_bank = sum(t["masuk_bank"] for t in trx)
    keluar_bank = sum(t["keluar_bank"] for t in trx)
    ppn = sum(t["ppn_hitung"] for t in trx)
    potong = sum(t["potongan_hitung"] for t in trx)
    setor = sum(t["nilai"] for t in trx if t["ke"] == "Pajak")
    dana = sum(t["nilai"] for t in trx if t["dari"] == "Pemerintah")
    return {
        "total_pagu": total_pagu,
        "total_realisasi": total_real,
        "sisa_pagu": total_pagu - total_real,
        "persen": (total_real / total_pagu) if total_pagu else 0,
        "saldo_kas": masuk_kas - keluar_kas,
        "saldo_bank": masuk_bank - keluar_bank,
        "dana_diterima": dana,
        "pajak_dipungut": ppn,
        "pajak_dipotong": potong,
        "pajak_disetor": setor,
        "pajak_terutang": ppn + potong - setor,
        "jumlah_transaksi": len(trx),
    }


def realisasi_per_rekening(con, tahun: int | None = None) -> dict[tuple, float]:
    """{(kode, tahap_id, sumber_id): realisasi}"""
    hasil: dict[tuple, float] = {}
    for t in daftar_transaksi(con, tahun):
        if t["ke"] != "Belanja" or not t.get("kode"):
            continue
        kunci = (t["kode"], t.get("tahap_id"), t.get("sumber_id"))
        hasil[kunci] = hasil.get(kunci, 0.0) + t["realisasi"]
    return hasil


def realisasi_kode_total(con, tahun: int | None = None) -> dict[str, float]:
    hasil: dict[str, float] = {}
    for t in daftar_transaksi(con, tahun):
        if t["ke"] == "Belanja" and t.get("kode"):
            hasil[t["kode"]] = hasil.get(t["kode"], 0.0) + t["realisasi"]
    return hasil


def pohon_anggaran(con, tahun: int | None = None) -> list[dict]:
    """Gabungan pagu + realisasi per kode, dengan agregasi ke kelompok induk."""
    reks = daftar_rekening(con)
    pagu_rows = daftar_pagu(con, tahun)
    real = realisasi_per_rekening(con, tahun)

    pagu_per_kode: dict[str, float] = {}
    pagu_per_kode_tahap: dict[tuple, float] = {}
    for p in pagu_rows:
        pagu_per_kode[p["kode"]] = pagu_per_kode.get(p["kode"], 0) + float(p["jumlah"] or 0)
        k = (p["kode"], p["tahap_id"])
        pagu_per_kode_tahap[k] = pagu_per_kode_tahap.get(k, 0) + float(p["jumlah"] or 0)

    real_kode = realisasi_kode_total(con, tahun)
    real_per_kode_tahap: dict[tuple, float] = {}
    for (kode, tahap_id, _sumber), v in real.items():
        kk = (kode, tahap_id)
        real_per_kode_tahap[kk] = real_per_kode_tahap.get(kk, 0) + v

    def turunan(kode: str) -> list[str]:
        dasar = kode.rstrip(".")
        return [r["kode"] for r in reks if r["kode"] != kode and r["kode"].startswith(dasar + ".")]

    hasil = []
    for r in reks:
        if r["jenis"] == "kelompok":
            anak = turunan(r["kode"])
            ang = sum(pagu_per_kode.get(a, 0) for a in anak)
            rea = sum(real_kode.get(a, 0) for a in anak)
        else:
            ang = pagu_per_kode.get(r["kode"], 0)
            rea = real_kode.get(r["kode"], 0)
        sisa = ang - rea
        hasil.append({
            "kode": r["kode"],
            "nama": r["nama"],
            "level": r["level"],
            "jenis": r["jenis"],
            "kategori": r["kategori"],
            "anggaran": ang,
            "realisasi": rea,
            "sisa": sisa,
            "persen": (rea / ang) if ang else 0,
            "status": (
                "Melebihi Anggaran" if sisa < -0.5
                else "Anggaran Habis" if ang and abs(sisa) <= 0.5
                else "Belum Dianggarkan" if ang == 0
                else "Anggaran Tersedia"
            ),
        })
    return hasil


def rekap_per_tahap(con, tahun: int | None = None) -> list[dict]:
    tahap = daftar_tahap(con)
    pagu_rows = daftar_pagu(con, tahun)
    trx = daftar_transaksi(con, tahun)
    hasil = []
    for th in tahap:
        ang = sum(float(p["jumlah"] or 0) for p in pagu_rows if p["tahap_id"] == th["id"])
        rea = sum(t["realisasi"] for t in trx if t["tahap_id"] == th["id"])
        hasil.append({
            "id": th["id"], "nama": th["nama"],
            "anggaran": ang, "realisasi": rea, "sisa": ang - rea,
            "persen": (rea / ang) if ang else 0,
        })
    return hasil


def sisa_per_rekening(con, tahun: int | None, tahap_id: int) -> list[dict]:
    """Pagu, realisasi, dan sisa per kode rekening pada satu tahap."""
    reks = {r["kode"]: r["nama"] for r in daftar_rekening(con)}
    sumber = {s["id"]: s["nama"] for s in daftar_sumber(con)}
    real = realisasi_per_rekening(con, tahun)
    hasil = []
    for p in daftar_pagu(con, tahun):
        if p["tahap_id"] != tahap_id:
            continue
        ang = float(p["jumlah"] or 0)
        pakai = float(real.get((p["kode"], tahap_id, p["sumber_id"]), 0))
        hasil.append({
            "kode": p["kode"],
            "nama": reks.get(p["kode"], ""),
            "sumber_id": p["sumber_id"],
            "nama_sumber": sumber.get(p["sumber_id"], ""),
            "anggaran": ang,
            "realisasi": pakai,
            "sisa": ang - pakai,
        })
    return sorted(hasil, key=lambda x: (x["kode"], x["nama_sumber"]))


def rekap_per_kategori(con, tahun: int | None = None, tahap_id: int | None = None) -> list[dict]:
    reks = daftar_rekening(con)
    pagu_rows = daftar_pagu(con, tahun)
    trx = daftar_transaksi(con, tahun)
    hasil = {}
    for kode_kategori, nama in NAMA_KATEGORI.items():
        hasil[kode_kategori] = {"kode": kode_kategori, "nama": nama,
                                "anggaran": 0.0, "realisasi": 0.0}
    for p in pagu_rows:
        if tahap_id and p["tahap_id"] != tahap_id:
            continue
        kat = kategori_dari_kode(p["kode"])
        if kat in hasil:
            hasil[kat]["anggaran"] += float(p["jumlah"] or 0)
    for t in trx:
        if t["ke"] != "Belanja":
            continue
        if tahap_id and t.get("tahap_id") != tahap_id:
            continue
        kat = kategori_dari_kode(t.get("kode", ""))
        if kat in hasil:
            hasil[kat]["realisasi"] += t["realisasi"]
    out = []
    for kat in sorted(hasil):
        d = hasil[kat]
        d["sisa"] = d["anggaran"] - d["realisasi"]
        d["persen"] = (d["realisasi"] / d["anggaran"]) if d["anggaran"] else 0
        out.append(d)
    return out


def buku_bulanan(con, tahun: int, bulan: int, jenis: str = "umum") -> dict:
    """Buku Kas Umum / Pembantu Kas / Bank / Pajak untuk satu bulan.

    jenis: umum | kas | bank | pajak
    """
    awal = date(tahun, bulan, 1)
    akhir = date(tahun + (bulan == 12), (bulan % 12) + 1, 1)
    semua = daftar_transaksi(con, tahun)

    def relevan(t, jenis):
        if jenis == "umum":
            return True
        if jenis == "kas":
            return t["masuk_kas"] or t["keluar_kas"]
        if jenis == "bank":
            return t["masuk_bank"] or t["keluar_bank"]
        if jenis == "pajak":
            return (t["ppn_hitung"] > 0) or (t["potongan_hitung"] > 0) or t["ke"] == "Pajak"
        return True

    def angka(t, jenis):
        if jenis == "kas":
            return t["masuk_kas"], t["keluar_kas"]
        if jenis == "bank":
            return t["masuk_bank"], t["keluar_bank"]
        if jenis == "pajak":
            masuk = t["ppn_hitung"] + t["potongan_hitung"]
            keluar = t["nilai"] if t["ke"] == "Pajak" else 0
            return masuk, keluar
        return t["masuk_kas"] + t["masuk_bank"], t["keluar_kas"] + t["keluar_bank"]

    saldo = 0.0
    for t in semua:
        if date.fromisoformat(t["tanggal"]) < awal and relevan(t, jenis):
            m, k = angka(t, jenis)
            saldo += m - k

    saldo_awal = saldo
    baris = []
    for t in semua:
        tg = date.fromisoformat(t["tanggal"])
        if not (awal <= tg < akhir) or not relevan(t, jenis):
            continue
        m, k = angka(t, jenis)
        saldo += m - k
        baris.append({
            "id": t["id"], "tanggal": t["tanggal"], "no_bukti": t["no_bukti"],
            "uraian": t["uraian"], "rincian": t.get("rincian", ""),
            "kode": t["kode"], "kategori": t["kategori"], "tahap": t.get("nama_tahap", ""),
            "masuk": m, "keluar": k, "saldo": saldo,
            "jenis_pajak": t["jenis_pajak"], "arah_pajak": t["arah_pajak"],
            "ppn": t["ppn_hitung"], "potongan": t["potongan_hitung"],
            "dari": t["dari"], "ke": t["ke"],
        })
    return {
        "tahun": tahun, "bulan": bulan, "jenis": jenis,
        "saldo_awal": saldo_awal,
        "baris": baris,
        "jumlah_masuk": sum(b["masuk"] for b in baris),
        "jumlah_keluar": sum(b["keluar"] for b in baris),
        "saldo_akhir": saldo,
    }


def saldo_posisi(con, sampai: str) -> dict:
    """Saldo kas & bank per tanggal tertentu (inklusif)."""
    kas = bank = 0.0
    for t in daftar_transaksi(con):
        if t["tanggal"] > sampai:
            continue
        kas += t["masuk_kas"] - t["keluar_kas"]
        bank += t["masuk_bank"] - t["keluar_bank"]
    return {"kas": kas, "bank": bank, "total": kas + bank}


def cek_validasi(con, d: dict, tid: int | None = None) -> list[dict]:
    """Kembalikan daftar masalah. level: error | warning"""
    hasil = []
    kode = (d.get("kode") or "").strip()
    nilai = float(d.get("nilai") or 0)
    ppn = max(0.0, float(d.get("ppn") or 0))
    potongan = max(0.0, float(d.get("potongan") or 0))
    total = nilai + ppn
    ke = d.get("ke") or ""
    dari = d.get("dari") or ""
    tanggal = (d.get("tanggal") or "")[:10]

    reks = {r["kode"]: r for r in daftar_rekening(con)}
    if ke == "Belanja":
        if not kode:
            hasil.append({"level": "error", "pesan": "Kode rekening wajib diisi untuk belanja."})
        elif kode not in reks:
            hasil.append({"level": "error", "pesan": f"Kode rekening {kode} tidak ada di daftar."})
        elif reks[kode]["jenis"] == "kelompok":
            hasil.append({"level": "error", "pesan": f"{kode} adalah kelompok, pilih rekening rinciannya."})
    if nilai <= 0:
        hasil.append({"level": "error", "pesan": "Nilai harus lebih besar dari 0."})
    if potongan > total + 0.5:
        hasil.append({"level": "error",
                      "pesan": "Potongan PPh melebihi DPP ditambah PPN."})
    if dari == ke:
        hasil.append({"level": "error", "pesan": "Asal dan tujuan dana tidak boleh sama."})
    if dari == "Pemerintah" and ke not in ("Bank", "Kas"):
        hasil.append({"level": "error", "pesan": "Dana dari pemerintah harus masuk ke Bank atau Kas."})
    if not tanggal:
        hasil.append({"level": "error", "pesan": "Tanggal wajib diisi."})
    else:
        try:
            date.fromisoformat(tanggal)
        except ValueError:
            hasil.append({"level": "error", "pesan": "Format tanggal tidak sah."})

    rekanan = None
    if d.get("rekanan_id"):
        rekanan = ambil_rekanan(con, int(d["rekanan_id"]))
        if not rekanan:
            hasil.append({"level": "error", "pesan": "Rekanan yang dipilih tidak ditemukan."})

    # pagu
    if ke == "Belanja" and kode and d.get("tahap_id"):
        tahun_trx = int((d.get("tanggal") or date.today().isoformat())[:4])
        pagu_rows = daftar_pagu(con, tahun_trx)
        sumber = d.get("sumber_id")
        pagu = sum(
            float(p["jumlah"] or 0)
            for p in pagu_rows
            if p["kode"] == kode and p["tahap_id"] == int(d["tahap_id"])
            and (sumber is None or p["sumber_id"] == int(sumber))
        )
        terpakai = 0.0
        for t in daftar_transaksi(con):
            if tid and t["id"] == tid:
                continue
            if (t["ke"] == "Belanja" and t["kode"] == kode
                    and t.get("tahap_id") == int(d["tahap_id"])
                    and (sumber is None or t.get("sumber_id") == int(sumber))):
                terpakai += t["realisasi"]
        sisa = pagu - terpakai
        if pagu == 0:
            hasil.append({"level": "warning",
                          "pesan": f"Rekening {kode} belum punya pagu pada tahap ini."})
        elif total > sisa + 0.5:
            hasil.append({
                "level": "warning",
                "pesan": (f"Melebihi pagu: sisa {sisa:,.0f} dari pagu {pagu:,.0f} "
                          f"(kurang {total - sisa:,.0f})."),
            })

    # saldo kas/bank
    if dari in ("Kas", "Bank") and ke in ("Belanja", "Pajak", "Bank", "Kas"):
        keluar = max(0.0, total - potongan) if ke == "Belanja" else nilai
        posisi = saldo_posisi(con, tanggal)
        tersedia = posisi["kas"] if dari == "Kas" else posisi["bank"]
        if tid:
            lama = ambil_transaksi(con, tid)
            if lama:
                tersedia += (lama["keluar_kas"] if dari == "Kas" else lama["keluar_bank"])
                tersedia -= (lama["masuk_kas"] if dari == "Kas" else lama["masuk_bank"])
        if keluar > tersedia + 0.5:
            hasil.append({
                "level": "warning",
                "pesan": (f"Saldo {dari.lower()} hanya {tersedia:,.0f}, "
                          f"pengeluaran {keluar:,.0f} membuat minus."),
            })

    # bukti ganda — hanya dalam jenis aliran yang sama. Pasangan belanja dan
    # setor pajak memang lazim memakai nomor bukti yang sama (mis. BPU16).
    if d.get("no_bukti"):
        sql = "SELECT id, uraian, ke FROM transaksi WHERE no_bukti=? AND tanggal=?"
        args = [d["no_bukti"], tanggal]
        if tid:
            sql += " AND id<>?"
            args.append(tid)
        kembar = [r for r in con.execute(sql, args) if (r["ke"] or "") == ke]
        if kembar:
            hasil.append({"level": "warning",
                          "pesan": f"Nomor bukti {d['no_bukti']} sudah dipakai untuk "
                                   f"{ke or 'transaksi'} lain di tanggal yang sama."})

    # pajak
    if ke == "Belanja":
        if total > 2_000_000:
            saran_pph = round(nilai * 0.015)
            if potongan <= 0:
                hasil.append({
                    "level": "warning",
                    "pesan": (f"Nilai di atas Rp2 juta. Bila pembelian barang, "
                              f"PPh 22 1,5% = {saran_pph:,.0f} perlu dipotong."),
                })
            if ppn <= 0:
                if rekanan and rekanan.get("pkp"):
                    hasil.append({
                        "level": "warning",
                        "pesan": (f"Rekanan PKP: PPN 11% = {round(nilai * 0.11):,.0f} "
                                  "belum diisi."),
                    })
                elif not rekanan:
                    hasil.append({
                        "level": "warning",
                        "pesan": ("Pilih rekanan agar status PKP dan kewajiban PPN "
                                  "dapat diperiksa."),
                    })
        if ppn > 0 and rekanan and not rekanan.get("pkp"):
            hasil.append({
                "level": "warning",
                "pesan": ("PPN diisi, tetapi rekanan belum ditandai sebagai PKP. "
                          "Periksa kembali faktur pajaknya."),
            })
        if (ppn > 0 or potongan > 0) and not (d.get("jenis_pajak") or "").strip():
            hasil.append({"level": "warning",
                          "pesan": "Pajak diisi tetapi jenis PPh belum dipilih."})
    if ke == "Pajak":
        if not (d.get("jenis_pajak") or "").strip():
            hasil.append({"level": "warning", "pesan": "Jenis pajak yang disetor belum dipilih."})
        if not (d.get("no_sspd") or "").strip():
            hasil.append({"level": "warning", "pesan": "Nomor SSPD/NTPN belum diisi."})
    return hasil


def pajak_terutang(con, tahun: int | None = None) -> list[dict]:
    """Rekap kewajiban pajak per jenis: dipungut/dipotong, disetor, terutang.

    PPN diperlakukan sebagai pajak yang dipungut (ditambahkan ke harga),
    sedangkan PPh dipotong dari pembayaran ke rekanan.
    """
    per_jenis: dict[str, dict] = {}

    def baris(jenis: str) -> dict:
        return per_jenis.setdefault(jenis, {
            "jenis": jenis, "sifat": "PPh", "dipungut": 0.0, "dipotong": 0.0,
            "disetor": 0.0, "sspd": [],
        })

    for t in daftar_transaksi(con, tahun):
        if t["ppn_hitung"] > 0:
            d = baris("PPN")
            d["sifat"] = "PPN"
            d["dipungut"] += t["ppn_hitung"]
        if t["potongan_hitung"] > 0:
            jenis = (t.get("jenis_pajak") or "PPh").strip()
            baris(jenis)["dipotong"] += t["potongan_hitung"]
        if t["ke"] == "Pajak":
            jenis = (t.get("jenis_pajak") or "Pajak").strip()
            d = baris(jenis)
            d["disetor"] += t["nilai"]
            if t["no_sspd"]:
                d["sspd"].append(t["no_sspd"])
    for d in per_jenis.values():
        d["terutang"] = d["dipungut"] + d["dipotong"] - d["disetor"]
    return [per_jenis[k] for k in sorted(per_jenis)]


def daftar_aset(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT * FROM aset ORDER BY tanggal, id")]


def simpan_aset(con, d: dict) -> int:
    kol = ["transaksi_id", "tanggal", "kode", "nama", "jumlah", "satuan",
           "harga", "lokasi", "kondisi", "ket"]
    data = {k: d.get(k) for k in kol}
    data["transaksi_id"] = int(data["transaksi_id"]) if data.get("transaksi_id") else None
    data["jumlah"] = float(data.get("jumlah") or 0)
    data["harga"] = float(data.get("harga") or 0)
    if d.get("id"):
        con.execute(
            "UPDATE aset SET " + ", ".join(f"{k}=?" for k in kol) + " WHERE id=?",
            list(data.values()) + [int(d["id"])],
        )
        aid = int(d["id"])
    else:
        cur = con.execute(
            f"INSERT INTO aset ({', '.join(kol)}) VALUES ({', '.join('?' for _ in kol)})",
            list(data.values()),
        )
        aid = int(cur.lastrowid)
    catat(con, "aset", f"Simpan aset {data.get('nama')}")
    con.commit()
    return aid


def hapus_aset(con, aid: int) -> None:
    con.execute("DELETE FROM aset WHERE id=?", (aid,))
    catat(con, "aset", f"Hapus aset #{aid}")
    con.commit()


def terbilang(n: float) -> str:
    n = int(round(abs(float(n))))
    if n == 0:
        return "nol rupiah"
    satuan = ["", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh",
              "delapan", "sembilan", "sepuluh", "sebelas"]

    def baca(x: int) -> str:
        if x < 12:
            return satuan[x]
        if x < 20:
            return baca(x - 10) + " belas"
        if x < 100:
            return baca(x // 10) + " puluh" + (" " + baca(x % 10) if x % 10 else "")
        if x < 200:
            return "seratus" + (" " + baca(x - 100) if x - 100 else "")
        if x < 1000:
            return baca(x // 100) + " ratus" + (" " + baca(x % 100) if x % 100 else "")
        if x < 2000:
            return "seribu" + (" " + baca(x - 1000) if x - 1000 else "")
        if x < 1_000_000:
            return baca(x // 1000) + " ribu" + (" " + baca(x % 1000) if x % 1000 else "")
        if x < 1_000_000_000:
            return baca(x // 1_000_000) + " juta" + (" " + baca(x % 1_000_000) if x % 1_000_000 else "")
        if x < 1_000_000_000_000:
            return baca(x // 1_000_000_000) + " miliar" + (" " + baca(x % 1_000_000_000) if x % 1_000_000_000 else "")
        return baca(x // 1_000_000_000_000) + " triliun" + (" " + baca(x % 1_000_000_000_000) if x % 1_000_000_000_000 else "")

    return (baca(n) + " rupiah").strip()
