// ============================================================
// prediksi.js — Prediksi Harga Komoditas
// ============================================================

// Daftar komoditas sudah di-embed dari server (lihat prediksi.html),
// jadi gak perlu request API terpisah buat isi dropdown.
const DAFTAR_KOMODITAS = JSON.parse(
  document.getElementById("pred-komoditas-data").textContent,
);
const GRUP_DARI_NAMA = new Map(DAFTAR_KOMODITAS.map((k) => [k.nama, k.grup]));

const selGrup = document.getElementById("pred-grup");
const selKomoditas = document.getElementById("pred-komoditas");
const sliderHari = document.getElementById("pred-hari");
const labelHari = document.getElementById("pred-hari-label");
const btnPrediksi = document.getElementById("btn-prediksi");
const summaryZone = document.getElementById("pred-summary-zone");
const chartWrap = document.getElementById("pred-chart-wrap");
const chartCanvas = document.getElementById("pred-chart");
const cardsWrap = document.getElementById("pred-cards-wrap");
const cardsTitle = document.getElementById("pred-cards-title");
const arahLabel = document.getElementById("pred-arah-label");

let sudahAdaHasil = false; // true setelah prediksi pertama berhasil dijalankan
let debounceSlider = null;

function formatRupiah(angka) {
  return "Rp" + Number(angka).toLocaleString("id-ID");
}
function formatTanggalDataTerakhir(iso) {
  if (!iso) return "Tidak tersedia";

  const [tahun, bulan, hari] = iso.split("-");
  return `${hari}-${bulan}-${tahun}`;
}

function tampilkanTanggalDataTerakhir(tanggal) {
  const el = document.getElementById("last-data-date");
  if (!el) return;

  el.textContent = formatTanggalDataTerakhir(tanggal);
}

// Escape teks sebelum ditaruh di innerHTML -- sama kayak di script.js.
function escapeHtml(teks) {
  const div = document.createElement("div");
  div.textContent = String(teks);
  return div.innerHTML;
}

// ----------------------------------------------------------------
// 1. Isi dropdown kelompok & komoditas
// ----------------------------------------------------------------
function populateGrup() {
  const grupSet = [...new Set(DAFTAR_KOMODITAS.map((k) => k.grup))];
  selGrup.innerHTML =
    '<option value="" disabled selected>— Pilih kelompok —</option>' +
    grupSet.map((g) => `<option value="${g}">${g}</option>`).join("");
}

function populateKomoditas() {
  const grup = selGrup.value;

  if (!grup) {
    selKomoditas.innerHTML =
      '<option value="" disabled selected>— Pilih kelompok dulu —</option>';
    selKomoditas.disabled = true;
    btnPrediksi.disabled = true;
    return;
  }

  selKomoditas.innerHTML = DAFTAR_KOMODITAS.filter((k) => k.grup === grup)
    .map((k) => `<option value="${k.nama}">${k.nama}</option>`)
    .join("");
  selKomoditas.disabled = false;
  btnPrediksi.disabled = !selKomoditas.value;
}

function pilihKomoditasDanJalankan(nama) {
  const grup = GRUP_DARI_NAMA.get(nama);
  if (!grup) return;
  selGrup.value = grup;
  populateKomoditas();
  selKomoditas.value = nama;
  jalankanPrediksi();
  document
    .getElementById("pred-chart-wrap")
    .scrollIntoView({ behavior: "smooth", block: "nearest" });
}

selGrup.addEventListener("change", populateKomoditas);
selKomoditas.addEventListener("change", () => {
  btnPrediksi.disabled = !selKomoditas.value;
});
populateGrup();

// ----------------------------------------------------------------
// 2. Dropdown jangka hari prediksi (1–14 hari kerja)
// ----------------------------------------------------------------
function labelJangka(hari) {
  return `${hari} hari kerja`;
}

sliderHari.addEventListener("change", () => {
  labelHari.textContent = labelJangka(sliderHari.value);
  // Kalau sudah pernah ada hasil sebelumnya, ganti jangka langsung
  // menghitung ulang (debounce dikit biar gak nembak API berturut-turut).
  if (sudahAdaHasil) {
    clearTimeout(debounceSlider);
    debounceSlider = setTimeout(jalankanPrediksi, 350);
  }
});

// ----------------------------------------------------------------
// 3. Daftar "naik/turun tertinggi" (ringkasan semua komoditas)
//    -- barisnya bisa diklik buat langsung lihat detailnya.
// ----------------------------------------------------------------
function renderMoverList(containerId, items, tanda) {
  const wrap = document.getElementById(containerId);
  if (!items.length) {
    wrap.innerHTML =
      '<div class="dash-empty">Tidak ada komoditas dengan tren ini.</div>';
    return;
  }
  wrap.innerHTML = items
    .map(
      (it) => `
    <button type="button" class="dash-list-row" data-nama="${escapeHtml(it.nama)}">
      <span>${escapeHtml(it.nama)}</span>
      <span class="status-pill ${tanda === "naik" ? "bad" : "ok"}">
        ${tanda === "naik" ? "&#9650;" : "&#9660;"} ${Math.abs(it.persen_perubahan)}%
      </span>
    </button>`,
    )
    .join("");
  wrap.querySelectorAll(".dash-list-row").forEach((row) => {
    row.addEventListener("click", () =>
      pilihKomoditasDanJalankan(row.dataset.nama),
    );
  });
}

async function loadRingkasan() {
  try {
    const res = await fetch("/api/prediksi/ringkasan");
    const data = await res.json();
    renderMoverList("mover-naik", data.naik_tertinggi, "naik");
    renderMoverList("mover-turun", data.turun_tertinggi, "turun");
  } catch (e) {
    console.error("Gagal memuat ringkasan prediksi", e);
    document.getElementById("mover-naik").innerHTML =
      '<div class="dash-empty">Gagal memuat data.</div>';
    document.getElementById("mover-turun").innerHTML =
      '<div class="dash-empty">Gagal memuat data.</div>';
  }
}
loadRingkasan();

// ----------------------------------------------------------------
// 4. Grafik historis + prediksi — SVG interaktif (hover tooltip,
//    crosshair, garis animasi masuk) tanpa library eksternal.
// ----------------------------------------------------------------
const CHART_W = 700;
const CHART_H = 240;
const CHART_PAD_L = 54;
const CHART_PAD_R = 12;
const CHART_PAD_T = 14;
const CHART_PAD_B = 26;

function buatTooltipEl() {
  let tip = chartCanvas.querySelector(".chart-tooltip");
  if (!tip) {
    tip = document.createElement("div");
    tip.className = "chart-tooltip";
    chartCanvas.appendChild(tip);
  }
  return tip;
}

function formatTanggalAngka(iso) {
  if (!iso) return "—";
  const [tahun, bulan, hari] = iso.split("-");
  return `${hari}/${bulan}/${tahun}`;
}

function formatTanggalPendek(iso) {
  if (!iso) return "—";
  const [tahun, bulan, hari] = iso.split("-");
  const namaBulan = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
  ];
  return `${parseInt(hari)} ${namaBulan[parseInt(bulan) - 1]} ${tahun}`;
}

// Kurva halus yang tetap lewat PERSIS di semua titik data (bukan cuma
// "kelihatan mulus" doang) -- pakai interpolasi Hermite monotone (mirip
// curveMonotoneX di d3). Dipilih daripada spline biasa (Catmull-Rom)
// karena data harga ini banyak bagian datar lalu tiba-tiba lompat; spline
// biasa bisa "overshoot" (melengkung ngelewatin nilai aslinya sebelum
// balik), sedangkan versi monotone ini dijamin gak nambah lekukan palsu
// di antara dua titik data.
function pathMonoton(pts) {
  const n = pts.length;
  if (n === 0) return "";
  if (n === 1) return `M ${pts[0].x},${pts[0].y}`;
  if (n === 2) return `M ${pts[0].x},${pts[0].y} L ${pts[1].x},${pts[1].y}`;

  const dx = [];
  const dSekan = []; // slope garis lurus antar titik berurutan
  for (let i = 0; i < n - 1; i++) {
    dx.push(pts[i + 1].x - pts[i].x);
    dSekan.push((pts[i + 1].y - pts[i].y) / (dx[i] || 1));
  }

  const m = new Array(n);
  m[0] = dSekan[0];
  m[n - 1] = dSekan[n - 2];
  for (let i = 1; i < n - 1; i++) {
    if (dSekan[i - 1] * dSekan[i] <= 0) {
      m[i] = 0; // titik balik (puncak/lembah) -> tangen 0, biar gak overshoot
    } else {
      m[i] = (dSekan[i - 1] + dSekan[i]) / 2;
    }
  }
  // Koreksi Fritsch–Carlson: batasi tangen biar kurva gak melebihi rentang
  // data di tiap segmen.
  for (let i = 0; i < n - 1; i++) {
    if (dSekan[i] === 0) {
      m[i] = 0;
      m[i + 1] = 0;
      continue;
    }
    const alpha = m[i] / dSekan[i];
    const beta = m[i + 1] / dSekan[i];
    const jarak = alpha * alpha + beta * beta;
    if (jarak > 9) {
      const tau = 3 / Math.sqrt(jarak);
      m[i] = tau * alpha * dSekan[i];
      m[i + 1] = tau * beta * dSekan[i];
    }
  }

  let d = `M ${pts[0].x},${pts[0].y} `;
  for (let i = 0; i < n - 1; i++) {
    const p0 = pts[i];
    const p1 = pts[i + 1];
    const cp1x = p0.x + dx[i] / 3;
    const cp1y = p0.y + (m[i] * dx[i]) / 3;
    const cp2x = p1.x - dx[i] / 3;
    const cp2y = p1.y - (m[i + 1] * dx[i]) / 3;
    d += `C ${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(1)} ${p1.x.toFixed(1)},${p1.y.toFixed(1)} `;
  }
  return d;
}

function renderChart(riwayat, prediksi) {
  // Gabungkan jadi satu deret titik terurut, ditandai historis/prediksi,
  // biar hover & crosshair bisa cari titik terdekat dengan mudah.
  const titik = [
    ...riwayat.map((r) => ({
      tanggal: r.tanggal,
      harga: r.harga,
      prediksi: false,
    })),
    ...prediksi.map((p) => ({
      tanggal: p.tanggal,
      harga: p.harga_prediksi,
      prediksi: true,
    })),
  ];

  const semuaHarga = titik.map((t) => t.harga);
  const min = Math.min(...semuaHarga);
  const max = Math.max(...semuaHarga);
  const pad = (max - min) * 0.12 || max * 0.1 || 1;
  const yMin = min - pad;
  const yMax = max + pad;

  const innerW = CHART_W - CHART_PAD_L - CHART_PAD_R;
  const innerH = CHART_H - CHART_PAD_T - CHART_PAD_B;
  const n = titik.length;
  const xStep = innerW / (n - 1 || 1);
  const xPos = (i) => CHART_PAD_L + i * xStep;
  const yPos = (v) =>
    CHART_PAD_T + innerH - ((v - yMin) / (yMax - yMin || 1)) * innerH;

  titik.forEach((t, i) => {
    t.x = xPos(i);
    t.y = yPos(t.harga);
  });

  const idxTerakhirHistoris = riwayat.length - 1;
  const histPath = pathMonoton(titik.slice(0, riwayat.length));
  const predPath = pathMonoton(titik.slice(idxTerakhirHistoris));

  // 4 garis bantu horizontal + label harga, biar grafiknya kebaca skalanya.
  const JUMLAH_GRID = 4;
  let gridSvg = "";
  for (let g = 0; g <= JUMLAH_GRID; g++) {
    const v = yMin + ((yMax - yMin) * g) / JUMLAH_GRID;
    const y = yPos(v);
    gridSvg += `
      <line x1="${CHART_PAD_L}" y1="${y.toFixed(1)}" x2="${CHART_W - CHART_PAD_R}" y2="${y.toFixed(1)}" class="chart-grid-line" />
      <text x="${CHART_PAD_L - 8}" y="${(y + 3.5).toFixed(1)}" class="chart-grid-label" text-anchor="end">${Math.round(v).toLocaleString("id-ID")}</text>`;
  }

  const dotsPrediksi = titik
    .slice(idxTerakhirHistoris + 1)
    .map(
      (t) =>
        `<circle cx="${t.x.toFixed(1)}" cy="${t.y.toFixed(1)}" r="3.2" class="chart-dot chart-dot-pred" />`,
    )
    .join("");

  // Label sumbu X: tampilkan tanggal di beberapa titik saja (bukan semua),
  const idxLabelX = [0, Math.floor(riwayat.length / 2), n - 1];
  // Buang duplikat (kalau riwayat cuma 1-2 titik) & urutkan
  const idxLabelUnik = [...new Set(idxLabelX)].sort((a, b) => a - b);
  const labelXSvg = idxLabelUnik
    .map((i) => {
      const t = titik[i];
      const d = new Date(t.tanggal + "T00:00:00");
      const teks = `${d.getDate()}/${d.getMonth() + 1}`;
      return `<text x="${t.x.toFixed(1)}" y="${CHART_H - 8}" class="chart-axis-x-label" text-anchor="middle">${teks}</text>`;
    })
    .join("");

  chartCanvas.innerHTML = `
  <svg viewBox="0 0 ${CHART_W} ${CHART_H}" width="100%" height="${CHART_H}" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <linearGradient id="histGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="var(--bps-navy)" />
        <stop offset="100%" stop-color="var(--bps-navy)" stop-opacity="0" />
      </linearGradient>
    </defs>
    ${gridSvg}
    ${labelXSvg}
    <rect x="${titik[idxTerakhirHistoris].x}" y="${CHART_PAD_T}" width="${CHART_W - CHART_PAD_R - titik[idxTerakhirHistoris].x}" height="${innerH}" fill="var(--accent)" opacity="0.06" />
    <path d="${histPath} L ${titik[idxTerakhirHistoris].x},${CHART_H - CHART_PAD_B} L ${titik[0].x},${CHART_H - CHART_PAD_B} Z" fill="url(#histGrad)" opacity="0.15" />
    <path d="${histPath}" fill="none" stroke="var(--bps-navy)" stroke-width="2.4" stroke-linecap="round" class="chart-line-hist" />
    <path d="${predPath}" fill="none" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round" stroke-dasharray="6 4" class="chart-line-pred" />
    ${dotsPrediksi}
    <circle cx="${titik[idxTerakhirHistoris].x.toFixed(1)}" cy="${titik[idxTerakhirHistoris].y.toFixed(1)}" r="3.6" class="chart-dot chart-dot-now" />
    <line x1="0" y1="0" x2="0" y2="${CHART_H}" class="chart-crosshair" style="display:none" />
    <circle r="4.2" class="chart-hover-dot" style="display:none" />
    <rect x="${CHART_PAD_L}" y="0" width="${innerW}" height="${CHART_H}" fill="transparent" class="chart-hit-area" />
  </svg>`;

  // Animasikan garis historis "digambar" masuk dari kiri ke kanan.
  const lineHist = chartCanvas.querySelector(".chart-line-hist");
  const panjang = lineHist.getTotalLength();
  lineHist.style.strokeDasharray = `${panjang}`;
  lineHist.style.strokeDashoffset = `${panjang}`;
  lineHist.getBoundingClientRect(); // paksa reflow biar transisi kepakai
  lineHist.style.transition = "stroke-dashoffset 0.7s ease";
  requestAnimationFrame(() => {
    lineHist.style.strokeDashoffset = "0";
  });

  // Hover: cari titik terdekat berdasar posisi X kursor, tampilkan
  // crosshair + titik + tooltip harga & tanggalnya.
  const svg = chartCanvas.querySelector("svg");
  const crosshair = chartCanvas.querySelector(".chart-crosshair");
  const hoverDot = chartCanvas.querySelector(".chart-hover-dot");
  const tooltip = buatTooltipEl();

  let idxTerkunci = null;

  function cariIdx(evt) {
    const rect = svg.getBoundingClientRect();
    const clientX = evt.touches ? evt.touches[0].clientX : evt.clientX;
    const xClient = clientX - rect.left;
    const xSvg = (xClient / rect.width) * CHART_W;
    let idx = Math.round((xSvg - CHART_PAD_L) / xStep);
    return Math.max(0, Math.min(n - 1, idx));
  }

  function tampilkanTooltipDi(idx) {
    const t = titik[idx];
    crosshair.style.display = "block";
    crosshair.setAttribute("x1", t.x);
    crosshair.setAttribute("x2", t.x);
    hoverDot.style.display = "block";
    hoverDot.setAttribute("cx", t.x);
    hoverDot.setAttribute("cy", t.y);
    hoverDot.classList.toggle("chart-hover-dot-pred", t.prediksi);

    let infoBeda = "";
    if (idx > 0) {
      const beda = t.harga - titik[idx - 1].harga;
      const tanda = beda > 0 ? "▲" : beda < 0 ? "▼" : "—";
      const kelas = beda > 0 ? "naik" : beda < 0 ? "turun" : "stabil";
      const bedaAbs = Math.abs(beda);
      infoBeda =
        beda === 0
          ? `<div class="chart-tooltip-delta stabil">${tanda} tetap</div>`
          : `<div class="chart-tooltip-delta ${kelas}">${tanda} ${formatRupiah(bedaAbs)}</div>`;
    }

    tooltip.innerHTML = `
      <div class="chart-tooltip-date">${formatTanggalPendek(t.tanggal)}${t.prediksi ? " &middot; prediksi" : ""}</div>
      <div class="chart-tooltip-price">${formatRupiah(t.harga)}</div>
      ${infoBeda}`;
    tooltip.style.display = "block";
    const posKiri = (t.x / CHART_W) * 100;
    tooltip.style.left = `${posKiri}%`;
    tooltip.style.top = `${(t.y / CHART_H) * 100}%`;
    tooltip.classList.toggle("chart-tooltip-right", posKiri > 62);
  }

  function tampilkanTitik(evt) {
    if (idxTerkunci !== null) return;
    tampilkanTooltipDi(cariIdx(evt));
  }

  function sembunyikanTitik() {
    if (idxTerkunci !== null) return;
    crosshair.style.display = "none";
    hoverDot.style.display = "none";
    tooltip.style.display = "none";
  }

  // Pasang listener ke seluruh SVG, bukan cuma hitArea
  svg.addEventListener("mousemove", tampilkanTitik);
  svg.addEventListener("mouseleave", sembunyikanTitik);
  svg.addEventListener("touchstart", tampilkanTitik, { passive: true });
  svg.addEventListener("touchmove", tampilkanTitik, { passive: true });
  svg.addEventListener("touchend", sembunyikanTitik);

  // Klik untuk mengunci tooltip
  svg.addEventListener("click", (evt) => {
    const idx = cariIdx(evt);
    if (idxTerkunci === idx) {
      idxTerkunci = null;
      crosshair.style.display = "none";
      hoverDot.style.display = "none";
      tooltip.style.display = "none";
      return;
    }
    idxTerkunci = idx;
    tampilkanTooltipDi(idx);
  });
}

// ----------------------------------------------------------------
// 5. Kartu rincian per hari — dikasih tanda naik/turun dibanding
//    hari sebelumnya biar gampang ditangkep sekilas.
// ----------------------------------------------------------------
function renderCards(prediksi, hargaAcuan, satuan) {
  const hariSingkat = ["Min", "Sen", "Sel", "Rab", "Kam", "Jum", "Sab"];
  let acuan = hargaAcuan;
  document.getElementById("pred-cards").innerHTML = prediksi
    .map((p) => {
      const d = new Date(p.tanggal + "T00:00:00");
      const label = `${hariSingkat[d.getDay()]} ${d.getDate()}/${d.getMonth() + 1}`;
      const beda = p.harga_prediksi - acuan;
      acuan = p.harga_prediksi;
      const tanda = beda > 0 ? "naik" : beda < 0 ? "turun" : "stabil";
      const panah =
        tanda === "naik"
          ? "&#9650;"
          : tanda === "turun"
            ? "&#9660;"
            : "&#8212;";
      const adaRentang = p.batas_bawah != null && p.batas_atas != null;
      const detail = adaRentang
        ? `<div class="pred-card-detail">
            Rentang keyakinan 80% (Rp/${escapeHtml(satuan || "Kg")}):<br>
            <b>${formatRupiah(p.batas_bawah)}</b> &ndash; <b>${formatRupiah(p.batas_atas)}</b>
          </div>`
        : "";
      return `
        <div class="pred-card pred-card-${tanda}" tabindex="0" role="button" aria-expanded="false">
          <div class="pred-card-day">${label}</div>
          <div class="pred-card-price">${formatRupiah(p.harga_prediksi)} <span class="pred-card-unit">/${escapeHtml(satuan || "Kg")}</span></div>
          <div class="pred-card-delta pred-card-delta-${tanda}">${panah} ${beda === 0 ? "tetap" : formatRupiah(Math.abs(beda))}</div>
          ${detail}
        </div>`;
    })
    .join("");

  // Klik/keyboard buat toggle panel keterangan (rentang keyakinan) per kartu.
  document.querySelectorAll("#pred-cards .pred-card").forEach((kartu) => {
    const toggle = () => {
      const buka = kartu.classList.toggle("expanded");
      kartu.setAttribute("aria-expanded", buka ? "true" : "false");
    };
    kartu.addEventListener("click", toggle);
    kartu.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        toggle();
      }
    });
  });
}

// ----------------------------------------------------------------
// 6. Animasi angka "menghitung naik" buat RMSE / Harga Terakhir,
//    biar keliatan hidup pas hasil baru masuk (bukan cuma ganti teks).
// ----------------------------------------------------------------
function animasikanAngka(el, target, formatFn, durasiMs = 500) {
  const mulai = 0;
  const waktuMulai = performance.now();
  function frame(sekarang) {
    const progres = Math.min(1, (sekarang - waktuMulai) / durasiMs);
    const halus = 1 - Math.pow(1 - progres, 3); // ease-out cubic
    const nilai = Math.round(mulai + (target - mulai) * halus);
    el.textContent = formatFn(nilai);
    if (progres < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

// ----------------------------------------------------------------
// 7. Tombol "Jalankan Prediksi"
// ----------------------------------------------------------------
async function jalankanPrediksi() {
  const nama = selKomoditas.value;
  const hari = sliderHari.value;
  if (!nama) return;

  btnPrediksi.disabled = true;
  btnPrediksi.innerHTML = `<span class="spinner"></span>Menghitung prediksi…`;
  summaryZone.innerHTML = `Sedang menghitung prediksi… mohon tunggu sekitar 1–2 detik.`;

  try {
    const res = await fetch(
      `/api/prediksi?nama=${encodeURIComponent(nama)}&hari=${encodeURIComponent(hari)}`,
    );
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Gagal memuat prediksi.");

    tampilkanTanggalDataTerakhir(data.tanggal_terakhir);

    const infoOrder = data.order
      ? `<br>Order: <b class="mono">SARIMA${data.order}</b> &middot; AIC: <b>${data.aic}</b>`
      : "";
    const satuan = data.satuan || "Kg";

    const tglAwal = formatTanggalAngka(data.riwayat[0].tanggal);
    const tglAkhir = formatTanggalAngka(data.tanggal_terakhir);

    summaryZone.innerHTML = `
      <div class="result-detail">
        <span class="komname">${escapeHtml(data.nama)} <span class="hint" style="display:inline">(Rp/${escapeHtml(satuan)})</span></span>
        Berdasarkan <b>${data.riwayat.length} titik data</b> harian, periode
        <b>${tglAwal}</b> s.d. <b>${tglAkhir}</b>.<br>
        Metode: ${escapeHtml(data.metode)}.${infoOrder}
      </div>`;

    document.getElementById("pred-harga-terakhir-label").textContent =
      `Harga Terakhir (Rp/${satuan})`;

    const rmseEl = document.getElementById("pred-rmse");
    if (data.rmse === null) {
      rmseEl.textContent = "n/a";
    } else {
      animasikanAngka(rmseEl, Math.round(data.rmse), (v) => formatRupiah(v));
    }
    animasikanAngka(
      document.getElementById("pred-harga-terakhir"),
      data.harga_terakhir,
      (v) => formatRupiah(v),
    );

    arahLabel.textContent = `Arah ${hari} Hari`;
    const arahEl = document.getElementById("pred-arah");
    const panah =
      data.arah === "naik"
        ? "&#9650;"
        : data.arah === "turun"
          ? "&#9660;"
          : "&#9679;";
    arahEl.innerHTML = panah + " " + data.arah.toUpperCase();
    arahEl.className =
      "tally-num " +
      (data.arah === "naik" ? "red" : data.arah === "turun" ? "green" : "");

    cardsTitle.textContent = `Rincian ${hari} Hari ke Depan (Rp/${satuan})`;

    // Ringkasan total perubahan dari harga terakhir hingga prediksi terakhir
    const totalBeda =
      data.prediksi[data.prediksi.length - 1].harga_prediksi -
      data.harga_terakhir;
    const persenTotal = ((totalBeda / data.harga_terakhir) * 100).toFixed(1);
    const kelasTotal =
      totalBeda > 0 ? "naik" : totalBeda < 0 ? "turun" : "stabil";
    const tandaTotal = totalBeda > 0 ? "▲" : totalBeda < 0 ? "▼" : "—";
    document.getElementById("pred-cards-summary").innerHTML =
      `Total perubahan: <b class="${kelasTotal}">${tandaTotal} ${formatRupiah(Math.abs(totalBeda))} (${persenTotal}%)</b> dari ${formatRupiah(data.harga_terakhir)}`;

    renderChart(data.riwayat, data.prediksi);
    renderCards(data.prediksi, data.harga_terakhir, satuan);
    chartWrap.style.display = "block";
    cardsWrap.style.display = "block";
    sudahAdaHasil = true;
  } catch (e) {
    summaryZone.innerHTML = `<div class="result-empty">${e.message}</div>`;
  } finally {
    btnPrediksi.disabled = false;
    btnPrediksi.innerHTML = "Jalankan Prediksi";
  }
}
btnPrediksi.addEventListener("click", jalankanPrediksi);
