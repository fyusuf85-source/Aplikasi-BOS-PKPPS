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

Aplikasi memiliki dua metode pembaruan:

### Metode A — Melalui Menu Aplikasi (Direkomendasikan)
1. Siapkan file paket pembaruan `.zip` (dari rilis terbaru).
2. Buka menu **Data & Cadangan** → **Pembaruan Aplikasi**.
3. Klik **Pilih Berkas Pembaruan** dan unggah file `.zip`.
4. Aplikasi akan memeriksa versi, integritas, dan membuat cadangan database secara otomatis.
5. Klik **Terapkan Pembaruan** untuk melanjutkan.

### Metode B — Manual (Jika Metode A Gagal)
**Prinsip Penting:**
- **Jangan** menghapus folder `data/` atau file `data/bos.db`.
- Selalu **cadangkan database** sebelum melakukan pembaruan.

1. **Buat Cadangan**: Masuk ke menu **Data & Cadangan** → **Buat cadangan sekarang**.
2. Klik **Unduh cadangan terbaru**, lalu simpan berkas `.db` ke flash disk / folder cloud.
3. **Salin file baru** (dari paket update) ke dalam folder aplikasi yang sama.
   - Ganti/overwite semua file **kecuali** folder `data/`.
   - Jika tidak yakin, ganti semua file kecuali `data/bos.db`.
4. Jalankan aplikasi seperti biasa (`jalankan.bat`).
5. Cek menu **Data & Cadangan** → tab **Ekspor & Log** untuk memastikan data masih ada.

**Catatan**: Perubahan struktur database (jika ada) ditangani otomatis oleh `store.init_db()` saat aplikasi dijalankan. `migrate.py` hanya dipakai untuk impor awal dari file Excel `.xlsm`, bukan untuk pembaruan biasa.

---

## 5) Pindah Komputer (Migrasi Perangkat Baru)

### Metode A — Paket Pindah (Paling Mudah)
1. **Di komputer lama**:
   - Buka menu **Data & Cadangan** → **Paket Pindah Komputer** → klik **Buat Paket Pindah**.
   - Aplikasi membuat cadangan terbaru lalu langsung mengunduhnya (berkas `.db`).
   - Simpan berkas tersebut di flash disk.
2. **Di komputer baru**:
   - Pasang folder aplikasi `bos-pkpps/` (termasuk `runtime/`).
   - Jalankan `jalankan.bat`.
   - Salin berkas `.db` tadi ke `data/backup/`.
   - Buka menu **Data & Cadangan** → pilih cadangan tersebut → klik **Pulihkan**.

### Metode B — Unduh Cadangan Manual
1. Di komputer lama, buka **Data & Cadangan**, klik **Unduh** pada cadangan yang dipilih.
2. Simpan berkas `.db` ke flash disk, lalu salin ke folder `data/backup/` di komputer baru.
3. Jalankan aplikasi di komputer baru dan gunakan menu **Pulihkan** di tab **Cadangan & Pindah**.

---

## 6) Tips Keamanan Data (Wajib)

- Setiap akhir hari kerja, lakukan **Buat cadangan sekarang** lalu **Unduh cadangan terbaru**.
- Simpan cadangan penting ke folder lain (flash disk / Google Drive / OneDrive) secara berkala.
  Aplikasi mengingatkan bila cadangan belum pernah diunduh atau sudah lebih dari 7 hari.
- Jangan jalankan aplikasi dari jaringan terbagi (`NAS`/`network share`) tanpa backup.
- Hapus file cadangan yang sudah sangat lama secara berkala (opsional) untuk hemat ruang.

---

## 7) Troubleshooting

- **Aplikasi tidak bisa dibuka**: Periksa apakah port `8765` dipakai aplikasi lain. Tutup aplikasi lain dan coba lagi.
- **Data hilang**: Pulihkan dari file `.db` terakhir di `data/backup/`, atau dari salinan
  yang pernah diunduh ke flash disk/cloud.
- **Berkas lampiran tidak muncul**: Pastikan file `bos.db` yang dibuka adalah file yang benar dan tidak rusak.
- **Laporan cetak beda orientasi**: Cek browser (gunakan Chrome/Edge) dan aktifkan **Background graphics** pada pengaturan cetak.

---

## 8) Dukungan & Kontak
Jika ada kendala, hubungi pembuat/pengelola aplikasi atau siapkan:
- Versi aplikasi (lihat di `README.md`)
- File `data/bos.db` (jika data rusak dan ingin analisis)
- Screenshot error (jika ada)
