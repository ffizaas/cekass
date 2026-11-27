// Data komoditas versi AKTIF sudah di-embed langsung dari server.
// Versi LAIN (riwayat) diambil on-demand lewat /api/referensi/<nama_file>.
const DATA_AKTIF = JSON.parse(
  document.getElementById("komoditas-data").textContent,
);

const searchInput = document.getElementById("k-search");
const tbody = document.getElementById("k-body");
const countText = document.getElementById("k-count");
const versiSelect = document.getElementById("k-versi-select");

let dataSaatIni = DATA_AKTIF; // data yang sedang ditampilkan

function formatRupiah(angka) {
  return "Rp " + Number(angka).toLocaleString("id-ID");
}

function escapeHtml(teks) {
  const div = document.createElement("div");
  div.textContent = String(teks);
  return div.innerHTML;
}

function render() {
  const keyword = searchInput.value.trim().toLowerCase();

  const hasil = dataSaatIni
    .filter((item) => item.Nama.toLowerCase().includes(keyword))
    .sort((a, b) =>
      a.Nama.localeCompare(b.Nama, "id", { sensitivity: "base" }),
    );

  tbody.innerHTML = "";

  if (hasil.length === 0) {
    tbody.innerHTML = `<tr><td colspan="3" class="k-empty">Tidak ada komoditas yang cocok dengan kata kunci tersebut</td></tr>`;
  } else {
    hasil.forEach((item) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${escapeHtml(item.Nama)}</td>
        <td>${escapeHtml(item.Satuan)}</td>
        <td class="right">${formatRupiah(item.Min)} – ${formatRupiah(item.Max)}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  countText.textContent = `Menampilkan ${hasil.length} dari ${dataSaatIni.length} komoditas`;
}

// ----------------------------------------------------------------
// Ganti versi data saat dropdown diubah.
// ----------------------------------------------------------------
async function gantiVersi(namaFile) {
  if (namaFile === "aktif") {
    dataSaatIni = DATA_AKTIF;
    render();
    return;
  }

  // Tampilkan loading sementara
  tbody.innerHTML = `<tr><td colspan="3" class="k-empty">Memuat data versi...</td></tr>`;
  countText.textContent = "";

  try {
    const res = await fetch(`/api/referensi/${encodeURIComponent(namaFile)}`);
    if (!res.ok) throw new Error("Gagal memuat versi data.");
    dataSaatIni = await res.json();
    render();
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="3" class="k-empty">${escapeHtml(err.message)}</td></tr>`;
    countText.textContent = "";
  }
}

// --- PERBAIKAN: Pastikan dropdown ada sebelum memasang event ---
if (versiSelect) {
  versiSelect.addEventListener("change", (e) => gantiVersi(e.target.value));
}

searchInput.addEventListener("input", render);

render();
