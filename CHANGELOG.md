# Changelog

Semua perubahan signifikan pada aplikasi **BOS PKPPS** dicatat di file ini. Format mengikuti [Semantic Versioning](https://semver.org/lang/id/).

---

## [1.1.1] — 2026-12-06

### Integritas Data
- **Uang rupiah bulat** — Semua nilai uang disimpan dan dihitung sebagai rupiah bulat (`ROUND_HALF_UP`), termasuk normalisasi data lama, tanpa membangun ulang tabel.
- **Audit trail rinci** — Riwayat perubahan mencatat detail nilai sebelum/sesudah (diff) dan menampilkannya di antarmuka; API log ikut diperbarui.

### Pajak
- **Tarif pajak configurable** — Tarif PPN/PPh dapat diatur dari aplikasi, dengan PPh 26 default 20%.
- **Halaman pengaturan tarif** — Pengaturan tarif tersedia di tab Pajak & SSPD.

### Laporan
- **Filter sumber dana** — Laporan dapat disaring berdasarkan sumber dana.
- **Penutup Buku Pembantu Pajak** — Kalimat penutup dan baris saldo penutup dihapus dari laporan HTML/cetak dan ekspor Excel; blok tanda tangan Kepala dan Bendahara tetap ditampilkan.
- **Penutup Excel** — Buku Kas Umum, Buku Kas Pembantu Tunai, dan Buku Kas Pembantu Bank memakai kalimat penutup yang sama dengan laporan cetak, dengan tanggal tanda tangan mengikuti akhir periode buku.

### Catatan
- Tidak ada perubahan data transaksi, perhitungan pajak, atau skema database yang merusak.
- Seluruh 19 tes regresi lulus.

---

## [1.1.0] — 2026-12-05

### Keamanan Lokal
- **Host/Origin allowlist** — Server hanya menerima `127.0.0.1` dan `localhost` pada port aktif; domain asing (DNS rebinding) dan `Origin` asing ditolak.
- **Header API** — Semua `/api/*` mewajibkan header `X-BOS-API: 1`; preflight `OPTIONS` ditolak.
- **Content-Type** — POST/PUT/PATCH wajib `application/json`.
- **Batas body** — Request lebih dari 25 MB ditolak dengan HTTP 413; `Transfer-Encoding` tidak didukung.
- **Header keamanan** — `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, dan `Cross-Origin-Resource-Policy` pada setiap jawaban.

### Cadangan
- **Unduh cadangan** — Tombol **Unduh** per cadangan dan **Unduh cadangan terbaru**; berkas `.db` tersimpan ke folder unduhan browser.
- **Paket Pindah** — Langsung membuat dan mengunduh cadangan terbaru.
- **Pengingat** — Aplikasi menampilkan peringatan bila cadangan belum pernah diunduh atau sudah lebih dari 7 hari.
- **Validasi nama berkas** — Path traversal (`../`, path absolut) ditolak saat mengunduh/memulihkan.

### Impor Rekening
- **Guard kode terpakai** — Impor massal ditolak (HTTP 409) bila ada kode yang masih dipakai transaksi/pagu dan tidak disertakan.
- **Validasi daftar** — Kode ganda dan baris tanpa kode ditolak sebelum data diubah.
- **Pesan jelas** — Dialog menampilkan daftar kode yang masih dipakai beserta jumlah transaksi/pagu, sehingga pengguna tahu kode mana yang harus ditambahkan.

### Pengujian & Dokumentasi
- **14 tes regresi** — Tidak lagi memakai database produksi; mencakup keamanan request (termasuk handler HTTP nyata), impor rekening, backup/pulihkan, kunci tahun, dan skema.
- **`jalankan-tes.bat`** — Menjalankan tes tanpa command line.
- **`requirements.txt`** — Mencatat dependensi `openpyxl`.
- Dokumentasi backup, keamanan, dan pemulihan diperbarui; penyebutan `BOS_HOST` yang tidak didukung dihapus.

### Catatan
- Tidak ada perubahan skema database, perhitungan pembukuan, atau format laporan.
- PIN/login, uang integer/Decimal, rekonsiliasi bank, dan PDF langsung tetap direncanakan untuk tahap berikutnya.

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
