/* app.js — antarmuka Pembukuan BOS PKPPS (vanilla JS, tanpa build step) */
"use strict";

const S = {
  lembaga: {}, tahap: [], sumber: [], ringkasan: {}, rekapTahap: [], rekapKategori: [],
  kategori: {}, pajak: [], rekanan: [], tahun: null, tahunTersedia: [],
  saldoAwal: null, tahunTerkunci: false, folderCloud: null,
  kesiapanLpj: null,
  rekon: [], rekonId: null, rekonData: null,
  view: "dashboard", trx: [], pagu: [], pohon: [],
  f: { bulan: "", tahap_id: "", sumber_id: "", q: "" },
  paguEdit: {}, paguTahap: null,
  masaGrafik: 6,
};

const el = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));
const num = (n) => Math.round(Number(n) || 0).toLocaleString("id-ID");
const rp = (n) => "Rp " + num(n);
const pct = (n) => ((Number(n) || 0) * 100).toFixed(1).replace(".", ",") + "%";
const tgl = (iso) => {
  if (!iso) return "";
  const b = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
  const p = String(iso).slice(0, 10).split("-");
  return p.length === 3 ? `${+p[2]} ${b[+p[1]]} ${p[0]}` : iso;
};
const BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
  "Agustus", "September", "Oktober", "November", "Desember"];

/* Saring baris tabel berdasarkan atribut data-cari dan tampilkan jumlah hasil. */
function pasangSaringTabel(inputId, hasilId, tabelSelector, label) {
  const inp = el(inputId);
  const tabel = document.querySelector(tabelSelector);
  if (!inp || !tabel) return null;
  const baris = [...tabel.querySelectorAll("tbody tr[data-cari]")];
  const hasil = el(hasilId);
  const terapkan = () => {
    const q = inp.value.trim().toLowerCase();
    let tampil = 0;
    baris.forEach((tr) => {
      const cocok = !q || (tr.dataset.cari || "").includes(q);
      tr.hidden = !cocok;
      if (cocok) tampil += 1;
    });
    if (hasil) hasil.textContent = `Menampilkan ${tampil} dari ${baris.length} ${label}`;
  };
  inp.addEventListener("input", terapkan);
  terapkan();
  return terapkan;
}

async function api(jalur, opsi = {}) {
  const r = await fetch("/api" + jalur, {
    ...opsi,
    headers: {
      "Content-Type": "application/json",
      "X-BOS-API": "1",
      ...(opsi.headers || {}),
    },
  });
  let d = null;
  try { d = await r.json(); } catch (e) { d = { error: "Jawaban server tidak sah" }; }
  if (!r.ok) {
    const galat = new Error(d.error || `Kesalahan ${r.status}`);
    galat.data = d;
    galat.status = r.status;
    throw galat;
  }
  return d;
}

function toast(pesan, gagal = false) {
  const t = document.createElement("div");
  t.className = "toast" + (gagal ? " gagal" : "");
  t.textContent = pesan;
  el("toast").appendChild(t);
  setTimeout(() => t.remove(), gagal ? 6000 : 3200);
}

/* Simpan transaksi; bila server menemukan transaksi serupa, minta konfirmasi. */
async function kirimTransaksi(d, id, paksa = false) {
  return api(id ? "/transaksi/" + id : "/transaksi", {
    method: id ? "PUT" : "POST",
    body: JSON.stringify({ ...d, paksa_ganda: paksa }),
  });
}

async function simpanTransaksi(d, id) {
  try {
    return await kirimTransaksi(d, id, false);
  } catch (e) {
    const dup = e.data && e.data.duplikat;
    if (!dup || !dup.length) throw e;
    const rinci = dup.slice(0, 5).map((x) =>
      `• ${x.tanggal} | ${x.no_bukti || "tanpa no. bukti"} | ${rp(x.nilai)}\n   ${x.uraian}`
    ).join("\n");
    const lanjut = confirm(
      "Ditemukan transaksi serupa:\n\n" + rinci +
      (dup.length > 5 ? `\n… dan ${dup.length - 5} transaksi lain` : "") +
      "\n\nTetap simpan transaksi ini?"
    );
    if (!lanjut) {
      throw new Error("Penyimpanan dibatalkan karena transaksi serupa sudah ada.");
    }
    return kirimTransaksi(d, id, true);
  }
}

/* ------------------------------------------------------------------ boot -- */
async function boot() {
  try {
    const tahunDiminta = S.tahun || "";
    const d = await api("/bootstrap" + (tahunDiminta ? `?tahun=${tahunDiminta}` : ""));
    // Jangan menimpa tahun yang sedang dipilih dengan tahun lembaga.
    const tahunAktif = Number(S.tahun) || Number(d.lembaga.tahun) || new Date().getFullYear();
    Object.assign(S, {
      lembaga: d.lembaga, tahap: d.tahap, sumber: d.sumber, ringkasan: d.ringkasan,
      rekapTahap: d.rekap_tahap, rekapKategori: d.rekap_kategori, pajak: d.pajak,
      rekanan: d.rekanan || [], tahun: tahunAktif,
      tahunTersedia: d.tahun_tersedia || d.tahun || [],
      saldoAwal: d.saldo_awal || null,
      tahunTerkunci: !!d.tahun_terkunci,
      folderCloud: d.folder_cloud || null,
      kesiapanLpj: d.kesiapan_lpj || null,
      kategori: d.kategori,
    });
    perbaruiInfoCloud();
    el("merek-nama").textContent = "Pembukuan BOS";
    el("merek-ket").textContent = `${S.lembaga.nama || "Lembaga"} · ${S.tahun}`;
    const pt = el("pilih-tahun");
    const tahunAda = [...new Set([...(S.tahunTersedia || []).map(String), String(S.tahun)])].sort();
    pt.innerHTML = tahunAda.map((t) => `<option value="${t}">${t}</option>`).join("");
    pt.value = String(S.tahun);
    perbaruiTombolTambah();
    const pesanUpdate = sessionStorage.getItem("bos-update-berhasil");
    if (pesanUpdate) {
      sessionStorage.removeItem("bos-update-berhasil");
      setTimeout(() => toast(`Aplikasi berhasil diperbarui ke versi ${pesanUpdate}.`), 300);
    }
  } catch (e) {
    el("isi").innerHTML = `<div class="kartu"><div class="badan"><b>Gagal memuat data.</b>
      <p>${esc(e.message)}</p><p class="info-kecil">Pastikan server berjalan dan database sudah diisi
      (<code>python migrate.py</code>).</p></div></div>`;
  }
}

async function muatData() {
  const [trx, pagu] = await Promise.all([
    api("/transaksi?tahun=" + S.tahun),
    api("/pagu"),
  ]);
  S.trx = trx;
  S.pagu = pagu;
}

/* ----------------------------------------------------------------- render -- */
const JUDUL = {
  dashboard: ["Dashboard", "Ringkasan keuangan BOS"],
  transaksi: ["Transaksi", "Catatan penerimaan dan pengeluaran"],
  anggaran: ["Anggaran & Realisasi", "Pagu per rekening dan realisasinya"],
  rekening: ["Kode Rekening", "Daftar kode dan nama rekening"],
  aset: ["Aset & Inventaris", "Buku aset yang dibeli dengan dana BOS"],
  laporan: ["Laporan & Cetak", "Semua format LPJ dan lampiran SPJ"],
  rekonsiliasi: ["Rekonsiliasi Bank", "Cocokkan mutasi bank dengan buku"],
  pajak: ["Pajak & SSPD", "Rekapitulasi pajak, setor, dan bukti SSPD/NTPN"],
  rekanan: ["Rekanan & Toko", "Master toko, penyedia, dan status PKP"],
  tahap: ["Tahap & Sumber Dana", "Atur tahap penyaluran dan sumber dana"],
  lembaga: ["Identitas Lembaga", "Data yang muncul di kop laporan"],
  pembaruan: ["Pembaruan Aplikasi", "Pasang paket versi terbaru tanpa kehilangan data"],
  data: ["Data & Cadangan", "Backup, ekspor, dan riwayat perubahan"],
};

function bukaDataSaldo() {
  S.dataTab = "saldo";
  gantiView("data");
}

function perbaruiInfoTahun() {
  const box = el("info-tahun");
  if (!box) return;
  if (!S.tahunTerkunci) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  box.hidden = false;
  box.innerHTML = `
    <div class="info-tahun-isi">
      <span class="info-tahun-ikon">${ikon("peringatan")}</span>
      <div class="info-tahun-teks">
        <b>Tahun anggaran ${esc(S.tahun)} sudah ditutup.</b>
        <span>Transaksi baru tidak dapat ditambahkan. Buka kembali lewat Data &amp; Cadangan → Saldo &amp; Tutup Tahun bila diperlukan.</span>
      </div>
      <button type="button" class="tbl putih kecil" onclick="bukaDataSaldo()">Buka pengaturan tahun</button>
    </div>`;
}

function perbaruiInfoCloud() {
  const box = el("info-cloud");
  if (!box) return;
  const fc = S.folderCloud;
  if (!fc || !fc.terdeteksi) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  const penyedia = (Array.isArray(fc.penyedia) ? fc.penyedia : [fc.penyedia])
    .filter(Boolean).join(", ") || "cloud";
  const lokasi = (Array.isArray(fc.lokasi) ? fc.lokasi : []).map((x) =>
    x.jenis === "data" ? "folder data" : x.jenis === "backup" ? "folder cadangan" : "folder program");
  box.hidden = false;
  box.innerHTML = `
    <div class="info-cloud-isi">
      <span class="info-cloud-ikon">${ikon("peringatan")}</span>
      <div>
        <b>Folder aplikasi berada di lokasi sinkronisasi cloud (${esc(penyedia)}).</b>
        <span>Lokasi terdeteksi: ${esc([...new Set(lokasi)].join(", ") || "folder aplikasi")}. Database dapat tersinkron saat aplikasi masih menulis. Ini peringatan, bukan berarti data rusak.</span>
        <span class="info-cloud-ket">Unduh salinan backup ke lokasi lain di luar folder cloud dan pindahkan data ke lokasi lokal, misalnya <code>${esc(fc.saran_lokasi || "")}</code>.</span>
        <div class="info-cloud-aksi">
          <button type="button" class="tbl kecil" onclick="bukaPindahCloud()">Pindah Data ke Lokasi Lokal</button>
          <button type="button" class="tbl putih kecil" onclick="gantiView('data')">Data &amp; Cadangan</button>
        </div>
      </div>
    </div>`;
}

function bukaPindahCloud() {
  const fc = S.folderCloud || {};
  const saran = fc.saran_lokasi || "";
  const isi = `
    <div class="peringatan info" style="margin-bottom:14px">
      Server akan berhenti sementara untuk penyimpanan baru selama penyalinan: aplikasi
      menolak penyimpanan baru dan menunggu proses simpan yang sedang berjalan selesai.
      Data sumber tidak dihapus atau ditimpa.
    </div>
    <div class="form-grid">
      <label class="lapangan penuh"><span>Folder tujuan lokal <i class="wajib">*</i></span>
        <input type="text" id="pindah-tujuan" value="${esc(saran)}" placeholder="C:\\BOS-PKPPS" autocomplete="off">
        <small class="info-kecil">Gunakan folder lokal di luar sinkronisasi cloud, berbeda dari lokasi
          aplikasi sekarang, dan kosong atau belum ada.</small>
      </label>
    </div>
    <p class="info-kecil" style="margin:12px 0 0">Yang disalin otomatis: folder <code>data/</code> —
      database memakai API backup SQLite agar konsisten dengan WAL lalu diperiksa
      <code>PRAGMA integrity_check</code>, beserta lampiran dan cadangan. Folder program
      (aplikasi, <code>runtime</code>, launcher) disalin manual setelah aplikasi ditutup karena
      Windows dapat mengunci berkas program saat server berjalan.</p>
    <ol class="info-kecil" style="margin:8px 0 0; padding-left:18px">
      <li>Folder tujuan harus berbeda dari sumber dan bukan folder cloud.</li>
      <li>Penyimpanan baru ditolak sementara; setelah simpan aktif selesai, data disalin.</li>
      <li>Bila gagal, data sumber tetap utuh dan salinan gagal dibersihkan.</li>
      <li>Setelah berhasil, ikuti langkah menutup aplikasi dan menyalin folder program ke lokasi baru.</li>
    </ol>`;
  bukaModal("Pindah Data ke Lokasi Lokal", isi, {
    teks: "Salin Data Aman",
    proses: "Menyalin…",
    simpan: async () => {
      const tujuan = (el("pindah-tujuan")?.value || "").trim();
      if (!tujuan) throw new Error("Folder tujuan wajib diisi.");
      return await api("/pindah-cloud", {
        method: "POST",
        body: JSON.stringify({ tujuan, konfirmasi: "pindah" }),
      });
    },
    sukses: (hasil) => {
      const langkah = (hasil.langkah || []).map((x) => `<li>${esc(x)}</li>`).join("");
      tutupModal();
      bukaModal("Data Berhasil Disalin", `
        <div class="peringatan info" style="margin-bottom:12px">${esc(hasil.pesan || "Data berhasil disalin dan lolos pemeriksaan integritas.")}</div>
        <div class="form-grid">
          <div class="lapangan penuh"><span>Folder data sumber</span><code>${esc(hasil.sumber || "")}</code></div>
          <div class="lapangan penuh"><span>Database tujuan</span><code>${esc(hasil.database || hasil.tujuan_data || "")}</code></div>
        </div>
        <p class="info-kecil" style="margin-top:12px">Integritas salinan: <b>${esc(hasil.integritas || "ok")}</b>.
          Aplikasi belum berpindah otomatis — selesaikan langkah berikut:</p>
        <ol class="info-kecil" style="margin:8px 0 0; padding-left:18px">${langkah}</ol>`);
    },
  });
}

function perbaruiTombolTambah() {
  const b = el("btn-tambah");
  if (!b) return;
  b.hidden = S.view !== "dashboard";
  b.disabled = !!S.tahunTerkunci;
  b.title = S.tahunTerkunci
    ? "Tahun ini sudah ditutup, tidak bisa tambah transaksi."
    : "Tambah transaksi baru";
  perbaruiInfoTahun();
  perbaruiInfoCloud();
}

async function gantiView(v) {
  S.view = v;
  el("isi").dataset.view = v;
  document.querySelectorAll("#nav button").forEach((b) => {
    const aktif = b.dataset.view === v;
    b.classList.toggle("aktif", aktif);
    if (aktif) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  const [j, sub] = JUDUL[v] || ["", ""];
  el("judul").textContent = j;
  el("subjudul").textContent = sub;
  el("pilih-masa").hidden = v !== "dashboard";
  document.getElementById("app")?.classList.remove("menu-terbuka");
  el("btn-menu")?.setAttribute("aria-expanded", "false");
  perbaruiTombolTambah();
  el("isi").innerHTML = `<div class="kosong">Memuat…</div>`;
  try {
    await muatData();
    await render();
  } catch (e) {
    el("isi").innerHTML = `<div class="kartu"><div class="badan">${esc(e.message)}</div></div>`;
  }
}

async function render() {
  el("isi").dataset.view = S.view;
  if (S.view === "dashboard") return viewDashboard();
  if (S.view === "transaksi") return viewTransaksi();
  if (S.view === "anggaran") return viewAnggaran();
  if (S.view === "rekening") return viewRekening();
  if (S.view === "aset") return viewAset();
  if (S.view === "laporan") return viewLaporan();
  if (S.view === "rekonsiliasi") return viewRekonsiliasi();
  if (S.view === "pajak") return viewPajak();
  if (S.view === "rekanan") return viewRekanan();
  if (S.view === "tahap") return viewTahap();
  if (S.view === "lembaga") return viewLembaga();
  if (S.view === "pembaruan") return viewPembaruan();
  if (S.view === "data") return viewData();
}

/* ------------------------------------------------------------- dashboard -- */
function ikon(nama) {
  const isi = {
    peringatan: `<path d="M12 3 2.8 19a1.4 1.4 0 0 0 1.2 2h16a1.4 1.4 0 0 0 1.2-2L12 3z"/><path d="M12 9v5M12 17.5h.01"/>`,
    centang: `<path d="m4.5 12.5 5 5L19.5 6.5"/>`,
    terima: `<path d="M12 4v14M6 12l6 6 6-6"/>`,
    belanja: `<path d="M4 7h16l-1.5 12h-13L4 7z"/><path d="M8 7V5a4 4 0 0 1 8 0v2"/>`,
    mutasi: `<path d="M4 8h16M16 4l4 4-4 4M20 16H4M8 12l-4 4 4 4"/>`,
    pajak: `<path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3z"/><path d="M9 8h6M9 12h6"/>`,
    segarkan: `<path d="M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4"/>`,
    kuitansi: `<path d="M6 3h12v18l-2.5-1.5L13 21l-2.5-1.5L8 21l-2-1.5V3z"/><path d="M9 8h6M9 12h6M9 16h4"/>`,
    printer: `<path d="M6 9V3h12v6"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="7" rx="1"/>`,
    pensil: `<path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3z"/><path d="M13.5 6.5l4 4"/>`,
    sampah: `<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/>`,
  }[nama] || "";
  return `<svg viewBox="0 0 24 24" aria-hidden="true">${isi}</svg>`;
}

function svgDoughnut(percent, color = "var(--hijau3)") {
  const r = 18;
  const c = 2 * Math.PI * r;
  const offset = c - (Math.min(100, Math.max(0, percent)) / 100) * c;
  return `
    <svg width="46" height="46" viewBox="0 0 44 44" aria-hidden="true" style="transform:rotate(-90deg);flex:none">
      <circle cx="22" cy="22" r="${r}" fill="none" stroke="var(--garis)" stroke-width="5" />
      <circle cx="22" cy="22" r="${r}" fill="none" stroke="${color}" stroke-width="5" 
              stroke-dasharray="${c}" stroke-dashoffset="${offset}" stroke-linecap="round" />
      <text x="22" y="22" font-size="10" font-weight="700" fill="var(--teks)" 
            text-anchor="middle" dominant-baseline="middle" style="transform:rotate(90deg);transform-origin:22px 22px">
        ${Math.round(percent)}%
      </text>
    </svg>`;
}

function rpRingkas(n) {
  const v = Number(n) || 0;
  const a = Math.abs(v);
  const fmt = (x, d) => x.toLocaleString("id-ID", { maximumFractionDigits: d });
  if (a >= 1e9) return `Rp ${fmt(v / 1e9, 1)} M`;
  if (a >= 1e6) return `Rp ${fmt(v / 1e6, 1)} jt`;
  if (a >= 1e3) return `Rp ${fmt(v / 1e3, 0)} rb`;
  return rp(v);
}

function mutasiInternal(t) {
  const dari = String(t?.dari || "").trim();
  const ke = String(t?.ke || "").trim();
  return (dari === "Kas" || dari === "Bank") &&
    (ke === "Kas" || ke === "Bank") && dari !== ke;
}

function grafikPaguRealisasi(data) {
  const daftar = (data || [])
    .filter((k) => (Number(k.anggaran) || 0) > 0 || (Number(k.realisasi) || 0) > 0)
    .sort((a, b) => (Number(b.anggaran) || 0) - (Number(a.anggaran) || 0))
    .slice(0, 8);
  if (!daftar.length) return `<div class="chart-kosong">Belum ada pagu atau realisasi.</div>`;
  const max = Math.max(1, ...daftar.map((k) => Math.max(Number(k.anggaran) || 0, Number(k.realisasi) || 0)));
  const baris = daftar.map((k) => {
    const pagu = Number(k.anggaran) || 0;
    const real = Number(k.realisasi) || 0;
    const wPagu = Math.max(0, Math.min(100, (pagu / max) * 100));
    const wReal = Math.max(0, Math.min(100, (real / max) * 100));
    const lewat = pagu > 0 && real > pagu;
    return `
      <div class="graf-hbar-baris">
        <div class="graf-hbar-label">
          <b>${esc(k.kode || "")}</b>
          <span title="${esc(k.nama || "")}">${esc(k.nama || "-")}</span>
        </div>
        <div class="graf-hbar-batang">
          <div class="graf-hbar-track" title="Pagu ${rp(pagu)}">
            <div class="graf-hbar-fill pagu" style="width:${wPagu}%"></div>
          </div>
          <div class="graf-hbar-track" title="Realisasi ${rp(real)}">
            <div class="graf-hbar-fill ${lewat ? "lewat" : "realisasi"}" style="width:${wReal}%"></div>
          </div>
          <div class="graf-hbar-nilai">
            <span class="v-pagu">Pagu ${rp(pagu)}</span>
            <span class="v-realisasi">Realisasi ${rp(real)} (${pct(k.persen)})</span>
          </div>
        </div>
      </div>`;
  }).join("");
  const ringkas = daftar.map((k) => `${k.nama}: pagu ${rp(k.anggaran)}, realisasi ${rp(k.realisasi)}`).join(". ");
  return `<div class="graf-hbar" role="img" aria-label="Perbandingan pagu dan realisasi ${daftar.length} komponen terbesar. ${esc(ringkas)}">${baris}</div>
    <div class="chart-legend">
      <span><span class="titik" style="background:#8FB0C0"></span>Pagu</span>
      <span><span class="titik" style="background:var(--hijau2)"></span>Realisasi</span>
    </div>`;
}

function grafikTahapBertumpuk(tahap) {
  const daftar = (tahap || []).filter((t) => (Number(t.realisasi) || 0) > 0);
  if (!daftar.length) return "";
  const totalPagu = daftar.reduce((a, t) => a + (Number(t.anggaran) || 0), 0);
  const totalReal = daftar.reduce((a, t) => a + (Number(t.realisasi) || 0), 0);
  const acuan = Math.max(totalPagu, totalReal, 1);
  const warna = ["#176B56", "#4C7F99", "#C6A46A", "#7FB5A3", "#8FB0C0", "#D8BE91"];
  const segs = daftar.map((t, i) => {
    const w = Math.max(0, Math.min(100, ((Number(t.realisasi) || 0) / acuan) * 100));
    const w2 = warna[i % warna.length];
    return `<div class="graf-stack-seg" style="width:${w}%;background:${w2}" title="${esc(t.nama)}: ${rp(t.realisasi)} (${pct(t.persen)})"></div>`;
  }).join("");
  const legenda = daftar.map((t, i) => {
    const w2 = warna[i % warna.length];
    return `<span><i style="background:${w2}"></i>${esc(t.nama)} <b>${rp(t.realisasi)}</b></span>`;
  }).join("");
  const ringkas = daftar.map((t) => `${t.nama}: ${rp(t.realisasi)} (${pct(t.persen)})`).join(". ");
  return `<div class="graf-stack" role="img" aria-label="Realisasi per tahap. ${esc(ringkas)}">${segs}</div>
    <div class="graf-stack-legenda">${legenda}</div>`;
}

function grafikSaldo(S, masa = S.masaGrafik) {
  const trx = [...S.trx]
    .filter((t) => t.tanggal && !isNaN(new Date(t.tanggal).getTime()))
    .sort((a, b) => String(a.tanggal).localeCompare(String(b.tanggal)));
  let anchor;
  if (trx.length) {
    anchor = new Date(Math.max(...trx.map((t) => new Date(t.tanggal).getTime())));
  } else if (S.tahun && Number(S.tahun) !== new Date().getFullYear()) {
    anchor = new Date(Number(S.tahun), 11, 0);
  } else {
    anchor = new Date();
  }
  const r = S.ringkasan || {};
  const awalKas = Number(r.saldo_awal_kas) || 0;
  const awalBank = Number(r.saldo_awal_bank) || 0;
  const pendek = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
  const data = [];
  for (let i = masa - 1; i >= 0; i--) {
    const cur = new Date(anchor.getFullYear(), anchor.getMonth() - i, 1);
    const y = cur.getFullYear();
    const m = cur.getMonth();
    const akhirHari = new Date(y, m + 1, 0).getDate();
    const akhir = `${y}-${String(m + 1).padStart(2, "0")}-${String(akhirHari).padStart(2, "0")}`;
    let kas = awalKas, bank = awalBank;
    for (const t of trx) {
      if (String(t.tanggal) > akhir) break;
      kas += (Number(t.masuk_kas) || 0) - (Number(t.keluar_kas) || 0);
      bank += (Number(t.masuk_bank) || 0) - (Number(t.keluar_bank) || 0);
    }
    data.push({ label: pendek[m + 1], kas, bank, akhir });
  }
  if (!trx.length && !awalKas && !awalBank) {
    return `<div class="chart-kosong">Belum ada saldo atau transaksi untuk ditampilkan.</div>`;
  }
  const semua = data.flatMap((d) => [d.kas, d.bank]);
  const minV = Math.min(...semua);
  const maxV = Math.max(...semua);
  const pad = Math.max(1, (maxV - minV) * 0.15 || maxV * 0.1);
  const lo = minV - pad;
  const hi = maxV + pad;
  const W = 640, H = 214, kiri = 68, kanan = 14, atas = 20, bawah = 172;
  const plotW = W - kiri - kanan;
  const plotH = bawah - atas;
  const xAt = (i) => data.length === 1 ? kiri + plotW / 2 : kiri + (i / (data.length - 1)) * plotW;
  const yAt = (v) => atas + ((hi - v) / (hi - lo || 1)) * plotH;
  const garisY = [hi, (hi + lo) / 2, lo].map((v) => `
    <line x1="${kiri}" y1="${yAt(v)}" x2="${W - kanan}" y2="${yAt(v)}" stroke="#E2E9E4" stroke-width="1"/>
    <text x="${kiri - 8}" y="${yAt(v) + 3.5}" text-anchor="end" font-size="10" fill="var(--redup)">${rpRingkas(v)}</text>`).join("");
  const labelX = data.map((d, i) => `
    <text x="${xAt(i)}" y="${bawah + 20}" text-anchor="middle" font-size="10.5" fill="var(--redup)">${d.label}</text>`).join("");
  const seri = (kunci, warna, offsetLabel) => {
    const titik = data.map((d, i) => `${xAt(i)},${yAt(d[kunci])}`).join(" ");
    const dots = data.map((d, i) => `
      <circle cx="${xAt(i)}" cy="${yAt(d[kunci])}" r="3" fill="#FBFCFA" stroke="${warna}" stroke-width="1.8">
        <title>${d.label} ${d.akhir}: ${rp(d[kunci])}</title>
      </circle>`).join("");
    const akhirIdx = data.length - 1;
    const lx = xAt(akhirIdx);
    const ly = yAt(data[akhirIdx][kunci]) + offsetLabel;
    const labelAkhir = `<text x="${Math.min(W - 4, lx)}" y="${ly}" text-anchor="end" font-size="10.5" font-weight="650" fill="${warna}">${rpRingkas(data[akhirIdx][kunci])}</text>`;
    return `<polyline points="${titik}" fill="none" stroke="${warna}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>${dots}${labelAkhir}`;
  };
  const akhir = data[data.length - 1];
  const kasWarna = "#176B56", bankWarna = "#4C7F99";
  const dekat = Math.abs(yAt(akhir.kas) - yAt(akhir.bank)) < 14;
  const html = `
    <div class="chart-wrap">
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tren saldo kas dan bank ${masa} bulan terakhir. Saldo kas ${rp(akhir.kas)}, saldo bank ${rp(akhir.bank)}.">
        ${garisY}${labelX}
        ${seri("bank", bankWarna, dekat ? 13 : -6)}
        ${seri("kas", kasWarna, -6)}
      </svg>
      <p class="sr-only">${data.map((d) => `${d.label}: saldo kas ${rp(d.kas)}, saldo bank ${rp(d.bank)}`).join(". ")}</p>
      <div class="chart-nilai">
        <span><i style="background:${kasWarna}"></i>Saldo Kas <b>${rp(akhir.kas)}</b></span>
        <span><i style="background:${bankWarna}"></i>Saldo Bank <b>${rp(akhir.bank)}</b></span>
      </div>
    </div>`;
  return html;
}

function viewDashboard() {
  const r = S.ringkasan;
  const realisasiPersen = r.total_pagu ? (r.total_realisasi / r.total_pagu) * 100 : 0;
  const kes = S.kesiapanLpj || null;
  const transaksiKurang = (kata) => (Array.isArray(kes?.kurang) ? kes.kurang : []).filter(
    (x) => (x.dokumen_kurang || []).some((l) => String(l).toLowerCase().includes(kata))
  );
  const k = S.kesiapanLpj || {
    tahun: S.tahun, semester: "II", periode: { label: "Semester II (Jul–Des)" },
    tenggat: null, status_tenggat: "belum diatur", status_tenggat_teks: "Tenggat belum diatur",
    hari_ke_tenggat: null, jumlah_transaksi: 0, transaksi_lengkap: 0, transaksi_kurang: 0,
    persen: 0, jumlah_wajib: 0, jumlah_lengkap: 0, kurang: [], pajak_terutang: [],
    saldo: { kas: 0, bank: 0, total: 0 },
  };
  const semLpj = k.semester === "I" ? "I" : "II";
  const kurangLpj = Array.isArray(k.kurang) ? k.kurang : [];
  const warnaTenggat = k.status_tenggat === "lewat" ? "merah"
    : (k.status_tenggat === "hari ini" ? "kuning"
      : (k.status_tenggat === "akan datang" ? "hijau" : "abu"));
  const pajakLpj = (k.pajak_terutang || []).reduce(
    (a, x) => a + (Number(x.terutang) || 0), 0
  );
  const barisLpj = kurangLpj.map((x) => `
    <tr>
      <td class="k">${esc(x.tanggal)}</td>
      <td><b>${esc(x.uraian)}</b>${x.no_bukti ? `<div class="info-kecil">${esc(x.no_bukti)}</div>` : ""}</td>
      <td><span class="lencana biru">${esc(x.jenis || "")}</span></td>
      <td>${esc((x.dokumen_kurang || []).join(", "))}</td>
      <td class="n">${rp(x.nilai)}</td>
      <td class="n"><button type="button" class="tbl putih kecil"
        onclick="formTransaksi(${Number(x.id) || 0})">Buka</button></td>
    </tr>`).join("");
  const panelLpj = `
    <div class="kartu" style="margin-top:18px">
      <div class="kepala">
        <h2>Kesiapan LPJ</h2>
        <span class="lencana ${warnaTenggat}">${esc(k.status_tenggat_teks || "Tenggat belum diatur")}</span>
        <div class="kanan" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <label class="lapangan" style="min-width:190px"><span>Periode LPJ</span>
            <select id="lpj-semester" onchange="muatKesiapanLpj(this.value)">
              <option value="I" ${semLpj === "I" ? "selected" : ""}>Semester I (Jan–Jun)</option>
              <option value="II" ${semLpj === "II" ? "selected" : ""}>Semester II (Jul–Des)</option>
            </select></label>
        </div>
      </div>
      <div class="badan">
        <div class="grid k4">
          <div class="stat">
            <div class="label">Kelengkapan administratif</div>
            <div class="nilai nilai-besar">${pct((Number(k.persen) || 0) / 100)}</div>
            <div class="sub">${Number(k.transaksi_lengkap) || 0} dari ${Number(k.jumlah_transaksi) || 0} transaksi lengkap</div>
          </div>
          <div class="stat">
            <div class="label">Dokumen wajib</div>
            <div class="nilai">${Number(k.jumlah_lengkap) || 0} / ${Number(k.jumlah_wajib) || 0}</div>
            <div class="sub">${Number(k.transaksi_kurang) || 0} transaksi perlu dilengkapi</div>
          </div>
          <div class="stat">
            <div class="label">Tenggat LPJ</div>
            <div class="nilai" style="font-size:18px">${esc(k.tenggat || "Belum diatur")}</div>
            <div class="sub">${esc(k.status_tenggat_teks || "Tenggat belum diatur")}</div>
          </div>
          <div class="stat">
            <div class="label">Pajak terutang</div>
            <div class="nilai">${rp(pajakLpj)}</div>
            <div class="sub">Saldo kas ${rp(k.saldo?.kas || 0)} · bank ${rp(k.saldo?.bank || 0)}</div>
          </div>
        </div>
        <div style="margin-top:12px;display:flex;gap:10px;align-items:end;flex-wrap:wrap">
          <label class="lapangan" style="max-width:190px"><span>Tenggat laporan (opsional)</span>
            <input type="date" id="lpj-tenggat" value="${esc(k.tenggat || "")}"></label>
          <button type="button" class="tbl putih kecil" onclick="simpanTenggatLpj()">Simpan tenggat</button>
          <span class="info-kecil">Bila kosong, status ditampilkan "Tenggat belum diatur".</span>
        </div>
        <div style="margin-top:14px" class="tabel-bungkus">
          <table class="tabel compact">
            <thead><tr><th style="width:90px">Tanggal</th><th>Transaksi</th>
              <th style="width:110px">Jenis</th><th>Dokumen kurang</th>
              <th style="width:105px" class="n">Nilai</th><th style="width:70px"></th></tr></thead>
            <tbody>${barisLpj || `<tr><td colspan="6" class="kosong">Semua transaksi pada periode ini sudah lengkap menurut aturan aplikasi.</td></tr>`}</tbody>
          </table>
        </div>
        <div class="info-kecil" style="margin-top:8px">
          Alat bantu administratif, bukan penilaian resmi. Transaksi tidak dikunci;
          aturan dokumen mengikuti jenis transaksi.
        </div>
      </div>
    </div>`;
  const tanpaKuitansi = transaksiKurang("kuitansi");
  const tanpaFaktur = transaksiKurang("faktur");
  const tanpaFoto = transaksiKurang("foto");
  const terutang = Number(r.pajak_terutang) || 0;
  const sisaTahap = S.rekapTahap.filter((t) => t.sisa > 0.5);

  const kartu = [
    { label: "Saldo Kas", nilai: rp(r.saldo_kas), sub: "Saldo tunai di kas", besar: true },
    { label: "Saldo Bank", nilai: rp(r.saldo_bank), sub: "Saldo rekening bank", besar: true },
    { label: "Realisasi dibanding Pagu", nilai: rp(r.total_realisasi),
      sub: `${pct(realisasiPersen / 100)} dari pagu ${rp(r.total_pagu)} · sisa ${rp(r.sisa_pagu)}`,
      tone: realisasiPersen > 100 ? "merah" : "hijau", doughnut: realisasiPersen },
    { label: "Pajak Terutang", nilai: rp(terutang),
      sub: terutang > 0 ? "Belum disetor" : "Semua sudah disetor",
      tone: terutang > 0 ? "merah" : "" },
  ];

  const tahapBar = S.rekapTahap.map((t) => {
    const urut = S.tahap.findIndex((x) => x.id === t.id);
    const next = S.tahap[urut + 1];
    return `
    <div class="tahap-baris">
      <div class="tahap-kepala">
        <b>${esc(t.nama)}</b>
        <span class="info-kecil">${rp(t.realisasi)} / ${rp(t.anggaran)}</span>
        <span class="kanan">${pct(t.persen)}</span>
      </div>
      <div class="bar"><span style="width:${Math.min(100, t.persen * 100)}%"></span></div>
      <div class="tahap-kaki">
        <span class="info-kecil">Sisa ${rp(t.sisa)}</span>
        ${t.sisa > 0.5 && next ? `<button class="tautan" style="font-size:11px"
          onclick="lanjutkanSisa(${t.id}, ${next.id})"
          title="Lanjutkan sisa ke ${esc(next.nama)}">Lanjutkan →</button>` : ""}
      </div>
    </div>`;
  }).join("") || `<div class="kosong">Belum ada tahap.</div>`;

  const komponen = S.rekapKategori.filter((k) => k.anggaran || k.realisasi).map((k) => `
    <tr>
      <td class="c kode">${k.kode}</td>
      <td>${esc(k.nama)}</td>
      <td class="n">${num(k.anggaran)}</td>
      <td class="n">${num(k.realisasi)}</td>
      <td class="n">${num(k.sisa)}</td>
      <td class="c" style="text-align:center; vertical-align:middle">${pct(k.persen)}</td>
      <td style="width:110px"><div class="bar" style="margin:0"><span style="width:${Math.min(100, k.persen * 100)}%"></span></div></td>
    </tr>`).join("");

  const terbaru = [...S.trx].slice(-8).reverse().map((t) => {
    const mutasi = mutasiInternal(t);
    const ket = mutasi ? `<div class="sub2">Mutasi ${esc(t.dari)} → ${esc(t.ke)}</div>` : "";
    return `
    <tr>
      <td class="k">${tgl(t.tanggal)}</td>
      <td class="kode">${esc(t.no_bukti)}</td>
      <td>${esc(t.uraian)}${t.kode ? `<div class="sub2">${esc(t.kode)} · ${esc(t.nama_rekening || "")}</div>` : ""}${ket}</td>
      <td class="k">${esc(t.nama_tahap || "")}</td>
      <td class="n">${mutasi ? "—" : (t.masuk_kas + t.masuk_bank ? num(t.masuk_kas + t.masuk_bank) : "")}</td>
      <td class="n">${mutasi ? "—" : (t.keluar_kas + t.keluar_bank ? num(t.keluar_kas + t.keluar_bank) : "")}</td>
    </tr>`;
  }).join("");

  const tindak = [];
  if (tanpaKuitansi.length) tindak.push({
    teks: `${tanpaKuitansi.length} transaksi belanja belum ditandai punya kuitansi.`,
    aksi: "gantiView('transaksi')", label: "Periksa transaksi",
  });
  if (tanpaFaktur.length) tindak.push({
    teks: `${tanpaFaktur.length} transaksi belum punya faktur/nota.`,
    aksi: "gantiView('transaksi')", label: "Periksa transaksi",
  });
  if (tanpaFoto.length) tindak.push({
    teks: `${tanpaFoto.length} transaksi belum ada dokumentasi foto.`,
    aksi: "gantiView('transaksi')", label: "Periksa transaksi",
  });
  if (terutang > 0) tindak.push({
    tone: "merah",
    teks: `Pajak terutang ${rp(terutang)} belum disetor.`,
    aksi: "gantiView('pajak')", label: "Buka pajak",
  });
  if (sisaTahap.length) tindak.push({
    teks: `Sisa anggaran belum terserap: ${sisaTahap.map((t) => `${esc(t.nama)} ${rp(t.sisa)}`).join(", ")}.`,
    aksi: "gantiView('anggaran')", label: "Lihat anggaran",
  });

  const perhatian = tindak.length
    ? tindak.map((x) => `
        <div class="tindak-item">
          <span class="tindak-ikon ${x.tone || ""}">${ikon("peringatan")}</span>
          <div class="tindak-teks">${x.teks}</div>
          <button type="button" class="tbl putih kecil" onclick="${x.aksi}">${x.label}</button>
        </div>`).join("")
    : `<div class="tindak-kosong"><span class="tindak-ikon hijau">${ikon("centang")}</span>
        Tidak ada administrasi yang perlu ditindaklanjuti.</div>`;

  const l = S.lembaga || {};
  const terisi = (v) => String(v ?? "").trim() !== "";
  const tugas = [
    { judul: "Identitas lembaga", ket: "Nama, NPSN, alamat, kepala, dan bendahara",
      selesai: ["nama", "npsn", "alamat", "kepala", "bendahara"].every((k) => terisi(l[k])),
      aksi: "gantiView('lembaga')", label: "Lengkapi" },
    { judul: "Rekening bank", ket: "Bank, nomor rekening, dan nama pemilik",
      selesai: ["bank", "no_rekening", "nama_rekening"].every((k) => terisi(l[k])),
      aksi: "gantiView('lembaga')", label: "Lengkapi" },
    { judul: "Saldo awal", ket: "Saldo kas/bank awal tahun",
      selesai: !!(S.saldoAwal && (Number(S.saldoAwal.kas) || Number(S.saldoAwal.bank))),
      aksi: "bukaDataSaldo()", label: "Atur saldo" },
    { judul: "Pagu anggaran", ket: "Pagu per kode rekening",
      selesai: Number(r.total_pagu) > 0,
      aksi: "gantiView('anggaran')", label: "Isi pagu" },
    { judul: "Tahap penyaluran", ket: "Tahap penerimaan dana",
      selesai: (S.tahap || []).length > 0,
      aksi: "gantiView('tahap')", label: "Atur tahap" },
    { judul: "Sumber dana", ket: "Sumber penerimaan BOS",
      selesai: (S.sumber || []).length > 0,
      aksi: "gantiView('tahap')", label: "Atur sumber" },
    { judul: "Rekanan & toko", ket: "Penyedia barang/jasa",
      selesai: (S.rekanan || []).length > 0,
      aksi: "gantiView('rekanan')", label: "Tambah rekanan" },
  ];
  const selesaiTugas = tugas.filter((t) => t.selesai).length;
  const persenTugas = Math.round((selesaiTugas / tugas.length) * 100);
  const daftarTugas = tugas.map((t) => `
    <div class="tugas-item ${t.selesai ? "selesai" : "belum"}">
      <span class="tugas-ikon">${t.selesai ? ikon("centang") : ikon("peringatan")}</span>
      <div class="tugas-teks"><b>${t.judul}</b><span>${t.ket}</span></div>
      ${t.selesai
        ? `<span class="lencana hijau">Lengkap</span>`
        : `<button type="button" class="tbl putih kecil" onclick="${t.aksi}">${t.label}</button>`}
    </div>`).join("");

  el("isi").innerHTML = `
    <div class="grid k4">
      ${kartu.map((k) => `
        <div class="stat ${k.tone || ""}">
          <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px">
             <div style="min-width:0">
               <div class="label">${k.label}</div>
               <div class="nilai ${k.besar ? "nilai-besar" : ""}">${k.nilai}</div>
               <div class="sub">${k.sub}</div>
             </div>
             ${k.doughnut !== undefined ? svgDoughnut(k.doughnut, k.tone === "hijau" ? "var(--hijau2)" : k.tone === "merah" ? "var(--merah)" : "var(--emas)") : ""}
          </div>
        </div>`).join("")}
    </div>

    <div class="kartu kartu-tindak tindak-lanjut">
      <div class="kepala">
        <h2>Perlu ditindaklanjuti</h2>
        ${tindak.length ? `<span class="lencana kuning">${tindak.length} hal</span>` : ""}
      </div>
      <div class="badan">${perhatian}</div>
    </div>

    <div class="kartu tugas-kartu" style="margin-top:18px">
      <div class="kepala">
        <h2>Kelengkapan administrasi</h2>
        <span class="lencana ${selesaiTugas === tugas.length ? "hijau" : "kuning"}">${selesaiTugas}/${tugas.length} lengkap</span>
      </div>
      <div class="badan">
        <div class="tugas-kemajuan">
          <div class="bar"><span style="width:${persenTugas}%"></span></div>
          <span class="info-kecil">${persenTugas}% administrasi dasar siap</span>
        </div>
        <div class="tugas-daftar">${daftarTugas}</div>
      </div>
    </div>

    ${panelLpj}

    <div class="grid k2" style="margin-top:18px">
      <div class="kartu">
        <div class="kepala"><h2>Realisasi per Tahap</h2>
          <div class="kanan"><button class="tautan" onclick="gantiView('anggaran')">Lihat rincian →</button></div>
        </div>
        <div class="badan">
          ${grafikTahapBertumpuk(S.rekapTahap)}
          ${tahapBar}
        </div>
      </div>
      <div class="kartu">
        <div class="kepala"><h2>Tren Saldo Kas &amp; Bank ${S.masaGrafik} Bulan</h2></div>
        <div class="badan">${grafikSaldo(S, S.masaGrafik)}</div>
      </div>
    </div>

    <div class="kartu" style="margin-top:18px">
      <div class="kepala">
        <h2>Pagu vs Realisasi per Komponen</h2>
        <span class="ket">Komponen dengan pagu terbesar</span>
        <div class="kanan"><button class="tautan" onclick="gantiView('anggaran')">Buka anggaran →</button></div>
      </div>
      <div class="badan">${grafikPaguRealisasi(S.rekapKategori)}</div>
    </div>

    <div class="kartu" style="margin-top:18px">
      <div class="kepala"><h2>Realisasi per Komponen</h2>
        <div class="kanan"><button class="tautan" onclick="cetak('rekap')">Cetak rekap →</button></div>
      </div>
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th class="c" style="text-align:center; vertical-align:middle">Kode</th><th>Komponen</th><th class="n">Anggaran</th>
              <th class="n">Realisasi</th><th class="n">Sisa</th><th class="c" style="text-align:center; vertical-align:middle">%</th><th></th></tr></thead>
            <tbody>${komponen || `<tr><td colspan="7" class="kosong">Belum ada pagu.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="kartu" style="margin-top:18px">
      <div class="kepala"><h2>Transaksi Terakhir</h2>
        <div class="kanan"><button class="tautan" onclick="gantiView('transaksi')">Semua transaksi →</button></div>
      </div>
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th>Tanggal</th><th>Bukti</th><th>Uraian</th><th>Tahap</th>
              <th class="n">Masuk</th><th class="n">Keluar</th></tr></thead>
            <tbody>${terbaru || `<tr><td colspan="6" class="kosong">Belum ada transaksi.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
    </div>`;
}

/* ------------------------------------------------------------- transaksi -- */
async function viewTransaksi() {
  const q = new URLSearchParams({ tahun: S.tahun });
  if (S.f.bulan) q.set("bulan", S.f.bulan);
  if (S.f.tahap_id) q.set("tahap_id", S.f.tahap_id);
  if (S.f.sumber_id) q.set("sumber_id", S.f.sumber_id);
  if (S.f.q) q.set("q", S.f.q);
  const data = await api("/transaksi?" + q);

  const masuk = data.reduce((a, t) => a + (mutasiInternal(t) ? 0 : t.masuk_kas + t.masuk_bank), 0);
  const keluar = data.reduce((a, t) => a + (mutasiInternal(t) ? 0 : t.keluar_kas + t.keluar_bank), 0);

  const baris = data.map((t) => {
    const mutasi = mutasiInternal(t);
    const masukT = mutasi ? 0 : t.masuk_kas + t.masuk_bank;
    const keluarT = mutasi ? 0 : t.keluar_kas + t.keluar_bank;
    const pajak = [
      t.ppn_hitung > 0 ? `<span class="lencana kuning">PPN ${num(t.ppn_hitung)}</span>` : "",
      t.potongan_hitung > 0
        ? `<span class="lencana kuning">${esc(t.jenis_pajak || "PPh")} ${num(t.potongan_hitung)}</span>`
        : "",
      t.ke === "Pajak" ? `<span class="lencana biru">Setor pajak</span>` : "",
    ].filter(Boolean).join(" ");
    const aliran = `<span class="lencana abu">${mutasi ? "Mutasi " : ""}${esc(t.dari)} → ${esc(t.ke)}</span>`;
    return `<tr>
      <td class="k">${tgl(t.tanggal)}</td>
      <td class="kode">${esc(t.no_bukti || "-")}</td>
      <td>${esc(t.uraian)}${t.rincian ? `<div class="sub2">${esc(t.rincian)}</div>` : ""}
        <div class="sub2">${aliran} ${pajak}</div></td>
      <td class="k">${t.kode ? `<span class="kode">${esc(t.kode)}</span><div class="sub2">${esc(t.nama_rekening || "")}</div>` : ""}</td>
      <td class="k">${esc(t.nama_tahap || "")}</td>
      <td class="n">${mutasi ? "—" : (masukT ? num(masukT) : "")}</td>
      <td class="n">${mutasi ? "—" : (keluarT ? num(keluarT) : "")}</td>
      <td class="n">${num(t.nilai)}</td>
      <td class="c k aksi-sel aksi-sel-print">
        <div class="aksi-baris aksi-print">
          <div class="aksi-cetak">
            <button type="button" class="tautan ikon-saja" title="Kuitansi" aria-label="Kuitansi" onclick="cetak('kuitansi',{id:${t.id}})">${ikon("kuitansi")}</button>
            <button type="button" class="tautan ikon-saja" title="Cetak Paket SPJ" aria-label="Cetak Paket SPJ" onclick="cetak('paket',{id:${t.id}})">${ikon("printer")}</button>
          </div>
          <div class="aksi-kelola">
            <button type="button" class="tautan ikon-saja" title="Edit transaksi" aria-label="Edit transaksi" onclick="formTransaksi(${t.id})">${ikon("pensil")}</button>
            <button type="button" class="tautan hapus ikon-saja" title="Hapus transaksi" aria-label="Hapus transaksi" onclick="hapusTransaksi(${t.id})">${ikon("sampah")}</button>
          </div>
        </div>
      </td>
    </tr>`;
  }).join("");

  el("isi").innerHTML = `
    <div class="kartu">
      <div class="kepala">
        <h2>Ringkasan Transaksi</h2>
      </div>
      <div class="badan">
        <div class="grid k3">
          <div class="stat">
            <div class="label">Total Masuk</div>
            <div class="nilai" style="color:var(--hijau3)">${num(masuk)}</div>
          </div>
          <div class="stat">
            <div class="label">Total Keluar</div>
            <div class="nilai" style="color:var(--merah)">${num(keluar)}</div>
          </div>
          <div class="stat">
            <div class="label">Saldo Akhir</div>
            <div class="nilai">${num(masuk - keluar)}</div>
          </div>
        </div>
      </div>
    </div>

    <div class="kartu" style="margin-top:18px">
      <div class="kepala">
        <h2>Daftar Transaksi ${S.tahun}</h2>
        <div class="kanan">
          <button class="tbl putih kecil" onclick="gantiView('laporan')">Laporan</button>
          <button class="tbl kecil" onclick="formTransaksi()">+ Tambah</button>
        </div>
      </div>
      <div class="saring">
        <div><label>Bulan</label>
          <select id="f-bulan">
            <option value="">Semua bulan</option>
            ${BULAN.slice(1).map((b, i) => `<option value="${i + 1}" ${String(S.f.bulan) === String(i + 1) ? "selected" : ""}>${b}</option>`).join("")}
          </select></div>
        <div><label>Tahap</label>
          <select id="f-tahap">
            <option value="">Semua tahap</option>
            ${S.tahap.map((t) => `<option value="${t.id}" ${String(S.f.tahap_id) === String(t.id) ? "selected" : ""}>${esc(t.nama)}</option>`).join("")}
          </select></div>
        <div><label>Sumber Dana</label>
          <select id="f-sumber">
            <option value="">Semua sumber</option>
            ${(S.sumber || []).map((s) => `<option value="${s.id}" ${String(S.f.sumber_id) === String(s.id) ? "selected" : ""}>${esc(s.nama)}</option>`).join("")}
          </select></div>
        <div class="cari"><label>Cari</label>
          <input type="text" id="f-cari" placeholder="Uraian, nomor bukti, penerima, rekening…" value="${esc(S.f.q)}"></div>
        <div style="align-self:flex-end"><button class="tbl putih kecil" onclick="bersihkanSaring()" style="height:39px">Atur ulang</button></div>
      </div>
      <div class="badan tanpa">
        <div class="petunjuk-geser">Geser tabel ke samping untuk melihat kolom lainnya.</div>
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th>Tanggal</th><th>Bukti</th><th>Uraian</th><th>Rekening</th>
              <th>Tahap</th><th class="n">Penerimaan</th><th class="n">Pengeluaran</th>
              <th class="n">Nilai</th><th class="c" style="text-align:center; vertical-align:middle">Aksi</th></tr></thead>
            <tbody>${baris || `<tr><td colspan="9" class="kosong"><b>Belum ada transaksi</b>
              Klik “+ Tambah” untuk mencatat penerimaan atau belanja.</td></tr>`}</tbody>
            <tfoot><tr><td colspan="5">Jumlah (${data.length} baris)</td>
              <td class="n">${num(masuk)}</td><td class="n">${num(keluar)}</td>
              <td class="n">${num(data.reduce((a, t) => a + t.realisasi, 0))}</td><td></td></tr></tfoot>
          </table>
        </div>
      </div>
    </div>`;

  const ganti = (k, v) => { S.f[k] = v; viewTransaksi(); };
  el("f-bulan").onchange = (e) => ganti("bulan", e.target.value);
  el("f-tahap").onchange = (e) => ganti("tahap_id", e.target.value);
  el("f-sumber").onchange = (e) => ganti("sumber_id", e.target.value);
  let tmr;
  el("f-cari").oninput = (e) => {
    clearTimeout(tmr);
    tmr = setTimeout(() => ganti("q", e.target.value.trim()), 320);
  };
}

function bersihkanSaring() {
  S.f = { bulan: "", tahap_id: "", sumber_id: "", q: "" };
  viewTransaksi();
}

/* --------------------------------------------------------------- rekanan -- */
async function viewRekanan() {
  const data = await api("/rekanan");
  S.rekanan = data;
  const baris = data.map((r) => `<tr data-cari="${esc([r.nama, r.nama_jenis || r.jenis, r.alamat, r.telepon, r.npwp].filter(Boolean).join(" ").toLowerCase())}">
    <td><b>${esc(r.nama)}</b>${r.pkp ? ' <span class="lencana hijau">PKP</span>' : ""}</td>
    <td>${esc(r.nama_jenis || r.jenis)}</td>
    <td>${esc(r.alamat || "-")}</td>
    <td>${esc(r.telepon || "-")}</td>
    <td class="k">${esc(r.npwp || "-")}</td>
    <td class="n">${r.jumlah_transaksi || 0}</td>
    <td class="c k aksi-sel">
      <div class="aksi-baris">
        <button type="button" class="tautan ikon-saja" title="Edit rekanan" aria-label="Edit rekanan" onclick="formRekanan(${r.id})">${ikon("pensil")}</button>
        <button type="button" class="tautan hapus ikon-saja" title="Hapus rekanan" aria-label="Hapus rekanan" onclick="hapusRekanan(${r.id})">${ikon("sampah")}</button>
      </div>
    </td>
  </tr>`).join("");

  el("isi").innerHTML = `
    <div class="kartu">
      <div class="kepala">
        <h2>Rekanan & Toko</h2>
        <div class="kanan">
          <button class="tbl kecil" onclick="formRekanan()">+ Tambah Rekanan</button>
        </div>
      </div>
      <div class="saring">
        <div class="cari">
          <label for="f-rek-cari">Cari rekanan</label>
          <input type="text" id="f-rek-cari" placeholder="Nama, jenis, alamat, NPWP…">
        </div>
        <div class="hasil-cari" id="hasil-rek" aria-live="polite"></div>
      </div>
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th>Nama</th><th>Jenis</th><th>Alamat</th><th>Telepon</th>
              <th>NPWP</th><th class="n">Transaksi</th><th class="c" style="text-align:center; vertical-align:middle">Aksi</th></tr></thead>
            <tbody>${baris || `<tr><td colspan="7" class="kosong"><b>Belum ada rekanan</b>
              Tambah toko/penyedia agar nama dan alamat tidak diketik berulang.
              <div><button type="button" class="tbl putih kecil" onclick="formRekanan()">Tambah rekanan</button></div></td></tr>`}</tbody>
          </table>
        </div>
      </div>
    </div>`;

  pasangSaringTabel("f-rek-cari", "hasil-rek", "#isi table", "rekanan");
}

function formRekanan(id) {
  const r = id ? (S.rekanan || []).find((x) => x.id === id) || {} : {};
  const isi = `
    <div class="form-grid">
      <label class="lapangan penuh"><span>Nama <i class="wajib">*</i></span>
        <input type="text" id="r-nama" value="${esc(r.nama || "")}"
          placeholder="Nama toko / penyedia"></label>
      <label class="lapangan"><span>Jenis</span>
        <select id="r-jenis">
          ${[["toko", "Toko / Barang"], ["jasa", "Jasa"], ["orang", "Orang"]]
            .map(([k, l]) => `<option value="${k}" ${(r.jenis || "toko") === k ? "selected" : ""}>${l}</option>`).join("")}
        </select></label>
      <label class="lapangan"><span>Telepon</span>
        <input type="text" id="r-telepon" value="${esc(r.telepon || "")}"></label>
      <label class="lapangan penuh"><span>Alamat</span>
        <input type="text" id="r-alamat" value="${esc(r.alamat || "")}"></label>
      <label class="lapangan"><span>NPWP</span>
        <input type="text" id="r-npwp" value="${esc(r.npwp || "")}"></label>
      <label class="cek-baris"><input type="checkbox" id="r-pkp" ${r.pkp ? "checked" : ""}>
        Rekanan PKP (memungut PPN)</label>
      <label class="lapangan penuh"><span>Catatan</span>
        <input type="text" id="r-catatan" value="${esc(r.catatan || "")}"></label>
    </div>`;
  bukaModal(id ? "Ubah Rekanan" : "Tambah Rekanan", isi, {
    teks: id ? "Simpan Perubahan" : "Simpan Rekanan",
    simpan: async () => {
      const d = {
        id: id || null,
        nama: el("r-nama").value.trim(),
        jenis: el("r-jenis").value,
        alamat: el("r-alamat").value.trim(),
        telepon: el("r-telepon").value.trim(),
        npwp: el("r-npwp").value.trim(),
        pkp: el("r-pkp").checked ? 1 : 0,
        catatan: el("r-catatan").value.trim(),
      };
      if (!d.nama) throw new Error("Nama rekanan wajib diisi.");
      await api("/rekanan", {
        method: id ? "PUT" : "POST",
        body: JSON.stringify(d),
      });
      toast(id ? "Rekanan diperbarui." : "Rekanan ditambahkan.");
    },
  });
}

async function hapusRekanan(id) {
  const r = (S.rekanan || []).find((x) => x.id === id);
  if (!confirm(`Hapus rekanan “${r?.nama || "#" + id}”?`)) return;
  try {
    await api("/rekanan?id=" + id, { method: "DELETE" });
    toast("Rekanan dihapus.");
    await boot();
    await render();
  } catch (e) { toast(e.message, true); }
}

async function muatKesiapanLpj(semester) {
  const d = await api("/ringkasan?tahun=" + S.tahun + "&semester=" + encodeURIComponent(semester));
  S.kesiapanLpj = d.kesiapan_lpj || null;
  await gantiView("dashboard");
}

async function simpanTenggatLpj() {
  const elTgl = el("lpj-tenggat");
  const elSem = el("lpj-semester");
  const tanggal = elTgl ? elTgl.value : null;
  const semester = elSem ? elSem.value : "II";
  try {
    await api("/lpj/tenggat", {
      method: "POST",
      body: JSON.stringify({ tahun: S.tahun, semester: semester, tanggal: tanggal || "" }),
    });
    const d = await api("/ringkasan?tahun=" + S.tahun + "&semester=" + encodeURIComponent(semester));
    S.kesiapanLpj = d.kesiapan_lpj || null;
    await gantiView("dashboard");
    toast(tanggal ? "Tenggat LPJ disimpan." : "Tenggat LPJ dihapus.");
  } catch (e) { toast(e.message, true); }
}

async function viewPajak() {
  const data = await api("/bootstrap");
  S.pajak = data.pajak || [];
  S.ringkasan = data.ringkasan || S.ringkasan;
  const r = S.ringkasan;
  const baris = (S.pajak || []).map((x) => `<tr>
    <td><b>${esc(x.jenis)}</b></td>
    <td>${esc(x.sifat)}</td>
    <td class="n">${rp(x.dipungut)}</td>
    <td class="n">${rp(x.dipotong)}</td>
    <td class="n">${rp(x.disetor)}</td>
    <td class="n"><b class="${x.terutang > 0 ? "merah" : ""}">${rp(x.terutang)}</b></td>
    <td>${(x.sspd || []).map(s => `<span class="lencana biru">${esc(s)}</span>`).join(", ") || "-"}</td>
    <td class="c">
      ${x.terutang > 0 ? `<button class="tbl putih kecil" onclick="setorPajak('${esc(x.jenis)}', ${x.terutang})">+ Setor</button>` : '<span class="teks-sukses">Lunas</span>'}
    </td>
  </tr>`).join("");

  const tarifPajak = data.tarif_pajak || {};
  const barisTarif = Object.entries(tarifPajak).map(([jenis, persen]) => `
    <tr>
      <td><b>${esc(jenis)}</b></td>
      <td class="n">
        <input type="number" step="0.1" min="0" max="100" id="tarif-${CSS.escape(jenis)}" value="${persen}" style="width:90px; text-align:right; padding:4px 6px"> %
      </td>
      <td class="c">
        <button class="tbl putih kecil" onclick="simpanTarifPajak('${esc(jenis)}')">Simpan</button>
      </td>
    </tr>
  `).join("");

  el("isi").innerHTML = `
    <div class="kumpulan-kartu">
      <div class="kartu-kecil">
        <div class="judul">PPN Dipungut</div>
        <div class="nilai">${rp(r.pajak_dipungut)}</div>
        <div class="ket">ditambahkan ke belanja</div>
      </div>
      <div class="kartu-kecil">
        <div class="judul">PPh Dipotong</div>
        <div class="nilai">${rp(r.pajak_dipotong)}</div>
        <div class="ket">dari pembayaran rekanan</div>
      </div>
      <div class="kartu-kecil">
        <div class="judul">Pajak Disetor</div>
        <div class="nilai">${rp(r.pajak_disetor)}</div>
        <div class="ket">ke kas negara</div>
      </div>
      <div class="kartu-kecil ${r.pajak_terutang > 0 ? "peringatan-kartu" : ""}">
        <div class="judul">Pajak Terutang</div>
        <div class="nilai">${rp(r.pajak_terutang)}</div>
        <div class="ket">${r.pajak_terutang > 0 ? "belum disetor" : "semua lunas"}</div>
      </div>
    </div>

    <div class="grid k21 k21-berjarak">
      <div class="kartu">
        <div class="kepala">
          <h2>Rekapitulasi Kewajiban Pajak</h2>
          <div class="kanan">
            <button class="tbl kecil" onclick="formTransaksi()">+ Catat Transaksi / Setor Pajak</button>
          </div>
        </div>
        <div class="badan tanpa">
          <div class="tabel-bungkus">
            <table class="tabel">
              <thead><tr><th>Jenis Pajak</th><th>Sifat</th><th class="n">Dipungut</th>
                <th class="n">Dipotong</th><th class="n">Disetor</th><th class="n">Terutang</th>
                <th>No. SSPD / NTPN</th><th class="c">Aksi</th></tr></thead>
              <tbody>${baris || `<tr><td colspan="8" class="kosong">Belum ada kewajiban pajak.</td></tr>`}</tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="kartu">
        <div class="kepala">
          <h2>Pengaturan Tarif Pajak</h2>
          <div class="ket">Persentase PPh</div>
        </div>
        <div class="badan tanpa">
          <div class="tabel-bungkus">
            <table class="tabel compact">
              <thead><tr><th>Jenis</th><th class="n" style="width:110px">Tarif</th><th class="c" style="width:80px"></th></tr></thead>
              <tbody>${barisTarif || `<tr><td colspan="3" class="kosong">Belum ada tarif pajak.</td></tr>`}</tbody>
            </table>
          </div>
        </div>
      </div>
    </div>`;
}

async function simpanTarifPajak(jenis) {
  const elInput = document.getElementById("tarif-" + jenis);
  if (!elInput) return;
  const tarif = parseFloat(elInput.value);
  if (isNaN(tarif) || tarif < 0) {
    toast("Tarif pajak tidak sah", true);
    return;
  }
  try {
    await api("/tarif-pajak", {
      method: "POST",
      body: JSON.stringify({ jenis, tarif })
    });
    toast("Tarif " + jenis + " disimpan: " + tarif + "%");
    await viewPajak();
  } catch (e) { toast(e.message, true); }
}

function setorPajak(jenis, jumlah) {
  formTransaksi();
  setTimeout(() => {
    gantiJenisTransaksi("pajak");
    if (el("t-jenis-setor")) el("t-jenis-setor").value = jenis;
    if (el("t-nilai")) el("t-nilai").value = jumlah;
    if (el("t-uraian-setor")) el("t-uraian-setor").value = `Setor ${jenis} masa pajak`;
    perbaruiRingkasan();
  }, 100);
}



/* ------------------------------------------------------ form transaksi --- */
function opsiRekening(terpilih, tahap, sumber) {
  const peta = {};
  S.rekening.filter((r) => r.jenis === "rekening").forEach((r) => {
    (peta[r.kategori] ||= []).push(r);
  });
  let html = `<option value="">— pilih rekening —</option>`;
  Object.keys(peta).sort().forEach((k) => {
    html += `<optgroup label="${k} — ${esc(S.kategori[k] || "")}">`;
    peta[k].forEach((r) => {
      let ekor = "";
      if (tahap) {
        const pagu = nilaiPagu(r.kode, tahap, sumber);
        ekor = pagu > 0 ? ` · pagu ${num(pagu)}` : " · tanpa pagu";
      }
      html += `<option value="${esc(r.kode)}" ${r.kode === terpilih ? "selected" : ""}>${esc(r.kode)} · ${esc(r.nama)}${ekor}</option>`;
    });
    html += `</optgroup>`;
  });
  return html;
}

function perbaruiOpsiRekening() {
  const sel = el("t-kode");
  if (!sel) return;
  const terpilih = sel.value;
  sel.innerHTML = opsiRekening(terpilih, el("t-tahap").value, el("t-sumber").value);
  sel.value = terpilih;
}

const TARIF_HONOR = {
  pph21: { persen: 5, nama: "PPh 21" },
  pph23: { persen: 2, nama: "PPh 23" },
  pph4: { persen: 10, nama: "PPh 4(2)" },
  ppn: { persen: 11, nama: "PPN" },
};

/* ------------------------------------------------------ form transaksi --- */
const JENIS_TRX = {
  terima: { label: "Terima Dana", ikon: ikon("terima"), ket: "Dana masuk dari pemerintah" },
  belanja: { label: "Belanja", ikon: ikon("belanja"), ket: "Pembelian barang atau jasa" },
  mutasi: { label: "Mutasi Kas/Bank", ikon: ikon("mutasi"), ket: "Pindah dana kas ↔ bank" },
  pajak: { label: "Setor Pajak", ikon: ikon("pajak"), ket: "Setor pajak ke kas negara" },
};

let formJenis = "belanja";
let formEditId = null;
let formTab = "faktur";

function jenisTransaksiDari(t) {
  if ((t.dari || "") === "Pemerintah") return "terima";
  if ((t.ke || "") === "Belanja") return "belanja";
  if ((t.ke || "") === "Pajak") return "pajak";
  return "mutasi";
}

function keDariJenis(jenis) {
  if (jenis === "belanja") return "Belanja";
  if (jenis === "pajak") return "Pajak";
  if (jenis === "terima") {
    const bayar = document.querySelector('input[name="t-bayar"]:checked')?.value;
    return bayar === "Kas" ? "Kas" : "Bank";
  }
  return el("t-ke-mutasi")?.value || "Bank";
}

function cariRekanan(nama) {
  const n = String(nama || "").trim().toLowerCase();
  if (!n) return null;
  return (S.rekanan || []).find((r) => String(r.nama || "").trim().toLowerCase() === n) || null;
}

async function formTransaksi(id) {
  if (!S.rekening) S.rekening = await api("/rekening");
  if (!S.rekanan) S.rekanan = await api("/rekanan");
  let t = {
    tanggal: new Date().toISOString().slice(0, 10), dari: "Kas", ke: "Belanja",
    nilai: 0, ppn: 0, potongan: 0, arah_pajak: "", jenis_pajak: "",
    tahap_id: S.tahap[0]?.id || "", sumber_id: S.sumber[0]?.id || "",
    kuitansi: 1, faktur: 0, honor: 0, foto: 0,
    faktur_item: [], honor_penerima: [], surat_tugas_penerima: [], rekanan_id: null,
  };
  if (id) t = await api("/transaksi/" + id);
  const baru = !id;
  formEditId = id || null;
  formJenis = jenisTransaksiDari(t);
  formTab = "faktur";

  // Muat lampiran untuk transaksi yang diedit
  if (id) {
    try { await renderLampiran(id); } catch (e) { toast(e.message, true); }
  } else {
    renderLampiran(null);
  }

  const bayarAwal = formJenis === "terima"
    ? (t.ke === "Kas" ? "Kas" : "Bank")
    : (t.dari === "Bank" ? "Bank" : "Kas");
  const mutasiDari = t.dari === "Bank" ? "Bank" : "Kas";
  const mutasiKe = t.ke === "Kas" ? "Kas" : "Bank";
  const daftarPph = ["PPh 21", "PPh 23", "PPh 4(2)", "PPN"];
  // Tahun dipilih bukan tahun berjalan: transaksi baru dimulai dari Januari
  // tahun itu; bila tahunnya sama dengan tahun berjalan, tanggal dipakai hari ini.
  const tahunTrx = Number(S.tahun) || new Date().getFullYear();
  if (tahunTrx > new Date().getFullYear() && String(t.tanggal || "").slice(0, 4) !== String(tahunTrx)) {
    t.tanggal = `${tahunTrx}-01-01`;
  }
  // Surat tugas dianggap perlu bila checkbox SPJ dicentang atau data lama sudah ada.
  const stPerlu = Boolean(t.surat_tugas) || Boolean(t.no_surat_tugas);

  const isi = `
    <div class="form-layout">
      <div class="form-utama">
        <div class="pilih-jenis" id="t-jenis-trx">
          ${Object.entries(JENIS_TRX).map(([k, v]) => `
            <button type="button" data-jenis="${k}" class="${formJenis === k ? "aktif" : ""}"
              onclick="gantiJenisTransaksi('${k}')">
              <span class="ikon">${v.ikon}</span>
              <b>${v.label}</b>
              <small>${v.ket}</small>
            </button>`).join("")}
        </div>

        <div class="judul-bagian" style="margin-top:0">Informasi Transaksi</div>
        <div class="form-grid">
          <label class="lapangan"><span>Tanggal <i class="wajib">*</i></span>
            <input type="date" id="t-tanggal" value="${esc(t.tanggal)}"></label>
          <label class="lapangan"><span id="t-no-label">Nomor Bukti</span>
            <div class="dua"><input type="text" id="t-no" value="${esc(t.no_bukti || "")}" placeholder="otomatis">
            <button type="button" id="t-no-refresh" class="tbl putih kecil" style="flex:0 0 auto" onclick="nomorOtomatis()">${ikon("segarkan")}</button></div>
            <div class="bantu" id="t-no-bantu">Otomatis: BPU / BBU / BKM.</div></label>

          <label class="lapangan penuh"><span>Uraian <i class="wajib">*</i></span>
            <input type="text" id="t-uraian" value="${esc(t.uraian || "")}"
              placeholder="mis. Belanja ATK untuk kegiatan belajar"></label>
          <label class="lapangan penuh" data-jenis="belanja"><span>Rincian (opsional)</span>
            <input type="text" id="t-rincian" value="${esc(t.rincian || "")}"
              placeholder="mis. 5 rim kertas, 2 kotak spidol"></label>
        </div>

        <div class="judul-bagian" data-jenis="terima belanja">Anggaran</div>
        <div class="form-grid" data-jenis="terima belanja">
          <label class="lapangan"><span>Tahap</span>
            <select id="t-tahap">
              <option value="">—</option>
              ${S.tahap.map((x) => `<option value="${x.id}" ${t.tahap_id == x.id ? "selected" : ""}>${esc(x.nama)}</option>`).join("")}
            </select></label>
          <label class="lapangan"><span>Sumber Dana</span>
            <select id="t-sumber">
              ${S.sumber.map((x) => `<option value="${x.id}" ${t.sumber_id == x.id ? "selected" : ""}>${esc(x.nama)}</option>`).join("")}
            </select></label>

          <label class="lapangan penuh" data-jenis="belanja" id="baris-rekening">
            <span>Kode Rekening <i class="wajib">*</i></span>
            <select id="t-kode">${opsiRekening(t.kode, t.tahap_id, t.sumber_id)}</select>
            <div class="bantu" id="t-pagu-ket">Pagu dan sisa tampil setelah rekening dipilih.</div></label>
        </div>

        <div class="judul-bagian" data-jenis="belanja">Penerima &amp; Dokumen Pendukung</div>
        <div class="form-grid" data-jenis="belanja">
          <label class="lapangan penuh"><span>Penerima (opsional)</span>
            <input type="text" id="t-penerima" value="${esc(t.penerima || "")}"
              placeholder="Nama penerima barang/jasa"></label>

          <div id="panel-st" class="lapangan penuh ${stPerlu ? "" : "sembunyi"}">
            <span class="label-lapangan">Dokumen Surat Tugas</span>
            <div class="form-grid">
              <label class="lapangan"><span>No. Surat Tugas</span>
                <input type="text" id="t-no-st" value="${esc(t.no_surat_tugas || "")}" placeholder="Otomatis" readonly></label>
              <label class="lapangan"><span>Tanggal Surat Tugas</span>
                <input type="date" id="t-tgl-st" value="${t.tgl_surat_tugas || ""}" onchange="updateST()"></label>
            </div>
            <div style="margin-top:12px">
              <span class="label-lapangan">Daftar Penerima Surat Tugas</span>
              <table class="tabel compact" id="tabel-st">
                <thead><tr><th>Nama</th><th>NIP</th><th>Jabatan</th><th style="width:40px"></th></tr></thead>
                <tbody></tbody>
              </table>
              <button type="button" class="tbl putih kecil" style="margin-top:8px" onclick="tambahST()">+ Baris Penerima</button>
            </div>
            <div class="form-grid" style="margin-top:12px">
              <label class="lapangan penuh"><span>Keperluan</span>
                <input type="text" id="t-st-keperluan" value="${esc(t.st_keperluan || "")}" placeholder="Contoh: Mengikuti Bimtek"></label>
              <label class="lapangan"><span>Tanggal Kegiatan</span>
                <input type="text" id="t-st-hari" value="${esc(t.st_hari || "")}" placeholder="Contoh: 01 Jan 2026 atau 01 - 03 Jan 2026"></label>
              <label class="lapangan"><span>Tempat</span>
                <input type="text" id="t-st-tempat" value="${esc(t.st_tempat || "")}" placeholder="Contoh: Hotel ABC"></label>
            </div>
          </div>

          <div id="panel-sk" class="lapangan penuh ${t.sk ? "" : "sembunyi"}">
            <span class="label-lapangan">Data SK Panitia</span>
            <div class="form-grid">
              <label class="lapangan"><span>Nomor SK</span><input type="text" id="sk-nomor" value="${esc(t.sk_panitia?.[0]?.nomor || "")}"></label>
              <label class="lapangan"><span>Tanggal SK</span><input type="date" id="sk-tanggal" value="${t.sk_panitia?.[0]?.tanggal || ""}"></label>
              <label class="lapangan penuh"><span>Tentang</span><input type="text" id="sk-tentang" value="${esc(t.sk_panitia?.[0]?.tentang || "")}" placeholder="Misal: Panitia Pelaksanaan Ujian..."></label>
            </div>
            <div class="label-lapangan" style="margin-top:10px">Susunan Panitia</div>
            <table class="tabel compact" id="tabel-sk">
              <thead><tr><th>Nama</th><th>Jabatan dalam Panitia</th><th>Seksi/Ket</th><th style="width:40px"></th></tr></thead>
              <tbody></tbody>
            </table>
            <button type="button" class="tbl putih kecil" style="margin-top:8px" onclick="tambahSK()">+ Baris Panitia</button>
          </div>
        </div>

        <div class="judul-bagian">Nilai &amp; Pembayaran</div>
        <div class="form-grid">
          <label class="lapangan"><span id="t-nilai-label">Nilai / DPP <i class="wajib">*</i></span>
            <input type="number" id="t-nilai" min="0" step="1" value="${Number(t.nilai) || ""}">
            <div class="bantu" id="t-nilai-ket"></div></label>

          <div class="lapangan" data-jenis="terima belanja pajak">
            <span class="label-lapangan" id="t-bayar-label">Cara bayar</span>
            <div class="pil-grup" style="width:100%">
              <label class="pilihan-bayar"><input type="radio" name="t-bayar" value="Kas"
                ${bayarAwal === "Kas" ? "checked" : ""}> Tunai (Kas)</label>
              <label class="pilihan-bayar"><input type="radio" name="t-bayar" value="Bank"
                ${bayarAwal === "Bank" ? "checked" : ""}> Transfer (Bank)</label>
            </div>
            <div class="bantu" id="t-bayar-ket"></div>
          </div>

          <label class="lapangan" data-jenis="mutasi"><span>Dari</span>
            <select id="t-dari-mutasi">
              ${["Kas", "Bank"].map((x) => `<option ${mutasiDari === x ? "selected" : ""}>${x}</option>`).join("")}
            </select></label>
          <label class="lapangan" data-jenis="mutasi"><span>Ke</span>
            <select id="t-ke-mutasi">
              ${["Bank", "Kas"].map((x) => `<option ${mutasiKe === x ? "selected" : ""}>${x}</option>`).join("")}
            </select></label>

          <div class="penuh kotak-pajak" data-jenis="belanja" id="kotak-pajak">
            <div class="judul-pajak">
              Pajak
              <span class="info-kecil">PPN ditambahkan ke harga; PPh dipotong dari pembayaran.</span>
            </div>
            <div class="form-grid">
              <label class="lapangan"><span>PPN (11%)</span>
                <input type="number" id="t-ppn" min="0" step="1" value="${Number(t.ppn) || ""}"></label>
              <label class="lapangan"><span>PPh (dipotong)</span>
                <input type="number" id="t-potongan" min="0" step="1" value="${Number(t.potongan) || ""}"></label>
              <label class="lapangan"><span>Jenis PPh</span>
                <input type="text" id="t-jenis" list="daftar-pph"
                  value="${esc(t.jenis_pajak || "")}" placeholder="PPh 21 / PPh 23 / PPh 4(2)">
                <datalist id="daftar-pph">
                  ${daftarPph.map((x) => `<option>${x}</option>`).join("")}
                </datalist></label>
              <label class="lapangan"><span>Catatan pajak</span>
                <input type="text" id="t-catatan-pajak" placeholder="mis. dipungut sesuai PMK"></label>
            </div>
            <div id="t-saran-pajak"></div>
          </div>

          <label class="lapangan" data-jenis="pajak"><span>Jenis Pajak <i class="wajib">*</i></span>
            <input type="text" id="t-jenis-setor" list="daftar-pph"
              value="${esc(t.jenis_pajak || "")}" placeholder="PPh 21 / PPN"></label>
          <label class="lapangan" data-jenis="pajak"><span>No. SSPD / NTPN <i class="wajib">*</i></span>
            <input type="text" id="t-sspd-setor" value="${esc(t.no_sspd || "")}"
              placeholder="Nomor bukti setor"></label>
          <label class="lapangan" data-jenis="pajak"><span>Masa Pajak</span>
            <input type="month" id="t-masa" value="${esc((t.tanggal || "").slice(0, 7))}"></label>
          <label class="lapangan" data-jenis="pajak"><span>Uraian setor</span>
            <input type="text" id="t-uraian-setor" placeholder="mis. Setor PPh 21 masa November"></label>
        </div>

        <div class="judul-bagian">Catatan</div>
        <div class="form-grid">
          <label class="lapangan penuh"><span>Catatan</span>
            <input type="text" id="t-catatan" value="${esc(t.catatan || "")}"></label>
        </div>
        <div class="tab-form" id="tab-form-transaksi" style="margin-top:18px">
          <button type="button" class="aktif" data-tab="faktur" data-jenis="belanja"
            onclick="gantiTabTransaksi('faktur')">Rincian Faktur</button>
          <button type="button" data-tab="honor" data-jenis="belanja"
            onclick="gantiTabTransaksi('honor')">Daftar Penerima</button>
          <button type="button" data-tab="lampiran"
            onclick="gantiTabTransaksi('lampiran')">Lampiran Bukti</button>
          <button type="button" data-tab="validasi"
            onclick="gantiTabTransaksi('validasi')">Pemeriksaan</button>
        </div>

        <div data-panel="faktur" id="kotak-faktur">
          <div class="judul-bagian" style="display:flex;align-items:center;gap:10px;margin-top:0">
            Rincian Faktur / Nota
            <button type="button" class="tbl putih kecil" style="margin-left:auto"
              onclick="tambahItemFaktur()">+ Baris</button>
          </div>
          <div class="form-grid" style="margin-bottom:12px">
            <div class="lapangan">
              <span class="label-lapangan">Rekanan / Toko (opsional)</span>
              <div class="dua">
                <input type="text" id="t-rekanan" list="daftar-rekanan"
                  value="${esc(t.penyedia || "")}" placeholder="Ketik nama toko, lalu pilih…" autocomplete="off">
                <button type="button" class="tbl putih kecil" style="flex:0 0 auto"
                  onclick="toggleRekananBaru()">+ Baru</button>
              </div>
              <input type="hidden" id="t-rekanan-id" value="${t.rekanan_id || ""}">
              <datalist id="daftar-rekanan">
                ${(S.rekanan || []).map((r) => `<option value="${esc(r.nama)}">${esc(r.nama)} · ${esc(r.nama_jenis || r.jenis)}${r.pkp ? " · PKP" : ""}</option>`).join("")}
              </datalist>
              <div class="bantu" id="t-rekanan-info"></div>
            </div>
            <label class="lapangan"><span>No. Faktur / Nota</span>
              <input type="text" id="t-no-faktur" value="${esc(t.no_faktur || "")}">
              <div class="bantu">Nomor faktur/nota dari rekanan atau penyedia.</div></label>

            <div id="panel-rekanan-baru" class="panel-baru sembunyi penuh">
              <div class="judul-bagian" style="margin-top:0">Tambah rekanan baru</div>
              <div class="form-grid">
                <label class="lapangan"><span>Nama <i class="wajib">*</i></span>
                  <input type="text" id="r-nama" placeholder="Nama toko / penyedia"></label>
                <label class="lapangan"><span>Jenis</span>
                  <select id="r-jenis">
                    <option value="toko">Toko / Barang</option>
                    <option value="jasa">Jasa</option>
                    <option value="orang">Orang</option>
                  </select></label>
                <label class="lapangan penuh"><span>Alamat</span>
                  <input type="text" id="r-alamat" placeholder="Alamat lengkap"></label>
                <label class="lapangan"><span>Telepon</span>
                  <input type="text" id="r-telepon"></label>
                <label class="lapangan"><span>NPWP</span>
                  <input type="text" id="r-npwp"></label>
                <label class="cek-baris penuh"><input type="checkbox" id="r-pkp">
                  Rekanan PKP (memungut PPN)</label>
              </div>
              <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:10px">
                <button type="button" class="tbl putih kecil" onclick="toggleRekananBaru(false)">Batal</button>
                <button type="button" class="tbl kecil" onclick="simpanRekananBaru()">Simpan Rekanan</button>
              </div>
            </div>
          </div>
          <div class="tabel-bungkus area-tabel">
            <table class="tabel compact" id="tabel-faktur">
              <thead><tr><th style="text-align:center; vertical-align:middle;">Nama Barang</th><th style="width:70px; text-align:center; vertical-align:middle;">Qty</th>
                <th style="width:80px; text-align:center; vertical-align:middle;">Satuan</th><th style="width:110px; text-align:center; vertical-align:middle;">Harga</th>
                <th style="width:110px; text-align:center; vertical-align:middle;">Jumlah</th>
                <th style="width:100px; text-align:right; vertical-align:middle;">Aset</th><th style="width:40px; text-align:center; vertical-align:middle;"></th></tr></thead>
              <tbody></tbody>
              <tfoot><tr><td colspan="4" class="n">Total</td>
                <td class="n" id="total-faktur">0</td><td></td><td></td></tr></tfoot>
            </table>
          </div>
        </div>

        <div data-panel="honor" id="kotak-honor" style="display:none">
          <div class="judul-bagian" style="display:flex;align-items:center;gap:12px;margin-top:0;flex-wrap:wrap">
            DAFTAR PENERIMA
            <label style="display:flex;align-items:center;gap:6px;margin-left:auto;white-space:nowrap;font-weight:600;font-size:11.5px;letter-spacing:normal;text-transform:none;color:#40514a">
              Potongan pajak
              <select id="t-honor-pajak" style="padding:6px 8px;font-size:12px">
                <option value="">Tanpa potongan</option>
                <option value="pph21">PPh 21 — 5%</option>
                <option value="pph23">PPh 23 — 2%</option>
                <option value="pph4">PPh 4(2) — 10%</option>
                <option value="ppn">PPN — 11%</option>
                <option value="manual">Manual</option>
              </select>
            </label>
            <button type="button" class="tbl putih kecil"
              onclick="tambahHonor()">+ Baris</button>
          </div>
          <div class="tabel-bungkus area-tabel">
            <table class="tabel compact tabel-penerima" id="tabel-honor">
              <thead><tr><th>Nama</th><th>Jabatan</th><th class="n">Vol</th><th>Satuan</th>
                <th class="n">Harga Satuan</th><th class="n">Jumlah</th><th class="n">Potongan</th><th class="n">Jumlah Terima</th><th></th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
        </div>

        <div data-panel="validasi" id="t-validasi" style="display:none;margin-top:14px"></div>

        <div data-panel="lampiran" id="kotak-lampiran" style="display:none">
          <div class="judul-bagian" style="display:flex;align-items:center;gap:10px;margin-top:0">
            Lampiran Bukti (Scan / Foto / PDF maks 10 MB)
            <label class="tbl putih kecil" style="margin-left:auto;cursor:pointer;display:inline-flex;align-items:center;gap:4px">
              + Unggah Berkas
              <input type="file" id="input-lampiran-file" accept="image/png,image/jpeg,application/pdf" style="display:none" onchange="unggahLampiranBaru(this)">
            </label>
          </div>
          <div class="tabel-bungkus area-tabel" style="margin-top:10px">
            <table class="tabel compact" id="tabel-lampiran">
              <thead><tr><th>Nama Berkas</th><th style="width:90px">Jenis</th><th style="width:90px" class="n">Ukuran</th><th style="width:140px" class="c">Aksi</th></tr></thead>
              <tbody><tr><td colspan="4" class="kosong">Belum ada lampiran. Simpan transaksi terlebih dahulu atau unggah berkas.</td></tr></tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="form-samping">
        <div class="ringkasan-form">
          <div class="item"><span id="r-dpp-label">DPP</span><span id="r-dpp">Rp 0</span></div>
          <div class="item" data-jenis="belanja"><span>PPN</span><span id="r-ppn">Rp 0</span></div>
          <div class="item" data-jenis="belanja"><span>PPh</span><span id="r-potong" style="color:var(--merah)">Rp 0</span></div>
          <div class="item utama"><span id="r-keluar-label">Uang keluar</span><span id="r-keluar">Rp 0</span></div>
          <div class="item" data-jenis="belanja"><span>Realisasi belanja</span><span id="r-real">Rp 0</span></div>
          <div class="item" data-jenis="belanja"><span>Faktur</span><span id="r-faktur">Rp 0</span></div>
          <div class="item" data-jenis="belanja"><span>Honor neto</span><span id="r-honor">Rp 0</span></div>
          <div class="pagu-info" id="r-pagu">Pilih rekening, tahap, dan sumber dana.</div>
        </div>
        <div data-jenis="belanja">
          <div class="judul-bagian" style="margin-top:0">Kelengkapan SPJ</div>
          <div style="display:grid;gap:8px;font-size:13px">
            ${[["t-kuitansi", "kuitansi", "Kuitansi"], ["t-faktur-c", "faktur", "Faktur / nota"],
               ["t-st-c", "surat_tugas", "Surat Tugas"], ["t-sk-c", "sk", "SK Panitia"], ["t-honor-c", "honor", "Daftar Penerima"], ["t-foto", "foto", "Foto dokumentasi"]]
              .map(([i, k, l]) => `<label class="cek-baris"><input type="checkbox" id="${i}"
                ${(k === "surat_tugas" ? stPerlu : t[k]) ? "checked" : ""}> ${l}</label>`).join("")}
          </div>
        </div>
      </div>
    </div>`;

  bukaModal(id ? `Ubah Transaksi #${id}` : "Tambah Transaksi", isi, {
    lebar: true, teks: id ? "Simpan Perubahan" : "Simpan Transaksi",
    simpan: async () => {
      const d = ambilFormTransaksi();
      if (!d.uraian.trim()) throw new Error("Uraian wajib diisi.");
      if (!(d.nilai > 0)) throw new Error("Nilai harus lebih besar dari 0.");
      if (d.ke === "Belanja" && !d.kode) throw new Error("Pilih kode rekening untuk belanja.");
      if (d.ke === "Pajak" && !d.jenis_pajak) throw new Error("Pilih jenis pajak yang disetor.");
      if (d.ke === "Pajak" && !d.no_sspd) throw new Error("Nomor SSPD/NTPN wajib diisi.");
      await simpanTransaksi(d, id);
      toast(id ? "Transaksi diperbarui." : "Transaksi disimpan.");
    },
  });

  // isi item faktur & honor
  (t.faktur_item || []).forEach((i) => tambahItemFaktur(i));
  (t.surat_tugas_penerima || []).forEach((s) => tambahST(s));
  (t.sk_panitia?.[0]?.anggota || []).forEach((a) => tambahSK(a));
  (t.honor_penerima || []).forEach((h) => tambahHonor(h));
  if (!t.faktur_item?.length) tambahItemFaktur();
  if (stPerlu && !t.surat_tugas_penerima?.length) {
    if (t.penerima) tambahST({ nama: t.penerima });
    else tambahST();
  }
  if (!t.sk_panitia?.[0]?.anggota?.length && t.sk) tambahSK();
  if (!t.honor_penerima?.length) tambahHonor();

  // pilihan potongan pajak honor: tebak dari jenis pajak yang tersimpan
  const selPajakHonor = el("t-honor-pajak");
  const potAwal = (t.honor_penerima || [])
    .reduce((a, h) => a + Number(h.potongan || 0), 0);
  const jenisAwal = (t.jenis_pajak || "").replace(/[^a-z0-9]/gi, "").toLowerCase();
  if (!potAwal) {
    selPajakHonor.value = "";
  } else {
    const cocok = Object.keys(TARIF_HONOR).find((k) => jenisAwal.includes(k));
    selPajakHonor.value = cocok || "manual";
  }
  if (selPajakHonor.value && selPajakHonor.value !== "manual") hitungHonor();
  selPajakHonor.addEventListener("change", terapkanTarifHonor);

  // event dasar
  ["t-tanggal", "t-no", "t-uraian", "t-rincian", "t-nilai", "t-ppn", "t-potongan",
    "t-jenis", "t-jenis-setor", "t-sspd-setor", "t-masa", "t-uraian-setor",
    "t-no-faktur", "t-penerima", "t-catatan", "t-catatan-pajak"].forEach((i) => {
    const e = el(i);
    if (!e) return;
    e.addEventListener("input", () => {
      if (i === "t-ppn" || i === "t-potongan") {
        e.dataset.manual = "1";
        delete e.dataset.auto;
      }
      if (i === "t-no") e.dataset.manual = "1";
      perbaruiRingkasan();
      jadwalkanValidasi();
      if (i === "t-nilai") perbaruiPeringatanNilai();
    });
    e.addEventListener("change", () => {
      if (i === "t-nilai") perbaruiSaranPajak();
      perbaruiRingkasan();
      jadwalkanValidasi();
      if (i === "t-nilai") perbaruiPeringatanNilai();
    });
  });

  document.querySelectorAll('input[name="t-bayar"]').forEach((r) =>
    r.addEventListener("change", () => { perbaruiFormTransaksi(); jadwalkanValidasi(); }));
  ["t-dari-mutasi", "t-ke-mutasi"].forEach((i) => el(i)?.addEventListener("change", () => {
    if (!el("t-no")?.dataset.manual) nomorOtomatis();
    perbaruiFormTransaksi();
  }));
  ["t-tahap", "t-sumber"].forEach((i) => el(i)?.addEventListener("change", () => {
    perbaruiOpsiRekening();
    perbaruiPagu();
    perbaruiPeringatanNilai();
    perbaruiRingkasan();
    jadwalkanValidasi();
  }));
  el("t-kode")?.addEventListener("change", () => {
    perbaruiPagu();
    perbaruiPeringatanNilai();
    perbaruiRingkasan();
    jadwalkanValidasi();
  });
  el("t-rekanan")?.addEventListener("input", () => {
    perbaruiRekanan();
    jadwalkanValidasi();
  });
  el("t-rekanan")?.addEventListener("change", () => {
    perbaruiRekanan();
    perbaruiSaranPajak();
    jadwalkanValidasi();
  });
  ["t-kuitansi", "t-faktur-c", "t-sk-c", "t-honor-c", "t-foto"].forEach((i) =>
    el(i)?.addEventListener("change", perbaruiRingkasan));
  el("t-st-c")?.addEventListener("change", (e) => {
    toggleST(e.target.checked);
    perbaruiRingkasan();
    jadwalkanValidasi();
  });
  el("t-sk-c")?.addEventListener("change", (e) => toggleSK(e.target.checked));

  if (baru) nomorOtomatis();
  perbaruiRekanan();
  perbaruiFormTransaksi();
  perbaruiSaranPajak();
}

function gantiJenisTransaksi(jenis) {
  if (!JENIS_TRX[jenis]) return;
  formJenis = jenis;
  document.querySelectorAll("#t-jenis-trx button").forEach((b) =>
    b.classList.toggle("aktif", b.dataset.jenis === jenis));
  if (jenis !== "mutasi") {
    const bayar = document.querySelector('input[name="t-bayar"]:checked');
    if (bayar) bayar.checked = true;
  }
  if (!el("t-no")?.dataset.manual) nomorOtomatis();
  perbaruiFormTransaksi();
  perbaruiSaranPajak();
  jadwalkanValidasi();
}

function perbaruiFormTransaksi() {
  document.querySelectorAll("[data-jenis]").forEach((e) => {
    // Kartu pemilih jenis transaksi selalu tampil; jangan ikut disembunyikan.
    if (e.closest("#t-jenis-trx")) return;
    const daftar = String(e.dataset.jenis || "").split(/\s+/);
    e.style.display = daftar.includes(formJenis) ? "" : "none";
  });
  if (formJenis !== "belanja" && ["faktur", "honor"].includes(formTab)) formTab = "validasi";
  gantiTabTransaksi(formTab);
  const labelNilai = el("t-nilai-label");
  if (labelNilai) {
    labelNilai.innerHTML = formJenis === "belanja"
      ? 'Nilai / DPP <i class="wajib">*</i>'
      : 'Jumlah uang <i class="wajib">*</i>';
  }
  const pajak = formJenis === "pajak";
  const labelNo = el("t-no-label");
  if (labelNo) labelNo.textContent = pajak ? "Nomor Bukti (opsional)" : "Nomor Bukti";
  const bantuNo = el("t-no-bantu");
  if (bantuNo) {
    bantuNo.textContent = pajak
      ? "Opsional — transaksi pajak umumnya tanpa nomor bukti."
      : "Otomatis: BPU / BBU / BKM.";
  }
  if (el("t-no")) el("t-no").placeholder = pajak ? "opsional" : "otomatis";
  if (el("t-no-refresh")) el("t-no-refresh").style.display = pajak ? "none" : "";
  const labelBayar = el("t-bayar-label");
  if (labelBayar) {
    labelBayar.textContent = formJenis === "terima" ? "Masuk ke"
      : formJenis === "pajak" ? "Dibayar dari" : "Cara bayar";
  }
  const ketBayar = el("t-bayar-ket");
  if (ketBayar) {
    ketBayar.textContent = formJenis === "terima"
      ? "Pilih rekening yang menerima dana."
      : formJenis === "belanja"
        ? "Tunai mengurangi kas; transfer mengurangi saldo bank."
        : formJenis === "pajak" ? "Sumber dana yang dipakai untuk menyetor." : "";
  }
  perbaruiRingkasan();
  perbaruiPagu();
  jadwalkanValidasi();
}

function perbaruiRingkasan() {
  const nilai = Number(el("t-nilai")?.value) || 0;
  const ppn = formJenis === "belanja" ? (Number(el("t-ppn")?.value) || 0) : 0;
  const pot = formJenis === "belanja" ? (Number(el("t-potongan")?.value) || 0) : 0;
  const total = nilai + ppn;
  const keluar = formJenis === "belanja" ? Math.max(0, total - pot) : nilai;
  const real = formJenis === "belanja" ? total : 0;
  const set = (id, val) => { if (el(id)) el(id).textContent = rp(val); };
  set("r-dpp", nilai);
  set("r-ppn", ppn);
  set("r-potong", pot);
  set("r-keluar", keluar);
  set("r-real", real);
  if (el("r-dpp-label")) {
    el("r-dpp-label").textContent = formJenis === "belanja" ? "DPP (sebelum PPN)" : "Jumlah";
  }
  if (el("r-keluar-label")) {
    el("r-keluar-label").textContent = {
      terima: "Dana masuk", belanja: "Uang keluar", mutasi: "Dipindahkan", pajak: "Disetor",
    }[formJenis] || "Jumlah";
  }
  const ket = el("t-nilai-ket");
  if (ket) {
    ket.textContent = formJenis === "belanja"
      ? `DPP ${rp(nilai)}${ppn ? ` + PPN ${rp(ppn)}` : ""}${pot ? ` − PPh ${rp(pot)}` : ""} = dibayar ${rp(keluar)}.`
      : "";
  }
  let faktur = 0;
  document.querySelectorAll("#tabel-faktur tbody tr").forEach((tr) => {
    faktur += (Number(tr.querySelector(".fi-qty").value) || 0) *
      (Number(tr.querySelector(".fi-harga").value) || 0);
  });
  let honor = 0;
  document.querySelectorAll("#tabel-honor tbody tr").forEach((tr) => {
    const volEl = tr.querySelector(".hp-volume");
    const hsEl = tr.querySelector(".hp-harga-satuan");
    const jumEl = tr.querySelector(".hp-jumlah");
    let bruto;
    if (hsEl) {
      bruto = Math.round((Number(volEl?.value) || 0) * (Number(hsEl.value) || 0));
    } else if (jumEl?.dataset.bruto != null) {
      bruto = Number(jumEl.dataset.bruto) || 0;
    } else {
      bruto = Number(tr.querySelector(".hp-bruto")?.value) || 0;
    }
    honor += bruto - (Number(tr.querySelector(".hp-potongan")?.value) || 0);
  });
  set("r-faktur", faktur);
  set("r-honor", honor);
}

function perbaruiRekanan() {
  const inp = el("t-rekanan");
  if (!inp) return;
  const r = cariRekanan(inp.value);
  if (el("t-rekanan-id")) el("t-rekanan-id").value = r ? r.id : "";
  const info = el("t-rekanan-info");
  if (!info) return;
  if (r) {
    const bagian = [
      r.nama_jenis || r.jenis,
      r.alamat,
      r.telepon ? `Tel. ${r.telepon}` : "",
      r.npwp ? `NPWP ${r.npwp}` : "",
      r.pkp ? "PKP" : "Non-PKP",
    ].filter(Boolean);
    info.innerHTML = `<span class="${r.pkp ? "teks-pkp" : ""}">${esc(bagian.join(" · "))}</span>`;
  } else {
    info.textContent = inp.value.trim()
      ? "Nama akan disimpan sebagai penyedia. Klik “+ Baru” untuk melengkapi alamat dan telepon."
      : "Opsional: ketik nama toko, atau klik “+ Baru” untuk mendaftarkannya.";
  }
}

function toggleRekananBaru(tampil) {
  const panel = el("panel-rekanan-baru");
  if (!panel) return;
  const buka = tampil === undefined ? panel.classList.contains("sembunyi") : Boolean(tampil);
  panel.classList.toggle("sembunyi", !buka);
  if (buka) {
    if (el("r-nama")) el("r-nama").value = el("t-rekanan")?.value.trim() || "";
    el("r-nama")?.focus();
  }
}

async function simpanRekananBaru() {
  const d = {
    nama: el("r-nama")?.value.trim() || "",
    jenis: el("r-jenis")?.value || "toko",
    alamat: el("r-alamat")?.value.trim() || "",
    telepon: el("r-telepon")?.value.trim() || "",
    npwp: el("r-npwp")?.value.trim() || "",
    pkp: el("r-pkp")?.checked ? 1 : 0,
  };
  if (!d.nama) { toast("Nama rekanan wajib diisi.", true); return; }
  try {
    const hasil = await api("/rekanan", { method: "POST", body: JSON.stringify(d) });
    const r = hasil.rekanan;
    if (!S.rekanan) S.rekanan = [];
    if (!S.rekanan.some((x) => x.id === r.id)) S.rekanan.push(r);
    if (el("t-rekanan")) el("t-rekanan").value = r.nama;
    if (el("t-rekanan-id")) el("t-rekanan-id").value = r.id;
    toggleRekananBaru(false);
    perbaruiRekanan();
    perbaruiSaranPajak();
    jadwalkanValidasi();
    toast(`Rekanan “${r.nama}” ditambahkan.`);
  } catch (e) {
    toast(e.message, true);
  }
}

function perbaruiSaranPajak() {
  if (formJenis !== "belanja") return;
  const nilai = Number(el("t-nilai")?.value) || 0;
  const ppnEl = el("t-ppn");
  const potEl = el("t-potongan");
  const box = el("t-saran-pajak");
  if (!ppnEl || !potEl || !box) return;
  const r = cariRekanan(el("t-rekanan")?.value);

  // isi otomatis hanya bila kolom masih kosong dan belum disentuh pengguna
  if (r && r.pkp && nilai > 0 && !ppnEl.value && !ppnEl.dataset.manual) {
    ppnEl.value = Math.round(nilai * 0.11);
    ppnEl.dataset.auto = "1";
  }
  if (r && r.jenis === "toko" && nilai > 2000000 && !potEl.value && !potEl.dataset.manual) {
    potEl.dataset.auto = "1";
  }
  if (nilai <= 2000000 && potEl.dataset.auto === "1") {
    potEl.value = "";
    delete potEl.dataset.auto;
    const jEl = el("t-jenis");
    if (jEl && jEl.dataset.auto === "1") {
      jEl.value = "";
      delete jEl.dataset.auto;
    }
  }
  if (r && !r.pkp && ppnEl.dataset.auto === "1") {
    ppnEl.value = "";
    delete ppnEl.dataset.auto;
  }

  const ppn = Number(ppnEl.value) || 0;
  const pot = Number(potEl.value) || 0;
  const saran = [];
  if (r && r.pkp && !ppn) {
    saran.push(`Rekanan PKP: PPN 11% = ${rp(Math.round(nilai * 0.11))} belum diisi.`);
  }
  if (!r) {
    saran.push("Pilih rekanan agar status PKP dan saran pajak dapat diperiksa.");
  }
  if (ppn && r && !r.pkp) {
    saran.push("PPN diisi, tetapi rekanan belum ditandai PKP. Periksa faktur pajaknya.");
  }
  const tombol = `
    <div class="aksi-pajak">
      <button type="button" class="tbl putih kecil" onclick="terapkanPajak('ppn')">Hitung PPN 11%</button>
      <button type="button" class="tbl putih kecil" onclick="terapkanPajak('pph21')">Hitung PPh 21 5%</button>
      <button type="button" class="tautan" onclick="kosongkanPajak()">Kosongkan</button>
    </div>`;
  box.innerHTML = saran.length
    ? saran.map((s) => `<div class="peringatan warning">⚠ ${esc(s)}</div>`).join("") + tombol
    : `<div class="peringatan info">✓ Pajak terisi. PPN ${rp(ppn)} ditambahkan; PPh ${rp(pot)} dipotong.</div>` + tombol;
  perbaruiRingkasan();
}

function terapkanPajak(jenis) {
  const nilai = Number(el("t-nilai")?.value) || 0;
  if (jenis === "ppn") {
    if (el("t-ppn")) {
      el("t-ppn").value = Math.round(nilai * 0.11);
      el("t-ppn").dataset.manual = "1";
      delete el("t-ppn").dataset.auto;
    }
  } else if (jenis === "pph21") {
    if (el("t-potongan")) {
      el("t-potongan").value = Math.round(nilai * 0.05);
      el("t-potongan").dataset.manual = "1";
      delete el("t-potongan").dataset.auto;
    }
    if (el("t-jenis") && !el("t-jenis").value.trim()) el("t-jenis").value = "PPh 21";
  }
  perbaruiSaranPajak();
  jadwalkanValidasi();
}

function kosongkanPajak() {
  ["t-ppn", "t-potongan"].forEach((i) => {
    const e = el(i);
    if (e) {
      e.value = "";
      e.dataset.manual = "1";
      delete e.dataset.auto;
    }
  });
  perbaruiSaranPajak();
  jadwalkanValidasi();
}

function gantiTabTransaksi(nama) {
  formTab = nama;
  document.querySelectorAll(".tab-form button").forEach(b => b.classList.toggle("aktif", b.dataset.tab === nama));
  document.querySelectorAll("[data-panel]").forEach((p) => {
    const tampil = p.dataset.panel === nama
      && (formJenis === "belanja" || p.dataset.panel === "validasi" || p.dataset.panel === "lampiran");
    p.style.display = tampil ? "" : "none";
  });
}

function keRomawi(n) {
  const r = ["","I","II","III","IV","V","VI","VII","VIII","IX","X","XI","XII"];
  return r[n] || "";
}

function toggleST(checked) {
  const panel = el("panel-st");
  if (!panel) return;
  if (checked) {
    panel.classList.remove("sembunyi");
    const tgl = el("t-tgl-st");
    if (tgl && !tgl.value) tgl.value = el("t-tanggal")?.value || new Date().toISOString().slice(0,10);
    updateST();
    if (!el("tabel-st")?.querySelector("tbody tr")) tambahST();
  } else {
    panel.classList.add("sembunyi");
  }
}

function toggleSK(checked) {
  const panel = el("panel-sk");
  if (checked) {
    panel.classList.remove("sembunyi");
    if (!el("tabel-sk").querySelector("tbody tr")) tambahSK();
  } else {
    panel.classList.add("sembunyi");
  }
}

function tambahSK(x = {}) {
  const tb = document.querySelector("#tabel-sk tbody");
  if (!tb) return;
  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td><input type="text" class="sk-nama" value="${esc(x.nama || "")}"></td>
    <td><input type="text" class="sk-jabatan" value="${esc(x.jabatan || "")}"></td>
    <td><input type="text" class="sk-seksi" value="${esc(x.seksi || "")}"></td>
    <td class="c"><button type="button" class="tautan hapus ikon-saja" title="Hapus baris" aria-label="Hapus baris" onclick="this.closest('tr').remove()">${ikon("sampah")}</button></td>`;
  tb.appendChild(tr);
}

function tambahST(x = {}) {
  const tb = document.querySelector("#tabel-st tbody");
  if (!tb) return;
  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td><input type="text" class="st-nama" value="${esc(x.nama || "")}" placeholder="Nama lengkap"></td>
    <td><input type="text" class="st-nip" value="${esc(x.nip || "")}" placeholder="NIP"></td>
    <td><input type="text" class="st-jabatan" value="${esc(x.jabatan || "")}" placeholder="Jabatan"></td>
    <td class="c"><button type="button" class="tautan hapus ikon-saja" title="Hapus baris" aria-label="Hapus baris" onclick="this.closest('tr').remove()">${ikon("sampah")}</button></td>`;
  tb.appendChild(tr);
}

function updateST() {
  const no = el("t-no-st");
  const tglVal = el("t-tgl-st")?.value;
  if (no && el("t-st-c")?.checked && tglVal) {
    const d = new Date(tglVal);
    const bln = keRomawi(d.getMonth() + 1);
    const thn = d.getFullYear();
    // Format: "Nomor/PIS-MSU/ST/Bulan/Tahun" - Nomor bisa diisi manual nanti atau placeholder
    const current = no.value;
    const parts = current.split("/");
    const prefix = (parts.length > 1 && parts[0] !== "Otomatis") ? parts[0] : "___";
    no.value = `${prefix}/PIS-MSU/ST/${bln}/${thn}`;
    no.readOnly = false; // biar bisa ganti nomornya
  }
}
function nomorOtomatis() {
  const ke = keDariJenis(formJenis);
  if (ke === "Pajak") {
    // Setor pajak tidak memakai nomor bukti otomatis (opsional/manual).
    if (el("t-no")) el("t-no").value = "";
    return;
  }
  api("/nomor?ke=" + encodeURIComponent(ke)).then((d) => {
    // Abaikan jawaban lama bila jenis transaksi berubah saat menunggu.
    if (keDariJenis(formJenis) !== ke) return;
    if (el("t-no")) el("t-no").value = d.no_bukti;
  }).catch(() => {});
}

function nilaiPagu(kode, tahap, sumber) {
  return S.pagu.filter((p) => p.kode === kode && p.tahap_id == tahap &&
    (!sumber || p.sumber_id == sumber)).reduce((a, p) => a + Number(p.jumlah), 0);
}

function perbaruiPagu() {
  const kode = el("t-kode")?.value;
  const tahap = el("t-tahap")?.value;
  const sumber = el("t-sumber")?.value;
  const kotak = el("t-pagu-ket");
  if (!kotak) return;
  if (!kode || !tahap) { kotak.textContent = "Pagu dan sisa akan tampil setelah rekening dipilih."; return; }
  const pagu = nilaiPagu(kode, tahap, sumber);
  const pakai = S.trx.filter((t) => t.id !== formEditId && t.ke === "Belanja" && t.kode === kode &&
    t.tahap_id == tahap && (!sumber || t.sumber_id == sumber)).reduce((a, t) => a + t.realisasi, 0);
  const sisa = pagu - pakai;
  kotak.innerHTML = `Pagu ${rp(pagu)} · terpakai ${rp(pakai)} ·
    <b class="${sisa < 0 ? "selisih" : ""}">sisa ${rp(sisa)}</b>`;
}

function perbaruiPeringatanNilai() {
  const kode = el("t-kode")?.value;
  const tahap = el("t-tahap")?.value;
  const sumber = el("t-sumber")?.value;
  const nilai = Number(el("t-nilai")?.value) || 0;
  const ket = el("t-nilai-ket");
  const lbl = el("t-nilai-label");
  if (!ket || !kode || !tahap) { ket.textContent = ""; lbl.classList.remove("peringatan"); return; }
  const pagu = nilaiPagu(kode, tahap, sumber);
  const pakai = S.trx.filter((t) => t.id !== formEditId && t.ke === "Belanja" && t.kode === kode &&
    t.tahap_id == tahap && (!sumber || t.sumber_id == sumber)).reduce((a, t) => a + t.realisasi, 0);
  const sisa = pagu - pakai - nilai;
  if (sisa < 0) {
    ket.innerHTML = `<span style="color:var(--merah);font-weight:700">⚠ Melebihi sisa pagu (kurang ${rp(-sisa)}).</span>`;
    lbl.classList.add("peringatan");
  } else if (sisa < Math.max(1, pagu * 0.2)) {
    ket.innerHTML = `<span style="color:#b58900;font-weight:700">⚠ Hampir melebihi sisa pagu (sisa ${rp(sisa)}).</span>`;
    lbl.classList.add("peringatan");
  } else {
    ket.innerHTML = `<span style="color:var(--hijau)">✓ Sisa pagu cukup (${rp(sisa)}).</span>`;
    lbl.classList.remove("peringatan");
  }
}

let tmrValidasi;
function jadwalkanValidasi() {
  clearTimeout(tmrValidasi);
  tmrValidasi = setTimeout(async () => {
    if (!el("t-validasi")) return;
    try {
      const d = await api("/validasi", { method: "POST", body: JSON.stringify(ambilFormTransaksi()) });
      el("t-validasi").innerHTML = (d.masalah || []).map((m) =>
        `<div class="peringatan ${m.level}">${m.level === "error" ? "✕" : "⚠"} ${esc(m.pesan)}</div>`).join("");
    } catch (e) { /* abaikan */ }
  }, 400);
}

async function unggahLampiranBaru(input) {
  if (!formEditId) { toast("Simpan transaksi terlebih dahulu sebelum menambah lampiran.", true); input.value = ""; return; }
  const f = input.files && input.files[0];
  if (!f) return;
  if (f.size > 10 * 1024 * 1024) { toast("Ukuran berkas maksimal 10 MB.", true); input.value = ""; return; }
  const reader = new FileReader();
  reader.onload = async (e) => {
    try {
      const data = e.target.result;
      await api("/lampiran", { method: "POST", body: JSON.stringify({
        transaksi_id: formEditId, nama: f.name, tipe: f.type, ukuran: f.size, data: data
      }) });
      toast("Lampiran diunggah.");
      await renderLampiran(formEditId);
    } catch (err) { toast(err.message, true); }
    input.value = "";
  };
  reader.readAsDataURL(f);
}

async function renderLampiran(tid) {
  const tb = document.querySelector("#tabel-lampiran tbody");
  if (!tb) return;
  if (!tid) { tb.innerHTML = `<tr><td colspan="4" class="kosong">Simpan transaksi untuk menambah lampiran.</td></tr>`; return; }
  const d = await api("/lampiran?transaksi_id=" + tid);
  const lampiran = d.lampiran || [];
  if (!lampiran.length) { tb.innerHTML = `<tr><td colspan="4" class="kosong">Belum ada lampiran.</td></tr>`; return; }
  tb.innerHTML = lampiran.map(l => `
    <tr>
      <td>${esc(l.nama)}</td>
      <td>${esc(l.tipe)}</td>
      <td class="n">${(l.ukuran / 1024).toFixed(0)} KB</td>
      <td class="c aksi-sel">
        <div class="aksi-baris">
          <button type="button" class="tautan aksi-teks" onclick="unduhLampiran('${l.data}', '${esc(l.nama)}')">Unduh</button>
          <button type="button" class="tautan hapus ikon-saja" title="Hapus lampiran" aria-label="Hapus lampiran" onclick="hapusLampiran(${l.id})">${ikon("sampah")}</button>
        </div>
      </td>
    </tr>`).join("");
}

function unduhLampiran(data, nama) {
  const a = document.createElement("a");
  a.href = data;
  a.download = nama;
  a.click();
}

async function hapusLampiran(id) {
  if (!confirm("Hapus lampiran ini?")) return;
  await api("/lampiran?id=" + id, { method: "DELETE" });
  toast("Lampiran dihapus.");
  await renderLampiran(formEditId);
}

function ambilFormTransaksi() {
  const n = (id) => Number(el(id)?.value) || 0;
  const v = (id) => (el(id)?.value || "").trim();
  const itemFaktur = [...document.querySelectorAll("#tabel-faktur tbody tr")].map((tr) => ({
    nama: tr.querySelector(".fi-nama").value.trim(),
    qty: Number(tr.querySelector(".fi-qty").value) || 0,
    satuan: tr.querySelector(".fi-satuan").value.trim(),
    harga: Number(tr.querySelector(".fi-harga").value) || 0,
    is_aset: tr.querySelector(".fi-aset")?.checked ? 1 : 0,
  })).filter((x) => x.nama);
  const suratTugas = [...document.querySelectorAll("#tabel-st tbody tr")].map((tr) => ({
    nama: tr.querySelector(".st-nama").value.trim(),
    nip: tr.querySelector(".st-nip").value.trim(),
    jabatan: tr.querySelector(".st-jabatan").value.trim(),
  })).filter((x) => x.nama);
  const skPanitia = [{
    nomor: v("sk-nomor"),
    tanggal: v("sk-tanggal"),
    tentang: v("sk-tentang"),
    anggota: [...document.querySelectorAll("#tabel-sk tbody tr")].map((tr) => ({
      nama: tr.querySelector(".sk-nama").value.trim(),
      jabatan: tr.querySelector(".sk-jabatan").value.trim(),
      seksi: tr.querySelector(".sk-seksi").value.trim(),
    })).filter((x) => x.nama),
  }];
  const honor = [...document.querySelectorAll("#tabel-honor tbody tr")].map((tr) => {
    const volume = Number(tr.querySelector(".hp-volume")?.value) || 1;
    const harga_satuan = Number(tr.querySelector(".hp-harga-satuan")?.value) || 0;
    const brutoInput = tr.querySelector(".hp-bruto");
    // Bila kolom harga satuan ada, bruto = vol x harga satuan. Bila tidak
    // (tabel lama di DOM), pakai nilai bruto tersimpan apa adanya.
    const bruto = tr.querySelector(".hp-harga-satuan")
      ? Math.round(volume * harga_satuan)
      : ((Number(brutoInput?.value) || 0));
    return {
      nama: tr.querySelector(".hp-nama").value.trim(),
      jabatan: tr.querySelector(".hp-jabatan").value.trim(),
      volume,
      satuan: tr.querySelector(".hp-satuan").value.trim() || "OB",
      harga_satuan,
      bruto,
      potongan: Number(tr.querySelector(".hp-potongan").value) || 0,
    };
  }).filter((x) => x.nama);

  const bayar = document.querySelector('input[name="t-bayar"]:checked')?.value || "Kas";
  let dari = "Kas";
  let ke = "Belanja";
  if (formJenis === "terima") { dari = "Pemerintah"; ke = bayar; }
  else if (formJenis === "belanja") { dari = bayar; ke = "Belanja"; }
  else if (formJenis === "pajak") { dari = bayar; ke = "Pajak"; }
  else { dari = v("t-dari-mutasi") || "Kas"; ke = v("t-ke-mutasi") || "Bank"; }

  const belanja = formJenis === "belanja";
  const perluST = belanja && Boolean(el("t-st-c")?.checked);
  const ppn = belanja ? n("t-ppn") : 0;
  const potongan = belanja ? n("t-potongan") : 0;
  let uraian = v("t-uraian");
  if (formJenis === "pajak" && !uraian) uraian = v("t-uraian-setor");
  const catatan = [v("t-catatan"), belanja ? v("t-catatan-pajak") : ""]
    .filter(Boolean).join(" — ");

  return {
    tanggal: v("t-tanggal"),
    no_bukti: v("t-no"),
    uraian,
    rincian: v("t-rincian"),
    masa_pajak: v("t-masa"),
    dari,
    ke,
    nilai: n("t-nilai"),
    ppn,
    potongan,
    jenis_pajak: formJenis === "pajak" ? v("t-jenis-setor") : v("t-jenis"),
    arah_pajak: potongan > 0 ? "Potong" : ppn > 0 ? "Pungut" : formJenis === "pajak" ? "Setor" : "",
    no_sspd: formJenis === "pajak" ? v("t-sspd-setor") : "",
    masa_pajak: formJenis === "pajak" ? v("t-masa") : "",
    kode: belanja ? v("t-kode") : "",
    tahap_id: ["terima", "belanja"].includes(formJenis) ? (v("t-tahap") || null) : null,
    sumber_id: ["terima", "belanja"].includes(formJenis) ? (v("t-sumber") || null) : null,
    penerima: v("t-penerima"),
    penyedia: belanja ? v("t-rekanan") : "",
    rekanan_id: belanja ? (v("t-rekanan-id") || null) : null,
    toko_alamat: "",
    toko_telp: "",
    no_faktur: belanja ? v("t-no-faktur") : "",
    no_surat_tugas: perluST ? v("t-no-st") : "",
    tgl_surat_tugas: perluST ? v("t-tgl-st") : "",
    st_keperluan: perluST ? v("t-st-keperluan") : "",
    st_hari: perluST ? v("t-st-hari") : "",
    st_tempat: perluST ? v("t-st-tempat") : "",
    catatan,
    kuitansi: belanja && el("t-kuitansi")?.checked ? 1 : 0,
    faktur: belanja && el("t-faktur-c")?.checked ? 1 : 0,
    surat_tugas: perluST ? 1 : 0,
    sk: belanja && el("t-sk-c")?.checked ? 1 : 0,
    honor: belanja && el("t-honor-c")?.checked ? 1 : 0,
    foto: belanja && el("t-foto")?.checked ? 1 : 0,
    faktur_item: belanja ? itemFaktur : [],
    surat_tugas_penerima: perluST ? suratTugas : [],
    sk_panitia: belanja ? skPanitia : [],
    honor_penerima: belanja ? honor : [],
  };
}

function tambahItemFaktur(x = {}) {
  const tb = document.querySelector("#tabel-faktur tbody");
  if (!tb) return;
  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td><input type="text" class="fi-nama" value="${esc(x.nama || "")}" placeholder="Nama barang"></td>
    <td><input type="number" class="fi-qty" min="0" step="1" value="${x.qty ?? 1}"></td>
    <td><input type="text" class="fi-satuan" value="${esc(x.satuan || "Pcs")}"></td>
    <td><input type="number" class="fi-harga" min="0" step="1" value="${x.harga ?? ""}"></td>
    <td class="n fi-total">0</td>
    <td class="c" style="vertical-align:middle"><label style="display:flex; align-items:center; justify-content:flex-end; gap:4px">
      <input type="checkbox" class="fi-aset" ${x.is_aset ? "checked" : ""}> Aset</label></td>
    <td class="c"><button type="button" class="tautan hapus ikon-saja" title="Hapus baris" aria-label="Hapus baris" onclick="this.closest('tr').remove(); hitungFaktur()">${ikon("sampah")}</button></td>`;
  tb.appendChild(tr);
  tr.querySelectorAll("input").forEach((i) => i.addEventListener("input", hitungFaktur));
  hitungFaktur();
}

function hitungFaktur() {
  let total = 0;
  document.querySelectorAll("#tabel-faktur tbody tr").forEach((tr) => {
    const q = Number(tr.querySelector(".fi-qty").value) || 0;
    const h = Number(tr.querySelector(".fi-harga").value) || 0;
    tr.querySelector(".fi-total").textContent = num(q * h);
    total += q * h;
  });
  const t = el("total-faktur");
  if (t) t.textContent = num(total);
  const nilaiEl = el("t-nilai");
  if (t && nilaiEl && total > 0 && !Number(nilaiEl.value)) {
    nilaiEl.value = total;
    if (typeof perbaruiSaranPajak === "function") perbaruiSaranPajak();
  }
  perbaruiPagu();
  if (typeof perbaruiRingkasan === "function") perbaruiRingkasan();
}

function tambahHonor(x = {}) {
  const tb = document.querySelector("#tabel-honor tbody");
  if (!tb) return;
  // Harga satuan awal: nilai tersimpan, atau turunan bruto/volume untuk data lama.
  const volAwal = Number(x.volume) || 0;
  let hargaAwal = x.harga_satuan ?? "";
  if ((hargaAwal === "" || hargaAwal == null) && Number(x.bruto) > 0) {
    hargaAwal = volAwal > 0 ? Math.round(Number(x.bruto) / volAwal) : Math.round(Number(x.bruto));
  }
  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td><input type="text" class="hp-nama" value="${esc(x.nama || "")}"></td>
    <td><input type="text" class="hp-jabatan" value="${esc(x.jabatan || "")}"></td>
    <td><input type="number" class="hp-volume" min="0" step="0.5" value="${x.volume ?? 1}"></td>
    <td><input type="text" class="hp-satuan" value="${esc(x.satuan || "OB")}"></td>
    <td><input type="number" class="hp-harga-satuan" min="0" step="1" value="${hargaAwal}"></td>
    <td class="n hp-jumlah">0</td>
    <td><input type="number" class="hp-potongan" min="0" step="1" value="${x.potongan ?? ""}"></td>
    <td class="n hp-neto">0</td>
    <td class="c"><button type="button" class="tautan hapus ikon-saja" title="Hapus baris" aria-label="Hapus baris" onclick="this.closest('tr').remove(); hitungHonor()">${ikon("sampah")}</button></td>`;
  tb.appendChild(tr);
  tr.querySelectorAll("input").forEach((i) => i.addEventListener("input", hitungHonor));
  hitungHonor();
}

function hitungHonor() {
  const kunci = el("t-honor-pajak")?.value || "";
  const tarif = TARIF_HONOR[kunci];
  let totalPot = 0;
  document.querySelectorAll("#tabel-honor tbody tr").forEach((tr) => {
    const vol = Number(tr.querySelector(".hp-volume")?.value) || 0;
    const hs = Number(tr.querySelector(".hp-harga-satuan")?.value) || 0;
    const b = Math.round(vol * hs);
    const elJumlah = tr.querySelector(".hp-jumlah");
    if (elJumlah) { elJumlah.textContent = num(b); elJumlah.dataset.bruto = String(b); }
    if (tarif) {
      tr.querySelector(".hp-potongan").value = Math.round(b * tarif.persen / 100);
    }
    const p = Number(tr.querySelector(".hp-potongan").value) || 0;
    totalPot += p;
    tr.querySelector(".hp-neto").textContent = num(b - p);
  });
  if (tarif && totalPot > 0) {
    if (el("t-potongan")) {
      el("t-potongan").value = totalPot;
      el("t-potongan").dataset.manual = "1";
      delete el("t-potongan").dataset.auto;
    }
    if (el("t-jenis") && !el("t-jenis").value.trim()) el("t-jenis").value = tarif.nama;
  }
  if (typeof perbaruiRingkasan === "function") perbaruiRingkasan();
}

function terapkanTarifHonor() {
  const kunci = el("t-honor-pajak")?.value || "";
  const tarif = TARIF_HONOR[kunci];
  if (kunci && el("t-honor-c")) el("t-honor-c").checked = true;
  if (!kunci) {
    document.querySelectorAll("#tabel-honor tbody tr").forEach((tr) => {
      tr.querySelector(".hp-potongan").value = "";
    });
    if (el("t-potongan")) el("t-potongan").value = "";
    const namaTarif = Object.values(TARIF_HONOR).map((x) => x.nama);
    if (el("t-jenis") && namaTarif.includes(el("t-jenis").value.trim())) {
      el("t-jenis").value = "";
    }
  } else if (kunci !== "manual") {
    if (el("t-jenis")) {
      el("t-jenis").value = tarif.nama;
      el("t-jenis").dataset.manual = "1";
    }
  }
  hitungHonor();
  if (typeof perbaruiPagu === "function") perbaruiPagu();
  if (typeof jadwalkanValidasi === "function") jadwalkanValidasi();
}

async function hapusTransaksi(id) {
  const t = S.trx.find((x) => x.id === id);
  if (!confirm(`Hapus transaksi ${t?.no_bukti || "#" + id} — ${t?.uraian || ""}?`)) return;
  try {
    await api("/transaksi/" + id, { method: "DELETE" });
    toast("Transaksi dihapus.");
    await boot(); await render();
  } catch (e) { toast(e.message, true); }
}

/* -------------------------------------------------------------- anggaran -- */
async function viewAnggaran() {
  if (!S.paguTahap) S.paguTahap = S.tahap[0]?.id || null;
  const pohon = await api("/anggaran?tahap_id=" + (S.paguTahap || "") + "&tahun=" + S.tahun);
  S.pohon = pohon;
  S.paguEdit = {};
  const baris = pohon.map((b) => {
    const kelompok = b.jenis === "kelompok";
    const pad = b.level * 16;
    const inp = kelompok ? `<span class="info-kecil">${num(b.anggaran)}</span>` : `
      <input type="number" min="0" step="1" value="${Math.round(b.anggaran)}" data-kode="${esc(b.kode)}"
        class="pagu-in" style="text-align:right">`;
    return `<tr class="${kelompok ? "kelompok" : ""}" data-level="${b.level}"
      data-cari="${esc((b.kode + " " + b.nama).toLowerCase())}">
      <td class="kode">${esc(b.kode)}</td>
      <td style="padding-left:${pad + 11}px">${esc(b.nama)}</td>
      <td class="n">${inp}</td>
      <td class="n">${num(b.realisasi)}</td>
      <td class="n ${b.sisa < 0 ? "selisih" : ""}">${num(b.sisa)}</td>
      <td class="c">${pct(b.persen)}</td>
      <td style="width:90px"><div class="bar" style="margin:0"><span
        style="width:${Math.min(100, b.persen * 100)}%"></span></div></td>
    </tr>`;
  }).join("");

  const panelSisa = `
    <div class="kumpulan-kartu" style="margin-bottom:20px">
      ${S.rekapTahap.map((t) => {
        const urut = S.tahap.findIndex((x) => x.id === t.id);
        const next = S.tahap[urut + 1];
        const persen = Math.min(100, (t.persen || 0) * 100);
        return `
          <div class="kartu-kecil">
            <div class="judul" style="display:flex; justify-content:space-between; align-items:center">
              <span>${esc(t.nama)}</span>
              <span class="lencana ${t.sisa > 0.5 ? 'kuning' : 'hijau'}">${pct(t.persen)}</span>
            </div>
            <div class="nilai" style="font-size:18px; margin-top:8px">${rp(t.anggaran)}</div>
            <div class="ket" style="margin-top:6px; display:flex; justify-content:space-between">
              <span>Realisasi: <b>${rp(t.realisasi)}</b></span>
              <span class="${t.sisa < 0 ? 'selisih' : ''}">Sisa: <b>${rp(t.sisa)}</b></span>
            </div>
            <div class="bar" style="margin-top:10px"><span style="width:${persen}%"></span></div>
            ${t.sisa > 0.5 && next ? `
              <div style="margin-top:12px; pt:8px; border-top:1px dashed var(--garis); text-align:right">
                <button class="tautan" style="font-weight:600" onclick="lanjutkanSisa(${t.id}, ${next.id})">Lanjutkan Sisa →</button>
              </div>` : ''}
          </div>`;
      }).join("")}
    </div>`;

  el("isi").innerHTML = panelSisa + `
    <div class="kartu">
      <div class="kepala">
        <h2>Anggaran &amp; Realisasi</h2>
        <div class="kanan">
          <select id="pilih-tahap-anggaran" style="width:auto">
            ${S.tahap.map((t) => `<option value="${t.id}" ${t.id == S.paguTahap ? "selected" : ""}>${esc(t.nama)}</option>`).join("")}
          </select>
          <button class="tbl putih" style="padding:9px 14px; font-size:13.5px; border-radius:8px" onclick="salinPagu()">Salin dari tahap…</button>
          <button class="tbl" style="padding:9px 14px; font-size:13.5px; border-radius:8px" id="btn-simpan-pagu" disabled>Simpan Perubahan</button>
        </div>
      </div>
      <div class="saring">
        <div class="cari">
          <label for="f-pagu-cari">Cari kode atau uraian</label>
          <input type="text" id="f-pagu-cari" placeholder="Kode rekening atau nama…">
        </div>
        <div class="hasil-cari" id="hasil-pagu" aria-live="polite"></div>
      </div>
      <div class="badan">
        <div class="peringatan info">Ubah angka pada kolom <b>Anggaran</b> lalu klik
          <b>Simpan Perubahan</b>. Nilai kelompok dihitung otomatis dari rekening di bawahnya.</div>
      </div>
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel" id="tabel-anggaran">
            <thead><tr><th style="width:90px">Kode</th><th>Uraian</th>
              <th class="n" style="width:140px">Anggaran</th><th class="n" style="width:120px">Realisasi</th>
              <th class="n" style="width:120px">Sisa</th><th class="c" style="width:70px">%</th>
              <th style="width:90px"></th></tr></thead>
            <tbody>${baris || `<tr><td colspan="7" class="kosong">Belum ada rekening.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
    </div>`;

  el("pilih-tahap-anggaran").onchange = (e) => { S.paguTahap = e.target.value; viewAnggaran(); };
  const cariPagu = el("f-pagu-cari");
  if (cariPagu) {
    const terapkanPagu = () => {
      const q = cariPagu.value.trim().toLowerCase();
      const rows = [...document.querySelectorAll("#tabel-anggaran tbody tr[data-level]")];
      const cocok = rows.map((tr) => !q || tr.dataset.cari.includes(q));
      rows.forEach((tr, i) => {
        if (!q || cocok[i]) { tr.hidden = false; return; }
        const level = Number(tr.dataset.level);
        let ada = false;
        for (let j = i + 1; j < rows.length; j++) {
          if (Number(rows[j].dataset.level) <= level) break;
          if (cocok[j]) { ada = true; break; }
        }
        tr.hidden = !(tr.classList.contains("kelompok") && ada);
      });
      const tampil = rows.filter((tr) => !tr.hidden).length;
      const hasil = el("hasil-pagu");
      if (hasil) hasil.textContent = `Menampilkan ${tampil} dari ${rows.length} baris`;
    };
    cariPagu.oninput = terapkanPagu;
    terapkanPagu();
  }
  document.querySelectorAll(".pagu-in").forEach((i) => {
    i.addEventListener("input", () => {
      S.paguEdit[i.dataset.kode] = Number(i.value) || 0;
      el("btn-simpan-pagu").disabled = false;
      el("btn-simpan-pagu").textContent = `Simpan ${Object.keys(S.paguEdit).length} Perubahan`;
    });
  });
  el("btn-simpan-pagu").onclick = simpanPagu;
}

async function simpanPagu() {
  const sumber = S.sumber[0]?.id;
  const baris = Object.entries(S.paguEdit).map(([kode, jumlah]) => ({
    kode, tahap_id: Number(S.paguTahap), sumber_id: Number(sumber), jumlah,
  }));
  if (!baris.length) return;
  try {
    await api("/pagu", { method: "POST", body: JSON.stringify({ baris }) });
    toast(`${baris.length} pagu disimpan.`);
    await boot();
    await viewAnggaran();
  } catch (e) { toast(e.message, true); }
}

async function lanjutkanSisa(dari, ke) {
  try {
    const [d, daftarRek] = await Promise.all([
      api(`/sisa?tahap_id=${dari}&tahun=${S.tahun}`),
      S.rekening ? Promise.resolve(S.rekening) : api("/rekening"),
    ]);
    if (!S.rekening) S.rekening = daftarRek;
    const pilihanRek = daftarRek.filter((r) => r.jenis === "rekening");
    const dariNama = S.tahap.find((t) => t.id == dari)?.nama || "Tahap asal";
    const keNama = S.tahap.find((t) => t.id == ke)?.nama || "Tahap tujuan";
    const rinci = (d.per_rekening || []).filter((x) => x.sisa > 0.5);
    const total = rinci.reduce((a, x) => a + x.sisa, 0);
    const sebelum = S.rekapTahap.find((t) => t.id == ke)?.anggaran || 0;
    const opsiRek = (terpilih = "", kosong = false) =>
      `${kosong ? `<option value="">— pilih rekening —</option>` : ""}` +
      pilihanRek.map((r) => `<option value="${esc(r.kode)}"${r.kode === terpilih ? " selected" : ""}>${esc(r.kode)} — ${esc(r.nama)}</option>`).join("");
    const baris = rinci.map((x, i) => `
      <tr>
        <td class="kode">${esc(x.kode)}<div class="info-kecil">${esc(x.nama)}</div></td>
        <td class="n">${num(x.sisa)}</td>
        <td>${esc(x.nama_sumber)}</td>
        <td><select class="rek-tujuan" data-i="${i}" style="min-width:210px;font-size:12px;padding:4px 6px">${opsiRek(x.kode)}</select></td>
        <td class="n"><input type="number" min="0" step="1" class="jumlah-tujuan" data-i="${i}"
          value="${Math.round(x.sisa)}" style="width:125px;text-align:right;font-size:12px;padding:4px 6px"></td>
      </tr>`).join("");
    bukaModal(`Lanjutkan sisa ${dariNama} → ${keNama}`, `
      <div class="peringatan info">Sisa <b>${esc(dariNama)}</b> akan <b>ditambahkan</b>
        sebagai pagu <b>${esc(keNama)}</b>. Rekening tujuan dan jumlah tiap baris bisa diubah,
        tetapi <b>total wajib sama dengan sisa</b>. Pagu yang sudah ada tidak ditimpa.<br>
        Sisa di <b>${esc(dariNama)}</b> tetap ditampilkan sebagai catatan historis LPJ.</div>
      <div class="tabel-bungkus" style="margin-top:10px;max-height:300px">
        <table class="tabel">
          <thead><tr><th style="width:170px">Sisa di ${esc(dariNama)}</th><th class="n">Sisa</th>
            <th>Sumber dana</th><th>Rekening tujuan</th><th class="n">Jumlah dipindah</th></tr></thead>
          <tbody>${baris || `<tr><td colspan="5" class="kosong">Tidak ada sisa.</td></tr>`}</tbody>
        </table>
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:10px">
        <span class="info-kecil">Semua ke rekening:</span>
        <select id="semua-rek" style="min-width:230px;font-size:12px;padding:4px 6px">${opsiRek("", true)}</select>
        <button type="button" class="tbl putih" id="btn-semua-rek">Terapkan</button>
        <button type="button" class="tbl putih" id="btn-reset-sisa">Isi sisa semula</button>
      </div>
      <p class="mt" id="ringkasan-sisa"></p>`, {
      lebar: true,
      teks: "Lanjutkan sekarang",
      simpan: async () => {
        const cek = hitung();
        if (!cek.ok) throw new Error("Total alokasi harus sama dengan sisa tahap asal.");
        const alokasi = rinci.map((x, i) => ({
          dari_kode: x.kode,
          dari_sumber_id: x.sumber_id,
          kode: document.querySelector(`.rek-tujuan[data-i="${i}"]`).value,
          sumber_id: x.sumber_id,
          jumlah: Number(document.querySelector(`.jumlah-tujuan[data-i="${i}"]`).value) || 0,
        }));
        const r = await api("/sisa/lanjutkan", {
          method: "POST",
          body: JSON.stringify({ dari, ke, tahun: S.tahun, alokasi }),
        });
        toast(`Sisa ${rp(r.jumlah)} masuk ke ${r.nama_ke} (${r.tujuan.length} rekening tujuan). Pagu ${rp(r.sebelum)} → ${rp(r.sesudah)}.`);
      },
    });
    function hitung() {
      const nilai = [...document.querySelectorAll(".jumlah-tujuan")]
        .map((i) => Number(i.value) || 0);
      const jumlah = nilai.reduce((a, b) => a + b, 0);
      const pilihan = [...document.querySelectorAll(".rek-tujuan")].map((s) => s.value);
      const tujuan = [...new Set(pilihan.filter(Boolean))];
      const semuaTerpilih = pilihan.every(Boolean);
      const ok = Math.abs(jumlah - total) <= 0.5 && semuaTerpilih;
      el("ringkasan-sisa").innerHTML =
        `<b>Pagu ${esc(keNama)}:</b> ${rp(sebelum)} → <b>${rp(sebelum + jumlah)}</b>
         <span class="info-kecil">Total alokasi ${rp(jumlah)} / ${rp(total)} dari
         ${tujuan.length} rekening tujuan.</span>` +
        (ok ? "" : `<span class="selisih"> Total harus sama dengan sisa dan semua rekening tujuan harus dipilih.</span>`);
      el("btn-modal-simpan").disabled = !ok;
      return { ok, jumlah, tujuan };
    }
    document.querySelectorAll(".rek-tujuan, .jumlah-tujuan").forEach((i) => {
      i.addEventListener("input", hitung);
      i.addEventListener("change", hitung);
    });
    el("btn-semua-rek").onclick = () => {
      const kode = el("semua-rek").value;
      if (!kode) { toast("Pilih rekening tujuan dulu.", true); return; }
      document.querySelectorAll(".rek-tujuan").forEach((s) => { s.value = kode; });
      hitung();
    };
    el("btn-reset-sisa").onclick = () => {
      rinci.forEach((x, i) => {
        document.querySelector(`.jumlah-tujuan[data-i="${i}"]`).value = Math.round(x.sisa);
      });
      hitung();
    };
    hitung();
  } catch (e) {
    toast(e.message, true);
  }
}

function salinPagu() {
  const lain = S.tahap.filter((t) => t.id != S.paguTahap);
  if (!lain.length) { toast("Hanya ada satu tahap.", true); return; }
  bukaModal("Salin Pagu", `
    <p class="info-kecil">Seluruh pagu dari tahap sumber akan disalin ke
    <b>${esc(S.tahap.find((t) => t.id == S.paguTahap)?.nama || "")}</b>.
    Nilai yang sudah ada pada rekening yang sama akan ditimpa.</p>
    <label class="lapangan"><span>Tahap sumber</span>
      <select id="salin-dari">${lain.map((t) => `<option value="${t.id}">${esc(t.nama)}</option>`).join("")}</select>
    </label>`, {
    teks: "Salin sekarang",
    simpan: async () => {
      const dari = Number(el("salin-dari").value);
      await api("/salin-pagu", { method: "POST", body: JSON.stringify({ dari, ke: Number(S.paguTahap) }) });
      toast("Pagu disalin.");
    },
  });
}

/* -------------------------------------------------------------- rekening -- */
function daftarRekeningTerfilter() {
  const cari = (S.f.rek || "").toLowerCase();
  const jenis = S.f.rekJenis || "";
  const kat = S.f.rekKategori || "";
  const lvl = S.f.rekLevel || "";
  return (S.rekening || []).filter((r) =>
    (!cari || r.kode.toLowerCase().includes(cari) || (r.nama || "").toLowerCase().includes(cari)) &&
    (!jenis || r.jenis === jenis) &&
    (!kat || r.kategori === kat) &&
    (!lvl || String(r.level) === lvl));
}

async function viewRekening() {
  if (!S.rekening) S.rekening = await api("/rekening");
  const fokusCari = document.activeElement && document.activeElement.id === "cari-rek";
  const posisiCari = fokusCari ? document.activeElement.selectionStart : null;
  const semua = S.rekening;
  const data = daftarRekeningTerfilter();
  const jmlRekening = semua.filter((r) => r.jenis === "rekening").length;
  const jmlKelompok = semua.filter((r) => r.jenis === "kelompok").length;

  const komponenMap = {};
  semua.forEach((r) => {
    const k = r.kategori || "-";
    if (!komponenMap[k]) komponenMap[k] = {
      kode: k, nama: r.nama_kategori || `Komponen ${k}`,
      total: 0, rekening: 0, kelompok: 0,
    };
    komponenMap[k].total++;
    komponenMap[k][r.jenis === "kelompok" ? "kelompok" : "rekening"]++;
  });
  const komponen = Object.values(komponenMap).sort((a, b) => a.kode.localeCompare(b.kode));

  const baris = data.map((r) => `
    <tr>
      <td class="kode">${esc(r.kode)}</td>
      <td style="padding-left:${11 + r.level * 14}px">${esc(r.nama)}</td>
      <td class="c">${r.level}</td>
      <td class="c"><span class="lencana ${r.jenis === "kelompok" ? "abu" : "hijau"}">${r.jenis}</span></td>
      <td class="c">${r.kategori ? `<span class="lencana biru">${esc(r.kategori)}</span>` : ""}</td>
      <td class="c k aksi-sel">
        <div class="aksi-baris">
          <button type="button" class="tautan ikon-saja" title="Edit rekening" aria-label="Edit rekening" onclick="formRekening('${esc(r.kode)}')">${ikon("pensil")}</button>
          <button type="button" class="tautan hapus ikon-saja" title="Hapus rekening" aria-label="Hapus rekening" onclick="hapusRekening('${esc(r.kode)}')">${ikon("sampah")}</button>
        </div>
      </td>
    </tr>`).join("");

  const aktif = Math.max(0, Math.min(2, Number(S.rekeningTab) || 0));
  const tab = (i, label) => `
    <button type="button" class="hal-tab-btn" onclick="pilihRekeningTab(${i})"
      aria-selected="${aktif === i}">${label}</button>`;
  const opsiJenis = [["", "Semua jenis"], ["rekening", "Rekening"], ["kelompok", "Kelompok"]]
    .map(([v, l]) => `<option value="${v}" ${(S.f.rekJenis || "") === v ? "selected" : ""}>${l}</option>`).join("");
  const opsiKomponen = [`<option value="" ${!S.f.rekKategori ? "selected" : ""}>Semua komponen</option>`]
    .concat(komponen.map((k) =>
      `<option value="${esc(k.kode)}" ${S.f.rekKategori === k.kode ? "selected" : ""}>${esc(k.kode)} · ${esc(k.nama)}</option>`)).join("");
  const opsiLevel = [["", "Semua level"], ["1", "Level 1"], ["2", "Level 2"], ["3", "Level 3"]]
    .map(([v, l]) => `<option value="${v}" ${String(S.f.rekLevel || "") === v ? "selected" : ""}>${l}</option>`).join("");

  const kartuKomponen = komponen.map((k) => `
    <div class="kartu kartu-laporan">
      <div class="badan">
        <div class="nama"><span class="ikon-kartu">◈</span><span>${esc(k.kode)} · ${esc(k.nama)}</span></div>
        <div class="ket">${k.rekening} rekening · ${k.kelompok} kelompok dari ${k.total} entri.</div>
        <div class="bar"><span style="width:${Math.round((k.total / (semua.length || 1)) * 100)}%"></span></div>
        <div class="aksi"><button class="tbl kecil" onclick="lihatKomponen('${esc(k.kode)}')">Lihat daftar</button></div>
      </div>
    </div>`).join("");

  el("isi").innerHTML = `
    <div class="grid k4 rek-stat">
      <div class="stat"><div class="label">Total entri</div><div class="nilai">${semua.length}</div>
        <div class="sub">seluruh kode terdaftar</div></div>
      <div class="stat emas"><div class="label">Rekening</div><div class="nilai">${jmlRekening}</div>
        <div class="sub">siap dipakai transaksi</div></div>
      <div class="stat"><div class="label">Kelompok</div><div class="nilai">${jmlKelompok}</div>
        <div class="sub">induk pengelompok rekening</div></div>
      <div class="stat"><div class="label">Komponen</div><div class="nilai">${komponen.length}</div>
        <div class="sub">kode awal 01–${komponen.length ? komponen[komponen.length - 1].kode : "00"}</div></div>
    </div>

    <div class="kartu lap-parameter" style="margin-top:14px">
      <div class="kepala">
        <div><h2>Filter kode rekening</h2>
          <div class="ket">Berlaku untuk daftar, Salin kode, dan Ekspor CSV.</div></div>
        <div class="kanan">
          <button class="tbl putih kecil rek-btn" onclick="salinKodeRekening()">Salin kode</button>
          <button class="tbl putih kecil rek-btn" onclick="eksporRekeningCSV()">Ekspor CSV</button>
          <button class="tbl kecil rek-btn" onclick="formRekening()">+ Rekening</button>
        </div>
      </div>
      <div class="badan">
        <div class="baris-parameter">
          <div style="flex:1;min-width:220px"><label>Cari kode / nama</label>
            <input type="text" id="cari-rek" placeholder="Cari kode / nama…" value="${esc(S.f.rek || "")}"
              style="width:100%"></div>
          <div><label>Jenis</label><select id="rek-jenis">${opsiJenis}</select></div>
          <div><label>Komponen</label><select id="rek-komponen">${opsiKomponen}</select></div>
          <div><label>Level</label><select id="rek-level">${opsiLevel}</select></div>
          <button type="button" class="tbl putih kecil rek-aturulang" onclick="resetFilterRekening()">Atur ulang</button>
        </div>
        <div class="lap-panduan"><span class="lap-panduan-ikon">i</span><span>
          Menampilkan <b>${data.length}</b> dari <b>${semua.length}</b> entri.
          Gunakan tab <b>Ringkasan Komponen</b> untuk melihat cakupan tiap komponen.</span></div>
      </div>
    </div>

    <div class="hal-tab" role="tablist" style="margin-top:18px">
      ${tab(0, "1. Daftar Rekening")}
      ${tab(1, "2. Ringkasan Komponen")}
      ${tab(2, "3. Panduan Kode")}
    </div>

    <div class="hal-panel" data-panel="0">
      <div class="lap-bagian">
        <div class="lap-bagian-kepala">
          <span class="lap-bagian-ikon">▤</span>
          <div><h2>Daftar Rekening</h2><p>Hasil filter saat ini, urut sesuai kode.</p></div>
        </div>
        <div class="kartu"><div class="badan tanpa"><div class="tabel-bungkus">
          <table class="tabel rek-tabel">
            <thead><tr><th style="width:110px">Kode</th><th>Nama Rekening</th>
              <th class="c" style="width:60px">Level</th><th class="c" style="width:100px">Jenis</th>
              <th class="c" style="width:90px">Komponen</th><th class="c" style="width:110px">Aksi</th></tr></thead>
            <tbody>${baris || `<tr><td colspan="6" class="kosong"><b>Tidak ada kode yang cocok.</b>Ubah filter atau atur ulang pencarian.</td></tr>`}</tbody>
          </table>
        </div></div></div>
        <div class="kartu" style="margin-top:14px"><div class="badan">
          <div class="info-kecil">Kategori/komponen dihitung otomatis dari angka pertama kode rekening
          (mis. <code>6.12</code> → komponen 06). Jenis “kelompok” juga otomatis bila kode lain
          memiliki awalan yang sama.</div>
        </div></div>
      </div>
    </div>

    <div class="hal-panel" data-panel="1">
      <div class="lap-bagian rek-komponen">
        <div class="lap-bagian-kepala">
          <span class="lap-bagian-ikon">◈</span>
          <div><h2>Ringkasan Komponen</h2><p>Klik kartu untuk memfilter daftar pada komponen tersebut.</p></div>
        </div>
        <div class="grid k4">${kartuKomponen}</div>
      </div>
    </div>

    <div class="hal-panel" data-panel="2">
      <div class="lap-bagian">
        <div class="lap-bagian-kepala">
          <span class="lap-bagian-ikon">i</span>
          <div><h2>Panduan Kode</h2><p>Aturan singkat agar daftar rekening tetap konsisten.</p></div>
        </div>
        <div class="grid k2 rek-panduan">
          <div class="lap-panduan"><span class="lap-panduan-ikon">1</span><span>
            <b>Pembuatan Otomatis.</b> Klik <b>+ Rekening</b>, lalu pilih komponen yang sesuai.
            Kode rekening (misal: <code>3.7</code> atau <code>6.21</code>) dibuat otomatis berdasarkan
            urutan terakhir pada komponen tersebut.</span></div>
          <div class="lap-panduan"><span class="lap-panduan-ikon">2</span><span>
            <b>Level &amp; Titik.</b> Angka sebelum titik pertama adalah nomor komponen (<code>1</code> s.d. <code>8</code>).
            Titik kedua menunjukkan sub-kegiatan di bawahnya jika diimpor secara manual.</span></div>
          <div class="lap-panduan"><span class="lap-panduan-ikon">3</span><span>
            <b>Jenis Rekening.</b> Kode yang memiliki kode turunan otomatis berstatus “kelompok”,
            sedangkan kode paling ujung berstatus “rekening” dan bisa dipakai saat transaksi belanja.</span></div>
          <div class="lap-panduan"><span class="lap-panduan-ikon">4</span><span>
            <b>Impor massal.</b> Format baris tetap <code>kode | nama</code>. Digunakan bila ingin mengganti
            atau menambah kode dengan struktur hierarki khusus secara sekaligus.</span></div>
        </div>
        <div class="kartu" style="margin-top:14px"><div class="badan">
          <div class="judul-bagian">Impor massal</div>
          <p class="info-kecil">Cocok untuk mengganti seluruh daftar sekaligus dari daftar baku.
            Pastikan salinan data tersedia sebelum mengimpor.</p>
          <button class="tbl kecil" onclick="imporRekening()">Buka impor massal</button>
        </div></div>
      </div>
    </div>

    <div class="hal-navi">
      <button type="button" class="tbl putih kecil" id="rekening-prev"
        onclick="geserRekening(-1)">← Sebelumnya</button>
      <span class="info-kecil" id="rekening-langkah"></span>
      <button type="button" class="tbl kecil" id="rekening-next"
        onclick="geserRekening(1)">Berikutnya →</button>
    </div>`;

  let tmr;
  el("cari-rek").oninput = (e) => {
    clearTimeout(tmr);
    const nilai = e.target.value;
    tmr = setTimeout(() => { S.f.rek = nilai; viewRekening(); }, 250);
  };
  const filterSelect = { "rek-jenis": "rekJenis", "rek-komponen": "rekKategori", "rek-level": "rekLevel" };
  Object.entries(filterSelect).forEach(([id, kunci]) => {
    el(id).onchange = (e) => { S.f[kunci] = e.target.value; viewRekening(); };
  });
  if (fokusCari && el("cari-rek")) {
    el("cari-rek").focus();
    try { el("cari-rek").setSelectionRange(posisiCari, posisiCari); } catch (_) { /* abaikan */ }
  }
  pilihRekeningTab(aktif);
}

function pilihRekeningTab(i) {
  S.rekeningTab = Math.max(0, Math.min(2, Number(i) || 0));
  document.querySelectorAll(".hal-tab-btn").forEach((b, idx) => {
    const aktif = idx === S.rekeningTab;
    b.classList.toggle("aktif", aktif);
    b.setAttribute("aria-selected", aktif ? "true" : "false");
  });
  document.querySelectorAll(".hal-panel").forEach((p, idx) => {
    p.classList.toggle("aktif", idx === S.rekeningTab);
  });
  const prev = el("rekening-prev");
  const next = el("rekening-next");
  const langkah = el("rekening-langkah");
  if (prev) prev.disabled = S.rekeningTab === 0;
  if (next) next.disabled = S.rekeningTab === 2;
  if (langkah) langkah.textContent = `Langkah ${S.rekeningTab + 1} dari 3`;
}

function geserRekening(arah) {
  pilihRekeningTab((S.rekeningTab || 0) + arah);
}

function lihatKomponen(kode) {
  S.f.rek = "";
  S.f.rekJenis = "";
  S.f.rekKategori = kode;
  S.f.rekLevel = "";
  S.rekeningTab = 0;
  viewRekening();
}

function resetFilterRekening() {
  S.f.rek = "";
  S.f.rekJenis = "";
  S.f.rekKategori = "";
  S.f.rekLevel = "";
  viewRekening();
}

async function salinKodeRekening() {
  const data = daftarRekeningTerfilter();
  if (!data.length) { toast("Tidak ada kode untuk disalin.", true); return; }
  const teks = data.map((r) => `${r.kode} | ${r.nama}`).join("\n");
  try {
    let berhasil = false;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try { await navigator.clipboard.writeText(teks); berhasil = true; } catch (_) { /* coba fallback */ }
    }
    if (!berhasil) {
      const ta = document.createElement("textarea");
      ta.value = teks;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      berhasil = document.execCommand("copy");
      ta.remove();
    }
    if (!berhasil) throw new Error("clipboard ditolak");
    toast(`${data.length} kode tersalin ke papan klip.`);
  } catch (_) {
    toast("Gagal menyalin kode. Gunakan Ekspor CSV.", true);
  }
}

function eksporRekeningCSV() {
  const data = daftarRekeningTerfilter();
  if (!data.length) { toast("Tidak ada data untuk diekspor.", true); return; }
  const kuot = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const isi = [
    ["Kode", "Nama Rekening", "Level", "Jenis", "Komponen"].map(kuot).join(","),
    ...data.map((r) => [r.kode, r.nama, r.level, r.jenis, r.kategori].map(kuot).join(",")),
  ].join("\r\n");
  const berkas = new Blob(["\uFEFF" + isi], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(berkas);
  const a = document.createElement("a");
  a.href = url;
  a.download = `kode-rekening-${S.tahun || "output"}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast(`${data.length} baris diekspor ke CSV.`);
}

function kodeRekeningBaru3Tahap(kategori, induk, semua) {
  const kat = kategori || "01";
  const prefixKat = String(Number(kat));

  const indukBersih = (induk || "").replace(/\.+$/, "");
  if (!indukBersih || indukBersih === prefixKat) {
    // Cari seluruh level 1 di komponen ini (misal 8.1, 8.2, 8.4, 8.5)
    const level1Kategori = semua.filter((x) => x.kategori === kat && x.level === 1 && x.kode.startsWith(prefixKat + "."));
    const nomor = level1Kategori
      .map((x) => {
        const sisa = x.kode.slice(prefixKat.length + 1);
        const m = /^(\d+)$/.exec(sisa);
        return m ? parseInt(m[1], 10) : null;
      })
      .filter((v) => v !== null);
    const next = (nomor.length ? Math.max(...nomor) : 0) + 1;
    return `${prefixKat}.${next}`;
  }

  // Jika ada induk, cari anak langsung di bawah induk tersebut
  const anakSamaInduk = semua.filter((x) => x.kode.startsWith(indukBersih + ".") && x.kode.split(".").length === indukBersih.split(".").length + 1);
  const nomorAnak = anakSamaInduk
    .map((x) => {
      const bagian = x.kode.split(".");
      const last = parseInt(bagian[bagian.length - 1], 10);
      return isNaN(last) ? null : last;
    })
    .filter((v) => v !== null);
  const nextAnak = (nomorAnak.length ? Math.max(...nomorAnak) : 0) + 1;
  return indukBersih + "." + nextAnak;
}

function formRekening(kode) {
  const r = S.rekening.find((x) => x.kode === kode) || { kode: "", nama: "", kategori: "", nama_kategori: "" };
  const semua = S.rekening || [];

  if (kode) {
    bukaModal("Ubah Rekening", `
      <label class="lapangan"><span>Kode Rekening</span>
        <input type="text" value="${esc(r.kode)}" disabled></label>
      <label class="lapangan" style="margin-top:12px"><span>Nama Rekening <i class="wajib">*</i></span>
        <input type="text" id="r-nama" value="${esc(r.nama)}"></label>
      <div class="bantu">Kode tidak diubah untuk menjaga konsistensi data. Ubah nama jika diperlukan.</div>`, {
      teks: "Simpan",
      simpan: async () => {
        const n = el("r-nama").value.trim();
        if (!n) throw new Error("Nama wajib diisi.");
        const lama = S.rekening.find((x) => x.kode === kode);
        await api("/rekening", { method: "POST", body: JSON.stringify({ kode: r.kode, nama: n, urut: lama?.urut }) });
        S.rekening = null;
        toast("Rekening disimpan.");
      },
    });
    return;
  }

  // Kumpulkan komponen unik (01 s.d. 08)
  const komponenMap = {};
  semua.forEach((x) => {
    const k = x.kategori || "01";
    if (!komponenMap[k]) komponenMap[k] = x.nama_kategori || `Komponen ${k}`;
  });
  const komponenList = Object.keys(komponenMap).sort().map((k) => ({ kode: k, nama: komponenMap[k] }));
  const awalKat = komponenList[0]?.kode || "01";

  const opsiKomponen = komponenList.map((k) =>
    `<option value="${esc(k.kode)}">${esc(k.kode)} — ${esc(k.nama)}</option>`).join("");

  bukaModal("Tambah Rekening", `
    <div style="display:grid; gap:12px">
      <label class="lapangan"><span>1. Pilih Komponen <i class="wajib">*</i></span>
        <select id="r-komponen">${opsiKomponen}</select></label>
      <label class="lapangan"><span>2. Pilih Induk / Kegiatan (Opsional)</span>
        <select id="r-induk"><option value="">— Buat baru di Level 1 Komponen —</option></select></label>
      <label class="lapangan"><span>3. Nama Rekening / Rincian <i class="wajib">*</i></span>
        <input type="text" id="r-nama" placeholder="contoh: Honorarium Guru"></label>
      <div class="bantu">Pilih komponen, lalu pilih induk kegiatan jika ingin menempatkan di bawah kegiatan yang sudah ada. Jika induk dikosongkan, otomatis menjadi level 1 baru di komponen tersebut.</div>
      <div class="info-kecil" id="r-kode-preview" style="padding:8px 12px; background:#f7faf8; border-radius:6px; border:1px solid var(--garis)">Pratinjau kode: …</div>
    </div>`, {
    teks: "Simpan",
    simpan: async () => {
      const kat = el("r-komponen").value;
      const induk = el("r-induk").value;
      const n = el("r-nama").value.trim();
      if (!kat || !n) throw new Error("Komponen dan nama rekening wajib diisi.");

      const k = kodeRekeningBaru3Tahap(kat, induk, semua);
      let urut = semua.length + 1;
      const indukObj = semua.find(x => x.kode === induk);
      if (indukObj) {
        urut = (indukObj.urut || 0) + 1;
      } else {
        const katObj = semua.filter(x => x.kategori === kat);
        if (katObj.length) urut = Math.max(...katObj.map(x => x.urut || 0)) + 1;
      }

      await api("/rekening", { method: "POST", body: JSON.stringify({ kode: k, nama: n, urut }) });
      S.rekening = null;
      toast(`Rekening ${k} disimpan.`);
    },
  });

  const selKomponen = el("r-komponen");
  const selInduk = el("r-induk");
  const prevEl = el("r-kode-preview");

  const refreshIndukDanPreview = () => {
    const kat = selKomponen.value;
    // Tampilkan SEMUA rekening/entri yang ada di komponen tersebut (kecuali akar komponen itu sendiri misal "8.")
    const prefixKat = String(Number(kat));
    const daftarInduk = semua.filter((x) => x.kategori === kat && x.kode !== prefixKat + ".");
    selInduk.innerHTML = [`<option value="">— Buat baru di Level 1 Komponen —</option>`]
      .concat(daftarInduk.map((x) => `<option value="${esc(x.kode)}">${esc(x.kode)} — ${esc(x.nama)}</option>`)).join("");

    const induk = selInduk.value;
    const k = kodeRekeningBaru3Tahap(kat, induk, semua);
    if (prevEl) prevEl.textContent = `Pratinjau kode: ${k}`;
  };

  selKomponen.addEventListener("change", () => {
    refreshIndukDanPreview();
  });
  selInduk.addEventListener("change", () => {
    const kat = selKomponen.value;
    const induk = selInduk.value;
    const k = kodeRekeningBaru3Tahap(kat, induk, semua);
    if (prevEl) prevEl.textContent = `Pratinjau kode: ${k}`;
  });

  refreshIndukDanPreview();
}

async function hapusRekening(kode) {
  if (!confirm(`Hapus rekening ${kode}? Pagu dan transaksi dengan kode ini juga dihapus.`)) return;
  try {
    await api("/rekening?kode=" + encodeURIComponent(kode), { method: "DELETE" });
    S.rekening = null; toast("Rekening dihapus."); await viewRekening();
  } catch (e) {
    if (confirm(e.message + "\n\nHapus paksa (termasuk pagu & transaksi)?\n" +
      "Cadangan pengaman akan dibuat otomatis lebih dulu.")) {
      try {
        await api("/rekening?kode=" + encodeURIComponent(kode) +
          "&paksa=1&konfirmasi=hapus", { method: "DELETE" });
        S.rekening = null; await viewRekening(); toast("Rekening dan datanya dihapus.");
      } catch (e2) { toast(e2.message, true); }
    }
  }
}

function imporRekening() {
  bukaModal("Impor Massal Kode Rekening", `
    <p class="info-kecil">Tulis satu rekening per baris dengan format
      <code>kode | nama</code>. Seluruh daftar lama akan <b>diganti</b>.
      Kode yang masih dipakai transaksi atau pagu wajib disertakan; impor
      ditolak bila ada kode terpakai yang hilang.</p>
    <textarea id="impor-teks" style="min-height:220px;font-family:Consolas,monospace"
      placeholder="1.1 | Pelaksanaan Kegiatan Try Out\n6.12 | Honorarium Bendahara"></textarea>`, {
    teks: "Impor & ganti",
    simpan: async () => {
      const baris = el("impor-teks").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean)
        .map((s, i) => {
          const p = s.split(/\s*[|;\t]\s*/);
          return { kode: p[0], nama: p.slice(1).join(" | ") || p[0], urut: i };
        });
      if (!baris.length) throw new Error("Tidak ada baris yang bisa dibaca.");
      if (!confirm(`Ganti seluruh daftar rekening dengan ${baris.length} baris?`)) return;
      try {
        await api("/rekening", { method: "POST", body: JSON.stringify(baris) });
      } catch (e) {
        const terpakai = e.data && e.data.masalah && e.data.masalah.terpakai;
        if (e.status === 409 && terpakai && terpakai.length) {
          alert("Impor dibatalkan. Kode berikut masih dipakai dan wajib disertakan:\n\n" +
            terpakai.map((x) => `• ${x.kode} — ${x.transaksi} transaksi, ${x.pagu} pagu`).join("\n") +
            "\n\nTambahkan kode tersebut ke daftar impor, lalu coba lagi.");
          e.sudahDitampilkan = true;
        }
        throw e;
      }
      S.rekening = null; toast(`${baris.length} rekening diimpor.`);
    },
  });
}

/* ------------------------------------------------------------------ aset -- */
async function viewAset() {
  const data = await api("/aset");
  S.asetData = data;
  const total = data.reduce((a, x) => a + Number(x.jumlah) * Number(x.harga), 0);
  const baris = data.map((a) => `
    <tr data-cari="${esc([a.tanggal, a.kode, a.nama, a.lokasi, a.kondisi, a.satuan].filter(Boolean).join(" ").toLowerCase())}">
      <td class="k">${tgl(a.tanggal)}</td>
      <td class="kode">${esc(a.kode || "")}</td>
      <td>${esc(a.nama)}</td>
      <td class="n">${a.jumlah}</td>
      <td class="c">${esc(a.satuan || "")}</td>
      <td class="n">${num(a.harga)}</td>
      <td class="n">${num(Number(a.jumlah) * Number(a.harga))}</td>
      <td>${esc(a.lokasi || "")}</td>
      <td class="c">${esc(a.kondisi || "")}</td>
      <td class="c k aksi-sel">
        <div class="aksi-baris">
          <button type="button" class="tautan ikon-saja" title="Edit aset" aria-label="Edit aset" onclick="formAset(${a.id})">${ikon("pensil")}</button>
          <button type="button" class="tautan hapus ikon-saja" title="Hapus aset" aria-label="Hapus aset" onclick="hapusAset(${a.id})">${ikon("sampah")}</button>
        </div>
      </td>
    </tr>`).join("");
  el("isi").innerHTML = `
    <div class="kartu">
      <div class="kepala"><h2>Buku Aset / Inventaris</h2>
        <div class="kanan">
          <button class="tbl putih kecil" onclick="cetak('aset')">Cetak buku aset</button>
          <button class="tbl kecil" onclick="formAset()">+ Aset</button>
        </div>
      </div>
      <div class="saring">
        <div class="cari">
          <label for="f-aset-cari">Cari aset</label>
          <input type="text" id="f-aset-cari" placeholder="Nama barang, kode, lokasi, kondisi…">
        </div>
        <div class="hasil-cari" id="hasil-aset" aria-live="polite"></div>
      </div>
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th>Tanggal</th><th>Kode</th><th>Nama Barang</th><th class="n">Jml</th>
              <th class="c">Satuan</th><th class="n">Harga</th><th class="n">Total</th>
              <th>Lokasi</th><th class="c">Kondisi</th><th class="c">Aksi</th></tr></thead>
            <tbody>${baris || `<tr><td colspan="10" class="kosong"><b>Belum ada aset</b>
              Catat barang inventaris yang dibeli dengan dana BOS.
              <div><button type="button" class="tbl putih kecil" onclick="formAset()">Tambah aset</button></div></td></tr>`}</tbody>
            <tfoot><tr><td colspan="6">Jumlah (${data.length} barang)</td>
              <td class="n">${num(total)}</td><td colspan="3"></td></tr></tfoot>
          </table>
        </div>
      </div>
    </div>`;

  pasangSaringTabel("f-aset-cari", "hasil-aset", "#isi table", "aset");
}

function formAset(a) {
  const x = (a && (S.asetData || []).find((y) => y.id === a)) ||
    { tanggal: new Date().toISOString().slice(0, 10), jumlah: 1, satuan: "Unit", kondisi: "Baik" };
  bukaModal(a ? "Ubah Aset" : "Tambah Aset", `
    <div class="form-grid">
      <label class="lapangan"><span>Tanggal</span><input type="date" id="a-tanggal" value="${esc(x.tanggal || "")}"></label>
      <label class="lapangan"><span>Kode Barang</span><input type="text" id="a-kode" value="${esc(x.kode || "")}"></label>
      <label class="lapangan penuh"><span>Nama Barang <i class="wajib">*</i></span>
        <input type="text" id="a-nama" value="${esc(x.nama || "")}"></label>
      <label class="lapangan"><span>Jumlah</span><input type="number" id="a-jumlah" min="0" step="1" value="${x.jumlah ?? 1}"></label>
      <label class="lapangan"><span>Satuan</span><input type="text" id="a-satuan" value="${esc(x.satuan || "Unit")}"></label>
      <label class="lapangan"><span>Harga Satuan</span><input type="number" id="a-harga" min="0" step="1" value="${x.harga ?? ""}"></label>
      <label class="lapangan"><span>Lokasi</span><input type="text" id="a-lokasi" value="${esc(x.lokasi || "")}"></label>
      <label class="lapangan"><span>Kondisi</span>
        <select id="a-kondisi">${["Baik", "Rusak Ringan", "Rusak Berat"].map((k) => `<option ${x.kondisi === k ? "selected" : ""}>${k}</option>`).join("")}</select></label>
      <label class="lapangan"><span>Keterangan</span><input type="text" id="a-ket" value="${esc(x.ket || "")}"></label>
    </div>`, {
    teks: "Simpan",
    simpan: async () => {
      const d = {
        id: x.id, tanggal: el("a-tanggal").value, kode: el("a-kode").value.trim(),
        nama: el("a-nama").value.trim(), jumlah: Number(el("a-jumlah").value) || 0,
        satuan: el("a-satuan").value.trim(), harga: Number(el("a-harga").value) || 0,
        lokasi: el("a-lokasi").value.trim(), kondisi: el("a-kondisi").value,
        ket: el("a-ket").value.trim(),
      };
      if (!d.nama) throw new Error("Nama barang wajib diisi.");
      await api("/aset", { method: "POST", body: JSON.stringify(d) });
      toast("Aset disimpan.");
    },
  });
}

async function hapusAset(id) {
  if (!confirm("Hapus barang ini dari buku aset?")) return;
  await api("/aset?id=" + id, { method: "DELETE" });
  toast("Aset dihapus."); await viewAset();
}

/* --------------------------------------------------------------- laporan -- */
function sinkronLapBulan() {
  const b = Number(el("lap-bulan")?.value) || 1;
  const t = S.tahun || new Date().getFullYear();
  const akhir = new Date(t, b, 0).getDate();
  if (el("lap-dari")) el("lap-dari").value = `${t}-${String(b).padStart(2, "0")}-01`;
  if (el("lap-sampai")) el("lap-sampai").value = `${t}-${String(b).padStart(2, "0")}-${akhir}`;
  if (el("lap-periode")) {
    const smt = b <= 6 ? "I" : "II";
    if (el("lap-periode").value.startsWith("semester:")) {
       el("lap-periode").value = "semester:" + smt;
    }
  }
}

async function viewLaporan() {
  if (!S.trx.length) S.trx = await api("/transaksi?tahun=" + S.tahun);
  const bulanAda = S.trx.length ? Math.max(...S.trx.map((t) => +t.tanggal.slice(5, 7))) : new Date().getMonth() + 1;
  const bulan = S.lapBulan || bulanAda;
  S.lapBulan = bulan;
  const akhir = new Date(S.tahun, bulan, 0).getDate();
  const trxOpsi = [...S.trx].map((t) =>
    `<option value="${t.id}">${tgl(t.tanggal)} · ${esc(t.no_bukti)} · ${esc(t.ke)} · ${esc(t.uraian.slice(0, 38))} · ${rp(t.nilai)}</option>`).join("");

  const kartu = (judul, ket, tombol, ikon) => `
    <div class="kartu kartu-laporan"><div class="badan">
      <div class="nama"><span class="ikon-kartu">${ikon}</span><span>${judul}</span></div>
      <div class="ket">${ket}</div>
      <div class="aksi">${tombol}</div>
    </div></div>`;

  const bagian = (ikon, judul, sub, isi) => `
    <section class="lap-bagian">
      <div class="lap-bagian-kepala">
        <span class="lap-bagian-ikon">${ikon}</span>
        <div><h2>${judul}</h2><p>${sub}</p></div>
      </div>
      <div class="grid k3">${isi}</div>
    </section>`;

  const aktif = Math.max(0, Math.min(2, Number(S.laporanTab) || 0));
  const tab = (i, label) => `
    <button type="button" class="hal-tab-btn" onclick="pilihLaporanTab(${i})"
      aria-selected="${aktif === i}">${label}</button>`;

  el("isi").innerHTML = `
    <div class="kartu lap-parameter">
      <div class="kepala">
        <div><h2>Parameter Laporan</h2>
          <div class="ket">Pilih parameter di sini, lalu klik tombol <b>Buka</b> pada laporan di bawah.</div></div>
        <div class="kanan"><button class="tbl kecil" onclick="eksporExcel()">Ekspor Excel</button></div>
      </div>
      <div class="badan">
        <div class="baris-parameter">
          <div><label>Bulan</label>
            <select id="lap-bulan">${BULAN.slice(1).map((b, i) =>
              `<option value="${i + 1}" ${bulan === i + 1 ? "selected" : ""}>${b}</option>`).join("")}</select></div>
          <div><label>Periode Cetak</label>
            <select id="lap-periode">
              <optgroup label="Semester">
                <option value="semester:I" ${bulan <= 6 ? "selected" : ""}>Semester I (Jan–Jun)</option>
                <option value="semester:II" ${bulan > 6 ? "selected" : ""}>Semester II (Jul–Des)</option>
              </optgroup>
              ${S.tahap.length ? `<optgroup label="Tahap">${S.tahap.map((t) => `<option value="tahap:${t.id}">${esc(t.nama)}</option>`).join("")}</optgroup>` : ""}
            </select></div>
          <div><label>Tanggal laporan</label>
            <input type="date" id="lap-tanggal" value="${new Date().toISOString().slice(0, 10)}"></div>
          <div><label>Dari tanggal</label>
            <input type="date" id="lap-dari" value="${S.tahun}-${String(bulan).padStart(2, "0")}-01"></div>
          <div><label>Sampai tanggal</label>
            <input type="date" id="lap-sampai" value="${S.tahun}-${String(bulan).padStart(2, "0")}-${akhir}"></div>
          <div style="flex:1;min-width:240px"><label>Transaksi (untuk kuitansi / faktur / daftar penerima)</label>
            <input type="text" id="lap-trx-cari" placeholder="Cari uraian atau nomor bukti..." 
                   oninput="filterTrx(this.value)" style="margin-bottom:4px">
            <select id="lap-trx">${trxOpsi || `<option value="">belum ada transaksi</option>`}</select></div>
        </div>
        <div class="lap-filter" style="margin-bottom:10px">
          <label class="lapangan"><span>Sumber Dana Laporan</span>
            <select id="lap-sumber" style="padding:6px 10px">
              <option value="">-- Semua Sumber Dana --</option>
              ${(S.sumber || []).map(s => `<option value="${s.id}">${esc(s.nama)}</option>`).join("")}
            </select>
          </label>
        </div>
        <div class="lap-panduan"><span class="lap-panduan-ikon">i</span><span>Laporan terbuka di tab baru. Gunakan tombol <b>Cetak / Simpan PDF</b> pada dialog cetak,
          atau tombol <b>PDF</b> untuk mengunduh PDF langsung (butuh Microsoft Edge/Chromium).</span></div>
      </div>
    </div>

    <div class="hal-tab" role="tablist" style="margin-top:18px">
      ${tab(0, "1. Buku Pembukuan")}
      ${tab(1, "2. Lampiran SPJ")}
      ${tab(2, "3. Dokumen LPJ")}
    </div>

    <div class="hal-panel" data-panel="0">
    ${bagian("▦", "Buku Kas & Pembantu", "Catatan kas, bank, dan pajak.", [
      kartu("Buku Kas Umum", "BKU bulanan dengan saldo awal, penerimaan, pengeluaran, dan posisi akhir.",
        `<button class="tbl kecil" onclick="cetak('bku')">Buka</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('bku')">PDF</button>`, "▤"),
      kartu("Buku Pembantu Kas Tunai", "Rincian arus uang tunai di bendahara.",
        `<button class="tbl kecil" onclick="cetak('bp-kas')">Buka</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('bp-kas')">PDF</button>`, "▥"),
      kartu("Buku Pembantu Bank", "Rincian mutasi rekening bank lembaga.",
        `<button class="tbl kecil" onclick="cetak('bp-bank')">Buka</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('bp-bank')">PDF</button>`, "▦"),
      kartu("Buku Pembantu Pajak", "Pajak dipotong dan disetor per jenis.",
        `<button class="tbl kecil" onclick="cetak('bp-pajak')">Buka</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('bp-pajak')">PDF</button>`, "▧"),
    ].join(""))}
    ${bagian("≡", "Daftar & Rekapitulasi", "Daftar transaksi dan rekap realisasi anggaran.", [
      kartu("Daftar Transaksi", "Semua transaksi dalam rentang tanggal parameter di atas.",
        `<button class="tbl kecil" onclick="cetak('daftar')">Buka</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('daftar')">PDF</button>`, "≡"),
      kartu("Rekapitulasi Realisasi", "Rekap per tahap, per komponen, dan per rekening.",
        `<button class="tbl kecil" onclick="cetak('rekap')">Buka</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('rekap')">PDF</button>`, "▩"),
    ].join(""))}
    </div>

    <div class="hal-panel" data-panel="1">
    ${bagian("▣", "Bukti & Dokumen Transaksi", "Kuitansi, faktur, dan surat untuk transaksi terpilih.", [
      kartu("Kuitansi Massal", "Semua kuitansi belanja pada rentang tanggal, satu halaman per kuitansi sesuai format LPJ BOS.",
        `<button class="tbl kecil" onclick="cetak('kuitansi-massal')">Cetak massal</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('kuitansi-massal')">PDF</button>`, "▤"),
      kartu("Kuitansi Satu Transaksi", "Kuitansi/bukti pembayaran atau penerimaan sesuai format LPJ BOS.",
        `<button class="tbl kecil" onclick="cetak('kuitansi',{id:el('lap-trx').value})">Cetak kuitansi</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('kuitansi',{id:el('lap-trx').value})">PDF</button>`, "▥"),
      kartu("Faktur / Nota Toko", "Rincian barang pada faktur untuk transaksi yang dipilih.",
        `<button class="tbl kecil" onclick="cetak('faktur',{id:el('lap-trx').value})">Cetak faktur</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('faktur',{id:el('lap-trx').value})">PDF</button>`, "▧"),
      kartu("Surat Tugas", "Cetak surat tugas untuk transaksi yang dipilih.",
        `<button class="tbl kecil" onclick="cetak('surat-tugas',{id:el('lap-trx').value})">Cetak ST</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('surat-tugas',{id:el('lap-trx').value})">PDF</button>`, "▱"),
      kartu("SK Panitia", "Cetak Surat Keputusan dan Susunan Panitia kegiatan.",
        `<button class="tbl kecil" onclick="cetak('sk-panitia',{id:el('lap-trx').value})">Cetak SK</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('sk-panitia',{id:el('lap-trx').value})">PDF</button>`, "▤"),
    ].join(""))}
    ${bagian("≡", "Daftar Penerima", "Rekap penerima honorarium, massal atau per transaksi.", [
      kartu("Daftar Penerima Massal", "Rekap penerima honorarium beserta potongan PPh untuk semua transaksi honor.",
        `<button class="tbl kecil" onclick="cetak('honor')">Cetak daftar penerima</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('honor')">PDF</button>`, "≡"),
      kartu("Daftar Penerima Satu Transaksi", "Daftar penerima untuk satu transaksi yang dipilih.",
        `<button class="tbl kecil" onclick="cetak('honor',{id:el('lap-trx').value})">Cetak daftar penerima</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('honor',{id:el('lap-trx').value})">PDF</button>`, "≡"),
    ].join(""))}
    ${bagian("▣", "Inventaris & Kelengkapan", "Aset dan checklist berkas pendukung SPJ.", [
      kartu("Buku Aset / Inventaris", "Daftar barang inventaris yang dibeli dengan dana BOS.",
        `<button class="tbl kecil" onclick="cetak('aset')">Cetak buku aset</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('aset')">PDF</button>`, "▣"),
      kartu("Checklist Kelengkapan SPJ", "Daftar periksa berkas SPJ dengan status otomatis.",
        `<button class="tbl kecil" onclick="cetak('checklist')">Cetak checklist</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('checklist')">PDF</button>`, "✓"),
    ].join(""))}
    </div>

    <div class="hal-panel" data-panel="2">
    ${bagian("◈", "Dokumen Utama LPJ", "Cover, pernyataan, laporan, dan pengantar.", [
      kartu("Cover LPJ", "Halaman muka laporan pertanggungjawaban sesuai format KOVER (NPSN, NSM, bank, NPWP).",
        `<button class="tbl kecil" onclick="cetak('cover')">Buka cover</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('cover')">PDF</button>`, "◈"),
      kartu("Surat Pernyataan Tanggung Jawab (SPTB)", "Formulir BOS-09 dengan rincian dana diterima, digunakan, dan sisa.",
        `<button class="tbl kecil" onclick="cetak('sptb')">Cetak SPTB</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('sptb')">PDF</button>`, "▤"),
      kartu("Laporan Pertanggungjawaban (LPJ)", "Formulir BOS-10: laporan naratif penggunaan dana BOS.",
        `<button class="tbl kecil" onclick="cetak('lpj')">Cetak LPJ</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('lpj')">PDF</button>`, "▥"),
      kartu("Surat Pengantar", "Surat pengantar penyampaian LPJ ke Kantor Kementerian Agama.",
        `<button class="tbl kecil" onclick="cetak('pengantar')">Cetak pengantar</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('pengantar')">PDF</button>`, "✉"),
    ].join(""))}
    ${bagian("▦", "Verifikasi, Perencanaan & Ekspor", "Verval, RKAM, rekam gabungan, dan ekspor data.", [
      kartu("Lembar Verifikasi (Verval)", "Daftar berkas yang harus diverifikasi beserta status otomatis.",
        `<button class="tbl kecil" onclick="cetak('verval')">Cetak verval</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('verval')">PDF</button>`, "✓"),
      kartu("RKAM", "Rencana Kegiatan dan Anggaran Madrasah: sumber dana dan penggunaan per komponen.",
        `<button class="tbl kecil" onclick="cetak('rkam')">Cetak RKAM</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('rkam')">PDF</button>`, "▦"),
      kartu("Rekap + Cover", "Buka keduanya berurutan untuk dilampirkan.",
        `<button class="tbl kecil" onclick="cetak('cover')">Cover</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('cover')">PDF Cover</button>
         <button class="tbl kecil" onclick="cetak('rekap')">Rekap</button>
        <button class="tbl kecil putih" onclick="pdfLaporan('rekap')">PDF Rekap</button>`, "◩"),
      kartu("Semua Dokumen LPJ (ZIP)", "Satu berkas .zip berisi PDF terpisah untuk Cover, Surat Pengantar, SPTB, LPJ, Rekap, Verval, dan RKAM.",
        `<button class="tbl kecil" onclick="pdfSemuaLpj()">Unduh ZIP PDF</button>`, "⬇"),
      kartu("Ekspor Excel", "Satu berkas .xlsx berisi ringkasan, BKU, buku pembantu, realisasi, rekening, transaksi, aset.",
        `<button class="tbl kecil" onclick="eksporExcel()">Unduh Excel</button>`, "⬇"),
    ].join(""))}
    </div>

    <div class="hal-navi">
      <button type="button" class="tbl putih kecil" id="laporan-prev"
        onclick="geserLaporan(-1)">← Sebelumnya</button>
      <span class="info-kecil" id="laporan-langkah"></span>
      <button type="button" class="tbl kecil" id="laporan-next"
        onclick="geserLaporan(1)">Berikutnya →</button>
    </div>`;

  el("lap-bulan").onchange = (e) => {
    S.lapBulan = +e.target.value;
    const a = new Date(S.tahun, S.lapBulan, 0).getDate();
    el("lap-dari").value = `${S.tahun}-${String(S.lapBulan).padStart(2, "0")}-01`;
    el("lap-sampai").value = `${S.tahun}-${String(S.lapBulan).padStart(2, "0")}-${a}`;
    if (el("lap-periode")) {
      const smt = S.lapBulan <= 6 ? "I" : "II";
      el("lap-periode").value = "semester:" + smt;
    }
  };

  pilihLaporanTab(aktif);
}

function filterTrx(q) {
  const sel = el("lap-trx");
  if (!sel) return;
  const term = String(q || "").toLowerCase().trim();
  sel.innerHTML = [...S.trx]
    .filter((t) => !term || [t.no_bukti, t.uraian, t.ke, t.tanggal].some((v) => String(v || "").toLowerCase().includes(term)))
    .map((t) => `<option value="${t.id}">${tgl(t.tanggal)} · ${esc(t.no_bukti)} · ${esc(t.ke)} · ${esc(t.uraian.slice(0, 38))} · ${rp(t.nilai)}</option>`)
    .join("") || `<option value="">tidak ditemukan</option>`;
}

function pilihLaporanTab(i) {
  S.laporanTab = Math.max(0, Math.min(2, Number(i) || 0));
  document.querySelectorAll(".hal-tab-btn").forEach((b, idx) => {
    const aktif = idx === S.laporanTab;
    b.classList.toggle("aktif", aktif);
    b.setAttribute("aria-selected", aktif ? "true" : "false");
  });
  document.querySelectorAll(".hal-panel").forEach((p, idx) => {
    p.classList.toggle("aktif", idx === S.laporanTab);
  });
  const prev = el("laporan-prev");
  const next = el("laporan-next");
  const langkah = el("laporan-langkah");
  if (prev) prev.disabled = S.laporanTab === 0;
  if (next) next.disabled = S.laporanTab === 2;
  if (langkah) langkah.textContent = `Langkah ${S.laporanTab + 1} dari 3`;
}

function geserLaporan(arah) {
  pilihLaporanTab((S.laporanTab || 0) + arah);
}

function paramLaporan(jenis, tambahan = {}) {
  const p = new URLSearchParams();
  p.set("tahun", S.tahun);
  if (el("lap-bulan")) p.set("bulan", el("lap-bulan").value);
  if (el("lap-periode")) {
    const val = el("lap-periode").value;
    if (val.startsWith("semester:")) {
      p.set("semester", val.split(":")[1]);
    } else if (val.startsWith("tahap:")) {
      p.set("tahap_id", val.split(":")[1]);
    }
  }
  if (el("lap-tanggal")) p.set("tanggal", el("lap-tanggal").value);
  if (el("lap-sumber") && el("lap-sumber").value) p.set("sumber_id", el("lap-sumber").value);
  if (el("lap-dari")) p.set("dari", el("lap-dari").value);
  if (el("lap-sampai")) p.set("sampai", el("lap-sampai").value);
  if (jenis === "kuitansi" && !tambahan.id && el("lap-trx")) tambahan.id = el("lap-trx").value;
  if (jenis === "faktur" && !tambahan.id && el("lap-trx")) tambahan.id = el("lap-trx").value;
  Object.entries(tambahan).forEach(([k, v]) => { if (v) p.set(k, v); });
  return p;
}

function cetak(jenis, tambahan = {}) {
  const p = paramLaporan(jenis, tambahan);
  p.set("balik", S.view || "dashboard");
  // Gunakan satu tab cetak yang sama; tutup tab lama sebelum membuka laporan lain.
  if (S.jendelaCetak && !S.jendelaCetak.closed) {
    S.jendelaCetak.close();
  }
  S.jendelaCetak = window.open(
    "/cetak/" + jenis + "?" + p.toString(),
    "bos_cetak",
    "width=1100,height=800,resizable=yes,scrollbars=yes"
  );
  if (S.jendelaCetak) S.jendelaCetak.focus();
}

/* ------------------------------------------------------------ ekspor PDF -- */
let pdfSibuk = false;

async function mintaPdf(body, namaCadangan) {
  const r = await fetch("/api/pdf", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-BOS-API": "1" },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    let pesan = `Kesalahan ${r.status}`;
    try {
      const d = await r.json();
      if (d.error) pesan = d.error;
    } catch (e) { /* jawaban bukan JSON */ }
    throw new Error(pesan);
  }
  const cd = r.headers.get("Content-Disposition") || "";
  const cocok = /filename="([^"]+)"/.exec(cd);
  unduhBlob(await r.blob(), cocok ? cocok[1] : (namaCadangan || "unduhan"));
}

async function pdfLaporan(jenis, tambahan = {}) {
  if (pdfSibuk) {
    toast("PDF lain sedang dibuat. Tunggu sampai selesai.", true);
    return;
  }
  pdfSibuk = true;
  toast("Menyiapkan PDF…");
  try {
    const params = Object.fromEntries(paramLaporan(jenis, tambahan).entries());
    await mintaPdf({ jenis, params }, `BOS-${jenis}-${S.tahun}.pdf`);
    toast("PDF diunduh.");
  } catch (e) {
    toast(e.message || "Gagal membuat PDF.", true);
  } finally {
    pdfSibuk = false;
  }
}

async function pdfSemuaLpj() {
  if (pdfSibuk) {
    toast("PDF lain sedang dibuat. Tunggu sampai selesai.", true);
    return;
  }
  pdfSibuk = true;
  toast("Menyiapkan ZIP dokumen LPJ (beberapa PDF)…");
  try {
    const params = Object.fromEntries(paramLaporan("lpj").entries());
    await mintaPdf({ semua: "lpj", params }, `BOS-Dokumen-LPJ-${S.tahun}.zip`);
    toast("ZIP dokumen LPJ diunduh.");
  } catch (e) {
    toast(e.message || "Gagal membuat ZIP dokumen LPJ.", true);
  } finally {
    pdfSibuk = false;
  }
}

/* ---------------------------------------------------- rekonsiliasi bank -- */
let rekonImpor = null;

function rekonArah(arah) {
  return arah === "masuk" ? "Masuk" : arah === "keluar" ? "Keluar" : "-";
}

function rekonJenis(jenis) {
  return jenis === "manual" ? "Manual" : jenis === "otomatis" ? "Otomatis" : esc(jenis || "-");
}

function rekonBadgeSelisih(x) {
  if (x && x.disetujui) {
    return `<span class="lencana hijau">Disetujui</span>` +
      (x.alasan ? `<div class="info-kecil">${esc(x.alasan)}</div>` : "");
  }
  return `<span class="lencana kuning">Belum disetujui</span>`;
}

function cetakRekonsiliasi(id) {
  const tambahan = {};
  if (id) tambahan.id = id;
  cetak("rekonsiliasi", tambahan);
}

async function pilihRekon(id) {
  S.rekonId = Number(id) || null;
  try {
    S.rekonData = S.rekonId ? await api("/rekonsiliasi/" + S.rekonId) : null;
  } catch (e) {
    S.rekonData = null;
    toast(e.message, true);
  }
  renderRekonsiliasi();
}

async function viewRekonsiliasi() {
  const daftar = await api("/rekonsiliasi?tahun=" + encodeURIComponent(S.tahun || ""));
  S.rekon = daftar.daftar || [];
  if (S.rekonId && !S.rekon.some((s) => Number(s.id) === Number(S.rekonId))) S.rekonId = null;
  if (!S.rekonId && S.rekon.length) S.rekonId = S.rekon[0].id;
  S.rekonData = null;
  if (S.rekonId) {
    try {
      S.rekonData = await api("/rekonsiliasi/" + S.rekonId);
    } catch (e) {
      S.rekonData = null;
      toast(e.message, true);
    }
  }
  renderRekonsiliasi();
}

function renderRekonsiliasi() {
  const barisSesi = (S.rekon || []).map((s) => {
    const aktif = Number(s.id) === Number(S.rekonId);
    return `<tr>
      <td>${s.id}</td>
      <td><b>${esc(s.nama_bank || "(tanpa nama bank)")}</b>
        <div class="info-kecil">${esc(s.nama_berkas || "-")} · ${esc(String(s.format_berkas || "").toUpperCase())}</div></td>
      <td>${esc(tgl(s.periode_dari))} s.d. ${esc(tgl(s.periode_sampai))}</td>
      <td>${esc(s.jumlah_baris ?? 0)}</td>
      <td>${esc(s.jumlah_pasangan ?? 0)}${s.jumlah_pasangan_manual ? ` <span class="lencana biru">${esc(s.jumlah_pasangan_manual)} manual</span>` : ""}</td>
      <td>${esc(s.jumlah_selisih ?? 0)}</td>
      <td><div class="aksi-baris">
        <button type="button" class="tbl kecil ${aktif ? "" : "putih"}" onclick="pilihRekon(${s.id})">${aktif ? "Dipilih" : "Buka"}</button>
        <button type="button" class="tbl kecil putih" onclick="cetakRekonsiliasi(${s.id})">Cetak</button>
      </div></td>
    </tr>`;
  }).join("");

  let detail = `<div class="kartu" style="margin-top:14px"><div class="badan">
    <p class="info-kecil" style="margin:0">Pilih sesi pada daftar di atas, atau impor berkas mutasi bank (CSV/XLSX) untuk memulai rekonsiliasi.</p>
  </div></div>`;

  const d = S.rekonData;
  if (d && d.sesi) {
    const sesi = d.sesi || {};
    const ring = d.ringkasan || {};
    const kel = d.kelompok || {};
    const uang = (n) => rp(n);
    const stat = (label, nilai, sub = "", tone = "") =>
      `<div class="stat ${tone}"><div class="label">${esc(label)}</div>
        <div class="nilai" style="font-size:17px">${nilai}</div>
        ${sub ? `<div class="sub">${sub}</div>` : ""}</div>`;
    const selisihTone = Number(ring.selisih_saldo) === 0 ? "hijau" : "merah";

    const barisCocok = (kel.cocok || []).map((x, i) => `<tr>
      <td>${i + 1}</td>
      <td>${esc(tgl(x.tanggal_mutasi))}</td>
      <td>${esc(x.uraian_mutasi || "-")}</td>
      <td>${esc(tgl(x.tanggal_buku))}</td>
      <td>${esc(x.no_bukti || "-")}</td>
      <td>${esc(x.uraian_buku || "-")}</td>
      <td><span class="lencana ${x.arah === "masuk" ? "hijau" : "biru"}">${rekonArah(x.arah)}</span></td>
      <td style="text-align:right;white-space:nowrap">${uang(x.nilai)}</td>
      <td><span class="lencana ${x.jenis === "manual" ? "biru" : "abu"}">${rekonJenis(x.jenis)}</span>
        ${x.catatan ? `<div class="info-kecil">${esc(x.catatan)}</div>` : ""}</td>
    </tr>`).join("") || `<tr><td colspan="9" class="kosong">Belum ada pasangan cocok.</td></tr>`;

    const blokAmbigu = (kel.ambigu || []).map((x) => {
      const kand = (x.kandidat || []).map((k) => `<tr>
        <td>${esc(tgl(k.tanggal))}</td>
        <td>${esc(k.no_bukti || "-")}</td>
        <td>${esc(k.uraian || "-")}</td>
        <td><span class="lencana ${k.arah === "masuk" ? "hijau" : "biru"}">${rekonArah(k.arah)}</span></td>
        <td style="text-align:right;white-space:nowrap">${uang(k.nilai)}</td>
        <td><button type="button" class="tbl kecil" onclick="bukaPasanganManual(${sesi.id}, ${x.baris_id}, ${k.id})">Pasangkan</button></td>
      </tr>`).join("");
      return `<div class="kartu" style="margin-top:10px"><div class="kepala"><div>
        <h2>Mutasi #${x.baris_id} · ${esc(tgl(x.tanggal))} · ${rekonArah(x.arah)} ${uang(x.nilai)}</h2>
        <div class="ket">${esc(x.uraian || "(tanpa uraian)")} — ${(x.kandidat || []).length} kandidat transaksi buku.</div>
      </div></div><div class="badan"><div class="tabel-bungkus">
        <table class="tabel compact"><thead><tr><th>Tanggal Buku</th><th>No. Bukti</th><th>Uraian Buku</th><th>Arah</th><th>Nilai</th><th>Aksi</th></tr></thead>
        <tbody>${kand || `<tr><td colspan="6" class="kosong">Tidak ada kandidat.</td></tr>`}</tbody></table>
        </div></div></div>`;
    }).join("") || `<div class="info-kecil" style="margin-top:8px">Tidak ada kelompok ambigu. Semua pasangan yang mungkin sudah tercocokkan otomatis atau dipasangkan manual.</div>`;

    const barisBuku = (kel.hanya_buku || []).map((x, i) => `<tr>
      <td>${i + 1}</td>
      <td>${esc(tgl(x.tanggal))}</td>
      <td>${esc(x.no_bukti || "-")}</td>
      <td>${esc(x.uraian || "-")}</td>
      <td><span class="lencana ${x.arah === "masuk" ? "hijau" : "biru"}">${rekonArah(x.arah)}</span></td>
      <td style="text-align:right;white-space:nowrap">${uang(x.nilai)}</td>
      <td>${rekonBadgeSelisih(x)}
        <div style="margin-top:4px"><button type="button" class="tbl kecil putih" onclick="bukaSetujuSelisih(${sesi.id}, 'hanya_buku', ${x.id})">${x.disetujui ? "Ubah persetujuan" : "Setujui selisih"}</button></div></td>
    </tr>`).join("") || `<tr><td colspan="7" class="kosong">Tidak ada transaksi buku yang tersisa di sisi bank.</td></tr>`;

    const barisMutasi = (kel.hanya_mutasi || []).map((x, i) => `<tr>
      <td>${i + 1}</td>
      <td>${esc(tgl(x.tanggal))}</td>
      <td>${esc(x.uraian || "-")}</td>
      <td><span class="lencana ${x.arah === "masuk" ? "hijau" : "biru"}">${rekonArah(x.arah)}</span></td>
      <td style="text-align:right;white-space:nowrap">${uang(x.nilai)}</td>
      <td>${rekonBadgeSelisih(x)}
        <div style="margin-top:4px"><button type="button" class="tbl kecil putih" onclick="bukaSetujuSelisih(${sesi.id}, 'hanya_mutasi', ${x.id})">${x.disetujui ? "Ubah persetujuan" : "Setujui selisih"}</button></div></td>
    </tr>`).join("") || `<tr><td colspan="6" class="kosong">Tidak ada baris mutasi yang tersisa.</td></tr>`;

    const bagian = (judul, sub, isi, jumlah) => `<div class="kartu" style="margin-top:14px">
      <div class="kepala"><div><h2>${esc(judul)} <span class="lencana abu">${esc(jumlah)}</span></h2>
        <div class="ket">${esc(sub)}</div></div></div>
      <div class="badan">${isi}</div></div>`;

    detail = `
      ${S.tahunTerkunci ? `<div class="peringatan warning" style="margin-top:14px">Tahun ${esc(sesi.tahun || S.tahun)} sudah ditutup. Hasil rekonsiliasi tetap dapat dibaca, tetapi penambahan pasangan dan persetujuan selisih akan ditolak sampai tahun dibuka kembali.</div>` : ""}
      <div class="kartu" style="margin-top:14px">
        <div class="kepala">
          <div><h2>Sesi #${sesi.id} — ${esc(sesi.nama_bank || "Bank")}</h2>
            <div class="ket">Berkas ${esc(sesi.nama_berkas || "-")} (${esc(String(sesi.format_berkas || "").toUpperCase())}) · periode ${esc(tgl(sesi.periode_dari))} s.d. ${esc(tgl(sesi.periode_sampai))}${sesi.catatan ? " · " + esc(sesi.catatan) : ""}</div></div>
          <div class="kanan"><button type="button" class="tbl kecil" onclick="cetakRekonsiliasi(${sesi.id})">Cetak sesi</button></div>
        </div>
        <div class="badan">
          <div class="grid k3" style="margin-bottom:4px">
            ${stat("Saldo awal mutasi", uang(ring.saldo_awal_mutasi || 0))}
            ${stat("Mutasi masuk (kredit)", uang(ring.total_mutasi_masuk || 0))}
            ${stat("Mutasi keluar (debit)", uang(ring.total_mutasi_keluar || 0))}
            ${stat("Saldo akhir mutasi", uang(ring.saldo_akhir_mutasi || 0))}
            ${stat("Arus masuk buku (bank)", uang(ring.total_buku_masuk || 0))}
            ${stat("Arus keluar buku (bank)", uang(ring.total_buku_keluar || 0))}
            ${stat("Saldo bank menurut buku", uang(ring.saldo_buku_bank ?? 0), `Per ${esc(tgl(sesi.periode_sampai))}`)}
            ${stat("Selisih saldo (buku − mutasi)", uang(ring.selisih_saldo ?? 0), "Saldo buku bank dikurangi saldo akhir mutasi", selisihTone)}
            ${stat("Jumlah baris mutasi", esc(ring.jumlah_baris ?? 0), `${esc(ring.jumlah_transaksi_bank ?? 0)} transaksi buku memengaruhi bank`)}
            ${stat("Cocok", esc(ring.jumlah_cocok ?? 0), `${esc(ring.jumlah_pasangan_manual ?? 0)} pasangan manual`)}
            ${stat("Ambigu", esc(ring.jumlah_ambigu ?? 0), "Perlu pencocokan manual")}
            ${stat("Hanya di buku", esc(ring.jumlah_hanya_buku ?? 0), `${esc(ring.jumlah_disetujui_buku ?? 0)} disetujui dengan alasan`)}
            ${stat("Hanya di mutasi", esc(ring.jumlah_hanya_mutasi ?? 0), `${esc(ring.jumlah_disetujui_mutasi ?? 0)} disetujui dengan alasan`)}
          </div>
          <p class="info-kecil" style="margin:12px 0 0">Arus bank buku dihitung dari nilai bersih transaksi yang memengaruhi bank, termasuk dampak PPh/PPN. Persetujuan selisih hanya dicatat sebagai keputusan; transaksi dan saldo buku tidak diubah.</p>
        </div>
      </div>
      ${bagian("Kelompok Ambigu", "Mutasi dan transaksi dengan tanggal, arah, dan nominal sama tetapi lebih dari satu kandidat. Pilih kandidat untuk memasangkan secara manual.", blokAmbigu, (kel.ambigu || []).length)}
      ${bagian("Cocok", "Pasangan mutasi bank dengan transaksi buku (otomatis atau manual).", `<div class="tabel-bungkus"><table class="tabel compact"><thead><tr><th>No.</th><th>Tgl Mutasi</th><th>Uraian Mutasi</th><th>Tgl Buku</th><th>No. Bukti</th><th>Uraian Buku</th><th>Arah</th><th>Nilai</th><th>Jenis</th></tr></thead><tbody>${barisCocok}</tbody></table></div>`, (kel.cocok || []).length)}
      ${bagian("Hanya di Buku", "Transaksi buku yang memengaruhi bank tetapi belum ada mutasi bank pasangannya.", `<div class="tabel-bungkus"><table class="tabel compact"><thead><tr><th>No.</th><th>Tanggal</th><th>No. Bukti</th><th>Uraian</th><th>Arah</th><th>Nilai</th><th>Persetujuan Selisih</th></tr></thead><tbody>${barisBuku}</tbody></table></div>`, (kel.hanya_buku || []).length)}
      ${bagian("Hanya di Mutasi Bank", "Baris mutasi bank yang belum memiliki transaksi buku pasangannya.", `<div class="tabel-bungkus"><table class="tabel compact"><thead><tr><th>No.</th><th>Tanggal</th><th>Uraian Mutasi</th><th>Arah</th><th>Nilai</th><th>Persetujuan Selisih</th></tr></thead><tbody>${barisMutasi}</tbody></table></div>`, (kel.hanya_mutasi || []).length)}`;
  }

  el("isi").innerHTML = `
    <div class="kartu lap-parameter">
      <div class="kepala">
        <div><h2>Rekonsiliasi Mutasi Bank</h2>
          <div class="ket">Bandingkan arus bank buku dengan mutasi bank hasil impor CSV/XLSX. Tahun kerja: <b>${esc(S.tahun)}</b>.</div></div>
        <div class="kanan">
          <button type="button" class="tbl" onclick="bukaImporRekonsiliasi()">Impor Mutasi Bank</button>
          <button type="button" class="tbl putih" onclick="cetakRekonsiliasi()">Cetak Rekap</button>
        </div>
      </div>
      <div class="badan">
        <div class="tabel-bungkus">
          <table class="tabel compact">
            <thead><tr><th>No.</th><th>Bank / Berkas</th><th>Periode Mutasi</th><th>Baris</th><th>Pasangan</th><th>Selisih</th><th>Aksi</th></tr></thead>
            <tbody>${barisSesi || `<tr><td colspan="7" class="kosong">Belum ada sesi rekonsiliasi untuk tahun ${esc(S.tahun)}. Klik <b>Impor Mutasi Bank</b> untuk memulai.</td></tr>`}</tbody>
          </table>
        </div>
        <p class="info-kecil" style="margin:8px 0 0">Berkas mentah bank tidak disimpan. Aplikasi hanya menyimpan baris mutasi, pemetaan kolom, pasangan, dan persetujuan selisih. Rekonsiliasi tidak mengubah transaksi maupun saldo buku.</p>
      </div>
    </div>
    ${detail}`;
}

function bukaPasanganManual(sesiId, barisId, trxId) {
  const kel = (S.rekonData && S.rekonData.kelompok) || {};
  const item = (kel.ambigu || []).find((x) => Number(x.baris_id) === Number(barisId)) || {};
  const kand = (item.kandidat || []).find((k) => Number(k.id) === Number(trxId)) || {};
  const isi = `
    <p class="info-kecil" style="margin-top:0">Pasangan manual akan dicatat pada sesi ini. Satu mutasi hanya dapat dipasangkan dengan satu transaksi dan sebaliknya.</p>
    <div class="form-grid">
      <div class="lapangan"><span class="label-lapangan">Mutasi bank</span>
        <div><b>#${esc(barisId)}</b> · ${esc(tgl(item.tanggal))} · ${rekonArah(item.arah)} ${rp(item.nilai || 0)}</div>
        <div class="info-kecil">${esc(item.uraian || "(tanpa uraian)")}</div></div>
      <div class="lapangan"><span class="label-lapangan">Transaksi buku</span>
        <div><b>${esc(kand.no_bukti || ("#" + trxId))}</b> · ${esc(tgl(kand.tanggal))} · ${rekonArah(kand.arah)} ${rp(kand.nilai || 0)}</div>
        <div class="info-kecil">${esc(kand.uraian || "(tanpa uraian)")}</div></div>
      <label class="lapangan penuh"><span>Catatan (opsional)</span>
        <input type="text" id="rekon-catatan-pasangan" maxlength="500" placeholder="mis. tanggal buku berbeda satu hari"></label>
    </div>`;
  bukaModal("Pasangkan Manual Mutasi & Transaksi", isi, {
    teks: "Pasangkan",
    proses: "Memasangkan…",
    simpan: async () => await api("/rekonsiliasi/pasangan", {
      method: "POST",
      body: JSON.stringify({
        sesi_id: sesiId, baris_id: barisId, transaksi_id: trxId,
        catatan: (el("rekon-catatan-pasangan") ? el("rekon-catatan-pasangan").value : "").trim(),
      }),
    }),
    sukses: async () => {
      tutupModal();
      toast("Pasangan manual dicatat.");
      S.rekonId = sesiId;
      await viewRekonsiliasi();
    },
  });
}

function bukaSetujuSelisih(sesiId, jenis, refId) {
  const kel = (S.rekonData && S.rekonData.kelompok) || {};
  const daftar = jenis === "hanya_buku" ? (kel.hanya_buku || []) : (kel.hanya_mutasi || []);
  const item = daftar.find((x) => Number(x.id) === Number(refId)) || {};
  const judul = jenis === "hanya_buku" ? "Transaksi Hanya di Buku" : "Mutasi Hanya di Bank";
  const isi = `
    <p class="info-kecil" style="margin-top:0">Persetujuan ini hanya mencatat alasan selisih. <b>Transaksi dan saldo buku tidak diubah.</b></p>
    <div class="kartu" style="margin-bottom:12px"><div class="badan">
      <div><b>${esc(judul)}</b></div>
      <div>${esc(tgl(item.tanggal))} · ${rekonArah(item.arah)} ${rp(item.nilai || 0)}</div>
      <div class="info-kecil">${esc(item.uraian || "-")}${item.no_bukti ? " · " + esc(item.no_bukti) : ""}</div>
    </div></div>
    <label class="lapangan"><span>Alasan persetujuan (wajib) <i class="wajib">*</i></span>
      <textarea id="rekon-alasan" maxlength="1000" placeholder="mis. belum tercatat di mutasi bank, beda waktu pencatatan, atau tagihan bank…">${esc(item.alasan || "")}</textarea></label>`;
  bukaModal("Setujui Selisih — " + judul, isi, {
    teks: item.disetujui ? "Ubah Persetujuan" : "Setujui Selisih",
    proses: "Menyimpan…",
    simpan: async () => {
      const alasan = (el("rekon-alasan") ? el("rekon-alasan").value : "").trim();
      if (!alasan) throw new Error("Alasan persetujuan selisih wajib diisi.");
      return await api("/rekonsiliasi/selisih", {
        method: "POST",
        body: JSON.stringify({ sesi_id: sesiId, jenis, referensi_id: refId, alasan }),
      });
    },
    sukses: async () => {
      tutupModal();
      toast("Persetujuan selisih disimpan.");
      S.rekonId = sesiId;
      await viewRekonsiliasi();
    },
  });
}

function rekonOpsiKolom(kolom, saran) {
  let html = `<option value="" ${saran === null || saran === undefined || saran === "" ? "selected" : ""}>— pilih kolom —</option>`;
  (kolom || []).forEach((nama, i) => {
    html += `<option value="${i}" ${saran !== null && saran !== undefined && saran !== "" && Number(saran) === i ? "selected" : ""}>${esc(nama)} (kolom ${i + 1})</option>`;
  });
  return html;
}

function rekonTampilPratinjau() {
  const box = el("rekon-pratinjau");
  if (!box || !rekonImpor || !rekonImpor.preview) return;
  const p = rekonImpor.preview;
  const map = p.pemetaan || p.pemetaan_saran || {};
  const kolom = p.kolom || [];
  box.innerHTML = `
    <div class="kartu"><div class="kepala"><div><h2>Pratinjau Berkas</h2>
      <div class="ket">${esc(p.nama_berkas || "")} · ${esc(String(p.format_berkas || "").toUpperCase())}${p.lembar ? " · lembar " + esc(p.lembar) : ""} · ${esc(p.jumlah_baris_raw ?? 0)} baris data</div></div></div>
      <div class="badan">
        <div class="form-grid">
          <label class="lapangan"><span>Kolom tanggal <i class="wajib">*</i></span>
            <select id="rekon-map-tanggal">${rekonOpsiKolom(kolom, map.tanggal)}</select></label>
          <label class="lapangan"><span>Kolom uraian/deskripsi (opsional)</span>
            <select id="rekon-map-deskripsi">${rekonOpsiKolom(kolom, map.deskripsi)}</select></label>
          <label class="lapangan"><span>Kolom debit / uang keluar (opsional)</span>
            <select id="rekon-map-debit">${rekonOpsiKolom(kolom, map.debit)}</select></label>
          <label class="lapangan"><span>Kolom kredit / uang masuk (opsional)</span>
            <select id="rekon-map-kredit">${rekonOpsiKolom(kolom, map.kredit)}</select></label>
        </div>
        <p class="info-kecil" style="margin:8px 0 0">Header terdeteksi di baris ke-${esc((Number(p.baris_header) || 0) + 1)}. Minimal satu kolom debit atau kredit harus dipetakan.</p>
        ${(p.errors && p.errors.length) ? `<div class="peringatan error" style="margin-top:10px">${p.errors.map((x) => esc(x)).join("<br>")}</div>` : ""}
        <div class="tabel-bungkus" style="margin-top:10px">
          <table class="tabel compact">
            <thead><tr>${kolom.map((c, i) => `<th>${i + 1}. ${esc(c)}</th>`).join("")}</tr></thead>
            <tbody>${(p.contoh || []).map((row) => `<tr>${kolom.map((_, i) => `<td>${esc(row[i] ?? "")}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${kolom.length || 1}" class="kosong">Tidak ada contoh baris data.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
    </div>`;
}

async function rekonPilihBerkas(input) {
  const f = input && input.files && input.files[0];
  if (!f) return;
  const nama = f.name || "";
  if (!/\.(csv|xlsx)$/i.test(nama)) {
    toast("Format berkas harus CSV (.csv) atau Excel (.xlsx). Berkas .xls/.xlsm bermakro tidak didukung.", true);
    input.value = "";
    return;
  }
  if (f.size > 18 * 1024 * 1024) {
    toast("Berkas terlalu besar (maks. 18 MB).", true);
    input.value = "";
    return;
  }
  try {
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error("Gagal membaca berkas."));
      reader.readAsDataURL(f);
    });
    rekonImpor = { nama, data, preview: null };
    const p = await api("/rekonsiliasi/pratinjau", {
      method: "POST",
      body: JSON.stringify({ nama_berkas: nama, data, tahun: Number(S.tahun) || null }),
    });
    if (!rekonImpor) return;
    rekonImpor.preview = p;
    rekonTampilPratinjau();
  } catch (e) {
    rekonImpor = null;
    toast(e.message || "Berkas tidak dapat dibaca.", true);
    if (el("rekon-pratinjau")) el("rekon-pratinjau").innerHTML = "";
  }
}

function bukaImporRekonsiliasi() {
  rekonImpor = null;
  const isi = `
    <p class="info-kecil" style="margin-top:0">Unggah berkas mutasi bank berformat CSV atau XLSX. Berkas hanya dibaca untuk pratinjau;
      <b>berkas mentah tidak disimpan</b> di database — hanya baris mutasi, pemetaan kolom, pasangan, dan persetujuan selisih.
      Berkas bermakro (.xls/.xlsm) ditolak dan formula tidak dieksekusi.</p>
    <div class="form-grid">
      <label class="lapangan penuh"><span>Berkas mutasi CSV/XLSX <i class="wajib">*</i></span>
        <input type="file" id="rekon-file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onchange="rekonPilihBerkas(this)">
        <small class="info-kecil">Maksimal 18 MB. Tahun sesi: ${esc(S.tahun)}.</small></label>
      <label class="lapangan"><span>Nama bank / rekening</span>
        <input type="text" id="rekon-bank" maxlength="120" placeholder="mis. BSI — Rekening BOS"></label>
      <label class="lapangan"><span>Saldo awal mutasi (Rp)</span>
        <input type="number" id="rekon-saldo-awal" min="0" step="1" value="0"></label>
      <label class="lapangan penuh"><span>Catatan</span>
        <input type="text" id="rekon-catatan" maxlength="1000" placeholder="Opsional"></label>
    </div>
    <div id="rekon-pratinjau" style="margin-top:14px"></div>`;
  bukaModal("Impor Mutasi Bank", isi, {
    lebar: true,
    teks: "Simpan Rekonsiliasi",
    proses: "Memvalidasi & menyimpan…",
    simpan: async () => {
      if (!rekonImpor || !rekonImpor.preview || !rekonImpor.data) {
        throw new Error("Pilih berkas CSV/XLSX dan tunggu pratinjau selesai.");
      }
      const ambil = (id) => {
        const node = el(id);
        if (!node || node.value === "") return null;
        const n = Number(node.value);
        return Number.isNaN(n) ? null : n;
      };
      const pemetaan = {
        tanggal: ambil("rekon-map-tanggal"),
        deskripsi: ambil("rekon-map-deskripsi"),
        debit: ambil("rekon-map-debit"),
        kredit: ambil("rekon-map-kredit"),
      };
      if (pemetaan.tanggal === null) throw new Error("Kolom tanggal wajib dipetakan.");
      if (pemetaan.debit === null && pemetaan.kredit === null) throw new Error("Minimal kolom debit atau kredit wajib dipetakan.");
      if (pemetaan.debit !== null && pemetaan.debit === pemetaan.kredit) throw new Error("Kolom debit dan kredit tidak boleh sama.");
      return await api("/rekonsiliasi", {
        method: "POST",
        body: JSON.stringify({
          nama_berkas: rekonImpor.nama,
          data: rekonImpor.data,
          pemetaan,
          baris_header: rekonImpor.preview.baris_header,
          tahun: Number(S.tahun) || null,
          saldo_awal_mutasi: Number(el("rekon-saldo-awal") ? el("rekon-saldo-awal").value : 0) || 0,
          nama_bank: (el("rekon-bank") ? el("rekon-bank").value : "").trim(),
          catatan: (el("rekon-catatan") ? el("rekon-catatan").value : "").trim(),
        }),
      });
    },
    sukses: async (hasil) => {
      tutupModal();
      rekonImpor = null;
      if (hasil && hasil.id) S.rekonId = hasil.id;
      const cocok = (hasil && hasil.ringkasan && hasil.ringkasan.jumlah_cocok) || 0;
      toast(`Rekonsiliasi tersimpan. ${cocok} pasangan cocok otomatis.`);
      await viewRekonsiliasi();
    },
  });
}

function unduhBlob(blob, nama) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nama;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

/* Unduh berkas dari API yang mewajibkan header X-BOS-API. */
async function unduhBerkasApi(jalur, namaCadangan) {
  const r = await fetch("/api" + jalur, { headers: { "X-BOS-API": "1" } });
  if (!r.ok) {
    let pesan = `Kesalahan ${r.status}`;
    try {
      const d = await r.json();
      if (d.error) pesan = d.error;
    } catch (e) { /* jawaban bukan JSON */ }
    throw new Error(pesan);
  }
  const cd = r.headers.get("Content-Disposition") || "";
  const cocok = /filename="([^"]+)"/.exec(cd);
  unduhBlob(await r.blob(), cocok ? cocok[1] : (namaCadangan || "unduhan"));
}

async function eksporExcel() {
  toast("Menyiapkan berkas Excel…");
  try {
    await unduhBerkasApi("/ekspor?tahun=" + encodeURIComponent(S.tahun));
    toast("Berkas Excel diunduh.");
  } catch (e) { toast(e.message, true); }
}

/* ---------------------------------------------------------- tahap/sumber -- */
async function viewTahap() {
  const barisTahap = S.tahap.map((t) => `
    <tr>
      <td><input type="text" class="th-nama" data-id="${t.id}" value="${esc(t.nama)}"></td>
      <td style="width:90px"><input type="number" class="th-urut" data-id="${t.id}" value="${t.urut}"></td>
      <td><input type="text" class="th-ket" data-id="${t.id}" value="${esc(t.ket || "")}"></td>
      <td class="c k aksi-sel" style="width:150px">
        <div class="aksi-baris">
          <button type="button" class="tautan aksi-teks" onclick="simpanTahap(${t.id})">Simpan</button>
          <button type="button" class="tautan hapus ikon-saja" title="Hapus tahap" aria-label="Hapus tahap" onclick="hapusTahap(${t.id})">${ikon("sampah")}</button>
        </div>
      </td>
    </tr>`).join("");
  const barisSumber = S.sumber.map((s) => `
    <tr>
      <td><input type="text" class="su-nama" data-id="${s.id}" value="${esc(s.nama)}"></td>
      <td style="width:90px"><input type="number" class="su-urut" data-id="${s.id}" value="${s.urut}"></td>
      <td class="c k aksi-sel" style="width:150px">
        <div class="aksi-baris">
          <button type="button" class="tautan aksi-teks" onclick="simpanSumber(${s.id})">Simpan</button>
          <button type="button" class="tautan hapus ikon-saja" title="Hapus sumber" aria-label="Hapus sumber" onclick="hapusSumber(${s.id})">${ikon("sampah")}</button>
        </div>
      </td>
    </tr>`).join("");

  el("isi").innerHTML = `
    <div class="grid k2">
      <div class="kartu">
        <div class="kepala"><h2>Tahap Penyaluran</h2>
          <div class="kanan"><button class="tbl kecil" onclick="tambahTahap()">+ Tahap</button></div></div>
        <div class="badan">
          <div class="info-kecil" style="margin-bottom:10px">Jumlah tahap bebas — tambahkan bila dana
            cair lebih dari 3 kali. Pagu tiap tahap diatur di menu Anggaran.</div>
          <div class="tabel-bungkus tahap-tabel"><table class="tabel compact">
            <thead><tr><th>Nama</th><th>Urut</th><th>Keterangan</th><th>Aksi</th></tr></thead>
            <tbody>${barisTahap || `<tr><td colspan="4" class="kosong">Belum ada tahap.</td></tr>`}</tbody>
          </table></div>
        </div>
      </div>
      <div class="kartu">
        <div class="kepala"><h2>Sumber Dana</h2>
          <div class="kanan"><button class="tbl kecil" onclick="tambahSumber()">+ Sumber</button></div></div>
        <div class="badan">
          <div class="info-kecil" style="margin-bottom:10px">Biasanya cukup “BOS Pusat”. Tambahkan
            bila ada sumber lain (BOS Daerah, BOP, dsb.).</div>
          <div class="tabel-bungkus tahap-tabel"><table class="tabel compact">
            <thead><tr><th>Nama</th><th>Urut</th><th>Aksi</th></tr></thead>
            <tbody>${barisSumber || `<tr><td colspan="3" class="kosong">Belum ada sumber.</td></tr>`}</tbody>
          </table></div>
        </div>
      </div>
    </div>`;
}

function tambahTahap() {
  bukaModal("Tambah Tahap", `
    <label class="lapangan"><span>Nama tahap</span><input type="text" id="th-baru" value="Tahap ${S.tahap.length + 1}"></label>
    <label class="lapangan" style="margin-top:12px"><span>Keterangan</span><input type="text" id="th-baru-ket"></label>`, {
    teks: "Tambah",
    simpan: async () => {
      await api("/tahap", { method: "POST", body: JSON.stringify({ nama: el("th-baru").value.trim(), ket: el("th-baru-ket").value.trim() }) });
      await boot(); toast("Tahap ditambahkan.");
    },
  });
}

async function simpanTahap(id) {
  const nama = document.querySelector(`.th-nama[data-id="${id}"]`).value.trim();
  const urut = document.querySelector(`.th-urut[data-id="${id}"]`).value;
  const ket = document.querySelector(`.th-ket[data-id="${id}"]`).value.trim();
  try {
    await api("/tahap", { method: "PUT", body: JSON.stringify({ id, nama, urut, ket }) });
    await boot(); toast("Tahap disimpan."); await viewTahap();
  } catch (e) { toast(e.message, true); }
}

async function hapusTahap(id) {
  if (!confirm("Hapus tahap ini? Pagu tahap ikut terhapus.")) return;
  try { await api("/tahap?id=" + id, { method: "DELETE" }); await boot(); await viewTahap(); toast("Tahap dihapus."); }
  catch (e) { toast(e.message, true); }
}

function tambahSumber() {
  bukaModal("Tambah Sumber Dana", `
    <label class="lapangan"><span>Nama sumber</span><input type="text" id="su-baru" value="BOS Pusat"></label>`, {
    teks: "Tambah",
    simpan: async () => {
      await api("/sumber", { method: "POST", body: JSON.stringify({ nama: el("su-baru").value.trim() }) });
      await boot(); toast("Sumber dana ditambahkan.");
    },
  });
}

async function simpanSumber(id) {
  const nama = document.querySelector(`.su-nama[data-id="${id}"]`).value.trim();
  const urut = document.querySelector(`.su-urut[data-id="${id}"]`).value;
  try { await api("/sumber", { method: "PUT", body: JSON.stringify({ id, nama, urut }) });
    await boot(); toast("Sumber dana disimpan."); await viewTahap(); }
  catch (e) { toast(e.message, true); }
}

async function hapusSumber(id) {
  if (!confirm("Hapus sumber dana ini? Pagu sumber ikut terhapus.")) return;
  try { await api("/sumber?id=" + id, { method: "DELETE" }); await boot(); await viewTahap(); }
  catch (e) { toast(e.message, true); }
}

/* --------------------------------------------------------------- lembaga -- */
async function viewLembaga() {
  const l = S.lembaga;
  const f = (id, label, nilai, lebar = "") => `
    <label class="lapangan ${lebar}"><span>${label}</span>
      <input type="text" id="l-${id}" value="${esc(nilai || "")}"></label>`;
  const aktif = Math.max(0, Math.min(2, Number(S.lembagaTab) || 0));
  const tab = (i, label) => `
    <button type="button" class="hal-tab-btn" onclick="pilihLembagaTab(${i})"
      aria-selected="${aktif === i}">${label}</button>`;
  el("isi").innerHTML = `
    <div class="kartu">
      <div class="kepala"><h2>Identitas Lembaga</h2>
        <div class="kanan"><button class="tbl kecil" onclick="simpanLembaga()"
          title="Menyimpan semua field dari ketiga langkah">Simpan semua</button></div></div>
      <div class="badan">
        <div class="hal-tab" role="tablist">
          ${tab(0, "1. Identitas Lembaga")}
          ${tab(1, "2. Data Rekening &amp; LPJ")}
          ${tab(2, "3. Verifikator &amp; Pengawas")}
        </div>

        <div class="hal-panel" data-panel="0">
          <div class="grid k2" style="margin-top:16px; gap:20px">
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Profil Lembaga</div>
              <div class="form-grid">
                ${f("nama", "Nama Lembaga", l.nama, "penuh")}
                ${f("npsn", "NPSN", l.npsn)}
                ${f("nsm", "NSM", l.nsm)}
                ${f("jenjang", "Jenjang", l.jenjang)}
                ${f("tahun", "Tahun Anggaran", l.tahun)}
                ${f("npwp", "NPWP Lembaga", l.npwp)}
                ${f("kop", "Teks Kop Surat", l.kop, "penuh")}
              </div>
            </div>
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Alamat & Kontak</div>
              <div class="form-grid">
                ${f("alamat", "Alamat Jalan", l.alamat, "penuh")}
                ${f("desa", "Desa / Kelurahan", l.desa)}
                ${f("kecamatan", "Kecamatan", l.kecamatan)}
                ${f("kabupaten", "Kabupaten / Kota", l.kabupaten)}
                ${f("provinsi", "Provinsi", l.provinsi)}
                ${f("telepon", "No. Telepon", l.telepon)}
                ${f("email", "Alamat Email", l.email)}
                ${f("website", "Website Lembaga", l.website)}
              </div>
            </div>
          </div>
          
          <div class="grid k2" style="margin-top:16px; gap:20px">
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Penandatangan Utama</div>
              <div class="form-grid">
                ${f("kepala", "Nama Kepala", l.kepala)}
                ${f("nip_kepala", "NIP Kepala", l.nip_kepala)}
                ${f("bendahara", "Nama Bendahara", l.bendahara)}
                ${f("nip_bendahara", "NIP Bendahara", l.nip_bendahara)}
                ${f("tempat", "Tempat Tanda Tangan", l.tempat, "penuh")}
              </div>
            </div>
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Logo Lembaga</div>
              <div class="form-grid">
                <label class="lapangan penuh"><span>Pilih File Logo (PNG/JPG)</span>
                  <div class="dua">
                    <input type="file" id="l-logo-file" accept="image/png,image/jpeg,image/webp">
                    <button type="button" class="tautan hapus ikon-saja" title="Hapus logo" aria-label="Hapus logo" onclick="hapusLogo()">${ikon("sampah")}</button>
                  </div>
                  <div id="l-logo-pratinjau" style="text-align:center; margin-top:12px; border:1px dashed var(--garis); padding:10px; border-radius:8px">
                    ${l.logo ? `<img src="${esc(l.logo)}" style="max-height:80px">` : `<span class="redup">Belum ada logo</span>`}
                  </div>
                  <input type="hidden" id="l-logo" value="${esc(l.logo || "")}">
                </label>
              </div>
            </div>
          </div>
        </div>

        <div class="hal-panel" data-panel="1">
          <div class="grid k2" style="margin-top:16px; gap:20px">
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Data Yayasan & Komite</div>
              <div class="form-grid">
                ${f("yayasan", "Nama Yayasan", l.yayasan, "penuh")}
                ${f("ketua_yayasan", "Nama Ketua Yayasan", l.ketua_yayasan)}
                ${f("ketua_komite", "Nama Ketua Komite", l.ketua_komite)}
              </div>
            </div>
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Rekening Bank</div>
              <div class="form-grid">
                ${f("bank", "Nama Bank", l.bank)}
                ${f("no_rekening", "Nomor Rekening", l.no_rekening)}
                ${f("nama_rekening", "Atas Nama Rekening", l.nama_rekening, "penuh")}
              </div>
            </div>
          </div>

          <div class="kartu" style="margin-top:16px; padding:16px">
            <div class="judul-bagian" style="margin-top:0">Administrasi Kemenag / Satker</div>
            <div class="form-grid">
              ${f("satker", "Nama Satker", l.satker)}
              ${f("ppk", "Nama PPK", l.ppk)}
              ${f("no_penerimaan", "No. Bukti Penerimaan", l.no_penerimaan)}
              ${f("no_sppb", "No. Perjanjian / SPPB", l.no_sppb)}
              ${f("no_surat_pengantar", "No. Surat Pengantar", l.no_surat_pengantar)}
            </div>
          </div>
        </div>

        <div class="hal-panel" data-panel="2">
          <div class="grid k2" style="margin-top:16px; gap:20px">
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Pengawas</div>
              <div class="form-grid">
                ${f("pengawas", "Nama Pengawas", l.pengawas)}
                ${f("nip_pengawas", "NIP Pengawas", l.nip_pengawas)}
              </div>
            </div>
            <div class="kartu" style="padding:16px">
              <div class="judul-bagian" style="margin-top:0">Verifikator</div>
              <div class="form-grid">
                ${f("verifikator1", "Verifikator I", l.verifikator1)}
                ${f("nip_verifikator1", "NIP Verifikator I", l.nip_verifikator1)}
                ${f("verifikator2", "Verifikator II", l.verifikator2)}
                ${f("nip_verifikator2", "NIP Verifikator II", l.nip_verifikator2)}
              </div>
            </div>
          </div>
        </div>

        <div class="hal-navi">
          <button type="button" class="tbl putih kecil" id="lembaga-prev"
            onclick="geserLembaga(-1)">← Sebelumnya</button>
          <span class="info-kecil" id="lembaga-langkah"></span>
          <button type="button" class="tbl kecil" id="lembaga-next"
            onclick="geserLembaga(1)">Berikutnya →</button>
        </div>
        <div class="info-kecil" style="margin-top:12px">Data ini dipakai pada kop surat
          (cover LPJ, SPTB, LPJ, surat pengantar) dan pada identitas laporan lainnya.
          “Kota / Kecamatan” dipakai pada blok tanda tangan semua laporan.
          Tombol <b>Simpan semua</b> menyimpan field dari ketiga langkah sekaligus.</div>
      </div>
    </div>`;

  const logoFile = el("l-logo-file");
  if (logoFile) {
    logoFile.addEventListener("change", () => {
      const f = logoFile.files && logoFile.files[0];
      if (f) bacaLogo(f);
    });
  }
  pilihLembagaTab(aktif);
}

function pilihLembagaTab(i) {
  S.lembagaTab = Math.max(0, Math.min(2, Number(i) || 0));
  document.querySelectorAll(".hal-tab-btn").forEach((b, idx) => {
    const aktif = idx === S.lembagaTab;
    b.classList.toggle("aktif", aktif);
    b.setAttribute("aria-selected", aktif ? "true" : "false");
  });
  document.querySelectorAll(".hal-panel").forEach((p, idx) => {
    p.classList.toggle("aktif", idx === S.lembagaTab);
  });
  const prev = el("lembaga-prev");
  const next = el("lembaga-next");
  const langkah = el("lembaga-langkah");
  if (prev) prev.disabled = S.lembagaTab === 0;
  if (next) next.disabled = S.lembagaTab === 2;
  if (langkah) langkah.textContent = `Langkah ${S.lembagaTab + 1} dari 3`;
}

function geserLembaga(arah) {
  pilihLembagaTab((S.lembagaTab || 0) + arah);
}

function bacaLogo(file) {
  const pembaca = new FileReader();
  pembaca.onload = () => {
    const img = new Image();
    img.onload = () => {
      const maks = 320;
      const skala = Math.min(1, maks / Math.max(img.width || 1, img.height || 1));
      const kanvas = document.createElement("canvas");
      kanvas.width = Math.max(1, Math.round(img.width * skala));
      kanvas.height = Math.max(1, Math.round(img.height * skala));
      kanvas.getContext("2d").drawImage(img, 0, 0, kanvas.width, kanvas.height);
      const data = kanvas.toDataURL("image/png");
      el("l-logo").value = data;
      const p = el("l-logo-pratinjau");
      if (p) p.innerHTML = `<img src="${data}" alt="Logo" style="max-height:70px;margin-top:8px">`;
    };
    img.src = pembaca.result;
  };
  pembaca.readAsDataURL(file);
}

function hapusLogo() {
  if (el("l-logo")) el("l-logo").value = "";
  if (el("l-logo-pratinjau")) el("l-logo-pratinjau").innerHTML = "";
  if (el("l-logo-file")) el("l-logo-file").value = "";
}

async function simpanLembaga() {
  const kolom = ["nama", "jenjang", "npsn", "nsm", "alamat", "desa", "kecamatan",
    "kabupaten", "provinsi", "telepon", "email", "website", "npwp", "bank",
    "no_rekening", "nama_rekening", "kepala", "nip_kepala", "bendahara",
    "nip_bendahara", "yayasan", "ketua_yayasan", "ketua_komite", "pengawas",
    "nip_pengawas", "verifikator1", "nip_verifikator1", "verifikator2",
    "nip_verifikator2", "satker", "ppk", "no_penerimaan", "no_sppb",
    "no_surat_pengantar", "tahun", "kop", "logo", "tempat"];
  const d = {};
  kolom.forEach((k) => { d[k] = el("l-" + k).value.trim(); });
  d.tahun = Number(d.tahun) || new Date().getFullYear();
  if (!d.nama) {
    toast("Nama Lembaga wajib diisi.", true);
    return;
  }
  try {
    await api("/lembaga", { method: "PUT", body: JSON.stringify(d) });
    await boot(); toast("Identitas lembaga disimpan."); await viewLembaga();
  } catch (e) { toast(e.message, true); }
}

/* ------------------------------------------------------------------ data -- */
function ukuranBerkas(n) {
  n = Number(n) || 0;
  if (n < 1024) return n + " B";
  if (n < 1024 * 1024) return Math.round(n / 1024) + " KB";
  return (n / (1024 * 1024)).toFixed(1) + " MB";
}

// --- fungsi tukar tab Data & Cadangan ---
function pilihDataTab(nama) {
  S.dataTab = nama;
  document.querySelectorAll("[data-dtab]").forEach(b => {
    const aktif = b.dataset.dtab === nama;
    b.classList.toggle("aktif", aktif);
    b.setAttribute("aria-selected", aktif ? "true" : "false");
  });
  document.querySelectorAll("[data-dpanel]").forEach(p => {
    p.classList.toggle("aktif", p.dataset.dpanel === nama);
  });
}

async function viewData() {
  let log = [];
  let cadangan = [];
  let folder = "data/backup";
  let folderTerjadwal = "data/backup/terjadwal";
  let terakhirUnduh = null;
  let intervalHari = 3;
  let batasTerjadwal = 10;
  let jumlahTerjadwal = 0;
  try {
    const [l, b] = await Promise.all([api("/log"), api("/backup")]);
    log = l;
    cadangan = b.daftar || [];
    folder = b.folder || folder;
    folderTerjadwal = b.folder_terjadwal || folderTerjadwal;
    terakhirUnduh = b.terakhir_unduh || null;
    intervalHari = Number(b.interval_hari) || intervalHari;
    batasTerjadwal = Number(b.batas_terjadwal) || batasTerjadwal;
    jumlahTerjadwal = Number(b.jumlah_terjadwal);
    if (!Number.isFinite(jumlahTerjadwal)) {
      jumlahTerjadwal = cadangan.filter((x) => x.terjadwal).length;
    }
  } catch (e) { toast(e.message, true); }

  const tab = S.dataTab || "cadangan";

  let unduhPerlu = !terakhirUnduh;
  if (terakhirUnduh) {
    const t = new Date(String(terakhirUnduh).replace(" ", "T")).getTime();
    unduhPerlu = !Number.isFinite(t) || (Date.now() - t) > 7 * 86400000;
  }
  const infoUnduh = terakhirUnduh
    ? `Cadangan terakhir diunduh keluar aplikasi: <b>${esc(terakhirUnduh)}</b>.`
    : "Cadangan belum pernah diunduh keluar aplikasi.";

  const barisCadangan = cadangan.map((b) => {
    const jenis = b.terjadwal ? "terjadwal"
      : (b.keamanan ? "sebelum pulih" : (b.otomatis ? "otomatis" : "manual"));
    const warna = b.terjadwal ? "biru"
      : (b.keamanan ? "merah" : (b.otomatis ? "abu" : "hijau"));
    const nilaiInti = b.integritas || "";
    const intiLabel = !nilaiInti ? "belum diperiksa"
      : (nilaiInti === "ok" ? "ok" : "gagal");
    const intiWarna = !nilaiInti ? "abu" : (nilaiInti === "ok" ? "hijau" : "merah");
    const intiJudul = nilaiInti && nilaiInti !== "ok"
      ? ` title="${esc(nilaiInti)}"` : "";
    const intiDiperiksa = b.diperiksa ? ` · ${esc(b.diperiksa)}` : "";
    return `<tr data-cari="${esc([b.waktu, jenis, b.berkas, intiLabel].filter(Boolean).join(" ").toLowerCase())}">
      <td class="k">${esc(b.waktu)}</td>
      <td><span class="lencana ${warna}">${jenis}</span> ${esc(b.berkas)}</td>
      <td class="n">${ukuranBerkas(b.ukuran)}</td>
      <td class="n"><span class="lencana ${intiWarna}"${intiJudul}>${intiLabel}</span><span class="info-kecil">${intiDiperiksa}</span></td>
      <td class="n"><button class="tbl putih kecil"
        onclick="periksaBackup('${esc(b.berkas)}')">Periksa</button>
        <button class="tbl putih kecil"
        onclick="unduhBackup('${esc(b.berkas)}')">Unduh</button>
        <button class="tbl putih kecil"
        onclick="pulihkanBackup('${esc(b.berkas)}')">Pulihkan</button></td>
    </tr>`;
  }).join("");

  const barisLog = log.map((x) => {
    const id = x.id || "";
    const diffClass = (x.objek || x.sebelum || x.sesudah) ? " diff" : "";
    const btnLihat = (x.objek || x.sebelum || x.sesudah)
      ? `<td class="n"><button class="tbl putih kecil" onclick="lihatDetailLog(${id})">Lihat</button></td>`
      : "";
    return `<tr class="tabel compact${diffClass}" data-cari="${esc([x.waktu, x.aksi, x.detail].filter(Boolean).join(" ").toLowerCase())}"><td class="k">${esc(x.waktu)}</td>
      <td><span class="lencana abu">${esc(x.aksi)}</span></td><td>${esc(x.detail || "")}</td>${btnLihat}</tr>`;
  }).join("");

  async function lihatDetailLog(id) {
    try {
      const d = await api("/log?id=" + id);
      const sebelum = d.sebelum ? JSON.parse(d.sebelum) : null;
      const sesudah = d.sesudah ? JSON.parse(d.sesudah) : null;
      const kunci = new Set();
      if (sebelum) Object.keys(sebelum).forEach(k => kunci.add(k));
      if (sesudah) Object.keys(sesudah).forEach(k => kunci.add(k));
      const baris = [...kunci].map(k => {
        const s = sebelum && k in sebelum ? String(sebelum[k]) : "—";
        const u = sesudah && k in sesudah ? String(sesudah[k]) : "—";
        const sama = s === u;
        return `<tr><td>${esc(k)}</td><td class="${sama ? 'sama' : 'beda'}">${esc(s)}</td><td class="${sama ? 'sama' : 'beda'}">${esc(u)}</td></tr>`;
      }).join("");
      const isi = `
        <table class="tabel compact diff">
          <thead><tr><th>Kunci</th><th style="width:220px">Sebelum</th><th style="width:220px">Sesudah</th></tr></thead>
          <tbody>${baris || `<tr><td colspan="3" class="kosong">Tidak ada detail perubahan.</td></tr>`}</tbody>
        </table>`;
      bukaModal("Perubahan " + esc(d.aksi), isi, { lebar: true });
    } catch (e) { toast(e.message, true); }
  }

  el("isi").innerHTML = `
    <div class="hal-tab" role="tablist">
      <button type="button" class="hal-tab-btn ${tab === 'cadangan' ? 'aktif' : ''}" data-dtab="cadangan" onclick="pilihDataTab('cadangan')" aria-selected="${tab === 'cadangan'}">Cadangan &amp; Pindah</button>
      <button type="button" class="hal-tab-btn ${tab === 'saldo' ? 'aktif' : ''}" data-dtab="saldo" onclick="pilihDataTab('saldo')" aria-selected="${tab === 'saldo'}">Saldo &amp; Tutup Tahun</button>
      <button type="button" class="hal-tab-btn ${tab === 'ekspor' ? 'aktif' : ''}" data-dtab="ekspor" onclick="pilihDataTab('ekspor')" aria-selected="${tab === 'ekspor'}">Ekspor &amp; Log</button>
    </div>

    <!-- Tab 1: Cadangan & Pindah -->
    <div id="tab-pane-cadangan" class="hal-panel ${tab === 'cadangan' ? 'aktif' : ''}" data-dpanel="cadangan" style="margin-top:12px">
      <div class="grid k21">
        <div class="kartu">
          <div class="kepala"><h2>Cadangan (backup)</h2>
            <div class="ket">${cadangan.length} berkas · ${jumlahTerjadwal} terjadwal</div></div>
          <div class="badan">
            <div class="info-kecil">Cadangan <b>otomatis</b> dibuat setiap ada perubahan. Folder: <code>${esc(folder)}</code>.</div>
            <div class="info-kecil" style="margin-top:10px;padding:10px;border-radius:8px;background:#f7faf8">
              <b>Snapshot terjadwal</b> dibuat paling cepat setiap
              <b>${esc(intervalHari)} hari</b> ke <code>${esc(folderTerjadwal)}</code>,
              disimpan maksimal <b>${esc(batasTerjadwal)}</b> snapshot.
              <div style="margin-top:8px;display:flex;gap:8px;align-items:end;flex-wrap:wrap">
                <label class="lapangan" style="max-width:130px"><span>Interval (hari)</span>
                  <input type="number" id="interval-backup-terjadwal" min="1" max="30" step="1" value="${esc(intervalHari)}"></label>
                <button class="tbl putih kecil" onclick="simpanIntervalBackup()">Simpan interval</button>
              </div>
              <div style="margin-top:6px">Cadangan lokal tidak menggantikan salinan di media lain. Unduh berkas penting secara manual.</div>
            </div>
            <div class="info-kecil" style="margin-top:10px;padding:10px;border-radius:8px;background:${unduhPerlu ? '#fff4e5' : '#f7faf8'}">
              ${infoUnduh}
              ${unduhPerlu ? "<br><b>Segera unduh cadangan ke flashdisk atau folder lain di luar komputer ini.</b>" : ""}
            </div>
            <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
              <button class="tbl" onclick="buatBackup()">Buat cadangan sekarang</button>
              <button class="tbl emas" onclick="unduhBackupTerbaru()">Unduh cadangan terbaru</button>
              <button class="tbl putih" onclick="viewData()">Muat ulang daftar</button>
            </div>
          </div>
          <div class="saring">
            <div class="cari">
              <label for="f-backup-cari">Cari cadangan</label>
              <input type="text" id="f-backup-cari" placeholder="Waktu, jenis, atau nama berkas…">
            </div>
            <div class="hasil-cari" id="hasil-backup" aria-live="polite"></div>
          </div>
          <div class="badan tanpa"><div class="tabel-bungkus">
            <table class="tabel compact" id="tabel-cadangan">
              <thead><tr><th style="width:160px">Waktu</th><th>Berkas</th>
                <th style="width:90px" class="n">Ukuran</th>
                <th style="width:170px" class="n">Integritas</th>
                <th style="width:230px"></th></tr></thead>
              <tbody>${barisCadangan || `<tr><td colspan="5" class="kosong">Belum ada cadangan.</td></tr>`}</tbody>
            </table>
          </div></div>
        </div>
        <div style="display:flex; flex-direction:column; gap:18px">
          <!-- Paket Pindah Komputer -->
          <div class="kartu">
            <div class="badan">
              <div class="nama b" style="font-size:16px;margin-bottom:6px">Paket Pindah Komputer</div>
              <div class="info-kecil">Buat cadangan terbaru lalu unduh sebagai paket untuk dipindah ke komputer baru.</div>
              <div style="margin-top:14px">
                <button class="tbl" onclick="buatPaketPindah()">Buat Paket Pindah</button>
              </div>
            </div>
          </div>
          <!-- Cek Kesehatan Data -->
          <div class="kartu">
            <div class="badan">
              <div class="nama b" style="font-size:16px;margin-bottom:6px">Diagnostik Data</div>
              <div class="info-kecil">Deteksi anomali database sebelum laporan resmi.</div>
              <div style="margin-top:14px">
                <button class="tbl putih" onclick="jalankanDiagnostik()">Jalankan Cek Kesehatan</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Tab 2: Saldo & Tutup Tahun -->
    <div id="tab-pane-saldo" class="hal-panel ${tab === 'saldo' ? 'aktif' : ''}" data-dpanel="saldo" style="margin-top:12px">
      <div class="grid k32">
        <div class="kartu">
          <div class="kepala"><h2>Saldo Awal Tahun ${S.tahun}</h2></div>
          <div class="badan">
            <div class="info-kecil">Saldo awal dipakai sebagai baris pertama BKU/BP dan sumber dana awal tahun ini.</div>
            <div style="margin-top:12px; display:flex; flex-direction:column; gap:12px">
              <label class="lapangan"><span>Saldo awal kas</span>
                <input type="number" id="sa-kas" min="0" step="1" value="${Number(S.saldoAwal?.kas) || 0}"></label>
              <label class="lapangan"><span>Saldo awal bank</span>
                <input type="number" id="sa-bank" min="0" step="1" value="${Number(S.saldoAwal?.bank) || 0}"></label>
              <label class="lapangan"><span>Catatan Saldo Awal</span>
                <input type="text" id="sa-catatan" value="${esc(S.saldoAwal?.catatan || "")}"></label>
            </div>
            <div style="margin-top:14px">
              <button class="tbl" onclick="simpanSaldoAwal()">Simpan saldo awal</button>
            </div>
          </div>
        </div>
        <div class="kartu">
          <div class="kepala"><h2>Tutup Tahun Anggaran</h2>
            <div class="ket">${S.tahunTerkunci ? "Terkunci" : "Terbuka"}</div></div>
          <div class="badan">
            <div class="info-kecil">Saldo akhir tahun ${S.tahun} akan otomatis dibawa menjadi saldo awal tahun berikutnya (${Number(S.tahun) + 1}), dan tahun ini akan dikunci.</div>
            <div class="info-kecil" style="margin-top:10px; padding:10px; background:#f7faf8; border-radius:8px">
              <b>Ringkasan ${S.tahun}:</b><br>
              · Kas: ${rp(S.ringkasan?.saldo_kas || 0)}<br>
              · Bank: ${rp(S.ringkasan?.saldo_bank || 0)}<br>
              · Total: ${rp((Number(S.ringkasan?.saldo_kas) || 0) + (Number(S.ringkasan?.saldo_bank) || 0))}
            </div>
            <div style="margin-top:14px">
              <button class="tbl emas" onclick="tutupTahun()">Tutup tahun ${S.tahun}</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Tab 3: Ekspor & Log -->
    <div id="tab-pane-ekspor" class="hal-panel ${tab === 'ekspor' ? 'aktif' : ''}" data-dpanel="ekspor" style="margin-top:12px">
      <div class="grid k12">
        <div class="kartu">
          <div class="kepala"><h2>Ekspor Data Excel</h2></div>
          <div class="badan">
            <div class="info-kecil">Unduh seluruh laporan, BKU, buku pembantu, dan transaksi tahun ${S.tahun} ke dalam satu file Excel (.xlsx).</div>
            <div style="margin-top:14px">
              <button class="tbl emas" onclick="eksporExcel()">Unduh Excel ${S.tahun}</button>
            </div>
          </div>
        </div>
        <div class="kartu">
          <div class="kepala"><h2>Riwayat Perubahan (Log)</h2><div class="ket">200 aktivitas terakhir</div></div>
          <div class="saring">
            <div class="cari">
              <label for="f-log-cari">Cari aktivitas</label>
              <input type="text" id="f-log-cari" placeholder="Waktu, aksi, atau detail…">
            </div>
            <div class="hasil-cari" id="hasil-log" aria-live="polite"></div>
          </div>
          <div class="badan tanpa"><div class="tabel-bungkus" style="max-height: 400px; overflow-y: auto">
            <table class="tabel compact" id="tabel-log">
              <thead><tr><th style="width:140px">Waktu</th><th style="width:100px">Aksi</th><th>Detail</th></tr></thead>
              <tbody>${barisLog || `<tr><td colspan="3" class="kosong">Belum ada aktivitas.</td></tr>`}</tbody>
            </table>
          </div></div>
        </div>
      </div>
    </div>
  `;
  pasangSaringTabel("f-backup-cari", "hasil-backup", "#tabel-cadangan", "cadangan");
  pasangSaringTabel("f-log-cari", "hasil-log", "#tabel-log", "aktivitas");
}

async function buatBackup() {
  try {
    const d = await api("/backup", { method: "POST" });
    if (d.integritas && d.integritas !== "ok") {
      toast("Cadangan dibuat, tetapi pemeriksaan integritas gagal: " + d.integritas, true);
    } else {
      toast("Cadangan dibuat: " + (d.berkas || "-").split(/[\\/]/).pop());
    }
    await viewData();
  } catch (e) { toast(e.message, true); }
}

async function simpanIntervalBackup() {
  const hari = Number(el("interval-backup-terjadwal")?.value);
  try {
    const d = await api("/backup/interval", {
      method: "POST",
      body: JSON.stringify({ hari }),
    });
    toast("Interval backup terjadwal disimpan: " + d.interval_hari + " hari.");
    await viewData();
  } catch (e) { toast(e.message, true); }
}

async function periksaBackup(nama) {
  try {
    const d = await api("/backup/periksa", {
      method: "POST",
      body: JSON.stringify({ berkas: nama }),
    });
    if (d.ok) toast("Integritas " + nama + ": ok.");
    else toast("Integritas " + nama + ": " + d.integritas, true);
    await viewData();
  } catch (e) { toast(e.message, true); }
}

async function unduhBackup(nama) {
  try {
    await unduhBerkasApi("/backup/unduh?nama=" + encodeURIComponent(nama), nama);
    toast("Cadangan diunduh: " + nama);
    await viewData();
  } catch (e) { toast(e.message, true); }
}

async function unduhBackupTerbaru() {
  try {
    const d = await api("/backup");
    const b = (d.daftar || [])[0];
    if (!b) throw new Error("Belum ada cadangan untuk diunduh.");
    await unduhBackup(b.berkas);
  } catch (e) { toast(e.message, true); }
}

async function jalankanDiagnostik() {
  try {
    const daftar = await api("/diagnostik");
    const pesan = daftar.map(d => `[${d.jenis}] ${d.pesan}`).join("\n");
    alert("Hasil Cek Kesehatan Data:\n\n" + pesan);
  } catch (e) { toast(e.message, true); }
}

/* ------------------------------------------------------ pembaruan aplikasi -- */
let PAKET_UPDATE = null;

function arrayBufferKeBase64(buf) {
  const bytes = new Uint8Array(buf);
  const potong = 0x8000;
  let biner = "";
  for (let i = 0; i < bytes.length; i += potong) {
    biner += String.fromCharCode.apply(null, bytes.subarray(i, i + potong));
  }
  return btoa(biner);
}

async function viewPembaruan() {
  let d = null;
  try {
    d = await api("/update");
  } catch (e) { toast(e.message, true); }
  d = d || { versi: "?", skema: "?", riwayat: [] };
  const riwayat = d.riwayat || [];
  const terakhir = riwayat[0];
  const baris = riwayat.map((r) => {
    const warna = r.status === "berhasil" ? "hijau"
      : (r.status === "rollback" || r.status === "gagal" ? "merah" : "abu");
    return `<tr data-cari="${esc([r.waktu, r.versi_asal, r.versi_tujuan, r.status, r.pesan].filter(Boolean).join(" ").toLowerCase())}">
      <td class="k">${esc(r.waktu || "")}</td>
      <td>${esc(r.versi_asal || "?")} → <b>${esc(r.versi_tujuan || "?")}</b></td>
      <td><span class="lencana ${warna}">${esc(r.status || "")}</span></td>
      <td>${esc(r.pesan || "")}
        ${r.backup_db ? `<br><span class="info-kecil">Cadangan: ${esc(r.backup_db)}</span>` : ""}</td>
    </tr>`;
  }).join("");

  el("isi").innerHTML = `
    <div class="grid k11">
      <div class="kartu">
        <div class="kepala"><h2>Versi Aplikasi</h2>
          <div class="ket">Terpasang saat ini</div></div>
        <div class="badan">
          <div style="font-size:36px;font-weight:700;color:var(--hijau3);line-height:1.1">${esc(d.versi)}</div>
          <div class="info-kecil" style="margin-top:8px">
            Skema database: <b>${esc(d.skema)}</b>
            ${d.skema_tersimpan && Number(d.skema_tersimpan) !== Number(d.skema)
              ? ` (tercatat: ${esc(d.skema_tersimpan)})` : ""}
          </div>
          <div class="info-kecil" style="margin-top:10px">
            ${terakhir
              ? `Pembaruan terakhir: <b>${esc(terakhir.waktu || "")}</b>
                 — ${esc(terakhir.status || "")} ke versi ${esc(terakhir.versi_tujuan || "")}.`
              : "Belum ada pembaruan yang tercatat."}
          </div>
          <div style="margin-top:16px">
            <button class="tbl putih" onclick="viewPembaruan()">Muat ulang</button>
          </div>
        </div>
      </div>
      <div class="kartu">
        <div class="kepala"><h2>Pasang Paket Pembaruan</h2>
          <div class="ket">Berkas .zip dari rilis terbaru</div></div>
        <div class="badan">
          <label class="lapangan"><span>Pilih paket pembaruan</span>
            <input type="file" id="file-paket-update" accept=".zip" onchange="resetPaketUpdate()">
          </label>
          <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap">
            <button class="tbl" id="btn-periksa-update" onclick="periksaPaketUpdate()">Periksa Paket</button>
            <button class="tbl emas" id="btn-terapkan-update" onclick="terapkanPembaruan()" disabled>Terapkan Pembaruan</button>
          </div>
          <div id="detail-paket-update" style="margin-top:14px"></div>
        </div>
      </div>
    </div>
    <div class="kartu" style="margin-top:18px">
      <div class="kepala"><h2>Riwayat Pembaruan</h2>
        <div class="ket">${riwayat.length} catatan terakhir</div></div>
      <div class="saring">
        <div class="cari">
          <label for="f-update-cari">Cari riwayat</label>
          <input type="text" id="f-update-cari" placeholder="Waktu, versi, status, atau keterangan…">
        </div>
        <div class="hasil-cari" id="hasil-update" aria-live="polite"></div>
      </div>
      <div class="badan tanpa"><div class="tabel-bungkus">
        <table class="tabel compact" id="tabel-update">
          <thead><tr><th style="width:150px">Waktu</th><th style="width:180px">Versi</th>
            <th style="width:100px">Status</th><th>Keterangan</th></tr></thead>
          <tbody>${baris || `<tr><td colspan="4" class="kosong">Belum ada riwayat pembaruan.</td></tr>`}</tbody>
        </table>
      </div></div>
    </div>
    <div class="kartu" style="margin-top:18px">
      <div class="kepala"><h2>Perlindungan Data</h2></div>
      <div class="badan">
        <ul class="info-kecil" style="margin:0;padding-left:18px;line-height:1.7">
          <li>Database, riwayat transaksi, lampiran, dan pengaturan <b>tidak dihapus</b> oleh paket pembaruan.</li>
          <li>Cadangan database dibuat otomatis sebelum pemasangan (<code>data/backup</code>).</li>
          <li>Bila pembaruan gagal, berkas program dan database dikembalikan ke kondisi sebelumnya.</li>
          <li>Paket harus lebih baru dan memenuhi versi minimum; paket rusak selalu ditolak.</li>
          <li>Jangan menutup jendela pembaruan sampai proses selesai.</li>
        </ul>
      </div>
    </div>`;
  pasangSaringTabel("f-update-cari", "hasil-update", "#tabel-update", "riwayat");
  PAKET_UPDATE = null;
}

function resetPaketUpdate() {
  PAKET_UPDATE = null;
  const btn = el("btn-terapkan-update");
  if (btn) btn.disabled = true;
  const detail = el("detail-paket-update");
  if (detail) detail.innerHTML = "";
}

async function periksaPaketUpdate() {
  const input = el("file-paket-update");
  if (!input || !input.files || !input.files.length) {
    toast("Pilih berkas paket .zip terlebih dahulu.", true);
    return;
  }
  const file = input.files[0];
  if (!/\.zip$/i.test(file.name)) {
    toast("Berkas paket harus berformat .zip.", true);
    return;
  }
  const btn = el("btn-periksa-update");
  const detail = el("detail-paket-update");
  btn.disabled = true;
  btn.textContent = "Memeriksa…";
  detail.innerHTML = `<div class="info-kecil">Membaca dan memvalidasi paket…</div>`;
  try {
    const buf = await file.arrayBuffer();
    const b64 = arrayBufferKeBase64(buf);
    const d = await api("/update/validasi", {
      method: "POST", body: JSON.stringify({ zip_data: b64 }),
    });
    PAKET_UPDATE = d;
    detail.innerHTML = `
      <div style="padding:12px;border-radius:8px;background:#f7faf8">
        <div><b>Versi tujuan:</b> ${esc(d.versi)}
          <span class="lencana hijau">kompatibel</span></div>
        <div><b>Versi minimum:</b> ${esc(d.versi_minimum)}</div>
        <div><b>Tanggal rilis:</b> ${esc(d.tanggal_rilis || "-")}</div>
        <div><b>Skema database:</b> ${esc(d.skema_db)} (terpasang ${esc(d.skema_saat_ini)})</div>
        <div><b>Isi paket:</b> ${esc(d.jumlah_file)} berkas · ${ukuranBerkas(d.ukuran_total)}</div>
        <div><b>SHA-256:</b><br><code style="word-break:break-all;font-size:11px">${esc(d.sha256_paket)}</code></div>
      </div>
      <div style="margin-top:10px"><b>Ringkasan perubahan</b>
        <div class="info-kecil" style="white-space:pre-wrap;margin-top:4px">${esc(d.changelog || "-")}</div>
      </div>`;
    el("btn-terapkan-update").disabled = false;
    toast("Paket valid — siap dipasang (versi " + d.versi + ").");
  } catch (e) {
    PAKET_UPDATE = null;
    el("btn-terapkan-update").disabled = true;
    detail.innerHTML = `<div class="info-kecil" style="padding:12px;border-radius:8px;background:#fdecea;color:#b3261e">
      <b>Paket ditolak.</b><br>${esc(e.message)}</div>`;
    toast("Paket ditolak: " + e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Periksa Paket";
  }
}

async function terapkanPembaruan() {
  if (!PAKET_UPDATE) {
    toast("Periksa paket terlebih dahulu.", true);
    return;
  }
  const d = PAKET_UPDATE;
  const yakin = confirm(
    "Pasang pembaruan versi " + d.versi + " sekarang?\n\n" +
    "• Cadangan database dibuat otomatis.\n" +
    "• Aplikasi akan ditutup sementara lalu dibuka kembali.\n" +
    "• Data transaksi, lampiran, dan pengaturan tetap aman.\n\n" +
    "Jangan menutup jendela pembaruan sampai proses selesai."
  );
  if (!yakin) return;
  try {
    const r = await api("/update/terapkan", {
      method: "POST",
      body: JSON.stringify({ token: d.token, konfirmasi: "pasang" }),
    });
    tampilkanProsesUpdate(r, d.versi);
    tungguAplikasiKembali(d.versi);
  } catch (e) {
    toast("Gagal memulai pembaruan: " + e.message, true);
  }
}

function tampilkanProsesUpdate(r, versiTujuan) {
  el("isi").innerHTML = `
    <div class="kartu">
      <div class="kepala"><h2>Pembaruan sedang berjalan…</h2>
        <div class="ket">Versi tujuan ${esc(versiTujuan)}</div></div>
      <div class="badan">
        <p>Aplikasi akan ditutup sementara. Jendela pembaruan terpisah akan terbuka
           dan menampilkan progres pemasangan.</p>
        <ol class="info-kecil" style="line-height:1.9;padding-left:20px">
          <li>Validasi ulang paket &amp; pemeriksaan ruang penyimpanan</li>
          <li>Cadangan database dan berkas program</li>
          <li>Pemasangan berkas versi baru</li>
          <li>Migrasi database (bila diperlukan)</li>
          <li>Menjalankan aplikasi &amp; pemeriksaan kesehatan</li>
        </ol>
        <div class="info-kecil" style="margin-top:12px;padding:12px;border-radius:8px;background:#fff4e5">
          <b>Jangan tutup jendela pembaruan.</b> Halaman ini akan memuat ulang
          otomatis setelah aplikasi kembali.
        </div>
        <p id="status-tunggu" class="info-kecil" style="margin-top:12px">Menunggu aplikasi kembali…</p>
        ${r.backup ? `<p class="info-kecil">Cadangan database: <code>${esc(r.backup)}</code></p>` : ""}
      </div>
    </div>`;
}

async function tungguAplikasiKembali(versiTujuan) {
  let sempatMati = false;
  const status = (teks) => {
    const s = el("status-tunggu");
    if (s) s.textContent = teks;
  };
  for (let i = 0; i < 180; i++) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    try {
      const r = await fetch("/api/kesehatan", { headers: { "X-BOS-API": "1" } });
      if (r.ok) {
        const d = await r.json();
        if (!versiTujuan || d.versi === versiTujuan) {
          sessionStorage.setItem("bos-update-berhasil", d.versi);
          location.reload();
          return;
        }
        if (sempatMati) {
          tampilkanGagalUpdate(d.versi);
          return;
        }
      }
    } catch (e) {
      sempatMati = true; /* server sedang dimatikan untuk pemasangan */
    }
    status(`Menunggu aplikasi kembali… (${i + 1})`);
  }
  toast("Aplikasi belum kembali. Periksa jendela pembaruan, lalu jalankan jalankan.bat.", true);
}

function tampilkanGagalUpdate(versiSekarang) {
  toast(`Pembaruan tidak berhasil. Aplikasi kembali ke versi ${versiSekarang}.`, true);
  el("isi").innerHTML = `
    <div class="kartu">
      <div class="kepala"><h2>Pembaruan tidak berhasil</h2>
        <div class="ket">Aplikasi sudah kembali berjalan dengan versi ${esc(versiSekarang)}</div></div>
      <div class="badan">
        <p>Sistem telah melakukan <b>rollback</b>: berkas program dan database
           dikembalikan ke kondisi sebelum pembaruan. Data transaksi tetap aman.</p>
        <p class="info-kecil">Periksa status dan pesan lengkap di menu
           <b>Pengaturan → Pembaruan Aplikasi</b>, atau berkas
           <code>data/update/log-….txt</code>.</p>
        <div style="margin-top:14px">
          <button class="tbl emas" onclick="location.reload()">Muat ulang aplikasi</button>
        </div>
      </div>
    </div>`;
}

async function buatPaketPindah() {
  try {
    const d = await api("/backup", { method: "POST" });
    const nama = (d.berkas || "").split(/[\\/]/).pop();
    if (!nama) throw new Error("Cadangan gagal dibuat.");
    await unduhBerkasApi("/backup/unduh?nama=" + encodeURIComponent(nama), nama);
    toast("Paket pindah komputer diunduh: " + nama);
    toast("Simpan di flashdisk/OneDrive. Di komputer baru, buka Data & Cadangan → Pulihkan.");
    await viewData();
  } catch (e) { toast(e.message, true); }
}

async function simpanSaldoAwal() {
  const kas = Number(el("sa-kas")?.value) || 0;
  const bank = Number(el("sa-bank")?.value) || 0;
  const catatan = el("sa-catatan")?.value || "";
  const tahun = Number(S.tahun) || new Date().getFullYear();
  try {
    const d = await api("/saldo-awal", {
      method: "POST",
      body: JSON.stringify({ tahun, kas, bank, catatan }),
    });
    S.saldoAwal = d;
    await boot();
    await viewData();
    toast("Saldo awal tahun " + tahun + " disimpan.");
  } catch (e) { toast(e.message, true); }
}

async function tutupTahun() {
  const tahun = Number(S.tahun) || new Date().getFullYear();
  const r = S.ringkasan || {};
  const yakin = confirm(
    "Tutup tahun " + tahun + "?\n\n" +
    "Saldo akhir akan dipakai sebagai saldo awal tahun " + (tahun + 1) + ".\n" +
    "Saldo kas " + rp(r.saldo_kas || 0) + " · bank " + rp(r.saldo_bank || 0) + ".\n" +
    "Transaksi tahun " + tahun + " akan dikunci dan laporan yang sudah dicetak tidak boleh diubah."
  );
  if (!yakin) return;
  try {
    const d = await api("/tutup-tahun", {
      method: "POST",
      body: JSON.stringify({ tahun }),
    });
    S.tahun = Number(d.tahun_berikut);
    await boot();
    await gantiView("data");
    toast("Tahun " + tahun + " ditutup. Saldo awal " + d.tahun_berikut + ": kas " +
          rp(d.kas) + ", bank " + rp(d.bank) + ".");
  } catch (e) { toast(e.message, true); }
}

async function pulihkanBackup(berkas) {
  if (!berkas) return;
  const yakin = confirm(
    "Pulihkan data dari cadangan berikut?\n\n" + berkas +
    "\n\nSeluruh data yang sekarang akan diganti. Salinan pengaman dibuat otomatis " +
    "lebih dahulu, sehingga pemulihan ini masih bisa dibatalkan."
  );
  if (!yakin) return;
  try {
    const d = await api("/backup/pulihkan", {
      method: "POST",
      body: JSON.stringify({ berkas }),
    });
    await boot();
    await viewData();
    toast("Data dipulihkan dari " + berkas + ". Integritas: " + (d.integritas || "ok") + ".");
  } catch (e) { toast(e.message, true); }
}

/* ----------------------------------------------------------------- modal -- */
let fokusSebelumModal = null;

function bukaModal(judul, isi, opsi = {}) {
  const m = el("modal");
  fokusSebelumModal = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  m.className = "modal" + (opsi.lebar ? " lebar" : "");
  m.setAttribute("role", "dialog");
  m.setAttribute("aria-modal", "true");
  m.setAttribute("aria-labelledby", "judul-modal");
  m.innerHTML = `
    <div class="kotak">
      <div class="kepala"><h3 id="judul-modal">${esc(judul)}</h3>
        <button class="tutup" onclick="tutupModal()" aria-label="Tutup">×</button></div>
      <div class="badan">${isi}</div>
      <div class="kaki">
        <button class="tbl putih" onclick="tutupModal()">Batal</button>
        ${opsi.simpan ? `<button class="tbl" id="btn-modal-simpan">${esc(opsi.teks || "Simpan")}</button>` : ""}
      </div>
    </div>`;
  m.onclick = (e) => { if (e.target === m) tutupModal(); };
  m.onkeydown = (e) => {
    if (e.key !== "Tab") return;
    const fokus = [...m.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')]
      .filter((x) => !x.disabled && x.offsetParent !== null);
    if (!fokus.length) return;
    const pertama = fokus[0], terakhir = fokus[fokus.length - 1];
    if (e.shiftKey && document.activeElement === pertama) {
      e.preventDefault(); terakhir.focus();
    } else if (!e.shiftKey && document.activeElement === terakhir) {
      e.preventDefault(); pertama.focus();
    }
  };
  requestAnimationFrame(() => {
    const target = m.querySelector(".badan input:not([type=hidden]), .badan select, .badan textarea, .badan button, .kaki button");
    target?.focus();
  });
  const btn = el("btn-modal-simpan");
  if (btn && opsi.simpan) {
    btn.onclick = async () => {
      btn.disabled = true;
      const teks = btn.textContent;
      btn.textContent = opsi.proses || "Menyimpan…";
      try {
        const hasil = await opsi.simpan();
        if (opsi.sukses) {
          opsi.sukses(hasil);
          return;
        }
        tutupModal();
        await boot();
        await render();
      } catch (e) {
        if (!e.sudahDitampilkan) toast(e.message, true);
        btn.disabled = false;
        btn.textContent = teks;
      }
    };
  }
}

function tutupModal() {
  const m = el("modal");
  if (!m) return;
  m.className = "modal-tutup";
  m.innerHTML = "";
  m.removeAttribute("role");
  m.removeAttribute("aria-modal");
  m.removeAttribute("aria-labelledby");
  if (fokusSebelumModal && document.contains(fokusSebelumModal)) {
    try { fokusSebelumModal.focus(); } catch (e) { /* abaikan */ }
  }
  fokusSebelumModal = null;
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (el("modal").classList.contains("modal")) tutupModal();
    document.getElementById("app")?.classList.remove("menu-terbuka");
    el("btn-menu")?.setAttribute("aria-expanded", "false");
  }
});

/* ------------------------------------------------------------------ init -- */
const appEl = document.getElementById("app");
let ciutAwal = false;
try { ciutAwal = localStorage.getItem("bos-sidebar-ciut") === "1"; } catch (e) { /* abaikan */ }
if (ciutAwal) appEl.classList.add("sidebar-ciut");

function aturCiut(ciut) {
  appEl.classList.toggle("sidebar-ciut", ciut);
  const b = el("btn-ciut");
  if (b) {
    const teks = ciut ? "Buka menu samping" : "Ciutkan menu samping";
    b.setAttribute("aria-expanded", String(!ciut));
    b.setAttribute("aria-label", teks);
    b.title = teks;
  }
  try { localStorage.setItem("bos-sidebar-ciut", ciut ? "1" : "0"); } catch (e) { /* abaikan */ }
}

function aturMenu(buka) {
  appEl.classList.toggle("menu-terbuka", buka);
  el("btn-menu")?.setAttribute("aria-expanded", String(buka));
}

aturCiut(ciutAwal);
aturMenu(false);
el("btn-ciut")?.addEventListener("click", () => aturCiut(!appEl.classList.contains("sidebar-ciut")));
el("btn-menu")?.addEventListener("click", () => aturMenu(!appEl.classList.contains("menu-terbuka")));
el("tirai")?.addEventListener("click", () => aturMenu(false));
el("nav")?.addEventListener("click", (e) => {
  if (e.target.closest("button[data-view]")) aturMenu(false);
});

document.querySelectorAll("#nav button").forEach((b) => {
  b.onclick = () => gantiView(b.dataset.view);
});
el("pilih-masa").onchange = (e) => {
  S.masaGrafik = Number(e.target.value);
  if (S.view === "dashboard") render();
};
el("pilih-tahun").onchange = async (e) => {
  S.tahun = Number(e.target.value);
  S.trx = []; S.pagu = []; S.rekening = null; S.lapBulan = null;
  await boot();
  await gantiView(S.view);
};
el("btn-tambah").onclick = () => formTransaksi();
perbaruiTombolTambah();

const viewAwal = new URLSearchParams(location.search).get("view");
boot().then(() => gantiView(JUDUL[viewAwal] ? viewAwal : "dashboard"));
