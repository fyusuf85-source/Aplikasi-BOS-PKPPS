"""
excel_export.py — Ekspor seluruh pembukuan ke satu berkas Excel (.xlsx).

Susunan lembar dibuat menyerupai berkas "Pembukuan BOS PKPPS" yang lama,
tetapi seluruh angka ditulis sebagai nilai (bukan rumus) supaya tidak ada
lagi laporan yang terpotong atau salah hitung.
"""
from __future__ import annotations

import calendar
import os
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import store

BASE = store.BASE
OUT_DIR = os.path.join(store.DATA_DIR, "ekspor")

HURUF = "Calibri"
HIJAU = "1F4E3D"
HIJAU_MUDA = "E8F1EC"
KUNING = "FFF7DA"
ABU = "F2F2F2"

tipis = Side(style="thin", color="B7C4BC")
BORDER = Border(left=tipis, right=tipis, top=tipis, bottom=tipis)


def judul(ws, teks: str, baris: int, lebar: int, ukuran=14) -> None:
    ws.merge_cells(start_row=baris, start_column=1, end_row=baris, end_column=lebar)
    c = ws.cell(baris, 1, teks)
    c.font = Font(name=HURUF, size=ukuran, bold=True, color=HIJAU)
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[baris].height = 22


def sub(ws, teks: str, baris: int, lebar: int) -> None:
    ws.merge_cells(start_row=baris, start_column=1, end_row=baris, end_column=lebar)
    c = ws.cell(baris, 1, teks)
    c.font = Font(name=HURUF, size=10, italic=True, color="555555")
    c.alignment = Alignment(horizontal="center")


def kepala(ws, baris: int, kolom: list[str]) -> None:
    for i, teks in enumerate(kolom, 1):
        c = ws.cell(baris, i, teks)
        c.font = Font(name=HURUF, size=9, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HIJAU)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[baris].height = 30


def _tulis_sel(ws, baris: int, kolom: int, nilai):
    """Tulis sel; teks pengguna berawalan '=' dipaksa sebagai teks, bukan rumus."""
    c = ws.cell(baris, kolom, nilai)
    if isinstance(nilai, str) and nilai.startswith("="):
        c.data_type = "s"
    return c


def isi_baris(ws, baris: int, nilai: list, format_uang=(), tebal=False,
              isi_warna: str | None = None, rata=None) -> None:
    for i, v in enumerate(nilai, 1):
        c = _tulis_sel(ws, baris, i, v)
        c.font = Font(name=HURUF, size=9, bold=tebal)
        c.border = BORDER
        if i in format_uang:
            c.number_format = "#,##0"
            c.alignment = Alignment(horizontal="right")
        elif rata and i in rata:
            c.alignment = Alignment(horizontal=rata[i])
        if isi_warna:
            c.fill = PatternFill("solid", fgColor=isi_warna)


def lebar(ws, kolom: list[int], mulai=1) -> None:
    for i, w in enumerate(kolom, mulai):
        ws.column_dimensions[get_column_letter(i)].width = w


BULAN_ID = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
            "Agustus", "September", "Oktober", "November", "Desember"]


def _tanggal_id(d: date) -> str:
    return f"{d.day} {BULAN_ID[d.month]} {d.year}"


def ttd_excel(ws, baris: int, lebar_kolom: int, lembaga: dict,
              tanggal: date | None = None) -> int:
    """Tulis blok tanda tangan Kepala & Bendahara pada lembar Excel.

    Mengembalikan nomor baris berikutnya yang masih kosong.
    """
    L = (lembaga.get("jenjang") or "PKPPS").strip() or "PKPPS"
    nama_kiri = lembaga.get("kepala") or ".........................."
    nama_kanan = lembaga.get("bendahara") or ".........................."
    nip_kiri = lembaga.get("nip_kepala") or ""
    nip_kanan = lembaga.get("nip_bendahara") or ""
    tempat = lembaga.get("tempat") or "Sibreh"

    if lebar_kolom <= 7:
        kiri, kiri_akhir = 2, 3
        kanan = 4
    else:
        kiri, kiri_akhir = 2, 4
        kanan = max(kiri_akhir + 1, lebar_kolom - 4)

    def tulis(r: int, c1: int, c2: int, teks: str, tebal=False, garis=False) -> None:
        ws.merge_cells(start_row=r, start_column=c1, end_row=r, end_column=c2)
        c = _tulis_sel(ws, r, c1, teks)
        c.font = Font(name=HURUF, size=9, bold=tebal,
                      underline="single" if garis else None)
        c.alignment = Alignment(horizontal="center", vertical="bottom")

    tulis(baris, kiri, kiri_akhir, "Mengetahui,")
    tulis(baris, kanan, lebar_kolom, f"{tempat}, {_tanggal_id(tanggal or date.today())}")
    tulis(baris + 1, kiri, kiri_akhir, f"Kepala {L}")
    tulis(baris + 1, kanan, lebar_kolom, "Bendahara")
    for r in range(baris + 2, baris + 5):
        ws.row_dimensions[r].height = 18
    tulis(baris + 5, kiri, kiri_akhir, nama_kiri, tebal=True, garis=True)
    tulis(baris + 5, kanan, lebar_kolom, nama_kanan, tebal=True, garis=True)
    r = baris + 6
    if nip_kiri or nip_kanan:
        tulis(r, kiri, kiri_akhir, f"NIP. {nip_kiri}" if nip_kiri else "")
        tulis(r, kanan, lebar_kolom, f"NIP. {nip_kanan}" if nip_kanan else "")
        r += 1
    return r + 1


# ------------------------------------------------------------------ lembar ---
def sheet_ringkasan(wb, con, tahun=None) -> None:
    lembaga = store.ambil_lembaga(con)
    r = store.ringkasan(con, tahun)
    ws = wb.create_sheet("Ringkasan")
    ws.sheet_view.showGridLines = False
    lebar(ws, [4, 34, 10, 18, 18, 18, 18, 30])
    judul(ws, "REKAPITULASI DANA BOS", 1, 8, 16)
    sub(ws, f"{lembaga.get('nama','')} — Tahun Anggaran {tahun or lembaga.get('tahun','')}", 2, 6)

    identitas = [
        ("Nama Lembaga", lembaga.get("nama", "")),
        ("NPSN", lembaga.get("npsn", "")),
        ("Alamat", " ".join(x for x in [lembaga.get("alamat"), lembaga.get("desa"),
                                        lembaga.get("kecamatan"), lembaga.get("kabupaten"),
                                        lembaga.get("provinsi")] if x)),
        ("Kepala", lembaga.get("kepala", "")),
        ("Bendahara", lembaga.get("bendahara", "")),
        ("Tahun Anggaran", tahun or lembaga.get("tahun", "")),
    ]
    b = 4
    for label, nilai in identitas:
        ws.cell(b, 2, label).font = Font(name=HURUF, size=10, bold=True)
        c = ws.cell(b, 3, nilai)
        c.font = Font(name=HURUF, size=10)
        b += 1

    b += 1
    ws.cell(b, 2, "RINGKASAN KEUANGAN").font = Font(name=HURUF, size=11, bold=True, color=HIJAU)
    b += 1
    kepala(ws, b, ["", "Uraian", "Jumlah (Rp)", "", "", ""])
    b += 1
    data = [
        ("Total Anggaran (Pagu)", r["total_pagu"]),
        ("Total Realisasi Belanja", r["total_realisasi"]),
        ("Sisa Anggaran", r["sisa_pagu"]),
        ("Dana Diterima", r["dana_diterima"]),
        ("Saldo Awal Tahun", r["saldo_awal_total"]),
        ("Saldo Kas Tunai", r["saldo_kas"]),
        ("Saldo Bank", r["saldo_bank"]),
        ("PPN Dipungut", r["pajak_dipungut"]),
        ("PPh Dipotong", r["pajak_dipotong"]),
        ("Pajak Disetor", r["pajak_disetor"]),
        ("Pajak Terutang", r["pajak_terutang"]),
    ]
    for label, nilai in data:
        isi_baris(ws, b, ["", label, nilai], format_uang=(3,), tebal=label.startswith("Sisa"))
        b += 1
    isi_baris(ws, b, ["", "Persentase Realisasi", r["persen"]], tebal=True)
    ws.cell(b, 3).number_format = "0,0%"
    ws.cell(b, 3).alignment = Alignment(horizontal="right")
    b += 1
    isi_baris(ws, b, ["", "Jumlah Transaksi", r["jumlah_transaksi"]], tebal=True)
    ws.cell(b, 3).alignment = Alignment(horizontal="right")

    b += 2
    ws.cell(b, 2, "REKAP PER TAHAP").font = Font(name=HURUF, size=11, bold=True, color=HIJAU)
    b += 1
    kepala(ws, b, ["", "Tahap", "Anggaran (Rp)", "Realisasi (Rp)", "Sisa (Rp)", "%"])
    b += 1
    for x in store.rekap_per_tahap(con, tahun):
        isi_baris(ws, b, ["", x["nama"], x["anggaran"], x["realisasi"], x["sisa"], x["persen"]],
                  format_uang=(3, 4, 5))
        ws.cell(b, 6).number_format = "0,0%"
        ws.cell(b, 6).alignment = Alignment(horizontal="center")
        b += 1

    b += 2
    ws.cell(b, 2, "REKAP PER KOMPONEN").font = Font(name=HURUF, size=11, bold=True, color=HIJAU)
    b += 1
    kepala(ws, b, ["", "Komponen", "Anggaran (Rp)", "Realisasi (Rp)", "Sisa (Rp)", "%"])
    b += 1
    for x in store.rekap_per_kategori(con, tahun):
        if not (x["anggaran"] or x["realisasi"]):
            continue
        isi_baris(ws, b, ["", f"{x['kode']} — {x['nama']}", x["anggaran"],
                          x["realisasi"], x["sisa"], x["persen"]], format_uang=(3, 4, 5))
        ws.cell(b, 6).number_format = "0,0%"
        ws.cell(b, 6).alignment = Alignment(horizontal="center")
        b += 1

    b += 2
    ws.cell(b, 2, "REKAP PAJAK").font = Font(name=HURUF, size=11, bold=True, color=HIJAU)
    b += 1
    kepala(ws, b, ["", "Jenis Pajak", "Sifat", "Dipungut (Rp)", "Dipotong (Rp)",
                   "Disetor (Rp)", "Terutang (Rp)", "SSPD"])
    b += 1
    for x in store.pajak_terutang(con, tahun):
        isi_baris(ws, b, ["", x["jenis"], x.get("sifat", "PPh"), x["dipungut"],
                          x["dipotong"], x["disetor"], x["terutang"],
                          ", ".join(x["sspd"])], format_uang=(4, 5, 6, 7))
        b += 1

    b += 2
    b = ttd_excel(ws, b, 6, lembaga)
    ws.cell(b, 2, f"Dibuat: {datetime.now().strftime('%d-%m-%Y %H:%M')}").font = \
        Font(name=HURUF, size=9, italic=True, color="777777")


def sheet_bku(wb, con, tahun, jenis: str, nama_sheet: str) -> None:
    ws = wb.create_sheet(nama_sheet)
    ws.sheet_view.showGridLines = False
    d = store.buku_bulanan(con, tahun, 1, jenis)  # hanya untuk judul
    if jenis == "pajak":
        kol = ["No.", "Tanggal", "No. Bukti", "Uraian", "PPN (Rp)", "PPh 21 (Rp)",
               "PPh 23 (Rp)", "PPh 4(2) (Rp)", "SSPD", "Pengeluaran (Rp)", "Saldo (Rp)"]
        lebar(ws, [5, 12, 13, 40, 14, 14, 14, 14, 14, 14, 16])
    else:
        lebar(ws, [5, 12, 13, 52, 16, 16, 16, 16, 16])
    judul(ws, nama_sheet.upper(), 1, len(kol), 14)
    sub(ws, f"Tahun Anggaran {tahun}", 2, len(kol))
    kepala(ws, 4, kol)
    b = 5

    # semua bulan digabung, dengan baris judul bulan
    semua = store.daftar_transaksi(con, tahun)
    bulan_ada = sorted({int(t["tanggal"][5:7]) for t in semua})
    saldo = 0.0
    no = 0
    from reports import BULAN, HARI
    for bln in bulan_ada:
        d = store.buku_bulanan(con, tahun, bln, jenis)
        ws.merge_cells(start_row=b, start_column=1, end_row=b, end_column=len(kol))
        c = ws.cell(b, 1, f"BULAN {BULAN[bln].upper()} {tahun}")
        c.font = Font(name=HURUF, size=9, bold=True, color=HIJAU)
        c.fill = PatternFill("solid", fgColor=HIJAU_MUDA)
        c.border = BORDER
        b += 1
        saldo_awal_row = ["", "", "", "Saldo awal bulan", "", "", "", "", "", "", d["saldo_awal"]]
        isi_baris(ws, b, saldo_awal_row, format_uang=(11,), isi_warna=ABU, tebal=True)
        b += 1
        for x in d["baris"]:
            no += 1
            uraian = x["uraian"]
            if jenis == "umum" and x.get("mutasi"):
                nominal = f"{float(x['mutasi']):,.0f}".replace(",", ".")
                uraian += f" — Mutasi {x.get('arah_mutasi', '')} Rp{nominal}"
            if jenis == "pajak":
                kol_val = {"ppn": 0, "pph21": 0, "pph23": 0, "pph4": 0}
                if x.get("ppn"): kol_val["ppn"] = x["ppn"]
                if x.get("potongan"):
                    jtax = (x.get("jenis_pajak") or "").strip()
                    if not store.jenis_pajak_dihapus(jtax):
                        k = reports._kolom_pajak(jtax)
                        if k: kol_val[k] = x["potongan"]
                isi_baris(ws, b, [no, x["tanggal"], x["no_bukti"], uraian,
                                  kol_val["ppn"], kol_val["pph21"], kol_val["pph23"], kol_val["pph4"],
                                  x.get("no_sspd", ""), x["keluar"], x["saldo"]],
                          format_uang=(5, 6, 7, 8, 10, 11))
            else:
                isi_baris(ws, b, [no, x["tanggal"], x["no_bukti"], uraian, x["kode"],
                                  x["tahap"], x["masuk"], x["keluar"], x["saldo"]],
                          format_uang=(7, 8, 9))
            b += 1
        if jenis == "pajak":
            total_ppn = sum(x.get("ppn", 0) for x in d["baris"])
            total_pph21 = sum(x.get("potongan", 0) if reports._kolom_pajak(x.get("jenis_pajak")) == "pph21" else 0 for x in d["baris"])
            total_pph23 = sum(x.get("potongan", 0) if reports._kolom_pajak(x.get("jenis_pajak")) == "pph23" else 0 for x in d["baris"])
            total_pph4 = sum(x.get("potongan", 0) if reports._kolom_pajak(x.get("jenis_pajak")) == "pph4" else 0 for x in d["baris"])
            isi_baris(ws, b, ["", "", "", f"Jumlah {BULAN[bln]}", total_ppn, total_pph21,
                              total_pph23, total_pph4, "", d["jumlah_keluar"], d["saldo_akhir"]],
                      format_uang=(5, 6, 7, 8, 10, 11), tebal=True, isi_warna=KUNING)
        else:
            isi_baris(ws, b, ["", "", "", f"Jumlah {BULAN[bln]}", "", "",
                              d["jumlah_masuk"], d["jumlah_keluar"], d["saldo_akhir"]],
                      format_uang=(7, 8, 9), tebal=True, isi_warna=KUNING)
        b += 2
        saldo = d["saldo_akhir"]

    if not bulan_ada:
        ws.cell(5, 4, "Belum ada transaksi.").font = Font(name=HURUF, size=10, italic=True)
    else:
        akhir = calendar.monthrange(tahun, bulan_ada[-1])[1]
        tgl_tutup = date(tahun, bulan_ada[-1], akhir)
        if jenis != "pajak":
            # Kalimat penutupan buku, sama seperti pada laporan cetak HTML.
            judul_tutup = {
                "umum": "Buku Kas Umum",
                "kas": "Buku Kas Pembantu Tunai",
                "bank": "Buku Kas Pembantu Bank",
            }[jenis]
            label_saldo = {
                "umum": "Saldo Kas Umum :",
                "kas": "Saldo Buku Kas Pembantu Tunai :",
                "bank": "Saldo Bank :",
            }[jenis]
            kalimat = (f"Pada hari ini {HARI[tgl_tutup.isoweekday()]}, "
                       f"{tgl_tutup.day} {BULAN_ID[tgl_tutup.month]} {tgl_tutup.year}, "
                       f"{judul_tutup} ditutup dengan keadaan/posisi sebagai berikut:")
            ws.merge_cells(start_row=b, start_column=1, end_row=b, end_column=9)
            c = ws.cell(b, 1, kalimat)
            c.font = Font(name=HURUF, size=9)
            c.alignment = Alignment(horizontal="left", vertical="center")
            b += 1
            c = ws.cell(b, 4, label_saldo)
            c.font = Font(name=HURUF, size=9)
            c.alignment = Alignment(horizontal="left")
            c = ws.cell(b, 9, saldo)
            c.font = Font(name=HURUF, size=9, bold=True)
            c.number_format = '"Rp" #,##0'
            c.alignment = Alignment(horizontal="right")
            b += 2
        else:
            b += 1
        ttd_excel(ws, b, len(kol), store.ambil_lembaga(con), tanggal=tgl_tutup)
    ws.freeze_panes = "A5"


def sheet_realisasi(wb, con, tahun) -> None:
    ws = wb.create_sheet("Realisasi")
    ws.sheet_view.showGridLines = False
    tahap = store.daftar_tahap(con)
    pohon = store.pohon_anggaran(con, tahun)
    lebar(ws, [4, 16, 52, 14, 16, 16, 16, 16, 16, 16, 16])
    judul(ws, "REALISASI ANGGARAN PER REKENING", 1, 3 + len(tahap) * 3 + 3, 14)
    sub(ws, f"Tahun Anggaran {tahun}", 2, 3 + len(tahap) * 3 + 3)

    kol = ["No.", "Kode", "Uraian"]
    for t in tahap:
        kol += [f"Anggaran {t['nama']}", f"Realisasi {t['nama']}", f"Sisa {t['nama']}"]
    kol += ["Total Anggaran", "Total Realisasi", "Total Sisa"]
    kepala(ws, 4, kol)

    pagu = store.daftar_pagu(con, tahun)
    real = store.realisasi_per_rekening(con, tahun)

    def angka_tahap(kode: str, tid: int, jenis: str):
        anak = [b["kode"] for b in pohon
                if b["jenis"] == "rekening" and (b["kode"] == kode or
                                                 b["kode"].startswith(kode.rstrip(".") + "."))]
        a = sum(float(p["jumlah"] or 0) for p in pagu if p["tahap_id"] == tid and p["kode"] in anak)
        r = sum(v for (k, th, _s), v in real.items() if th == tid and k in anak)
        return a, r, a - r

    b = 5
    no = 0
    for x in pohon:
        if not (x["anggaran"] or x["realisasi"]):
            continue
        if x["jenis"] == "kelompok":
            isi_baris(ws, b, ["", x["kode"], x["nama"]], isi_warna=HIJAU_MUDA, tebal=True)
            b += 1
            continue
        no += 1
        baris = [no, x["kode"], "   " * x["level"] + x["nama"]]
        for t in tahap:
            a, r, s = angka_tahap(x["kode"], t["id"], x["jenis"])
            baris += [a, r, s]
        baris += [x["anggaran"], x["realisasi"], x["sisa"]]
        isi_baris(ws, b, baris, format_uang=tuple(range(4, 4 + len(tahap) * 3 + 3)))
        b += 1

    total_kol = []
    for t in tahap:
        a = sum(float(p["jumlah"] or 0) for p in pagu if p["tahap_id"] == t["id"])
        r = sum(v for (_k, th, _s), v in real.items() if th == t["id"])
        total_kol += [a, r, a - r]
    total_kol += [sum(float(p["jumlah"] or 0) for p in pagu), sum(real.values()),
                  sum(float(p["jumlah"] or 0) for p in pagu) - sum(real.values())]
    isi_baris(ws, b, ["", "", "JUMLAH"] + total_kol,
              format_uang=tuple(range(4, 4 + len(total_kol))),
              tebal=True, isi_warna=KUNING)
    b += 2
    ttd_excel(ws, b, 3 + len(tahap) * 3 + 3, store.ambil_lembaga(con))
    ws.freeze_panes = "D5"


def sheet_rekening(wb, con) -> None:
    ws = wb.create_sheet("Referensi Rekening")
    ws.sheet_view.showGridLines = False
    lebar(ws, [4, 16, 70, 12, 22, 34])
    judul(ws, "REFERENSI KODE REKENING", 1, 6)
    kepala(ws, 3, ["No.", "Kode Rekening", "Nama Rekening", "Level", "Jenis", "Komponen"])
    b = 4
    for n, r in enumerate(store.daftar_rekening(con), 1):
        isi_baris(ws, b, [n, r["kode"], r["nama"], r["level"], r["jenis"],
                          f"{r['kategori']} — {r['nama_kategori']}"])
        if r["jenis"] == "kelompok":
            for i in range(1, 7):
                ws.cell(b, i).font = Font(name=HURUF, size=9, bold=True)
        b += 1
    b += 1
    ttd_excel(ws, b, 6, store.ambil_lembaga(con))
    ws.freeze_panes = "A4"


def sheet_transaksi(wb, con, tahun) -> None:
    ws = wb.create_sheet("Transaksi")
    ws.sheet_view.showGridLines = False
    lebar(ws, [5, 12, 12, 46, 10, 14, 12, 14, 16, 14, 14, 16, 16, 16, 16, 16, 20, 12, 14])
    judul(ws, "DAFTAR TRANSAKSI", 1, 19)
    sub(ws, f"Tahun Anggaran {tahun}", 2, 19)
    kol = ["No.", "Tanggal", "No. Bukti", "Uraian", "Tahap", "Kode Rekening",
           "Dari", "Ke", "DPP (Rp)", "PPN (Rp)", "PPh (Rp)", "Realisasi (Rp)",
           "Penerimaan Kas", "Pengeluaran Kas", "Penerimaan Bank", "Pengeluaran Bank",
           "Jenis Pajak", "Arah", "Penerima"]
    kepala(ws, 4, kol)
    b = 5
    for n, t in enumerate(store.daftar_transaksi(con, tahun), 1):
        isi_baris(ws, b, [n, t["tanggal"], t["no_bukti"], t["uraian"], t.get("nama_tahap", ""),
                          t["kode"], t["dari"], t["ke"], t["nilai"], t["ppn_hitung"],
                          t["potongan_hitung"], t["realisasi"], t["masuk_kas"], t["keluar_kas"],
                          t["masuk_bank"], t["keluar_bank"], t["jenis_pajak"],
                          t["arah_pajak"], t.get("penerima", "")],
                  format_uang=(9, 10, 11, 12, 13, 14, 15, 16))
        b += 1
    ws.freeze_panes = "E5"
    ws.auto_filter.ref = f"A4:S{max(5, b - 1)}"
    b += 2
    ttd_excel(ws, b, 19, store.ambil_lembaga(con))


def sheet_aset(wb, con) -> None:
    ws = wb.create_sheet("Aset")
    ws.sheet_view.showGridLines = False
    lebar(ws, [5, 14, 20, 46, 10, 12, 16, 18, 26, 14, 24])
    judul(ws, "BUKU ASET / INVENTARIS", 1, 11)
    kepala(ws, 3, ["No.", "Tanggal", "Kode", "Nama Barang", "Jumlah", "Satuan",
                   "Harga (Rp)", "Total (Rp)", "Lokasi", "Kondisi", "Keterangan"])
    b = 4
    total = 0.0
    for n, a in enumerate(store.daftar_aset(con), 1):
        nilai = float(a["jumlah"]) * float(a["harga"])
        total += nilai
        isi_baris(ws, b, [n, a["tanggal"], a["kode"], a["nama"], a["jumlah"], a["satuan"],
                          a["harga"], nilai, a["lokasi"], a["kondisi"], a["ket"]],
                  format_uang=(7, 8))
        b += 1
    isi_baris(ws, b, ["", "", "", "JUMLAH", "", "", "", total, "", "", ""],
              format_uang=(8,), tebal=True, isi_warna=KUNING)
    b += 2
    ttd_excel(ws, b, 11, store.ambil_lembaga(con))


# ------------------------------------------------------------------ ekspor ---
def buat(con, tahun: int | None = None) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    lembaga = store.ambil_lembaga(con)
    tahun = int(tahun or lembaga.get("tahun") or date.today().year)

    wb = Workbook()
    wb.remove(wb.active)
    sheet_ringkasan(wb, con, tahun)
    sheet_bku(wb, con, tahun, "umum", "Buku Kas Umum")
    sheet_bku(wb, con, tahun, "kas", "Buku Pembantu Kas")
    sheet_bku(wb, con, tahun, "bank", "Buku Pembantu Bank")
    sheet_bku(wb, con, tahun, "pajak", "Buku Pembantu Pajak")
    sheet_realisasi(wb, con, tahun)
    sheet_rekening(wb, con)
    sheet_transaksi(wb, con, tahun)
    sheet_aset(wb, con)

    # properti berkas
    wb.properties.title = f"Pembukuan BOS {lembaga.get('nama','')} {tahun}"
    wb.properties.creator = "Aplikasi Pembukuan BOS PKPPS"
    wb.properties.description = "Diekspor otomatis oleh aplikasi pembukuan BOS PKPPS."

    nama = f"BOS-{tahun}-{datetime.now().strftime('%Y%m%d-%H%M')}.xlsx"
    path = os.path.join(OUT_DIR, nama)
    wb.save(path)
    store.catat(con, "ekspor", path)
    con.commit()
    return path


if __name__ == "__main__":
    store.init_db()
    con = store.koneksi()
    hasil = buat(con)
    con.close()
    print("Selesai:", hasil)
