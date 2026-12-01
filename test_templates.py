import reports

lembaga = {
    'nama': 'PKPPS Sibreh', 'jenjang': 'PKPPS', 'npsn': '10123456',
    'alamat': 'Jl. Merdeka 1', 'desa': 'Sibreh', 'kecamatan': 'Meulaboh',
    'kabupaten': 'Aceh Barat', 'provinsi': 'Aceh',
    'kepala': 'H. Ahmad', 'nip_kepala': '197001012000011001',
    'bendahara': 'Siti Aminah', 'nip_bendahara': '198002022005012002',
    'tempat': 'Sibreh', 'logo': '', 'satker': 'Kab. Aceh Barat',
}
tahun = 2026
results = []


def cek(nama, r, pat):
    results.append((nama, 'OK' if pat in r else 'FAIL', len(r)))


# 1. halaman kosong
r = reports.render_template('halaman', lembaga, tahun, judul='Test', pesan='Pesan uji')
cek('halaman', r, 'Pesan uji')

# 2. cover
r = reports.render_template('cover', lembaga, tahun)
cek('cover', r, 'COVER LPJ')

# 3. bku
r = reports.render_template('bku', lembaga, tahun,
    data_bulan=[{'bulan': 6, 'saldo_awal': 0, 'baris': [], 'jumlah_masuk': 0, 'jumlah_keluar': 0, 'saldo_akhir': 0}])
cek('bku', r, 'BUKU KAS')

# 4. bp_kas
r = reports.render_template('bp_kas', lembaga, tahun,
    data_bulan=[{'bulan': 6, 'saldo_awal': 0, 'baris': [], 'jumlah_masuk': 0, 'jumlah_keluar': 0, 'saldo_akhir': 0}])
cek('bp_kas', r, '')

# 5. bp_bank
r = reports.render_template('bp_bank', lembaga, tahun,
    data_bulan=[{'bulan': 6, 'saldo_awal': 0, 'baris': [], 'jumlah_masuk': 0, 'jumlah_keluar': 0, 'saldo_akhir': 0}])
cek('bp_bank', r, '')

# 6. bp_pajak
r = reports.render_template('bp_pajak', lembaga, tahun,
    data_bulan=[{'bulan': 6, 'saldo_awal': 0, 'baris': [], 'jumlah_disetor': 0, 'total_ppn': 0, 'total_pph': 0, 'saldo_akhir': 0}])
cek('bp_pajak', r, '')

# 7. rekap
r = reports.render_template('rekap', lembaga, tahun,
    tahap=[{'id': 1, 'nama': 'Tahap 1'}],
    pohon=[{'jenis': 'detail', 'kode': '1.1', 'nama': 'Gaji', 'level': 0,
            'anggaran': 100000.0, 'realisasi': 50000.0, 'sisa': 50000.0,
            'anggaran_tahap_1': 100000.0, 'realisasi_tahap_1': 50000.0, 'sisa_tahap_1': 50000.0}],
    total_anggaran_tahap={1: 100000.0}, total_realisasi_tahap={1: 50000.0}, total_sisa_tahap={1: 50000.0},
    total_anggaran=100000.0, total_realisasi=50000.0, total_sisa=50000.0)
cek('rekap', r, 'Gaji')

# 8. kuitansi
r = reports.render_template('kuitansi', lembaga, tahun,
    kuitansi=[{'nomor': '1', 'tanggal': '2026-06-30', 'penerima': 'Budi', 'terbilang': 'Satu Ratus', 'uraian': 'Buku', 'jumlah': 100000.0, 'nip_penerima': '-'}])
cek('kuitansi', r, 'Budi')

# 9. kuitansi_massal
r = reports.render_template('kuitansi_massal', lembaga, tahun,
    kuitansi=[{'nomor': '1', 'tanggal': '2026-06-30', 'penerima': 'Budi', 'terbilang': 'Satu Ratus', 'uraian': 'Buku', 'jumlah': 100000.0, 'nip_penerima': '-'}])
cek('kuitansi_massal', r, 'Budi')

# 10. faktur
faktur = {'nomor': '01/FAKTUR/2026', 'tanggal': '2026-06-30', 'tempo': '',
          'item': [{'nama': 'Buku', 'jumlah': 2.0, 'satuan': 'Pak', 'harga': 50000.0}],
          'subtotal': 100000.0, 'ppn': 11000.0, 'ppn_persen': 11, 'pph': 0.0, 'pph_persen': 2,
          'total': 100000.0, 'penerima': 'Toko XYZ'}
r = reports.render_template('faktur', lembaga, tahun, faktur=faktur)
cek('faktur', r, 'Buku')

# 11. honor
honor = [{'nama': 'Budi', 'nip': '199001012015010001', 'jabatan': 'Anggota',
         'hari': 2.0, 'besaran': 50000.0, 'jumlah': 100000.0, 'ket': 'TRX-01'}]
r = reports.render_template('honor', lembaga, tahun, kegiatan='Kegiatan',
    mulai='2026-06-01', selesai='2026-06-30', tempat='Sibreh', sumber='BOS',
    honor=honor, total=100000.0)
cek('honor', r, 'Budi')

# 12. aset
r = reports.render_template('aset', lembaga, tahun,
    aset=[{'tanggal': '2026-01-01', 'kode': '1', 'nama': 'Kursi', 'jumlah': 5.0, 'satuan': 'Pcs',
           'harga': 100000.0, 'lokasi': 'Ruang 1', 'kondisi': 'Baik', 'ket': '-'}],
    total=500000.0)
cek('aset', r, 'Kursi')

# 13. checklist
r = reports.render_template('checklist', lembaga, tahun,
    checklist=[{'dokumen': 'SK', 'ada': True, 'ket': 'ada'}])
cek('checklist', r, 'SK')

# 14. sptb
sptb = {'nomor': '01/BOS-09/2026', 'tanggal': '30 Juni 2026', 'tahap': 'I (Juni 2026)',
        'sumber': 'BOS', 'bendahara': 'Siti', 'nip_bendahara': '123',
        'rincian': [{'kode': '1.1', 'uraian': 'Gaji', 'anggaran': 100000.0, 'realisasi': 50000.0, 'sisa': 50000.0}],
        'total_anggaran': 100000.0, 'total_realisasi': 50000.0, 'total_sisa': 50000.0}
r = reports.render_template('sptb', lembaga, tahun, sptb=sptb)
cek('sptb', r, 'Gaji')

# 15. lpj
lpj = {'nomor': '01/BOS-10/2026', 'tanggal': '30 Juni 2026', 'tahap': 'I (Juni 2026)',
       'sumber': 'BOS', 'kepala': 'Ahmad', 'nip_kepala': '111', 'bendahara': 'Siti', 'nip_bendahara': '123',
       'total_pagu': 1000000.0, 'total_realisasi': 500000.0, 'total_sisa': 500000.0,
       'dana_diterima': 1000000.0, 'saldo_kas': 10000.0, 'saldo_bank': 50000.0,
       'ppn_dipungut': 0.0, 'pph_dipotong': 0.0, 'pajak_disetor': 0.0, 'pajak_terutang': 0.0,
       'rincian': [{'kode': '1.1', 'uraian': 'Gaji', 'anggaran': 100000.0, 'realisasi': 50000.0, 'sisa': 50000.0, 'persen': 50.0}],
       'total_anggaran': 100000.0, 'total_realisasi': 50000.0, 'total_sisa': 50000.0, 'total_persen': 50.0}
r = reports.render_template('lpj', lembaga, tahun, lpj=lpj)
cek('lpj', r, 'Gaji')

# 16. pengantar
surat = {'nomor': '01/BOS/2026', 'lampiran': '1', 'perihal': 'LPJ BOS 2026',
         'kepada': 'Kankemenag Aceh Barat', 'alamat_tujuan': 'c.q. PPK BOS', 'tahun': 2026,
         'tempat': 'Sibreh', 'tanggal': '30 Juni 2026',
         'penandatangan': {'jabatan': 'Kepala PKPPS', 'nama': 'Ahmad', 'nip': '111'},
         'tembusan': []}
r = reports.render_template('pengantar', lembaga, tahun, surat=surat)
cek('pengantar', r, 'Ahmad')

# 17. verval
verval = [{'tanggal': '30 Juni 2026', 'no_bukti': '1', 'uraian': 'Gaji', 'kode': '1.1',
           'tahap': 'Tahap 1', 'anggaran': 100000.0, 'realisasi': 50000.0, 'sisa': 50000.0,
           'status': 'valid', 'ket': 'Lengkap'}]
r = reports.render_template('verval', lembaga, tahun, verval=verval)
cek('verval', r, 'Gaji')

# 18. rkam
rkam = [{'kode': '1.1', 'uraian': 'Gaji', 'volume': 1, 'satuan': 'Paket', 'harga': 100000.0,
         'jumlah': 100000.0, 'anggaran': 100000.0, 'realisasi': 50000.0, 'sisa': 50000.0, 'persen': 50.0}]
r = reports.render_template('rkam', lembaga, tahun, rkam=rkam,
    total_jumlah=100000.0, total_anggaran=100000.0, total_realisasi=50000.0,
    total_sisa=50000.0, total_persen=50.0)
cek('rkam', r, 'Gaji')

# 19. daftar
transaksi = [{'tanggal': '30 Juni 2026', 'no_bukti': '1', 'uraian': 'Gaji', 'nama_tahap': 'Tahap 1',
              'kode': '1.1', 'nilai': 100000.0, 'ppn_hitung': 0.0, 'potongan_hitung': 0.0,
              'realisasi': 50000.0, 'masuk_kas': 0.0, 'keluar_kas': 50000.0,
              'masuk_bank': 0.0, 'keluar_bank': 0.0, 'jenis_pajak': '', 'arah_pajak': '', 'penerima': '-'}]
r = reports.render_template('daftar', lembaga, tahun, transaksi=transaksi)
cek('daftar', r, 'Gaji')

# 20. surat_tugas
surat2 = {'nomor': '01/ST/2026',
          'pejabat': {'nama': 'Ahmad', 'nip': '111', 'pangkat': '', 'jabatan': 'Kepala PKPPS Sibreh'},
          'kegiatan': 'Kegiatan', 'tahun': 2026,
          'anggota': [{'nama': 'Budi', 'nip': '123', 'jabatan_panitia': 'Anggota'}],
          'tugas': ['Melaksanakan'], 'mulai': '1 Jun', 'selesai': '30 Jun',
          'tempat': 'Sibreh', 'tanggal': '1 Jun 2026'}
r = reports.render_template('surat_tugas', lembaga, tahun, surat=surat2)
cek('surat_tugas', r, 'Ahmad')

# 21. sk_panitia
sk = {'nomor': '01/SK/2026', 'tentang': 'Panitia BOS',
      'pejabat': {'nama': 'Ahmad', 'nip': '111', 'pangkat': '', 'jabatan': 'Kepala PKPPS'},
      'mengingat': '1. UU 20/2003', 'nama_panitia': 'Panitia BOS', 'tahun': 2026,
      'anggota': [{'nama': 'Budi', 'nip': '123', 'jabatan': 'Anggota'}],
      'nomor_tugas': '01/ST/2026', 'tanggal_tugas': '1 Jun 2026',
      'mulai': '1 Jun', 'selesai': '30 Jun', 'tempat': 'Sibreh', 'tanggal': '1 Jun 2026',
      'tembusan': ['Yayasan']}
r = reports.render_template('sk_panitia', lembaga, tahun, sk=sk)
cek('sk_panitia', r, 'Ahmad')

for nama, status, length in results:
    print(f'{nama:20s} {status} (len={length})')
fails = [n for n, s, _ in results if s == 'FAIL']
print('\nTOTAL:', len(results), 'FAIL:', len(fails))
