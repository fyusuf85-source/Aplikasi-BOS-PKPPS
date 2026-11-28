/* app.js — antarmuka Pembukuan BOS PKPPS (vanilla JS, tanpa build step) */
"use strict";

const S = {
  lembaga: {}, tahap: [], sumber: [], ringkasan: {}, rekapTahap: [], rekapKategori: [],
  kategori: {}, pajak: [], tahun: null,
  view: "dashboard", trx: [], pagu: [], pohon: [],
  f: { bulan: "", tahap_id: "", q: "" },
  paguEdit: {}, paguTahap: null,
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

async function api(jalur, opsi = {}) {
  const r = await fetch("/api" + jalur, {
    headers: { "Content-Type": "application/json" },
    ...opsi,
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
    const tahun = S.tahun || "";
    const d = await api("/bootstrap" + (tahun ? `?tahun=${tahun}` : ""));
    Object.assign(S, {
      lembaga: d.lembaga, tahap: d.tahap, sumber: d.sumber, ringkasan: d.ringkasan,
      rekapTahap: d.rekap_tahap, rekapKategori: d.rekap_kategori, pajak: d.pajak,
      kategori: d.kategori, tahun: Number(d.lembaga.tahun) || new Date().getFullYear(),
    });
    if (!S.tahun) S.tahun = Number(d.lembaga.tahun) || new Date().getFullYear();
    el("merek-nama").textContent = "Pembukuan BOS";
    el("merek-ket").textContent = `${S.lembaga.nama || "Lembaga"} · ${S.tahun}`;
    const pt = el("pilih-tahun");
    const tahunAda = [...new Set([...(d.tahun || []), String(S.tahun)])].sort();
    pt.innerHTML = tahunAda.map((t) => `<option value="${t}">${t}</option>`).join("");
    pt.value = String(S.tahun);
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
  tahap: ["Tahap & Sumber Dana", "Atur tahap penyaluran dan sumber dana"],
  lembaga: ["Identitas Lembaga", "Data yang muncul di kop laporan"],
  data: ["Data & Cadangan", "Backup, ekspor, dan riwayat perubahan"],
};

async function gantiView(v) {
  S.view = v;
  document.querySelectorAll("#nav button").forEach((b) =>
    b.classList.toggle("aktif", b.dataset.view === v));
  const [j, sub] = JUDUL[v] || ["", ""];
  el("judul").textContent = j;
  el("subjudul").textContent = sub;
  el("isi").innerHTML = `<div class="kosong">Memuat…</div>`;
  try {
    await muatData();
    await render();
  } catch (e) {
    el("isi").innerHTML = `<div class="kartu"><div class="badan">${esc(e.message)}</div></div>`;
  }
}

async function render() {
  if (S.view === "dashboard") return viewDashboard();
  if (S.view === "transaksi") return viewTransaksi();
  if (S.view === "anggaran") return viewAnggaran();
  if (S.view === "rekening") return viewRekening();
  if (S.view === "aset") return viewAset();
  if (S.view === "laporan") return viewLaporan();
  if (S.view === "tahap") return viewTahap();
  if (S.view === "lembaga") return viewLembaga();
  if (S.view === "data") return viewData();
}

/* ------------------------------------------------------------- dashboard -- */
function viewDashboard() {
  const r = S.ringkasan;
  const sisaPersen = r.total_pagu ? Math.max(0, r.sisa_pagu / r.total_pagu) : 0;
  const tanpaKuitansi = S.trx.filter((t) => t.ke === "Belanja" && !t.kuitansi);
  const tanpaFaktur = S.trx.filter((t) => t.ke === "Belanja" && !t.faktur);
  const tanpaFoto = S.trx.filter((t) => t.ke === "Belanja" && !t.foto);
  const terutang = Number(r.pajak_terutang) || 0;
  const sisaTahap = S.rekapTahap.filter((t) => t.sisa > 0.5);

  const kartu = [
    ["Total Anggaran (Pagu)", rp(r.total_pagu), `${S.rekapTahap.length} tahap`, ""],
    ["Realisasi Belanja", rp(r.total_realisasi), pct(r.persen) + " dari pagu", "emas"],
    ["Sisa Anggaran", rp(r.sisa_pagu), pct(sisaPersen) + " belum terpakai", ""],
    ["Dana Diterima", rp(r.dana_diterima), "dari pemerintah", "emas"],
    ["Saldo Kas Tunai", rp(r.saldo_kas), "uang tunai di bendahara", ""],
    ["Saldo Bank", rp(r.saldo_bank), "rekening bank lembaga", ""],
    ["Pajak Dipotong", rp(r.pajak_dipotong), `disetor ${rp(r.pajak_disetor)}`, ""],
    ["Pajak Terutang", rp(terutang), terutang > 0 ? "belum disetor" : "sudah disetor semua",
      terutang > 0 ? "merah" : ""],
  ];

  const tahapBar = S.rekapTahap.map((t) => {
    const urut = S.tahap.findIndex((x) => x.id === t.id);
    const next = S.tahap[urut + 1];
    return `
    <div style="margin-bottom:14px">
      <div style="display:flex;gap:10px;align-items:baseline">
        <b>${esc(t.nama)}</b>
        <span class="info-kecil">${rp(t.realisasi)} / ${rp(t.anggaran)}</span>
        <span class="kanan" style="margin-left:auto;font-weight:600">${pct(t.persen)}</span>
      </div>
      <div class="bar"><span style="width:${Math.min(100, t.persen * 100)}%"></span></div>
      <div style="display:flex;align-items:center;gap:10px;margin-top:3px">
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
      <td class="c">${pct(k.persen)}</td>
      <td style="width:110px"><div class="bar" style="margin:0"><span style="width:${Math.min(100, k.persen * 100)}%"></span></div></td>
    </tr>`).join("");

  const terbaru = [...S.trx].slice(-8).reverse().map((t) => `
    <tr>
      <td class="k">${tgl(t.tanggal)}</td>
      <td class="kode">${esc(t.no_bukti)}</td>
      <td>${esc(t.uraian)}${t.kode ? `<div class="sub2">${esc(t.kode)} · ${esc(t.nama_rekening || "")}</div>` : ""}</td>
      <td class="k">${esc(t.nama_tahap || "")}</td>
      <td class="n">${t.masuk_kas + t.masuk_bank ? num(t.masuk_kas + t.masuk_bank) : ""}</td>
      <td class="n">${t.keluar_kas + t.keluar_bank ? num(t.keluar_kas + t.keluar_bank) : ""}</td>
    </tr>`).join("");

  const perhatian = [];
  if (tanpaKuitansi.length) perhatian.push(`${tanpaKuitansi.length} transaksi belanja belum ditandai punya kuitansi.`);
  if (tanpaFaktur.length) perhatian.push(`${tanpaFaktur.length} transaksi belum punya faktur/nota.`);
  if (tanpaFoto.length) perhatian.push(`${tanpaFoto.length} transaksi belum ada dokumentasi foto.`);
  if (terutang > 0) perhatian.push(`Pajak terutang ${rp(terutang)} belum disetor.`);
  if (sisaTahap.length) perhatian.push(
    `Sisa anggaran belum terserap: ${sisaTahap.map((t) => `${t.nama} ${rp(t.sisa)}`).join(", ")}.`);

  el("isi").innerHTML = `
    <div class="grid k4">
      ${kartu.map(([l, v, s, k]) => `
        <div class="stat ${k || ""}">
          <div class="label">${l}</div>
          <div class="nilai">${v}</div>
          <div class="sub">${s}</div>
        </div>`).join("")}
    </div>

    <div class="grid k2" style="margin-top:18px">
      <div class="kartu">
        <div class="kepala"><h2>Realisasi per Tahap</h2>
          <div class="kanan"><button class="tautan" onclick="gantiView('anggaran')">Lihat rincian →</button></div>
        </div>
        <div class="badan">${tahapBar}</div>
      </div>
      <div class="kartu">
        <div class="kepala"><h2>Perlu Perhatian</h2></div>
        <div class="badan">
          ${perhatian.length ? perhatian.map((p) => `<div class="peringatan warning">⚠ ${esc(p)}</div>`).join("")
            : `<div class="peringatan info">✓ Semua kelengkapan SPJ terpantau lengkap.</div>`}
          <div class="pemisah"></div>
          <div class="info-kecil">Jumlah transaksi tahun ${S.tahun}: <b>${r.jumlah_transaksi}</b> baris.
          Pajak dipotong ${rp(r.pajak_dipotong)}, disetor ${rp(r.pajak_disetor)}.</div>
        </div>
      </div>
    </div>

    <div class="kartu" style="margin-top:18px">
      <div class="kepala"><h2>Realisasi per Komponen</h2>
        <div class="kanan"><button class="tautan" onclick="cetak('rekap')">Cetak rekap →</button></div>
      </div>
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th class="c">Kode</th><th>Komponen</th><th class="n">Anggaran</th>
              <th class="n">Realisasi</th><th class="n">Sisa</th><th class="c">%</th><th></th></tr></thead>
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
  if (S.f.q) q.set("q", S.f.q);
  const data = await api("/transaksi?" + q);

  const masuk = data.reduce((a, t) => a + t.masuk_kas + t.masuk_bank, 0);
  const keluar = data.reduce((a, t) => a + t.keluar_kas + t.keluar_bank, 0);

  const baris = data.map((t) => {
    const masukT = t.masuk_kas + t.masuk_bank;
    const keluarT = t.keluar_kas + t.keluar_bank;
    const pajak = t.potongan_hitung > 0
      ? `<span class="lencana kuning">${esc(t.jenis_pajak || "Pajak")} ${num(t.potongan_hitung)}</span>`
      : (t.ke === "Pajak" ? `<span class="lencana biru">Setor pajak</span>` : "");
    const aliran = `<span class="lencana abu">${esc(t.dari)} → ${esc(t.ke)}</span>`;
    return `<tr>
      <td class="k">${tgl(t.tanggal)}</td>
      <td class="kode">${esc(t.no_bukti || "-")}</td>
      <td>${esc(t.uraian)}${t.rincian ? `<div class="sub2">${esc(t.rincian)}</div>` : ""}
        <div class="sub2">${aliran} ${pajak}</div></td>
      <td class="k">${t.kode ? `<span class="kode">${esc(t.kode)}</span><div class="sub2">${esc(t.nama_rekening || "")}</div>` : ""}</td>
      <td class="k">${esc(t.nama_tahap || "")}</td>
      <td class="n">${masukT ? num(masukT) : ""}</td>
      <td class="n">${keluarT ? num(keluarT) : ""}</td>
      <td class="n">${num(t.nilai)}</td>
      <td class="c k">
        <button class="tautan" title="Kuitansi" onclick="cetak('kuitansi',{id:${t.id}})">Kuitansi</button>
        [<button class="tautan" title="Edit" onclick="formTransaksi(${t.id})">Edit</button>]
        <button class="tautan hapus" title="Hapus" onclick="hapusTransaksi(${t.id})">Hapus</button>
      </td>
    </tr>`;
  }).join("");

  el("isi").innerHTML = `
    <div class="kartu">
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
        <div class="cari"><label>Cari</label>
          <input type="text" id="f-cari" placeholder="Uraian, nomor bukti, penerima, rekening…" value="${esc(S.f.q)}"></div>
        <div><button class="tbl putih kecil" onclick="bersihkanSaring()">Reset</button></div>
      </div>
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th>Tanggal</th><th>Bukti</th><th>Uraian</th><th>Rekening</th>
              <th>Tahap</th><th class="n">Penerimaan</th><th class="n">Pengeluaran</th>
              <th class="n">Nilai</th><th class="c">Aksi</th></tr></thead>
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
  let tmr;
  el("f-cari").oninput = (e) => {
    clearTimeout(tmr);
    tmr = setTimeout(() => ganti("q", e.target.value.trim()), 320);
  };
}

function bersihkanSaring() {
  S.f = { bulan: "", tahap_id: "", q: "" };
  viewTransaksi();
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
  pph22: { persen: 1.5, nama: "PPh 22" },
  pph23: { persen: 2, nama: "PPh 23" },
  pph4: { persen: 10, nama: "PPh 4(2)" },
  ppn: { persen: 11, nama: "PPN" },
};

async function formTransaksi(id) {
  if (!S.rekening) S.rekening = await api("/rekening");
  let t = { tanggal: new Date().toISOString().slice(0, 10), dari: "Kas", ke: "Belanja",
    nilai: 0, potongan: 0, arah_pajak: "", jenis_pajak: "", tahap_id: S.tahap[0]?.id || "",
    sumber_id: S.sumber[0]?.id || "", kuitansi: 1, faktur_item: [], honor_penerima: [] };
  if (id) t = await api("/transaksi/" + id);
  const baru = !id;

  const isi = `
    <div class="form-grid">
      <label class="lapangan"><span>Tanggal <i class="wajib">*</i></span>
        <input type="date" id="t-tanggal" value="${esc(t.tanggal)}"></label>
      <label class="lapangan"><span>Nomor Bukti</span>
        <div class="dua"><input type="text" id="t-no" value="${esc(t.no_bukti || "")}" placeholder="otomatis">
        <button type="button" class="tbl putih kecil" style="flex:0 0 auto" onclick="nomorOtomatis()">↻</button></div>
        <div class="bantu">Otomatis: Belanja/Pajak = BPU, Bank = BBU, Kas = BKM.</div></label>

      <label class="lapangan penuh"><span>Uraian <i class="wajib">*</i></span>
        <input type="text" id="t-uraian" value="${esc(t.uraian || "")}"
          placeholder="mis. Belanja ATK untuk kegiatan belajar"></label>
      <label class="lapangan penuh"><span>Rincian Uraian</span>
        <input type="text" id="t-rincian" value="${esc(t.rincian || "")}"
          placeholder="mis. 2 rim kertas HVS, 1 box spidol"></label>

      <label class="lapangan"><span>Dari <i class="wajib">*</i></span>
        <select id="t-dari">
          ${["Kas", "Bank", "Pemerintah"].map((x) => `<option ${t.dari === x ? "selected" : ""}>${x}</option>`).join("")}
        </select></label>
      <label class="lapangan"><span>Ke <i class="wajib">*</i></span>
        <select id="t-ke">
          ${["Belanja", "Pajak", "Kas", "Bank"].map((x) => `<option ${t.ke === x ? "selected" : ""}>${x}</option>`).join("")}
        </select></label>

      <label class="lapangan"><span>Nilai (bruto) <i class="wajib">*</i></span>
        <input type="number" id="t-nilai" min="0" step="1" value="${Number(t.nilai) || ""}">
        <div class="bantu" id="t-nilai-ket"></div></label>
      <div id="kotak-potongan">
        <label class="lapangan"><span>Potongan Pajak</span>
          <input type="number" id="t-potongan" min="0" step="1" value="${Number(t.potongan) || ""}">
          <div class="bantu">Isi bila bendahara memotong pajak dari pembayaran ini.</div></label>
      </div>

      <label class="lapangan"><span>Arah Pajak</span>
        <select id="t-arah">
          <option value="">— tidak ada pajak —</option>
          ${["Potong", "Pungut", "Setor"].map((x) => `<option ${t.arah_pajak === x ? "selected" : ""}>${x}</option>`).join("")}
        </select></label>
      <label class="lapangan"><span>Jenis Pajak</span>
        <input type="text" id="t-jenis" value="${esc(t.jenis_pajak || "")}"
          placeholder="PPh 21 / PPh 22 / PPh 23 / PPN" list="daftar-pajak">
        <datalist id="daftar-pajak">
          <option>PPh 21</option><option>PPh 22</option><option>PPh 23</option>
          <option>PPh 4(2)</option><option>PPN</option>
        </datalist></label>
      <label class="lapangan"><span>Nomor SSPD / Bukti Setor</span>
        <input type="text" id="t-sspd" value="${esc(t.no_sspd || "")}"
          placeholder="diisi saat menyetor pajak"></label>

      <label class="lapangan"><span>Tahap</span>
        <select id="t-tahap">
          <option value="">—</option>
          ${S.tahap.map((x) => `<option value="${x.id}" ${t.tahap_id == x.id ? "selected" : ""}>${esc(x.nama)}</option>`).join("")}
        </select></label>
      <label class="lapangan"><span>Sumber Dana</span>
        <select id="t-sumber">
          ${S.sumber.map((x) => `<option value="${x.id}" ${t.sumber_id == x.id ? "selected" : ""}>${esc(x.nama)}</option>`).join("")}
        </select></label>

      <label class="lapangan penuh" id="baris-rekening"><span>Kode Rekening <i class="wajib">*</i></span>
        <select id="t-kode">${opsiRekening(t.kode, t.tahap_id, t.sumber_id)}</select>
        <div class="bantu" id="t-pagu-ket">Pagu dan sisa akan tampil setelah rekening dipilih.</div></label>

      <label class="lapangan"><span>Penerima</span>
        <input type="text" id="t-penerima" value="${esc(t.penerima || "")}">
        <div class="bantu">Nama orang yang menerima uang (untuk kuitansi &amp; daftar honor).</div></label>
      <label class="lapangan"><span>Penyedia / Toko</span>
        <input type="text" id="t-penyedia" value="${esc(t.penyedia || "")}"
          placeholder="nama toko / rekanan"></label>
      <label class="lapangan"><span>No. Faktur / Nota</span>
        <input type="text" id="t-no-faktur" value="${esc(t.no_faktur || "")}"
          placeholder="mis. 123/INV/2026"></label>
      <label class="lapangan penuh"><span>Alamat Toko</span>
        <input type="text" id="t-alamat-toko" value="${esc(t.toko_alamat || "")}"
          placeholder="jalan, desa, kecamatan"></label>
      <label class="lapangan"><span>Telepon Toko</span>
        <input type="text" id="t-telp-toko" value="${esc(t.toko_telp || "")}"
          placeholder="08xx / 0651xxxx"></label>

      <label class="lapangan penuh"><span>Catatan</span>
        <textarea id="t-catatan">${esc(t.catatan || "")}</textarea></label>

      <div class="penuh">
        <div id="t-validasi"></div>
      </div>

      <div class="penuh">
        <div class="judul-bagian">Kelengkapan SPJ</div>
        <div style="display:flex;gap:22px;flex-wrap:wrap">
          ${[["t-kuitansi", "kuitansi", "Kuitansi"], ["t-faktur", "faktur", "Faktur / nota"],
             ["t-honor", "honor", "Daftar honor"], ["t-foto", "foto", "Foto dokumentasi"]]
            .map(([i, k, l]) => `<label class="cek-baris"><input type="checkbox" id="${i}"
              ${t[k] ? "checked" : ""}> ${l}</label>`).join("")}
        </div>
      </div>

      <div class="penuh" id="kotak-faktur">
        <div class="judul-bagian" style="display:flex;align-items:center;gap:10px">
          Rincian Faktur / Nota
          <button type="button" class="tbl putih kecil" style="margin-left:auto"
            onclick="tambahItemFaktur()">+ Baris</button>
        </div>
        <div class="tabel-bungkus">
          <table class="tabel compact" id="tabel-faktur">
            <thead><tr><th>Nama Barang</th><th style="width:80px">Qty</th>
              <th style="width:90px">Satuan</th><th style="width:130px">Harga</th>
              <th style="width:130px" class="n">Jumlah</th><th style="width:40px"></th></tr></thead>
            <tbody></tbody>
            <tfoot><tr><td colspan="4">Jumlah faktur</td>
              <td class="n" id="total-faktur">0</td><td></td></tr></tfoot>
          </table>
        </div>
      </div>

      <div class="penuh" id="kotak-honor">
        <div class="judul-bagian" style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
          Daftar Penerima Honorarium
          <label style="display:flex;align-items:center;gap:6px;font-weight:400;font-size:12px">
            Potongan pajak
            <select id="t-honor-pajak" style="padding:4px 8px">
              <option value="">Tanpa potongan</option>
              <option value="pph21">PPh 21 — 5%</option>
              <option value="pph22">PPh 22 — 1,5%</option>
              <option value="pph23">PPh 23 — 2%</option>
              <option value="pph4">PPh 4(2) — 10%</option>
              <option value="ppn">PPN — 11%</option>
              <option value="manual">Manual (isi sendiri)</option>
            </select>
          </label>
          <button type="button" class="tbl putih kecil" style="margin-left:auto"
            onclick="tambahHonor()">+ Baris</button>
        </div>
        <div class="tabel-bungkus">
          <table class="tabel compact" id="tabel-honor">
            <thead><tr><th>Nama</th><th>Jabatan</th>
              <th style="width:70px">Volume</th><th style="width:80px">Satuan</th>
              <th style="width:120px">Bruto</th>
              <th style="width:120px">Potongan</th><th style="width:120px" class="n">Neto</th>
              <th style="width:40px"></th></tr></thead>
            <tbody></tbody>
          </table>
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
      await simpanTransaksi(d, id);
      toast(id ? "Transaksi diperbarui." : "Transaksi disimpan.");
    },
  });

  // isi item faktur & honor
  (t.faktur_item || []).forEach((i) => tambahItemFaktur(i));
  (t.honor_penerima || []).forEach((h) => tambahHonor(h));
  if (!t.faktur_item?.length) tambahItemFaktur();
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

  const perbarui = () => {
    const ke = el("t-ke").value;
    const dari = el("t-dari").value;
    const arah = el("t-arah").value;
    el("baris-rekening").style.display = ke === "Belanja" ? "" : "none";
    el("t-potongan").disabled = !["Potong", "Pungut"].includes(arah);
    el("kotak-faktur").style.display = el("t-faktur").checked ? "" : "none";
    el("kotak-honor").style.display = el("t-honor").checked ? "" : "none";

    const nilai = Number(el("t-nilai").value) || 0;
    const pot = Number(el("t-potongan").value) || 0;
    el("t-nilai-ket").textContent =
      pot > 0 ? `Diterima bersih ${rp(nilai - pot)}; realisasi tetap ${rp(nilai)}.` : "";
    if (ke === "Pajak" && !el("t-arah").dataset.disentuh) el("t-arah").value = "Setor";
    if (dari === "Pemerintah" && !["Bank", "Kas"].includes(ke)) {
      el("t-ke").value = "Bank";
    }
    perbaruiPagu();
    jadwalkanValidasi();
  };
  ["t-ke", "t-dari", "t-arah", "t-kode", "t-tahap", "t-sumber", "t-nilai", "t-potongan",
    "t-faktur", "t-honor", "t-uraian", "t-tanggal", "t-no", "t-jenis", "t-penerima", "t-sspd"]
    .forEach((i) => {
      const e = el(i);
      if (!e) return;
      e.addEventListener("input", () => {
        if (i === "t-arah" || i === "t-jenis") e.dataset.disentuh = "1";
        if (i === "t-arah" && !["Potong", "Pungut"].includes(e.value)) el("t-potongan").value = "";
        if (i === "t-honor") hitungHonor();
        perbarui();
      });
      e.addEventListener("change", () => {
        if (i === "t-ke" && baru && !el("t-no").dataset.manual) nomorOtomatis();
        perbarui();
      });
    });
  el("t-no").addEventListener("input", () => { el("t-no").dataset.manual = "1"; });
  ["t-tahap", "t-sumber"].forEach((i) => el(i)?.addEventListener("change", perbaruiOpsiRekening));
  if (baru) nomorOtomatis();
  perbarui();
}

function gantiTabTransaksi(nama) {
  document.querySelectorAll(".tab-form button").forEach(b => b.classList.toggle("aktif", b.dataset.tab === nama));
  document.querySelectorAll("[data-panel]").forEach(p => p.style.display = p.dataset.panel === nama ? "" : "none");
}
  const ke = el("t-ke")?.value || "Belanja";
  api("/nomor?ke=" + encodeURIComponent(ke)).then((d) => {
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
  const pakai = S.trx.filter((t) => t.ke === "Belanja" && t.kode === kode &&
    t.tahap_id == tahap && (!sumber || t.sumber_id == sumber)).reduce((a, t) => a + t.realisasi, 0);
  const sisa = pagu - pakai;
  kotak.innerHTML = `Pagu ${rp(pagu)} · terpakai ${rp(pakai)} ·
    <b class="${sisa < 0 ? "selisih" : ""}">sisa ${rp(sisa)}</b>`;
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

function ambilFormTransaksi() {
  const n = (id) => Number(el(id)?.value) || 0;
  const itemFaktur = [...document.querySelectorAll("#tabel-faktur tbody tr")].map((tr) => ({
    nama: tr.querySelector(".fi-nama").value.trim(),
    qty: Number(tr.querySelector(".fi-qty").value) || 0,
    satuan: tr.querySelector(".fi-satuan").value.trim(),
    harga: Number(tr.querySelector(".fi-harga").value) || 0,
  })).filter((x) => x.nama);
  const honor = [...document.querySelectorAll("#tabel-honor tbody tr")].map((tr) => ({
    nama: tr.querySelector(".hp-nama").value.trim(),
    jabatan: tr.querySelector(".hp-jabatan").value.trim(),
    volume: Number(tr.querySelector(".hp-volume").value) || 1,
    satuan: tr.querySelector(".hp-satuan").value.trim() || "OB",
    bruto: Number(tr.querySelector(".hp-bruto").value) || 0,
    potongan: Number(tr.querySelector(".hp-potongan").value) || 0,
  })).filter((x) => x.nama);
  return {
    tanggal: el("t-tanggal").value,
    no_bukti: el("t-no").value.trim(),
    uraian: el("t-uraian").value.trim(),
    rincian: el("t-rincian").value.trim(),
    dari: el("t-dari").value,
    ke: el("t-ke").value,
    nilai: n("t-nilai"),
    potongan: n("t-potongan"),
    jenis_pajak: el("t-jenis").value.trim(),
    arah_pajak: el("t-arah").value,
    no_sspd: el("t-sspd").value.trim(),
    kode: el("t-kode").value,
    tahap_id: el("t-tahap").value || null,
    sumber_id: el("t-sumber").value || null,
    penerima: el("t-penerima").value.trim(),
    penyedia: el("t-penyedia").value.trim(),
    toko_alamat: el("t-alamat-toko").value.trim(),
    toko_telp: el("t-telp-toko").value.trim(),
    no_faktur: el("t-no-faktur").value.trim(),
    catatan: el("t-catatan").value.trim(),
    kuitansi: el("t-kuitansi").checked ? 1 : 0,
    faktur: el("t-faktur").checked ? 1 : 0,
    honor: el("t-honor").checked ? 1 : 0,
    foto: el("t-foto").checked ? 1 : 0,
    faktur_item: itemFaktur,
    honor_penerima: honor,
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
    <td class="c"><button type="button" class="tautan hapus" onclick="this.closest('tr').remove(); hitungFaktur()">✕</button></td>`;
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
  if (t && nilaiEl && total > 0 && !Number(nilaiEl.value)) nilaiEl.value = total;
  perbaruiPagu();
}

function tambahHonor(x = {}) {
  const tb = document.querySelector("#tabel-honor tbody");
  if (!tb) return;
  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td><input type="text" class="hp-nama" value="${esc(x.nama || "")}"></td>
    <td><input type="text" class="hp-jabatan" value="${esc(x.jabatan || "")}"></td>
    <td><input type="number" class="hp-volume" min="0" step="0.5" value="${x.volume ?? 1}"></td>
    <td><input type="text" class="hp-satuan" value="${esc(x.satuan || "OB")}"></td>
    <td><input type="number" class="hp-bruto" min="0" step="1" value="${x.bruto ?? ""}"></td>
    <td><input type="number" class="hp-potongan" min="0" step="1" value="${x.potongan ?? ""}"></td>
    <td class="n hp-neto">0</td>
    <td class="c"><button type="button" class="tautan hapus" onclick="this.closest('tr').remove(); hitungHonor()">✕</button></td>`;
  tb.appendChild(tr);
  tr.querySelectorAll("input").forEach((i) => i.addEventListener("input", hitungHonor));
  hitungHonor();
}

function hitungHonor() {
  const kunci = el("t-honor-pajak")?.value || "";
  const tarif = TARIF_HONOR[kunci];
  let totalPot = 0;
  document.querySelectorAll("#tabel-honor tbody tr").forEach((tr) => {
    const b = Number(tr.querySelector(".hp-bruto").value) || 0;
    if (tarif) {
      tr.querySelector(".hp-potongan").value = Math.round(b * tarif.persen / 100);
    }
    const p = Number(tr.querySelector(".hp-potongan").value) || 0;
    totalPot += p;
    tr.querySelector(".hp-neto").textContent = num(b - p);
  });
  if (tarif && el("t-honor")?.checked) {
    if (el("t-potongan")) el("t-potongan").value = totalPot || "";
    if (el("t-jenis") && !el("t-jenis").value.trim()) el("t-jenis").value = tarif.nama;
    if (el("t-arah") && !["Potong", "Pungut"].includes(el("t-arah").value)) {
      el("t-arah").value = "Potong";
      el("t-arah").dataset.disentuh = "1";
    }
  }
  const nilai = Number(el("t-nilai")?.value) || 0;
  if (el("t-nilai-ket")) {
    el("t-nilai-ket").textContent = totalPot > 0
      ? `Diterima bersih ${rp(nilai - totalPot)}; realisasi tetap ${rp(nilai)}.` : "";
  }
}

function terapkanTarifHonor() {
  const kunci = el("t-honor-pajak")?.value || "";
  const tarif = TARIF_HONOR[kunci];
  if (kunci && el("t-honor")) {
    el("t-honor").checked = true;
    if (el("kotak-honor")) el("kotak-honor").style.display = "";
  }
  if (!kunci) {
    document.querySelectorAll("#tabel-honor tbody tr").forEach((tr) => {
      tr.querySelector(".hp-potongan").value = "";
    });
    if (el("t-potongan")) el("t-potongan").value = "";
    const namaTarif = Object.values(TARIF_HONOR).map((x) => x.nama);
    if (el("t-jenis") && namaTarif.includes(el("t-jenis").value.trim())) {
      el("t-jenis").value = "";
    }
    if (el("t-arah") && el("t-arah").value === "Potong") el("t-arah").value = "";
  } else if (kunci !== "manual") {
    if (el("t-jenis")) {
      el("t-jenis").value = tarif.nama;
      el("t-jenis").dataset.disentuh = "1";
    }
    if (el("t-arah")) {
      el("t-arah").value = "Potong";
      el("t-arah").dataset.disentuh = "1";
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
    return `<tr class="${kelompok ? "kelompok" : ""}">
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
    <div class="kartu" style="margin-bottom:16px">
      <div class="kepala"><h2>Sisa Anggaran per Tahap</h2></div>
      <div class="badan tanpa">
        ${S.rekapTahap.some((t) => t.sisa > 0.5)
          ? `<div class="peringatan warning" style="margin:12px 18px">⚠ Masih ada sisa anggaran yang belum terserap.</div>` : ""}
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th>Tahap</th><th class="n">Anggaran</th><th class="n">Realisasi</th>
              <th class="n">Sisa</th><th class="c">%</th><th style="width:130px"></th></tr></thead>
            <tbody>${S.rekapTahap.map((t) => {
              const urut = S.tahap.findIndex((x) => x.id === t.id);
              const next = S.tahap[urut + 1];
              return `<tr><td>${esc(t.nama)}</td>
                <td class="n">${num(t.anggaran)}</td><td class="n">${num(t.realisasi)}</td>
                <td class="n ${t.sisa < 0 ? "selisih" : ""}">${num(t.sisa)}</td>
                <td class="c">${pct(t.persen)}</td>
                <td class="c">${t.sisa > 0.5 && next
                  ? `<button class="tautan" style="font-size:11px" onclick="lanjutkanSisa(${t.id}, ${next.id})">Lanjutkan →</button>` : ""}</td></tr>`;
            }).join("")}</tbody>
          </table>
        </div>
      </div>
    </div>`;

  el("isi").innerHTML = panelSisa + `
    <div class="kartu">
      <div class="kepala">
        <h2>Anggaran &amp; Realisasi</h2>
        <div class="kanan">
          <select id="pilih-tahap-anggaran" style="width:auto">
            ${S.tahap.map((t) => `<option value="${t.id}" ${t.id == S.paguTahap ? "selected" : ""}>${esc(t.nama)}</option>`).join("")}
          </select>
          <button class="tbl putih kecil" onclick="salinPagu()">Salin dari tahap…</button>
          <button class="tbl kecil" id="btn-simpan-pagu" disabled>Simpan Perubahan</button>
        </div>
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
      <td class="c k">
        <button class="tautan" onclick="formRekening('${esc(r.kode)}')">Edit</button>
        <button class="tautan hapus" onclick="hapusRekening('${esc(r.kode)}')">Hapus</button>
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
    <div class="lap-hero">
      <div class="lap-hero-isi">
        <div class="lap-eyebrow">Data master</div>
        <h1>Kode Rekening &amp; struktur anggaran</h1>
        <p>Kelola daftar kode, lihat ringkasan tiap komponen, lalu salin atau ekspor hasil filter.</p>
      </div>
      <div class="lap-hero-meta"><span>Total entri</span><strong>${semua.length}</strong></div>
    </div>

    <div class="grid k4 rek-stat" style="margin-top:14px">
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
      <code>kode | nama</code>. Seluruh daftar lama akan <b>diganti</b>.</p>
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
      await api("/rekening", { method: "POST", body: JSON.stringify(baris) });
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
    <tr>
      <td class="k">${tgl(a.tanggal)}</td>
      <td class="kode">${esc(a.kode || "")}</td>
      <td>${esc(a.nama)}</td>
      <td class="n">${a.jumlah}</td>
      <td class="c">${esc(a.satuan || "")}</td>
      <td class="n">${num(a.harga)}</td>
      <td class="n">${num(Number(a.jumlah) * Number(a.harga))}</td>
      <td>${esc(a.lokasi || "")}</td>
      <td class="c">${esc(a.kondisi || "")}</td>
      <td class="c k">
        <button class="tautan" onclick="formAset(${a.id})">Edit</button>
        <button class="tautan hapus" onclick="hapusAset(${a.id})">Hapus</button>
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
      <div class="badan tanpa">
        <div class="tabel-bungkus">
          <table class="tabel">
            <thead><tr><th>Tanggal</th><th>Kode</th><th>Nama Barang</th><th class="n">Jml</th>
              <th class="c">Satuan</th><th class="n">Harga</th><th class="n">Total</th>
              <th>Lokasi</th><th class="c">Kondisi</th><th class="c">Aksi</th></tr></thead>
            <tbody>${baris || `<tr><td colspan="10" class="kosong"><b>Belum ada aset</b>
              Catat barang inventaris yang dibeli dengan dana BOS.</td></tr>`}</tbody>
            <tfoot><tr><td colspan="6">Jumlah (${data.length} barang)</td>
              <td class="n">${num(total)}</td><td colspan="3"></td></tr></tfoot>
          </table>
        </div>
      </div>
    </div>`;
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
async function viewLaporan() {
  if (!S.trx.length) S.trx = await api("/transaksi?tahun=" + S.tahun);
  const bulanAda = S.trx.length ? Math.max(...S.trx.map((t) => +t.tanggal.slice(5, 7))) : new Date().getMonth() + 1;
  const bulan = S.lapBulan || bulanAda;
  S.lapBulan = bulan;
  const akhir = new Date(S.tahun, bulan, 0).getDate();
  const trxOpsi = [...S.trx].reverse().map((t) =>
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
    <div class="lap-hero">
      <div class="lap-hero-isi">
        <div class="lap-eyebrow">Laporan &amp; Cetak</div>
        <h1>Dokumen LPJ &amp; lampiran SPJ</h1>
        <p>Semua format cetak tersedia di sini. Atur parameter sekali, lalu buka dokumen yang dibutuhkan.</p>
      </div>
      <div class="lap-hero-meta"><span>Tahun anggaran</span><strong>${S.tahun}</strong></div>
    </div>

    <div class="kartu lap-parameter">
      <div class="kepala">
        <div><h2>Parameter laporan</h2>
          <div class="ket">Berlaku untuk semua dokumen di bawah.</div></div>
        <div class="kanan"><button class="tbl kecil" onclick="eksporExcel()">Ekspor Excel</button></div>
      </div>
      <div class="badan">
        <div class="baris-parameter">
          <div><label>Bulan</label>
            <select id="lap-bulan">${BULAN.slice(1).map((b, i) =>
              `<option value="${i + 1}" ${bulan === i + 1 ? "selected" : ""}>${b}</option>`).join("")}</select></div>
          <div><label>Semester</label>
            <select id="lap-semester">
              <option value="I" ${bulan <= 6 ? "selected" : ""}>Semester I (Jan–Jun)</option>
              <option value="II" ${bulan > 6 ? "selected" : ""}>Semester II (Jul–Des)</option>
            </select></div>
          <div><label>Tahap</label>
            <select id="lap-tahap"><option value="">Semua tahap</option>
              ${S.tahap.map((t) => `<option value="${t.id}">${esc(t.nama)}</option>`).join("")}</select></div>
          <div><label>Tanggal laporan</label>
            <input type="date" id="lap-tanggal" value="${new Date().toISOString().slice(0, 10)}"></div>
          <div><label>Dari tanggal</label>
            <input type="date" id="lap-dari" value="${S.tahun}-${String(bulan).padStart(2, "0")}-01"></div>
          <div><label>Sampai tanggal</label>
            <input type="date" id="lap-sampai" value="${S.tahun}-${String(bulan).padStart(2, "0")}-${akhir}"></div>
          <div style="flex:1;min-width:240px"><label>Transaksi (untuk kuitansi / faktur)</label>
            <select id="lap-trx">${trxOpsi || `<option value="">belum ada transaksi</option>`}</select></div>
        </div>
        <div class="lap-panduan"><span class="lap-panduan-ikon">i</span><span>Laporan terbuka di tab baru.
          Gunakan tombol <b>Cetak / Simpan PDF</b>, lalu pilih “Simpan sebagai PDF” pada dialog cetak.</span></div>
      </div>
    </div>

    <div class="hal-tab" role="tablist" style="margin-top:18px">
      ${tab(0, "1. Buku Pembukuan")}
      ${tab(1, "2. Lampiran SPJ")}
      ${tab(2, "3. Dokumen LPJ")}
    </div>

    <div class="hal-panel" data-panel="0">
    ${bagian("▦", "Buku Pembukuan", "Catatan kas, bank, pajak, dan rekapitulasi.", [
      kartu("Buku Kas Umum", "BKU bulanan dengan saldo awal, penerimaan, pengeluaran, dan posisi akhir.",
        `<button class="tbl kecil" onclick="cetak('bku')">Buka BKU</button>`, "▤"),
      kartu("Buku Pembantu Kas Tunai", "Rincian arus uang tunai di bendahara.",
        `<button class="tbl kecil" onclick="cetak('bp-kas')">Buka</button>`, "▥"),
      kartu("Buku Pembantu Bank", "Rincian mutasi rekening bank lembaga.",
        `<button class="tbl kecil" onclick="cetak('bp-bank')">Buka</button>`, "▦"),
      kartu("Buku Pembantu Pajak", "Pajak dipotong dan disetor per jenis.",
        `<button class="tbl kecil" onclick="cetak('bp-pajak')">Buka</button>`, "▧"),
      kartu("Daftar Transaksi", "Semua transaksi dalam rentang tanggal parameter di atas.",
        `<button class="tbl kecil" onclick="cetak('daftar')">Buka</button>`, "≡"),
      kartu("Rekapitulasi Realisasi", "Rekap per tahap, per komponen, dan per rekening.",
        `<button class="tbl kecil" onclick="cetak('rekap')">Buka</button>`, "▩"),
    ].join(""))}
    </div>

    <div class="hal-panel" data-panel="1">
    ${bagian("▣", "Lampiran SPJ", "Bukti transaksi dan kelengkapan lampiran.", [
      kartu("Kuitansi Massal", "Semua kuitansi belanja pada rentang tanggal, satu halaman per kuitansi sesuai format LPJ BOS.",
        `<button class="tbl kecil" onclick="cetak('kuitansi-massal')">Cetak massal</button>`, "▤"),
      kartu("Kuitansi Satu Transaksi", "Kuitansi/bukti pembayaran atau penerimaan sesuai format LPJ BOS.",
        `<button class="tbl kecil" onclick="cetak('kuitansi',{id:el('lap-trx').value})">Cetak kuitansi</button>`, "▥"),
      kartu("Faktur / Nota Toko", "Rincian barang pada faktur untuk transaksi yang dipilih.",
        `<button class="tbl kecil" onclick="cetak('faktur',{id:el('lap-trx').value})">Cetak faktur</button>`, "▧"),
      kartu("Daftar Penerimaan Honor", "Rekap penerima honorarium beserta potongan PPh.",
        `<button class="tbl kecil" onclick="cetak('honor')">Cetak daftar honor</button>`, "≡"),
      kartu("Buku Aset / Inventaris", "Daftar barang inventaris yang dibeli dengan dana BOS.",
        `<button class="tbl kecil" onclick="cetak('aset')">Cetak buku aset</button>`, "▣"),
      kartu("Checklist Kelengkapan SPJ", "Daftar periksa berkas SPJ dengan status otomatis.",
        `<button class="tbl kecil" onclick="cetak('checklist')">Cetak checklist</button>`, "✓"),
    ].join(""))}
    </div>

    <div class="hal-panel" data-panel="2">
    ${bagian("◈", "Dokumen LPJ", "Cover, pernyataan, laporan, dan berkas pendukung.", [
      kartu("Cover LPJ", "Halaman muka laporan pertanggungjawaban sesuai format KOVER (NPSN, NSM, bank, NPWP).",
        `<button class="tbl kecil" onclick="cetak('cover')">Buka cover</button>`, "◈"),
      kartu("Surat Pernyataan Tanggung Jawab (SPTB)", "Formulir BOS-09 dengan rincian dana diterima, digunakan, dan sisa.",
        `<button class="tbl kecil" onclick="cetak('sptb')">Cetak SPTB</button>`, "▤"),
      kartu("Laporan Pertanggungjawaban (LPJ)", "Formulir BOS-10: laporan naratif penggunaan dana BOS.",
        `<button class="tbl kecil" onclick="cetak('lpj')">Cetak LPJ</button>`, "▥"),
      kartu("Surat Pengantar", "Surat pengantar penyampaian LPJ ke Kantor Kementerian Agama.",
        `<button class="tbl kecil" onclick="cetak('pengantar')">Cetak pengantar</button>`, "✉"),
      kartu("Lembar Verifikasi (Verval)", "Daftar berkas yang harus diverifikasi beserta status otomatis.",
        `<button class="tbl kecil" onclick="cetak('verval')">Cetak verval</button>`, "✓"),
      kartu("RKAM", "Rencana Kegiatan dan Anggaran Madrasah: sumber dana dan penggunaan per komponen.",
        `<button class="tbl kecil" onclick="cetak('rkam')">Cetak RKAM</button>`, "▦"),
      kartu("Rekap + Cover", "Buka keduanya berurutan untuk dilampirkan.",
        `<button class="tbl kecil" onclick="cetak('cover')">Cover</button>
         <button class="tbl kecil" onclick="cetak('rekap')">Rekap</button>`, "◩"),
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
    if (el("lap-semester")) el("lap-semester").value = S.lapBulan <= 6 ? "I" : "II";
  };

  pilihLaporanTab(aktif);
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

function cetak(jenis, tambahan = {}) {
  const p = new URLSearchParams();
  p.set("tahun", S.tahun);
  p.set("balik", S.view || "dashboard");
  if (el("lap-bulan")) p.set("bulan", el("lap-bulan").value);
  if (el("lap-semester")) p.set("semester", el("lap-semester").value);
  if (el("lap-tanggal")) p.set("tanggal", el("lap-tanggal").value);
  if (el("lap-tahap") && el("lap-tahap").value) p.set("tahap_id", el("lap-tahap").value);
  if (el("lap-dari")) p.set("dari", el("lap-dari").value);
  if (el("lap-sampai")) p.set("sampai", el("lap-sampai").value);
  if (jenis === "kuitansi" && !tambahan.id && el("lap-trx")) tambahan.id = el("lap-trx").value;
  if (jenis === "faktur" && !tambahan.id && el("lap-trx")) tambahan.id = el("lap-trx").value;
  Object.entries(tambahan).forEach(([k, v]) => { if (v) p.set(k, v); });
  window.open("/cetak/" + jenis + "?" + p.toString(), "_blank");
}

function eksporExcel() {
  toast("Menyiapkan berkas Excel…");
  window.location = "/api/ekspor?tahun=" + S.tahun;
}

/* ---------------------------------------------------------- tahap/sumber -- */
async function viewTahap() {
  const barisTahap = S.tahap.map((t) => `
    <tr>
      <td><input type="text" class="th-nama" data-id="${t.id}" value="${esc(t.nama)}"></td>
      <td style="width:90px"><input type="number" class="th-urut" data-id="${t.id}" value="${t.urut}"></td>
      <td><input type="text" class="th-ket" data-id="${t.id}" value="${esc(t.ket || "")}"></td>
      <td class="c k" style="width:150px">
        <button class="tautan" onclick="simpanTahap(${t.id})">Simpan</button>
        <button class="tautan hapus" onclick="hapusTahap(${t.id})">Hapus</button>
      </td>
    </tr>`).join("");
  const barisSumber = S.sumber.map((s) => `
    <tr>
      <td><input type="text" class="su-nama" data-id="${s.id}" value="${esc(s.nama)}"></td>
      <td style="width:90px"><input type="number" class="su-urut" data-id="${s.id}" value="${s.urut}"></td>
      <td class="c k" style="width:150px">
        <button class="tautan" onclick="simpanSumber(${s.id})">Simpan</button>
        <button class="tautan hapus" onclick="hapusSumber(${s.id})">Hapus</button>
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
          <table class="tabel compact">
            <thead><tr><th>Nama</th><th>Urut</th><th>Keterangan</th><th></th></tr></thead>
            <tbody>${barisTahap || `<tr><td colspan="4" class="kosong">Belum ada tahap.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
      <div class="kartu">
        <div class="kepala"><h2>Sumber Dana</h2>
          <div class="kanan"><button class="tbl kecil" onclick="tambahSumber()">+ Sumber</button></div></div>
        <div class="badan">
          <div class="info-kecil" style="margin-bottom:10px">Biasanya cukup “BOS Pusat”. Tambahkan
            bila ada sumber lain (BOS Daerah, BOP, dsb.).</div>
          <table class="tabel compact">
            <thead><tr><th>Nama</th><th>Urut</th><th></th></tr></thead>
            <tbody>${barisSumber || `<tr><td colspan="3" class="kosong">Belum ada sumber.</td></tr>`}</tbody>
          </table>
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
          <div class="form-grid" style="margin-top:16px">
            ${f("nama", "Nama Lembaga", l.nama, "penuh")}
            ${f("jenjang", "Jenjang (MI/MTs/MA/RA/PKPPS)", l.jenjang)}
            ${f("npsn", "NPSN", l.npsn)}
            ${f("nsm", "NSM", l.nsm)}
            ${f("tahun", "Tahun Anggaran", l.tahun)}
            ${f("tempat", "Kota / Kecamatan (tanda tangan)", l.tempat)}
            ${f("alamat", "Alamat", l.alamat)}
            ${f("desa", "Desa / Gampong", l.desa)}
            ${f("kecamatan", "Kecamatan", l.kecamatan)}
            ${f("kabupaten", "Kabupaten / Kota", l.kabupaten)}
            ${f("provinsi", "Provinsi", l.provinsi)}
            ${f("telepon", "Telepon", l.telepon)}
            ${f("email", "Email", l.email)}
            ${f("website", "Website / Blog", l.website)}
            ${f("npwp", "NPWP", l.npwp)}
            ${f("kepala", "Nama Kepala", l.kepala)}
            ${f("nip_kepala", "NIP Kepala", l.nip_kepala)}
            ${f("bendahara", "Nama Bendahara", l.bendahara)}
            ${f("nip_bendahara", "NIP Bendahara", l.nip_bendahara)}
            ${f("kop", "Jenis Lembaga (cadangan kop)", l.kop, "penuh")}
          </div>
          <div class="judul-bagian" style="margin-top:18px">Logo Kop Surat</div>
          <div class="form-grid">
            <label class="lapangan penuh"><span>Logo (PNG / JPG)</span>
              <div class="dua">
                <input type="file" id="l-logo-file" accept="image/png,image/jpeg,image/webp">
                <button type="button" class="tbl putih kecil" style="flex:0 0 auto"
                  onclick="hapusLogo()">Hapus logo</button>
              </div>
              <div class="bantu">Logo disimpan sebagai cadangan; laporan saat ini
                dicetak tanpa kop surat. Gambar otomatis diperkecil.</div>
              <div id="l-logo-pratinjau">${l.logo
                ? `<img src="${esc(l.logo)}" alt="Logo" style="max-height:70px;margin-top:8px">`
                : ""}</div>
              <input type="hidden" id="l-logo" value="${esc(l.logo || "")}">
            </label>
          </div>
        </div>

        <div class="hal-panel" data-panel="1">
          <div class="form-grid" style="margin-top:16px">
            ${f("bank", "Nama Bank", l.bank)}
            ${f("no_rekening", "No. Rekening", l.no_rekening)}
            ${f("nama_rekening", "Nama Rekening", l.nama_rekening)}
            ${f("yayasan", "Nama Yayasan", l.yayasan)}
            ${f("ketua_yayasan", "Ketua Yayasan", l.ketua_yayasan)}
            ${f("ketua_komite", "Ketua Komite", l.ketua_komite)}
            ${f("satker", "Kantor Kemenag (Satker)", l.satker)}
            ${f("ppk", "Nama PPK", l.ppk)}
            ${f("no_penerimaan", "No. Bukti Penerimaan Dana", l.no_penerimaan)}
            ${f("no_sppb", "No. SPPB / Perjanjian Kerja Sama", l.no_sppb)}
            ${f("no_surat_pengantar", "No. Surat Pengantar", l.no_surat_pengantar)}
          </div>
        </div>

        <div class="hal-panel" data-panel="2">
          <div class="form-grid" style="margin-top:16px">
            ${f("pengawas", "Nama Pengawas", l.pengawas)}
            ${f("nip_pengawas", "NIP Pengawas", l.nip_pengawas)}
            ${f("verifikator1", "Verifikator I", l.verifikator1)}
            ${f("nip_verifikator1", "NIP Verifikator I", l.nip_verifikator1)}
            ${f("verifikator2", "Verifikator II", l.verifikator2)}
            ${f("nip_verifikator2", "NIP Verifikator II", l.nip_verifikator2)}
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

async function viewData() {
  let log = [];
  let cadangan = [];
  let folder = "data/backup";
  try {
    const [l, b] = await Promise.all([api("/log"), api("/backup")]);
    log = l;
    cadangan = b.daftar || [];
    folder = b.folder || folder;
  } catch (e) { toast(e.message, true); }

  const barisCadangan = cadangan.map((b) => {
    const jenis = b.keamanan ? "sebelum pulih" : (b.otomatis ? "otomatis" : "manual");
    const warna = b.keamanan ? "merah" : (b.otomatis ? "abu" : "hijau");
    return `<tr>
      <td class="k">${esc(b.waktu)}</td>
      <td><span class="lencana ${warna}">${jenis}</span> ${esc(b.berkas)}</td>
      <td class="n">${ukuranBerkas(b.ukuran)}</td>
      <td class="n"><button class="tbl putih kecil"
        onclick="pulihkanBackup('${esc(b.berkas)}')">Pulihkan</button></td>
    </tr>`;
  }).join("");

  const barisLog = log.map((x) => `<tr><td class="k">${esc(x.waktu)}</td>
    <td><span class="lencana abu">${esc(x.aksi)}</span></td><td>${esc(x.detail || "")}</td></tr>`).join("");

  el("isi").innerHTML = `
    <div class="kartu">
      <div class="kepala"><h2>Cadangan (backup)</h2>
        <div class="ket">${cadangan.length} berkas cadangan</div></div>
      <div class="badan">
        <div class="info-kecil">Cadangan <b>otomatis</b> dibuat sebelum setiap perubahan data
          (paling sering satu kali per dua menit). Cadangan <b>manual</b> dibuat dengan tombol
          di bawah. Folder: <code>${esc(folder)}</code>.</div>
        <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
          <button class="tbl" onclick="buatBackup()">Buat cadangan sekarang</button>
          <button class="tbl putih" onclick="viewData()">Muat ulang daftar</button>
        </div>
      </div>
      <div class="badan tanpa"><div class="tabel-bungkus">
        <table class="tabel compact">
          <thead><tr><th style="width:160px">Waktu</th><th>Berkas</th>
            <th style="width:90px" class="n">Ukuran</th><th style="width:110px"></th></tr></thead>
          <tbody>${barisCadangan || `<tr><td colspan="4" class="kosong">Belum ada cadangan.</td></tr>`}</tbody>
        </table>
      </div></div>
    </div>
    <div class="kartu" style="margin-top:18px"><div class="badan">
      <div class="nama b" style="font-size:16px;margin-bottom:6px">Ekspor Excel</div>
      <div class="info-kecil">Mengunduh satu berkas .xlsx berisi ringkasan, BKU, tiga buku
        pembantu, realisasi per rekening, referensi rekening, transaksi, dan aset.</div>
      <div style="margin-top:14px"><button class="tbl emas" onclick="eksporExcel()">Unduh Excel ${S.tahun}</button></div>
    </div></div>
    <div class="kartu" style="margin-top:18px">
      <div class="kepala"><h2>Riwayat Perubahan</h2><div class="ket">200 aktivitas terakhir</div></div>
      <div class="badan tanpa"><div class="tabel-bungkus">
        <table class="tabel compact">
          <thead><tr><th style="width:160px">Waktu</th><th style="width:110px">Aksi</th><th>Detail</th></tr></thead>
          <tbody>${barisLog || `<tr><td colspan="3" class="kosong">Belum ada aktivitas.</td></tr>`}</tbody>
        </table>
      </div></div>
    </div>`;
}

async function buatBackup() {
  try {
    const d = await api("/backup", { method: "POST" });
    toast("Cadangan dibuat: " + (d.berkas || "-").split(/[\\/]/).pop());
    await viewData();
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
    await api("/backup/pulihkan", { method: "POST", body: JSON.stringify({ berkas }) });
    await boot();
    await viewData();
    toast("Data dipulihkan dari " + berkas + ".");
  } catch (e) { toast(e.message, true); }
}

/* ----------------------------------------------------------------- modal -- */
function bukaModal(judul, isi, opsi = {}) {
  const m = el("modal");
  m.className = "modal" + (opsi.lebar ? " lebar" : "");
  m.innerHTML = `
    <div class="kotak">
      <div class="kepala"><h3>${esc(judul)}</h3>
        <button class="tutup" onclick="tutupModal()" aria-label="Tutup">×</button></div>
      <div class="badan">${isi}</div>
      <div class="kaki">
        <button class="tbl putih" onclick="tutupModal()">Batal</button>
        ${opsi.simpan ? `<button class="tbl" id="btn-modal-simpan">${esc(opsi.teks || "Simpan")}</button>` : ""}
      </div>
    </div>`;
  m.onclick = (e) => { if (e.target === m) tutupModal(); };
  const btn = el("btn-modal-simpan");
  if (btn && opsi.simpan) {
    btn.onclick = async () => {
      btn.disabled = true;
      const teks = btn.textContent;
      btn.textContent = "Menyimpan…";
      try {
        await opsi.simpan();
        tutupModal();
        await boot();
        await render();
      } catch (e) {
        toast(e.message, true);
        btn.disabled = false;
        btn.textContent = teks;
      }
    };
  }
}

function tutupModal() {
  const m = el("modal");
  m.className = "modal-tutup";
  m.innerHTML = "";
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && el("modal").className.includes("modal")) tutupModal();
});

/* ------------------------------------------------------------------ init -- */
document.querySelectorAll("#nav button").forEach((b) => {
  b.onclick = () => gantiView(b.dataset.view);
});
el("pilih-tahun").onchange = async (e) => {
  S.tahun = Number(e.target.value);
  S.trx = []; S.pagu = []; S.rekening = null; S.lapBulan = null;
  await boot();
  await gantiView(S.view);
};
el("btn-tambah").onclick = () => formTransaksi();

const viewAwal = new URLSearchParams(location.search).get("view");
boot().then(() => gantiView(JUDUL[viewAwal] ? viewAwal : "dashboard"));
