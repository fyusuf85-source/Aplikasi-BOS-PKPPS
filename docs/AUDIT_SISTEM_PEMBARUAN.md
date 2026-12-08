# Audit Sistem Pembaruan Aplikasi BOS PKPPS

**Tanggal audit:** 2026-12-08  
**Branch audit:** `feature/bos-pkpps-update-system`  
**Versi aplikasi:** 1.2.1  
**Skema database:** 2

---

## 1. Ringkasan eksekutif

Aplikasi BOS PKPPS adalah aplikasi web lokal untuk Windows yang menyimpan seluruh
data pembukuan pada database SQLite di folder `data/`. Aplikasi tidak memakai
framework web eksternal, tidak membutuhkan server internet, dan dijalankan dengan
Python portabel dari folder `runtime/`.

Sistem pembaruan sudah tersedia sejak versi 1.2.0 dan telah diuji. Audit ini
memastikan mekanisme tersebut sesuai dengan kebutuhan: paket ZIP offline, manifest
dan checksum, validasi sebelum pemasangan, cadangan database/program, migrasi
terkontrol, rollback, riwayat pembaruan, serta perlindungan data pengguna.

Tidak ada fitur bisnis, rumus pembukuan, atau struktur data transaksi yang diubah
oleh pekerjaan penyelarasan ini.

---

## 2. Teknologi dan arsitektur aplikasi

| Aspek | Fakta audit |
|---|---|
| Bahasa | Python 3.11+ (runtime portabel disertakan) |
| Server | `http.server.ThreadingHTTPServer` dari pustaka standar Python |
| Database | SQLite, mode WAL, file `data/bos.db` |
| Tampilan | HTML, CSS, JavaScript tanpa framework (`static/`) |
| Laporan | Template HTML siap cetak (`reports.py`) |
| Ekspor | Excel `.xlsx` melalui `openpyxl` (`excel_export.py`) |
| Peluncur | `jalankan.bat`, `hentikan.bat` |
| Platform | Windows, satu komputer, akses `127.0.0.1` |
| Internet | Tidak diperlukan untuk operasi maupun pembaruan |
| Versi | `versi.py` sebagai sumber tunggal |

Alur aplikasi:

```
jalankan.bat
  → pulihkan_update.py (pemulihan job terhenti)
  → app.py (server lokal)
      → static/index.html + app.js (antarmuka)
      → store.py (SQLite, aturan hitung, migrasi)
      → reports.py / excel_export.py (keluaran)
      → data/bos.db (data pengguna)
```

---

## 3. Lokasi data dan dokumen

| Data | Lokasi | Termasuk paket update? |
|---|---|---|
| Database transaksi, saldo, pajak, pengaturan | `data/bos.db` | **Tidak** |
| Lampiran bukti transaksi (foto/PDF/skan) | tabel `transaksi_lampiran` di `data/bos.db` | **Tidak** |
| Berkas pendukung hasil ekspor | `data/ekspor/` | **Tidak** |
| Cadangan database/program | `data/backup/` | **Tidak** |
| Staging, job, log pembaruan | `data/update/` | **Tidak** |
| Program, tampilan, dokumen | akar proyek + `static/` | Ya, sesuai whitelist |
| Runtime Python | `runtime/` | **Tidak** |

Karena lampiran disimpan di dalam database, cadangan database sebelum pembaruan
otomatis mencakup dokumen pendukung transaksi.

---

## 4. Mekanisme backup, migrasi, dan versi yang sudah ada

### Backup
- `store.backup_db()` memakai API backup SQLite, bukan menyalin file database yang
  sedang terbuka.
- Cadangan otomatis dibuat sebelum operasi yang mengubah data.
- Sebelum pembaruan, dibuat:
  - `data/backup/sebelum-update-YYYYMMDD-HHMMSS.db`
  - `data/backup/program-sebelum-update-<versi>-YYYYMMDD-HHMMSS.zip`
- Cadangan sebelum update tidak dihapus otomatis setelah pembaruan berhasil.

### Migrasi
- `store.init_db()` membuat tabel yang belum ada dan menjalankan migrasi skema.
- `store.SKEMA_SAAT_INI = 2`; migrasi skema 2 menormalisasi nilai uang menjadi
  rupiah bulat dan mencatat aktivitas ke audit trail.
- Migrasi berjalan setelah berkas program baru terpasang dan sebelum health check.
- Jika migrasi gagal, updater melakukan rollback berkas dan database.

### Versi
- Nomor versi hanya ditulis di `versi.py`.
- Server, pembuat paket, dan updater membaca versi yang sama.
- Riwayat pembaruan disimpan di tabel `riwayat_update`.

---

## 5. Mekanisme pembaruan yang dipilih

Paket pembaruan adalah **ZIP full program**, bukan sekumpulan file yang berubah.
Dengan cara ini hasil pemasangan selalu konsisten dengan versi yang dirilis.

```
release/Update_BOS_PKPPS_v<versi>.zip
  ├─ manifest.json
  ├─ app.py, store.py, reports.py, ...
  └─ static/...
```

`manifest.json` memuat:

- format dan nama aplikasi;
- versi paket dan versi minimum aplikasi;
- tanggal rilis dan changelog;
- skema database yang dibutuhkan;
- daftar berkas + ukuran + SHA-256;
- checksum isi manifest.

Validasi menolak:

- ZIP rusak atau manifest tidak lengkap;
- checksum berkas/manifest tidak cocok;
- path traversal atau berkas di luar whitelist;
- versi paket tidak lebih baru dari versi terpasang;
- versi aplikasi di bawah versi minimum;
- skema database paket lebih lama.

Urutan pemasangan:

1. Validasi paket dan kompatibilitas.
2. Staging ekstrak aman (belum dieksekusi).
3. Cek ruang penyimpanan.
4. Kunci penulisan data; pastikan tidak ada penyimpanan aktif.
5. Cadangkan database.
6. Buat job dan jalankan `updater.py` sebagai proses terpisah.
7. Hentikan server utama.
8. Cadangkan berkas program lama.
9. Pasang berkas baru secara atomik.
10. Jalankan migrasi database bila perlu.
11. Jalankan aplikasi baru.
12. Health check `/api/kesehatan`.
13. Catat hasil ke riwayat; rollback bila ada kegagalan.

---

## 6. Gap audit terhadap kebutuhan pengembangan

| Kebutuhan | Status sebelum penyelarasan | Tindakan |
|---|---|---|
| Branch khusus | Ada, nama berbeda | Branch baru `feature/bos-pkpps-update-system` |
| Paket di folder `release/` | Masih `dist/` | Default keluaran diubah ke `release/` |
| Nama paket resmi | `paket-bos-<versi>.zip` | `Update_BOS_PKPPS_v<versi>.zip` |
| Paket lama tidak ditimpa | Belum dicegah | Builder menolak overwrite; `--timpa` eksplisit untuk pengujian |
| Audit formal | Belum ada dokumen | Dokumen ini |
| Validasi pembukuan sebelum/sesudah | Belum ada tes khusus | Tes snapshot pembukuan ditambahkan |
| Uji offline | Secara desain offline, belum dinyatakan eksplisit | Diuji dan didokumentasikan |
| Dokumentasi `release/` | Masih menyebut `dist/` | README, panduan, changelog diperbarui |

---

## 7. Perlindungan data dan rollback

- Paket tidak pernah memuat `data/`, `runtime/`, `dist/`, `release/`, atau file
  pengguna.
- Database tidak diganti dengan database kosong.
- Migrasi tidak menghapus transaksi; nilai dinormalisasi tanpa membangun ulang tabel.
- Rollback mengembalikan berkas program dan database ke kondisi sebelum pembaruan.
- Bila updater terhenti mendadak, `pulihkan_update.py` memeriksa job yang belum
  selesai saat `jalankan.bat` berikutnya.
- Riwayat pembaruan mencatat status `proses`, `berhasil`, `rollback`, atau `gagal`.

---

## 8. Risiko dan mitigasi

| Risiko | Mitigasi |
|---|---|
| Paket rusak/dimanipulasi | Manifest + SHA-256 per berkas + checksum manifest |
| Versi tidak kompatibel | Cek versi tujuan, versi minimum, dan skema database |
| Data hilang saat update | Database tidak disertakan paket; backup wajib sebelum pasang |
| Server masih menulis saat update | Kunci penulisan + tolak bila ada penyimpanan aktif |
| File program terkunci di Windows | Updater berjalan di proses terpisah dan menunggu server berhenti |
| Listrik mati saat update | Job + cadangan rollback + pemulihan otomatis saat startup |
| Aplikasi baru gagal sehat | Health check; rollback berkas + database |
| Paket lama tertimpa | Builder menolak overwrite tanpa `--timpa` |

---

## 9. Bukti pengujian

- `test_bos.py`: 24 tes regresi lulus.
- `test_update.py`: 11 tes pembaruan lulus (skenario A–F, riwayat, pemulihan,
  manifest diubah, dan validasi pembukuan sebelum vs sesudah update).
- Uji end-to-end final: 1.2.0 → 1.2.1 memakai paket resmi berhasil; total
  penerimaan, pengeluaran, saldo kas/bank, jumlah transaksi, pajak, laporan, dan
  lampiran identik; cadangan database/program dibuat. Paket 1.2.2 rusak
  menyebabkan rollback ke 1.2.1 dengan riwayat `rollback`, dan pembukuan tetap
  identik.
- Uji UI: validasi paket, penerapan, pemuatan ulang otomatis, dan riwayat berhasil.
- Validasi paket final: 24 berkas, tidak ada `data/`, `runtime/`, `dist/`,
  `release/`, atau `*.db`; checksum manifest dan checksum berkas cocok.
- Paket 1.2.0 lama dipertahankan di `release/` dan tidak ditimpa.

---

## 10. Kesimpulan

Mekanisme pembaruan yang ada sudah memenuhi kebutuhan utama. Penyelarasan ini
memindahkan paket resmi ke `release/`, memberi nama versi yang jelas, mencegah
penimpaan paket lama, menambah bukti validasi pembukuan, dan melengkapi dokumentasi.
Tidak ada perubahan pada logika bisnis atau perhitungan keuangan.
