# Changelog

Semua perubahan signifikan pada aplikasi **BOS PKPPS** dicatat di file ini. Format mengikuti [Semantic Versioning](https://semver.org/lang/id/).

---

## [1.0.0] — 2026-12-02

### Fitur Inti
- **Multi-tahun** — Mendukung tahun anggaran berjalan dan berikutnya (2026 → 2027, dst.).
- **Transaksi** — Pencatatan penerimaan, belanja, mutasi kas/bank, dan setoran pajak.
- **Referensi Lengkap** — Bendahara, rekanan, rekening, tahap, sumber dana, dan aset.
- **Lampiran Bukti** — Unggah scan/foto/PDF (JPG, PNG, PDF maks. 10 MB) langsung tersimpan di database (`transaksi_lampiran`).
- **20 Laporan LPJ v1.26** — Sesuai format resmi Kemenag (BKU, BP, buku pembantu, kuitansi, faktur, honor, rekap, RKAM, dll.).
- **Ekspor Excel** — Unduh seluruh data+rincian dalam satu berkas `.xlsx` siap olah.

### Manajemen Tahun
- **Saldo Awal** — Atur saldo kas & bank awal tiap tahun; saldo akhir otomatis jadi saldo awal tahun depan.
- **Tutup Tahun** — Kunci transaksi & pagu tahun lama, cadangan otomatis, alihkan lembaga ke tahun baru.
- **Buka Tahun** — Buka kunci dengan pengaman cadangan `sebelum-buka-kunci`.

### Keamanan & Integritas Data
- **Backup Otomatis** — Cadangan dibuat sebelum tiap perubahan (jeda 2 menit).
- **Backup Manual & Pulihkan** — Menu cadangan + restore dari antarmuka.
- **Paket Pindah Komputer** — Satu berkas `.db` self-contained; panduan lengkap di `PANDUAN_PEMASANGAN_DAN_UPDATE.md`.
- **Cek Kesehatan Data** — Deteksi lampiran yatim, transaksi tanpa rekening, dan realisasi <= 0.
- **Riwayat Perubahan** — Audit trail 200 aktivitas terakhir, termasuk saldo awal & tutup tahun.

### Antarmuka & Pengalaman Pengguna
- **Layout 3 Tab** di menu Data & Cadangan — Cadangan/Pindah, Saldo/Tutup, Ekspor/Log.
- **Peringatan Pagu Real-Time** — Indikator visual saat nilai belanja melebihi sisa pagu.
- **Search & Filter Transaksi** — Pencarian teks + filter bulan, tahap, dan sumber dana.
- **Cetak Massal** — `kuitansi-massal` untuk pencetakan kuitansi sekaligus.
- **Tutup Laporan (Direct Close)** — Tombol/kunci Esc langsung menutup tab/jendela cetak laporan. Jika `window.close()` gagal (browsers standar), akan dialihkan ke dashboard.

### Validasi & Kualitas
- `py_compile` untuk semua file Python → lulus.
- `test_bos.py` → **"Semua tes berhasil!"**
- `diag_reports.py` → **20/20 laporan OK**.
- `cek_pdf.py` → Orientasi halaman sesuai LPJ v1.26.

---

### Catatan Rilis
- Status: **Siap produksi** untuk penggunaan bertahun-tahun oleh bendahara baru.
- Tidak ada perubahan pada file `.xlsm` sumber; semua laporan dibuat dari data lokal.
