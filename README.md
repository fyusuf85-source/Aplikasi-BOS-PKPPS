# Pembukuan BOS PKPPS

**Versi 1.7.0** - lihat [CHANGELOG.md](CHANGELOG.md) untuk riwayat perubahan.

Aplikasi web **offline** untuk pembukuan dan LPJ dana BOS PKPPS: mencatat penerimaan,
belanja, potongan/setor pajak, menyusun laporan, mencetak lampiran SPJ, dan mengekspor
ke Excel.

Dibuat dari hasil bedah `Pembukuan BOS PKPPS 2026.xlsm`, tetapi **tidak pernah mengubah
file Excel aslinya**. Data disimpan di komputer sendiri (SQLite), tanpa internet, tanpa
server luar.

- Pengguna: 1 bendahara, 1 lembaga.
- Bahasa: Indonesia.
- Kebutuhan: Windows. Folder `runtime\` sudah berisi Python portabel + openpyxl,
  jadi aplikasi bisa dipakai **tanpa memasang Python**. Python 3.11+ hanya diperlukan
  bila ingin membuat ulang folder `runtime` di komputer lain.

---

## 1. Menjalankan aplikasi

### Cara biasa (tanpa memasang Python)

1. Klik dua kali **`jalankan.bat`**.
2. Server berjalan di jendela kecil bernama **BOS PKPPS**, lalu browser terbuka
   otomatis di <http://127.0.0.1:8765>.
3. Untuk berhenti: tutup jendela **BOS PKPPS**, atau klik dua kali **`hentikan.bat`**.

Folder `runtime\` (Python portabel + openpyxl) harus ikut tersalin bersama aplikasi.
Dengan folder itu, aplikasi tetap jalan di komputer yang belum pernah memasang Python.

### Bila `runtime\` belum ada

Di komputer yang memiliki Python 3.11+ dan openpyxl, jalankan sekali:

```powershell
powershell -ExecutionPolicy Bypass -File .\buat-runtime.ps1
```

Skrip membuat folder `runtime\` (sekitar 42 MB). Setelah itu `jalankan.bat` memakai
Python portabel tersebut. Bila `runtime\` tidak ada, `jalankan.bat` otomatis mencari
Python yang terpasang di komputer.

Cara lain (lewat Command Prompt, di folder ini):

```bat
python app.py                  :: buka browser otomatis
python app.py --no-buka        :: tanpa membuka browser
set BOS_PORT=9000 && python app.py
```

Kalau aplikasi dijalankan dua kali, yang kedua tidak error: ia hanya membuka browser
ke aplikasi yang sudah berjalan.

> Data tersimpan di `data\bos.db`. Jangan menghapus folder `data`.
> Aplikasi hanya bisa diakses dari komputer ini (127.0.0.1), bukan dari jaringan.

### Pembaruan aplikasi (versi baru)

Sejak versi **1.2.0**, pembaruan dipasang dari dalam aplikasi:

1. Buka **Pengaturan → Pembaruan Aplikasi**.
2. Pilih berkas `Update_BOS_PKPPS_v<versi>.zip`, klik **Periksa Paket**.
3. Setelah valid, klik **Terapkan Pembaruan** dan konfirmasi.
4. Jendela **PEMBARUAN APLIKASI** akan menampilkan progres. Jangan ditutup sampai
   tertulis **SELESAI**; browser memuat ulang otomatis setelah aplikasi baru siap.

Paket divalidasi (manifest, checksum SHA-256, versi, skema database). Database
dicadangkan lebih dulu, berkas program lama dicadangkan, lalu bila ada kegagalan
sistem melakukan **rollback** otomatis. Folder `data\` tidak pernah ikut diganti,
sehingga transaksi, lampiran, dan pengaturan tetap utuh. Riwayat pembaruan tersedia
di halaman yang sama.

Untuk membuat paket (pengelola aplikasi):

```bat
runtime\python.exe buat_paket_update.py
```

Hasilnya `release\Update_BOS_PKPPS_v<versi>.zip` + `.sha256`. Paket lama tidak
ditimpa; untuk membangun ulang versi yang sama saat pengujian gunakan `--timpa`.
Rincian lengkap ada di [PANDUAN_PEMASANGAN_DAN_UPDATE.md](PANDUAN_PEMASANGAN_DAN_UPDATE.md)
bagian 4 dan [release/README.md](release/README.md).

---

## 2. Mengisi data dari Excel lama (migrasi)

Database yang disertakan sudah berisi hasil migrasi file asli. Untuk mengimpor ulang
atau memindahkan data ke komputer lain:

```bat
python migrate.py "D:\MEGA\ADMINISTRASI\BOS PKPPS\LPJ BOS PKPPS\Pembukuan BOS PKPPS 2026.xlsm"
python migrate.py "path\Pembukuan BOS PKPPS 2026.xlsm" --reset
```

- Tanpa `--reset`: menambah/menimpa data hasil impor, transaksi lama tetap ada.
- Dengan `--reset`: mengosongkan database lebih dulu, lalu impor bersih.
- File Excel hanya **dibaca**. Boleh tetap terbuka di Excel saat migrasi.
- Nomor bukti asli (BPU01…BPU27) dipertahankan. Transaksi baru lanjut ke **BPU28**.

Hasil migrasi yang sudah diverifikasi terhadap file asli:

| Pos | Nilai |
|---|---|
| Kode rekening | 115 (54 baris pagu) |
| Total pagu | Rp 50.715.000 |
| Transaksi | 31 baris |
| Realisasi belanja | Rp 14.581.000 |
| Dana diterima | Rp 33.810.000 |
| Saldo kas | Rp 2.324.000 |
| Saldo bank | Rp 16.905.000 |
| Pajak dipotong / disetor / terutang | Rp 172.750 / Rp 172.750 / Rp 0 |

---

## 3. Alur kerja bendahara

Urutan yang disarankan:

1. **Identitas Lembaga** — lengkapi nama, jenjang, NPSN/NSM, alamat, kepala, bendahara,
   rekening bank, NPWP, yayasan/komite, satker/PPK, serta verifikator dan pengawas.
   Form dibagi jadi tiga slide/tab: **Identitas Lembaga**, **Data Rekening & LPJ**, dan
   **Verifikator & Pengawas**. Gunakan tombol **Sebelumnya/Berikutnya** untuk berpindah;
   tombol **Simpan semua** menyimpan field dari ketiga slide sekaligus.
   Unggah **logo** (PNG/JPG) di slide pertama, bagian *Logo Kop Surat*: gambar diperkecil otomatis
   (maks. 320 px) dan disimpan di database sebagai cadangan. Saat ini **semua laporan
   dicetak tanpa kop surat**; bagian atas dokumen memakai blok identitas ringkas.
2. **Tahap & Sumber Dana** — tambah/hapus tahap sesuka kebutuhan. Tidak dibatasi 3;
   jumlah tahap bebas.
3. **Anggaran & Realisasi** — pilih tahap, isi pagu tiap rekening, simpan. Pagu bisa
   disalin dari tahap lain dengan satu tombol. Panel **Sisa Anggaran per Tahap** menampilkan
   sisa yang belum terserap dan tombol **Lanjutkan →** untuk memindahkannya ke tahap berikutnya.
4. **Transaksi** — catat penerimaan, tarik tunai, belanja, dan setor pajak.
5. **Dashboard** — cek saldo kas/bank, realisasi, sisa pagu per tahap, dan pajak terutang.
   Tahap yang masih bersisa juga muncul di panel **Perlu Perhatian**.
6. **Laporan & Cetak** — cetak LPJ dan lampiran SPJ, lalu ekspor Excel bila perlu.

Halaman **Kode Rekening** memakai pola tampilan yang sama dengan Laporan & Cetak: header ringkas,
kartu statistik, panel filter, dan tiga tab — **Daftar Rekening**, **Ringkasan Komponen**, dan
**Panduan Kode**. Filter **pencarian, jenis, komponen, level** dipakai bersama oleh daftar, tombol
**Salin kode**, dan **Ekspor CSV**. Klik kartu pada tab Ringkasan Komponen untuk langsung memfilter
daftar. Impor massal tersedia di tab Panduan Kode dengan format `kode | nama` per baris.

### Mencatat penerimaan dana

- `Dari = Pemerintah`, `Ke = Bank` → dana masuk rekening.
- `Dari = Bank`, `Ke = Kas` → tarik tunai untuk belanja.
- `Dari = Kas`, `Ke = Bank` → setor tunai kembali ke bank.

### Mencatat belanja

- `Ke = Belanja`, pilih **Kode Rekening** dan **Tahap**.
- **Nilai** diisi harga **bruto** (sebelum pajak).
- Bila bendahara memotong pajak: pilih `Arah Pajak = Potong`, isi **Jenis Pajak** dan
  **Potongan Pajak**. Uang yang keluar = nilai − potongan; realisasi tetap nilai bruto.
- **Rincian Faktur** diisi barang/nota toko (nama, qty, satuan, harga). Total faktur
  otomatis mengisi nilai bila nilai masih kosong. Isi juga **No. Faktur / Nota**,
  **Alamat Toko**, dan **Telepon Toko**; data ini dipakai pada cetakan faktur.
- **Daftar Penerima Honor** untuk honorarium (nama, jabatan, **volume**, **satuan**,
  bruto, potongan, neto per orang). Nilai satuan (@) dihitung otomatis dari
  bruto ÷ volume.
  Pilih **Potongan pajak** pada daftar honor — Tanpa potongan, PPh 21 5%,
  PPh 23 2%, PPh 4(2) 10%, PPN 11%, atau *Manual*. Potongan tiap baris
  dan potongan transaksi dihitung otomatis; arah pajak disetel ke **Potong**.
- Centang kelengkapan SPJ: kuitansi, faktur/nota, daftar honor, foto.

### Mencatat setor pajak

- `Ke = Pajak`, arah otomatis `Setor`, isi **Nomor SSPD / Bukti Setor**.
- Tidak perlu memilih kode rekening.
- Dashboard akan menunjukkan pajak terutang menjadi 0 setelah semua disetor.

### Melanjutkan sisa anggaran ke tahap berikutnya

- Sisa dihitung **per kode rekening**: `pagu − realisasi` pada tahap asal. Hanya sisa
  positif yang dipindahkan.
- Buka **Dashboard** → **Realisasi per Tahap** atau menu **Anggaran & Realisasi** →
  panel **Sisa Anggaran per Tahap**, lalu klik **Lanjutkan →**.
- Sebelum menyetujui, aplikasi menampilkan rincian per rekening, angka pagu tahap
  tujuan **sebelum → sesudah**, dan kolom **Rekening tujuan** serta **Jumlah dipindah**
  yang bisa diubah. Total alokasi **wajib sama persis** dengan total sisa; tombol
  disetujui hanya aktif bila syarat ini terpenuhi.
- Jalan pintas: pilih rekening pada **Semua ke rekening** lalu **Terapkan** untuk
  mengalokasikan seluruh baris ke satu rekening. **Isi sisa semula** mengembalikan
  jumlah tiap baris ke nilai sisa awal. Sumber dana tiap baris tetap mengikuti asalnya.
- Pagu rekening tujuan yang sudah ada **ditambah**, bukan ditimpa.
- Sisa di tahap asal **tetap ditampilkan** sebagai catatan historis LPJ. Yang berubah
  adalah pagu tahap tujuan dan riwayat; jangan mengklik tombol dua kali karena setiap
  klik menambahkan sisa yang sedang berlaku.
- Setiap pemindahan dicatat di **Data & Cadangan → Riwayat Perubahan** beserta nama
  tahap, jumlah, jumlah baris, dan daftar rekening tujuan.
- Tombol **Salin dari tahap…** yang lama tetap ada, tetapi berbeda: ia menyalin **pagu
  penuh** dan menimpa pagu yang ada. Gunakan **Lanjutkan →** untuk memindahkan sisa.

### Aturan penting

- Jangan membuat baris “terima potongan”. Potongan cukup dicatat pada baris belanja.
- Pajak dipotong dan pajak disetor adalah dua baris terpisah.
- Arah pajak: **Potong** (dipotong dari pembayaran rekanan/honor), **Pungut**
  (memungut PPN), **Setor** (menyetor ke kas negara).
- Tarif yang biasa dipakai: PPN 11%/12%, PPh 21 5%, PPh 23 2%,
  PPh 4(2) 10%. Isian tetap manual agar fleksibel.
- Nomor bukti otomatis: Belanja/Pajak = `BPU`, Bank = `BBU`, Kas = `BKM`.
  Bisa diubah manual kapan saja.
- Aplikasi memberi peringatan bila: melebihi pagu, rekening belum punya pagu, saldo
  kas/bank tidak cukup, nomor bukti ganda di tanggal yang sama, atau data pajak
  belum lengkap. Peringatan tidak memblokir penyimpanan (selain kesalahan wajib).

---

## 4. Laporan dan lampiran SPJ

Semua format mengikuti **Aplikasi LPJ BOS v 1.26.xlsm** (hanya formatnya; file aslinya
tidak diubah).

Menu **Laporan & Cetak** punya filter **bulan, semester, tahap, tanggal laporan**, serta
rentang tanggal dan transaksi. Parameter tetap berada di atas tab dan berlaku untuk
semua dokumen. Dokumen dibagi menjadi tiga slide/tab: **Buku Pembukuan**, **Lampiran
SPJ**, dan **Dokumen LPJ**; gunakan tombol **Sebelumnya/Berikutnya** atau klik tab.
Laporan terbuka di tab baru;
gunakan **Cetak / Simpan PDF** (pilih “Simpan sebagai PDF” pada dialog cetak). Pratinjau
menampilkan halaman A4 yang rapi di layar; toolbar dan bayangan pratinjau otomatis
hilang saat dicetak. Buku kas/pembantu dan RKAM otomatis tercetak **landscape** seperti
berkas aslinya.

| Laporan | Padanan di file LPJ | Kegunaan |
|---|---|---|
| Buku Kas Umum (BKU) | BOS K-2 / REKAP | Seluruh transaksi per bulan, saldo berjalan, **penutup bulanan** dan tanda tangan Kepala/Bendahara; urutan kolom **Tanggal, Kode, Kode Rekening, No. Bukti, Kegiatan, Uraian, Pemasukan/Pengeluaran, Saldo** |
| Buku Pembantu Kas | BOS K-4 | Mutasi kas tunai + penutup saldo tunai + tanda tangan |
| Buku Pembantu Bank | BOS K-5 | Mutasi rekening bank (debet/kredit) + penutup saldo bank + tanda tangan |
| Buku Pembantu Pajak | BOS K-3 | Pajak dengan kolom **PPN, PPh 21, PPh 23, PPh 4(2)** dan **SSPD**, lalu **Penerimaan/Debit dan Pengeluaran/Kredit di akhir tabel**, ditutup saldo + tanda tangan |
| Kuitansi | KUITANSI | Bukti penerimaan/pembayaran + terbilang + potongan; judul di bawah nomor bukti, tanda tangan Kepala & Bendahara sejajar |
| Kuitansi Massal | KUITANSI | Semua kuitansi belanja satu periode + halaman muka |
| Faktur / Nota | — | Rincian barang dari transaksi; nama/alamat/telepon toko di kiri, **No. Faktur** dan “Kepada Yth.” di sisi kanan (teks tetap rata kiri) |
| Daftar Penerimaan Honor | — | **Satu halaman per transaksi honor**, lengkap No. Bukti, kode rekening, tahap, kolom pajak, dan tanda tangan (tanpa baris judul bantuan/periode) |
| Checklist Kelengkapan SPJ | VERVAL | Daftar periksa berkas + status otomatis |
| Buku Aset / Inventaris | — | Barang inventaris yang dibeli dengan BOS |
| Rekapitulasi Realisasi | REKAP | Pagu, realisasi, sisa per tahap/komponen/rekening |
| Cover LPJ | KOVER | Halaman muka (NPSN, NSM, rekening, NPWP) |
| SPTB | BOS-09 | Surat Pernyataan Tanggung Jawab Belanja |
| LPJ | BOS-10 | Laporan naratif penggunaan dana (tanpa kop dan tanpa materai) |
| Surat Pengantar | PENGANTAR | Pengantar penyampaian LPJ ke Kemenag |
| Lembar Verifikasi (Verval) | VERVAL | Berkas yang harus diverifikasi |
| RKAM | RKAM_2 | Sumber dana dan penggunaan per komponen |
| Daftar Transaksi | — | Lampiran daftar bukti |

Catatan:

- **Semester** menentukan periode laporan (Januari–Juni / Juli–Desember) dan teks
  “Tahap ke I/II” pada SPTB/LPJ. Bisa diubah manual tanpa mengubah data transaksi.
- **Tanggal laporan** dipakai pada blok tanda tangan semua dokumen.
- Persentase realisasi pada SPTB/LPJ dihitung otomatis dari data (bukan angka tetap
  100%). Bila masih ada sisa dana, LPJ menyebut sisa itu dipertanggungjawabkan pada
  tahap berikutnya, bukan diklaim sudah disetor.
- **Penutup buku bulanan** dicetak di BKU dan Buku Pembantu Kas/Bank/Pajak:
  “Pada hari ini …, Buku Kas Umum ditutup dengan keadaan/posisi sebagai berikut”,
  lalu rincian **Saldo Kas Umum / Saldo Bank / Saldo Kas Tunai / Jumlah**.
- Semua laporan **tidak memakai kop surat**; bagian atas laporan berisi identitas
  ringkas (nama, desa/kecamatan, kabupaten, provinsi,
  NPSN, sumber dana). Setiap laporan diberi **kaki laporan** berisi nama laporan,
  NPSN, dan nama lembaga.
- LPJ BOS-10 **tidak** memakai materai pada tanda tangan Kepala; SPTB tetap memakai
  materai Rp6.000 sesuai contoh resmi.
- Nama tempat pada blok tanda tangan diambil dari isian **Kota / Kecamatan (tanda
  tangan)** di menu *Identitas Lembaga* (bawaan “Sibreh”).
- Nama bantuan menyesuaikan jenjang: **RA** otomatis memakai istilah **BOP**,
  selain itu **BOS**.
- Data verifikator/pengawas, satker, nomor penerimaan/SPPB, dan nomor surat pengantar
  diisi di *Identitas Lembaga*.

### Kesiapan LPJ (dasbor)

Panel **Kesiapan LPJ** di dasbor membantu memeriksa kelengkapan dokumen
administratif sebelum menyusun LPJ. Pilih **tahun** dan **semester** (Semester I
Januari–Juni, Semester II Juli–Desember); pilihan semester juga tersedia di panel.
Panel menampilkan persentase kelengkapan, jumlah transaksi lengkap/perlu dilengkapi,
daftar transaksi yang kurang dokumen (tombol **Buka** langsung membuka transaksi),
pajak terutang, dan saldo kas/bank dari perhitungan yang sama dengan halaman lain.

Dokumen wajib mengikuti jenis transaksi (tidak semua dokumen wajib untuk semua
transaksi):

| Jenis transaksi | Dokumen yang diperiksa |
|---|---|
| Belanja barang | kuitansi, faktur/nota, rincian barang |
| Honor | kuitansi, penanda honorarium, daftar penerima honor |
| Perjalanan / surat tugas | kuitansi, surat tugas + nomor, daftar penerima surat tugas, foto |
| SK / panitia | kuitansi, SK + susunan panitia, foto |
| Setor pajak | jenis pajak, nomor SSPD/NTPN |
| Penerimaan / mutasi dana | tidak ada dokumen wajib |

**Tenggat LPJ per semester** dapat diisi atau dikosongkan dari panel dan disimpan
di tabel `meta`. Bila belum diisi, status ditampilkan **“Tenggat belum diatur”** —
aplikasi tidak membuat tenggat bawaan. Bila diisi, jumlah hari menuju/melewati
tenggat ditampilkan.

Panel ini adalah **alat bantu administratif, bukan penilaian resmi**: transaksi
tidak dikunci, status merah berarti perlu ditinjau, dan laporan cetak tidak
berubah. Penyimpanan tenggat tercatat di audit log dan tetap melalui backup
otomatis seperti perubahan data lain.

### Rekonsiliasi mutasi bank

Menu **Rekonsiliasi Bank** mencocokkan arus bank buku dengan mutasi bank yang
diimpor dari berkas **CSV** atau **Excel (.xlsx)** — maksimal 25 MB dan 5.000
baris mutasi. Berkas `.xls`/`.xlsm` bermakro ditolak; formula tidak dijalankan
dan berkas mentah tidak disimpan (hanya baris mutasi dan pemetaan kolom).

Alur:

1. Klik **Impor Mutasi Bank**, pilih berkas CSV/XLSX, isi nama bank dan saldo
   awal mutasi (opsional), lalu klik **Pratinjau**.
2. Periksa baris header dan petakan kolom **tanggal, deskripsi, debit, kredit**
   (saran otomatis tersedia; kolom debit/kredit boleh terpisah atau salah satu
   saja). Kesalahan baca/tanggal/nominal ditampilkan sebelum simpan.
3. Setelah disimpan, hasil dikelompokkan menjadi **Cocok**, **Ambigu**,
   **Hanya di Buku**, dan **Hanya di Mutasi**. Nilai yang dibandingkan adalah
   arus bank bersih menurut `aliran()` (termasuk dampak PPN/PPh/potongan), bukan
   nilai bruto belanja.
4. Pencocokan otomatis satu-ke-satu memakai tanggal, arah, dan nominal. Bila
   kandidat lebih dari satu, item masuk **Ambigu** dan dapat dipasangkan manual
   (satu baris mutasi hanya untuk satu transaksi; pasangan manual tercatat di
   audit log).
5. Item **Hanya di Buku** atau **Hanya di Mutasi** dapat disetujui lewat
   **Setujui Selisih** dengan alasan wajib. Persetujuan ini **tidak mengubah
   transaksi maupun saldo**; perbaikan data tetap dilakukan lewat menu Transaksi.
6. Tombol **Cetak Laporan** membuka laporan `rekonsiliasi` (filter periode
   tersedia di parameter laporan) berisi ringkasan saldo mutasi — awal, total
   masuk/keluar, akhir — dibandingkan **Saldo bank menurut buku**, serta rincian
   kelompok dan persetujuan selisih.

Tahun anggaran yang sudah ditutup tidak dapat diimpor, dipasangkan manual, atau
disetujui selisihnya; pratinjau tetap dapat dibuka. Setiap penyimpanan memakai
audit log dan backup otomatis yang sudah ada.

---

## 5. Ekspor Excel

Tombol **Ekspor Excel** (menu Laporan atau Data) membuat satu berkas `.xlsx` di
`data\ekspor\`:

1. Ringkasan
2. Buku Kas Umum
3. Buku Pembantu Kas
4. Buku Pembantu Bank
5. Buku Pembantu Pajak
6. Realisasi per Rekening
7. Referensi Rekening
8. Transaksi
9. Aset

Ekspor hanya membaca database; file asli tidak tersentuh. **Setiap lembar**
(Ringkasan, BKU, Buku Pembantu Kas/Bank/Pajak, Realisasi, Referensi Rekening,
Transaksi, dan Aset) diakhiri blok tanda tangan Kepala dan Bendahara dengan tempat
dan tanggal ekspor.

---

## 6. Backup, pemulihan, dan transaksi ganda

### Backup otomatis

Setiap kali data diubah (simpan/ubah/hapus transaksi, pagu, rekening, identitas, aset),
aplikasi otomatis menyalin database **sebelum** perubahan ke `data\backup\` dengan nama
`auto-YYYYmmdd-HHMMSS.db`. Agar tidak membanjiri folder, cadangan otomatis dibuat paling
sering **satu kali per dua menit**. Aplikasi menyimpan 40 cadangan otomatis terakhir.

### Backup manual

Menu *Data & Cadangan* → **Buat cadangan sekarang** menyimpan `bos-YYYYmmdd-HHMMSS.db`.
Aplikasi menyimpan 40 cadangan manual terakhir. Lakukan sebelum perubahan besar dan
setiap akhir bulan.

### Snapshot terjadwal dan pemeriksaan integritas

Selain cadangan otomatis dan manual, aplikasi membuat **snapshot terjadwal** ke
`data\backup\terjadwal\` dengan nama `terjadwal-YYYYmmdd-HHMMSS.db`. Default interval
**3 hari** dan dapat diubah **1–30 hari** lewat kolom *Interval (hari)* di menu
**Data & Cadangan**. Pemeriksaan jadwal dilakukan saat aplikasi mulai dan saat halaman
cadangan dibuka (tanpa proses latar belakang terus-menerus), dan hanya membuat satu
snapshot bila sudah jatuh tempo. Aplikasi menyimpan **10** snapshot terjadwal terakhir
(`BATAS_BACKUP["terjadwal"]`).

Setiap snapshot diverifikasi dengan `PRAGMA integrity_check`. Kolom **Integritas** di
daftar cadangan menampilkan hasil terakhir (`ok`, `belum diperiksa`, atau pesan gagal);
tombol **Periksa** menjalankan ulang pemeriksaan untuk berkas terpilih. Waktu, ukuran,
status integritas, dan jumlah cadangan ditampilkan di halaman; pemeriksaan berkas tidak
dijalankan ulang semua arsip setiap kali halaman dirender. Pemulihan menolak snapshot
rusak **sebelum** database aktif disentuh, dan bila penulisan gagal database aktif
dikembalikan dari cadangan pengaman `sebelum-pulih-…`.

**Backup lokal bukan pengganti salinan di media lain.** Folder `data\backup\` berada di
disk yang sama dengan database. Tetap unduh salinan berkas penting secara manual ke
flashdisk, folder lain, atau media di luar komputer; aplikasi tidak mengunggah atau
menyinkronkan cadangan ke internet/cloud secara otomatis.

### Mengunduh cadangan ke luar aplikasi

Cadangan di `data\backup\` masih berada di disk yang sama dengan database. Agar aman
bila komputer atau folder aplikasi rusak, unduh salinannya ke lokasi lain:

1. Buka menu **Data & Cadangan**.
2. Klik **Unduh cadangan terbaru**, atau tombol **Unduh** pada baris cadangan tertentu.
3. Simpan berkas `.db` ke flashdisk, folder OneDrive/Google Drive, atau folder lain.
4. Ulangi minimal **sekali seminggu**. Aplikasi menampilkan peringatan bila cadangan
   belum pernah diunduh atau sudah lebih dari 7 hari.

Berkas hasil unduhan bisa dipulihkan lewat tombol **Pulihkan** setelah disalin kembali
ke `data\backup\`, atau dengan mengganti `data\bos.db` saat aplikasi ditutup.

**Paket Pindah Komputer** juga langsung mengunduh cadangan terbaru, sehingga berkas
tersebut bisa dibawa ke komputer baru tanpa menyalin seluruh folder aplikasi.

### Pemulihan dari dalam aplikasi

1. Buka menu **Data & Cadangan**.
2. Pada daftar cadangan, klik **Pulihkan** di baris yang dipilih.
3. Baca peringatan, lalu konfirmasi.

Sebelum menimpa, aplikasi otomatis membuat cadangan pengaman
`sebelum-pulih-YYYYmmdd-HHMMSS.db` (menyimpan 10 terakhir), sehingga pemulihan masih
bisa dibatalkan. Setelah dipulihkan, halaman dimuat ulang dan semua laporan memakai
data hasil pemulihan.

Cadangan pengaman juga dibuat otomatis sebelum **migrasi `--reset`**
(`sebelum-migrasi-…`, 10 terakhir) dan sebelum **hapus paksa rekening** beserta
pagu/transaksinya (`sebelum-hapus-…`, 20 terakhir). Penyalinan cadangan memakai
API backup SQLite, sehingga aman dilakukan saat database sedang dipakai.

**Pemulihan manual** (bila aplikasi tidak bisa dibuka):

1. Tutup aplikasi.
2. Ganti `data\bos.db` dengan file cadangan pilihan (ubah namanya menjadi `bos.db`).
3. Jalankan `jalankan.bat` lagi.

Cara paling aman: salin seluruh folder `bos-pkpps` ke flashdisk/OneDrive secara berkala.

### Peringatan transaksi ganda

Saat menyimpan transaksi, aplikasi memeriksa transaksi lain dengan **tanggal dan nilai
sama** yang juga memiliki **nomor bukti sama** atau **uraian sama**. Bila ditemukan,
penyimpanan ditahan dan muncul peringatan berisi daftar transaksi serupa. Pilih **OK**
untuk tetap menyimpan (misalnya transaksi memang benar-benar kembar), atau **Batal**
untuk memeriksa kembali data. Transaksi lain yang tanggal/nilainya sama tetapi uraiannya
berbeda tidak dianggap ganda.

---

## 7. Struktur folder

```
bos-pkpps\
  jalankan.bat        klik dua kali untuk membuka aplikasi
  hentikan.bat        menghentikan server yang sedang berjalan
  jalankan-tes.bat    menjalankan tes regresi tanpa command line
  buat-runtime.ps1    membuat folder runtime (sekali, butuh Python)
  runtime\            Python portabel + openpyxl (tanpa pemasangan)
  requirements.txt    dependensi Python (openpyxl)
  app.py              server lokal + API
  store.py            database, aturan hitung, validasi, terbilang
  versi.py            sumber tunggal nomor versi aplikasi
  update_system.py    validasi paket, staging, job, rollback
  updater.py          proses terpisah pemasangan pembaruan
  pulihkan_update.py  pemulihan otomatis bila updater terhenti
  buat_paket_update.py pembuat paket ZIP + manifest + SHA-256
  test_bos.py         tes regresi (database sementara, bukan data asli)
  test_update.py      tes sistem pembaruan (skenario A-F + validasi pembukuan)
  migrate.py          impor dari file .xlsm
  reports.py          template laporan siap cetak
  excel_export.py     ekspor .xlsx
  static\             tampilan (HTML, CSS, JavaScript)
  release\            paket pembaruan resmi (ZIP + SHA-256; tidak di-commit)
  docs\               audit dan dokumentasi teknis
  data\
    bos.db            database utama
    backup\           cadangan otomatis/manual/pengaman/program
      terjadwal\      snapshot terjadwal (interval 1–30 hari, default 3)
    ekspor\           hasil ekspor Excel
    update\           staging, job, log, dan hasil pembaruan
  README.md
```

---

## 8. Perbaikan dibanding file Excel lama

File `.xlsm` asli tetap disimpan sebagai arsip. Beberapa masalah yang ditemukan dan
tidak dibawa ke aplikasi baru:

1. **BKU hanya memuat 9 baris** data (`A9:A17`), padahal transaksi ada 31.
2. **Entri ganda** antara sheet `TRANSAKSI`, `DATA`, dan `Kas`.
3. **BPU26** memakai nomor kode `03` yang salah.
4. **REALISASI** dihitung dengan nilai tetap, bukan formula.
5. **Terbilang** bergantung tautan luar `[2]!Terbilang` sehingga bisa gagal.
6. `TblTransaksi` berisi 36 baris sementara data 31 baris.
7. Nama tabel `TblTahap37` salah ketik.
8. Sheet sampah `Sheet1` dan `Sheet2`.

Aplikasi baru menghitung ulang semua saldo, realisasi, dan pajak dari transaksi,
sehingga tidak ada angka yang “menempel” secara manual.

---

## 9. Penyesuaian dari contoh resmi (folder `CONTOH`)

Format laporan dan kuitansi disesuaikan dengan contoh resmi BOS SMP/Surat Keputusan
PPK, tanpa mengubah berkas sumber:

| Unsur contoh resmi | Diterapkan di aplikasi |
|---|---|
| BKU A4 **landscape**, identitas di kiri dan judul/bulan di kanan | BKU dan Buku Pembantu memakai tata letak ini |
| Kolom BKU: Tanggal, Kode, Kode Rekening, No. Bukti, Kegiatan, Uraian, Pemasukan/Pengeluaran, Saldo | Sama, kode rekening dan no. bukti ditempatkan setelah kolom Kode |
| Penutup bulanan “Pada hari ini …, Buku Kas Umum ditutup …” + rincian saldo bank/tunai | Sama, dihitung dari saldo posisi akhir bulan |
| Judul “Buku Kas Pembantu Tunai/Bank” + saldo penutup masing-masing | Sama |
| Buku Pajak berkolom PPN, PPh 21, PPh 23, PPh 4(2), SSPD | Sama |
| Tanda terima honor: No., Nama/NIP, Jabatan, Volume, Satuan, @, Pajak, Jumlah, Jumlah Terima, Tanda Tangan | Daftar penerima per transaksi memakai kolom ini, tanpa baris judul bantuan/periode |
| Kuitansi penerimaan memakai materai; LPJ tidak | Materai hanya di SPTB dan kuitansi penerimaan |

Ide dari contoh yang belum dibuat (bisa ditambahkan bila diperlukan):

1. Rekap **BHM/BHP** (Buku Harian Mengajar / Buku Harian Pembayaran) per komponen.
2. Kolom realisasi bertingkat: **realisasi s/d semester sebelumnya, semester ini,
   selisih, dan jumlah s/d** seperti laporan realisasi resmi.
3. Kolom **SSPD** tersendiri di Buku Pajak (sekarang nomor SSPD masuk ke uraian).
4. Footer **“Halaman x dari y”** pada tabel panjang (saat ini hanya kaki laporan).
5. Lembar **permohonan pencairan** dan **pernyataan LPJ** sebagai surat siap cetak
   (datanya sudah ada di Identitas Lembaga).

---

## 10. Jika ada masalah

| Gejala | Solusi |
|---|---|
| `python` tidak dikenali | Pastikan folder `runtime\` ikut tersalin. Bila belum ada, buat di komputer ber-Python dengan `buat-runtime.ps1`. |
| Port 8765 dipakai | Aplikasi lain memakai port itu. Jalankan `set BOS_PORT=9000 && python app.py`. |
| Halaman kosong / data hilang | Pastikan tahun di kanan atas benar, dan database sudah dimigrasi. |
| Laporan tidak terbuka | Izinkan pop-up untuk `127.0.0.1` di browser. |
| Migrasi gagal membaca file | Salin file `.xlsm` ke folder lain, lalu jalankan migrasi pada salinan itu. |
| openpyxl tidak ditemukan | Pakai `runtime\` (sudah berisi openpyxl), atau `python -m pip install openpyxl` (butuh internet). |
| Antivirus memblokir | Izinkan `python.exe`/`runtime\python.exe` untuk koneksi lokal saja. |
| Salah menyimpan data | Buka *Data & Cadangan*, pilih cadangan `auto-…` sebelum perubahan, klik **Pulihkan**. |
| Server tidak mau berhenti | Jalankan `hentikan.bat`, atau tutup jendela **BOS PKPPS** lewat Task Manager. |

---

## 11. Catatan keamanan

- Aplikasi hanya mendengarkan di `127.0.0.1` (komputer sendiri), tanpa login.
- Server menolak `Host` dan `Origin` asing, mewajibkan header `X-BOS-API` untuk semua
  `/api/*`, mewajibkan `Content-Type: application/json` untuk POST/PUT/PATCH, dan
  membatasi body request maksimal 25 MB.
- Halaman statis dan laporan cetak memakai header keamanan dasar (`nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`).
- Aplikasi hanya membaca `BOS_PORT`; tidak ada `BOS_HOST`. Jangan mengubah port menjadi
  terbuka ke jaringan tanpa pengamanan tambahan.
- Backup lokal (termasuk snapshot terjadwal di `data\backup\terjadwal\`) tidak
  menggantikan salinan di media lain. Aplikasi tidak pernah mengunggah atau
  menyinkronkan data ke internet/cloud secara otomatis.
- Nama berkas backup/pemulihan divalidasi ketat; path traversal, path absolut, dan
  berkas di luar `data\backup\` (selain pola `terjadwal/terjadwal-YYYYmmdd-HHMMSS.db`)
  ditolak.
- Karena hanya satu pengguna, hindari membuka aplikasi di dua jendela untuk mengedit
  data yang sama dalam waktu bersamaan.
- Simpan cadangan di lokasi terpisah (flashdisk/OneDrive) agar aman bila komputer
  bermasalah.

### Bila folder aplikasi atau `data/` berada di folder sinkron

SQLite memakai `data/bos.db` bersama file `bos.db-wal` dan `bos.db-shm`. Bila
sinkronisasi cloud (OneDrive, Google Drive, MEGA, Dropbox) aktif saat aplikasi
sedang membuka atau menulis database, file bisa dikonflikkan atau diubah di
tengah transaksi. Akibatnya tidak hanya cadangan yang terancam, tetapi database
itu sendiri bisa rusak.

Aplikasi memeriksa lokasi folder program, `data/`, dan `data/backup/` setiap
kali dibuka. Bila terdeteksi berada di folder sinkron, muncul banner peringatan
informatif (tidak tampil di halaman cetak) beserta tombol **Pindah Data ke
Lokasi Lokal**. Cara aman:

- Jalankan aplikasi dari drive lokal (mis. `C:\BOS-PKPPS` atau
  `%LOCALAPPDATA%\BOS-PKPPS`), bukan langsung dari folder sinkron. Kirim
  cadangan ke cloud/manual secara terpisah, jangan biarkan sinkronisasi
  mengubah database yang sedang dipakai.
- Tombol **Pindah Data ke Lokasi Lokal** menyalin folder `data/` ke folder lokal
  tujuan dengan SQLite backup API (aman untuk WAL), memverifikasi salinan
  dengan `PRAGMA integrity_check`, dan tidak menghapus folder sumber. Saat
  penyalinan, penulisan baru ke aplikasi ditolak sementara. Setelah berhasil,
  tutup aplikasi (`hentikan.bat`), salin folder program (kecuali `data/`)
  secara manual ke folder tujuan, lalu buka aplikasi dari lokasi baru melalui
  `jalankan.bat`. Folder program tidak dipindah otomatis karena `runtime\python.exe`
  di Windows dapat mengunci berkas yang sedang berjalan.
- Bila folder tidak bisa dipindah, matikan sinkronisasi untuk folder tersebut
  selama aplikasi berjalan. Jangan biarkan sinkronisasi menimpa/mengubah
  `data/bos.db*`; setelah itu biarkan selesai sebelum aplikasi dibuka lagi.
- Jangan menyalin `data/bos.db` saja saat aplikasi masih berjalan: tulisan
  terakhir bisa masih berada di file `-wal`. Gunakan *Data & Cadangan → Buat
  cadangan sekarang* atau tutup aplikasi dahulu, baru salin seluruh folder `data/`.
- Bila muncul file konflik/cloud setelah sinkronisasi, jangan langsung memilih
  versi itu. Buka aplikasi, cocokkan jumlah transaksi dan saldo dengan catatan,
  dan bila ragu pulihkan dari cadangan `auto-…`/`sebelum-…` yang sudah terverifikasi.

---

## 12. Riwayat perubahan (ringkas)

- **2026-12-18** - Versi **1.7.0**: ekspor PDF dari laporan yang ada (BKU, BP Kas, BP Bank, BP Pajak, RKAM, dll.) dan unduh ZIP semua dokumen LPJ, dengan validasi PDF dan dukungan browser Edge/Chromium.
- **2026-12-18** - Versi **1.6.0**: menu **Rekonsiliasi Bank** untuk mengimpor
  mutasi bank CSV/XLSX dengan pratinjau dan pemetaan kolom, mencocokkannya
  satu-ke-satu dengan arus bank buku (nilai bersih pajak/potongan), menandai
  kandidat ambigu untuk dipasangkan manual, menyetujui selisih dengan alasan
  wajib tanpa mengubah transaksi/saldo (tahun tertutup tetap ditolak), serta
  laporan cetak `rekonsiliasi` dengan perbandingan saldo. Skema database naik
  ke **4** (tabel rekonsiliasi) dengan migrasi otomatis + cadangan dan rollback
  `rollback_skema_4`; berkas mutasi mentah tidak disimpan.
- **2026-12-18** — Versi **1.5.0**: panel **Kesiapan LPJ** di dasbor menampilkan
  kelengkapan dokumen administratif per semester/tahun menurut jenis transaksi
  (barang, honor, perjalanan, SK/panitia, pajak), daftar transaksi yang perlu
  dilengkapi (dapat dibuka langsung), tenggat LPJ per semester yang disimpan di
  `meta` dengan status “Tenggat belum diatur” bila kosong, serta pajak terutang
  dan saldo dari perhitungan yang sudah ada. Panel bersifat alat bantu
  administratif: tidak mengunci transaksi dan tidak mengubah laporan cetak.
- **2026-12-08** — Versi **1.2.1**: penyelarasan sistem rilis. Paket resmi kini
  disimpan di `release/` dengan nama `Update_BOS_PKPPS_v<versi>.zip`, paket lama
  tidak ditimpa, audit sistem tersedia di `docs/AUDIT_SISTEM_PEMBARUAN.md`, dan
  pengujian menambah validasi angka pembukuan sebelum vs sesudah update. Tidak ada
  perubahan logika bisnis atau perhitungan keuangan.
- **2026-12-08** — Versi **1.2.0**: sistem pembaruan aplikasi dari paket `.zip`
  dengan manifest + checksum SHA-256, validasi versi/skema, menu **Pengaturan →
  Pembaruan Aplikasi**, updater proses terpisah, cadangan database & program,
  rollback otomatis, health check, dan riwayat pembaruan. Data pengguna dan folder
  `data/` tidak pernah diganti oleh paket. Implementasi update lama yang tidak aman
  dihapus; bug tombol diagnostik/paket pindah diperbaiki.
- **2026-12-06** — Versi **1.1.1**: integritas uang rupiah bulat, audit trail
  dengan diff sebelum/sesudah, tarif pajak configurable (PPh 26 default 20%),
  filter laporan per sumber dana, dan penutup Buku Pembantu Pajak dihapus dari
  cetak/Excel. Blok tanda tangan laporan tetap ditampilkan.
- **2026-12-05** — Versi **1.1.0**: proteksi request lokal (Host/Origin/header API,
  Content-Type, batas body 25 MB, header keamanan), unduh cadangan ke luar aplikasi
  dengan pengingat 7 hari, paket pindah langsung mengunduh, dan impor rekening massal
  ditolak bila menghilangkan kode yang masih dipakai transaksi/pagu. Tes regresi
  diperluas dan tidak lagi memakai database produksi.
- **2026-11-29** — Perbaikan keamanan dan ketahanan data: akses file statis kini
  dibatasi ke folder `static` (menolak path absolut seperti `/C:/…`), nama jenis
  laporan pada halaman cetak di-escape, cadangan dibuat dengan API backup SQLite
  (bukan salin file hidup), database memakai mode WAL + `busy_timeout`, migrasi
  `--reset` dan hapus paksa rekening selalu membuat cadangan pengaman lebih dulu.
  Peringatan nomor bukti ganda tidak lagi muncul untuk pasangan belanja + setor
  pajak yang memang memakai nomor yang sama.
- **2026-11-27** — Tampilan **Laporan & Cetak** direka ulang: header ringkas, parameter
  lebih jelas, dokumen dikelompokkan jadi tiga bagian, dan pratinjau cetak berbentuk
  halaman A4 yang rapi. Toolbar dan bayangan pratinjau hilang saat dicetak; isi serta
  format resmi LPJ tidak diubah.
- **2026-11-27** — Bentuk kartu, radius sudut (12 px), padding (18 px), dan jarak antar
  elemen (14 px) diseragamkan antara halaman aplikasi dan pratinjau cetak.
- **2026-11-27** — Padding dan jarak luar kotak dibuat simetris: pratinjau cetak `14mm`
  di semua sisi dengan margin `14px`, kartu dan panel aplikasi `18px` di semua sisi.
- **2026-11-27** — Tombol **Tutup** pada semua halaman cetak kini langsung kembali ke
  halaman aplikasi asal (misalnya **Laporan & Cetak**), tanpa memanggil `window.close()`
  yang bisa ditolak browser. Tombol **Esc** juga berfungsi sebagai pintasan.
- **2026-11-27** — Kotak tabel **Buku Kas Umum** dan **Buku Pembantu Kas Tunai**
  disamakan tingginya dengan menambah baris kosong hingga jumlah baris terbanyak
  di antara keduanya.
- **2026-11-28** — Ditambahkan panel **Sisa Anggaran per Tahap** di Dashboard dan menu
  Anggaran. Sisa positif per rekening bisa dilanjutkan ke tahap berikutnya lewat tombol
  **Lanjutkan →** dengan konfirmasi, pratinjau `sebelum → sesudah`, rincian per rekening,
  peringatan sisa belum nol, dan catatan riwayat. Format cetak tidak diubah.
- **2026-11-28** — Pemindahan sisa kini bisa memilih **rekening tujuan per baris** dan
  mengubah **jumlah per baris**; total alokasi diverifikasi agar sama dengan sisa.
  Tersedia jalan pintas **Semua ke rekening** dan **Isi sisa semula**.
- **2026-11-28** — Kartu-kartu pada halaman **Laporan & Cetak** disamakan tingginya dan
  semua tombol kecil di halaman itu memakai warna hijau utama yang sama. Perubahan hanya
  tampilan aplikasi; isi dan format dokumen cetak tidak berubah.
- **2026-11-28** — Kartu **Tahap Penyaluran** dan **Sumber Dana** disamakan ukurannya.
   Akar masalahnya adalah margin vertikal umum antarkartu yang juga kena pada kartu
   di dalam grid; kini dinetralisasi untuk semua kartu grid (termasuk Dashboard).
- **2026-11-28** — Halaman **Identitas Lembaga** diubah menjadi tiga slide/tab dengan
   navigasi Sebelumnya/Berikutnya. Satu tombol **Simpan semua** tetap menyimpan seluruh
   field dari ketiga slide, termasuk logo. Nilai dan format cetak tidak diubah.
- **2026-11-28** — Halaman **Laporan & Cetak** juga memakai tiga slide/tab: **Buku
   Pembukuan**, **Lampiran SPJ**, dan **Dokumen LPJ**. Panel parameter laporan tetap
   di atas tab dan berlaku untuk semua slide. Isi serta format cetak tidak diubah.
- **2026-11-28** — Tampilan **Kode Rekening** direka ulang mengikuti Laporan & Cetak:
   header ringkas, empat kartu statistik, filter pencarian/jenis/komponen/level, dan tiga
   tab (**Daftar Rekening**, **Ringkasan Komponen**, **Panduan Kode**). Ditambah tombol
   **Salin kode**, **Ekspor CSV**, ringkasan per komponen, dan panduan penulisan kode.
   Data dan format cetak tidak diubah.
- **2026-11-28** — Tombol **Salin kode**, **Ekspor CSV**, **+ Rekening**, dan **Atur ulang**
   disamakan ukurannya menjadi 108 × 32 px. Tombol Atur ulang tetap berada di baris filter;
   warna tombol utama/tambahan tidak diubah.
- **2026-11-28** — Form **Tambah Rekening** kini memakai 3 tahapan penginputan bertingkat:
   (1) pilih Komponen, (2) pilih Induk/Kegiatan di komponen tersebut (atau kosongkan untuk level 1 baru),
   (3) ketik Nama Rekening/Rincian. Nomor kode dihitung otomatis dari nomor terakhir di tingkat yang
   bersangkutan dengan pratinjau langsung — misal komponen 08 tanpa induk menghasilkan `8.6` (setelah
   `8.5`), sedangkan induk `8.3` menghasilkan `8.3.3`. Daftar induk otomatis terfilter per komponen
   agar tidak salah hierarki. Pengeditan rekening lama tetap menjaga nomor kode konsisten.
