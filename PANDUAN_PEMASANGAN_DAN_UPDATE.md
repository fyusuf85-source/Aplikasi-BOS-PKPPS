# Panduan Pemasangan & Pembaruan — Aplikasi BOS PKPPS (Offline)

Aplikasi **BOS PKPPS** adalah aplikasi desktop offline berbasis web (jalan di browser), berbasis Python, untuk mengelola keuangan dan LPJ BOS PKPPS. Semua data disimpan secara lokal di file `data/bos.db`.

---

## 1) Persyaratan Minimum

- **Sistem Operasi**: Windows 10/11
- **Koneksi Internet**: Tidak wajib (aplikasi berjalan offline)
- **Browser**: Chrome, Edge, Firefox, atau browser modern lainnya

---

## 2) Instalasi Pertama Kali (untuk Bendahara Baru)

### Langkah 1 — Persiapan Folder
1. Salin seluruh folder aplikasi (misal: `bos-pkpps/`) ke komputer (boleh di `D:\Aplikasi\bos-pkpps\`).
2. Pastikan folder ini mengandung setidaknya:
   - `runtime/` (folder Python runtime bawaan)
   - `static/`
   - `data/`
   - `app.py`
   - `jalankan.bat`

### Langkah 2 — Jalankan Aplikasi
- Klik dua kali **`jalankan.bat`**.
- Browser akan otomatis terbuka ke alamat `http://127.0.0.1:8765`.
- Jika port sudah dipakai, jalankan lagi atau tutup aplikasi lain yang memakai port tersebut.

### Langkah 3 — Inisialisasi Awal
1. Buka menu **Identitas Lembaga** → isi data lengkap (nama, NPSN, NSM, penandatangan).
2. Buka menu **Tahap** & **Sumber Dana** → sesuaikan sesuai kebutuhan.
3. Buka menu **Rekening** → cek/atur kode rekening sesuai RKAM.
4. Masuk ke **Transaksi** dan mulai mencatat penerimaan & belanja.

---

## 3) Cara Menggunakan Setiap Tahun (2026 → 2027, dst.)

1. Selesaikan semua transaksi tahun berjalan.
2. Buka menu **Data & Cadangan** → tab **Saldo & Tutup Tahun**.
3. Periksa saldo akhir (kas/bank) lalu klik **Tutup Tahun**.
4. Aplikasi akan:
   - Mengunci tahun lama (transaksi & pagu tidak bisa diubah).
   - Membuat cadangan otomatis.
   - Memindahkan saldo akhir ke saldo awal tahun baru.
   - Mengalihkan `tahun` lembaga ke tahun berikutnya.

---

## 4) Pembaruan Aplikasi (Update Versi Baru)

**Prinsip Penting:**
- **Jangan** menghapus folder `data/` atau file `data/bos.db`.
- Selalu **cadangkan database** sebelum melakukan pembaruan.

### Langkah Update Aman:
1. **Buat Cadangan**: Masuk ke menu **Data & Cadangan** → **Buat cadangan sekarang**.
2. Salin folder `data/` ke lokasi aman (misal ke flash disk / folder backup lain) sebagai langkah ekstra.
3. **Salin file baru** (dari paket update) ke dalam folder aplikasi yang sama.
   - Ganti/overwite semua file **kecuali** folder `data/`.
   - Jika tidak yakin, ganti semua file kecuali `data/bos.db`.
4. Jalankan aplikasi seperti biasa (`jalankan.bat`).
5. Cek menu **Data & Cadangan** → tab **Ekspor & Log** untuk memastikan data masih ada.

**Catatan**: Perubahan struktur database (jika ada) akan ditangani secara otomatis oleh sistem migrasi (`migrate.py`) saat aplikasi dijalankan.

---

## 5) Pindah Komputer (Migrasi Perangkat Baru)

### Metode A — Salin Folder Lengkap (Paling Aman)
1. **Di komputer lama**:
   - Buka menu **Data & Cadangan** → **Paket Pindah Komputer** → klik **Buat Paket Pindah** (untuk memastikan cadangan terbaru).
   - Copy seluruh folder `bos-pkpps/` ke flash disk.
2. **Di komputer baru**:
   - Paste folder `bos-pkpps/` ke lokasi yang diinginkan (misal `D:\Aplikasi\`).
   - Pastikan `runtime/` ada.
   - Jalankan `jalankan.bat`.
   - Buka menu **Data & Cadangan** → pilih cadangan terbaru → klik **Pulihkan**.

### Metode B — Restore dari Cadangan Manual
1. Salin file `.db` dari folder `data/backup/` ke komputer baru.
2. Di komputer baru, jalankan aplikasi dan gunakan menu **Pulihkan** di tab **Cadangan & Pindah**.

---

## 6) Tips Keamanan Data (Wajib)

- Setiap akhir hari kerja, lakukan **Buat cadangan sekarang**.
- Simpan cadangan penting ke folder lain (flash disk / Google Drive / OneDrive) secara berkala.
- Jangan jalankan aplikasi dari jaringan terbagi (`NAS`/`network share`) tanpa backup.
- Hapus file cadangan yang sudah sangat lama secara berkala (opsional) untuk hemat ruang.

---

## 7) Troubleshooting

- **Aplikasi tidak bisa dibuka**: Periksa apakah port `8765` dipakai aplikasi lain. Tutup aplikasi lain dan coba lagi.
- **Data hilang**: Pulihkan dari file `.db` terakhir di `data/backup/`.
- **Berkas lampiran tidak muncul**: Pastikan file `bos.db` yang dibuka adalah file yang benar dan tidak rusak.
- **Laporan cetak beda orientasi**: Cek browser (gunakan Chrome/Edge) dan aktifkan **Background graphics** pada pengaturan cetak.

---

## 8) Dukungan & Kontak
Jika ada kendala, hubungi pembuat/pengelola aplikasi atau siapkan:
- Versi aplikasi (lihat di `README.md`)
- File `data/bos.db` (jika data rusak dan ingin analisis)
- Screenshot error (jika ada)
