"""
store.py — Lapisan data & logika pembukuan BOS (SQLite).

Semua perhitungan (kas, bank, pajak, realisasi, pagu) ada di sini supaya
web app dan ekspor Excel memakai angka yang sama persis.
"""
from __future__ import annotations

import base64
import binascii
import csv
import io
import json
import os
import re
import sqlite3
import tempfile
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
DB_PATH = os.path.join(DATA_DIR, "bos.db")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")

# nama berkas cadangan yang boleh dipulihkan: bos-… (manual), auto-…
# (otomatis), sebelum-pulih-… (pengaman), atau nama khusus lain berakhiran .db
POLA_BACKUP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.db$")
TERJADWAL_DIR = "terjadwal"
POLA_TERJADWAL = re.compile(r"^terjadwal-\d{8}-\d{6}\.db$")
BATAS_BACKUP = {"bos": 40, "auto": 40, "sebelum-pulih": 10,
                "sebelum-migrasi": 10, "sebelum-hapus": 20,
                "sebelum-buka-kunci": 10, "pindah": 10, "sebelum-update": 30,
                "terjadwal": 10}
JEDA_BACKUP_OTOMATIS = 120  # detik; hindari puluhan salinan saat menyimpan beruntun

INTERVAL_BACKUP_TERJADWAL_DEFAULT = 3  # hari
INTERVAL_BACKUP_TERJADWAL_MIN = 1
INTERVAL_BACKUP_TERJADWAL_MAX = 30
META_INTERVAL_TERJADWAL = "backup_terjadwal_interval_hari"

# Nilai asal/tujuan dana yang dikenal aplikasi. Kombinasi yang sah tetap
# diperiksa di cek_validasi (Pemerintah hanya ke Bank/Kas, asal != tujuan).
DARI_SAH = {"Pemerintah", "Kas", "Bank"}
KE_SAH = {"Belanja", "Pajak", "Kas", "Bank"}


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


# ------------------------------------------------------------ nilai uang ---
def rupiah(n) -> int:
    """Ubah nilai uang menjadi rupiah bulat dengan pembulatan ROUND_HALF_UP.

    Aplikasi menyimpan uang sebagai bilangan bulat rupiah di kolom ``REAL``.
    Nilai negatif, NaN, dan tak hingga ditolak agar kesalahan input tidak
    menyebar ke laporan.
    """
    if n is None or (isinstance(n, str) and not n.strip()):
        return 0
    if isinstance(n, bool):
        n = int(n)
    try:
        d = Decimal(str(n).strip())
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"Nilai uang tidak sah: {n!r}")
    if not d.is_finite():
        raise ValueError("Nilai uang tidak boleh NaN atau tak hingga.")
    if d < 0:
        raise ValueError("Nilai uang tidak boleh negatif.")
    try:
        return int(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except InvalidOperation:
        raise ValueError(f"Nilai uang terlalu besar: {n!r}")


def _nilai_data(n) -> int:
    """Baca nilai uang lama secara toleran; data tidak sah dianggap 0."""
    try:
        return rupiah(n)
    except (TypeError, ValueError):
        return 0


# ------------------------------------------------------------------ skema ---
SKEMA = """
CREATE TABLE IF NOT EXISTS meta (
    k TEXT PRIMARY KEY,
    v TEXT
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
    dari TEXT NOT NULL DEFAULT 'Kas',
    ke TEXT NOT NULL DEFAULT 'Belanja',
    nilai REAL NOT NULL DEFAULT 0,
    ppn REAL NOT NULL DEFAULT 0,
    potongan REAL NOT NULL DEFAULT 0,
    jenis_pajak TEXT DEFAULT '',
    arah_pajak TEXT DEFAULT '',
    no_sspd TEXT DEFAULT '',
    masa_pajak TEXT DEFAULT '',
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
    harga_satuan REAL NOT NULL DEFAULT 0,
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

CREATE TABLE IF NOT EXISTS transaksi_lampiran (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaksi_id INTEGER NOT NULL REFERENCES transaksi(id) ON DELETE CASCADE,
    nama TEXT DEFAULT '',
    tipe TEXT DEFAULT '',
    ukuran INTEGER DEFAULT 0,
    data TEXT DEFAULT '',
    dibuat TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT,
    aksi TEXT,
    detail TEXT,
    objek TEXT,
    sebelum TEXT,
    sesudah TEXT
);

CREATE TABLE IF NOT EXISTS saldo_awal (
    tahun INTEGER PRIMARY KEY,
    kas REAL NOT NULL DEFAULT 0,
    bank REAL NOT NULL DEFAULT 0,
    catatan TEXT DEFAULT '',
    terkunci INTEGER NOT NULL DEFAULT 0,
    dikunci TEXT,
    dibuat TEXT,
    diubah TEXT
);

CREATE TABLE IF NOT EXISTS riwayat_update (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT NOT NULL,
    selesai TEXT,
    versi_asal TEXT DEFAULT '',
    versi_tujuan TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'proses',
    backup_db TEXT DEFAULT '',
    backup_program TEXT DEFAULT '',
    changelog TEXT DEFAULT '',
    pesan TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS rekonsiliasi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tahun INTEGER NOT NULL DEFAULT 0,
    nama_berkas TEXT DEFAULT '',
    format_berkas TEXT DEFAULT '',
    nama_bank TEXT DEFAULT '',
    periode_dari TEXT DEFAULT '',
    periode_sampai TEXT DEFAULT '',
    saldo_awal_mutasi REAL NOT NULL DEFAULT 0,
    saldo_akhir_mutasi REAL,
    pemetaan TEXT DEFAULT '{}',
    jumlah_baris INTEGER NOT NULL DEFAULT 0,
    catatan TEXT DEFAULT '',
    dibuat TEXT,
    diubah TEXT
);

CREATE TABLE IF NOT EXISTS rekonsiliasi_baris (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sesi_id INTEGER NOT NULL REFERENCES rekonsiliasi(id) ON DELETE CASCADE,
    urut INTEGER NOT NULL DEFAULT 0,
    tanggal TEXT NOT NULL DEFAULT '',
    uraian TEXT DEFAULT '',
    debit REAL NOT NULL DEFAULT 0,
    kredit REAL NOT NULL DEFAULT 0,
    dibuat TEXT
);

CREATE TABLE IF NOT EXISTS rekonsiliasi_pasangan (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sesi_id INTEGER NOT NULL REFERENCES rekonsiliasi(id) ON DELETE CASCADE,
    baris_id INTEGER NOT NULL REFERENCES rekonsiliasi_baris(id) ON DELETE CASCADE,
    transaksi_id INTEGER NOT NULL,
    trx_tanggal TEXT DEFAULT '',
    trx_no_bukti TEXT DEFAULT '',
    trx_uraian TEXT DEFAULT '',
    trx_nilai REAL NOT NULL DEFAULT 0,
    arah TEXT NOT NULL DEFAULT '',
    jenis TEXT NOT NULL DEFAULT 'otomatis',
    catatan TEXT DEFAULT '',
    dibuat TEXT,
    UNIQUE (sesi_id, baris_id),
    UNIQUE (sesi_id, transaksi_id)
);

CREATE TABLE IF NOT EXISTS rekonsiliasi_selisih (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sesi_id INTEGER NOT NULL REFERENCES rekonsiliasi(id) ON DELETE CASCADE,
    jenis TEXT NOT NULL DEFAULT '',
    referensi_id INTEGER NOT NULL DEFAULT 0,
    tanggal TEXT DEFAULT '',
    uraian TEXT DEFAULT '',
    arah TEXT DEFAULT '',
    nilai REAL NOT NULL DEFAULT 0,
    alasan TEXT NOT NULL DEFAULT '',
    dibuat TEXT,
    diubah TEXT,
    UNIQUE (sesi_id, jenis, referensi_id)
);

CREATE INDEX IF NOT EXISTS ix_trx_tgl ON transaksi (tanggal);
CREATE INDEX IF NOT EXISTS ix_trx_kode ON transaksi (kode);
CREATE INDEX IF NOT EXISTS ix_pagu_kode ON pagu (kode);
CREATE INDEX IF NOT EXISTS ix_faktur_transaksi ON faktur_item (transaksi_id);
CREATE INDEX IF NOT EXISTS ix_honor_transaksi ON honor_penerima (transaksi_id);
CREATE INDEX IF NOT EXISTS ix_st_penerima_transaksi ON surat_tugas_penerima (transaksi_id);
CREATE INDEX IF NOT EXISTS ix_lampiran_transaksi ON transaksi_lampiran (transaksi_id);
CREATE INDEX IF NOT EXISTS ix_aset_transaksi ON aset (transaksi_id);
CREATE INDEX IF NOT EXISTS ix_rekonsiliasi_tahun ON rekonsiliasi (tahun);
CREATE INDEX IF NOT EXISTS ix_rekonsiliasi_baris_sesi ON rekonsiliasi_baris (sesi_id);
CREATE INDEX IF NOT EXISTS ix_rekonsiliasi_pasangan_sesi ON rekonsiliasi_pasangan (sesi_id);
CREATE INDEX IF NOT EXISTS ix_rekonsiliasi_selisih_sesi ON rekonsiliasi_selisih (sesi_id);
"""

SKEMA_SAAT_INI = 4
KOLOM_UANG = [
    ("pagu", "jumlah"),
    ("transaksi", "nilai"),
    ("transaksi", "ppn"),
    ("transaksi", "potongan"),
    ("faktur_item", "harga"),
    ("honor_penerima", "harga_satuan"),
    ("honor_penerima", "bruto"),
    ("honor_penerima", "potongan"),
    ("aset", "harga"),
    ("saldo_awal", "kas"),
    ("saldo_awal", "bank"),
]


def skema_tersimpan(con) -> int:
    row = con.execute("SELECT v FROM meta WHERE k='skema'").fetchone()
    try:
        return int(str(row["v"]).strip()) if row else 0
    except (TypeError, ValueError):
        return 0


def _ada_data_uang(con) -> bool:
    for tabel, kolom in KOLOM_UANG:
        if con.execute(
            f"SELECT 1 FROM {tabel} WHERE COALESCE({kolom}, 0) <> 0 LIMIT 1"
        ).fetchone():
            return True
    return False


def migrasi_skema_2(con) -> bool:
    """Normalisasi semua nilai uang lama menjadi rupiah bulat.

    Idempoten: penanda ``meta.skema`` mencegah migrasi berjalan dua kali.
    Cadangan ``sebelum-migrasi`` dibuat hanya bila database sudah berisi
    data uang, supaya database baru tidak menghasilkan cadangan kosong.
    Skema 4 menambahkan tabel rekonsiliasi mutasi bank (tanpa mengubah
    nilai data lama); rollback skema tersedia lewat ``rollback_skema_4``.
    """
    if skema_tersimpan(con) >= SKEMA_SAAT_INI:
        return False
    con.commit()  # pastikan perubahan skema terlihat oleh API backup SQLite
    if _ada_data_uang(con):
        try:
            backup_db("sebelum-migrasi")
        except (OSError, sqlite3.Error):
            pass
    # Tabel skema 4 juga disiapkan bila migrasi dipanggil langsung tanpa
    # init_db(); seluruh DDL bersifat CREATE ... IF NOT EXISTS.
    if not con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='rekonsiliasi'"
    ).fetchone():
        con.executescript(SKEMA)
    jumlah = 0
    # Skema 3: harga_satuan honor diturunkan dari bruto/volume untuk data lama
    # yang belum punya harga satuan. Bruto TIDAK diubah agar total lama utuh.
    if skema_tersimpan(con) < 3:
        kolom_h = {r[1] for r in con.execute("PRAGMA table_info(honor_penerima)")}
        if "harga_satuan" in kolom_h:
            rows = con.execute(
                "SELECT rowid AS _rid, volume, bruto, harga_satuan "
                "FROM honor_penerima WHERE COALESCE(harga_satuan, 0) = 0 "
                "AND COALESCE(bruto, 0) <> 0"
            ).fetchall()
            for row in rows:
                hs = _nilai_data(row["harga_satuan"])
                if hs <= 0:
                    vol = 0.0
                    try:
                        vol = float(row["volume"] or 0)
                    except (TypeError, ValueError):
                        vol = 0.0
                    bruto = _nilai_data(row["bruto"])
                    hs = round(bruto / vol) if vol > 0 else bruto
                    if hs > 0:
                        con.execute(
                            "UPDATE honor_penerima SET harga_satuan=? WHERE rowid=?",
                            (hs, row["_rid"]),
                        )
                        jumlah += 1
    for tabel, kolom in KOLOM_UANG:
        for row in con.execute(
            f"SELECT rowid AS _rid, {kolom} AS _nilai FROM {tabel}"
        ):
            lama = row["_nilai"]
            baru = _nilai_data(lama)
            try:
                berubah = lama is None or float(lama) != float(baru)
            except (TypeError, ValueError):
                berubah = True
            if berubah:
                con.execute(
                    f"UPDATE {tabel} SET {kolom}=? WHERE rowid=?",
                    (baru, row["_rid"]),
                )
                jumlah += 1
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('skema', ?) "
        "ON CONFLICT (k) DO UPDATE SET v=excluded.v",
        (str(SKEMA_SAAT_INI),),
    )
    catat(
        con,
        "migrasi",
        f"Normalisasi uang ke skema {SKEMA_SAAT_INI}: {jumlah} nilai",
    )
    con.commit()
    return True


def rollback_skema_4(con) -> bool:
    """Rollback skema 4 -> 3: hapus tabel rekonsiliasi mutasi bank.

    Data rekonsiliasi tidak lagi tersedia setelah rollback; cadangan
    ``sebelum-migrasi`` (bila ada data uang) atau cadangan manual tetap
    dapat dipakai untuk memulihkan. Pemanggilan berulang aman (idempoten).
    """
    if skema_tersimpan(con) < 4:
        return False
    for tabel in ("rekonsiliasi_selisih", "rekonsiliasi_pasangan",
                  "rekonsiliasi_baris", "rekonsiliasi"):
        con.execute(f"DROP TABLE IF EXISTS {tabel}")
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('skema', '3') "
        "ON CONFLICT (k) DO UPDATE SET v=excluded.v"
    )
    catat(con, "migrasi", "Rollback skema 4 ke 3: tabel rekonsiliasi dihapus")
    con.commit()
    return True


def _kosongkan_nomor_pajak(con) -> int:
    """Sekali saja: kosongkan nomor bukti transaksi Pajak lama.

    BKU dan Buku Pembantu Pajak resmi tidak memakai nomor bukti untuk baris
    setor pajak. Penanda di ``meta`` membuat pembersihan hanya berjalan sekali,
    sehingga nomor yang sengaja diisi manual setelah pembaruan tidak ikut
    terhapus pada pemakaian berikutnya.
    """
    if con.execute(
        "SELECT 1 FROM meta WHERE k='nomor_pajak_dikosongkan'"
    ).fetchone():
        return 0
    cur = con.execute(
        "UPDATE transaksi SET no_bukti='' "
        "WHERE ke='Pajak' AND TRIM(COALESCE(no_bukti, '')) <> ''"
    )
    jumlah = cur.rowcount or 0
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('nomor_pajak_dikosongkan', '1') "
        "ON CONFLICT (k) DO UPDATE SET v=excluded.v"
    )
    if jumlah:
        catat(con, "migrasi", f"Kosongkan nomor bukti {jumlah} transaksi pajak")
    con.commit()
    return jumlah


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
    if "harga_satuan" not in kolom_honor:
        con.execute("ALTER TABLE honor_penerima ADD COLUMN harga_satuan REAL NOT NULL DEFAULT 0")
        # Baris lama: harga satuan = bruto / volume (volume 0 -> bruto).
        con.execute(
            "UPDATE honor_penerima SET harga_satuan = "
            "CASE WHEN COALESCE(volume, 0) > 0 THEN bruto / volume ELSE bruto END "
            "WHERE COALESCE(harga_satuan, 0) = 0 AND COALESCE(bruto, 0) <> 0"
        )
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
                            ("masa_pajak", "TEXT DEFAULT ''")):
        if kolom not in kolom_trx:
            con.execute(f"ALTER TABLE transaksi ADD COLUMN {kolom} {definisi}")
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
    kolom_log = {r[1] for r in con.execute("PRAGMA table_info(log)")}
    for kolom in ("objek", "sebelum", "sesudah"):
        if kolom not in kolom_log:
            con.execute(f"ALTER TABLE log ADD COLUMN {kolom} TEXT")
    con.commit()
    migrasi_skema_2(con)
    _kosongkan_nomor_pajak(con)
    # Buang tarif PPh 22/PPh 26 yang mungkin tersimpan di database lama.
    tarif_pajak(con)
    con.close()


# ------------------------------------------------------------ tarif pajak ---
TARIF_PAJAK_DEFAULT = {
    "PPh 21": 5,
    "PPh 23": 2,
    "PPh 4(2)": 10,
    "PPN": 11,
}
JENIS_PAJAK_DIHAPUS = ("PPh 22", "PPh 26")


def jenis_pajak_dihapus(jenis: str | None) -> bool:
    """True bila jenis pajak termasuk PPh 22/PPh 26 yang sudah dihapus."""
    j = re.sub(r"[^a-z0-9]", "", (jenis or "").lower())
    return j in ("pph22", "pph26")


def _simpan_tarif(con, simpan: dict) -> None:
    """Tulis ulang ``meta.tarif_pajak`` tanpa jenis pajak yang dihapus."""
    import json as _json

    bersih = {k: v for k, v in simpan.items() if not jenis_pajak_dihapus(k)}
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('tarif_pajak', ?) "
        "ON CONFLICT (k) DO UPDATE SET v=excluded.v",
        (_json.dumps(bersih, ensure_ascii=False),),
    )
    con.commit()


def tarif_pajak(con, jenis: str | None = None) -> dict | float | None:
    """Baca tarif pajak dari ``meta.tarif_pajak`` (JSON).

    Jika ``meta.tarif_pajak`` belum ada, ditambikeun default. Tarif PPh 22 dan
    PPh 26 yang masih tersimpan di database lama dibuang permanen saat dibaca,
    supaya tidak muncul kembali di UI maupun laporan.
    """
    import json as _json

    row = con.execute("SELECT v FROM meta WHERE k='tarif_pajak'").fetchone()
    if row:
        try:
            simpan = _json.loads(row["v"])
        except Exception:
            simpan = {}
        if not isinstance(simpan, dict):
            simpan = {}
        bersih = {k: v for k, v in simpan.items() if not jenis_pajak_dihapus(k)}
        if bersih != simpan:
            _simpan_tarif(con, bersih)
        simpan = bersih
    else:
        simpan = dict(TARIF_PAJAK_DEFAULT)
        _simpan_tarif(con, simpan)

    # Gabungkan default + simpan (simpan prioritas lebih tinggi)
    gabung = dict(TARIF_PAJAK_DEFAULT)
    gabung.update(simpan)

    if jenis is not None:
        return gabung.get(jenis)
    return gabung


def set_tarif_pajak(con, jenis: str, tarif: float | int) -> None:
    """Simpan per-update satu tarif pajak ke ``meta.tarif_pajak`` (JSON)."""
    import json as _json

    if jenis_pajak_dihapus(jenis):
        raise ValueError("PPh 22 dan PPh 26 sudah dihapus dari aplikasi.")
    row = con.execute("SELECT v FROM meta WHERE k='tarif_pajak'").fetchone()
    if row:
        try:
            simpan = _json.loads(row["v"])
        except Exception:
            simpan = {}
        if not isinstance(simpan, dict):
            simpan = {}
    else:
        simpan = dict(TARIF_PAJAK_DEFAULT)
    simpan = {k: v for k, v in simpan.items() if not jenis_pajak_dihapus(k)}
    simpan[jenis] = float(tarif)
    _simpan_tarif(con, simpan)


def hitung_pph(nilai: int, jenis: str, con) -> int:
    """Hitung nominal PPh dari DPP (nilai) dan tarif aktif jenis PPh.

    PPh 22 dan PPh 26 sudah dihapus; hitsenya selalu 0 bila dipanggil.
    Hasil dibulatkan ke rupiah bulat (ROUND_HALF_UP) via :func:`rupiah`.
    """
    if jenis_pajak_dihapus(jenis):
        return 0
    tar = tarif_pajak(con, jenis)
    if tar is None:
        return 0
    return rupiah(nilai * (tar / 100.0))




def folder_terjadwal() -> str:
    return os.path.join(BACKUP_DIR, TERJADWAL_DIR)


def _folder_meta() -> str:
    return os.path.join(BACKUP_DIR, ".meta")


def _rel_backup(penuh: str) -> str:
    try:
        return os.path.relpath(penuh, BACKUP_DIR).replace(os.sep, "/")
    except ValueError:
        return os.path.basename(penuh)


def _path_meta(rel: str) -> str:
    kunci = rel.replace("/", "__").replace("\\", "__") + ".json"
    return os.path.join(_folder_meta(), kunci)


def _baca_meta(rel: str) -> dict:
    try:
        with open(_path_meta(rel), "r", encoding="utf-8") as f:
            isi = json.load(f)
        return isi if isinstance(isi, dict) else {}
    except (OSError, ValueError):
        return {}


def _tulis_meta(rel: str, isi: dict) -> None:
    path = _path_meta(rel)
    tmp = path + ".tmp"
    try:
        os.makedirs(_folder_meta(), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(isi, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _hapus_meta(rel: str) -> None:
    try:
        os.remove(_path_meta(rel))
    except OSError:
        pass


def _waktu_berkas(penuh: str) -> str:
    return datetime.fromtimestamp(os.path.getmtime(penuh)).strftime("%Y-%m-%d %H:%M:%S")


def _simpan_hasil_periksa(rel: str, penuh: str, status: str) -> None:
    try:
        st = os.stat(penuh)
        _tulis_meta(rel, {
            "berkas": rel,
            "ukuran": st.st_size,
            "waktu": _waktu_berkas(penuh),
            "integritas": status,
            "diperiksa": sekarang(),
        })
    except OSError:
        pass


def _salin_sqlite(sumber_path: str, tujuan_path: str) -> None:
    """Salin database memakai API backup SQLite (aman untuk WAL)."""
    asal = sqlite3.connect(sumber_path, timeout=10)
    try:
        tujuan = sqlite3.connect(tujuan_path, timeout=10)
        try:
            asal.backup(tujuan)
        finally:
            tujuan.close()
    finally:
        asal.close()


def integritas_database(path: str) -> str:
    """Jalankan PRAGMA integrity_check; kembalikan 'ok' atau pesan masalah."""
    if not path or not os.path.isfile(path):
        return "Berkas tidak ditemukan."
    try:
        if os.path.getsize(path) == 0:
            return "Berkas kosong."
    except OSError as e:
        return str(e) or "Berkas tidak dapat dibaca."
    try:
        con = sqlite3.connect(path, timeout=10)
        try:
            baris = con.execute("PRAGMA integrity_check").fetchall()
            ada_meta = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'"
            ).fetchone()
        finally:
            con.close()
    except (sqlite3.Error, OSError) as e:
        return str(e) or "Berkas tidak dapat dibaca."
    pesan = [str(r[0]) for r in baris if r and r[0] is not None]
    if len(pesan) == 1 and pesan[0].strip().lower() == "ok":
        if not ada_meta:
            return "Berkas bukan database aplikasi yang dikenali."
        return "ok"
    return "; ".join(pesan)[:500] or "Pemeriksaan integritas tidak mengembalikan hasil."


def backup_db(awalan: str = "bos", folder: str | None = None) -> str | None:
    """Salin database ke folder cadangan.

    ``awalan`` menentukan kelompok berkas: ``bos`` (manual), ``auto``
    (otomatis setiap ada perubahan), ``sebelum-pulih`` (pengaman
    sebelum data dipulihkan), ``sebelum-migrasi``, ``sebelum-hapus``, atau
    ``terjadwal``. Tiap kelompok disimpan terpisah batasnya.

    Penyalinan memakai API backup SQLite, bukan ``shutil.copy2``: file
    database yang sedang hidup (mode WAL) tidak boleh disalin mentah,
    karena hasilnya bisa tidak konsisten.
    """
    if not os.path.exists(DB_PATH):
        return None
    tujuan_dir = folder or BACKUP_DIR
    os.makedirs(tujuan_dir, exist_ok=True)
    nama = awalan + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".db"
    tujuan = os.path.join(tujuan_dir, nama)
    if os.path.exists(tujuan):
        try:
            os.remove(tujuan)
            _hapus_meta(_rel_backup(tujuan))
        except OSError:
            pass
    try:
        _salin_sqlite(DB_PATH, tujuan)
    except Exception:
        try:
            if os.path.exists(tujuan):
                os.remove(tujuan)
        except OSError:
            pass
        raise
    pola = re.compile(rf"^{re.escape(awalan)}-\d{{8}}-\d{{6}}\.db$")
    cadangan_lama = sorted(
        (f for f in os.listdir(tujuan_dir) if pola.match(f)),
        reverse=True,
    )
    batas = BATAS_BACKUP.get(awalan, 40)
    for lama in cadangan_lama[batas:]:
        penuh_lama = os.path.join(tujuan_dir, lama)
        try:
            os.remove(penuh_lama)
        except OSError:
            continue
        _hapus_meta(_rel_backup(penuh_lama))
    rel = _rel_backup(tujuan)
    try:
        _tulis_meta(rel, {
            "berkas": rel,
            "ukuran": os.path.getsize(tujuan),
            "waktu": _waktu_berkas(tujuan),
            "integritas": None,
            "diperiksa": None,
        })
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


def _meta_int(con, kunci: str, default: int) -> int:
    try:
        row = con.execute("SELECT v FROM meta WHERE k=?", (kunci,)).fetchone()
    except sqlite3.Error:
        return default
    if not row or row[0] is None:
        return default
    try:
        nilai = int(str(row[0]).strip())
    except (TypeError, ValueError):
        return default
    return nilai


def interval_backup_terjadwal(con) -> int:
    nilai = _meta_int(con, META_INTERVAL_TERJADWAL, INTERVAL_BACKUP_TERJADWAL_DEFAULT)
    if not (INTERVAL_BACKUP_TERJADWAL_MIN <= nilai <= INTERVAL_BACKUP_TERJADWAL_MAX):
        return INTERVAL_BACKUP_TERJADWAL_DEFAULT
    return nilai


def simpan_interval_backup_terjadwal(con, hari) -> int:
    if isinstance(hari, bool):
        raise ValueError(
            f"Interval backup terjadwal harus {INTERVAL_BACKUP_TERJADWAL_MIN}–"
            f"{INTERVAL_BACKUP_TERJADWAL_MAX} hari."
        )
    if isinstance(hari, float) and not hari.is_integer():
        raise ValueError(
            f"Interval backup terjadwal harus {INTERVAL_BACKUP_TERJADWAL_MIN}–"
            f"{INTERVAL_BACKUP_TERJADWAL_MAX} hari."
        )
    try:
        nilai = int(str(hari).strip()) if isinstance(hari, str) else int(hari)
    except (TypeError, ValueError):
        raise ValueError(
            f"Interval backup terjadwal harus {INTERVAL_BACKUP_TERJADWAL_MIN}–"
            f"{INTERVAL_BACKUP_TERJADWAL_MAX} hari."
        )
    if not (INTERVAL_BACKUP_TERJADWAL_MIN <= nilai <= INTERVAL_BACKUP_TERJADWAL_MAX):
        raise ValueError(
            f"Interval backup terjadwal harus {INTERVAL_BACKUP_TERJADWAL_MIN}–"
            f"{INTERVAL_BACKUP_TERJADWAL_MAX} hari."
        )
    con.execute(
        "INSERT INTO meta (k, v) VALUES (?, ?) "
        "ON CONFLICT (k) DO UPDATE SET v=excluded.v",
        (META_INTERVAL_TERJADWAL, str(nilai)),
    )
    catat(con, "backup-interval", f"Interval backup terjadwal menjadi {nilai} hari")
    con.commit()
    return nilai


def _berkas_terjadwal() -> list[str]:
    try:
        return sorted(
            (f for f in os.listdir(folder_terjadwal()) if POLA_TERJADWAL.match(f)),
            reverse=True,
        )
    except OSError:
        return []


def _mtime_terjadwal() -> float | None:
    folder = folder_terjadwal()
    terbaru = None
    for nama in _berkas_terjadwal():
        try:
            mt = os.path.getmtime(os.path.join(folder, nama))
        except OSError:
            continue
        if terbaru is None or mt > terbaru:
            terbaru = mt
    return terbaru


def status_backup_terjadwal(con) -> dict:
    interval = interval_backup_terjadwal(con)
    nama = _berkas_terjadwal()
    terakhir = None
    berikutnya = None
    mt = _mtime_terjadwal()
    if mt is not None:
        terakhir = datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M:%S")
        berikutnya = datetime.fromtimestamp(mt + interval * 86400).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    return {
        "interval_hari": interval,
        "folder": folder_terjadwal(),
        "batas": BATAS_BACKUP.get("terjadwal", 10),
        "jumlah": len(nama),
        "terakhir": terakhir,
        "berikutnya": berikutnya,
    }


def backup_terjadwal(con=None, paksa: bool = False) -> dict:
    """Buat snapshot terjadwal bila sudah jatuh tempo (atau dipaksa).

    Pemeriksaan jadwal dijalankan saat aplikasi mulai atau saat halaman
    Data & Cadangan dibuka; tidak ada proses latar belakang yang berjalan
    terus-menerus.
    """
    sendiri = con is None
    if sendiri:
        con = koneksi()
    try:
        interval = interval_backup_terjadwal(con)
        mt = _mtime_terjadwal()
        terakhir = (
            datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M:%S")
            if mt is not None else None
        )
        if not os.path.exists(DB_PATH):
            return {
                "dibuat": False, "alasan": "database belum ada", "berkas": None,
                "path": None, "integritas": None, "interval_hari": interval,
                "terakhir": terakhir, "berikutnya": None,
            }
        if mt is not None and not paksa:
            if datetime.now().timestamp() - mt < interval * 86400:
                berikutnya = datetime.fromtimestamp(mt + interval * 86400).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                return {
                    "dibuat": False, "alasan": "belum jatuh tempo", "berkas": None,
                    "path": None, "integritas": None, "interval_hari": interval,
                    "terakhir": terakhir, "berikutnya": berikutnya,
                }
        path = backup_db("terjadwal", folder=folder_terjadwal())
        if not path:
            return {
                "dibuat": False, "alasan": "database belum ada", "berkas": None,
                "path": None, "integritas": None, "interval_hari": interval,
                "terakhir": terakhir, "berikutnya": None,
            }
        rel = _rel_backup(path)
        status = integritas_database(path)
        try:
            st = os.stat(path)
            _tulis_meta(rel, {
                "berkas": rel,
                "ukuran": st.st_size,
                "waktu": _waktu_berkas(path),
                "integritas": status,
                "diperiksa": sekarang(),
                "skema": SKEMA_SAAT_INI,
            })
        except OSError:
            st = None
        catat(con, "backup-terjadwal",
              f"Cadangan terjadwal dibuat: {rel} (integritas: {status})")
        con.commit()
        mt_baru = None
        try:
            mt_baru = os.path.getmtime(path)
        except OSError:
            pass
        if mt_baru is not None:
            terakhir = datetime.fromtimestamp(mt_baru).strftime("%Y-%m-%d %H:%M:%S")
            berikutnya = datetime.fromtimestamp(mt_baru + interval * 86400).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        else:
            berikutnya = None
        return {
            "dibuat": True,
            "alasan": "dipaksa" if paksa else "jatuh tempo",
            "berkas": rel,
            "path": path,
            "integritas": status,
            "interval_hari": interval,
            "terakhir": terakhir,
            "berikutnya": berikutnya,
        }
    finally:
        if sendiri:
            con.close()


def daftar_backup() -> list[dict]:
    """Daftar berkas cadangan (termasuk snapshot terjadwal), terbaru dulu."""
    if not os.path.isdir(BACKUP_DIR):
        return []
    hasil = []

    def tambah(penuh: str, rel: str, terjadwal: bool) -> None:
        if not os.path.isfile(penuh):
            return
        try:
            st = os.stat(penuh)
        except OSError:
            return
        meta = _baca_meta(rel)
        nama_file = rel.rsplit("/", 1)[-1]
        hasil.append({
            "berkas": rel,
            "ukuran": st.st_size,
            "waktu": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "otomatis": (not terjadwal) and nama_file.startswith("auto-"),
            "keamanan": (not terjadwal) and nama_file.startswith("sebelum-pulih-"),
            "terjadwal": terjadwal,
            "integritas": meta.get("integritas"),
            "diperiksa": meta.get("diperiksa"),
        })

    for nama in os.listdir(BACKUP_DIR):
        if POLA_BACKUP.match(nama):
            tambah(os.path.join(BACKUP_DIR, nama), nama, False)
    for nama in _berkas_terjadwal():
        rel = f"{TERJADWAL_DIR}/{nama}"
        tambah(os.path.join(folder_terjadwal(), nama), rel, True)
    hasil.sort(key=lambda x: x["waktu"], reverse=True)
    return hasil


def berkas_backup(nama: str) -> str:
    """Validasi nama berkas cadangan dan kembalikan path lengkapnya.

    Bentuk yang diterima hanya nama berkas polos di ``BACKUP_DIR`` atau
    ``terjadwal/<nama>.db`` yang cocok dengan pola snapshot terjadwal.
    Path seperti ``../bos.db``, ``terjadwal/../bos.db``, atau ``C:\\...``
    ditolak agar tidak bisa mengunduh/memulihkan berkas di luar folder
    cadangan.
    """
    asli = str(nama or "").strip()
    if not asli or "\\" in asli or asli.startswith("/") or asli.startswith(".."):
        raise ValueError("Nama berkas cadangan tidak sah.")
    if "/" in asli:
        bagian = asli.split("/")
        if (len(bagian) != 2 or bagian[0] != TERJADWAL_DIR
                or not POLA_TERJADWAL.match(bagian[1])):
            raise ValueError("Nama berkas cadangan tidak sah.")
        penuh = os.path.join(folder_terjadwal(), bagian[1])
    else:
        polos = os.path.basename(asli)
        if polos != asli or not POLA_BACKUP.match(polos):
            raise ValueError("Nama berkas cadangan tidak sah.")
        penuh = os.path.join(BACKUP_DIR, polos)
    if not os.path.isfile(penuh):
        raise FileNotFoundError("Berkas cadangan tidak ditemukan.")
    return penuh


def terakhir_unduh_backup(con) -> str | None:
    """Waktu terakhir cadangan diunduh keluar aplikasi (dari log)."""
    row = con.execute(
        "SELECT MAX(waktu) FROM log WHERE aksi='backup-unduh'"
    ).fetchone()
    return row[0] if row and row[0] else None


def periksa_backup(nama: str) -> dict:
    """Periksa integritas snapshot terpilih dan simpan hasilnya di metadata."""
    sumber = berkas_backup(nama)
    rel = _rel_backup(sumber)
    status = integritas_database(sumber)
    try:
        st = os.stat(sumber)
    except OSError as e:
        raise FileNotFoundError("Berkas cadangan tidak ditemukan.") from e
    diperiksa = sekarang()
    _tulis_meta(rel, {
        "berkas": rel,
        "ukuran": st.st_size,
        "waktu": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "integritas": status,
        "diperiksa": diperiksa,
    })
    return {
        "ok": status == "ok",
        "berkas": rel,
        "integritas": status,
        "ukuran": st.st_size,
        "waktu": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "diperiksa": diperiksa,
    }


def pulihkan_db(nama: str) -> dict:
    """Pulihkan database dari berkas cadangan.

    Snapshot diperiksa dengan ``PRAGMA integrity_check`` sebelum database
    aktif disentuh. Salinan sementara diverifikasi lebih dulu, lalu database
    saat ini disalin ke ``sebelum-pulih-…``. Bila penulisan gagal, database
    aktif dikembalikan dari cadangan pengaman tersebut.
    """
    sumber = berkas_backup(nama)
    rel = _rel_backup(sumber)
    nilai = integritas_database(sumber)
    if nilai != "ok":
        _simpan_hasil_periksa(rel, sumber, nilai)
        raise ValueError(
            f"Cadangan {rel} rusak atau tidak dapat dibaca ({nilai}). "
            "Database aktif tidak diubah."
        )
    folder_data = os.path.dirname(DB_PATH) or DATA_DIR
    os.makedirs(folder_data, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pulihkan-", suffix=".db", dir=folder_data)
    os.close(fd)
    aman = None
    try:
        try:
            _salin_sqlite(sumber, tmp)
            nilai_tmp = integritas_database(tmp)
            if nilai_tmp != "ok":
                raise ValueError(
                    f"Cadangan {rel} gagal diverifikasi saat disalin ({nilai_tmp}). "
                    "Database aktif tidak diubah."
                )
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            raise
        aman = backup_db("sebelum-pulih")
        try:
            _salin_sqlite(tmp, DB_PATH)
            init_db()  # pastikan skema & migrasi terbaru
            con = koneksi()
            try:
                catat(con, "pulihkan", f"Pulihkan data dari {rel}")
                con.commit()
            finally:
                con.close()
        except Exception:
            if aman and os.path.isfile(aman):
                try:
                    _salin_sqlite(aman, DB_PATH)
                except Exception:
                    pass
            raise
        _simpan_hasil_periksa(rel, sumber, "ok")
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
    return {
        "ok": True,
        "berkas": rel,
        "cadangan_keamanan": aman,
        "integritas": "ok",
    }


def catat(con, aksi: str, detail: str = "") -> None:
    catat_detail(con, aksi, detail, objek="", sebelum=None, sesudah=None)


def catat_detail(
    con,
    aksi: str,
    detail: str = "",
    *,
    objek: str = "",
    sebelum=None,
    sesudah=None,
) -> None:
    """Catat aktivitas ke log, opsional dengan tangkapan sebelum/sesudah.

    ``sebelum`` dan ``sesudah`` disimpan sebagai JSON agar bisa ditampilkan
    lewat endpoint detail tanpa menampilkan nilai mentah di daftar log.
    """
    import json as _json

    con.execute(
        """INSERT INTO log (waktu, aksi, detail, objek, sebelum, sesudah)
           VALUES (?,?,?,?,?,?)""",
        (
            sekarang(),
            aksi,
            detail,
            objek,
            _json.dumps(sebelum, default=str, ensure_ascii=False)
            if sebelum is not None
            else None,
            _json.dumps(sesudah, default=str, ensure_ascii=False)
            if sesudah is not None
            else None,
        ),
    )


# ---------------------------------------------------------- riwayat update ---
def mulai_riwayat_update(
    con,
    versi_asal: str,
    versi_tujuan: str,
    changelog: str = "",
    backup_db: str = "",
) -> int:
    """Catat awal proses pembaruan; mengembalikan id riwayat."""
    kursor = con.execute(
        """INSERT INTO riwayat_update
           (waktu, versi_asal, versi_tujuan, status, backup_db, changelog, pesan)
           VALUES (?,?,?,?,?,?,?)""",
        (sekarang(), versi_asal or "", versi_tujuan or "", "proses",
         backup_db or "", changelog or "", ""),
    )
    con.commit()
    return int(kursor.lastrowid)


def selesai_riwayat_update(
    con,
    riwayat_id: int,
    status: str,
    pesan: str = "",
    backup_program: str | None = None,
) -> int:
    """Perbarui baris riwayat; mengembalikan jumlah baris yang terpengaruh.

    Bila database dipulihkan dari cadangan (rollback), baris riwayat bisa
    hilang; pemanggil dapat memakai nilai 0 untuk membuat baris baru.
    """
    kursor = con.execute(
        """UPDATE riwayat_update
           SET selesai=?, status=?, pesan=?,
               backup_program=COALESCE(?, backup_program)
           WHERE id=?""",
        (sekarang(), status or "tidak diketahui", pesan or "",
         backup_program, int(riwayat_id)),
    )
    con.commit()
    return int(kursor.rowcount or 0)


def daftar_riwayat_update(con, batas: int = 20) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM riwayat_update ORDER BY id DESC LIMIT ?",
        (int(batas),),
    ).fetchall()
    return [dict(r) for r in rows]


def riwayat_update_terakhir(con) -> dict | None:
    row = con.execute(
        "SELECT * FROM riwayat_update ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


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


# ------------------------------------------------------------ saldo tahun ---
def _tahun_dari(tanggal) -> int | None:
    teks = str(tanggal or "")[:4]
    return int(teks) if teks.isdigit() else None


def ambil_saldo_awal(con, tahun: int) -> dict:
    tahun = int(tahun)
    row = con.execute("SELECT * FROM saldo_awal WHERE tahun=?", (tahun,)).fetchone()
    if row:
        d = dict(row)
    else:
        d = {"tahun": tahun, "kas": 0, "bank": 0, "catatan": "",
             "terkunci": 0, "dikunci": None, "dibuat": None, "diubah": None}
    d["kas"] = _nilai_data(d.get("kas"))
    d["bank"] = _nilai_data(d.get("bank"))
    d["total"] = d["kas"] + d["bank"]
    d["terkunci"] = 1 if d.get("terkunci") else 0
    d["ada"] = bool(row)
    return d


def daftar_saldo_awal(con) -> list[dict]:
    return [ambil_saldo_awal(con, r["tahun"])
            for r in con.execute("SELECT tahun FROM saldo_awal ORDER BY tahun")]


def tahun_terkunci(con, tahun) -> bool:
    if not tahun:
        return False
    row = con.execute("SELECT terkunci FROM saldo_awal WHERE tahun=?",
                      (int(tahun),)).fetchone()
    return bool(row and row["terkunci"])


def pastikan_tahun_terbuka(con, tahun) -> None:
    if tahun and tahun_terkunci(con, tahun):
        raise ValueError(
            f"Tahun {int(tahun)} sudah ditutup dan dikunci. "
            "Buka kunci di menu Data & Cadangan bila data memang perlu diubah."
        )


def simpan_saldo_awal(con, tahun: int, d: dict) -> dict:
    tahun = int(tahun)
    if tahun_terkunci(con, tahun):
        raise ValueError(f"Tahun {tahun} dikunci; saldo awal tidak boleh diubah.")
    kas = rupiah(d.get("kas"))
    bank = rupiah(d.get("bank"))
    catatan = str(d.get("catatan") or "").strip()
    now = sekarang()
    row = con.execute("SELECT 1 FROM saldo_awal WHERE tahun=?", (tahun,)).fetchone()
    if row:
        con.execute(
            "UPDATE saldo_awal SET kas=?, bank=?, catatan=?, diubah=? WHERE tahun=?",
            (kas, bank, catatan, now, tahun),
        )
    else:
        con.execute(
            """INSERT INTO saldo_awal (tahun, kas, bank, catatan, terkunci, dibuat, diubah)
               VALUES (?,?,?,?,0,?,?)""",
            (tahun, kas, bank, catatan, now, now),
        )
    sebelum = ambil_saldo_awal(con, tahun) if row else None
    catat_detail(
        con,
        "saldo-awal",
        f"Simpan saldo awal {tahun}: kas {kas}, bank {bank}",
        objek=f"saldo-awal:{tahun}",
        sebelum=sebelum,
        sesudah={"tahun": tahun, "kas": kas, "bank": bank, "catatan": catatan},
    )
    con.commit()
    return ambil_saldo_awal(con, tahun)


def simpan_lampiran(con, transaksi_id: int, nama: str, tipe: str, ukuran: int, data: str) -> int:
    """Simpan lampiran bukti (foto/PDF/skan) ke tabel transaksi_lampiran.
    `data` berisi base64 string (dari FileReader). Ukuran diukur dari panjang data asli.
    Kembalikan id baris lampiran yang disimpan.
    """
    now = sekarang()
    cur = con.execute(
        """INSERT INTO transaksi_lampiran (transaksi_id, nama, tipe, ukuran, data, dibuat)
           VALUES (?,?,?,?,?,?)""",
        (transaksi_id, nama, tipe, ukuran, data, now),
    )
    con.commit()
    return int(cur.lastrowid)


def hapus_lampiran(con, lampiran_id: int) -> None:
    con.execute("DELETE FROM transaksi_lampiran WHERE id=?", (lampiran_id,))
    con.commit()


def daftar_lampiran(con, transaksi_id: int) -> list[dict]:
    rows = con.execute(
        "SELECT id, nama, tipe, ukuran, data, dibuat FROM transaksi_lampiran "
        "WHERE transaksi_id=? ORDER BY id", (transaksi_id,)).fetchall()
    return [dict(r) for r in rows]


def cek_kesehatan_data(con) -> list[dict]:
    """Menjalankan diagnostik untuk mendeteksi anomali data:
    - Transaksi belanja dengan realisasi <= 0
    - Lampiran yatim (transaksi_id tidak ada di tabel transaksi)
    - Transaksi belanja tanpa kode rekening
    """
    masalah = []
    try:
        trx = daftar_transaksi(con, None)
    except Exception:  # noqa: BLE001
        trx = []
    for t in trx:
        if t.get("ke") != "Belanja":
            continue
        if float(t.get("realisasi") or 0) <= 0:
            masalah.append({"jenis": "Peringatan",
                            "pesan": f"Transaksi #{t['id']} ({t.get('tanggal')}) "
                                     f"'{t.get('uraian')}' bernilai belanja <= 0."})
        if not (t.get("kode") or "").strip():
            masalah.append({"jenis": "Peringatan",
                            "pesan": f"Transaksi belanja #{t['id']} ({t.get('tanggal')}) "
                                     "tidak memiliki kode rekening."})

    rows = con.execute("""
        SELECT l.id, l.nama, l.transaksi_id FROM transaksi_lampiran l
        LEFT JOIN transaksi t ON l.transaksi_id = t.id
        WHERE t.id IS NULL
    """).fetchall()
    for r in rows:
        masalah.append({"jenis": "Bahaya",
                        "pesan": f"Lampiran #{r['id']} '{r['nama']}' merujuk transaksi "
                                 f"#{r['transaksi_id']} yang sudah terhapus."})

    if not masalah:
        masalah.append({"jenis": "Info",
                        "pesan": "Semua data bersih dan sehat! Tidak ditemukan anomali."})
    return masalah


def tutup_tahun(con, tahun: int) -> dict:
    tahun = int(tahun)
    if tahun_terkunci(con, tahun):
        raise ValueError(f"Tahun {tahun} sudah ditutup.")
    berikut = tahun + 1
    if tahun_terkunci(con, berikut):
        raise ValueError(f"Tahun {berikut} sudah dikunci; saldo awalnya tidak bisa ditimpa.")
    r = ringkasan(con, tahun)
    kas = _nilai_data(r["saldo_kas"])
    bank = _nilai_data(r["saldo_bank"])
    pajak = _nilai_data(r["pajak_terutang"])
    now = sekarang()
    row = con.execute("SELECT 1 FROM saldo_awal WHERE tahun=?", (tahun,)).fetchone()
    if row:
        con.execute(
            "UPDATE saldo_awal SET terkunci=1, dikunci=?, diubah=? WHERE tahun=?",
            (now, now, tahun),
        )
    else:
        con.execute(
            """INSERT INTO saldo_awal (tahun, kas, bank, catatan, terkunci, dikunci, dibuat, diubah)
               VALUES (?,0,0,'',1,?,?,?)""",
            (tahun, now, now, now),
        )
    row = con.execute("SELECT 1 FROM saldo_awal WHERE tahun=?", (berikut,)).fetchone()
    if row:
        con.execute(
            "UPDATE saldo_awal SET kas=?, bank=?, diubah=? WHERE tahun=?",
            (kas, bank, now, berikut),
        )
    else:
        con.execute(
            """INSERT INTO saldo_awal (tahun, kas, bank, catatan, terkunci, dibuat, diubah)
               VALUES (?,?,?,'',0,?,?)""",
            (berikut, kas, bank, now, now),
        )
    con.execute("UPDATE lembaga SET tahun=? WHERE id=1", (berikut,))
    catat_detail(
        con,
        "tutup-tahun",
        f"Tutup {tahun}: kas {kas}, bank {bank} → saldo awal {berikut}; pajak terutang {pajak}",
        objek=f"tahun:{tahun}",
        sebelum={"tahun": tahun, "kas": kas, "bank": bank, "terkunci": 0,
                 "pajak_terutang": pajak},
        sesudah={"tahun": berikut, "kas": kas, "bank": bank, "terkunci": 1,
                 "pajak_terutang": pajak},
    )
    con.commit()
    return {"ok": True, "tahun": tahun, "tahun_berikut": berikut,
            "kas": kas, "bank": bank, "total": kas + bank,
            "pajak_terutang": pajak}


def buka_tahun(con, tahun: int) -> dict:
    tahun = int(tahun)
    if not tahun_terkunci(con, tahun):
        raise ValueError(f"Tahun {tahun} belum dikunci.")
    aman = backup_db("sebelum-buka-kunci")
    con.execute(
        "UPDATE saldo_awal SET terkunci=0, dikunci=NULL, diubah=? WHERE tahun=?",
        (sekarang(), tahun),
    )
    sebelum = dict(
        con.execute("SELECT tahun, kas, bank, terkunci FROM saldo_awal WHERE tahun=?",
                    (tahun,)).fetchone()
    )
    catat_detail(
        con,
        "buka-kunci",
        f"Buka kunci tahun {tahun}",
        objek=f"tahun:{tahun}",
        sebelum=sebelum,
        sesudah={**sebelum, "terkunci": 0},
    )
    con.commit()
    return {"ok": True, "tahun": tahun, "cadangan": aman}


def daftar_tahun(con) -> list[int]:
    hasil: set[int] = set()
    for row in con.execute(
        "SELECT DISTINCT substr(tanggal,1,4) AS th FROM transaksi "
        "WHERE length(tanggal) >= 4"
    ):
        if str(row["th"] or "").isdigit():
            hasil.add(int(row["th"]))
    for row in con.execute("SELECT DISTINCT tahun FROM pagu WHERE tahun IS NOT NULL"):
        if row["tahun"]:
            hasil.add(int(row["tahun"]))
    for row in con.execute("SELECT tahun FROM saldo_awal"):
        hasil.add(int(row["tahun"]))
    lembaga = ambil_lembaga(con)
    th_lembaga = int(lembaga.get("tahun") or date.today().year)
    hasil.add(th_lembaga)
    hasil.add(th_lembaga + 1)
    return sorted(hasil)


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


def validasi_impor_rekening(con, daftar: list[dict]) -> dict:
    """Periksa daftar impor sebelum seluruh rekening diganti.

    Impor massal bersifat mengganti semua kode. Kode yang masih dipakai
    transaksi atau pagu tidak boleh hilang, karena akan menjadi data yatim.
    """
    kode_baru = [str(r.get("kode", "")).strip() for r in daftar if isinstance(r, dict)]
    hitung: dict[str, int] = {}
    for kode in kode_baru:
        if kode:
            hitung[kode] = hitung.get(kode, 0) + 1
    duplikat = sorted(k for k, n in hitung.items() if n > 1)
    kosong = sum(1 for kode in kode_baru if not kode)

    terpakai: dict[str, dict] = {}
    for r in con.execute(
        "SELECT kode, COUNT(*) AS n FROM transaksi "
        "WHERE COALESCE(kode,'')<>'' GROUP BY kode"
    ):
        kode = str(r["kode"]).strip()
        if kode and kode not in hitung:
            terpakai.setdefault(kode, {"kode": kode, "transaksi": 0, "pagu": 0})
            terpakai[kode]["transaksi"] = int(r["n"])
    for r in con.execute(
        "SELECT kode, COUNT(*) AS n FROM pagu "
        "WHERE COALESCE(kode,'')<>'' GROUP BY kode"
    ):
        kode = str(r["kode"]).strip()
        if kode and kode not in hitung:
            terpakai.setdefault(kode, {"kode": kode, "transaksi": 0, "pagu": 0})
            terpakai[kode]["pagu"] = int(r["n"])

    return {
        "duplikat": duplikat,
        "kosong": kosong,
        "terpakai": sorted(terpakai.values(), key=lambda x: x["kode"]),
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
    pastikan_tahun_terbuka(con, thn)
    for b in baris:
        kode = str(b.get("kode", "")).strip()
        if not kode:
            continue
        t_id = int(b["tahap_id"])
        s_id = int(b["sumber_id"])
        jumlah = rupiah(b.get("jumlah"))
        kunci = f"pagu:{kode}:{t_id}:{s_id}:{thn}"
        lama = con.execute(
            "SELECT jumlah FROM pagu WHERE kode=? AND tahap_id=? AND sumber_id=? AND tahun=?",
            (kode, t_id, s_id, thn),
        ).fetchone()
        sebelum = int(lama["jumlah"]) if lama else None
        con.execute(
            """INSERT INTO pagu (kode, tahap_id, sumber_id, jumlah, tahun) VALUES (?,?,?,?,?)
               ON CONFLICT (kode, tahap_id, sumber_id, tahun) DO UPDATE SET jumlah=excluded.jumlah""",
            (kode, t_id, s_id, jumlah, thn),
        )
        catat_detail(
            con,
            "pagu",
            f"Simpan pagu {kode} {thn}: {jumlah}",
            objek=kunci,
            sebelum={"jumlah": sebelum} if sebelum is not None else None,
            sesudah={"jumlah": jumlah},
        )
        n += 1
    catat_detail(
        con,
        "pagu",
        f"Simpan {n} baris pagu {thn}",
        objek=f"pagu:{thn}",
        sebelum=None,
        sesudah={"jumlah_baris": n},
    )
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
    hasil = []
    for r in con.execute(sql, args):
        d = dict(r)
        d["jumlah"] = _nilai_data(d.get("jumlah"))
        hasil.append(d)
    return hasil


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


def daftar_transaksi(con, tahun: int | None = None, sumber_id: int | None = None) -> list[dict]:
    sql = """SELECT t.*, r.nama AS nama_rekening, tp.nama AS nama_tahap, s.nama AS nama_sumber
             FROM transaksi t
             LEFT JOIN rekening r ON r.kode = t.kode
             LEFT JOIN tahap tp ON tp.id = t.tahap_id
             LEFT JOIN sumber s ON s.id = t.sumber_id"""
    args: list = []
    conditions = []
    if tahun:
        conditions.append("substr(t.tanggal,1,4) = ?")
        args.append(str(tahun))
    if sumber_id is not None:
        conditions.append("t.sumber_id = ?")
        args.append(sumber_id)
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY t.tanggal, t.id"
    hasil = []
    for r in con.execute(sql, args):
        d = dict(r)
        for k in ("nilai", "ppn", "potongan"):
            d[k] = _nilai_data(d.get(k))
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
    for k in ("nilai", "ppn", "potongan"):
        d[k] = _nilai_data(d.get(k))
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
    for x in d["faktur_item"]:
        x["harga"] = _nilai_data(x.get("harga"))
    for x in d["honor_penerima"]:
        x["harga_satuan"] = _nilai_data(x.get("harga_satuan"))
        x["bruto"] = _nilai_data(x.get("bruto"))
        x["potongan"] = _nilai_data(x.get("potongan"))
    return d


def aliran(t: dict) -> dict:
    """Hitung aliran kas/bank, realisasi, dan pajak dari satu transaksi.

    ``nilai`` adalah harga sebelum PPN (DPP). ``ppn`` ditambahkan ke nilai
    sehingga uang yang dibayar ke rekanan = DPP + PPN - PPh. Realisasi
    belanja memakai nilai bruto (DPP + PPN) karena itulah belanja yang
    dipertanggungjawabkan.
    """
    nilai = _nilai_data(t.get("nilai"))
    ppn = max(0, _nilai_data(t.get("ppn")))
    pot = max(0, _nilai_data(t.get("potongan")))
    dari = (t.get("dari") or "").strip()
    ke = (t.get("ke") or "").strip()

    masuk_kas = masuk_bank = keluar_kas = keluar_bank = 0
    realisasi = 0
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
        pot = 0
        if dari == "Bank":
            keluar_bank += nilai
        else:
            keluar_kas += nilai
    elif ke == "Kas":
        pot = 0
        masuk_kas += nilai
        if dari == "Bank":
            keluar_bank += nilai
    elif ke == "Bank":
        pot = 0
        masuk_bank += nilai
        if dari == "Kas":
            keluar_kas += nilai
    elif dari == "Pemerintah":
        # jaga-jaga bila ke tidak dikenal
        pot = 0
        masuk_bank += nilai

    return {
        "bruto": bruto,
        "ppn_hitung": ppn if ke == "Belanja" else 0,
        "potongan_hitung": pot if ke == "Belanja" else 0,
        "masuk_kas": masuk_kas,
        "masuk_bank": masuk_bank,
        "keluar_kas": keluar_kas,
        "keluar_bank": keluar_bank,
        "realisasi": realisasi,
    }


def mutasi_internal(t: dict) -> bool:
    """True bila transaksi hanya memindahkan dana antara Kas dan Bank.

    Mutasi seperti ini tidak boleh dihitung sebagai penerimaan atau
    pengeluaran operasional pada laporan gabungan. Buku pembantu kas dan
    bank tetap memakai aliran per akun dari :func:`aliran`.
    """
    dari = str(t.get("dari") or "").strip()
    ke = str(t.get("ke") or "").strip()
    return dari in ("Kas", "Bank") and ke in ("Kas", "Bank") and dari != ke


KOLOM_TRX = [
    "tanggal", "no_bukti", "uraian", "rincian", "kode", "tahap_id", "sumber_id",
    "dari", "ke", "nilai", "ppn", "potongan", "jenis_pajak", "arah_pajak",
    "no_sspd", "masa_pajak", "penerima", "penyedia", "rekanan_id", "toko_alamat", "toko_telp",
    "no_faktur", "no_surat_tugas", "tgl_surat_tugas", "st_keperluan", "st_hari", "st_tempat", "catatan", "kuitansi", "faktur", "surat_tugas", "sk", "honor", "foto",
]


def simpan_transaksi(con, d: dict, tid: int | None = None) -> int:
    data = {k: d.get(k) for k in KOLOM_TRX}
    data["tanggal"] = (data["tanggal"] or date.today().isoformat())[:10]
    data["nilai"] = rupiah(data.get("nilai"))
    data["ppn"] = rupiah(data.get("ppn"))
    data["potongan"] = rupiah(data.get("potongan"))
    if (data.get("ke") or "") != "Belanja":
        data["ppn"] = 0
        data["potongan"] = 0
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
        if (data.get("ke") or "") == "Pajak":
            # BKU resmi tidak memakai nomor bukti untuk baris setor pajak.
            data["no_bukti"] = ""
        else:
            data["no_bukti"] = nomor_bukti_berikut(con, data.get("ke") or "Belanja")

    # Tahun yang sudah ditutup tidak boleh diubah lagi. Periksa tahun baru
    # dan tahun lama (bila transaksi dipindah tanggalnya).
    pastikan_tahun_terbuka(con, _tahun_dari(data["tanggal"]))
    if tid:
        lama = con.execute("SELECT tanggal FROM transaksi WHERE id=?", (tid,)).fetchone()
        if lama:
            pastikan_tahun_terbuka(con, _tahun_dari(lama["tanggal"]))

    objek = f"transaksi:{tid}" if tid else None
    if tid:
        sebelum = ambil_transaksi(con, tid)
        data["diubah"] = sekarang()
        con.execute(
            "UPDATE transaksi SET " + ", ".join(f"{k}=?" for k in data) + " WHERE id=?",
            list(data.values()) + [tid],
        )
        catat_detail(
            con,
            "transaksi",
            f"Ubah #{tid} {data['uraian']}",
            objek=objek,
            sebelum=sebelum,
            sesudah=data,
        )
    else:
        data["dibuat"] = sekarang()
        data["diubah"] = sekarang()
        kol = list(data.keys())
        cur = con.execute(
            f"INSERT INTO transaksi ({', '.join(kol)}) VALUES ({', '.join('?' for _ in kol)})",
            list(data.values()),
        )
        tid = int(cur.lastrowid)
        objek = f"transaksi:{tid}"
        catat_detail(
            con,
            "transaksi",
            f"Tambah #{tid} {data['uraian']}",
            objek=objek,
            sebelum=None,
            sesudah=data,
        )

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
    # Aset menyimpan metadata (lokasi, kondisi, keterangan) yang tidak ada
    # di baris faktur. Simpan dulu agar metadata tidak hilang saat transaksi
    # diedit; cocokkan berdasarkan nama, lalu urutan sebagai cadangan.
    lama_aset = []
    if tabel == "faktur_item":
        lama_aset = [dict(a) for a in con.execute(
            "SELECT * FROM aset WHERE transaksi_id=? ORDER BY id", (tid,))]
    terpakai: set[int] = set()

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
                 b.get("satuan", ""), rupiah(b.get("harga")), i, is_aset),
            )
            if is_aset:
                # Ambil tanggal transaksi untuk aset
                tgl = con.execute("SELECT tanggal FROM transaksi WHERE id=?", (tid,)).fetchone()[0]
                lama = None
                kunci = _normal_uraian(b.get("nama"))
                for idx, a in enumerate(lama_aset):
                    if idx not in terpakai and _normal_uraian(a["nama"]) == kunci:
                        lama = a
                        terpakai.add(idx)
                        break
                if lama is None:
                    for idx, a in enumerate(lama_aset):
                        if idx not in terpakai:
                            lama = a
                            terpakai.add(idx)
                            break
                lama = lama or {}
                con.execute(
                    """INSERT INTO aset
                       (transaksi_id, tanggal, kode, nama, jumlah, satuan, harga,
                        lokasi, kondisi, ket)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (tid, tgl, lama.get("kode") or "", b.get("nama", ""),
                     float(b.get("qty") or 0), b.get("satuan", ""),
                     rupiah(b.get("harga")), lama.get("lokasi") or "",
                     lama.get("kondisi") or "Baik", lama.get("ket") or ""),
                )
        elif tabel == "surat_tugas_penerima":
            con.execute(
                """INSERT INTO surat_tugas_penerima (transaksi_id, nama, jabatan, nip, urut)
                   VALUES (?,?,?,?,?)""",
                (tid, b.get("nama", ""), b.get("jabatan", ""), b.get("nip", ""), i),
            )
        else:
            # Honor: harga_satuan disimpan agar form bisa menampilkan
            # Vol x Harga Satuan. Bila payload lama tanpa harga_satuan,
            # turunkan dari bruto/volume; bruto payload tetap dipakai apa
            # adanya (sudah dihitung frontend / data impor lama).
            vol = float(b.get("volume") or 1)
            bruto = rupiah(b.get("bruto"))
            harga_satuan = rupiah(b.get("harga_satuan"))
            if harga_satuan <= 0 and bruto > 0:
                harga_satuan = round(bruto / vol) if vol > 0 else bruto
            con.execute(
                """INSERT INTO honor_penerima
                   (transaksi_id, nama, jabatan, volume, satuan, harga_satuan, bruto, potongan, urut)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (tid, b.get("nama", ""), b.get("jabatan", ""),
                 vol, b.get("satuan") or "OB",
                 harga_satuan, bruto, rupiah(b.get("potongan")), i),
            )


def hapus_transaksi(con, tid: int) -> None:
    row = con.execute("SELECT tanggal FROM transaksi WHERE id=?", (tid,)).fetchone()
    if not row:
        return
    pastikan_tahun_terbuka(con, _tahun_dari(row["tanggal"]))
    # aset tidak memakai foreign key, jadi harus dihapus sendiri agar tidak
    # menjadi data yatim.
    sebelum = ambil_transaksi(con, tid)
    con.execute("DELETE FROM aset WHERE transaksi_id=?", (tid,))
    con.execute("DELETE FROM transaksi WHERE id=?", (tid,))
    catat_detail(
        con,
        "transaksi",
        f"Hapus #{tid} {sebelum.get('uraian') if sebelum else ''}",
        objek=f"transaksi:{tid}",
        sebelum=sebelum,
        sesudah=None,
    )
    con.commit()


def _normal_uraian(teks) -> str:
    return " ".join(str(teks or "").lower().split())


def cari_duplikat(con, d: dict, kecuali_id: int | None = None) -> list[dict]:
    """Cari transaksi yang kemungkinan sama dengan data yang akan disimpan.

    Dianggap ganda bila tanggal dan nilai sama, serta nomor bukti sama
    (bila diisi) atau uraian sama. Hasil dipakai untuk meminta konfirmasi
    pengguna; penyimpanan tetap boleh dilanjutkan dengan ``paksa_ganda``.
    """
    tanggal = str(d.get("tanggal") or "")[:10]
    nilai = _nilai_data(d.get("nilai"))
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
def norm_semester(semester=None, wajib: bool = False) -> str:
    """Normalisasi semester menjadi 'I' atau 'II'."""
    if semester is None or str(semester).strip() == "":
        if wajib:
            raise ValueError("Semester wajib dipilih (I atau II).")
        return "II" if date.today().month > 6 else "I"
    teks = str(semester).strip().lower()
    if teks in ("1", "i", "ganjil"):
        return "I"
    if teks in ("2", "ii", "genap"):
        return "II"
    raise ValueError("Semester harus I atau II.")


def periode_semester(semester=None) -> dict:
    sem = norm_semester(semester)
    if sem == "I":
        return {
            "semester": sem, "bulan_awal": 1, "bulan_akhir": 6,
            "label": "Semester I (Januari–Juni)", "pendek": "Jan–Jun",
        }
    return {
        "semester": sem, "bulan_awal": 7, "bulan_akhir": 12,
        "label": "Semester II (Juli–Desember)", "pendek": "Jul–Des",
    }


def _kunci_tenggat_lpj(tahun: int, semester: str) -> str:
    return f"tenggat_lpj_{int(tahun)}_{semester}"


def ambil_tenggat_lpj(con, tahun, semester=None) -> str | None:
    """Baca tenggat LPJ (ISO YYYY-MM-DD) dari meta; None bila belum diatur."""
    try:
        th = int(tahun)
    except (TypeError, ValueError):
        return None
    sem = norm_semester(semester)
    try:
        row = con.execute(
            "SELECT v FROM meta WHERE k=?", (_kunci_tenggat_lpj(th, sem),)
        ).fetchone()
    except sqlite3.Error:
        return None
    if not row or not row[0]:
        return None
    teks = str(row[0]).strip()
    try:
        tgl = datetime.strptime(teks, "%Y-%m-%d").date()
    except ValueError:
        return None
    return tgl.isoformat()


def simpan_tenggat_lpj(con, tahun, semester, tanggal) -> str | None:
    """Simpan/hapus tenggat LPJ per tahun+semester di meta."""
    try:
        th = int(tahun)
    except (TypeError, ValueError):
        raise ValueError("Tahun tenggat LPJ tidak sah.")
    if th < 1900 or th > 2200:
        raise ValueError("Tahun tenggat LPJ tidak sah.")
    sem = norm_semester(semester, wajib=True)
    kunci = _kunci_tenggat_lpj(th, sem)
    teks = "" if tanggal is None else str(tanggal).strip()
    if not teks:
        con.execute("DELETE FROM meta WHERE k=?", (kunci,))
        catat(con, "tenggat-lpj", f"Tenggat LPJ {th} semester {sem} dihapus")
        con.commit()
        return None
    try:
        tgl = datetime.strptime(teks, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Tanggal tenggat LPJ harus format YYYY-MM-DD yang valid.")
    if tgl.isoformat() != teks:
        raise ValueError("Tanggal tenggat LPJ harus format YYYY-MM-DD yang valid.")
    con.execute(
        "INSERT INTO meta (k, v) VALUES (?, ?) "
        "ON CONFLICT (k) DO UPDATE SET v=excluded.v",
        (kunci, tgl.isoformat()),
    )
    catat(con, "tenggat-lpj", f"Tenggat LPJ {th} semester {sem} diatur: {tgl.isoformat()}")
    con.commit()
    return tgl.isoformat()


def _flag_benar(t: dict, kunci: str) -> bool:
    v = t.get(kunci)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "on", "ya", "yes")
    return bool(v)


def _ada_anak_transaksi(t: dict, nama: str) -> bool:
    isi = t.get(nama)
    if isinstance(isi, (list, tuple, set)):
        if len(isi) > 0:
            return True
    elif isi not in (None, "", 0, False):
        return True
    return bool(t.get("_ada_" + nama))


def _anak_per_transaksi(con) -> dict[str, set[int]]:
    hasil: dict[str, set[int]] = {}
    for tabel in ("faktur_item", "honor_penerima", "surat_tugas_penerima", "sk_panitia"):
        try:
            baris = con.execute(
                f"SELECT DISTINCT transaksi_id FROM {tabel}"
            ).fetchall()
        except sqlite3.Error:
            baris = []
        hasil[tabel] = {
            int(r[0]) for r in baris if r and r[0] is not None
        }
    return hasil


def jenis_dokumen_transaksi(t: dict) -> str:
    """Klasifikasi jenis dokumen transaksi untuk aturan kelengkapan."""
    ke = str(t.get("ke") or "").strip()
    if ke == "Pajak":
        return "Pajak"
    if ke != "Belanja":
        return "Lainnya"
    honor = _flag_benar(t, "honor") or _ada_anak_transaksi(t, "honor_penerima")
    perjalanan = (
        _flag_benar(t, "surat_tugas")
        or bool(str(t.get("no_surat_tugas") or "").strip())
        or _ada_anak_transaksi(t, "surat_tugas_penerima")
    )
    sk = _flag_benar(t, "sk") or _ada_anak_transaksi(t, "sk_panitia")
    barang = (
        not (honor or perjalanan or sk)
        or _flag_benar(t, "faktur")
        or _ada_anak_transaksi(t, "faktur_item")
    )
    jenis = []
    if barang:
        jenis.append("barang")
    if honor:
        jenis.append("honor")
    if perjalanan:
        jenis.append("perjalanan")
    if sk:
        jenis.append("SK")
    return ", ".join(jenis) if jenis else "barang"


def _butir_dokumen(kode: str, label: str, ada: bool, keterangan: str | None = None) -> dict:
    return {
        "kode": kode,
        "label": label,
        "wajib": True,
        "ada": bool(ada),
        "keterangan": keterangan if keterangan is not None else ("Ada" if ada else "Belum ada"),
    }


def dokumen_wajib_transaksi(t: dict) -> list[dict]:
    """Aturan tunggal dokumen wajib per jenis transaksi (satu sumber kebenaran).

    - Belanja barang: kuitansi, faktur/nota, rincian barang faktur.
    - Belanja honor: kuitansi, penanda honorarium, daftar penerima honor.
      Faktur toko tidak diwajibkan.
    - Perjalanan/surat tugas: kuitansi, surat tugas (penanda + nomor),
      daftar penerima surat tugas, foto dokumentasi. Faktur tidak diwajibkan.
    - SK panitia: kuitansi, SK (penanda + susunan panitia), foto dokumentasi.
      Faktur tidak diwajibkan.
    - Pajak: jenis pajak + nomor SSPD/NTPN.
    - Penerimaan/mutasi: tidak ada dokumen LPJ wajib.
    """
    ke = str(t.get("ke") or "").strip()
    if ke == "Pajak":
        jenis = str(t.get("jenis_pajak") or "").strip()
        sspd = str(t.get("no_sspd") or "").strip()
        return [
            _butir_dokumen("jenis_pajak", "Jenis pajak", bool(jenis),
                           "Jenis pajak sudah dipilih" if jenis else "Jenis pajak belum dipilih"),
            _butir_dokumen("no_sspd", "Bukti setor pajak (SSPD/NTPN)", bool(sspd),
                           "Nomor SSPD/NTPN tersedia" if sspd else "Nomor SSPD/NTPN belum diisi"),
        ]
    if ke != "Belanja":
        return []

    honor = _flag_benar(t, "honor") or _ada_anak_transaksi(t, "honor_penerima")
    perjalanan = (
        _flag_benar(t, "surat_tugas")
        or bool(str(t.get("no_surat_tugas") or "").strip())
        or _ada_anak_transaksi(t, "surat_tugas_penerima")
    )
    sk = _flag_benar(t, "sk") or _ada_anak_transaksi(t, "sk_panitia")
    barang = (
        not (honor or perjalanan or sk)
        or _flag_benar(t, "faktur")
        or _ada_anak_transaksi(t, "faktur_item")
    )

    hasil = [
        _butir_dokumen(
            "kuitansi", "Bukti pengeluaran / kuitansi",
            _flag_benar(t, "kuitansi"),
            "Ditandai ada" if _flag_benar(t, "kuitansi") else "Belum ditandai",
        )
    ]
    if barang:
        ada_faktur = _flag_benar(t, "faktur") or _ada_anak_transaksi(t, "faktur_item")
        hasil.append(_butir_dokumen(
            "faktur", "Faktur / nota toko", ada_faktur,
            "Ditandai ada" if ada_faktur else "Belum ditandai",
        ))
        ada_item = _ada_anak_transaksi(t, "faktur_item")
        hasil.append(_butir_dokumen(
            "faktur_item", "Rincian barang pada faktur", ada_item,
            "Rincian barang sudah diisi" if ada_item else "Rincian barang faktur belum diisi",
        ))
    if honor:
        hasil.append(_butir_dokumen(
            "honor", "Penanda honorarium", _flag_benar(t, "honor"),
            "Ditandai honorarium" if _flag_benar(t, "honor") else "Belum ditandai honorarium",
        ))
        ada_penerima = _ada_anak_transaksi(t, "honor_penerima")
        hasil.append(_butir_dokumen(
            "honor_penerima", "Daftar penerima honorarium", ada_penerima,
            "Daftar penerima sudah diisi" if ada_penerima else "Daftar penerima honorarium belum diisi",
        ))
    if perjalanan:
        hasil.append(_butir_dokumen(
            "surat_tugas", "Surat tugas", _flag_benar(t, "surat_tugas"),
            "Ditandai ada" if _flag_benar(t, "surat_tugas") else "Belum ditandai",
        ))
        ada_nomor = bool(str(t.get("no_surat_tugas") or "").strip())
        hasil.append(_butir_dokumen(
            "no_surat_tugas", "Nomor surat tugas", ada_nomor,
            "Nomor surat tugas tersedia" if ada_nomor else "Nomor surat tugas belum diisi",
        ))
        ada_penerima = _ada_anak_transaksi(t, "surat_tugas_penerima")
        hasil.append(_butir_dokumen(
            "surat_tugas_penerima", "Daftar penerima surat tugas", ada_penerima,
            "Daftar penerima sudah diisi" if ada_penerima else "Daftar penerima surat tugas belum diisi",
        ))
    if sk:
        hasil.append(_butir_dokumen(
            "sk", "SK panitia", _flag_benar(t, "sk"),
            "Ditandai ada" if _flag_benar(t, "sk") else "Belum ditandai",
        ))
        ada_panitia = _ada_anak_transaksi(t, "sk_panitia")
        hasil.append(_butir_dokumen(
            "sk_panitia", "Susunan panitia pada SK", ada_panitia,
            "Susunan panitia sudah diisi" if ada_panitia else "Susunan panitia SK belum diisi",
        ))
    if perjalanan or sk:
        hasil.append(_butir_dokumen(
            "foto", "Dokumentasi kegiatan (foto)", _flag_benar(t, "foto"),
            "Ditandai ada" if _flag_benar(t, "foto") else "Foto dokumentasi belum ditandai",
        ))
    return hasil


def status_dokumen_transaksi(t: dict) -> dict:
    wajib = dokumen_wajib_transaksi(t)
    kurang = [b["label"] for b in wajib if not b["ada"]]
    return {"wajib": wajib, "kurang": kurang, "lengkap": not kurang}


def kesiapan_lpj(con, tahun=None, semester=None, tahap_id=None,
                 semua: bool = False) -> dict:
    """Ringkasan kesiapan administratif LPJ periode terpilih.

    Alat bantu administratif; tidak menyatakan laporan memenuhi aturan resmi
    dan tidak mengunci transaksi.
    """
    if not tahun:
        tahun = int(ambil_lembaga(con).get("tahun") or date.today().year)
    try:
        th = int(tahun)
    except (TypeError, ValueError):
        th = int(ambil_lembaga(con).get("tahun") or date.today().year)
    if semua:
        sem = "tahun"
        bulan_awal, bulan_akhir = 1, 12
        label_periode = f"Tahun {th}"
        pendek = "Jan–Des"
    else:
        sem = norm_semester(semester)
        info = periode_semester(sem)
        bulan_awal, bulan_akhir = info["bulan_awal"], info["bulan_akhir"]
        label_periode = info["label"]
        pendek = info["pendek"]

    anak = _anak_per_transaksi(con)
    trx: list[dict] = []
    for t in daftar_transaksi(con, th):
        tgl = str(t.get("tanggal") or "")
        try:
            bulan = int(tgl[5:7])
        except (TypeError, ValueError):
            bulan = 0
        if not semua and not (bulan_awal <= bulan <= bulan_akhir):
            continue
        if tahap_id not in (None, "", 0, "0"):
            try:
                if int(t.get("tahap_id") or 0) != int(tahap_id):
                    continue
            except (TypeError, ValueError):
                continue
        for tabel, id_set in anak.items():
            t["_ada_" + tabel] = t.get("id") in id_set
        trx.append(t)

    kurang: list[dict] = []
    jumlah_dinilai = lengkap = jumlah_wajib = jumlah_lengkap = 0
    n_kuitansi = n_faktur = n_foto = n_honor = n_non_honor = n_pajak = 0
    for t in trx:
        wajib = dokumen_wajib_transaksi(t)
        if not wajib:
            continue
        jumlah_dinilai += 1
        belum = [b for b in wajib if not b["ada"]]
        jumlah_wajib += len(wajib)
        jumlah_lengkap += len(wajib) - len(belum)
        ke = str(t.get("ke") or "").strip()
        if ke == "Belanja":
            if _flag_benar(t, "kuitansi"):
                n_kuitansi += 1
            if _flag_benar(t, "foto"):
                n_foto += 1
            is_honor = _flag_benar(t, "honor") or _ada_anak_transaksi(t, "honor_penerima")
            if is_honor:
                n_honor += 1
            else:
                n_non_honor += 1
                if (_flag_benar(t, "faktur")
                        or _ada_anak_transaksi(t, "faktur_item")):
                    n_faktur += 1
        elif ke == "Pajak":
            n_pajak += 1
        if belum:
            kurang.append({
                "id": t.get("id"),
                "tanggal": t.get("tanggal") or "",
                "no_bukti": t.get("no_bukti") or "",
                "uraian": t.get("uraian") or "",
                "nilai": t.get("nilai") or 0,
                "jenis": jenis_dokumen_transaksi(t),
                "dokumen_kurang": [b["label"] for b in belum],
                "tautan": f"#transaksi-{t.get('id')}",
            })
        else:
            lengkap += 1

    persen = round((lengkap / jumlah_dinilai) * 100, 1) if jumlah_dinilai else 0.0
    if semua:
        tenggat = None
        status = "belum diatur"
        hari = None
    else:
        tenggat = ambil_tenggat_lpj(con, th, sem)
        if not tenggat:
            status = "belum diatur"
            hari = None
        else:
            hari = (datetime.strptime(tenggat, "%Y-%m-%d").date() - date.today()).days
            if hari < 0:
                status = "lewat"
            elif hari == 0:
                status = "hari ini"
            else:
                status = "akan datang"
    if status == "belum diatur":
        status_teks = "Tenggat belum diatur"
    elif status == "lewat":
        status_teks = f"Lewat {abs(hari)} hari"
    elif status == "hari ini":
        status_teks = "Tenggat hari ini"
    else:
        status_teks = f"{hari} hari lagi"

    r = ringkasan(con, th)
    pajak = pajak_terutang(con, th)
    return {
        "tahun": th,
        "semester": sem,
        "periode": {
            "label": label_periode, "pendek": pendek,
            "bulan_awal": bulan_awal, "bulan_akhir": bulan_akhir,
        },
        "tenggat": tenggat,
        "status_tenggat": status,
        "status_tenggat_teks": status_teks,
        "hari_ke_tenggat": hari,
        "jumlah_transaksi": jumlah_dinilai,
        "transaksi_lengkap": lengkap,
        "transaksi_kurang": len(kurang),
        "persen": persen,
        "jumlah_wajib": jumlah_wajib,
        "jumlah_lengkap": jumlah_lengkap,
        "kurang": kurang,
        "pajak_terutang": pajak,
        "saldo": {
            "kas": r["saldo_kas"],
            "bank": r["saldo_bank"],
            "total": r["saldo_kas"] + r["saldo_bank"],
        },
        "ringkasan_dokumen": {
            "jumlah_belanja": n_honor + n_non_honor,
            "jumlah_non_honor": n_non_honor,
            "jumlah_kuitansi": n_kuitansi,
            "jumlah_faktur": n_faktur,
            "jumlah_foto": n_foto,
            "jumlah_honor": n_honor,
            "jumlah_pajak": n_pajak,
        },
        "catatan": (
            "Kesiapan administratif ini adalah alat bantu berdasarkan data yang "
            "diinput dan penanda dokumen aplikasi; bukan penilaian resmi dan tidak "
            "mengunci transaksi."
        ),
    }


def ringkasan(con, tahun: int | None = None) -> dict:
    if not tahun:
        tahun = int(ambil_lembaga(con).get("tahun") or date.today().year)
    awal = ambil_saldo_awal(con, tahun)
    trx = daftar_transaksi(con, tahun)
    pagu_rows = daftar_pagu(con, tahun)
    total_pagu = sum(_nilai_data(p["jumlah"]) for p in pagu_rows)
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
        "saldo_awal_kas": awal["kas"],
        "saldo_awal_bank": awal["bank"],
        "saldo_awal_total": awal["total"],
        "saldo_kas": awal["kas"] + masuk_kas - keluar_kas,
        "saldo_bank": awal["bank"] + masuk_bank - keluar_bank,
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
        hasil[kunci] = hasil.get(kunci, 0) + t["realisasi"]
    return hasil


def realisasi_kode_total(con, tahun: int | None = None) -> dict[str, float]:
    hasil: dict[str, float] = {}
    for t in daftar_transaksi(con, tahun):
        if t["ke"] == "Belanja" and t.get("kode"):
            hasil[t["kode"]] = hasil.get(t["kode"], 0) + t["realisasi"]
    return hasil


def pohon_anggaran(con, tahun: int | None = None) -> list[dict]:
    """Gabungan pagu + realisasi per kode, dengan agregasi ke kelompok induk."""
    reks = daftar_rekening(con)
    pagu_rows = daftar_pagu(con, tahun)
    real = realisasi_per_rekening(con, tahun)

    pagu_per_kode: dict[str, float] = {}
    pagu_per_kode_tahap: dict[tuple, float] = {}
    for p in pagu_rows:
        nilai = _nilai_data(p["jumlah"])
        pagu_per_kode[p["kode"]] = pagu_per_kode.get(p["kode"], 0) + nilai
        k = (p["kode"], p["tahap_id"])
        pagu_per_kode_tahap[k] = pagu_per_kode_tahap.get(k, 0) + nilai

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
        ang = sum(_nilai_data(p["jumlah"]) for p in pagu_rows if p["tahap_id"] == th["id"])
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
        ang = _nilai_data(p["jumlah"])
        pakai = _nilai_data(real.get((p["kode"], tahap_id, p["sumber_id"]), 0))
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
                                "anggaran": 0, "realisasi": 0}
    for p in pagu_rows:
        if tahap_id and p["tahap_id"] != tahap_id:
            continue
        kat = kategori_dari_kode(p["kode"])
        if kat in hasil:
            hasil[kat]["anggaran"] += _nilai_data(p["jumlah"])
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


def buku_bulanan(con, tahun: int, bulan: int, jenis: str = "umum", sumber_id: int | None = None) -> dict:
    """Buku Kas Umum / Pembantu Kas / Bank / Pajak untuk satu bulan.

    jenis: umum | kas | bank | pajak
    """
    awal = date(tahun, bulan, 1)
    akhir = date(tahun + (bulan == 12), (bulan % 12) + 1, 1)
    semua = daftar_transaksi(con, tahun, sumber_id=sumber_id)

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
        # Buku umum menggabungkan kas dan bank. Mutasi antar-keduanya
        # bersifat netral: jangan digross-up sebagai pemasukan/pengeluaran.
        if mutasi_internal(t):
            return 0, 0
        return t["masuk_kas"] + t["masuk_bank"], t["keluar_kas"] + t["keluar_bank"]

    awal_tahun = ambil_saldo_awal(con, tahun)
    saldo = {
        "umum": awal_tahun["kas"] + awal_tahun["bank"],
        "kas": awal_tahun["kas"],
        "bank": awal_tahun["bank"],
        "pajak": 0,
    }.get(jenis, 0)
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
        mutasi = mutasi_internal(t)
        saldo += m - k
        baris.append({
            "id": t["id"], "tanggal": t["tanggal"], "no_bukti": t["no_bukti"],
            "uraian": t["uraian"], "rincian": t.get("rincian", ""),
            "kode": t["kode"], "kategori": t["kategori"], "tahap": t.get("nama_tahap", ""),
            "masuk": m, "keluar": k, "saldo": saldo,
            "jenis_pajak": t["jenis_pajak"], "arah_pajak": t["arah_pajak"],
            "no_sspd": t.get("no_sspd", ""), "masa_pajak": t.get("masa_pajak", ""),
            "ppn": t["ppn_hitung"], "potongan": t["potongan_hitung"],
            "dari": t["dari"], "ke": t["ke"],
            "mutasi": t["nilai"] if mutasi else 0,
            "arah_mutasi": f'{t["dari"]} → {t["ke"]}' if mutasi else "",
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
    """Saldo kas & bank per tanggal tertentu (inklusif).

    Saldo awal tahun ikut dihitung, sedangkan transaksi tahun lain tidak,
    supaya saldo 2027 tidak menghitung dua kali sisa dana 2026.
    """
    tahun = _tahun_dari(sampai)
    awal = ambil_saldo_awal(con, tahun) if tahun else {"kas": 0, "bank": 0}
    kas = _nilai_data(awal["kas"])
    bank = _nilai_data(awal["bank"])
    for t in daftar_transaksi(con, tahun):
        if t["tanggal"] > sampai:
            continue
        kas += t["masuk_kas"] - t["keluar_kas"]
        bank += t["masuk_bank"] - t["keluar_bank"]
    return {"kas": kas, "bank": bank, "total": kas + bank}


def cek_validasi(con, d: dict, tid: int | None = None) -> list[dict]:
    """Kembalikan daftar masalah. level: error | warning"""
    hasil = []
    kode = (d.get("kode") or "").strip()
    nilai = _nilai_data(d.get("nilai"))
    ppn = max(0, _nilai_data(d.get("ppn")))
    potongan = max(0, _nilai_data(d.get("potongan")))
    total = nilai + ppn
    ke = d.get("ke") or ""
    dari = d.get("dari") or ""
    tanggal = (d.get("tanggal") or "")[:10]
    # Honor bukan pembelian barang/jasa dari rekanan, jadi tidak wajib
    # punya rekanan, faktur toko, atau PPN.
    is_honor = bool(d.get("honor")) or bool(d.get("honor_penerima"))

    if dari not in DARI_SAH:
        hasil.append({"level": "error",
                      "pesan": "Asal dana harus Pemerintah, Kas, atau Bank."})
    if ke not in KE_SAH:
        hasil.append({"level": "error",
                      "pesan": "Tujuan dana harus Belanja, Pajak, Kas, atau Bank."})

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
            _nilai_data(p["jumlah"])
            for p in pagu_rows
            if p["kode"] == kode and p["tahap_id"] == int(d["tahap_id"])
            and (sumber is None or p["sumber_id"] == int(sumber))
        )
        terpakai = 0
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
        keluar = max(0, total - potongan) if ke == "Belanja" else nilai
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
        if not is_honor and total > 2_000_000:
            if potongan <= 0:
                hasil.append({
                    "level": "warning",
                    "pesan": (f"Nilai di atas Rp2 juta. Bila pembelian barang, "
                              f"perlu dipertimbangkan pemotongan PPh."),
                })
            if ppn <= 0:
                if rekanan and rekanan.get("pkp"):
                    hasil.append({
                        "level": "warning",
                        "pesan": (f"Rekanan PKP: PPN 11% = {rupiah(nilai * 0.11):,.0f} "
                                  "belum diisi."),
                    })
                elif not rekanan:
                    hasil.append({
                        "level": "warning",
                        "pesan": ("Pilih rekanan agar status PKP dan kewajiban PPN "
                                  "dapat diperiksa."),
                    })
        if not is_honor and ppn > 0 and rekanan and not rekanan.get("pkp"):
            hasil.append({
                "level": "warning",
                "pesan": ("PPN diisi, tetapi rekanan belum ditandai sebagai PKP. "
                          "Periksa kembali faktur pajaknya."),
            })
        if is_honor and total >= 2_000_000 and potongan <= 0:
            hasil.append({
                "level": "warning",
                "pesan": ("Honor di atas Rp2 juta biasanya dipotong PPh 21. "
                          "Periksa kembali bila memang tanpa potongan."),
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
            "jenis": jenis, "sifat": "PPh", "dipungut": 0, "dipotong": 0,
            "disetor": 0, "sspd": [],
        })

    for t in daftar_transaksi(con, tahun):
        if t["ppn_hitung"] > 0:
            d = baris("PPN")
            d["sifat"] = "PPN"
            d["dipungut"] += t["ppn_hitung"]
        if t["potongan_hitung"] > 0:
            jenis = (t.get("jenis_pajak") or "PPh").strip()
            if jenis_pajak_dihapus(jenis):
                continue
            baris(jenis)["dipotong"] += t["potongan_hitung"]
        if t["ke"] == "Pajak":
            jenis = (t.get("jenis_pajak") or "Pajak").strip()
            if jenis_pajak_dihapus(jenis):
                continue
            d = baris(jenis)
            d["disetor"] += _nilai_data(t["nilai"])
            if t["no_sspd"]:
                label = t["no_sspd"]
                if t.get("masa_pajak"):
                    label += f" · {t['masa_pajak']}"
                d["sspd"].append(label)
    for d in per_jenis.values():
        d["terutang"] = d["dipungut"] + d["dipotong"] - d["disetor"]
    return [per_jenis[k] for k in sorted(per_jenis)]


def daftar_aset(con) -> list[dict]:
    hasil = []
    for r in con.execute("SELECT * FROM aset ORDER BY tanggal, id"):
        d = dict(r)
        d["harga"] = _nilai_data(d.get("harga"))
        hasil.append(d)
    return hasil


def simpan_aset(con, d: dict) -> int:
    kol = ["transaksi_id", "tanggal", "kode", "nama", "jumlah", "satuan",
           "harga", "lokasi", "kondisi", "ket"]
    data = {k: d.get(k) for k in kol}
    data["transaksi_id"] = int(data["transaksi_id"]) if data.get("transaksi_id") else None
    data["jumlah"] = float(data.get("jumlah") or 0)
    data["harga"] = rupiah(data.get("harga"))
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


# ------------------------------------------------ rekonsiliasi mutasi bank ---
MAKS_BARIS_REKONSILIASI = 5000
MAKS_UKURAN_BERKAS = 25 * 1024 * 1024
MAKS_DEKOMPRESI_XLSX = 200 * 1024 * 1024

_KATA_TANGGAL = ("tanggal", "tgl", "date", "posting", "waktu", "time")
_KATA_DESKRIPSI = ("keterangan", "uraian", "deskripsi", "description",
                   "narrative", "berita", "remark", "transaksi")
_KATA_DEBIT = ("debit", "debet", "keluar", "penarikan", "withdrawal",
               "withdraw", "dr", "db", "pengeluaran")
_KATA_KREDIT = ("kredit", "credit", "masuk", "setoran", "deposit",
                "penerimaan", "cr", "pemasukan")

_NAMA_BULAN = {
    "jan": 1, "januari": 1, "january": 1,
    "feb": 2, "februari": 2, "february": 2,
    "mar": 3, "maret": 3, "march": 3,
    "apr": 4, "april": 4,
    "mei": 5, "may": 5,
    "jun": 6, "juni": 6, "june": 6,
    "jul": 7, "juli": 7, "july": 7,
    "agu": 8, "agt": 8, "agustus": 8, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "okt": 10, "oktober": 10, "oct": 10, "october": 10,
    "nov": 11, "nop": 11, "november": 11,
    "des": 12, "desember": 12, "dec": 12, "december": 12,
}


def _nama_berkas_aman(nama) -> str:
    teks = str(nama or "").replace("\\", "/").split("/")[-1]
    teks = re.sub(r"[\x00-\x1f\x7f]", "", teks).strip()
    if len(teks) > 160:
        akar, ext = os.path.splitext(teks)
        teks = akar[: max(1, 160 - len(ext))] + ext[:20]
    return teks or "mutasi"


def _format_berkas_rekonsiliasi(nama: str) -> str:
    ext = os.path.splitext(nama or "")[1].lower()
    if ext == ".csv":
        return "csv"
    if ext == ".xlsx":
        return "xlsx"
    raise ValueError(
        "Format berkas harus CSV (.csv) atau Excel (.xlsx). "
        "Berkas .xls/.xlsm bermakro tidak didukung."
    )


def _dekode_base64(teks) -> bytes:
    if not isinstance(teks, str) or not teks.strip():
        raise ValueError("Isi berkas wajib dikirim.")
    s = teks.strip()
    if s[:80].lower().startswith("data:") and "," in s:
        s = s.split(",", 1)[1]
    s = re.sub(r"\s+", "", s)
    try:
        mentah = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Isi berkas tidak sah (base64).")
    if not mentah:
        raise ValueError("Berkas kosong.")
    if len(mentah) > MAKS_UKURAN_BERKAS:
        raise ValueError("Berkas terlalu besar (maks. 25 MB).")
    return mentah


def _sel_teks(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        if (v.hour, v.minute, v.second, v.microsecond) == (0, 0, 0, 0):
            return v.date().isoformat()
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return f"{v:.10f}".rstrip("0").rstrip(".")
    return str(v)


def _baca_tabel_csv(mentah: bytes):
    if not mentah:
        raise ValueError("Berkas kosong.")
    if b"\x00" in mentah[:4096]:
        raise ValueError("Berkas CSV tidak dapat dibaca (berisi data biner).")
    teks = None
    for enc in ("utf-8-sig", "cp1252"):
        try:
            teks = mentah.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if teks is None:
        teks = mentah.decode("utf-8", errors="replace")
    if not teks.strip():
        raise ValueError("Berkas kosong.")
    contoh_baris = [b for b in teks.splitlines() if b.strip()][:15]
    contoh = "\n".join(contoh_baris)
    dialek = None
    try:
        dialek = csv.Sniffer().sniff(contoh, delimiters=",;\t")
    except csv.Error:
        dialek = None
    if dialek is not None:
        baca = csv.reader(io.StringIO(teks), dialek)
    else:
        hitung = {d: sum(b.count(d) for b in contoh_baris) for d in (";", ",", "\t")}
        pemisah = max(hitung, key=lambda d: hitung[d])
        if hitung[pemisah] == 0:
            pemisah = ","
        baca = csv.reader(io.StringIO(teks), delimiter=pemisah)
    tabel = []
    for i, baris in enumerate(baca):
        if i >= MAKS_BARIS_REKONSILIASI + 400:
            raise ValueError(
                f"Berkas mutasi terlalu banyak baris (maks. {MAKS_BARIS_REKONSILIASI} baris data)."
            )
        if len(baris) > 200:
            baris = baris[:200]
        tabel.append([str(c).strip() for c in baris])
    while tabel and not any(c for c in tabel[-1]):
        tabel.pop()
    return "CSV", tabel


def _baca_tabel_xlsx(mentah: bytes):
    if not mentah:
        raise ValueError("Berkas kosong.")
    try:
        with zipfile.ZipFile(io.BytesIO(mentah)) as zf:
            total = 0
            for info in zf.infolist():
                nm = info.filename.lower()
                if ("vbaproject" in nm or "macrosheet" in nm
                        or nm.startswith("xl/macros/")):
                    raise ValueError("Berkas Excel bermakro (.xlsm) tidak diizinkan.")
                total += info.file_size
                if total > MAKS_DEKOMPRESI_XLSX:
                    raise ValueError("Isi berkas Excel terlalu besar untuk dibaca.")
    except zipfile.BadZipFile:
        raise ValueError("Berkas Excel tidak dapat dibaca (bukan .xlsx yang sah).")
    try:
        import openpyxl
    except ImportError:
        raise ValueError("Pembaca Excel (openpyxl) belum tersedia di komputer ini.")
    try:
        wb = openpyxl.load_workbook(
            io.BytesIO(mentah), read_only=True, data_only=True, keep_links=False
        )
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"Berkas Excel tidak dapat dibaca: {e}")
    try:
        ws = wb.active or (wb.worksheets[0] if wb.worksheets else None)
        if ws is None:
            raise ValueError("Berkas Excel tidak memiliki lembar data.")
        lembar = ws.title or "Sheet1"
        tabel = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= MAKS_BARIS_REKONSILIASI + 400:
                raise ValueError(
                    f"Berkas mutasi terlalu banyak baris (maks. {MAKS_BARIS_REKONSILIASI} baris data)."
                )
            vals = [_sel_teks(v) for v in (row or [])[:200]]
            while vals and not str(vals[-1]).strip():
                vals.pop()
            tabel.append([str(c).strip() for c in vals])
    finally:
        try:
            wb.close()
        except Exception:  # noqa: BLE001
            pass
    while tabel and not any(c for c in tabel[-1]):
        tabel.pop()
    return lembar, tabel


def _label_cocok(label: str, daftar) -> bool:
    teks = str(label or "").lower()
    for kata in daftar:
        if len(kata) <= 3:
            if re.search(rf"(?<![a-z]){re.escape(kata)}(?![a-z])", teks):
                return True
        elif kata in teks:
            return True
    return False


def _pemetaan_saran(kolom: list) -> dict:
    saran = {"tanggal": None, "deskripsi": None, "debit": None, "kredit": None}
    kelompok = (
        ("tanggal", _KATA_TANGGAL),
        ("deskripsi", _KATA_DESKRIPSI),
        ("debit", _KATA_DEBIT),
        ("kredit", _KATA_KREDIT),
    )
    terpakai = set()
    for nama, kata in kelompok:
        for idx, label in enumerate(kolom):
            if idx in terpakai:
                continue
            if _label_cocok(label, kata):
                saran[nama] = idx
                terpakai.add(idx)
                break
    return saran


def _deteksi_baris_header(tabel: list) -> int:
    terbaik, skor_terbaik = 0, 0
    for i, baris in enumerate(tabel[:25]):
        kolom = [str(c) for c in baris]
        saran = _pemetaan_saran(kolom)
        skor = sum(1 for v in saran.values() if v is not None)
        if skor >= 2 and skor > skor_terbaik:
            terbaik, skor_terbaik = i, skor
    return terbaik


def _parse_tanggal(nilai) -> str:
    if isinstance(nilai, datetime):
        return nilai.date().isoformat()
    if isinstance(nilai, date):
        return nilai.isoformat()
    asli = nilai
    s = str(nilai or "").strip().strip("'\"").strip()
    if not s:
        raise ValueError("tanggal kosong")
    s = re.sub(
        r"\s+\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:\s*(?:AM|PM))?$",
        "", s, flags=re.I,
    ).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}T", s):
        s = s.split("T", 1)[0]
    th = bl = hr = 0
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", s)
    if m:
        th, bl, hr = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not m:
        m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})$", s)
        if m:
            hr, bl, th = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not m:
        m = re.match(r"^(\d{4})(\d{2})(\d{2})$", s)
        if m:
            th, bl, hr = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not m:
        m = re.match(r"^(\d{1,2})[-/\s]+([A-Za-z]{3,9})[-/\s]+(\d{2}|\d{4})$", s)
        if m:
            hr, nama_bl, th = int(m.group(1)), m.group(2).lower(), int(m.group(3))
            bl = _NAMA_BULAN.get(nama_bl) or _NAMA_BULAN.get(nama_bl[:3], 0)
            if not bl:
                m = None
    if not m:
        m = re.match(r"^([A-Za-z]{3,9})[-/\s]+(\d{1,2})[-/\s]+(\d{2}|\d{4})$", s)
        if m:
            nama_bl, hr, th = m.group(1).lower(), int(m.group(2)), int(m.group(3))
            bl = _NAMA_BULAN.get(nama_bl) or _NAMA_BULAN.get(nama_bl[:3], 0)
            if not bl:
                m = None
    if not m:
        if re.fullmatch(r"\d{5}(?:\.0+)?", s):
            serial = int(float(s))
            if 20000 <= serial <= 80000:
                d = date(1899, 12, 30) + timedelta(days=serial)
                return d.isoformat()
        raise ValueError(f"tanggal tidak dikenali: {asli!r}")
    if th < 100:
        th = 2000 + th if th < 70 else 1900 + th
    try:
        return date(th, bl, hr).isoformat()
    except ValueError:
        raise ValueError(f"tanggal tidak sah: {asli!r}")


def _parse_nominal(nilai) -> int:
    if isinstance(nilai, bool):
        return int(nilai)
    if isinstance(nilai, (int, float)):
        return rupiah(nilai)
    asli = nilai
    s = str(nilai if nilai is not None else "").strip()
    if not s or s in ("-", "–", "—"):
        return 0
    s = s.replace("\xa0", " ").replace(" ", "")
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    s = re.sub(r"^(?:rp\.?|idr\.?)", "", s, flags=re.I)
    if s.startswith("-") or s.endswith("-"):
        neg, s = True, s.strip("-")
    if s.startswith("+"):
        s = s[1:]
    s = re.sub(r"(?:cr|dr)$", "", s, flags=re.I)
    if not s or re.fullmatch(r"0+(?:[.,]0+)?", s):
        return 0
    if neg:
        raise ValueError(f"nominal negatif tidak didukung: {asli!r}")
    if not re.fullmatch(r"\d[\d.,]*", s):
        raise ValueError(f"nominal tidak sah: {asli!r}")
    if "." in s and "," in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        bagian = s.split(",")
        if len(bagian) == 2 and len(bagian[1]) <= 2:
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "." in s:
        bagian = s.split(".")
        if len(bagian) > 2:
            s = s.replace(".", "")
        elif len(bagian) == 2 and len(bagian[1]) == 3 and 1 <= len(bagian[0]) <= 3:
            s = s.replace(".", "")
    try:
        return rupiah(s)
    except ValueError:
        raise ValueError(f"nominal tidak sah: {asli!r}")


def _normal_pemetaan(pemetaan, jumlah_kolom: int) -> dict:
    if not isinstance(pemetaan, dict):
        raise ValueError("Pemetaan kolom wajib berupa objek.")
    hasil = {}
    for k in ("tanggal", "deskripsi", "debit", "kredit"):
        v = pemetaan.get(k)
        if v in (None, ""):
            hasil[k] = None
            continue
        try:
            idx = int(v)
        except (TypeError, ValueError):
            raise ValueError(f"Indeks kolom {k} tidak sah.")
        if idx < 0 or idx >= jumlah_kolom:
            raise ValueError(f"Kolom {k} berada di luar jumlah kolom berkas.")
        hasil[k] = idx
    if hasil["tanggal"] is None:
        raise ValueError("Kolom tanggal wajib dipetakan.")
    if hasil["debit"] is None and hasil["kredit"] is None:
        raise ValueError("Minimal kolom debit atau kredit wajib dipetakan.")
    if (hasil["debit"] is not None and hasil["kredit"] is not None
            and hasil["debit"] == hasil["kredit"]):
        raise ValueError("Kolom debit dan kredit tidak boleh sama.")
    return hasil


def _parse_mutasi_rekonsiliasi(tabel: list, baris_header: int, pemetaan: dict,
                               tahun) -> tuple[list, list]:
    def sel(row, idx):
        if idx is None or idx >= len(row):
            return ""
        v = row[idx]
        return str(v if v is not None else "").strip()

    baris_hasil, errors = [], []
    for i in range(baris_header + 1, len(tabel)):
        row = tabel[i] or []
        if not any(str(c).strip() for c in row):
            continue
        tgl_teks = sel(row, pemetaan["tanggal"])
        debit_teks = sel(row, pemetaan.get("debit"))
        kredit_teks = sel(row, pemetaan.get("kredit"))
        uraian = sel(row, pemetaan.get("deskripsi"))
        if not tgl_teks and not debit_teks and not kredit_teks:
            continue
        no = i + 1
        if len(baris_hasil) >= MAKS_BARIS_REKONSILIASI:
            errors.append(
                f"Baris {no}: jumlah baris melebihi batas {MAKS_BARIS_REKONSILIASI}."
            )
            break
        try:
            tgl = _parse_tanggal(tgl_teks)
        except ValueError as e:
            errors.append(f"Baris {no}: {e}")
            continue
        if tahun:
            try:
                th = int(tahun)
            except (TypeError, ValueError):
                th = 0
            if th and int(tgl[:4]) != th:
                errors.append(f"Baris {no}: tanggal {tgl} di luar tahun {th}.")
                continue
        try:
            debit = _parse_nominal(debit_teks) if pemetaan.get("debit") is not None else 0
            kredit = _parse_nominal(kredit_teks) if pemetaan.get("kredit") is not None else 0
        except ValueError as e:
            errors.append(f"Baris {no}: {e}")
            continue
        if debit > 0 and kredit > 0:
            errors.append(f"Baris {no}: kolom debit dan kredit sama-sama berisi nilai.")
            continue
        if debit == 0 and kredit == 0:
            errors.append(f"Baris {no}: nominal debit/kredit kosong atau nol.")
            continue
        baris_hasil.append({
            "urut": i - baris_header,
            "tanggal": tgl,
            "uraian": uraian[:1000],
            "debit": int(debit),
            "kredit": int(kredit),
        })
    return baris_hasil, errors


def _siapkan_rekonsiliasi(nama_berkas, data_b64, pemetaan=None,
                          baris_header=None, tahun=None) -> dict:
    nama = _nama_berkas_aman(nama_berkas)
    fmt = _format_berkas_rekonsiliasi(nama)
    mentah = _dekode_base64(data_b64)
    if fmt == "csv":
        lembar, tabel = _baca_tabel_csv(mentah)
    else:
        lembar, tabel = _baca_tabel_xlsx(mentah)
    if not tabel or not any(any(str(c).strip() for c in r) for r in tabel):
        raise ValueError("Berkas tidak berisi data tabel.")
    if baris_header is None or baris_header == "":
        bh = _deteksi_baris_header(tabel)
    else:
        try:
            bh = int(baris_header)
        except (TypeError, ValueError):
            raise ValueError("Baris header tidak sah.")
        if bh < 0 or bh >= len(tabel):
            raise ValueError("Baris header berada di luar jangkauan berkas.")
    kolom_mentah = list(tabel[bh]) if bh < len(tabel) else []
    while kolom_mentah and not str(kolom_mentah[-1]).strip():
        kolom_mentah.pop()
    if not kolom_mentah:
        raise ValueError("Baris header kolom kosong; tentukan baris header yang benar.")
    kolom = [
        (str(c).strip() or f"Kolom {i + 1}") for i, c in enumerate(kolom_mentah)
    ]
    jumlah_kolom = len(kolom)
    saran = _pemetaan_saran(kolom)
    contoh = []
    for r in tabel[bh + 1:]:
        if not any(str(c).strip() for c in (r or [])):
            continue
        baris = [str(c) for c in (r or [])[:jumlah_kolom]]
        if len(baris) < jumlah_kolom:
            baris += [""] * (jumlah_kolom - len(baris))
        contoh.append(baris)
        if len(contoh) >= 8:
            break
    jumlah_baris_raw = sum(
        1 for r in tabel[bh + 1:] if any(str(c).strip() for c in (r or []))
    )
    hasil = {
        "nama_berkas": nama,
        "format_berkas": fmt,
        "lembar": lembar,
        "baris_header": bh,
        "kolom": kolom,
        "pemetaan_saran": saran,
        "contoh": contoh,
        "jumlah_baris_raw": jumlah_baris_raw,
        "errors": [],
        "jumlah_mutasi": 0,
        "contoh_mutasi": [],
    }
    if pemetaan is not None:
        norm = _normal_pemetaan(pemetaan, jumlah_kolom)
        mutasi, errors = _parse_mutasi_rekonsiliasi(tabel, bh, norm, tahun)
        hasil.update({
            "pemetaan": norm,
            "errors": errors,
            "mutasi": mutasi,
            "contoh_mutasi": mutasi[:8],
            "jumlah_mutasi": len(mutasi),
        })
    return hasil


def pratinjau_rekonsiliasi(nama_berkas, data_b64, pemetaan=None,
                           baris_header=None, tahun=None) -> dict:
    """Baca berkas mutasi dan kembalikan pratinjau tanpa menulis database."""
    hasil = _siapkan_rekonsiliasi(
        nama_berkas, data_b64, pemetaan=pemetaan,
        baris_header=baris_header, tahun=tahun,
    )
    hasil.pop("mutasi", None)
    return hasil


# ------------------------------------- rekonsiliasi mutasi bank (database) ---
def _json_obj(teks) -> dict:
    try:
        v = json.loads(teks or "{}")
        return v if isinstance(v, dict) else {}
    except (TypeError, ValueError):
        return {}


def _bank_trx_tahun(con, tahun: int) -> list[dict]:
    """Transaksi buku yang mengubah saldo bank: arah & nilai bersih bank."""
    hasil = []
    for t in daftar_transaksi(con, tahun):
        net = int(t.get("masuk_bank") or 0) - int(t.get("keluar_bank") or 0)
        if net == 0:
            continue
        hasil.append({
            "id": int(t["id"]),
            "tanggal": t["tanggal"],
            "no_bukti": t.get("no_bukti") or "",
            "uraian": t.get("uraian") or "",
            "arah": "masuk" if net > 0 else "keluar",
            "nilai": abs(net),
        })
    return hasil


def _baris_rekonsiliasi(con, sesi_id: int) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM rekonsiliasi_baris WHERE sesi_id=? ORDER BY urut, id",
        (sesi_id,),
    ).fetchall()
    hasil = []
    for r in rows:
        d = dict(r)
        debit = int(rupiah(d.get("debit") or 0))
        kredit = int(rupiah(d.get("kredit") or 0))
        if debit > 0 and kredit == 0:
            arah, nilai = "keluar", debit
        elif kredit > 0 and debit == 0:
            arah, nilai = "masuk", kredit
        else:
            arah, nilai = "", 0
        d.update({"debit": debit, "kredit": kredit, "arah": arah, "nilai": nilai})
        hasil.append(d)
    return hasil


def _cocokkan_otomatis(baris: list[dict], trx: list[dict]) -> list[dict]:
    """Pasangkan otomatis satu-ke-satu pada kunci tanggal, arah, nominal.

    Hanya kunci yang tepat satu baris mutasi dan tepat satu transaksi yang
    dipasangkan. Bila kandidat lebih dari satu, kunci dibiarkan ambigu untuk
    dipasangkan manual; satu mutasi tidak pernah dipasangkan ke beberapa
    transaksi.
    """
    peta_b: dict[tuple, list] = {}
    peta_t: dict[tuple, list] = {}
    for b in baris:
        if b["nilai"] > 0:
            peta_b.setdefault((b["tanggal"], b["arah"], b["nilai"]), []).append(b)
    for t in trx:
        peta_t.setdefault((t["tanggal"], t["arah"], t["nilai"]), []).append(t)
    pasangan = []
    for kunci in sorted(set(peta_b) | set(peta_t)):
        bs = peta_b.get(kunci, [])
        ts = peta_t.get(kunci, [])
        if len(bs) == 1 and len(ts) == 1:
            b, t = bs[0], ts[0]
            pasangan.append({
                "baris_id": b["id"], "transaksi_id": t["id"],
                "trx_tanggal": t["tanggal"], "trx_no_bukti": t["no_bukti"],
                "trx_uraian": t["uraian"], "trx_nilai": t["nilai"],
                "arah": t["arah"],
            })
    return pasangan


def _pasangan_sesi(con, sesi_id: int) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT * FROM rekonsiliasi_pasangan WHERE sesi_id=? ORDER BY id",
        (sesi_id,),
    )]


def _selisih_sesi(con, sesi_id: int) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT * FROM rekonsiliasi_selisih WHERE sesi_id=? ORDER BY id",
        (sesi_id,),
    )]


def simpan_rekonsiliasi(con, d: dict) -> int:
    """Validasi berkas mutasi lalu simpan sesi, baris, dan pasangan otomatis.

    Tidak ada data transaksi atau saldo yang diubah. Berkas mentah tidak
    disimpan; hanya hasil pembacaan (baris mutasi) dan pemetaan kolom.
    """
    if not isinstance(d, dict):
        raise ValueError("Data rekonsiliasi tidak sah.")
    tahun_diminta = d.get("tahun")
    if tahun_diminta not in (None, ""):
        try:
            tahun_diminta = int(tahun_diminta)
        except (TypeError, ValueError):
            raise ValueError("Tahun rekonsiliasi tidak sah.")
    else:
        tahun_diminta = None
    siap = _siapkan_rekonsiliasi(
        d.get("nama_berkas"), d.get("data"), d.get("pemetaan"),
        d.get("baris_header"), tahun_diminta,
    )
    errors = siap.get("errors") or []
    if errors:
        sisa = f" (+{len(errors) - 5} kesalahan lain)" if len(errors) > 5 else ""
        raise ValueError(
            "Berkas mutasi belum dapat disimpan: " + "; ".join(errors[:5]) + sisa
        )
    mutasi = siap.get("mutasi") or []
    if not mutasi:
        raise ValueError("Tidak ada baris mutasi yang valid untuk disimpan.")
    tahun_set = {_tahun_dari(m["tanggal"]) for m in mutasi}
    if len(tahun_set) != 1 or None in tahun_set:
        raise ValueError("Semua baris mutasi harus berada dalam satu tahun.")
    tahun = int(tahun_set.pop())
    if tahun_diminta and tahun != tahun_diminta:
        raise ValueError(f"Tahun mutasi {tahun} tidak sesuai tahun {tahun_diminta}.")
    pastikan_tahun_terbuka(con, tahun)
    try:
        saldo_awal = rupiah(d.get("saldo_awal_mutasi") or 0)
    except ValueError as e:
        raise ValueError(f"Saldo awal mutasi tidak sah: {e}")
    nama_bank = str(d.get("nama_bank") or "").strip()[:120]
    catatan = str(d.get("catatan") or "").strip()[:1000]
    dari_tgl = min(m["tanggal"] for m in mutasi)
    sampai_tgl = max(m["tanggal"] for m in mutasi)
    kredit = sum(m["kredit"] for m in mutasi)
    debit = sum(m["debit"] for m in mutasi)
    saldo_akhir = int(saldo_awal) + kredit - debit
    now = sekarang()
    cur = con.execute(
        """INSERT INTO rekonsiliasi
           (tahun, nama_berkas, format_berkas, nama_bank, periode_dari,
            periode_sampai, saldo_awal_mutasi, saldo_akhir_mutasi, pemetaan,
            jumlah_baris, catatan, dibuat, diubah)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (tahun, siap["nama_berkas"], siap["format_berkas"], nama_bank,
         dari_tgl, sampai_tgl, saldo_awal, saldo_akhir,
         json.dumps(siap.get("pemetaan") or {}, ensure_ascii=False),
         len(mutasi), catatan, now, now),
    )
    sesi_id = int(cur.lastrowid)
    for m in mutasi:
        con.execute(
            """INSERT INTO rekonsiliasi_baris
               (sesi_id, urut, tanggal, uraian, debit, kredit, dibuat)
               VALUES (?,?,?,?,?,?,?)""",
            (sesi_id, m["urut"], m["tanggal"], m["uraian"],
             m["debit"], m["kredit"], now),
        )
    baris = _baris_rekonsiliasi(con, sesi_id)
    trx = _bank_trx_tahun(con, tahun)
    otomatis = _cocokkan_otomatis(baris, trx)
    for p in otomatis:
        con.execute(
            """INSERT INTO rekonsiliasi_pasangan
               (sesi_id, baris_id, transaksi_id, trx_tanggal, trx_no_bukti,
                trx_uraian, trx_nilai, arah, jenis, catatan, dibuat)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (sesi_id, p["baris_id"], p["transaksi_id"], p["trx_tanggal"],
             p["trx_no_bukti"], p["trx_uraian"], p["trx_nilai"], p["arah"],
             "otomatis", "", now),
        )
    catat_detail(
        con, "rekonsiliasi",
        f"Impor mutasi bank {siap['nama_berkas']} ({len(mutasi)} baris, "
        f"tahun {tahun}, cocok otomatis {len(otomatis)})",
        objek=f"rekonsiliasi:{sesi_id}",
        sesudah={
            "tahun": tahun, "nama_berkas": siap["nama_berkas"],
            "format": siap["format_berkas"], "jumlah_baris": len(mutasi),
            "saldo_awal": saldo_awal, "saldo_akhir": saldo_akhir,
            "cocok_otomatis": len(otomatis),
        },
    )
    con.commit()
    return sesi_id


def tambah_pasangan_manual(con, sesi_id, baris_id, transaksi_id,
                           catatan: str = "") -> dict:
    """Pasangkan satu baris mutasi dengan satu transaksi yang belum terpasang."""
    try:
        sesi_id, baris_id, transaksi_id = int(sesi_id), int(baris_id), int(transaksi_id)
    except (TypeError, ValueError):
        raise ValueError("ID sesi, baris mutasi, dan transaksi wajib berupa angka.")
    if sesi_id <= 0 or baris_id <= 0 or transaksi_id <= 0:
        raise ValueError("ID sesi, baris mutasi, dan transaksi wajib diisi.")
    sesi = con.execute("SELECT * FROM rekonsiliasi WHERE id=?", (sesi_id,)).fetchone()
    if not sesi:
        raise ValueError(f"Sesi rekonsiliasi #{sesi_id} tidak ditemukan.")
    tahun = int(sesi["tahun"] or 0)
    pastikan_tahun_terbuka(con, tahun)
    baris = next(
        (x for x in _baris_rekonsiliasi(con, sesi_id) if x["id"] == baris_id),
        None,
    )
    if not baris or baris["nilai"] <= 0:
        raise ValueError("Baris mutasi tidak ditemukan atau nominalnya tidak sah.")
    trx = ambil_transaksi(con, transaksi_id)
    if not trx:
        raise ValueError("Transaksi buku tidak ditemukan.")
    if _tahun_dari(trx.get("tanggal")) != tahun:
        raise ValueError("Transaksi buku berada di luar tahun sesi rekonsiliasi.")
    net = int(trx.get("masuk_bank") or 0) - int(trx.get("keluar_bank") or 0)
    if net == 0:
        raise ValueError("Transaksi buku tidak memengaruhi saldo bank.")
    arah = "masuk" if net > 0 else "keluar"
    nilai = abs(net)
    if arah != baris["arah"] or nilai != baris["nilai"]:
        raise ValueError(
            "Pasangan manual harus searah dan senilai dengan dampak bank "
            "transaksi. Bila memang berbeda, gunakan Setuju selisih."
        )
    if con.execute(
        "SELECT 1 FROM rekonsiliasi_pasangan WHERE sesi_id=? AND baris_id=?",
        (sesi_id, baris_id),
    ).fetchone():
        raise ValueError("Baris mutasi ini sudah dipasangkan.")
    if con.execute(
        "SELECT 1 FROM rekonsiliasi_pasangan WHERE sesi_id=? AND transaksi_id=?",
        (sesi_id, transaksi_id),
    ).fetchone():
        raise ValueError("Transaksi buku ini sudah dipasangkan dengan mutasi lain.")
    cat = str(catatan or "").strip()[:500]
    now = sekarang()
    cur = con.execute(
        """INSERT INTO rekonsiliasi_pasangan
           (sesi_id, baris_id, transaksi_id, trx_tanggal, trx_no_bukti,
            trx_uraian, trx_nilai, arah, jenis, catatan, dibuat)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (sesi_id, baris_id, transaksi_id, trx.get("tanggal") or "",
         trx.get("no_bukti") or "", trx.get("uraian") or "", nilai, arah,
         "manual", cat, now),
    )
    pid = int(cur.lastrowid)
    catat_detail(
        con, "rekonsiliasi",
        f"Pasangkan manual mutasi #{baris_id} dengan transaksi #{transaksi_id}",
        objek=f"rekonsiliasi:{sesi_id}",
        sesudah={
            "pasangan": pid, "baris_id": baris_id,
            "transaksi_id": transaksi_id, "arah": arah, "nilai": nilai,
        },
    )
    con.commit()
    return {
        "id": pid, "sesi_id": sesi_id, "baris_id": baris_id,
        "transaksi_id": transaksi_id, "arah": arah, "nilai": nilai,
        "jenis": "manual", "catatan": cat,
    }


def setuju_selisih(con, d: dict) -> dict:
    """Catat persetujuan selisih dengan alasan wajib.

    Hanya mencatat keputusan pada sesi rekonsiliasi; transaksi dan saldo
    buku tidak diubah sama sekali. Koreksi data harus lewat jalur biasa.
    """
    if not isinstance(d, dict):
        raise ValueError("Data selisih tidak sah.")
    try:
        sesi_id = int(d.get("sesi_id") or 0)
        referensi_id = int(d.get("referensi_id") or 0)
    except (TypeError, ValueError):
        raise ValueError("ID sesi dan referensi selisih wajib berupa angka.")
    jenis = str(d.get("jenis") or "").strip()
    if jenis not in ("hanya_buku", "hanya_mutasi"):
        raise ValueError("Jenis selisih harus hanya_buku atau hanya_mutasi.")
    alasan = str(d.get("alasan") or "").strip()
    if not alasan:
        raise ValueError("Alasan persetujuan selisih wajib diisi.")
    alasan = alasan[:1000]
    if sesi_id <= 0:
        raise ValueError("ID sesi rekonsiliasi wajib diisi.")
    sesi = con.execute("SELECT * FROM rekonsiliasi WHERE id=?", (sesi_id,)).fetchone()
    if not sesi:
        raise ValueError(f"Sesi rekonsiliasi #{sesi_id} tidak ditemukan.")
    tahun = int(sesi["tahun"] or 0)
    pastikan_tahun_terbuka(con, tahun)
    if referensi_id <= 0:
        raise ValueError("Referensi selisih wajib diisi.")
    if jenis == "hanya_buku":
        trx = ambil_transaksi(con, referensi_id)
        if not trx:
            raise ValueError("Transaksi buku untuk selisih tidak ditemukan.")
        if _tahun_dari(trx.get("tanggal")) != tahun:
            raise ValueError("Transaksi buku berada di luar tahun sesi rekonsiliasi.")
        net = int(trx.get("masuk_bank") or 0) - int(trx.get("keluar_bank") or 0)
        if net == 0:
            raise ValueError("Transaksi tidak memengaruhi saldo bank.")
        tanggal = trx.get("tanggal") or ""
        uraian = trx.get("uraian") or ""
        arah = "masuk" if net > 0 else "keluar"
        nilai = abs(net)
    else:
        baris = next(
            (x for x in _baris_rekonsiliasi(con, sesi_id) if x["id"] == referensi_id),
            None,
        )
        if not baris or baris["nilai"] <= 0:
            raise ValueError("Baris mutasi untuk selisih tidak ditemukan pada sesi ini.")
        tanggal, uraian = baris["tanggal"], baris["uraian"]
        arah, nilai = baris["arah"], baris["nilai"]
    hasil = hitung_rekonsiliasi(con, sesi_id)
    if jenis == "hanya_buku":
        cocok = any(x["id"] == referensi_id for x in hasil["kelompok"]["hanya_buku"])
    else:
        cocok = any(x["id"] == referensi_id for x in hasil["kelompok"]["hanya_mutasi"])
    if not cocok:
        if any(
            (p.get("transaksi_id") if jenis == "hanya_buku" else p.get("baris_id")) == referensi_id
            for p in _pasangan_sesi(con, sesi_id)
        ):
            raise ValueError("Item sudah dipasangkan; selisih tidak diperlukan.")
        raise ValueError(
            "Item masih berpasangan ambigu dengan kandidat di sisi lain. "
            "Pasangkan manual atau selesaikan kandidatnya lebih dulu."
        )
    now = sekarang()
    lama = con.execute(
        "SELECT * FROM rekonsiliasi_selisih WHERE sesi_id=? AND jenis=? AND referensi_id=?",
        (sesi_id, jenis, referensi_id),
    ).fetchone()
    if lama:
        con.execute(
            """UPDATE rekonsiliasi_selisih
               SET tanggal=?, uraian=?, arah=?, nilai=?, alasan=?, diubah=?
               WHERE id=?""",
            (tanggal, uraian, arah, nilai, alasan, now, lama["id"]),
        )
        sid = int(lama["id"])
        aksi = "Ubah persetujuan selisih"
    else:
        cur = con.execute(
            """INSERT INTO rekonsiliasi_selisih
               (sesi_id, jenis, referensi_id, tanggal, uraian, arah, nilai,
                alasan, dibuat, diubah)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (sesi_id, jenis, referensi_id, tanggal, uraian, arah, nilai,
             alasan, now, now),
        )
        sid = int(cur.lastrowid)
        aksi = "Setujui selisih"
    catat_detail(
        con, "rekonsiliasi",
        f"{aksi} ({jenis} #{referensi_id}): {alasan[:200]}",
        objek=f"rekonsiliasi:{sesi_id}",
        sebelum=dict(lama) if lama else None,
        sesudah={
            "id": sid, "jenis": jenis, "referensi_id": referensi_id,
            "arah": arah, "nilai": nilai, "alasan": alasan,
        },
    )
    con.commit()
    return {
        "id": sid, "sesi_id": sesi_id, "jenis": jenis,
        "referensi_id": referensi_id, "tanggal": tanggal, "uraian": uraian,
        "arah": arah, "nilai": nilai, "alasan": alasan, "diubah": now,
    }


def hitung_rekonsiliasi(con, sesi_id: int) -> dict:
    """Susun hasil rekonsiliasi sebuah sesi dari data tersimpan.

    Kelompok: cocok, ambigu, hanya_buku (hanya di buku), hanya_mutasi
    (hanya di mutasi bank). Ringkasan membandingkan saldo bank buku dengan
    saldo akhir mutasi.
    """
    sesi_row = con.execute(
        "SELECT * FROM rekonsiliasi WHERE id=?", (sesi_id,)
    ).fetchone()
    if not sesi_row:
        raise ValueError(f"Sesi rekonsiliasi #{sesi_id} tidak ditemukan.")
    sesi = dict(sesi_row)
    sesi["pemetaan"] = _json_obj(sesi.get("pemetaan"))
    sesi["saldo_awal_mutasi"] = int(rupiah(sesi.get("saldo_awal_mutasi") or 0))
    tahun = int(sesi.get("tahun") or 0)
    baris = _baris_rekonsiliasi(con, sesi_id)
    trx = _bank_trx_tahun(con, tahun)
    baris_by_id = {b["id"]: b for b in baris}
    pasangan = _pasangan_sesi(con, sesi_id)
    selisih = _selisih_sesi(con, sesi_id)
    peta_selisih = {(s["jenis"], int(s["referensi_id"])): s for s in selisih}
    terpakai_baris = {int(p["baris_id"]) for p in pasangan}
    terpakai_trx = {int(p["transaksi_id"]) for p in pasangan}

    cocok = []
    for p in pasangan:
        b = baris_by_id.get(int(p["baris_id"]), {})
        cocok.append({
            "pasangan_id": p["id"],
            "baris_id": p["baris_id"],
            "transaksi_id": p["transaksi_id"],
            "tanggal_mutasi": b.get("tanggal") or "",
            "uraian_mutasi": b.get("uraian") or "",
            "debit": b.get("debit") or 0,
            "kredit": b.get("kredit") or 0,
            "tanggal_buku": p.get("trx_tanggal") or "",
            "no_bukti": p.get("trx_no_bukti") or "",
            "uraian_buku": p.get("trx_uraian") or "",
            "arah": p.get("arah") or "",
            "nilai": int(rupiah(p.get("trx_nilai") or 0)),
            "jenis": p.get("jenis") or "otomatis",
            "catatan": p.get("catatan") or "",
        })

    sisa_b = [
        b for b in baris
        if b["id"] not in terpakai_baris and b["nilai"] > 0
    ]
    sisa_t = [t for t in trx if t["id"] not in terpakai_trx]
    peta_b: dict[tuple, list] = {}
    for b in sisa_b:
        peta_b.setdefault((b["tanggal"], b["arah"], b["nilai"]), []).append(b)
    peta_t: dict[tuple, list] = {}
    for t in sisa_t:
        peta_t.setdefault((t["tanggal"], t["arah"], t["nilai"]), []).append(t)

    ambigu, hanya_buku, hanya_mutasi = [], [], []
    for kunci in sorted(set(peta_b) | set(peta_t)):
        bs = peta_b.get(kunci, [])
        ts = peta_t.get(kunci, [])
        if bs and ts:
            kandidat = [dict(t) for t in ts]
            for b in bs:
                ambigu.append({
                    "baris_id": b["id"],
                    "tanggal": b["tanggal"],
                    "uraian": b["uraian"],
                    "arah": b["arah"],
                    "nilai": b["nilai"],
                    "kredit": b["kredit"],
                    "debit": b["debit"],
                    "kandidat": kandidat,
                })
            continue
        for b in bs:
            d = dict(b)
            s = peta_selisih.get(("hanya_mutasi", b["id"]))
            d["disetujui"] = bool(s)
            d["alasan"] = (s or {}).get("alasan") or ""
            d["selisih_id"] = (s or {}).get("id")
            hanya_mutasi.append(d)
        for t in ts:
            d = dict(t)
            s = peta_selisih.get(("hanya_buku", t["id"]))
            d["disetujui"] = bool(s)
            d["alasan"] = (s or {}).get("alasan") or ""
            d["selisih_id"] = (s or {}).get("id")
            hanya_buku.append(d)

    total_mutasi_masuk = sum(b["kredit"] for b in baris)
    total_mutasi_keluar = sum(b["debit"] for b in baris)
    total_buku_masuk = sum(t["nilai"] for t in trx if t["arah"] == "masuk")
    total_buku_keluar = sum(t["nilai"] for t in trx if t["arah"] == "keluar")
    saldo_awal = int(sesi.get("saldo_awal_mutasi") or 0)
    saldo_akhir = saldo_awal + total_mutasi_masuk - total_mutasi_keluar
    sesi["saldo_akhir_mutasi"] = saldo_akhir
    sampai = sesi.get("periode_sampai") or ""
    saldo_buku = int(saldo_posisi(con, sampai).get("bank") or 0) if sampai else None
    ringkasan = {
        "tahun": tahun,
        "jumlah_baris": len(baris),
        "jumlah_transaksi_bank": len(trx),
        "total_mutasi_masuk": total_mutasi_masuk,
        "total_mutasi_keluar": total_mutasi_keluar,
        "total_buku_masuk": total_buku_masuk,
        "total_buku_keluar": total_buku_keluar,
        "jumlah_cocok": len(cocok),
        "jumlah_ambigu": len(ambigu),
        "jumlah_hanya_buku": len(hanya_buku),
        "jumlah_hanya_mutasi": len(hanya_mutasi),
        "jumlah_disetujui_buku": sum(1 for x in hanya_buku if x["disetujui"]),
        "jumlah_disetujui_mutasi": sum(1 for x in hanya_mutasi if x["disetujui"]),
        "jumlah_pasangan_manual": sum(
            1 for p in pasangan if (p.get("jenis") or "") == "manual"
        ),
        "saldo_awal_mutasi": saldo_awal,
        "saldo_akhir_mutasi": saldo_akhir,
        "saldo_buku_bank": saldo_buku,
        "selisih_saldo": (saldo_buku - saldo_akhir) if saldo_buku is not None else None,
    }
    return {
        "sesi": sesi,
        "kelompok": {
            "cocok": cocok,
            "ambigu": ambigu,
            "hanya_buku": hanya_buku,
            "hanya_mutasi": hanya_mutasi,
        },
        "selisih": selisih,
        "ringkasan": ringkasan,
    }


def ambil_rekonsiliasi(con, sesi_id: int) -> dict:
    return hitung_rekonsiliasi(con, int(sesi_id))


def daftar_rekonsiliasi(con, tahun: int | None = None) -> list[dict]:
    sql = """SELECT r.*,
                    (SELECT COUNT(*) FROM rekonsiliasi_baris b
                      WHERE b.sesi_id=r.id) AS jumlah_baris_hitung,
                    (SELECT COUNT(*) FROM rekonsiliasi_pasangan p
                      WHERE p.sesi_id=r.id) AS jumlah_pasangan,
                    (SELECT COUNT(*) FROM rekonsiliasi_pasangan p
                      WHERE p.sesi_id=r.id AND p.jenis='manual') AS jumlah_pasangan_manual,
                    (SELECT COUNT(*) FROM rekonsiliasi_selisih s
                      WHERE s.sesi_id=r.id) AS jumlah_selisih
             FROM rekonsiliasi r"""
    params: list = []
    if tahun:
        sql += " WHERE r.tahun=?"
        params.append(int(tahun))
    sql += " ORDER BY r.tahun DESC, r.id DESC"
    hasil = []
    for row in con.execute(sql, params):
        d = dict(row)
        d["pemetaan"] = _json_obj(d.get("pemetaan"))
        d["jumlah_baris"] = int(d.get("jumlah_baris_hitung") or d.get("jumlah_baris") or 0)
        d.pop("jumlah_baris_hitung", None)
        hasil.append(d)
    return hasil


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
