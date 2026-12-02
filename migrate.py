"""
migrate.py — Impor data dari "Pembukuan BOS PKPPS 2026.xlsm" ke database aplikasi.

Cara pakai:
    python migrate.py                        # pakai lokasi berkas default
    python migrate.py "D:\\path\\berkas.xlsm"
    python migrate.py berkas.xlsm --reset    # hapus isi database lalu impor ulang

Yang diimpor: identitas lembaga, daftar rekening, pagu per tahap,
34 transaksi (baris "Terima potongan pajak" dilebur menjadi potongan pada
transaksi belanjanya), penerima honor, dan contoh item faktur.

Skrip ini TIDAK mengubah berkas Excel sumber (hanya membaca).
"""
from __future__ import annotations

import os
import sys
from datetime import datetime

import openpyxl

import store

KANDIDAT = [
    r"D:\MEGA\ADMINISTRASI\BOS PKPPS\LPJ BOS PKPPS\Pembukuan BOS PKPPS 2026.xlsm",
    os.path.join(os.path.dirname(store.BASE), "Pembukuan BOS PKPPS 2026.xlsm"),
    r"C:\Users\USER\AppData\Local\Temp\opencode\bos\Pembukuan BOS PKPPS 2026.xlsm",
]


def cari_berkas(arg: str | None) -> str:
    if arg and os.path.exists(arg):
        return arg
    for p in KANDIDAT:
        if p and os.path.exists(p):
            return p
    raise SystemExit(
        "Berkas sumber tidak ditemukan. Jalankan: python migrate.py \"D:\\...\\Pembukuan BOS PKPPS 2026.xlsm\""
    )


def teks(v) -> str:
    if v is None:
        return ""
    return str(v).strip()


def angka(v) -> float:
    if v is None or v == "":
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def tanggal_iso(v) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat()
    s = teks(v)
    for pola in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s[:10], pola).date().isoformat()
        except ValueError:
            pass
    return s[:10]


def baca_lembaga(wb) -> dict:
    """Identitas diambil dari lembar KWITANSI (sumber yang dipakai cetak)."""
    d = {
        "nama": "PKPPS Imam Syafi'i",
        "jenjang": "PKPPS",
        "npsn": "",
        "nsm": "",
        "alamat": "Sibreh",
        "desa": "Reuhat Tuha",
        "kecamatan": "Sukamakmur",
        "kabupaten": "Aceh Besar",
        "provinsi": "Aceh",
        "telepon": "",
        "email": "",
        "website": "",
        "npwp": "",
        "bank": "",
        "no_rekening": "",
        "nama_rekening": "",
        "kepala": "Mahyaruddin, S.Pd., M.Pd",
        "nip_kepala": "",
        "bendahara": "Fuad Yusuf",
        "nip_bendahara": "",
        "yayasan": "",
        "ketua_yayasan": "",
        "ketua_komite": "",
        "pengawas": "",
        "nip_pengawas": "",
        "verifikator1": "",
        "nip_verifikator1": "",
        "verifikator2": "",
        "nip_verifikator2": "",
        "satker": "Kabupaten Aceh Besar",
        "ppk": "",
        "no_penerimaan": "",
        "no_sppb": "",
        "no_surat_pengantar": "",
        "tahun": 2026,
        "kop": "PESANTREN KEGIATAN PENDIDIKAN PESANTREN SALAFIYAH",
        "tempat": "Sibreh",
    }
    if "KWITANSI" in wb.sheetnames:
        ws = wb["KWITANSI"]
        pasangan = {}
        for baris in ws.iter_rows(min_row=1, max_row=30, max_col=4, values_only=True):
            if baris[0] and baris[1] is not None:
                pasangan[teks(baris[0]).lower()] = teks(baris[1])
        d["tahun"] = int(angka(pasangan.get("tahun anggaran")) or d["tahun"])
        nama = pasangan.get("nama satuan pendidikan")
        if nama:
            d["nama"] = nama
        desa_kec = pasangan.get("desa/kecamatan") or ""
        if "/" in desa_kec:
            desa, kec = desa_kec.split("/", 1)
            d["desa"] = desa.strip()
            d["kecamatan"] = kec.strip()
        d["kabupaten"] = pasangan.get("kabupaten") or d["kabupaten"]
        d["provinsi"] = pasangan.get("propinsi") or d["provinsi"]
    if "TRANSAKSI" in wb.sheetnames:
        ws = wb["TRANSAKSI"]
        for r in range(1, 5):
            kunci = teks(ws.cell(r, 1).value).lower()
            nilai = teks(ws.cell(r, 2).value)
            if kunci == "kepala" and nilai:
                d["kepala"] = nilai
            if kunci == "bendahara" and nilai:
                d["bendahara"] = nilai
    return d


def baca_rekening(wb) -> list[dict]:
    if "REFERENSI REKENING" not in wb.sheetnames:
        return []
    ws = wb["REFERENSI REKENING"]
    hasil = []
    for i, baris in enumerate(ws.iter_rows(min_row=2, max_col=2, values_only=True), start=1):
        kode = teks(baris[0])
        if not kode:
            continue
        hasil.append({"kode": kode, "nama": teks(baris[1]), "urut": i})
    return hasil


def baca_pagu(wb) -> list[tuple[str, int, float]]:
    """(kode, nomor tahap, jumlah)"""
    if "INPUT ANGGARAN" not in wb.sheetnames:
        return []
    ws = wb["INPUT ANGGARAN"]
    hasil = []
    for baris in ws.iter_rows(min_row=2, max_col=3, values_only=True):
        kode = teks(baris[0])
        tahap = int(angka(baris[1]))
        jumlah = angka(baris[2])
        if kode and tahap and jumlah:
            hasil.append((kode, tahap, jumlah))
    return hasil


def baca_penerima(wb) -> dict[str, str]:
    """no_bukti -> nama penerima (dari lembar DATA)."""
    if "DATA" not in wb.sheetnames:
        return {}
    ws = wb["DATA"]
    hasil = {}
    for baris in ws.iter_rows(min_row=2, max_col=7, values_only=True):
        no = teks(baris[2])
        penerima = teks(baris[5]).strip()
        # kolom sumber kadang berisi angka (mis. "1") — bukan nama orang
        if not penerima or penerima.isdigit():
            continue
        if no:
            hasil[no] = penerima
    return hasil


def baca_faktur(wb) -> list[dict]:
    """Item faktur contoh (lembar FAKTUR). Hanya dipakai bila totalnya cocok
    dengan sebuah transaksi belanja, supaya tidak salah tempel."""
    if "FAKTUR" not in wb.sheetnames:
        return []
    ws = wb["FAKTUR"]
    item = []
    for baris in ws.iter_rows(min_row=9, max_row=24, values_only=True):
        nama = teks(baris[3])
        harga = angka(baris[4])
        jumlah = angka(baris[5])
        if nama and harga:
            item.append({
                "nama": nama,
                "qty": angka(baris[1]) or 1,
                "satuan": teks(baris[2]) or "Pcs",
                "harga": harga,
                "total": jumlah,
            })
    return item


def _kata_inti(uraian: str) -> set[str]:
    buang = {"terima", "setor", "pph", "ppn", "pph21", "pph22", "pph23", "5%",
             "1,5%", "2%", "10%", "11%", "12%", "honorarium", "dari", "untuk"}
    bersih = []
    for k in str(uraian).lower().replace("%", " % ").split():
        k = k.strip(".,;:()%/")
        if k and k not in buang and not k.replace("%", "").isdigit():
            bersih.append(k)
    return set(bersih)


def baca_transaksi(wb) -> list[dict]:
    """Baca tabel TRANSAKSI, lalu lebur baris 'Terima potongan pajak'."""
    ws = wb["TRANSAKSI"]
    mentah = []
    for baris in ws.iter_rows(min_row=6, max_col=21, values_only=True):
        tgl = tanggal_iso(baris[0])
        no_bukti = teks(baris[2])
        uraian = teks(baris[3])
        if not (tgl and uraian):
            continue
        mentah.append({
            "tanggal": tgl,
            "no_bukti": no_bukti,
            "uraian": uraian,
            "tahap": int(angka(baris[4])) or None,
            "dari": teks(baris[5]),
            "ke": teks(baris[6]),
            "nilai": angka(baris[7]),
            "kode": teks(baris[8]),
            "rincian": teks(baris[10]),
            "jenis_pajak": teks(baris[17]),
            "arah_pajak": teks(baris[18]),
            "no_sspd": teks(baris[20]),
        })

    bersih = []
    for t in mentah:
        # Baris "Terima PPh ..." = pemungutan potongan yang di baris lama
        # dicatat sebagai penerimaan kas terpisah.
        if (t["ke"] == "Kas" and not t["dari"] and t["nilai"] > 0
                and t["uraian"].lower().startswith("terima")):
            induk = None
            for lama in reversed(bersih):
                if lama["ke"] != "Belanja":
                    continue
                if lama["no_bukti"] == t["no_bukti"]:
                    induk = lama
                    break
                kata = _kata_inti(lama["uraian"]) & _kata_inti(t["uraian"])
                if len(kata) >= 2 and not lama.get("potongan"):
                    induk = lama
                    break
            if induk is not None:
                induk["potongan"] = round(induk.get("potongan", 0.0) + t["nilai"], 2)
                induk["jenis_pajak"] = induk.get("jenis_pajak") or t["jenis_pajak"]
                induk["arah_pajak"] = "Potong"
                if t["no_sspd"]:
                    induk["no_sspd"] = t["no_sspd"]
                continue
            print(f"  ! potongan {t['no_bukti']} {t['uraian']} tidak ada induknya — dilewati")
            continue
        if t["dari"] and t["ke"]:
            bersih.append(t)
    return bersih


def jalankan(berkas: str, reset: bool = False) -> None:
    print(f"Membaca : {berkas}")
    wb = openpyxl.load_workbook(berkas, read_only=True, data_only=True)
    lembaga = baca_lembaga(wb)
    rekening = baca_rekening(wb)
    pagu = baca_pagu(wb)
    penerima = baca_penerima(wb)
    faktur = baca_faktur(wb)
    transaksi = baca_transaksi(wb)
    wb.close()

    store.init_db()
    con = store.koneksi()
    if reset:
        aman = store.backup_db("sebelum-migrasi")
        if aman:
            print(f"Cadangan pengaman: {aman}")
        for tabel in ("faktur_item", "honor_penerima", "aset", "transaksi",
                      "pagu", "rekening", "tahap", "sumber", "log", "saldo_awal",
                      "transaksi_lampiran"):
            con.execute(f"DELETE FROM {tabel}")
        con.execute("DELETE FROM sqlite_sequence")
        con.commit()
        print("Database dikosongkan (--reset).")
        store.init_db()

    # --- identitas ---------------------------------------------------------
    store.simpan_lembaga(con, lembaga)

    # --- tahap (fleksibel, mengikuti data) --------------------------------
    maks = max([t[1] for t in pagu] + [t["tahap"] or 1 for t in transaksi] + [1])
    ada = {t["urut"] for t in store.daftar_tahap(con)}
    for i in range(1, maks + 1):
        if i not in ada:
            con.execute("INSERT INTO tahap (nama, urut) VALUES (?,?)", (f"Tahap {i}", i))
    con.commit()
    tahap = {t["urut"]: t["id"] for t in store.daftar_tahap(con)}

    sumber_id = store.daftar_sumber(con)[0]["id"]

    # --- rekening ----------------------------------------------------------
    store.simpan_rekening(con, rekening)

    # --- pagu --------------------------------------------------------------
    baris_pagu = [
        {"kode": k, "tahap_id": tahap.get(n), "sumber_id": sumber_id, "jumlah": j}
        for k, n, j in pagu if tahap.get(n)
    ]
    store.simpan_pagu(con, baris_pagu)

    # --- transaksi ---------------------------------------------------------
    jumlah_item_faktur = 0
    for t in transaksi:
        data = dict(t)
        data["tahap_id"] = tahap.get(t["tahap"])
        data["sumber_id"] = sumber_id
        data["penerima"] = penerima.get(t["no_bukti"], "")
        data["honor"] = 1 if "honorarium" in t["uraian"].lower() else 0
        data["kuitansi"] = 1 if t["ke"] in ("Belanja", "Kas") else 0
        data["faktur"] = 0
        data["foto"] = 0
        if data["honor"] and data["penerima"]:
            data["honor_penerima"] = [{
                "nama": data["penerima"],
                "jabatan": "",
                "bruto": t["nilai"],
                "potongan": data.get("potongan", 0.0),
            }]
        if faktur and abs(t["nilai"] - sum(i["total"] for i in faktur)) < 1 and t["ke"] == "Belanja":
            data["faktur"] = 1
            data["faktur_item"] = faktur
            data["penyedia"] = "Sigli Sport"
            jumlah_item_faktur = len(faktur)
            faktur = []
        store.simpan_transaksi(con, data)

    con.execute("INSERT INTO meta (k, v) VALUES ('migrasi', ?) "
                "ON CONFLICT (k) DO UPDATE SET v=excluded.v",
                (f"{os.path.basename(berkas)} @ {store.sekarang()}",))

    # --- ringkasan hasil ---------------------------------------------------
    r = store.ringkasan(con)
    print("\n=== HASIL IMPOR ===")
    print(f"Rekening        : {len(rekening)} kode")
    print(f"Pagu            : {r['total_pagu']:,.0f} ({len(baris_pagu)} baris)")
    print(f"Transaksi       : {r['jumlah_transaksi']} baris")
    print(f"Realisasi       : {r['total_realisasi']:,.0f}")
    print(f"Dana diterima   : {r['dana_diterima']:,.0f}")
    print(f"Saldo kas       : {r['saldo_kas']:,.0f}")
    print(f"Saldo bank      : {r['saldo_bank']:,.0f}")
    print(f"Pajak dipotong  : {r['pajak_dipotong']:,.0f}")
    print(f"Pajak disetor   : {r['pajak_disetor']:,.0f}")
    print(f"Pajak terutang  : {r['pajak_terutang']:,.0f}")
    if jumlah_item_faktur:
        print(f"Item faktur     : {jumlah_item_faktur} baris (contoh)")
    print("\nSelesai. Jalankan: python app.py")
    con.close()


if __name__ == "__main__":
    argumen = [a for a in sys.argv[1:] if not a.startswith("--")]
    reset = "--reset" in sys.argv
    jalankan(cari_berkas(argumen[0] if argumen else None), reset=reset)
