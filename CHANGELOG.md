# Changelog

Все perubahan signifikan pada aplikasi **BOS PKPPS** dicatat di file ini. Format mengikuti [Semantic Versioning](https://semver.org/lang/id/).

---

## [1.7.2] — 2026-12-26

### Perbaikan pembaruan aplikasi

- **Paket pembaruan bisa dipasang dari versi lama** — modul ekspor PDF dipindahkan
  dari `pdf_export.py` ke `static/pdf_export.py`. Aplikasi versi 1.2.1–1.6.0 hanya
  mengizinkan berkas program di daftar bawaan dan berkas di bawah `static/`, sehingga
  paket 1.7.0/1.7.1 (yang membawa `pdf_export.py` di folder utama) ditolak dengan
  pesan "Berkas tidak diizinkan oleh sistem update: pdf_export.py". Setelah
  pemindahan ini paket dapat divalidasi dan dipasang dari versi lama.
- **Pembuat paket menolak berkas akar yang tidak kompatibel** — `buat_paket_update.py`
  memeriksa setiap berkas terhadap daftar yang dikenali aplikasi lama dan berhenti
  bila ada berkas akar baru di luar daftar tersebut.
- Rute `POST /api/pdf` dan seluruh fungsi ekspor PDF tidak berubah.

Skema database tetap 4.

---

## [1.7.1] — 2026-12-18

### Perbaikan tampilan

- Menyeragamkan kartu, tabel, filter, dan jarak komponen antarlaman dengan tema Emerald & Champagne.
- Menyesuaikan susunan kartu dan panel dengan lebar konten.
- Menggunakan ikon berlabel untuk Kuitansi, Cetak Paket, Edit, dan Hapus pada tabel transaksi.
- Menjaga kolom aksi tetap terlihat pada tabel yang dapat digeser.
- Merapikan halaman pajak, anggaran, tahap dan sumber dana, laporan, serta data dan cadangan.

Skema database tetap 4.

---

## [1.7.0] — 2026-12-18

### Ekspor PDF Laporan (Fase 2c)

- **Fase 2c — Ekspor PDF dari laporan yang ada** (tanpa dependensi Python tambahan)
  — fitur ekspor PDF dari semua dokumen LPJ ke format PDF tunggal atau ZIP, serta
  rute API `POST /api/pdf` untuk satu laporan atau semua dokumen LPJ sekaligus.
- **Modul `pdf_export.py` baru** — berisi `render_pdf`, `info_pdf`, `cari_browser`,
  `buat_pdf`, `buat_zip_lpj`, dan validasi PDF (cek `%PDF-`, `%%EOF`, `/MediaBox`,
  `FlateDecode`, zlib). Semua operasi PDF menggunakan pustaka standar Python (`qrcode`,
  `hashlib`, `tempfile`, `zipfile`).
- **Rute `POST /api/pdf` di `app.py`** — endpoint untuk generate PDF dari laporan
  individu (`jenis: bku, kas, bank, pajak, rkam`, dll.) atau semua dokumen LPJ
  sekaligus dalam ZIP. Parameter diterima melalui body JSON `{jenis, params}` atau
  `{semua: "lpj", params}`. Dilindungi kunci `_KUNCI_TULIS` dan mencatat audit
  log melalui `store.catat`.
- **Validasi PDF** — setiap PDF diuji bahwa diawali `%PDF-`, diakhiri `%%EOF`,
  memiliki `/MediaBox` A4 portrait/lanskap, minimal 1 halaman, dan teks terbaca.
- **Browser tidak wajib** — jika browser (msedge/chromium) tidak ditemukan, muncul
  pesan jelas tanpa merusak fitur lain. Variabel `BOS_PDF_BROWSER` didukung.
- **Penyimpanan di `data/ekspor/`** — di bawah `store.DATA_DIR`, dengan penamaan
  `BOS-{jenis}-{tahun}.pdf` atau ZIP `BOS-Dokumen-LPJ-{tahun}.zip`.
- **Kenaikan Versi & Pengujian** — naik versi 1.6.0 → 1.7.0; skema database tetap 4;
  penambahan 6 tes baru PDF (total 61 tes lulus).

---

## [1.6.0] — 2026-12-18

### Rekonsiliasi Mutasi Bank (Fase 2b)
- **Impor mutasi bank CSV/XLSX dari menu Rekonsiliasi Bank** — unggah berkas
  `.csv` atau `.xlsx`, lalu pratinjau kolom dan petakan **tanggal, deskripsi,
  debit, kredit** sebelum disimpan. Saran pemetaan otomatis mengikuti nama kolom;
  baris header, contoh data, dan jumlah baris ditampilkan lebih dulu. Hanya
  `.csv`/`.xlsx` yang diterima; berkas bermakro (`.xlsm`/`vbaProject`) ditolak dan
  formula tidak dieksekusi (`read_only=True`, `data_only=True`). Batas ukuran
  mengikuti `MAX_BODY` (25 MB) dan maksimal 5.000 baris mutasi.
- **Pencocokan dengan arus bank buku memakai `aliran()`** — arah masuk/keluar dan
  nilai bersih yang benar-benar memengaruhi bank dibandingkan dengan mutasi,
  termasuk dampak PPN/PPh/potongan pada belanja (bukan nilai bruto). Pencocokan
  otomatis satu-ke-satu berdasarkan tanggal, arah, dan nominal.
- **Hasil dikelompokkan**: cocok, ambigu (lebih dari satu kandidat), hanya di
  buku, dan hanya di mutasi bank. Mutasi ambigu dapat dipasangkan **manual**
  satu-ke-satu dengan transaksi kandidat; satu baris/transaksi tidak dapat
  dipakai dua kali dan pasangan manual tercatat di audit log.
- **Setujui selisih wajib alasan** — untuk item hanya di buku atau hanya di
  mutasi, tanpa mengubah transaksi maupun saldo. Persetujuan dapat diubah
  (upsert) dan dicatat sebagai diff sebelum/sesudah di audit log. Koreksi data
  tetap melalui jalur transaksi biasa setelah konfirmasi.
- **Tahun anggaran tertutup tetap berlaku** — impor, pasangan manual, dan
  setuju selisih pada tahun terkunci ditolak; pratinjau tetap boleh.
- **Berkas mentah bank tidak disimpan** — hanya baris mutasi, pemetaan kolom,
  dan keputusan rekonsiliasi yang tersimpan.
- **Laporan cetak baru** `rekonsiliasi` di `reports.py` + `RUTE`: daftar sesi
  dalam periode (`dari`/`sampai`) atau satu sesi (`id`), tabel ringkasan saldo
  mutasi (awal, total masuk/keluar, akhir) dibandingkan saldo bank menurut buku,
  serta rincian kelompok cocok/ambigu/hanya buku/hanya mutasi beserta status
  persetujuan. Tombol Tutup kembali ke view Rekonsiliasi Bank.
- **API baru**: `GET /api/rekonsiliasi?tahun=`, `GET /api/rekonsiliasi/<id>`,
  `POST /api/rekonsiliasi/pratinjau`, `POST /api/rekonsiliasi`,
  `POST /api/rekonsiliasi/pasangan`, `POST /api/rekonsiliasi/selisih`; semuanya
  mengikuti proteksi request lokal, backup otomatis, dan audit log yang ada.

### Skema database 4
- Tabel baru `rekonsiliasi`, `rekonsiliasi_baris`, `rekonsiliasi_pasangan`, dan
  `rekonsiliasi_selisih` beserta indeks; `SKEMA_SAAT_INI` naik dari 3 ke 4.
- `migrasi_skema_2()` menyiapkan tabel skema 4 secara idempoten dan membuat
  cadangan `sebelum-migrasi` bila database sudah berisi data uang. Rollback
  tersedia lewat `rollback_skema_4(con)` (menghapus tabel rekonsiliasi dan
  mengembalikan `meta.skema` ke 3); manifest paket pembaruan mengikuti
  `skema_db = store.SKEMA_SAAT_INI` dan validasi versi skema di
  `update_system.py` tetap menolak penurunan skema.

### Pengujian
- **6 tes baru Fase 2b** — mutasi masuk/keluar dan belanja bank bersih setelah
  PPN/potongan, kandidat ambigu (tanggal/nominal duplikat) dan pasangan manual
  satu-ke-satu, hanya di buku/mutasi serta setuju selisih beralasan tanpa
  mengubah transaksi/saldo, tahun terkunci, render laporan + filter periode,
  dan migrasi skema 3 → 4 + rollback.
- Seluruh **56 tes aplikasi + 11 tes pembaruan** lulus; `py_compile` dan
  `node --check static/app.js` bersih.
