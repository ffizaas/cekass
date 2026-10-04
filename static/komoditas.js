// Data komoditas sudah di-embed langsung dari server (lihat komoditas.html),
// jadi gak perlu request API terpisah -- cukup sekali load pas halaman dibuka.
const DATA = JSON.parse(document.getElementById("komoditas-data").textContent);

const searchInput = document.getElementById("k-search");
const tbody = document.getElementById("k-body");
const countText = document.getElementById("k-count");

function formatRupiah(angka) {
  return "Rp " + Number(angka).toLocaleString("id-ID");
}

// Escape teks sebelum ditaruh di innerHTML -- jaga-jaga kalau suatu saat
// data komoditas bisa berisi karakter HTML (bukan cuma dari file statis).
function escapeHtml(teks) {
  const div = document.createElement("div");
  div.textContent = String(teks);
  return div.innerHTML;
}

function render() {
  const keyword = searchInput.value.trim().toLowerCase();

  const hasil = DATA.filter((item) =>
    item.Nama.toLowerCase().includes(keyword),
  ).sort((a, b) => a.Nama.localeCompare(b.Nama, "id", { sensitivity: "base" }));

  tbody.innerHTML = "";

  if (hasil.length === 0) {
    tbody.innerHTML = `<tr><td colspan="3" class="k-empty">Tidak ada komoditas yang cocok dengan kata kunci tersebut</td></tr>`;
  } else {
    hasil.forEach((item) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${escapeHtml(item.Nama)}</td>
        <td>${escapeHtml(item.Satuan)}</td>
        <td class="right mono">${formatRupiah(item.Min)} – ${formatRupiah(item.Max)}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  countText.textContent = `Menampilkan ${hasil.length} dari ${DATA.length} komoditas`;
}

searchInput.addEventListener("input", render);

render();
