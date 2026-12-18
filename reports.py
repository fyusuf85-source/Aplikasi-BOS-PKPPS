"""
reports.py — Template HTML untuk semua laporan & lampiran SPJ (siap cetak).

Format mengikuti berkas "Aplikasi LPJ BOS v 1.26.xlsm":
  REKAP     -> BOS K-2 (BKU), K-3 (Pajak), K-4 (Kas), K-5 (Bank)
  KUITANSI  -> kuitansi / bukti penerimaan & pembayaran
  KOVER     -> halaman muka LPJ
  BOS_09    -> Surat Pernyataan Tanggung Jawab Belanja (SPTB)
  BOS_10    -> Laporan Pertanggungjawaban naratif
  PENGANTAR -> surat pengantar LPJ
  VERVAL    -> lembar verifikasi & validasi berkas
  RKAM_2    -> rencana kegiatan dan anggaran (RKAM)

Semua fungsi mengembalikan satu halaman HTML lengkap dengan tombol Cetak.
Angka diambil dari store.py supaya sama dengan yang tampil di aplikasi.
"""
from __future__ import annotations

import calendar
from datetime import date

import store

BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
         "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

NAMA_BULAN_EN = ["", "January", "February", "March", "April", "May", "June",
                 "July", "August", "September", "October", "November", "December"]

HARI = ["", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


# ------------------------------------------------------------------ format ---
def rp(n) -> str:
    n = float(n or 0)
    return f"{n:,.0f}".replace(",", ".")


def tgl_id(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (ValueError, TypeError):
        return str(iso or "")
    return f"{d.day} {BULAN[d.month]} {d.year}"


def persen(n) -> str:
    return f"{float(n or 0) * 100:.1f}%".replace(".", ",")


def tgl_lengkap_id(iso: str) -> str:
    """Contoh: 'Selasa, 30 Juni 2026'."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (ValueError, TypeError):
        return str(iso or "")
    return f"{HARI[d.isoweekday()]}, {d.day} {BULAN[d.month]} {d.year}"


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


CSS = """
@page { size: A4; margin: 12mm 12mm 13mm 14mm; }
* { box-sizing: border-box; }
:root { --r-radius: 12px; --r-gap: 14px; --r-pad: 18px; }
body { font-family: "Times New Roman", Georgia, serif; font-size: 11pt;
       color: #111; margin: 0; padding: 0; background: #e8ece9; }
.alat { position: sticky; top: 0; z-index: 10; display: flex; gap: var(--r-gap);
        align-items: center; padding: 10px var(--r-pad);
        background: linear-gradient(120deg, #113a2a 0%, #1d5a3f 100%);
        color: #fff; font-family: "Segoe UI", Arial, sans-serif; font-size: 13px;
        border-radius: 0 0 var(--r-radius) var(--r-radius);
        box-shadow: 0 4px 16px rgba(10, 35, 24, .18); }
.alat-badge { display: inline-grid; place-items: center; width: 32px; height: 32px;
        border-radius: 9px; background: #d9a800; color: #1b1600;
        font-size: 11px; font-weight: 800; letter-spacing: .5px; flex: none; }
.alat-judul { font-weight: 700; font-size: 14px; letter-spacing: .2px; }
.alat-ket { padding: 5px 12px; border-radius: 999px; font-size: 12px;
        color: #dcebe3; background: rgba(255, 255, 255, .11);
        border: 1px solid rgba(255, 255, 255, .14); white-space: nowrap; }
.alat button { font: inherit; padding: 7px 15px; border: 1px solid transparent;
        border-radius: 9px; background: #d9a800; color: #221c00;
        cursor: pointer; font-weight: 700; }
.alat button:hover { filter: brightness(1.06); }
.alat button.garis { background: rgba(255, 255, 255, .05); color: #fff;
        border-color: rgba(255, 255, 255, .42); font-weight: 600; }
.alat .sp { flex: 1; }
.sheet { width: 210mm; min-height: 297mm; margin: var(--r-gap) auto;
        padding: 14mm; background: #fff; border: 1px solid #dde4df;
        border-radius: var(--r-radius); box-shadow: 0 12px 30px rgba(17, 44, 31, .14); }
.sheet.lanskap { width: 297mm; min-height: 210mm; }
h1, h2, h3, h4 { margin: 0; text-align: center; font-weight: 700; }
h1 { font-size: 14pt; letter-spacing: .25px; }
h2 { font-size: 12pt; }
h3 { font-size: 11pt; }
.sub { text-align: center; font-size: 10.5pt; margin: 2px 0 10px; color: #333; }
.sub2 { text-align: center; font-size: 9.5pt; margin: -6px 0 9px; }
table { width: 100%; border-collapse: collapse; }
thead { display: table-header-group; }
th, td { border: 1px solid #444; padding: 3px 5px; vertical-align: top; }
th { background: #f1f4f1; border-color: #555; font-size: 9.5pt; text-align: center; }
td.n, th.n { text-align: right; white-space: nowrap; }
td.c { text-align: center; }
td.k { white-space: nowrap; }
.small { font-size: 9pt; }
.tiny { font-size: 8pt; }
.kanan { text-align: right; }
.tengah { text-align: center; }
.b { font-weight: 700; }
.mt { margin-top: 12px; }
.mt6 { margin-top: 6px; }
.ttd { margin-top: 32px; width: 100%; page-break-inside: avoid; }
.ttd td { border: 0; padding: 0; text-align: center; vertical-align: top; }
.ttd .garis { padding-top: 70px; font-weight: 700; text-decoration: underline; }
.ttd.rapat { margin-top: 10px; }
.ttd.rapat .garis { padding-top: 48px; }
.verval-ttd { margin-top: 8px; }
.verval-ttd .garis { padding-top: 42px; }
.info { margin: 8px 0; font-size: 10pt; }
.info table td { border: 0; padding: 1px 4px; }
.baris-info td { border: 0; padding: 1px 2px; font-size: 10.5pt; }
.potong { font-size: 9.5pt; }
.kecil td, .kecil th { font-size: 8.6pt; padding: 2px 3px; }
.baris-kosong td::before { content: ""; display: inline-block;
  height: 10px; vertical-align: middle; }
.pisah { border-top: 1px dashed #999; margin: 6mm 0; }
.pagebreak { page-break-after: always; }
/* -- paket SPJ: satu dokumen per halaman -- */
.paket-halaman { page-break-after: always; }
.paket-halaman:last-child { page-break-after: auto; }
.faktur-kop { display: flex; justify-content: space-between; gap: 10mm; }
.faktur-kop .toko { font-size: 12pt; font-weight: 700; }
.faktur-kop .alamat { font-size: 9pt; max-width: 70mm; }
.faktur-kop .kanan { text-align: left; font-size: 9.5pt; line-height: 1.45; }
/* -- daftar honorarium: beri jarak atas & bawah -- */
.honor-hal { padding-top: 6mm; }
.honor-hal + .honor-hal { page-break-before: always; }
.honor-hal h1 { margin: 14px 0 18px; letter-spacing: .4px; }
.honor-hal .baris-info { margin: 0 0 14px; }
.honor-hal .ttd { margin-top: 22px; }
.kaki-laporan { margin-top: 11px; border-top: 1px solid #c8d1ca; padding-top: 5px;
                font-size: 8pt; color: #4b564f; display: flex;
                justify-content: space-between; gap: 8mm; }
.catatan { font-size: 8.5pt; color: #444; margin-top: 6px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8mm; }
.cek { display: inline-block; width: 11px; height: 11px; border: 1px solid #111;
       margin-right: 5px; vertical-align: -1px; }

/* -- identitas laporan (tanpa kop) -- */
.ident-lap { border: 0; margin: 0 0 6px; }
.ident-lap > tbody > tr > td { border: 0; padding: 0 3px; vertical-align: top; }
.ident-kiri { border: 0; width: auto; }
.ident-kiri td { border: 0; padding: 1px 3px; font-size: 10pt; vertical-align: top; }
.ident-kiri td.titik { width: 4mm; }
.ident-kiri td.lbl { white-space: nowrap; }
.kanan-ident { text-align: right; font-size: 9.5pt; line-height: 1.55; }

/* -- identitas di atas buku -- */
.buku-kepala { border: 0; margin-bottom: 6px; }
.buku-kepala > tbody > tr > td { border: 0; padding: 0; vertical-align: top; }
.buku-ident { border: 0; }
.buku-ident td { border: 0; padding: 0 3px; font-size: 9.5pt; vertical-align: top; }
.buku-ident .kanan-buku { text-align: right; font-size: 9pt; line-height: 1.45; }
.judul-buku { font-size: 14pt; letter-spacing: 1px; margin-top: 14px; margin-bottom: 14px; }

/* -- penutup buku kas -- */
.penutup { margin-top: 8px; font-size: 9.5pt; page-break-inside: avoid; }
.penutup-ttd { page-break-inside: avoid; }
.penutup table { width: auto; border: 0; margin-top: 2px; }
.penutup td { border: 0; padding: 0 3px; vertical-align: top; }
.penutup td.n { text-align: right; white-space: nowrap; }

/* -- kuitansi -- */
.kw-halaman + .kw-halaman { page-break-before: always; }
.kuitansi { border: 1.6px solid #111; padding: 6mm 7mm 5mm; margin-bottom: 7mm;
            page-break-inside: avoid; }
.kw-head { display: flex; justify-content: flex-end; margin-bottom: 6mm; }
.kw-title { text-align: center; font-size: 13pt; font-weight: 700; letter-spacing: .4px;
            text-decoration: underline; margin: 0 0 6mm; }
.kw-meta { width: auto; border: 0; }
.kw-meta td { border: 0; padding: 0 3px; font-size: 9.5pt; white-space: nowrap; }
.kw-isi { border: 0; margin-bottom: 3mm; }
.kw-isi td { border: 0; padding: 2.5px 4px; font-size: 10.5pt; vertical-align: top; }
.kw-isi td.lbl { width: 36mm; }
.kw-isi td.titik { width: 4mm; }
.kw-isi td.nominal { font-size: 13pt; font-weight: 700; }
.kw-isi .garis-bawah { border-bottom: 1px dotted #555; }
.kw-penerima { border: 0; margin: 6mm 0 0; }
.kw-penerima td { border: 0; padding: 0 4px; vertical-align: top; font-size: 10pt; }
.kw-penerima .spasi-pendek { height: 12mm; }
.kw-ttd { border-top: 1.6px solid #111; margin-top: 6mm; margin-left: -7mm; margin-right: -7mm; width: calc(100% + 14mm); padding: 6mm 7mm 0; page-break-inside: avoid; }
.kw-ttd td { border: 0; padding: 6mm 90px; vertical-align: top; font-size: 10pt; }
.kw-ttd .spasi { height: 18mm; }
.kw-ttd .nama { font-weight: 700; text-decoration: underline; }
.kw-ttd .kanan-blok { text-align: left; }
.kw-ttd .kiri-blok { text-align: left; }

/* -- surat -- */
.surat p { margin: 0 0 8px; text-align: justify; line-height: 1.5; }
.surat .indent { text-indent: 10mm; }
.surat ol, .surat ul { margin: 2px 0 8px 6mm; padding-left: 8mm; }
.surat li { margin-bottom: 5px; text-align: justify; line-height: 1.45; }
.surat table.rincian { width: auto; border: 0; margin: 4px 0 8px 14mm; }
.surat table.rincian td { border: 0; padding: 1px 4px; vertical-align: top; }
.materai { display: block; width: 22mm; border: 1px dashed #666; padding: 4px 8px;
           font-size: 8pt; text-align: center; margin: 2mm auto; color: #555; }

/* -- verval -- */
.verval td, .verval th { font-size: 9pt; padding: 2px 4px; }
.verval .status { text-align: center; width: 13mm; }
.verval .no { text-align: center; width: 9mm; }

/* -- RKAM dua kolom -- */
.rkam2 td, .rkam2 th { font-size: 8.2pt; padding: 2px 3px; }
.rkam2 .grp { background: #eef2ef; font-weight: 700; text-align: center; }
.rkam2 .jml { font-weight: 700; background: #f6f6f6; }

/* -- tiga tanda tangan -- */
.ttd3 { margin-top: 18px; }
.ttd3 td { border: 0; padding: 0 4px; text-align: center; vertical-align: bottom; }
.ttd3 .garis { padding-top: 46px; font-weight: 700; text-decoration: underline; }

/* Semua sel tabel (header & isi) rata tengah vertikal.
   Perataan horizontal, lebar, padding, dan tinggi tidak diubah. */
th, td { vertical-align: middle !important; }

@media print {
  .alat { display: none; }
  body { background: #fff; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .sheet, .sheet.lanskap { width: auto; min-height: 0; margin: 0; padding: 0;
      border: 0; border-radius: 0; box-shadow: none; }
}
"""


def bungkus(judul: str, isi: str, ket: str = "", lanskap: bool = False) -> str:
    atur = ""
    if lanskap:
        atur = ("<style>@page { size: A4 landscape; "
                "margin: 10mm 10mm 11mm 12mm; }</style>")
    ket_html = f'<span class="alat-ket">{_esc(ket)}</span>' if ket else ""
    kelas_sheet = "sheet lanskap" if lanskap else "sheet"
    skrip = """<script>
function halamanAwal() {
  var views = ["dashboard", "transaksi", "anggaran", "rekening", "aset",
               "laporan", "rekonsiliasi", "tahap", "lembaga", "data"];
  var balik = "";
  try { balik = new URLSearchParams(location.search).get("balik") || ""; } catch (e) {}
  if (views.indexOf(balik) === -1) balik = "dashboard";
  return "/?view=" + balik;
}
function tutupLaporan() {
  // Tutup jendela/tab direktori (bukan kembali ke halaman sebelumnya).
  // Catatan: window.close() hanya bekerja untuk jendela yang dibuka via window.open().
  // Untuk jendela standar, coba tutup dan jika gagal, kembali ke dashboard.
  try { window.close(); } catch (e) { window.location.replace(halamanAwal()); }
}
document.addEventListener("keydown", function (e) {
  if (e.key === "Escape") tutupLaporan();
});
</script>"""
    return f"""<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(judul)}</title>{skrip}<style>{CSS}</style>{atur}</head>
<body>
<div class="alat">
  <span class="alat-badge">BOS</span>
  <span class="alat-judul">{_esc(judul)}</span>
  <span class="sp"></span>
  {ket_html}
  <button type="button" onclick="window.print()">Cetak / Simpan PDF</button>
  <button type="button" class="garis" onclick="tutupLaporan()"
          title="Kembali ke halaman aplikasi">Tutup</button>
</div>
<div class="{kelas_sheet}">{isi}</div>
</body></html>"""


def _kop(lembaga: dict) -> str:
    """Kop Surat resmi: logo di kiri, teks di kanan (tanpa tabel, tidak bertabrakan)."""
    logo = lembaga.get('logo', '')
    img_html = (f'<div style="flex:0 0 25mm; text-align:center"><img src="{logo}" '
                f'style="max-height:22mm; max-width:25mm"></div>') if logo else '<div style="flex:0 0 0"></div>'
    return f"""<div style="display:flex; align-items:center; gap:8px; border-bottom:3px double #000;
                  padding-bottom:10px; margin-bottom:20px">
        {img_html}
        <div style="flex:1; text-align:center">
            <div style="font-size:14pt; font-weight:bold; letter-spacing:1px">{_esc(lembaga.get('yayasan', 'YAYASAN').upper())}</div>
            <div style="font-size:11pt; font-weight:bold">PENDIDIKAN KESETARAAN PONDOK PESANTREN SALAFIYAH</div>
            <div style="font-size:16pt; font-weight:bold">{_esc(lembaga.get('nama', '').upper())}</div>
            <div style="font-size:10pt; margin-top:4px">{_esc(lembaga.get('alamat', ''))} {_esc(lembaga.get('desa', ''))} {_esc(lembaga.get('kecamatan', ''))} {_esc(lembaga.get('kabupaten', ''))}</div>
        </div>
    </div>"""


def _identitas_laporan(lembaga: dict, kanan: str = "", label_nama: str | None = None,
                       sumber: str = "", dengan_npsn: bool = True,
                       baris_tambahan: list | None = None) -> str:
    """Identitas ringkas di atas laporan (tanpa kop surat)."""
    L = _lmbg(lembaga)
    label = label_nama or f"Nama {L}"
    baris = [
        (label, lembaga.get("nama")),
        ("Desa/Kelurahan", lembaga.get("desa")),
        ("Kecamatan", lembaga.get("kecamatan")),
        ("Kabupaten/Kota", lembaga.get("kabupaten")),
        ("Provinsi", lembaga.get("provinsi")),
    ]
    if dengan_npsn:
        baris.append(("NPSN", lembaga.get("npsn")))
    if sumber:
        baris.append(("Sumber Dana", sumber))
    if baris_tambahan:
        baris.extend(baris_tambahan)
    isi = "".join(
        f"<tr><td class='lbl'>{_esc(l)}</td><td class='titik'>:</td>"
        f"<td>{_esc(v or '')}</td></tr>"
        for l, v in baris
    )
    kanan_html = f'<td class="kanan-ident">{kanan}</td>' if kanan else ""
    return (f'<table class="ident-lap"><tr><td><table class="ident-kiri">{isi}</table>'
            f'</td>{kanan_html}</tr></table>')


def _kaki_laporan(judul: str, lembaga: dict, ket: str = "") -> str:
    return (f'<div class="kaki-laporan"><span>{_esc(judul)}'
            f'{(" — " + _esc(ket)) if ket else ""}</span>'
            f'<span>NPSN: {_esc(lembaga.get("npsn") or "-")} · '
            f'{_esc(lembaga.get("nama") or "")}</span></div>')



def _tempat_ttd(lembaga: dict) -> str:
    """Kota/kecamatan pada blok tanda tangan; dapat diubah di menu Identitas."""
    return (lembaga or {}).get("tempat") or "Sibreh"


def ttd(lembaga: dict, tempat: str, tanggal: str, kiri: str = "Mengetahui,",
        jabatan_kiri: str = "Kepala", nama_kiri: str | None = None,
        jabatan_kanan: str = "Bendahara", nama_kanan: str | None = None,
        rapat: bool = False, padding_kiri: str = "170px",
        padding_kanan: str = "170px") -> str:
    nama_kiri = nama_kiri or lembaga.get("kepala") or ".........................."
    nama_kanan = nama_kanan or lembaga.get("bendahara") or ".........................."
    nip_kiri = lembaga.get("nip_kepala") or ""
    nip_kanan = lembaga.get("nip_bendahara") or ""
    kelas = "ttd rapat" if rapat else "ttd"
    return f"""<table class="{kelas}"><tr>
      <td style="width:50%; text-align:left; padding-left: {padding_kiri}">{kiri}<br>{jabatan_kiri}
        <div class="garis" style="text-align:left">{_esc(nama_kiri)}</div>
        {f'NIP. {_esc(nip_kiri)}' if nip_kiri else ''}
      </td>
      <td style="width:50%; text-align:left; padding-left: {padding_kanan}">{tempat}, {tanggal}<br>{jabatan_kanan}
        <div class="garis" style="text-align:left">{_esc(nama_kanan)}</div>
        {f'NIP. {_esc(nip_kanan)}' if nip_kanan else ''}
      </td>
    </tr></table>"""


def _ttd_tunggal(lembaga: dict, tanggal: str, jabatan: str = "",
                 nama: str | None = None, nip: str | None = None,
                 materai: bool = False, rapat: bool = False) -> str:
    nama = nama if nama is not None else (lembaga.get("kepala") or "..........................")
    nip = nip if nip is not None else (lembaga.get("nip_kepala") or "")
    kelas = "ttd rapat" if rapat else "ttd"
    return f"""<table class="{kelas}"><tr><td style="width:52%"></td>
      <td style="width:48%">{_tempat_ttd(lembaga)}, {tanggal}<br>
        {jabatan or ('Kepala ' + _lmbg(lembaga) + ',')}
        {('<div class="materai">materai<br>Rp6.000</div>') if materai else ''}
        <div class="garis">{_esc(nama)}</div>
        {f'NIP. {_esc(nip)}' if nip else ''}
      </td></tr></table>"""


# --------------------------------------------------------------- identitas ---
def _lmbg(lembaga: dict) -> str:
    return (lembaga.get("jenjang") or "PKPPS").strip() or "PKPPS"


def _bops(lembaga: dict) -> str:
    return "BOP" if _lmbg(lembaga).upper().startswith("RA") else "BOS"


def _nama_bantuan(lembaga: dict) -> str:
    """Nama lengkap bantuan, mis. 'Bantuan Operasional Sekolah (BOS)'."""
    bops = _bops(lembaga)
    return ("Bantuan Operasional Pendidikan (BOP)" if bops == "BOP"
            else "Bantuan Operasional Sekolah (BOS)")


def _tahun(lembaga, p) -> int:
    return int(p.get("tahun") or lembaga.get("tahun") or date.today().year)


def _semester(lembaga, p) -> str:
    s = str(p.get("semester") or "").strip().upper()
    if s in ("2", "II", "SEMESTER II", "GENAP"):
        return "II"
    if s in ("1", "I", "SEMESTER I", "GANJIL"):
        return "I"
    # default: semester dari bulan transaksi terakhir
    return "II" if _bulan_default(None, _tahun(lembaga, p)) > 6 else "I"


def _periode(lembaga, p) -> str:
    th = _tahun(lembaga, p)
    if _semester(lembaga, p) == "I":
        return f"Januari s/d Juni {th} (Semester I)"
    return f"Juli s/d Desember {th} (Semester II)"


def _periode_pendek(lembaga, p) -> str:
    th = _tahun(lembaga, p)
    return f"Januari s/d Juni {th}" if _semester(lembaga, p) == "I" else f"Juli s/d Desember {th}"


def _tgl_laporan(lembaga, p) -> str:
    return tgl_id(p.get("tanggal") or date.today().isoformat())


def _bulan_default(con, tahun: int) -> int:
    if con is None:
        return date.today().month
    baris = [t["tanggal"] for t in store.daftar_transaksi(con, tahun)]
    if not baris:
        # Tahun yang belum berjalan dimulai dari Januari, bukan bulan
        # berjalan di komputer (mis. saat menyiapkan BKU 2027).
        return 1 if tahun > date.today().year else date.today().month
    return max(int(t[5:7]) for t in baris)


def _bulan_teks(tahun: int, bulan: int) -> str:
    return f"{BULAN[bulan]} {tahun}"


def _saldo_akhir_bulan(con, tahun: int, bulan: int) -> dict:
    akhir = calendar.monthrange(tahun, bulan)[1]
    return store.saldo_posisi(con, f"{tahun}-{bulan:02d}-{akhir:02d}")


def _dalam_semester(t: dict, semester: str) -> bool:
    try:
        bulan = int(str(t.get("tanggal"))[5:7])
    except (ValueError, TypeError):
        return True
    return bulan <= 6 if semester == "I" else bulan >= 7


def _trx_periode(con, tahun: int, semester: str) -> list[dict]:
    return [t for t in store.daftar_transaksi(con, tahun)
            if _dalam_semester(t, semester)]


def _angka_periode(con, lembaga, p) -> dict:
    """Dana diterima, realisasi, dan sisa pada semester terpilih."""
    th = _tahun(lembaga, p)
    smt = _semester(lembaga, p)
    trx = _trx_periode(con, th, smt)
    dana = sum(float(t["nilai"] or 0) for t in trx if (t.get("dari") or "") == "Pemerintah")
    real = sum(float(t["realisasi"] or 0) for t in trx)
    return {"dana": dana, "realisasi": real, "sisa": dana - real,
            "persen": (real / dana) if dana else 0}


# ------------------------------------------------------------- buku/ledger ---
def _kolom_pajak(jenis: str) -> str | None:
    j = (jenis or "").lower().replace(" ", "")
    if "ppn" in j:
        return "ppn"
    if "21" in j:
        return "pph21"
    if "23" in j:
        return "pph23"
    if "4" in j or "final" in j:
        return "pph4"
    return None


def _penutupan(con, lembaga, jenis: str, tahun: int, bulan: int, d: dict) -> str:
    """Kalimat penutupan buku pada akhir bulan."""
    akhir = calendar.monthrange(tahun, bulan)[1]
    tgl = f"{tahun}-{bulan:02d}-{akhir:02d}"
    pos = store.saldo_posisi(con, tgl)
    hari = tgl_lengkap_id(tgl)
    if jenis == "umum":
        rincian = f"""
          <tr><td>Saldo Kas Umum</td><td>:</td>
              <td class="n">Rp {rp(pos['total'])}</td></tr>
          <tr><td colspan="3" style="padding-top:3px">Terdiri dari :</td></tr>
          <tr><td>&nbsp;&nbsp;- Saldo Bank</td><td>:</td>
              <td class="n">Rp {rp(pos['bank'])}</td></tr>
          <tr><td>&nbsp;&nbsp;- Saldo Kas Tunai</td><td>:</td>
              <td class="n">Rp {rp(pos['kas'])}</td></tr>
          <tr><td colspan="3" style="padding:4px 0 0 0">
              <div style="border-top:1px solid #000; display:flex; justify-content:space-between; align-items:center;">
                  <span></span>
                  <span style="font-weight:bold; margin-top:-20px; margin-right:-15px">+</span>
              </div>
          </td></tr>
          <tr class="b"><td>Jumlah</td><td>:</td>
              <td class="n">Rp {rp(pos['total'])}</td></tr>"""
        kalimat = (f"Pada hari ini {hari}, Buku Kas Umum ditutup dengan "
                   f"keadaan/posisi sebagai berikut:")
    elif jenis == "kas":
        rincian = (f"<tr><td>Saldo Buku Kas Pembantu Tunai</td><td>:</td>"
                   f"<td class='n'>Rp {rp(d['saldo_akhir'])}</td></tr>")
        kalimat = (f"Pada hari ini {hari}, Buku Kas Pembantu Tunai ditutup dengan "
                   f"keadaan/posisi sebagai berikut:")
    elif jenis == "bank":
        rincian = (f"<tr><td>Saldo Bank</td><td>:</td>"
                   f"<td class='n'>Rp {rp(d['saldo_akhir'])}</td></tr>")
        kalimat = (f"Pada hari ini {hari}, Buku Kas Pembantu Bank ditutup dengan "
                   f"keadaan/posisi sebagai berikut:")
    else:
        return ""
    return f"""<div class="penutup">{_esc(kalimat)}
      <table>{rincian}</table></div>"""


def _target_baris_buku(con, tahun: int, bulan: int, sumber_id: int | None = None) -> int:
    """Jumlah baris transaksi terbanyak antara BKU dan buku kas Tunai.

    Dipakai supaya kotak tabel kedua buku memiliki tinggi yang sama.
    """
    return max(len(store.buku_bulanan(con, tahun, bulan, j, sumber_id=sumber_id)["baris"])
               for j in ("umum", "kas"))


def _ledger(con, lembaga, p, jenis: str) -> str:
    tahun = _tahun(lembaga, p)
    bulan = int(p.get("bulan") or _bulan_default(con, tahun))
    sumber_id = int(p.get("sumber_id")) if p.get("sumber_id") else None
    d = store.buku_bulanan(con, tahun, bulan, jenis, sumber_id=sumber_id)
    judul = {
        "umum": "BUKU KAS UMUM",
        "kas": "BUKU KAS PEMBANTU TUNAI",
        "bank": "BUKU KAS PEMBANTU BANK",
        "pajak": "BUKU PEMBANTU PAJAK",
    }[jenis]
    kode_buku = {
        "umum": "BKU", "kas": "BKU - TUNAI", "bank": "BKU - BANK",
        "pajak": "BKU - PAJAK",
    }[jenis]
    format_buku = {
        "umum": "BOS K-2", "pajak": "BOS K-3", "kas": "BOS K-4", "bank": "BOS K-5",
    }[jenis]

    if bulan == 1:
        saldo_lalu = "Saldo tahun lalu"
    elif bulan == 7:
        saldo_lalu = "Saldo semester lalu"
    else:
        saldo_lalu = "Saldo bulan lalu"

    L = _lmbg(lembaga)
    sumber = _nama_bantuan(lembaga)
    ident = f"""<table class="buku-kepala"><tr>
      <td><table class="buku-ident">
        <tr><td style="width:26mm">Nama Sekolah</td><td style="width:3mm">:</td>
            <td>{_esc(lembaga.get('nama') or '')}</td></tr>
        <tr><td>Desa</td><td>:</td>
            <td>{_esc(lembaga.get('desa') or '')}</td></tr>
        <tr><td>Kecamatan</td><td>:</td>
            <td>{_esc(lembaga.get('kecamatan') or '')}</td></tr>
        <tr><td>Kabupaten/Kota</td><td>:</td><td>{_esc(lembaga.get('kabupaten') or '')}</td></tr>
        <tr><td>Provinsi</td><td>:</td><td>{_esc(lembaga.get('provinsi') or '')}</td></tr>
        <tr><td>NPSN</td><td>:</td><td>{_esc(lembaga.get('npsn') or '')}</td></tr>
        <tr><td>Sumber Dana</td><td>:</td><td>{_esc(sumber)}</td></tr>
      </table></td>
      <td class="kanan-buku" style="text-align: left; padding-left: 90mm;">
        <div class="b">{kode_buku}</div>
        <div>BULAN : {BULAN[bulan].upper()} TAHUN : {tahun}</div>
        <div class="small">FORMAT {format_buku}</div>
      </td>
    </tr></table>"""

    if jenis == "pajak":
        th = """<tr>
          <th rowspan="2" style="width:20mm">Tanggal</th>
          <th rowspan="2" style="width:18mm">No. Bukti</th>
          <th rowspan="2">Uraian</th>
          <th colspan="5">Penerimaan / Debit</th>
          <th rowspan="2" style="width:26mm">Pengeluaran / Kredit</th>
          <th rowspan="2" style="width:24mm">Saldo</th>
        </tr>
        <tr>
          <th style="width:10mm">PPN</th>
          <th style="width:14mm">PPh 21</th>
          <th style="width:14mm">PPh 23</th>
          <th style="width:16mm">PPh 4(2)</th>
          <th style="width:18mm">SSPD</th>
        </tr>"""
        baris = []
        baris.append(
            f"<tr><td class='k'>{tgl_id(f'{tahun}-{bulan:02d}-01')}</td>"
            f"<td></td><td class='b'>{saldo_lalu}</td>"
            + "<td></td>" * 5
            + f"<td></td><td class='n b'>{rp(d['saldo_awal'])}</td></tr>"
        )
        for b in d["baris"]:
            uraian = b["uraian"]
            label = []
            if b.get("ppn"):
                label.append("PPN")
            if b.get("potongan"):
                jtax = (b.get("jenis_pajak") or "").strip()
                if not store.jenis_pajak_dihapus(jtax):
                    label.append(jtax or "PPh")
            if label:
                uraian = f"({' + '.join(label)}) - {uraian}"
            if b.get("rincian"):
                uraian += f" — {b['rincian']}"
            if b.get("ke") == "Pajak" and b.get("masa_pajak"):
                masa = str(b["masa_pajak"])
                if len(masa) == 7 and masa[4] == "-":
                    masa = f"{masa[5:7]}/{masa[:4]}"
                uraian += f" — Masa {masa}"
            kol = {"ppn": 0.0, "pph21": 0.0, "pph23": 0.0, "pph4": 0.0}
            if b.get("ppn"):
                kol["ppn"] += b["ppn"]
            if b.get("potongan"):
                jtax = (b.get("jenis_pajak") or "").strip()
                if not store.jenis_pajak_dihapus(jtax):
                    k = _kolom_pajak(jtax)
                    if k:
                        kol[k] += b["potongan"]
            sspd_val = b.get("no_sspd") if b.get("ke") == "Pajak" else ""
            baris.append(
                f"<tr><td class='k'>{tgl_id(b['tanggal'])}</td>"
                f"<td></td>"
                f"<td>{_esc(uraian)}</td>"
                f"<td class='n'>{rp(kol['ppn']) if kol['ppn'] else ''}</td>"
                f"<td class='n'>{rp(kol['pph21']) if kol['pph21'] else ''}</td>"
                f"<td class='n'>{rp(kol['pph23']) if kol['pph23'] else ''}</td>"
                f"<td class='n'>{rp(kol['pph4']) if kol['pph4'] else ''}</td>"
                f"<td class='c'>{_esc(sspd_val)}</td>"
                f"<td class='n'>{rp(b['keluar']) if b['keluar'] else ''}</td>"
                f"<td class='n'>{rp(b['saldo'])}</td></tr>"
            )
        if not d["baris"]:
            baris.append(f"<tr><td colspan='10' class='c small' "
                         "style='padding:14px'>Belum ada transaksi pada bulan ini.</td></tr>")
        total_pajak = {"ppn": 0.0, "pph21": 0.0, "pph23": 0.0, "pph4": 0.0}
        for b in d["baris"]:
            if b.get("ppn"):
                total_pajak["ppn"] += b["ppn"]
            if b.get("potongan"):
                jtax = (b.get("jenis_pajak") or "").strip()
                if not store.jenis_pajak_dihapus(jtax):
                    k = _kolom_pajak(jtax)
                    if k:
                        total_pajak[k] += b["potongan"]
        jumlah = (
            f"<tr class='b'><td colspan='3' class='c'>Jumlah bulan ini</td>"
            f"<td class='n'>{rp(total_pajak['ppn']) if total_pajak['ppn'] else ''}</td>"
            f"<td class='n'>{rp(total_pajak['pph21']) if total_pajak['pph21'] else ''}</td>"
            f"<td class='n'>{rp(total_pajak['pph23']) if total_pajak['pph23'] else ''}</td>"
            f"<td class='n'>{rp(total_pajak['pph4']) if total_pajak['pph4'] else ''}</td>"
            f"<td></td>"
            f"<td class='n'>{rp(d['jumlah_keluar'])}</td>"
            f"<td class='n'>{rp(d['saldo_akhir'])}</td></tr>"
        )
    else:
        masuk_head = "Debet" if jenis == "bank" else "Pemasukan"
        keluar_head = "Kredit" if jenis == "bank" else "Pengeluaran"
        kepala = ["Tanggal", "Kode", "Kode Rekening", "No. Bukti"]
        if jenis != "umum":
            kepala.append("Kegiatan")
        kepala += ["Uraian Transaksi", masuk_head, keluar_head, "Saldo"]
        th = "".join(
            f'<th style="width:24mm">{k}</th>'
            if jenis == "umum" and k == "Kode Rekening"
            else f"<th>{k}</th>"
            for k in kepala
        )
        baris = []
        sel_kegiatan_kosong = "" if jenis == "umum" else "<td></td>"
        baris.append(
            f"<tr><td class='k'>{tgl_id(f'{tahun}-{bulan:02d}-01')}</td>"
            f"<td></td><td></td><td></td>{sel_kegiatan_kosong}"
            f"<td class='b'>{saldo_lalu}</td>"
            f"<td></td><td></td><td class='n b'>{rp(d['saldo_awal'])}</td></tr>"
        )
        for b in d["baris"]:
            uraian = b["uraian"]
            if b.get("rincian"):
                uraian += f" — {b['rincian']}"
            # Opsi A1: kolom resmi BKU tetap, nominal mutasi dipindahkan
            # ke uraian agar tidak tampil sebagai pemasukan/pengeluaran.
            if jenis == "umum" and b.get("mutasi"):
                uraian += f" — Mutasi {b.get('arah_mutasi', '')} Rp{rp(b['mutasi'])}"
            sel_kegiatan = "" if jenis == "umum" else (
                f"<td>{_esc(store.NAMA_KATEGORI.get(b.get('kategori') or '', ''))}</td>"
            )
            baris.append(
                f"<tr><td class='k'>{tgl_id(b['tanggal'])}</td>"
                f"<td class='c'>{_esc(b.get('kategori') or '')}</td>"
                f"<td class='k'>{_esc(b.get('kode') or '')}</td>"
                f"<td class='k'>{_esc(b.get('no_bukti') or '')}</td>"
                f"{sel_kegiatan}"
                f"<td>{_esc(uraian)}</td>"
                f"<td class='n'>{rp(b['masuk']) if b['masuk'] else ''}</td>"
                f"<td class='n'>{rp(b['keluar']) if b['keluar'] else ''}</td>"
                f"<td class='n'>{rp(b['saldo'])}</td></tr>"
            )
        if not d["baris"]:
            baris.append(f"<tr><td colspan='{len(kepala)}' class='c small' "
                         "style='padding:14px'>Belum ada transaksi pada bulan ini.</td></tr>")
        if jenis in ("umum", "kas"):
            kosong = max(0, _target_baris_buku(con, tahun, bulan, sumber_id=int(p.get("sumber_id")) if p.get("sumber_id") else None) - len(d["baris"]))
            for _ in range(kosong):
                baris.append("<tr class='baris-kosong'>"
                             + "<td></td>" * len(kepala) + "</tr>")
        kolom_label = 5 if jenis == "umum" else 6
        jumlah = (
            f"<tr class='b'><td colspan='{kolom_label}' class='c'>Jumlah bulan ini</td>"
            f"<td class='n'>{rp(d['jumlah_masuk'])}</td>"
            f"<td class='n'>{rp(d['jumlah_keluar'])}</td>"
            f"<td class='n'>{rp(d['saldo_akhir'])}</td></tr>"
        )

    akhir = calendar.monthrange(tahun, bulan)[1]
    penutup = "" if jenis == "pajak" else _penutupan(con, lembaga, jenis, tahun, bulan, d)
    return f"""{ident}
      <h1 class="judul-buku">{judul}</h1>
      <table class="kecil"><thead><tr>{th}</tr></thead>
      <tbody>{''.join(baris)}{jumlah}</tbody></table>
      <div class="penutup-ttd">
      {penutup}
      {ttd(lembaga, _tempat_ttd(lembaga),
           tgl_id(f'{tahun}-{bulan:02d}-{akhir:02d}'),
           jabatan_kiri='Kepala ' + L, jabatan_kanan='Bendahara')}
      </div>
      {""}"""



def lap_bku(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    bulan = int(p.get("bulan") or _bulan_default(con, tahun))
    return bungkus("Buku Kas Umum",
                   _ledger(con, lembaga, p, "umum"),
                   f"{_bulan_teks(tahun, bulan)} · {lembaga.get('nama', '')}",
                   lanskap=True)


def lap_bp_kas(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    bulan = int(p.get("bulan") or _bulan_default(con, tahun))
    return bungkus("Buku Pembantu Kas",
                   _ledger(con, lembaga, p, "kas"),
                   _bulan_teks(tahun, bulan), lanskap=True)


def lap_bp_bank(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    bulan = int(p.get("bulan") or _bulan_default(con, tahun))
    return bungkus("Buku Pembantu Bank",
                   _ledger(con, lembaga, p, "bank"),
                   _bulan_teks(tahun, bulan), lanskap=True)


def lap_bp_pajak(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    bulan = int(p.get("bulan") or _bulan_default(con, tahun))
    return bungkus("Buku Pembantu Pajak",
                   _ledger(con, lembaga, p, "pajak"),
                   _bulan_teks(tahun, bulan), lanskap=True)


# --------------------------------------------------------------- kuitansi ---
def _sumber_dana(lembaga, p, t=None) -> str:
    th = _tahun(lembaga, p)
    if t and (t.get("nama_sumber") or "").lower().startswith("dana pihak"):
        return "Dana pihak ketiga"
    tahap_nama = (t.get("nama_tahap") or "").strip() if t else ""
    if tahap_nama:
        return f"Dana BOS {tahap_nama} Tahun {th}"
    # fallback jika transaksi tanpa tahap: pakai semester dari params
    smt = _semester(lembaga, p)
    return f"Dana BOS periode {_periode_pendek(lembaga, p)}"


def _kw_jenis(t) -> tuple[str, str]:
    """(judul, label) — penerimaan dana vs pembayaran/pengeluaran."""
    if (t.get("dari") or "").strip() == "Pemerintah":
        return "BUKTI PENERIMAAN", "Sudah diterima oleh"
    return "BUKTI PEMBAYARAN", "Sudah diterima dari"


def _penerima(t, lembaga) -> str:
    """Nama penerima yang aman; kolom sumber kadang berisi angka."""
    nama = (t.get("penerima") or "").strip()
    if not nama or nama.isdigit():
        return lembaga.get("bendahara") or "................"
    return nama


def _nama_honor(t, h, lembaga) -> str:
    """Nama penerima honor; data migrasi kadang berisi angka '1'."""
    nama = (h.get("nama") or "").strip()
    if nama and not nama.isdigit():
        return nama
    return _penerima(t, lembaga)


def _satu_kuitansi(lembaga, p, t, nomor: int | None = None) -> str:
    pot = float(t.get("potongan_hitung") or 0)
    dpp = float(t.get("nilai") or 0)
    ppn = float(t.get("ppn_hitung") or 0)
    nilai = dpp + ppn
    dibayar = nilai - pot
    penerima = _penerima(t, lembaga)
    kepala = lembaga.get("kepala") or ".........................."
    bendahara = lembaga.get("bendahara") or ".........................."
    jenis, label = _kw_jenis(t)
    penerimaan = (t.get("dari") or "").strip() == "Pemerintah"
    label_uraian = "Keterangan" if penerimaan else "Untuk pembayaran"
    isi_penerima = ("Penerima Bantuan" if penerimaan else "Penerima")
    L = _lmbg(lembaga)
    uraian = t.get("uraian") or ""
    if t.get("rincian"):
        uraian += f" — {t['rincian']}"
    tgl = tgl_id(t.get("tanggal"))
    no = t.get("no_bukti") or "-"
    catatan_potong = ""
    if ppn > 0:
        catatan_potong += (
            f"<tr><td class='lbl'>PPN</td><td class='titik'>:</td>"
            f"<td>Rp {rp(ppn)},- (ditambahkan)</td></tr>"
        )
    if pot > 0:
        catatan_potong += (
            f"<tr><td class='lbl'>Potongan Pajak</td><td class='titik'>:</td>"
            f"<td>{_esc(t.get('jenis_pajak') or 'Pajak')} Rp {rp(pot)},- "
            f"(jumlah dibayarkan Rp {rp(dibayar)},-)</td></tr>"
        )

    if penerimaan:
        kanan_bawah = f"""{_tempat_ttd(lembaga)}, {tgl}<br>{isi_penerima},
          <div class="spasi"></div>
          <div class="nama">{_esc(kepala)}</div>
          <div>NIP. {_esc(lembaga.get('nip_kepala') or '......................')}</div>"""
        blok_penerima = ""
        kiri_bawah = (f"Mengetahui,<br>Ketua Yayasan "
                      f"{_esc(lembaga.get('yayasan') or '')}"
                      f"<div class='spasi'></div>"
                      f"<div class='nama'>{_esc(lembaga.get('ketua_yayasan') or '..........................')}</div>")
    else:
        blok_penerima = f"""<table class="kw-penerima"><tr>
          <td style="width:50%"></td>
          <td class="kanan-blok" style="width:50%">
            <div>{isi_penerima},</div>
            <div class="spasi-pendek"></div>
            <div class="nama">{_esc(penerima)}</div>
          </td></tr></table>"""
        kiri_bawah = (f"Setuju Dikeluarkan,<br>Kepala {_esc(lembaga.get('nama') or '')},"
                      f"<div class='spasi'></div>"
                      f"<div class='nama'>{_esc(kepala)}</div>"
                      f"<div>NIP. {_esc(lembaga.get('nip_kepala') or '......................')}</div>")
        kanan_bawah = (f"{_tempat_ttd(lembaga)}, {tgl}<br>Bendahara,"
                       f"<div class='spasi'></div>"
                       f"<div class='nama'>{_esc(bendahara)}</div>"
                       f"<div>NIP. {_esc(lembaga.get('nip_bendahara') or '......................')}</div>")

    return f"""<div class="kuitansi">
      <div class="kw-head">
        <table class="kw-meta">
          <tr><td>No. Bukti</td><td>:</td><td><b>{_esc(no)}</b></td></tr>
          <tr><td>Tahun Anggaran</td><td>:</td><td>{_tahun(lembaga, p)}</td></tr>
        </table>
      </div>
      <div class="kw-title">KUITANSI/{jenis}</div>
      <table class="kw-isi">
        <tr><td class="lbl">{label}</td><td class="titik">:</td>
            <td>Kepala {_esc(lembaga.get('nama') or '')}</td></tr>
        <tr><td class="lbl">{_esc(L)}</td><td class="titik">:</td>
            <td>{_esc(lembaga.get('nama') or '')}</td></tr>
        <tr><td class="lbl">Desa</td><td class="titik">:</td>
            <td>{_esc(lembaga.get('desa') or '')}</td></tr>
        <tr><td class="lbl">Kecamatan</td><td class="titik">:</td>
            <td>{_esc(lembaga.get('kecamatan') or '')}</td></tr>
        <tr><td class="lbl">Kabupaten</td><td class="titik">:</td>
            <td>{_esc(lembaga.get('kabupaten') or '')}</td></tr>
        <tr><td class="lbl">Provinsi</td><td class="titik">:</td>
            <td>{_esc(lembaga.get('provinsi') or '')}</td></tr>
        <tr><td class="lbl">Jumlah Uang</td><td class="titik">:</td>
            <td class="nominal">Rp {rp(nilai)},-</td></tr>
        <tr><td class="lbl">Terbilang</td><td class="titik">:</td>
            <td><i>{_esc(store.terbilang(nilai))}</i></td></tr>
        <tr><td class="lbl">{label_uraian}</td><td class="titik">:</td>
            <td>{_esc(uraian)}</td></tr>
        {catatan_potong}
        <tr><td class="lbl">Sumber Dana</td><td class="titik">:</td>
            <td>{_esc(_sumber_dana(lembaga, p, t))}</td></tr>
      </table>
      {blok_penerima}
      <table class="kw-ttd"><tr>
        <td class="kiri-blok" style="width:50%">{kiri_bawah}</td>
        <td class="kanan-blok" style="width:50%">{kanan_bawah}</td>
      </tr></table>
    </div>"""



def lap_kuitansi(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return bungkus("Kuitansi", "<p>Pilih salah satu transaksi lebih dahulu.</p>")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return bungkus("Kuitansi", "<p>Transaksi tidak ditemukan.</p>")
    isi = _satu_kuitansi(lembaga, p, t)
    return bungkus("Kuitansi " + (t.get("no_bukti") or ""), isi,
                   t.get("uraian", "")[:60])


def lap_kuitansi_massal(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    dari = p.get("dari") or f"{tahun}-01-01"
    sampai = p.get("sampai") or f"{tahun}-12-31"
    tahap_id = p.get("tahap_id")
    data = [
        t for t in store.daftar_transaksi(con, tahun)
        if t["ke"] == "Belanja" and dari <= t["tanggal"] <= sampai
        and (not tahap_id or t.get("tahap_id") == tahap_id)
    ]
    if not data:
        return bungkus("Kuitansi Massal",
                       "<p class='tengah'>Tidak ada transaksi belanja pada rentang tanggal itu.</p>")
    bagian = []
    for t in data:
        bagian.append(f'<div class="kw-halaman">{_satu_kuitansi(lembaga, p, t)}</div>')
    total = sum(float(t["bruto"]) for t in data)
    nama_tahap = (next((x["nama"] for x in store.daftar_tahap(con)
                        if x["id"] == tahap_id), "Semua") if tahap_id else "Semua")
    muka = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>TAHUN ANGGARAN {tahun}</div>")}
      <h2 class="mt">KUMPULAN KUITANSI / BUKTI PENGELUARAN</h2>
      <div class="sub">{_nama_bantuan(lembaga)} — {_periode_pendek(lembaga, p)}</div>
      <table class="baris-info mt" style="width:100%">
        <tr><td style="width:40mm">Tahun Anggaran</td><td style="width:4mm">:</td>
            <td>{tahun}</td></tr>
        <tr><td>Periode</td><td>:</td>
            <td>{tgl_id(dari)} s.d. {tgl_id(sampai)}</td></tr>
        <tr><td>Tahap</td><td>:</td><td>{_esc(nama_tahap)}</td></tr>
        <tr><td>Jumlah kuitansi</td><td>:</td><td>{len(data)} lembar</td></tr>
        <tr><td>Total nilai</td><td>:</td><td>Rp {rp(total)},-</td></tr>
      </table>
      {ttd(lembaga, _tempat_ttd(lembaga), _tgl_laporan(lembaga, p))}
      <div class="pagebreak"></div>"""
    return bungkus("Kuitansi Massal", muka + "".join(bagian),
                   f"{len(data)} kuitansi · Rp {rp(total)}")


def _isi_sk_panitia(lembaga, p, t) -> str:
    sk = (t.get("sk_panitia") or [{}])[0]  # Ambil SK pertama
    nomor = _esc(sk.get('nomor') or '...')
    tanggal = tgl_id(sk.get('tanggal')) if sk.get('tanggal') else '...'
    tentang = _esc(sk.get('tentang') or t.get('uraian') or '...')
    
    anggota = sk.get('anggota') or []
    # Kelompokkan berdasarkan seksi atau tampilkan langsung
    # Contoh format seperti contoh docx: Menimbang, Mengingat, Memutuskan, Lampiran Susunan Panitia
    
    rows = "".join(
        f'<tr><td style="border:1px solid #000; padding:4px; text-align:center">{n}</td>'
        f'<td style="border:1px solid #000; padding:4px">{_esc(a.get("nama"))}</td>'
        f'<td style="border:1px solid #000; padding:4px">{_esc(a.get("jabatan"))}</td>'
        f'<td style="border:1px solid #000; padding:4px">{_esc(a.get("seksi"))}</td></tr>'
        for n, a in enumerate(anggota, 1)
    )

    isi = f"""
    <div style="padding:10mm; font-size:11pt; line-height:1.5">
        {_kop(lembaga)}
        <div style="text-align:center; font-weight:bold; font-size:13pt; margin-top:20px">SURAT KEPUTUSAN</div>
        <div style="text-align:center; font-weight:bold; font-size:12pt">KEPALA {_esc(lembaga.get('nama').upper())}</div>
        <div style="text-align:center; font-size:11pt; margin-top:4px">NOMOR : {nomor}</div>
        
        <div style="text-align:center; font-weight:bold; margin:20px 0">TENTANG</div>
        <div style="text-align:center; font-weight:bold; text-transform:uppercase">{tentang}</div>
        
        <div style="text-align:center; font-weight:bold; font-size:12pt; margin:20px 0">KEPALA {_esc(lembaga.get('nama').upper())},</div>
        
        <table style="width:100%; margin-top:10px">
          <tr><td style="width:15%; vertical-align:top">Menimbang</td><td style="width:2%; vertical-align:top">:</td><td style="vertical-align:top">Bahwa dalam rangka kelancaran pelaksanaan kegiatan pada {_esc(lembaga.get('nama'))}, dipandang perlu menetapkan Panitia Pelaksana yang tercantum dalam lampiran keputusan ini.</td></tr>
          <tr><td style="vertical-align:top">Mengingat</td><td style="vertical-align:top">:</td><td style="vertical-align:top">1. Undang-Undang Nomor 20 Tahun 2003 tentang Sistem Pendidikan Nasional;<br>2. Peraturan yang berlaku.</td></tr>
        </table>
        
        <div style="text-align:center; font-weight:bold; font-size:12pt; margin:20px 0">MEMUTUSKAN</div>
        
        <table style="width:100%">
          <tr><td style="width:15%; vertical-align:top">Menetapkan</td><td style="width:2%; vertical-align:top">:</td><td style="vertical-align:top"><b>KESATU</b> : Membentuk Panitia Pelaksana sebagaimana tercantum dalam lampiran keputusan ini.<br><b>KEDUA</b> : Segala biaya yang timbul dibebankan pada anggaran yang relevan.<br><b>KETIGA</b> : Keputusan ini berlaku sejak tanggal ditetapkan.</td></tr>
        </table>
        
        <div style="margin-top:20px; float:right; width:70mm; text-align:left">
            <div>Ditetapkan di : {lembaga.get('tempat') or '...'}</div>
            <div>Pada Tanggal : {tanggal}</div>
            <div style="margin-top:10px">Kepala Sekolah,</div>
            <div style="height:60px"></div>
            <div><b>{_esc(lembaga.get('kepala') or '...')}</b></div>
            <div>NIP. {_esc(lembaga.get('nip_kepala') or '...')}</div>
        </div>
        <div style="clear:both"></div>
        
        <div class="pagebreak"></div>
        
        <!-- LAMPIRAN -->
        <div style="text-align:right; font-weight:bold">LAMPIRAN : SURAT KEPUTUSAN KEPALA SEKOLAH</div>
        <div style="text-align:right">NOMOR : {nomor}</div>
        <div style="text-align:right">TANGGAL : {tanggal}</div>
        
        <div style="text-align:center; font-weight:bold; font-size:12pt; margin:20px 0">
            SUSUNAN PANITIA PELAKSANA<br>TENTANG {tentang}
        </div>
        
        <table style="width:100%; border-collapse:collapse; margin-top:15px">
          <thead><tr style="background:#f0f0f0">
            <th style="border:1px solid #000; padding:6px; width:8%">No</th>
            <th style="border:1px solid #000; padding:6px; width:35%">Nama</th>
            <th style="border:1px solid #000; padding:6px; width:30%">Jabatan dalam Panitia</th>
            <th style="border:1px solid #000; padding:6px; width:27%">Seksi / Keterangan</th>
          </tr></thead>
          <tbody>{rows}</tbody>
        </table>
        
        <div style="margin-top:30px; float:right; width:70mm; text-align:left">
            <div>Kepala Sekolah,</div>
            <div style="height:60px"></div>
            <div><b>{_esc(lembaga.get('kepala') or '...')}</b></div>
            <div>NIP. {_esc(lembaga.get('nip_kepala') or '...')}</div>
        </div>
        <div style="clear:both"></div>
    </div>
    """
    return isi


def lap_sk_panitia(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return bungkus("SK Panitia", "<p>Pilih transaksi yang punya SK Panitia.</p>")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return bungkus("SK Panitia", "<p>Transaksi tidak ditemukan.</p>")
    if not (t.get("sk_panitia") or []):
        return bungkus("SK Panitia", f"<p>Transaksi {t.get('no_bukti')} belum diaktifkan SK Panitianya.</p>")
    return bungkus("SK Panitia", _isi_sk_panitia(lembaga, p, t))


def _isi_surat_tugas(lembaga, p, t) -> str:
    no_st = (t.get("no_surat_tugas") or "").strip()
    tgl_st = (t.get("tgl_surat_tugas") or "").strip()
    keperluan = (t.get("st_keperluan") or "").strip() or (t.get("uraian") or "")
    hari = (t.get("st_hari") or "").strip() or (tgl_id(tgl_st) if tgl_st else "...")
    tempat = (t.get("st_tempat") or "").strip() or "..."
    penerima_list = t.get("surat_tugas_penerima") or []
    if not penerima_list:
        penerima_html = f"<tr><td>{_esc(t.get('penerima') or '...')}</td><td>-</td><td>-</td></tr>"
    else:
        penerima_html = "".join(
            f"<tr><td>{_esc(s['nama'])}</td><td>{_esc(s['nip'])}</td><td>{_esc(s['jabatan'])}</td></tr>"
            for s in penerima_list
        )

    isi = f"""
    <div style="padding:10mm;">
        {_kop(lembaga)}
        <div style="text-align:center; font-weight:bold; font-size:14pt; text-decoration:underline; margin-top:15px">SURAT TUGAS</div>
        <div style="text-align:center">Nomor: {no_st}</div>
        <div style="margin-top:20px">
            Yang bertanda tangan di bawah ini Kepala {_esc(lembaga.get('nama'))}, dengan ini menugaskan kepada:
        </div>
        <table style="width:100%; border-collapse:collapse; margin-top:12px">
          <thead><tr style="background:#f0f0f0">
            <th style="border:1px solid #000; padding:6px; width:10%">No</th>
            <th style="border:1px solid #000; padding:6px; width:35%">Nama</th>
            <th style="border:1px solid #000; padding:6px; width:25%">NIP</th>
            <th style="border:1px solid #000; padding:6px; width:30%">Jabatan</th>
          </tr></thead>
          <tbody>{"".join(f'<tr><td style="border:1px solid #000; padding:4px; text-align:center">{n}</td><td style="border:1px solid #000; padding:4px">{_esc(s["nama"])}</td><td style="border:1px solid #000; padding:4px">{_esc(s["nip"])}</td><td style="border:1px solid #000; padding:4px">{_esc(s["jabatan"])}</td></tr>' for n, s in enumerate(penerima_list, 1))}</tbody>
        </table>
        <div style="margin-top:16px; line-height:1.8">
          <div style="display:flex"><span style="width:30mm">Keperluan</span><span>: {_esc(keperluan)}</span></div>
          <div style="display:flex"><span style="width:30mm">Tanggal</span><span>: {_esc(hari)}</span></div>
          <div style="display:flex"><span style="width:30mm">Tempat</span><span>: {_esc(tempat)}</span></div>
        </div>
        <div style="margin-top:40px">Demikian surat tugas ini dibuat untuk dilaksanakan dengan penuh tanggung jawab.</div>
        <div style="margin-top:20px; float:right; width:70mm; text-align:left">
            <div>{lembaga.get('tempat') or '...'}, {tgl_id(tgl_st) if tgl_st else '...'}</div>
            <div>Kepala Sekolah</div>
            <div style="height:60px"></div>
            <div><b>{_esc(lembaga.get('kepala') or '...')}</b></div>
            <div>NIP. {_esc(lembaga.get('nip_kepala') or '...')}</div>
        </div>
        <div style="clear:both"></div>
    </div>
    """
    return isi


def lap_surat_tugas(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return bungkus("Surat Tugas", "<p>Pilih transaksi yang punya surat tugas.</p>")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return bungkus("Surat Tugas", "<p>Transaksi tidak ditemukan.</p>")
    if not (t.get("no_surat_tugas") or "").strip():
        return bungkus("Surat Tugas", f"<p>Transaksi {t.get('no_bukti')} belum diaktifkan surat tugasnya.</p>")
    return bungkus("Surat Tugas", _isi_surat_tugas(lembaga, p, t))


# ----------------------------------------------------------------- faktur ---
def _isi_faktur(lembaga, p, t, dengan_st: bool = True) -> str:
    item = t.get("faktur_item") or []
    no_st = (t.get("no_surat_tugas") or "").strip()
    total = sum(float(i["qty"]) * float(i["harga"]) for i in item)
    baris = "".join(
        f"<tr>"
        f"  <td class='c' style='text-align:center'>{n}</td>"
        f"  <td class='c' style='text-align:left'>{_esc(i['nama'])}</td>"
        f"  <td class='c' style='text-align:center'>{i['qty']:g}</td>"
        f"  <td class='c' style='text-align:center'>{i['satuan']}</td>"
        f"  <td class='n' style='text-align:right'>{rp(i['harga'])}</td>"
        f"  <td class='n' style='text-align:right'>{rp(float(i['qty']) * float(i['harga']))}</td>"
        f"</tr>"
        for n, i in enumerate(item, 1)
    )
    penyedia = t.get("penyedia") or "..........................................."
    alamat_toko = t.get("toko_alamat") or "............................................"
    telp_toko = t.get("toko_telp") or "...................."
    tahun = _tahun(lembaga, p)
    no_faktur = (t.get("no_faktur") or "").strip() or f"......../FAKTUR/{tahun}"
    tgl_st = (t.get("tgl_surat_tugas") or "").strip()
    
    # Fungsi cetak surat tugas
    def cetak_st():
        if not dengan_st or not no_st: return ""
        keperluan = (t.get("st_keperluan") or "").strip() or (t.get("uraian") or "")
        hari = (t.get("st_hari") or "").strip() or (tgl_id(tgl_st) if tgl_st else "...")
        tempat = (t.get("st_tempat") or "").strip() or "..."
        penerima_list = t.get("surat_tugas_penerima") or []
        if not penerima_list:
            penerima_html = f"<tr><td>{_esc(t.get('penerima') or '...')}</td><td>-</td><td>-</td></tr>"
        else:
            penerima_html = "".join(
                f"<tr><td>{_esc(s['nama'])}</td><td>{_esc(s['nip'])}</td><td>{_esc(s['jabatan'])}</td></tr>"
                for s in penerima_list
            )
        return f"""
        <div style="page-break-after:always; padding:20mm;">
            <div style="text-align:center; font-weight:bold; font-size:14pt; text-decoration:underline">SURAT TUGAS</div>
            <div style="text-align:center">Nomor: {no_st}</div>
            <div style="margin-top:20px">
                Yang bertanda tangan di bawah ini Kepala {_esc(lembaga.get('nama'))}, dengan ini menugaskan kepada:
            </div>
            <table style="width:100%; border-collapse:collapse; margin-top:12px">
              <thead><tr style="background:#f0f0f0">
                <th style="border:1px solid #000; padding:6px; width:45%">Nama</th>
                <th style="border:1px solid #000; padding:6px; width:25%">NIP</th>
                <th style="border:1px solid #000; padding:6px; width:30%">Jabatan</th>
              </tr></thead>
              <tbody>{penerima_html}</tbody>
            </table>
            <div style="margin-top:16px; line-height:1.6">
              <div style="display:flex"><span style="width:30mm">Keperluan</span><span>: {_esc(keperluan)}</span></div>
              <div style="display:flex"><span style="width:30mm">Tanggal</span><span>: {_esc(hari)}</span></div>
              <div style="display:flex"><span style="width:30mm">Tempat</span><span>: {_esc(tempat)}</span></div>
            </div>
            <div style="margin-top:40px">Demikian surat tugas ini dibuat untuk dilaksanakan dengan penuh tanggung jawab.</div>
            <div style="margin-top:20px; float:right; width:70mm; text-align:left">
                <div>{lembaga.get('tempat') or '...'}, {tgl_id(tgl_st) if tgl_st else '...'}</div>
                <div>Kepala Sekolah</div>
                <div style="height:60px"></div>
                <div><b>{_esc(lembaga.get('kepala') or '...')}</b></div>
                <div>NIP. {_esc(lembaga.get('nip_kepala') or '...')}</div>
            </div>
            <div style="clear:both"></div>
        </div>
        """

    st_info = f"""<div style="margin-top:6px; font-size:9pt; font-style:italic">Surat Tugas No. {no_st} {f"tanggal {tgl_id(tgl_st)}" if tgl_st else ""}</div>""" if no_st else ""
    toko_kop = f"""<div class="faktur-kop">
      <div>
        <div class="toko">{_esc(penyedia)}</div>
        <div class="alamat">{_esc(alamat_toko)}<br>Telp. {_esc(telp_toko)}</div>
      </div>
      <div class="kanan">
        <div><b>Kepada Yth.</b><br>{_esc(lembaga.get('nama') or '')}<br>
          {_esc(lembaga.get('alamat') or '')} {_esc(lembaga.get('desa') or '')}<br>
          {_esc(lembaga.get('kecamatan') or '')} — {_esc(lembaga.get('kabupaten') or '')}</div>
      </div>
    </div>"""

    nomor_faktur = f"""<div class="mt6">No. {_esc(no_faktur)}</div>"""

    isi = f"""{cetak_st()}{toko_kop}
      {nomor_faktur}
      <h2 class="mt">FAKTUR / NOTA</h2>
      <table class="kecil mt" style="table-layout:fixed;">
        <thead><tr>
          <th style="width:6mm; text-align:center; vertical-align:middle;">No.</th>
          <th style="width:34mm; text-align:center; vertical-align:middle;">Nama Barang</th>
          <th style="width:10mm; text-align:center; vertical-align:middle;">Kuantitas</th>
          <th style="width:10mm; text-align:center; vertical-align:middle;">Satuan</th>
          <th style="width:14mm; text-align:center; vertical-align:middle;">Harga Satuan<br>(Rp)</th>
          <th style="width:14mm; text-align:center; vertical-align:middle;">Jumlah<br>(Rp)</th>
        </tr></thead>
        <tbody>{baris}
          <tr class="b"><td colspan="5" style="text-align:right; padding-right:8px;">Total</td><td class="n">{rp(total)}</td></tr>
        </tbody>
      </table>
      <div class="mt small">Terbilang: <i>{store.terbilang(total)}</i></div>
      {ttd(lembaga, _tempat_ttd(lembaga), tgl_id(t['tanggal']), kiri='Hormat kami,',
           jabatan_kiri=_esc(penyedia), nama_kiri='..........................',
           jabatan_kanan='Penerima,', nama_kanan=lembaga.get('bendahara') or '')}
      {""}"""
    return isi


def lap_faktur(con, lembaga, p):
    tid = p.get("id")
    if not tid:
        return bungkus("Faktur", "<p>Pilih salah satu transaksi lebih dahulu.</p>")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return bungkus("Faktur", "<p>Transaksi tidak ditemukan.</p>")
    if not (t.get("faktur_item") or []):
        return bungkus("Faktur", f"<p>Transaksi {t.get('no_bukti')} belum punya rincian faktur. "
                                 "Isi dulu di form transaksi (bagian Faktur/Nota).</p>")
    penyedia = t.get("penyedia") or "..........................................."
    return bungkus("Faktur " + (t.get("no_bukti") or ""), _isi_faktur(lembaga, p, t), penyedia)


# ------------------------------------------------------------ daftar honor ---
def _isi_honor(lembaga, p, t, tahun: int | None = None) -> str:
    tahun = tahun or _tahun(lembaga, p)
    penerima = t.get("honor_penerima") or [{
        "nama": _penerima(t, lembaga), "jabatan": "",
        "volume": 1, "satuan": "OB",
        "bruto": t["bruto"], "potongan": t.get("potongan_hitung") or 0,
    }]
    baris = []
    total_bruto = total_pot = 0.0
    for n, h in enumerate(penerima, 1):
        bruto = float(h["bruto"] or 0)
        pot = float(h["potongan"] or 0)
        vol = float(h.get("volume") or 1)
        _hs = float(h.get("harga_satuan") or 0)
        harga_satuan = _hs if _hs > 0 else (bruto / vol if vol else bruto)
        total_bruto += bruto
        total_pot += pot
        baris.append(
            f"<tr><td class='c'>{n}</td><td>{_esc(_nama_honor(t, h, lembaga))}</td>"
            f"<td>{_esc(h.get('jabatan') or '')}</td>"
            f"<td class='c'>{vol:g}</td>"
            f"<td class='c'>{_esc(h.get('satuan') or 'OB')}</td>"
            f"<td class='n'>{rp(harga_satuan)}</td>"
            f"<td class='n'>{rp(bruto)}</td>"
            f"<td class='n'>{rp(pot) if pot else '-'}</td>"
            f"<td class='n b'>{rp(bruto - pot)}</td>"
            f"<td style='height:14mm'></td></tr>"
        )
    label_pajak = t.get("jenis_pajak") or "Pajak"
    uraian = (t.get("uraian") or "")
    if t.get("rincian"):
        uraian += " — " + str(t.get("rincian"))
    ident = _identitas_laporan(
        lembaga,
        kanan=f"<div class='b'>TAHUN ANGGARAN {tahun}</div>",
        dengan_npsn=False,
        baris_tambahan=[
            ("No. Bukti", t.get("no_bukti") or ""),
            ("Kode Rekening", t.get("kode") or ""),
            ("Uraian", uraian),
        ],
    )
    return f"""<div class="honor-hal">
          <h1>DAFTAR PENERIMA</h1>
          {ident}
          <table class="kecil" style="margin-top:10px">
            <thead><tr><th style="width:8mm">No.</th><th style="width:26mm">Nama</th>
            <th style="width:16mm">Jabatan</th><th style="width:11mm">Volume</th>
            <th style="width:11mm">Satuan</th>
            <th style="width:21mm">Harga Satuan (Rp)</th>
            <th style="width:21mm">Jumlah (Rp)</th>
            <th style="width:17mm">{_esc(label_pajak)} (Rp)</th>
            <th style="width:21mm">Jumlah Terima (Rp)</th>
            <th style="width:26mm">Tanda Tangan</th></tr></thead>
            <tbody>{''.join(baris)}
              <tr class="b"><td colspan="6" class="c">Jumlah</td>
              <td class="n">{rp(total_bruto)}</td>
              <td class="n">{rp(total_pot) if total_pot else '-'}</td>
              <td class="n">{rp(total_bruto - total_pot)}</td>
              <td></td></tr>
            </tbody></table>
          {ttd(lembaga, _tempat_ttd(lembaga), tgl_id(t.get('tanggal')),
               jabatan_kiri='Kepala ' + _esc(_lmbg(lembaga)), jabatan_kanan='Bendahara',
               padding_kiri='150px')}
        </div>"""


def lap_honor(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    tahap_id = p.get("tahap_id")
    data = [
        t for t in store.daftar_transaksi(con, tahun)
        if t.get("honor") and t["ke"] == "Belanja"
        and (not tahap_id or t.get("tahap_id") == tahap_id)
    ]
    if p.get("id"):
        satu = store.ambil_transaksi(con, int(p["id"]))
        if satu:
            data = [satu]
    else:
        data = [store.ambil_transaksi(con, t["id"]) for t in data]
        data = [t for t in data if t]
    if not data:
        return bungkus("Daftar Penerima",
                       "<p class='tengah'>Belum ada transaksi honorarium yang ditandai.</p>")

    bagian = []
    total_orang = 0
    for t in data:
        bagian.append(_isi_honor(lembaga, p, t, tahun))
        total_orang += len(t.get("honor_penerima") or [1])

    isi = "".join(bagian)
    return bungkus("Daftar Penerima", isi,
                   f"{len(data)} transaksi · {total_orang} penerima")


# ------------------------------------------------------------- paket SPJ ---
def lap_paket(con, lembaga, p):
    """Satu halaman cetak berisi semua dokumen SPJ yang tersedia.

    Urutan: Surat Tugas, SK Panitia, Faktur/Nota, Daftar Penerima (honor),
    lalu Kuitansi. Setiap dokumen dipisah dengan pemisah halaman.
    """
    tid = p.get("id")
    if not tid:
        return bungkus("Paket SPJ", "<p>Pilih salah satu transaksi lebih dahulu.</p>")
    t = store.ambil_transaksi(con, int(tid))
    if not t:
        return bungkus("Paket SPJ", "<p>Transaksi tidak ditemukan.</p>")

    dokumen = []
    if (t.get("no_surat_tugas") or "").strip():
        dokumen.append(_isi_surat_tugas(lembaga, p, t))
    if t.get("sk_panitia"):
        dokumen.append(_isi_sk_panitia(lembaga, p, t))
    if t.get("faktur_item"):
        dokumen.append(_isi_faktur(lembaga, p, t, dengan_st=False))
    if t.get("honor"):
        dokumen.append(_isi_honor(lembaga, p, t))
    if t.get("kuitansi"):
        dokumen.append(_satu_kuitansi(lembaga, p, t))

    if not dokumen:
        isi = (
            f"<h2 class='mt'>PAKET SPJ</h2>"
            f"<p class='tengah'>Transaksi {_esc(t.get('no_bukti') or '')} belum "
            "memiliki dokumen yang siap dicetak.<br>"
            "Tandai kuitansi, faktur/nota, surat tugas, atau daftar penerima "
            "pada transaksi tersebut, lalu coba lagi.</p>"
        )
        return bungkus("Paket SPJ", isi, t.get("no_bukti") or "")

    isi = "".join(
        f'<div class="paket-halaman">{fragmen}</div>' for fragmen in dokumen
    )
    ket = f"{len(dokumen)} dokumen"
    if t.get("no_bukti"):
        ket += f" · {t['no_bukti']}"
    return bungkus("Paket SPJ", isi, ket)


# --------------------------------------------------------- buku aset/inven ---
def lap_aset(con, lembaga, p):
    data = store.daftar_aset(con)
    baris = "".join(
        f"<tr><td class='c'>{n}</td><td class='k'>{_esc(a.get('kode') or '')}</td>"
        f"<td>{_esc(a['nama'])}</td><td class='c'>{a['jumlah']:g}</td><td class='c'>{_esc(a['satuan'])}</td>"
        f"<td class='n'>{rp(a['harga'])}</td><td class='n'>{rp(float(a['jumlah']) * float(a['harga']))}</td>"
        f"<td>{_esc(a.get('lokasi') or '')}</td><td class='c'>{_esc(a.get('kondisi') or '')}</td>"
        f"<td class='c k'>{tgl_id(a['tanggal']) if a.get('tanggal') else ''}</td></tr>"
        for n, a in enumerate(data, 1)
    )
    total = sum(float(a["jumlah"]) * float(a["harga"]) for a in data)
    if not data:
        baris = ("<tr><td colspan='10' class='c small' style='padding:16px'>"
                 "Belum ada data aset. Tambahkan di menu <b>Aset &amp; Inventaris</b>.</td></tr>")
    isi = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>TAHUN ANGGARAN {_tahun(lembaga, p)}</div>")}
      <h1>BUKU ASET / INVENTARIS</h1>
      <div class="sub">Tahun Anggaran {_tahun(lembaga, p)}</div>
      <table class="kecil">
        <thead><tr><th style="width:9mm">No.</th><th style="width:20mm">Kode</th>
        <th>Nama Barang</th><th style="width:14mm">Jml</th><th style="width:15mm">Satuan</th>
        <th style="width:22mm">Harga (Rp)</th><th style="width:25mm">Total (Rp)</th>
        <th style="width:26mm">Lokasi</th><th style="width:16mm">Kondisi</th>
        <th style="width:22mm">Tgl Perolehan</th></tr></thead>
        <tbody>{baris}
          <tr class="b"><td colspan="6" class="c">Jumlah</td>
          <td class="n">{rp(total)}</td><td colspan="3"></td></tr>
        </tbody></table>
      {ttd(lembaga, _tempat_ttd(lembaga), _tgl_laporan(lembaga, p))}
      {""}"""
    return bungkus("Buku Aset / Inventaris", isi, f"{len(data)} barang")


# ------------------------------------------------------------ checklist SPJ ---
def lap_checklist(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    tahap_id = p.get("tahap_id")
    kes = store.kesiapan_lpj(con, tahun, semua=True, tahap_id=tahap_id)
    rd = kes["ringkasan_dokumen"]
    jumlah_belanja = rd["jumlah_belanja"]
    n_kuitansi = rd["jumlah_kuitansi"]
    non_honor = rd["jumlah_non_honor"]
    n_faktur = rd["jumlah_faktur"]
    n_foto = rd["jumlah_foto"]
    n_honor = rd["jumlah_honor"]
    n_sspd = len([t for t in store.daftar_transaksi(con, tahun) if t["ke"] == "Pajak"])
    pajak = store.pajak_terutang(con, tahun)
    sisa_pajak = sum(d["terutang"] for d in pajak)
    aset = len(store.daftar_aset(con))

    def baris(no, nama, ada, ket=""):
        return (f"<tr><td class='c'>{no}</td><td>{nama}</td>"
                f"<td class='c'><span class='cek'></span></td>"
                f"<td class='c'>{'Ada' if ada else '<span style=\"color:#b00\">Belum</span>'}</td>"
                f"<td>{ket}</td></tr>")

    isi = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>CHECKLIST SPJ</div><div>TAHUN {tahun}</div>")}
      <h1>CHECKLIST KELENGKAPAN SPJ</h1>
      <div class="sub">Dana {_bops(lembaga)} Tahun Anggaran {tahun}
      {('— ' + next((x['nama'] for x in store.daftar_tahap(con) if x['id'] == tahap_id), '')) if tahap_id else ''}</div>
      <table class="kecil">
        <thead><tr><th style="width:9mm">No.</th><th>Kelengkapan</th>
        <th style="width:14mm">Cek</th><th style="width:22mm">Status</th>
        <th style="width:60mm">Keterangan</th></tr></thead>
        <tbody>
          {baris(1, "SK Penetapan Penerima Dana BOS", True, "Arsip sekolah")}
          {baris(2, "Rencana Kegiatan dan Anggaran Sekolah (RKAS)", True, "Menu Anggaran")}
          {baris(3, "Buku Kas Umum (BKU)", True, "Menu Laporan")}
          {baris(4, "Buku Pembantu Kas Tunai", True, "Menu Laporan")}
          {baris(5, "Buku Pembantu Bank", True, "Menu Laporan")}
          {baris(6, "Buku Pembantu Pajak", True, "Menu Laporan")}
          {baris(7, "Rekapitulasi Realisasi Anggaran", True, "Menu Laporan")}
          {baris(8, "Bukti pengeluaran / kuitansi", n_kuitansi > 0,
                 f"{n_kuitansi} dari {jumlah_belanja} transaksi ditandai")}
          {baris(9, "Faktur / nota toko", n_faktur > 0,
                 f"{n_faktur} dari {non_honor} transaksi non-honor")}
          {baris(10, "Daftar penerimaan honorarium", n_honor > 0, f"{n_honor} transaksi")}
          {baris(11, "Bukti setor pajak (SSPD)", sisa_pajak <= 0.5 and n_sspd > 0,
                 f"{n_sspd} setoran; terutang Rp {rp(sisa_pajak)}")}
          {baris(12, "Buku aset / inventaris", aset > 0, f"{aset} barang")}
          {baris(13, "Dokumentasi kegiatan (foto)", n_foto > 0, f"{n_foto} transaksi")}
          {baris(14, "Laporan Pertanggungjawaban (LPJ)", True, "Cover + rekap + lampiran")}
        </tbody></table>
      <div class="catatan">Status "Ada/Belum" dihitung otomatis dari data yang sudah diinput.
      Kolom Cek untuk dicentang manual saat verifikasi berkas fisik.</div>
      {ttd(lembaga, _tempat_ttd(lembaga), _tgl_laporan(lembaga, p))}
      {""}"""
    return bungkus("Checklist Kelengkapan SPJ", isi, f"{jumlah_belanja} transaksi")


# ------------------------------------------------------------------ rekap ---
def lap_rekap(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    tahap_id = p.get("tahap_id")
    rekap_tahap = store.rekap_per_tahap(con, tahun)
    rekap_kat = store.rekap_per_kategori(con, tahun, tahap_id)
    pohon = store.pohon_anggaran(con, tahun)
    r = store.ringkasan(con, tahun)

    th = "".join(
        f"<tr><td>{_esc(x['nama'])}</td><td class='n'>{rp(x['anggaran'])}</td>"
        f"<td class='n'>{rp(x['realisasi'])}</td><td class='n'>{rp(x['sisa'])}</td>"
        f"<td class='c'>{persen(x['persen'])}</td></tr>"
        for x in rekap_tahap
    )
    kategori = "".join(
        f"<tr><td class='c'>{x['kode']}</td><td>{_esc(x['nama'])}</td>"
        f"<td class='n'>{rp(x['anggaran'])}</td><td class='n'>{rp(x['realisasi'])}</td>"
        f"<td class='n'>{rp(x['sisa'])}</td><td class='c'>{persen(x['persen'])}</td></tr>"
        for x in rekap_kat if x["anggaran"] or x["realisasi"]
    )
    detail = []
    for b in pohon:
        if not (b["anggaran"] or b["realisasi"]):
            continue
        kelas = "b" if b["jenis"] == "kelompok" else ""
        nama = ("&nbsp;" * 3 * b["level"]) + _esc(b["nama"])
        detail.append(
            f"<tr class='{kelas}'>"
            f"<td class='k' style='font-size:8pt'>{_esc(b['kode'])}</td><td>{nama}</td>"
            f"<td class='n'>{rp(b['anggaran'])}</td><td class='n'>{rp(b['realisasi'])}</td>"
            f"<td class='n'>{rp(b['sisa'])}</td><td class='c'>{persen(b['persen'])}</td></tr>"
        )

    isi = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>TAHUN ANGGARAN {tahun}</div>")}
      <h1>REKAPITULASI REALISASI ANGGARAN {_bops(lembaga)}</h1>
      <div class="sub">Tahun Anggaran {tahun}
      {('— ' + next((x['nama'] for x in store.daftar_tahap(con) if x['id'] == tahap_id), '')) if tahap_id else ''}</div>

      <h3 class="mt6" style="text-align:left">A. Rekap per Tahap</h3>
      <table class="kecil">
        <thead><tr><th>Tahap</th><th class="n" style="width:32mm">Anggaran (Rp)</th>
        <th class="n" style="width:32mm">Realisasi (Rp)</th><th class="n" style="width:30mm">Sisa (Rp)</th>
        <th style="width:20mm">%</th></tr></thead>
        <tbody>{th}
          <tr class="b"><td>Total</td><td class="n">{rp(r['total_pagu'])}</td>
          <td class="n">{rp(r['total_realisasi'])}</td><td class="n">{rp(r['sisa_pagu'])}</td>
          <td class="c">{persen(r['persen'])}</td></tr>
        </tbody></table>

      <h3 class="mt" style="text-align:left">B. Rekap per Komponen</h3>
      <table class="kecil">
        <thead><tr><th style="width:12mm">Kode</th><th>Komponen</th>
        <th class="n" style="width:30mm">Anggaran (Rp)</th>
        <th class="n" style="width:30mm">Realisasi (Rp)</th>
        <th class="n" style="width:28mm">Sisa (Rp)</th><th style="width:18mm">%</th></tr></thead>
        <tbody>{kategori}</tbody></table>

      <h3 class="mt" style="text-align:left">C. Rincian per Rekening</h3>
      <table class="kecil">
        <thead><tr><th style="width:18mm">Kode</th><th>Uraian</th>
        <th class="n" style="width:28mm">Anggaran (Rp)</th>
        <th class="n" style="width:28mm">Realisasi (Rp)</th>
        <th class="n" style="width:26mm">Sisa (Rp)</th><th style="width:16mm">%</th></tr></thead>
        <tbody>{''.join(detail)}</tbody></table>

      <div class="info mt small">Ringkasan: saldo awal Rp {rp(r['saldo_awal_total'])} ·
        dana diterima Rp {rp(r['dana_diterima'])} · realisasi Rp {rp(r['total_realisasi'])} ·
        saldo kas Rp {rp(r['saldo_kas'])} · saldo bank Rp {rp(r['saldo_bank'])} ·
        pajak terutang Rp {rp(r['pajak_terutang'])}.</div>
      {ttd(lembaga, _tempat_ttd(lembaga), _tgl_laporan(lembaga, p))}
      {""}"""
    return bungkus("Rekapitulasi Realisasi Anggaran", isi, f"Tahun {tahun}")


# ------------------------------------------------------------------ cover ---
def lap_cover(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    L = _lmbg(lembaga)

    def baris(label, nilai):
        return (f"<tr><td style='width:36mm'>{label}</td><td style='width:4mm'>:</td>"
                f"<td>{_esc(nilai or '')}</td></tr>")

    ident = f"""<table class="baris-info" style="width:86%;margin:0 auto;font-size:11pt">
      {baris('Nama Sekolah', lembaga.get('nama'))}
      {baris('NPSN', lembaga.get('npsn'))}
      {baris('NSM', lembaga.get('nsm'))}
      {baris('Alamat', lembaga.get('alamat'))}
      {baris('Desa', lembaga.get('desa'))}
      {baris('Kecamatan', lembaga.get('kecamatan'))}
      {baris('Kabupaten', lembaga.get('kabupaten'))}
      {baris('Provinsi', lembaga.get('provinsi'))}
      {baris('No. Rekening', lembaga.get('no_rekening'))}
      {baris('Nama Rekening', lembaga.get('nama_rekening'))}
      {baris('Nama Bank', lembaga.get('bank'))}
      {baris('NPWP', lembaga.get('npwp'))}
      {baris('Email ' + L, lembaga.get('email'))}
      {baris('Website/Blog', lembaga.get('website'))}
    </table>"""

    isi = f"""
      <div style="height:18mm"></div>
      <h1 style="font-size:19pt;line-height:1.4">LAPORAN PERTANGGUNGJAWABAN (LPJ)<br>
        PENGGUNAAN DANA<br>
        BANTUAN OPERASIONAL {'PENDIDIKAN (BOP)' if _bops(lembaga) == 'BOP' else 'SEKOLAH (BOS)'}</h1>
      <div class="sub" style="font-size:12.5pt;margin-top:10px">{_periode_pendek(lembaga, p)}</div>
      <div class="sub" style="font-size:13pt">TAHUN ANGGARAN {tahun}</div>
      <div style="height:14mm"></div>
      {ident}
      <div style="height:10mm"></div>
      <div class="tengah small" style="font-size:9pt;color:#555">
        Berkas ini disusun dari data pembukuan aplikasi BOS PKPPS.
      </div>"""
    return bungkus("Cover LPJ", isi, f"Tahun {tahun}")


# ------------------------------------------------------- surat pernyataan ---
def _identitas_surat(lembaga: dict) -> str:
    L = _lmbg(lembaga)
    alamat = ", ".join(x for x in [lembaga.get("alamat"), lembaga.get("desa"),
                                   lembaga.get("kecamatan"), lembaga.get("kabupaten")] if x)
    return f"""<table class="baris-info" style="margin-left:6mm;width:calc(100% - 6mm)">
      <tr><td style="width:44mm">Nama</td><td style="width:4mm">:</td>
          <td>{_esc(lembaga.get('kepala') or '..........................')}</td></tr>
      <tr><td>Jabatan</td><td>:</td><td>Kepala {_esc(L)}</td></tr>
      <tr><td>Nama Satuan Pendidikan</td><td>:</td>
          <td>{_esc(lembaga.get('nama') or '')}</td></tr>
      <tr><td>Alamat Satuan Pendidikan</td><td>:</td><td>{_esc(alamat)}</td></tr>
    </table>"""


def _paragraf_dana(lembaga, p, angka) -> str:
    satker = lembaga.get("satker") or "................"
    no_terima = lembaga.get("no_penerimaan") or "................"
    no_sppb = lembaga.get("no_sppb") or "................"
    dana = angka["dana"]
    return (f"Berdasarkan surat keputusan Pejabat Pembuat Komitmen Kantor Kementerian "
            f"Agama {_esc(satker)} Nomor {_esc(no_terima)} dan Perjanjian Kerja Sama antara "
            f"Kantor Kementerian Agama {_esc(satker)} dan {_esc(lembaga.get('nama') or '')} "
            f"nomor {_esc(no_sppb)} mendapatkan dana Bantuan Operasional "
            f"{'Pendidikan' if _bops(lembaga) == 'BOP' else 'Sekolah'} sebesar "
            f"Rp{rp(dana)},- ({_esc(store.terbilang(dana))}).")


def _paragraf_sisa(angka) -> str:
    sisa = max(float(angka.get("sisa") or 0), 0.0)
    if sisa <= 0.5:
        return ("Telah menyetorkan sisa dana bantuan ke Kas Negara sebesar Rp0,- "
                "(nol rupiah) sebagaimana Bukti Penerimaan Negara (BPN).")
    return (f"Sisa dana bantuan sebesar Rp{rp(sisa)},- "
            f"({_esc(store.terbilang(sisa))}) masih tersimpan dan akan "
            f"dipertanggungjawabkan pada laporan tahap berikutnya sesuai ketentuan.")


def _rincian_dana(lembaga, p, angka, dengan_kurung=False) -> str:
    dana = angka["dana"]
    real = angka["realisasi"]
    sisa = angka["sisa"]
    def rp_kurung(n):
        teks = f"Rp{rp(n)},-"
        return f"{teks}<br>({_esc(store.terbilang(n))})" if dengan_kurung else teks
    return f"""<table class="rincian">
      <tr><td style="width:6mm">a.</td><td style="width:78mm">Jumlah total dana yang telah diterima</td>
          <td style="width:4mm">:</td><td>{rp_kurung(dana)}</td></tr>
      <tr><td>b.</td><td>Jumlah total dana yang dipergunakan</td>
          <td>:</td><td>{rp_kurung(real)}</td></tr>
      <tr><td>c.</td><td>Jumlah total dana sisa</td>
          <td>:</td><td>{rp_kurung(sisa)}</td></tr>
    </table>"""


def lap_sptb(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    angka = _angka_periode(con, lembaga, p)
    smt = _semester(lembaga, p)
    bulan_akhir = "Juni" if smt == "I" else "Desember"
    tahap_romawi = "I (satu)" if smt == "I" else "II (dua)"
    bops = _bops(lembaga)
    isi = f"""
      <div class="tengah small" style="text-align:right;margin-top:-2px">
        FORMULIR {bops}-09<br>Dibuat oleh<br>Kepala {_esc(_lmbg(lembaga))}</div>
      <h2 class="mt">SURAT PERNYATAAN TANGGUNG JAWAB BELANJA</h2>
      <div class="surat mt">
        <p>Yang bertanda tangan di bawah ini,</p>
        {_identitas_surat(lembaga)}
        <p class="mt">{_paragraf_dana(lembaga, p, angka)}</p>
        <p class="mt">Dengan ini menyatakan dengan sesungguhnya bahwa:</p>
        <ol>
          <li>Sampai dengan bulan {bulan_akhir} {tahun} telah menerima pencairan dana
            {_nama_bantuan(lembaga)} Tahap ke {tahap_romawi} dengan nilai bantuan sebesar
            Rp{rp(angka['dana'])},- ({_esc(store.terbilang(angka['dana']))}) dengan rincian
            penggunaan sebagai berikut:
            {_rincian_dana(lembaga, p, angka)}
          </li>
          <li>Persentase jumlah dana {_nama_bantuan(lembaga)} yang telah digunakan
            adalah sebesar {persen(angka['persen'])};</li>
          <li>Bertanggung jawab penuh atas pengeluaran yang telah dibayar lunas kepada
            yang berhak menerima;</li>
          <li>Bersedia menyimpan dengan baik seluruh bukti pengeluaran belanja yang telah
            dilaksanakan;</li>
          <li>Bersedia untuk dilakukan pemeriksaan terhadap bukti-bukti pengeluaran oleh
            aparat pengawas intern pemerintah dan;</li>
          <li>Apabila di kemudian hari, pernyataan yang saya buat ini mengakibatkan
            kerugian Negara maka saya bersedia dituntut penggantian kerugian negara
            dimaksud sesuai dengan ketentuan peraturan perundang-undangan.</li>
        </ol>
        <p class="mt">Demikian surat pernyataan ini dibuat dengan sebenarnya.</p>
      </div>
      {_ttd_tunggal(lembaga, _tgl_laporan(lembaga, p),
                    jabatan=f"Kepala {_esc(_lmbg(lembaga))},",
                    materai=True)}"""
    return bungkus("SPTB (BOS-09)", isi, f"Tahun {tahun}")


def lap_lpj(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    angka = _angka_periode(con, lembaga, p)
    bops = _bops(lembaga)
    isi = f"""
      <div class="tengah small" style="text-align:right;margin-top:-2px">
        FORMULIR {bops}-10<br>Dibuat oleh {_esc(_lmbg(lembaga))}<br>dikirim ke PKK</div>
      <h2 class="mt">LAPORAN PERTANGGUNGJAWABAN BANTUAN OPERASIONAL
        {'PENDIDIKAN' if bops == 'BOP' else 'SEKOLAH'}</h2>
      <div class="surat mt">
        <p>Yang bertanda tangan di bawah ini,</p>
        {_identitas_surat(lembaga)}
        <p class="mt">{_paragraf_dana(lembaga, p, angka)}</p>
        <p class="mt">Sehubungan dengan hal tersebut, dengan ini saya menyampaikan laporan
          pertanggungjawaban bantuan sebagai berikut:</p>
        <ol>
          <li>Laporan penggunaan jumlah dana:
            {_rincian_dana(lembaga, p, angka, dengan_kurung=True)}
          </li>
          <li>Telah menyelesaikan seluruh pekerjaan dengan realisasi penggunaan
            {_nama_bantuan(lembaga)} sebesar {persen(angka['persen'])}
            berdasarkan Perjanjian Kerja Sama tersebut di atas.</li>
        </ol>
        <p class="mt">Berdasarkan hal tersebut di atas, dengan ini saya menyatakan dengan
          sebenar-benarnya bahwa:</p>
        <ol>
          <li>Bukti-bukti pengeluaran penggunaan dana {_nama_bantuan(lembaga)} sebesar
            Rp{rp(angka['dana'])},- ({_esc(store.terbilang(angka['dana']))}) telah kami
            simpan sesuai dengan ketentuan untuk kelengkapan administrasi dan pemeriksaan
            aparat pengawas fungsional.</li>
          <li>{_paragraf_sisa(angka)}</li>
          <li>Apabila di kemudian hari, atas penggunaan dana {_nama_bantuan(lembaga)}
            mengakibatkan kerugian Negara maka saya bersedia dituntut penggantian kerugian
            negara dimaksud sesuai dengan ketentuan peraturan perundang-undangan.</li>
        </ol>
        <p class="mt">Demikian laporan pertanggungjawaban {_nama_bantuan(lembaga)} ini
          Kami buat dengan sesungguhnya dan penuh tanggung jawab.</p>
      </div>
      {_ttd_tunggal(lembaga, _tgl_laporan(lembaga, p),
                    jabatan=f"Kepala {_esc(_lmbg(lembaga))},",
                    materai=False, rapat=True)}"""
    return bungkus("Laporan LPJ (BOS-10)", isi, f"Tahun {tahun}")


# -------------------------------------------------------- surat pengantar ---
def lap_pengantar(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    bops = _bops(lembaga)
    L = _lmbg(lembaga)
    nomor = lembaga.get("no_surat_pengantar") or f"......../{bops}/{tahun}"
    desk = (f"Laporan Pertanggungjawaban (LPJ) penggunaan dana {bops} reguler "
            f"{_periode_pendek(lembaga, p)} {lembaga.get('nama') or ''} "
            f"{lembaga.get('desa') or ''} Kecamatan {lembaga.get('kecamatan') or ''} "
            f"{lembaga.get('kabupaten') or ''}.")
    isi = f"""
      <h2 class="mt">SURAT PENGANTAR</h2>
      <div class="tengah small">Nomor: {_esc(nomor)}</div>
      <div class="mt" style="margin-left:6mm">
        <div>Kepada</div>
        <div style="margin-left:8mm">Yth.&nbsp;&nbsp;Kepala Kantor Kementerian Agama</div>
        <div style="margin-left:14mm">{_esc(lembaga.get('satker') or '................')}</div>
        <div style="margin-left:8mm">c.q.&nbsp;Pejabat Pembuat Komitmen {bops}</div>
        <div style="margin-left:14mm">Kementerian Agama {_esc(lembaga.get('satker') or '................')}</div>
        <div style="margin-left:14mm">di {_esc(_tempat_ttd(lembaga))}</div>
      </div>
      <table class="kecil mt" style="width:100%">
        <thead><tr><th style="width:9mm">No.</th><th>Jenis Surat</th>
          <th style="width:30mm">Banyaknya</th><th style="width:52mm">Keterangan</th></tr></thead>
        <tbody><tr><td class="c">1</td><td>{_esc(desk)}</td>
          <td class="c">1 (Satu) Bendel</td>
          <td class="small">Dikirimkan dengan hormat agar menjadi maklum dan terima kasih.</td></tr>
        </tbody></table>
      {_ttd_tunggal(lembaga, _tgl_laporan(lembaga, p),
                    jabatan=f"Kepala {_esc(L)},", materai=True)}"""
    return bungkus("Surat Pengantar LPJ", isi, f"Tahun {tahun}")


# ------------------------------------------------------------------ verval ---
def lap_verval(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    trx = [t for t in store.daftar_transaksi(con, tahun) if t["ke"] == "Belanja"]
    n_kuitansi = sum(1 for t in trx if t.get("kuitansi"))
    bops = _bops(lembaga)
    daftar = [
        ("Kover", True, "Disediakan aplikasi"),
        ("Check List", True, "Disediakan aplikasi"),
        ("Surat Pengantar", True, "Disediakan aplikasi"),
        ("Surat Pernyataan Pertanggungjawaban", True, f"Formulir {bops}-09"),
        (f"Formulir {bops} - 02", False, "Formulir manual"),
        (f"Formulir {bops} - 02 (Lampiran)", False, "Formulir manual"),
        (f"Formulir {bops} - 03", False, "Formulir manual"),
        (f"Formulir {bops} - 04", False, "Formulir manual"),
        (f"Formulir {bops} - 06", False, "Formulir manual"),
        (f"Formulir {bops} - 07", False, "Formulir manual"),
        (f"Formulir {bops} - 08", False, "Formulir manual"),
        (f"Formulir {bops} - 09", True, "Disediakan aplikasi"),
        (f"Formulir {bops} - 10", True, "Disediakan aplikasi"),
        (f"Formulir {bops} - 11", False, "Formulir manual"),
        (f"Formulir {bops} K - 02", True, "Buku Kas Umum"),
        (f"Formulir {bops} K - 03", True, "Buku Pembantu Pajak"),
        (f"Formulir {bops} K - 04", True, "Buku Pembantu Kas"),
        (f"Formulir {bops} K - 05", True, "Buku Pembantu Bank"),
        (f"Rincian Kegiatan Anggaran {_lmbg(lembaga)}", True, "RKAM"),
        ("Nota/Kuitansi/Data Pendukung", n_kuitansi > 0, f"{n_kuitansi} transaksi"),
    ]
    baris = "".join(
        f"<tr><td class='no'>{n}</td><td>{_esc(nama)}</td>"
        f"<td class='status'>{'&#10003;' if ada else ''}</td>"
        f"<td class='status'>{'' if ada else '&#9744;'}</td>"
        f"<td class='small'>{_esc(ket)}</td></tr>"
        for n, (nama, ada, ket) in enumerate(daftar, 1)
    )
    isi = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>VERVAL {bops} {tahun}</div>")}
      <h2 class="mt">LEMBAR VERIFIKASI DAN VALIDASI PENGAJUAN {bops} {tahun}</h2>
      <table class="baris-info mt" style="width:100%">
        <tr><td style="width:32mm">Nama {_esc(_lmbg(lembaga))}</td><td style="width:4mm">:</td>
            <td>{_esc(lembaga.get('nama') or '')}</td></tr>
        <tr><td>NSM</td><td>:</td><td>{_esc(lembaga.get('nsm') or '')}</td></tr>
        <tr><td>Alamat {_esc(_lmbg(lembaga))}</td><td>:</td>
            <td>{_esc(lembaga.get('alamat') or '')} {_esc(lembaga.get('desa') or '')}</td></tr>
        <tr><td>Kecamatan</td><td>:</td><td>{_esc(lembaga.get('kecamatan') or '')}</td></tr>
        <tr><td>Periode</td><td>:</td><td>{_periode(lembaga, p)}</td></tr>
      </table>
      <div class="tengah b mt" style="letter-spacing:.4px">BERKAS YANG HARUS DIVERIFIKASI</div>
      <table class="verval mt6">
        <thead><tr><th class="no">No.</th><th>Nama Berkas</th><th class="status">Ada</th>
          <th class="status">Tidak</th><th style="width:48mm">Keterangan</th></tr></thead>
        <tbody>{baris}</tbody>
      </table>
      <div class="catatan">Tanda &#10003; dihitung otomatis untuk berkas yang disediakan
        aplikasi. Formulir manual tetap diverifikasi fisik.</div>
      <table class="ttd verval-ttd mt">
        <tr><td style="width:50%">Kepala {_esc(_lmbg(lembaga))}
            <div class="garis">{_esc(lembaga.get('kepala') or '..........................')}</div>
            {f"NIP. {_esc(lembaga.get('nip_kepala'))}" if lembaga.get('nip_kepala') else ''}</td>
          <td style="width:50%">Pengawas {_esc(_lmbg(lembaga))}
            <div class="garis">{_esc(lembaga.get('pengawas') or '..........................')}</div>
            {f"NIP. {_esc(lembaga.get('nip_pengawas'))}" if lembaga.get('nip_pengawas') else ''}</td></tr>
        <tr><td colspan="2" class="tengah b" style="padding-top:3mm">Verifikator</td></tr>
        <tr><td>Verifikator I
            <div class="garis">{_esc(lembaga.get('verifikator1') or '..........................')}</div>
            {f"NIP. {_esc(lembaga.get('nip_verifikator1'))}" if lembaga.get('nip_verifikator1') else ''}</td>
          <td>Verifikator II
            <div class="garis">{_esc(lembaga.get('verifikator2') or '..........................')}</div>
            {f"NIP. {_esc(lembaga.get('nip_verifikator2'))}" if lembaga.get('nip_verifikator2') else ''}</td></tr>
      </table>
      {""}"""
    return bungkus("Lembar Verifikasi (Verval)", isi, f"Tahun {tahun}")


# ------------------------------------------------------------------- RKAM ---
def lap_rkam(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    smt = _semester(lembaga, p)
    L = _lmbg(lembaga)
    pagu_rows = store.daftar_pagu(con, tahun)
    total_pagu = sum(float(x["jumlah"] or 0) for x in pagu_rows)
    trx = _trx_periode(con, tahun, smt)

    # --- sumber dana -------------------------------------------------------
    sumber_anggaran: dict[str, float] = {}
    for s in store.daftar_sumber(con):
        sumber_anggaran[s["nama"]] = 0.0
    for x in pagu_rows:
        nama = x.get("nama_sumber") or ""
        for s in store.daftar_sumber(con):
            if s["id"] == x.get("sumber_id"):
                nama = s["nama"]
        sumber_anggaran[nama] = sumber_anggaran.get(nama, 0.0) + float(x["jumlah"] or 0)

    sumber_baris = [("I.", "1", "Sisa tahun lalu", 0.0),
                    ("II.", "2", "Pendapatan rutin", 0.0)]
    for i, (nama, jumlah) in enumerate(sumber_anggaran.items(), 1):
        if i == 1:
            sumber_baris.append(("III.", "3",
                                 f"Bantuan operasional {'pendidikan (BOP)' if _bops(lembaga) == 'BOP' else 'sekolah (BOS)'}",
                                 0.0))
        sumber_baris.append(("", f"3.{i}", nama, jumlah))
    sumber_baris += [("IV.", "4", "Bantuan", 0.0),
                     ("", "4.1", "Dana Dekonsentrasi", 0.0),
                     ("", "4.2", "Dana Tugas Pembantuan", 0.0),
                     ("", "4.3", "Dana Alokasi Khusus", 0.0),
                     ("", "4.4", "Lain-lain (Bantuan luar negeri/Hibah)*", 0.0),
                     ("V.", "5", f"Pendapatan asli {L}", 0.0),
                     ("", "5.1", "", 0.0),
                     ("", "5.2", "", 0.0)]
    total_sumber = sum(x[3] for x in sumber_baris)

    # --- penggunaan dana ---------------------------------------------------
    real_kat = {k: 0.0 for k in store.NAMA_KATEGORI}
    for t in trx:
        if t["ke"] != "Belanja":
            continue
        kat = t.get("kategori") or store.kategori_dari_kode(t.get("kode", ""))
        if kat in real_kat:
            real_kat[kat] += float(t["realisasi"] or 0)
    penggunaan = [("I.", "1", f"Program {L}", 0.0)]
    for i, (kode, nama) in enumerate(store.NAMA_KATEGORI.items(), 1):
        penggunaan.append(("", f"1.{i}", nama, real_kat.get(kode, 0.0)))
    penggunaan += [("II.", "2", "Penggunaan dana lainnya", 0.0),
                   ("", "2.1", "Belanja ………..", 0.0),
                   ("", "2.2", "Belanja ………..", 0.0),
                   ("", "2.3", "Belanja ………..", 0.0)]
    total_penggunaan = sum(x[3] for x in penggunaan)

    n = max(len(sumber_baris), len(penggunaan))
    baris = []
    for i in range(n):
        kiri = sumber_baris[i] if i < len(sumber_baris) else ("", "", "", None)
        kanan = penggunaan[i] if i < len(penggunaan) else ("", "", "", None)
        def sel(x):
            no, kode, uraian, jml = x
            if jml is None:
                return "<td></td><td></td><td></td><td></td>"
            return (f"<td class='c'>{_esc(no)}</td><td class='c'>{_esc(kode)}</td>"
                    f"<td>{_esc(uraian)}</td><td class='n'>{rp(jml) if jml else ''}</td>")
        baris.append(f"<tr>{sel(kiri)}{sel(kanan)}</tr>")

    isi = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>RKAM {tahun}</div>")}
      <h2 class="mt">RENCANA KEGIATAN DAN ANGGARAN {'ROUDLATUL ATHFAL (RKARA)' if _bops(lembaga) == 'BOP' else 'MADRASAH (RKAM)'}</h2>
      <div class="sub">TAHUN ANGGARAN {tahun} — {_periode_pendek(lembaga, p)}</div>
      <table class="baris-info" style="margin-bottom:8px">
        <tr><td style="width:24mm">Nama {_esc(L)}</td><td style="width:4mm">:</td>
            <td>{_esc(lembaga.get('nama') or '')}</td>
            <td class="kanan small">FORMAT {_bops(lembaga)} K-1 B</td></tr>
        <tr><td>Alamat</td><td>:</td><td>{_esc(lembaga.get('alamat') or '')}</td>
            <td class="kanan small">Diisi oleh {_esc(L)}</td></tr>
        <tr><td>Kecamatan</td><td>:</td><td>{_esc(lembaga.get('kecamatan') or '')}</td>
            <td class="kanan small">Dikirim ke PKK atau BPP</td></tr>
        <tr><td>Kabupaten/Kota</td><td>:</td><td>{_esc(lembaga.get('kabupaten') or '')}</td></tr>
        <tr><td>Provinsi</td><td>:</td><td>{_esc(lembaga.get('provinsi') or '')}</td></tr>
      </table>
      <table class="rkam2">
        <thead>
          <tr><th colspan="4" class="grp">SUMBER DANA</th><th colspan="4" class="grp">PENGGUNAAN</th></tr>
          <tr><th style="width:8mm">No.</th><th style="width:10mm">Kode</th><th>Uraian</th>
              <th style="width:24mm">Jumlah</th>
              <th style="width:8mm">No.</th><th style="width:10mm">Kode</th><th>Uraian</th>
              <th style="width:24mm">Jumlah</th></tr>
        </thead>
        <tbody>{''.join(baris)}
          <tr class="jml"><td colspan="3" class="c">Jumlah Penerimaan</td>
            <td class="n">{rp(total_sumber)}</td>
            <td colspan="3" class="c">Jumlah Pengeluaran</td>
            <td class="n">{rp(total_penggunaan)}</td></tr>
        </tbody>
      </table>
      <table class="ttd3"><tr>
        <td style="width:33%">Mengetahui,<br>Ketua Yayasan {_esc(lembaga.get('yayasan') or '')}
          <div class="garis">{_esc(lembaga.get('ketua_yayasan') or '..........................')}</div></td>
        <td style="width:33%">Menyetujui,<br>Ketua Komite {_esc(L)}
          <div class="garis">{_esc(lembaga.get('ketua_komite') or '..........................')}</div></td>
        <td style="width:34%">Dibuat oleh,<br>Kepala {_esc(lembaga.get('nama') or '')}
          <div class="garis">{_esc(lembaga.get('kepala') or '..........................')}</div>
          {f"NIP. {_esc(lembaga.get('nip_kepala'))}" if lembaga.get('nip_kepala') else ''}</td>
      </tr></table>
      {""}"""
    return bungkus("RKAM", isi, f"Tahun {tahun}", lanskap=True)


# ------------------------------------------------------- daftar transaksi ---
def lap_daftar(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    dari = p.get("dari") or f"{tahun}-01-01"
    sampai = p.get("sampai") or f"{tahun}-12-31"
    data = [t for t in store.daftar_transaksi(con, tahun) if dari <= t["tanggal"] <= sampai]
    baris = []
    total_in = total_out = 0.0
    for n, t in enumerate(data, 1):
        mutasi = store.mutasi_internal(t)
        masuk = 0.0 if mutasi else t["masuk_kas"] + t["masuk_bank"]
        keluar = 0.0 if mutasi else t["keluar_kas"] + t["keluar_bank"]
        total_in += masuk
        total_out += keluar
        uraian = t["uraian"]
        if mutasi:
            uraian += f" — Mutasi {t['dari']} → {t['ke']} Rp{rp(t['nilai'])}"
        baris.append(
            f"<tr><td class='c'>{n}</td><td class='c k'>{tgl_id(t['tanggal'])}</td>"
            f"<td class='k'>{_esc(t.get('no_bukti') or '')}</td><td>{_esc(uraian)}</td>"
            f"<td class='c k'>{_esc(t.get('kode') or '')}</td>"
            f"<td class='n'>{rp(masuk) if masuk else ''}</td>"
            f"<td class='n'>{rp(keluar) if keluar else ''}</td></tr>"
        )
    isi = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>DAFTAR TRANSAKSI</div>")}
      <h1>DAFTAR TRANSAKSI / BUKU KAS</h1>
      <div class="sub">Periode {tgl_id(dari)} s.d. {tgl_id(sampai)}</div>
      <table class="kecil">
        <thead><tr><th style="width:9mm">No.</th><th style="width:26mm">Tanggal</th>
        <th style="width:18mm">No. Bukti</th><th>Uraian</th>
        <th style="width:18mm">Kode</th><th style="width:26mm">Penerimaan (Rp)</th>
        <th style="width:26mm">Pengeluaran (Rp)</th></tr></thead>
        <tbody>{''.join(baris)}
          <tr class="b"><td colspan="5" class="c">Jumlah</td>
          <td class="n">{rp(total_in)}</td><td class="n">{rp(total_out)}</td></tr>
        </tbody></table>
      {ttd(lembaga, _tempat_ttd(lembaga), _tgl_laporan(lembaga, p))}
      {""}"""
    return bungkus("Daftar Transaksi", isi, f"{len(data)} baris")


# --------------------------------------------- rekonsiliasi mutasi bank ---
def _arah_teks(arah: str) -> str:
    return "Masuk" if arah == "masuk" else ("Keluar" if arah == "keluar" else "-")


def _selisih_teks(item: dict) -> str:
    if item.get("disetujui"):
        alasan = item.get("alasan") or ""
        return f"Disetujui — {alasan}" if alasan else "Disetujui"
    return "Belum disetujui"


def _tabel_kosong(pesan: str) -> str:
    return f"<p class='info-kecil'>{_esc(pesan)}</p>"


def lap_rekonsiliasi(con, lembaga, p):
    tahun = _tahun(lembaga, p)
    dari = p.get("dari") or f"{tahun}-01-01"
    sampai = p.get("sampai") or f"{tahun}-12-31"
    daftar = []
    id_diminta = p.get("id")
    if id_diminta:
        try:
            daftar = [store.ambil_rekonsiliasi(con, int(id_diminta))]
        except (ValueError, TypeError):
            daftar = []
    if not daftar:
        for s in store.daftar_rekonsiliasi(con, tahun):
            p_dari = s.get("periode_dari") or ""
            p_sampai = s.get("periode_sampai") or ""
            if p_sampai and p_sampai < dari:
                continue
            if p_dari and p_dari > sampai:
                continue
            try:
                daftar.append(store.ambil_rekonsiliasi(con, s["id"]))
            except (ValueError, TypeError):
                continue

    bagian = []
    for hasil in daftar:
        sesi = hasil["sesi"]
        kel = hasil["kelompok"]
        ring = hasil["ringkasan"]
        judul_sesi = (
            f"<h2 style='margin:14px 0 4px'>Sesi #{sesi.get('id')} — "
            f"{_esc(sesi.get('nama_bank') or 'Mutasi Bank')}</h2>"
            f"<div class='sub'>Berkas {_esc(sesi.get('nama_berkas') or '-')} "
            f"· Periode {tgl_id(sesi.get('periode_dari') or dari)} s.d. "
            f"{tgl_id(sesi.get('periode_sampai') or sampai)}</div>"
        )
        info = f"""<table class="kecil">
          <tbody>
            <tr><td style="width:38%">Saldo awal mutasi</td>
                <td class="n">Rp {rp(ring['saldo_awal_mutasi'])}</td>
                <td style="width:30%">Jumlah baris mutasi</td>
                <td class="n">{ring['jumlah_baris']}</td></tr>
            <tr><td>Total mutasi masuk (kredit)</td>
                <td class="n">Rp {rp(ring['total_mutasi_masuk'])}</td>
                <td>Transaksi bank di buku</td>
                <td class="n">{ring['jumlah_transaksi_bank']}</td></tr>
            <tr><td>Total mutasi keluar (debit)</td>
                <td class="n">Rp {rp(ring['total_mutasi_keluar'])}</td>
                <td>Pasangan cocok</td>
                <td class="n">{ring['jumlah_cocok']}</td></tr>
            <tr class="b"><td>Saldo akhir mutasi</td>
                <td class="n">Rp {rp(ring['saldo_akhir_mutasi'])}</td>
                <td>Ambigu</td>
                <td class="n">{ring['jumlah_ambigu']}</td></tr>
            <tr><td>Saldo bank menurut buku</td>
                <td class="n">Rp {rp(ring['saldo_buku_bank'] or 0)}</td>
                <td>Hanya di buku</td>
                <td class="n">{ring['jumlah_hanya_buku']}</td></tr>
            <tr class="b"><td>Selisih saldo (buku − mutasi)</td>
                <td class="n">Rp {rp(ring['selisih_saldo'] or 0)}</td>
                <td>Hanya di mutasi</td>
                <td class="n">{ring['jumlah_hanya_mutasi']}</td></tr>
            <tr><td colspan="2"></td>
                <td>Disetujui selisih (buku / mutasi)</td>
                <td class="n">{ring['jumlah_disetujui_buku']} / {ring['jumlah_disetujui_mutasi']}</td></tr>
          </tbody>
        </table>"""
        bagian.append(judul_sesi + info)

        # Cocok
        cocok = kel["cocok"]
        if cocok:
            baris = []
            for n, x in enumerate(cocok, 1):
                baris.append(
                    f"<tr><td class='c'>{n}</td>"
                    f"<td class='c k'>{tgl_id(x['tanggal_mutasi'])}</td>"
                    f"<td>{_esc(x['uraian_mutasi'])}</td>"
                    f"<td class='c k'>{tgl_id(x['tanggal_buku'])}</td>"
                    f"<td class='k'>{_esc(x['no_bukti'])}</td>"
                    f"<td>{_esc(x['uraian_buku'])}</td>"
                    f"<td class='c'>{_arah_teks(x['arah'])}</td>"
                    f"<td class='n'>{rp(x['nilai'])}</td>"
                    f"<td class='c'>{_esc(x['jenis'])}</td></tr>"
                )
            bagian.append(
                f"<h3 style='margin:10px 0 3px'>Mutasi Cocok ({len(cocok)})</h3>"
                "<table class='kecil'><thead><tr><th style='width:8mm'>No.</th>"
                "<th style='width:24mm'>Tgl Mutasi</th><th>Uraian Mutasi</th>"
                "<th style='width:24mm'>Tgl Buku</th><th style='width:20mm'>No. Bukti</th>"
                "<th>Uraian Buku</th><th style='width:16mm'>Arah</th>"
                "<th style='width:26mm'>Nilai (Rp)</th><th style='width:18mm'>Jenis</th>"
                f"</tr></thead><tbody>{''.join(baris)}</tbody></table>"
            )

        # Ambigu
        ambigu = kel["ambigu"]
        if ambigu:
            baris = []
            for n, x in enumerate(ambigu, 1):
                kandidat = "; ".join(
                    f"{(k.get('no_bukti') or '-')} {tgl_id(k.get('tanggal') or '')} "
                    f"Rp{rp(k.get('nilai') or 0)}"
                    for k in (x.get("kandidat") or [])
                )
                baris.append(
                    f"<tr><td class='c'>{n}</td>"
                    f"<td class='c k'>{tgl_id(x['tanggal'])}</td>"
                    f"<td>{_esc(x['uraian'])}</td>"
                    f"<td class='c'>{_arah_teks(x['arah'])}</td>"
                    f"<td class='n'>{rp(x['nilai'])}</td>"
                    f"<td>{_esc(kandidat)}</td></tr>"
                )
            bagian.append(
                f"<h3 style='margin:10px 0 3px'>Perlu Pencocokan Manual — Ambigu ({len(ambigu)})</h3>"
                "<table class='kecil'><thead><tr><th style='width:8mm'>No.</th>"
                "<th style='width:26mm'>Tanggal</th><th>Uraian Mutasi</th>"
                "<th style='width:18mm'>Arah</th><th style='width:28mm'>Nilai (Rp)</th>"
                "<th>Kandidat Transaksi Buku</th></tr></thead>"
                f"<tbody>{''.join(baris)}</tbody></table>"
            )

        # Hanya di buku
        hb = kel["hanya_buku"]
        if hb:
            baris = []
            for n, x in enumerate(hb, 1):
                baris.append(
                    f"<tr><td class='c'>{n}</td>"
                    f"<td class='c k'>{tgl_id(x['tanggal'])}</td>"
                    f"<td class='k'>{_esc(x.get('no_bukti') or '')}</td>"
                    f"<td>{_esc(x.get('uraian') or '')}</td>"
                    f"<td class='c'>{_arah_teks(x.get('arah') or '')}</td>"
                    f"<td class='n'>{rp(x.get('nilai') or 0)}</td>"
                    f"<td>{_esc(_selisih_teks(x))}</td></tr>"
                )
            bagian.append(
                f"<h3 style='margin:10px 0 3px'>Hanya di Buku ({len(hb)})</h3>"
                "<table class='kecil'><thead><tr><th style='width:8mm'>No.</th>"
                "<th style='width:24mm'>Tanggal</th><th style='width:20mm'>No. Bukti</th>"
                "<th>Uraian</th><th style='width:16mm'>Arah</th>"
                "<th style='width:26mm'>Nilai (Rp)</th><th>Persetujuan Selisih</th>"
                f"</tr></thead><tbody>{''.join(baris)}</tbody></table>"
            )

        # Hanya di mutasi
        hm = kel["hanya_mutasi"]
        if hm:
            baris = []
            for n, x in enumerate(hm, 1):
                baris.append(
                    f"<tr><td class='c'>{n}</td>"
                    f"<td class='c k'>{tgl_id(x['tanggal'])}</td>"
                    f"<td>{_esc(x.get('uraian') or '')}</td>"
                    f"<td class='c'>{_arah_teks(x.get('arah') or '')}</td>"
                    f"<td class='n'>{rp(x.get('nilai') or 0)}</td>"
                    f"<td>{_esc(_selisih_teks(x))}</td></tr>"
                )
            bagian.append(
                f"<h3 style='margin:10px 0 3px'>Hanya di Mutasi Bank ({len(hm)})</h3>"
                "<table class='kecil'><thead><tr><th style='width:8mm'>No.</th>"
                "<th style='width:24mm'>Tanggal</th><th>Uraian Mutasi</th>"
                "<th style='width:16mm'>Arah</th><th style='width:26mm'>Nilai (Rp)</th>"
                "<th>Persetujuan Selisih</th></tr></thead>"
                f"<tbody>{''.join(baris)}</tbody></table>"
            )

    if not bagian:
        bagian.append(
            _tabel_kosong(
                "Belum ada sesi rekonsiliasi mutasi bank pada periode ini."
            )
        )

    isi = f"""{_identitas_laporan(lembaga, kanan=f"<div class='b'>REKONSILIASI MUTASI BANK</div>")}
      <h1>REKONSILIASI MUTASI BANK</h1>
      <div class="sub">Periode {tgl_id(dari)} s.d. {tgl_id(sampai)}</div>
      {''.join(bagian)}
      <p class="info-kecil" style="margin-top:10px">Ringkasan perbandingan:
      saldo bank menurut buku memakai saldo awal tahun dan arus bank transaksi
      (termasuk dampak pajak/potongan) sampai akhir periode; saldo akhir mutasi
      memakai saldo awal mutasi ditambah kredit dikurangi debit. Persetujuan
      selisih hanya mencatat alasan dan tidak mengubah transaksi maupun saldo.
      Pencocokan memakai arus bank bersih tiap transaksi (masuk/keluar) satu
      baris mutasi dengan satu transaksi.</p>
      {ttd(lembaga, _tempat_ttd(lembaga), _tgl_laporan(lembaga, p))}
      {""}"""
    return bungkus(
        "Rekonsiliasi Mutasi Bank", isi,
        f"{len(daftar)} sesi · {tgl_id(dari)} s.d. {tgl_id(sampai)}",
    )


RUTE = {
    "bku": lap_bku,
    "bp-kas": lap_bp_kas,
    "bp-bank": lap_bp_bank,
    "bp-pajak": lap_bp_pajak,
    "kuitansi": lap_kuitansi,
    "kuitansi-massal": lap_kuitansi_massal,
    "faktur": lap_faktur,
    "surat-tugas": lap_surat_tugas,
    "sk-panitia": lap_sk_panitia,
    "honor": lap_honor,
    "paket": lap_paket,
    "aset": lap_aset,
    "checklist": lap_checklist,
    "rekap": lap_rekap,
    "cover": lap_cover,
    "sptb": lap_sptb,
    "lpj": lap_lpj,
    "pengantar": lap_pengantar,
    "verval": lap_verval,
    "rkam": lap_rkam,
    "daftar": lap_daftar,
    "rekonsiliasi": lap_rekonsiliasi,
}


def render(con, jenis: str, p: dict) -> str:
    fn = RUTE.get(jenis)
    if not fn:
        return bungkus("Laporan tidak dikenal",
                       f"<p>Jenis laporan <b>{_esc(jenis)}</b> tidak tersedia.</p>")
    lembaga = store.ambil_lembaga(con)
    p = dict(p or {})
    if not p.get("semester"):
        th = _tahun(lembaga, p)
        p["semester"] = "II" if _bulan_default(con, th) > 6 else "I"
    return fn(con, lembaga, p)
