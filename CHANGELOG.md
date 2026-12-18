# Changelog

Semua perubahan signifikan pada aplikasi **BOS PKPPS** dicatat di file ini. Format mengikuti [Semantic Versioning](https://semver.org/lang/id/).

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

---

## [1.5.0] — 2026-12-18

### Panel Kesiapan LPJ
- **Ringkasan kesiapan administratif LPJ** — panel baru di dasbor menampilkan
  persentase kelengkapan dokumen per semester (Semester I Jan–Jun, Semester II
  Jul–Des) atau satu tahun penuh, jumlah transaksi lengkap/perlu dilengkapi,
  daftar transaksi yang kurang dokumen (dapat diklik untuk membuka transaksi),
  pajak terutang, dan saldo kas/bank.
- **Aturan dokumen per jenis transaksi** — satu sumber aturan di `store.py`
  (`dokumen_wajib_transaksi`): belanja barang (kuitansi, faktur/nota, rincian
  barang); honor (kuitansi, penanda honorarium, daftar penerima); perjalanan
  (kuitansi, surat tugas + nomor, daftar penerima surat tugas, foto);
  SK panitia (kuitansi, SK + susunan panitia, foto); pajak (jenis pajak,
  nomor SSPD/NTPN). Dokumen tidak diwajibkan untuk semua jenis transaksi.
- **Tenggat LPJ per semester** — dapat diisi atau dikosongkan dari panel dan
  disimpan di tabel `meta` (`tenggat_lpj_<tahun>_<semester>`); bila kosong,
  status ditampilkan "Tenggat belum diatur" tanpa membuat tenggat bawaan.
  Jumlah hari menuju tenggat ditampilkan dengan warna status.
- **Audit log** — penyimpanan tenggat tercatat di audit log; perubahan data
  tetap melalui backup otomatis yang sudah ada.
- **Caveat** — panel adalah alat bantu administratif, bukan penilaian resmi;
  transaksi tidak dikunci dan laporan cetak tidak berubah.
- **API** — `GET /api/ringkasan` menyertakan `kesiapan_lpj`; endpoint
  `POST /api/lpj/tenggat` menyimpan tenggat dengan validasi tanggal ISO dan
  guard tulis yang sama dengan endpoint lain.

### Pengujian
- **12 tes baru kesiapan LPJ** — lengkap/kurang per jenis transaksi,
  filter semester, tenggat kosong/terisi/invalid, audit log, pajak terutang
  dan saldo, serta aturan dokumen pajak. Seluruh **50 tes aplikasi + 11 tes
  pembaruan** lulus.
- Skema database tetap 3; tidak ada perubahan perhitungan pembukuan, format
  laporan cetak, atau data transaksi lama.

---

## [1.4.0] — 2026-12-17

### Kesehatan Data & Backup Terjadwal
- **Snapshot terjadwal** — aplikasi membuat snapshot database ke
  `data/backup/terjadwal/` dengan interval default 3 hari (dapat diubah 1–30 hari
  dari menu **Data & Cadangan**, disimpan di tabel `meta`). Pemeriksaan jadwal
  berjalan saat aplikasi mulai dan saat halaman cadangan dibuka, tanpa thread latar
  belakang; snapshot hanya dibuat bila jatuh tempo. Retensi 10 snapshot terakhir.
- **Pemeriksaan integritas** — setiap snapshot diverifikasi dengan
  `PRAGMA integrity_check`; daftar cadangan menampilkan status integritas, waktu,
  ukuran, dan jumlah tanpa membaca ulang semua arsip setiap render. Tombol
  **Periksa** menjalankan verifikasi untuk snapshot terpilih.
- **Pemulihan aman** — snapshot rusak ditolak sebelum database aktif ditimpa.
  Salinan sementara diverifikasi lebih dulu; cadangan pengaman `sebelum-pulih`
  dibuat sebelum pemulihan, dan kegagalan penulisan mengembalikan database aktif.
  Setiap backup/pemulihan tercatat di audit log.
- **Validasi nama ketat** — `terjadwal/<nama>.db` dan nama lama di `data/backup/`
  diterima; path traversal, path absolut, dan nama di luar pola ditolak.
- Backup lokal tetap bukan pengganti salinan di media lain; unduhan manual tetap
  tersedia dan tidak ada unggah/sinkronisasi otomatis ke cloud.

---

## [1.3.0] — 2026-12-17

### Keamanan Data & Pindah dari Folder Cloud
- **Deteksi folder sinkronisasi** — aplikasi memeriksa apakah folder program,
  data, atau cadangan berada di segmen folder OneDrive, Google Drive, MEGA,
  atau Dropbox (pencocokan nama segmen path, bukan potongan kata).
- **Peringatan di aplikasi** — banner informatif muncul saat folder terdeteksi
  berada di folder sinkron, lengkap dengan saran lokasi lokal dan tombol
  **Pindah Data ke Lokasi Lokal**. Banner tidak ditampilkan di halaman cetak.
- **Pindah data aman** — data dan database disalin ke folder lokal tujuan
  memakai SQLite backup API (aman untuk WAL), diverifikasi dengan
  `PRAGMA integrity_check`, dan sumber tidak dihapus. Penulisan baru ditolak
  sementara menggunakan kunci tulis yang sama dengan pembaruan aplikasi.
- Pemindahan otomatis mencakup folder `data/`; folder program disalin manual
  setelah aplikasi ditutup agar aman dari berkas yang terkunci di Windows.

---

## [1.2.6] — 2026-12-16

### Keamanan
- **Validasi asal/tujuan dana** — server menolak nilai asal/tujuan transaksi
  yang tidak dikenal sehingga hanya kombinasi transaksi sah yang dapat
  disimpan.
- **Ekspor Excel aman dari formula** — teks pengguna yang diawali `=` ditulis
  sebagai teks biasa, bukan rumus.
- **Catatan keamanan paket pembaruan** — panduan menegaskan checksum hanya
  mendeteksi kerusakan/perubahan tak sengaja; paket harus diperoleh dari
  sumber tepercaya.

---

## [1.2.5] — 2026-12-14

### Laporan Faktur / Nota
- Tabel faktur saat cetak memakai label **Kuantitas** (dahulu “Banyaknya”) dan
  kolom **Jumlah** hasil hitung otomatis dipindahkan sebelum kolom **Aset**;
  total tidak lagi diketik manual.
- Penyelarasan header dan tata letak tabel faktur agar rapi saat dicetak atau
  disimpan sebagai PDF.

### Lainnya
- Indeks database pada tabel anak (`faktur_item`, `honor_penerima`,
  `surat_tugas_penerima`, `transaksi_lampiran`, `aset`) untuk mempercepat
  pencarian detail per transaksi.

---

## [1.2.4] — 2026-12-12

### Pajak
- **Setor pajak tanpa nomor bukti** — transaksi setor pajak tidak lagi diberi
  nomor bukti otomatis, mengikuti BKU dan Buku Pembantu Pajak resmi. Nomor tetap
  dapat diisi manual bila diperlukan.
- **Nomor pajak lama dikosongkan** — saat pembaruan, nomor bukti transaksi pajak
  lama dibersihkan satu kali; isian manual sesudahnya tidak ikut terhapus.
- **Buku Pembantu Pajak** — kolom No. Bukti tetap ada, tetapi nomor transaksi
  tidak lagi dicetak; lebar kolom Pengeluaran/Kredit dan Saldo diseimbangkan.

### Laporan Buku Kas Umum
- **Tanpa kolom Kegiatan** — BKU kini 8 kolom: Tanggal, Kode, Kode Rekening,
  No. Bukti, Uraian Transaksi, Pemasukan, Pengeluaran, Saldo.
- **Kode Rekening lebih ringkas** — lebar kolom dipersempit agar tabel lebih
  proporsional, tanpa mengubah isi.

### Transaksi
- **Pilihan rekanan lebih jelas** — popup nama toko pada Rincian Faktur kini
  menampilkan nama toko diikuti jenis dan penanda PKP.

### Kompatibilitas Paket
- Versi minimum paket tetap 1.1.0; skema database tetap 3.

### Pengujian
- **27 tes aplikasi + 11 tes pembaruan** — seluruhnya lulus.

---

## [1.2.3] — 2026-12-12

### Laporan Daftar Penerima
- **Baris Jumlah tanpa kolom Jumlah Satuan & Pajak** — penjumlahan kolom
  "Jumlah Satuan (Rp)" dan "Pajak/PPh" dihilangkan; sel label digabung
  (`colspan` 7, merge cell seperti Excel) menaungi kedua kolom tersebut,
  sehingga total "Jumlah (Rp)" dan "Jumlah Terima (Rp)" tetap sejajar pada
  kolomnya masing-masing dan tidak terdorong keluar tabel.
- Perhitungan per baris penerima, struktur data, dan format laporan lain
  tidak berubah.

### Kompatibilitas Paket
- Versi minimum paket tetap 1.1.0; skema database tetap 3.

### Pengujian
- **24 tes aplikasi + 11 tes pembaruan** — seluruhnya lulus.

---

## [1.2.2] — 2026-12-12

### Tabel Honor Transaksi
- **Harga satuan otomatis** — form honor kini mengisi **Vol** dan **Harga Satuan**;
  kolom **Jumlah** (= Vol × Harga Satuan) dan **Jumlah Total** (= Jumlah − Potongan)
  terhitung otomatis, tanpa perlu menghitung bruto secara manual.
- **Kolom database `harga_satuan`** — harga satuan penerima honor kini tersimpan
  (skema database naik ke 3); data lama di-backfill otomatis dari `bruto/volume`
  dan nilai bruto lama tidak berubah.
- **Header rapi dan sejajar** — teks header boleh wrap dua baris (Harga Satuan,
  Jumlah Total) tanpa terpotong/overflow, semua header sejajar vertikal, dan class
  kolom Jumlah/Jumlah Total disamakan dengan kolom angka lainnya (rata kanan,
  tabular-nums, tebal pada Jumlah).

### Kompatibilitas Paket
- Versi minimum paket tetap 1.1.0; paket ini menandai skema database 3 sehingga
  hanya dapat dipasang pada aplikasi yang mendukung skema tersebut.

### Pengujian
- **24 tes aplikasi + 11 tes pembaruan** — seluruhnya lulus, termasuk tes migrasi
  skema 3 dan pembulatan uang payload lama tanpa harga satuan.

---

## [1.2.1] — 2026-12-08

### Sistem Rilis
- **Folder `release/`** — paket pembaruan resmi kini disimpan di `release/`
  dengan nama `Update_BOS_PKPPS_v<versi>.zip` dan berkas `.sha256` pendamping.
- **Paket lama tidak ditimpa** — pembuat paket menolak menimpa versi yang sudah ada;
  opsi `--timpa` hanya untuk rebuild versi yang sama saat pengujian.
- **Audit formal** — laporan audit arsitektur dan perlindungan data tersedia di
  `docs/AUDIT_SISTEM_PEMBARUAN.md` dan ikut dalam paket.
- **Dokumentasi rilis** — README, panduan pemasangan, dan `release/README.md`
  diperbarui untuk folder serta penamaan baru.

### Pengujian
- **11 tes pembaruan** — ditambah tes validasi pembukuan yang membandingkan total
  penerimaan, pengeluaran, saldo kas/bank, jumlah transaksi, pajak, laporan, dan
  lampiran sebelum vs sesudah update.
- **Validasi offline** — pemasangan tetap berjalan tanpa internet karena seluruh
  proses memakai berkas lokal dan server `127.0.0.1`.

### Catatan
- Tidak ada perubahan logika bisnis, rumus pembukuan, atau struktur data transaksi.
- Skema database tetap 2; versi minimum paket tetap 1.1.0.

---

## [1.2.0] — 2026-12-08

### Sistem Pembaruan Aplikasi
- **Menu baru** — **Pengaturan → Pembaruan Aplikasi** menampilkan versi terpasang,
  pemilihan paket, hasil validasi, ringkasan perubahan, progres, dan riwayat pembaruan.
- **Paket ZIP + manifest** — `manifest.json` memuat versi, versi minimum, tanggal rilis,
  changelog, skema database, daftar berkas + SHA-256, dan checksum isi manifest.
  Berkas di luar daftar, path berbahaya, checksum salah, atau paket tidak lengkap ditolak.
- **Validasi sebelum eksekusi** — versi tujuan wajib lebih baru, versi minimum dan skema
  database diperiksa; isi paket tidak dijalankan sebelum lolos validasi.
- **Updater proses terpisah** — `updater.py` menunggu server berhenti, mencadangkan
  berkas program, memasang berkas secara atomik, menjalankan migrasi, menjalankan
  aplikasi baru, lalu memeriksa `/api/kesehatan`.
- **Rollback otomatis** — bila pemasangan, migrasi, atau pemeriksaan kesehatan gagal,
  berkas program dan database dikembalikan ke kondisi sebelum update.
- **Perlindungan data** — folder `data/` tidak pernah disertakan dalam paket; cadangan
  database `sebelum-update-…` dan cadangan program `program-sebelum-update-…` disimpan
  di `data/backup/` dan tidak dihapus otomatis setelah update berhasil.
- **Riwayat pembaruan** — tabel `riwayat_update` mencatat versi asal/tujuan, status
  (`proses`, `berhasil`, `rollback`, `gagal`), pesan, dan lokasi cadangan.
- **Pemulihan otomatis** — bila jendela updater terhenti mendadak, `jalankan.bat`
  menjalankan `pulihkan_update.py` untuk memeriksa job yang belum selesai dan
  mengembalikan berkas program + database sebelum aplikasi dimulai.
- **Pembuat paket** — `buat_paket_update.py` menghasilkan `dist/paket-bos-<versi>.zip`
  beserta berkas `.sha256`, dengan changelog otomatis dari `CHANGELOG.md`.
- **Sumber versi tunggal** — `versi.py` dipakai server, pembuat paket, dan updater.

### Perbaikan
- Menghapus implementasi update lama yang mengekstrak berkas sembarang, memakai
  `btoa` secara salah, dan memanggil `pulihkan_db(None)` saat gagal.
- Memperbaiki `jalankanDiagnostik` yang terdefinisi ganda dan tombol
  **Paket Pindah Komputer** yang memanggil fungsi tidak ada.
- Tab **Update Aplikasi** lama di Data & Cadangan dihapus agar tidak duplikasi.

### Pengujian
- **10 tes pembaruan** (`test_update.py`) mencakup skenario A–F: update normal,
  update tanpa perubahan database, migrasi database, paket rusak/diubah, kegagalan
  pemasangan + rollback, penolakan versi lama/versi minimum/skema lama, serta
  pemulihan otomatis saat updater terhenti di tengah pemasangan.
- **Uji end-to-end** di instalasi salinan: update 1.2.0 → 1.2.1 berhasil, data
  pengguna tetap utuh, cadangan database & program dibuat, lalu paket rusak
  menyebabkan rollback ke 1.2.1 dengan riwayat `rollback`.
- Seluruh **24 tes regresi** lama tetap lulus.

### Catatan
- Tidak ada perubahan perhitungan pembukuan, format laporan, atau data transaksi.
- Skema database bertambah satu tabel (`riwayat_update`), tanpa mengubah tabel lama.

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
