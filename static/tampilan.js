/* tampilan.js — pengalih antara tampilan awal dan tampilan baru (redesign).
 *
 * Default: tampilan awal. Pilihan disimpan di localStorage agar bertahan
 * setelah reload. Halaman awal berada di "/" dan tampilan baru di
 * "/baru/index.html"; keduanya memuat berkas ini di <head>.
 */
(function () {
  "use strict";

  var KUNCI = "bos-tampilan";
  var html = document.documentElement;
  var mode = html.getAttribute("data-tampilan") || "awal";
  var tujuanBaru = "/baru/index.html";
  var tujuanAwal = "/";

  function baca() {
    try { return localStorage.getItem(KUNCI); } catch (e) { return null; }
  }

  function tulis(nilai) {
    try { localStorage.setItem(KUNCI, nilai); } catch (e) { /* abaikan */ }
  }

  var tersimpan = baca();
  var sambungan = location.search + location.hash;

  if (mode === "awal" && tersimpan === "baru") {
    location.replace(tujuanBaru + sambungan);
    return;
  }
  if (mode === "baru" && tersimpan === "awal") {
    location.replace(tujuanAwal + sambungan);
    return;
  }

  function pasang() {
    var tombol = document.getElementById("btn-tampilan");
    if (!tombol) return;
    tombol.addEventListener("click", function () {
      var keBaru = mode !== "baru";
      tulis(keBaru ? "baru" : "awal");
      location.replace((keBaru ? tujuanBaru : tujuanAwal) +
        location.search + location.hash);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", pasang);
  } else {
    pasang();
  }
})();
