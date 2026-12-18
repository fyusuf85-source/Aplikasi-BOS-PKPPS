# Paket Rilis BOS PKPPS

Folder ini menyimpan paket pembaruan resmi. Setiap versi memiliki berkas ZIP dan
berkas checksum `.sha256` sendiri. **Paket lama tidak boleh ditimpa.**

File ZIP dan `.sha256` **tidak di-commit ke Git** (lihat `.gitignore`); keduanya
disimpan di komputer ini dan disalin ke komputer tujuan memakai flashdisk atau
media lain. Folder dan dokumentasi ini tetap di-commit.

## Daftar paket

Versi aplikasi pada sumber saat ini adalah **1.7.1**. Daftar di bawah mencatat
paket historis yang checksum-nya telah dicatat. Periksa berkas paket lokal
beserta `.sha256` sebelum menambahkan catatan rilis baru.

| Versi | Berkas | SHA-256 |
|---|---|---|
| 1.7.1 | Update_BOS_PKPPS_v1.7.1.zip | df1e5f4cd1ca04221982a804fdd370e2c5c940fae2b59b57595312dfb3ce558d |
| 1.7.0 | Update_BOS_PKPPS_v1.7.0.zip | 640db28d1d6d45712e5ff5fe6bb511418314cb36a6e90e9c2be7c0d8aeafc75c |
| 1.6.0 | Update_BOS_PKPPS_v1.6.0.zip | 54750b06092b43afa4131137dc966399a13078f6be17d2d770403558ad6dfbdc |
| 1.2.0 | `Update_BOS_PKPPS_v1.2.0.zip` | `6ba5ffa545c9959cb03304be4e82017b8f0a0db1b783620e1858bc0473496c8a` |
| 1.2.1 | `Update_BOS_PKPPS_v1.2.1.zip` | `2294dd957dd6e2c4cbe07bfd540e622668b14032b0f0b9db00f69955fbd8a2c9` |

Keterangan:

- Paket 1.2.1 menggunakan versi minimum aplikasi **1.1.0** dan skema **2**.
- Paket hanya berisi berkas program dan dokumentasi; tidak berisi `data/`,
  `runtime/`, database, lampiran, atau konfigurasi pribadi.
- Paket 1.2.0 disimpan sebagai arsip. Jangan menghapus atau menimpanya.

## Membuat paket baru

```bat
runtime\python.exe buat_paket_update.py
```

Hasil default: `release\Update_BOS_PKPPS_v<versi>.zip` + `.sha256`.

Paket lama tidak ditimpa. Jika perlu membangun ulang versi yang sama untuk
pengujian:

```bat
runtime\python.exe buat_paket_update.py --timpa
```

Untuk rilis resmi, naikkan `VERSI` di `versi.py` dan tambahkan entri di
`CHANGELOG.md`.

## Memeriksa checksum

```bat
certutil -hashfile release\Update_BOS_PKPPS_v1.2.1.zip SHA256
```

Bandingkan hasilnya dengan isi `Update_BOS_PKPPS_v1.2.1.zip.sha256`.

## Memasang di komputer lama

1. Salin file ZIP ke komputer tujuan.
2. Buka aplikasi → **Pengaturan → Pembaruan Aplikasi**.
3. Pilih ZIP → **Periksa Paket** → **Terapkan Pembaruan**.
4. Tunggu jendela pembaruan selesai; browser memuat ulang otomatis.
5. Periksa versi dan riwayat di menu yang sama.

Panduan lengkap ada di `../PANDUAN_PEMASANGAN_DAN_UPDATE.md` bagian 4.
