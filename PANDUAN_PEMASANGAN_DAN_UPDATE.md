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

## 4) Pembaruan Aplikasi (Versi Baru)

Sejak versi **1.2.0**, pembaruan dilakukan dari dalam aplikasi memakai paket `.zip`.
Paket **hanya berisi berkas program**; folder `data/` (database, lampiran, pengaturan),
folder `runtime/`, dan berkas pribadi **tidak pernah** disertakan atau ditimpa.

### 4.1 Yang perlu disiapkan
- Berkas `Update_BOS_PKPPS_v<versi>.zip`, misalnya `Update_BOS_PKPPS_v1.2.1.zip`.
- Berkas pendamping `.zip.sha256` (opsional, untuk pemeriksaan manual).
- Paket dapat dipindahkan memakai flashdisk; tidak perlu internet. Seluruh
  pemeriksaan, pemasangan, dan health check berjalan di komputer lokal.

### 4.2 Langkah pembaruan (di komputer yang diperbarui)
1. Tutup semua jendela laporan/pencetakan. Aplikasi utama tidak perlu ditutup.
2. Buka menu **Pengaturan → Pembaruan Aplikasi**.
3. Perhatikan **Versi Aplikasi** yang terpasang. Klik **Pilih paket pembaruan**
   lalu pilih berkas `.zip`.
4. Klik **Periksa Paket**. Aplikasi memeriksa:
   - manifest dan checksum SHA-256 setiap berkas di dalam paket;
   - versi paket harus **lebih baru** dan memenuhi **versi minimum**;
   - skema database paket tidak boleh lebih lama;
   - tidak ada berkas asing, path berbahaya, atau isi yang tidak terdaftar.
5. Bila valid, ringkasan versi tujuan, tanggal rilis, jumlah/ukuran berkas, dan
   changelog ditampilkan. Bila ditolak, **tidak ada berkas yang diubah**.
6. Klik **Terapkan Pembaruan**, lalu konfirmasi. Aplikasi akan:
   - menolak bila masih ada proses penyimpanan data yang aktif;
   - memeriksa ruang penyimpanan;
   - membuat cadangan database `sebelum-update-YYYYmmdd-HHMMSS.db` di `data/backup/`;
   - menutup server dan menjalankan jendela **PEMBARUAN APLIKASI** terpisah;
   - mencadangkan berkas program lama, memasang berkas baru secara atomik;
   - menjalankan migrasi database bila diperlukan;
   - menjalankan aplikasi baru dan memeriksa kesehatan/versinya;
   - mencatat hasil berhasil/gagal ke riwayat pembaruan.
7. Jangan menutup jendela pembaruan sampai tertulis **SELESAI**. Halaman aplikasi
   akan memuat ulang otomatis setelah server baru siap.

### 4.3 Bila pembaruan gagal (rollback)
- Jendela pembaruan menampilkan pesan gagal; aplikasi otomatis dijalankan kembali
  dengan berkas dan database versi lama.
- Bila proses terhenti mendadak (listrik mati / jendela ditutup paksa), saat
  `jalankan.bat` dijalankan lagi, `pulihkan_update.py` memeriksa job yang belum
  selesai dan mengembalikan berkas program serta database secara otomatis.
- Status `rollback` atau `gagal` tercatat di menu **Pembaruan Aplikasi → Riwayat**.
- Cadangan database sebelum update **tidak dihapus**.
- Rincian langkah ada di `data/update/log-<id>.txt`.
- Rollback manual bila aplikasi tidak bisa dibuka:
  1. Tutup aplikasi (bila masih berjalan).
  2. Salin cadangan `data/backup/sebelum-update-….db` menjadi `data/bos.db`.
  3. Bila perlu, ekstrak `data/backup/program-sebelum-update-….zip` ke folder aplikasi
     (jangan menyentuh folder `data/`).
  4. Jalankan `jalankan.bat` kembali.

### 4.4 Hal yang tidak boleh dilakukan
- Jangan menghapus atau menimpa folder `data/` saat pembaruan manual.
- Jangan memasang paket dari sumber yang tidak dikenal.
- Jangan menurunkan versi (downgrade); sistem menolak paket versi lebih lama.
- Jangan mengubah konfigurasi koneksi database secara manual saat proses pembaruan.
- Jangan menimpa paket rilis lama di folder `release/`; setiap versi memiliki
  berkasnya sendiri.

### 4.5 Membuat paket pembaruan (untuk pengelola aplikasi)
1. Ubah `versi.py` (`VERSI` dan `TANGGAL_RILIS`) serta catat perubahan di `CHANGELOG.md`.
2. Jalankan dari folder aplikasi:
   ```bat
   runtime\python.exe buat_paket_update.py
   ```
   Opsi lain:
   ```bat
   runtime\python.exe buat_paket_update.py --min 1.1.0
   runtime\python.exe buat_paket_update.py --changelog "Perbaikan laporan ..."
   runtime\python.exe buat_paket_update.py --keluaran D:\Rilis
   ```
3. Hasil ada di `release\Update_BOS_PKPPS_v<versi>.zip` dan
   `release\Update_BOS_PKPPS_v<versi>.zip.sha256`.
4. Paket lama **tidak ditimpa**. Bila ingin membangun ulang versi yang sama untuk
   pengujian, gunakan `--timpa`; untuk rilis resmi, naikkan nomor versi.
5. Salin berkas ZIP ke flashdisk/komputer tujuan.
6. Pemeriksaan manual opsional:
   ```bat
   certutil -hashfile release\Update_BOS_PKPPS_v1.2.1.zip SHA256
   ```
   Bandingkan hasilnya dengan isi berkas `.sha256`.

> **Catatan keamanan**: checksum `.sha256` dan `checksum_isi` di dalam paket
> hanya mendeteksi kerusakan berkas atau perubahan yang tidak disengaja. Karena
> keduanya ikut berada di dalam paket, checksum **bukan bukti penerbit** — pihak
> yang dapat mengubah ZIP juga dapat menghitung ulang hash-nya. Selalu peroleh
> paket dari sumber tepercaya (pembuat aplikasi/operator sekolah). Tanda tangan
> digital dengan kunci publik yang tertanam di aplikasi adalah peningkatan
> keamanan yang mungkin ditambahkan pada rilis mendatang.

### 4.6 Audit dan pengujian rilis
- Laporan audit tersedia di `docs/AUDIT_SISTEM_PEMBARUAN.md`.
- Jalankan `jalankan-tes.bat` sebelum membuat paket. Tes regresi dan tes pembaruan
  harus lulus; pengujian mencakup validasi angka pembukuan sebelum vs sesudah update.
- Uji minimal pada salinan aplikasi: pasang paket, bandingkan total penerimaan,
  pengeluaran, saldo kas/bank, jumlah transaksi, pajak, dan laporan.

### 4.7 Isi manifest paket
`manifest.json` di akar ZIP memuat: `format`, `aplikasi` (`bos-pkpps`), `versi`,
`versi_minimum`, `tanggal_rilis`, `changelog`, `skema_db`, daftar `file`
(`path`, `sha256`, `ukuran`), dan `checksum_isi`. Berkas yang tidak terdaftar di
manifest akan membuat paket ditolak.

### 4.8 Pembaruan manual darurat (bila menu tidak bisa dipakai)
1. Cadangkan database lebih dulu: menu **Data & Cadangan → Buat cadangan sekarang**
   lalu **Unduh cadangan terbaru**.
2. Tutup aplikasi.
3. Ekstrak isi paket `.zip` ke folder aplikasi, **kecuali** folder `data/`, `runtime/`,
   dan berkas pribadi.
4. Jalankan `jalankan.bat`. Migrasi struktur database dijalankan otomatis oleh
   `store.init_db()` saat aplikasi mulai.
5. Periksa data di menu **Data & Cadangan** dan **Laporan & Cetak**.

**Catatan**: `migrate.py` hanya dipakai untuk impor awal dari file Excel `.xlsm`,
bukan untuk pembaruan biasa.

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
