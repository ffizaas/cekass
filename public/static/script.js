// ============================================================
// script.js — Cek Kewajaran Harga
// ============================================================
const searchInput = document.getElementById("search");
const suggestionsBox = document.getElementById("suggestions");
const satuanHint = document.getElementById("satuan-hint");
const hargaInput = document.getElementById("harga");
const btnCheck = document.getElementById("btn-check");
const resultZone = document.getElementById("result-zone");

const tallyTotal = document.getElementById("tally-total");
const tallyOk = document.getElementById("tally-ok");
const tallyBad = document.getElementById("tally-bad");
const ledgerBody = document.getElementById("ledger-body");
const ledgerEmpty = document.getElementById("ledger-empty");
const btnReset = document.getElementById("btn-reset");
const btnExport = document.getElementById("btn-export");

const ICON_CHECK =
  '<svg viewBox="0 0 24 24" fill="none"><path d="M5 13l4 4L19 7" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const ICON_ALERT =
  '<svg viewBox="0 0 24 24" fill="none"><path d="M12 8v5M12 16.5h.01M10.6 3.9L2.9 17.5c-.5.9.1 2 1.1 2h16c1 0 1.6-1.1 1.1-2L13.4 3.9c-.5-.9-1.7-.9-2.2 0z" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg>';

let selectedItem = null; // komoditas yang lagi dipilih (data lengkap)
let debounceTimer = null; // buat nunda request pas user masih ngetik

// ----------------------------------------------------------------
// Riwayat disimpan ke localStorage biar TETAP ADA pas pindah menu lain
// (tiap menu di app ini reload halaman baru dari Flask, jadi variabel JS
// biasa bakal ke-reset). localStorage khusus per-browser di komputer ini
// -- tetap bukan dikirim/disimpan ke server, cuma "nempel" di browser.
// ----------------------------------------------------------------
const RIWAYAT_STORAGE_KEY = "riwayat-cek-kewajaran";

function muatRiwayat() {
  try {
    const raw = localStorage.getItem(RIWAYAT_STORAGE_KEY);
    if (!raw) return [];
    const data = JSON.parse(raw);
    // waktu disimpan sebagai string ISO di JSON -- balikin jadi Date lagi
    return data.map((r) => ({ ...r, waktu: new Date(r.waktu) }));
  } catch (e) {
    console.error("Gagal memuat riwayat dari localStorage:", e);
    return [];
  }
}

function simpanRiwayat() {
  try {
    localStorage.setItem(RIWAYAT_STORAGE_KEY, JSON.stringify(riwayat));
  } catch (e) {
    console.error("Gagal menyimpan riwayat ke localStorage:", e);
  }
}
let riwayat = muatRiwayat(); // riwayat lintas menu -- disimpan di localStorage browser
renderRiwayat(); // tampilkan langsung begitu halaman dibuka

function formatRupiah(angka) {
  return "Rp" + Number(angka).toLocaleString("id-ID");
}

// Escape teks sebelum ditaruh di innerHTML -- jaga-jaga kalau suatu saat
// data komoditas bisa berisi karakter HTML (bukan cuma dari file statis).
function escapeHtml(teks) {
  const div = document.createElement("div");
  div.textContent = String(teks);
  return div.innerHTML;
}

// ----------------------------------------------------------------
// 1. Search-as-you-type (debounce 200ms)
// ----------------------------------------------------------------
searchInput.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  const query = searchInput.value.trim();

  selectedItem = null;
  resetForm();

  if (query.length < 2) {
    suggestionsBox.classList.add("hidden");
    return;
  }
  debounceTimer = setTimeout(() => cariKomoditas(query), 200);
});

async function cariKomoditas(query) {
  const res = await fetch(`/api/komoditas?q=${encodeURIComponent(query)}`);
  const hasil = await res.json();
  tampilkanSaran(hasil);
}

function tampilkanSaran(daftar) {
  suggestionsBox.innerHTML = "";
  if (daftar.length === 0) {
    suggestionsBox.innerHTML = `<div class="suggestion-empty">Komoditas tidak ditemukan. Coba kata kunci lain.</div>`;
    suggestionsBox.classList.remove("hidden");
    return;
  }
  daftar.forEach((item) => {
    const div = document.createElement("div");
    div.className = "suggestion-item";
    div.textContent = item.Nama;
    div.addEventListener("click", () => pilihKomoditas(item));
    suggestionsBox.appendChild(div);
  });
  suggestionsBox.classList.remove("hidden");
}

function pilihKomoditas(item) {
  selectedItem = item;
  searchInput.value = item.Nama;
  suggestionsBox.classList.add("hidden");

  satuanHint.innerHTML = `
    <div class="hint-row">Satuan: <b>${item.Satuan}</b></div>
    <div class="hint-row">Rentang referensi ${formatRupiah(item.Min)} &ndash; ${formatRupiah(item.Max)}</div>
  `;

  hargaInput.disabled = false;
  hargaInput.value = "";
  hargaInput.focus();
  btnCheck.disabled = false;
}

function resetForm() {
  satuanHint.innerHTML = '<div class="hint-row">Satuan: &mdash;</div>';
  hargaInput.disabled = true;
  hargaInput.value = "";
  btnCheck.disabled = true;
}

// ----------------------------------------------------------------
// 2. Format otomatis titik ribuan saat ngetik harga
// ----------------------------------------------------------------
hargaInput.addEventListener("input", () => {
  const angka = hargaInput.value.replace(/\D/g, "");
  hargaInput.value = angka === "" ? "" : Number(angka).toLocaleString("id-ID");
});

// ----------------------------------------------------------------
// 3. Tombol "Periksa Kewajaran Harga"
// ----------------------------------------------------------------
btnCheck.addEventListener("click", cekKewajaran);
hargaInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !btnCheck.disabled) cekKewajaran();
});

async function cekKewajaran() {
  const angkaHarga = hargaInput.value.replace(/\D/g, "");
  if (!selectedItem || angkaHarga === "") return;
  if (btnCheck.disabled) return; // lagi diproses, jangan tembak request lagi

  btnCheck.disabled = true;
  try {
    const res = await fetch(
      `/api/cek?label=${encodeURIComponent(selectedItem.Label)}&harga=${encodeURIComponent(angkaHarga)}`,
    );
    if (!res.ok) return;

    const data = await res.json();
    renderHasil(data);
    catatRiwayat(data);
  } finally {
    btnCheck.disabled = false;
  }
}

function renderHasil(data) {
  const isOk = data.wajar;
  resultZone.innerHTML =
    '<div class="stamp ' +
    (isOk ? "ok" : "bad") +
    '">' +
    (isOk ? ICON_CHECK : ICON_ALERT) +
    "</div>" +
    '<div class="result-detail">' +
    '<span class="komname">' +
    escapeHtml(data.nama) +
    " &mdash; " +
    (isOk ? "Wajar" : "Perlu Konfirmasi") +
    "</span>" +
    'Harga dilaporkan: <b class="mono">' +
    formatRupiah(data.harga) +
    "</b> / " +
    data.satuan +
    "<br>" +
    '<span class="range">Rentang wajar: ' +
    '<span class="mono">';
  formatRupiah(data.min) +
    " – " +
    formatRupiah(data.max) +
    "</span><br>" +
    (isOk
      ? "Harga berada dalam rentang referensi. Tidak perlu tindak lanjut."
      : "Harga di luar rentang referensi. Konfirmasi ulang ke responden sebelum entri final.") +
    "</div>";
}

// ----------------------------------------------------------------
// 4. Riwayat sesi ini: tally + ledger (di memori JS, gak dikirim ke server)
// ----------------------------------------------------------------
function catatRiwayat(data) {
  // Cegah double input: kalau komoditas & harga PERSIS SAMA dengan entri
  // terakhir di riwayat, jangan dicatat dobel (biasanya kejadian karena
  // tombol diklik berkali-kali buat data yang sama).
  const terakhir = riwayat[riwayat.length - 1];
  if (
    terakhir &&
    terakhir.nama === data.nama &&
    terakhir.harga === data.harga
  ) {
    return;
  }

  riwayat.push({
    nama: data.nama,
    harga: data.harga,
    satuan: data.satuan,
    min: data.min,
    max: data.max,
    status: data.wajar ? "ok" : "bad",
    waktu: new Date(),
  });
  simpanRiwayat();
  renderRiwayat();
}

function renderRiwayat() {
  const total = riwayat.length;
  const bad = riwayat.filter((r) => r.status === "bad").length;
  tallyTotal.textContent = total;
  tallyOk.textContent = total - bad;
  tallyBad.textContent = bad;
  btnExport.disabled = total === 0;

  ledgerBody.innerHTML = "";
  if (riwayat.length === 0) {
    ledgerEmpty.style.display = "block";
    return;
  }
  ledgerEmpty.style.display = "none";
  riwayat
    .slice()
    .reverse()
    .forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML =
        "<td>" +
        escapeHtml(r.nama) +
        "</td>" +
        "<td>" +
        formatRupiah(r.harga) +
        "</td>" +
        '<td class="right"><span class="status-pill ' +
        r.status +
        '">' +
        (r.status === "ok" ? "Wajar" : "Konfirmasi") +
        "</span></td>";
      ledgerBody.appendChild(tr);
    });
}

btnReset.addEventListener("click", () => {
  riwayat = [];
  simpanRiwayat();
  renderRiwayat();
});

// ----------------------------------------------------------------
// 5. Ekspor riwayat sesi ini ke file Excel (.xlsx) pakai SheetJS.
//    Riwayat cuma ada di memori browser (lihat komentar di deklarasi
//    `riwayat` di atas), jadi ini satu-satunya cara petugas nyimpen
//    bukti pemeriksaan hari itu sebelum browser ditutup/di-refresh.
// ----------------------------------------------------------------
btnExport.addEventListener("click", () => {
  if (riwayat.length === 0) return;

  const baris = riwayat.map((r, i) => ({
    No: i + 1,
    Tanggal: r.waktu.toLocaleDateString("id-ID", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    }),
    Waktu: r.waktu.toLocaleTimeString("id-ID", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }),
    Komoditas: r.nama,
    Satuan: r.satuan,
    "Harga Dilaporkan (Rp)": r.harga,
    "Batas Wajar Min (Rp)": r.min,
    "Batas Wajar Max (Rp)": r.max,
    Status: r.status === "ok" ? "Wajar" : "Perlu Konfirmasi",
  }));

  const ws = XLSX.utils.json_to_sheet(baris);
  ws["!cols"] = [
    { wch: 4 },
    { wch: 12 },
    { wch: 10 },
    { wch: 32 },
    { wch: 10 },
    { wch: 18 },
    { wch: 16 },
    { wch: 16 },
    { wch: 16 },
  ];

  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, "Rekap Cek Kewajaran");

  const stempelTanggal = new Date().toISOString().slice(0, 10);
  XLSX.writeFile(wb, `rekap-cek-kewajaran-${stempelTanggal}.xlsx`);
});

// ----------------------------------------------------------------
// Tutup dropdown saran kalau klik di luar search box
// ----------------------------------------------------------------
document.addEventListener("click", (e) => {
  if (!e.target.closest(".search-wrap")) {
    suggestionsBox.classList.add("hidden");
  }
});
