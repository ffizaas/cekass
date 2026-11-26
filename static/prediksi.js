document.addEventListener("DOMContentLoaded", function () {
  // ============================================================
  // prediksi.js — Prediksi Harga Komoditas (Versi Final & Lengkap)
  // ============================================================

  const DAFTAR_KOMODITAS = JSON.parse(
    document.getElementById("pred-komoditas-data").textContent,
  );
  const GRUP_DARI_NAMA = new Map(DAFTAR_KOMODITAS.map((k) => [k.nama, k.grup]));

  // Ambil semua elemen
  const selGrup = document.getElementById("pred-grup");
  const selKomoditas = document.getElementById("pred-komoditas");
  const sliderHari = document.getElementById("pred-hari");
  const btnPrediksi = document.getElementById("btn-prediksi");
  const summaryZone = document.getElementById("pred-summary-zone");
  const chartWrap = document.getElementById("pred-chart-wrap");
  const chartCanvas = document.getElementById("pred-chart");
  const cardsWrap = document.getElementById("pred-cards-wrap");
  const cardsTitle = document.getElementById("pred-cards-title");
  const arahLabel = document.getElementById("pred-arah-label");

  let sudahAdaHasil = false;
  let debounceSlider = null;

  function formatRupiah(angka) {
    return "Rp" + Number(angka).toLocaleString("id-ID");
  }

  function escapeHtml(teks) {
    const div = document.createElement("div");
    div.textContent = String(teks);
    return div.innerHTML;
  }

  // ----------------------------------------------------------------
  // 1. Dropdown Kelompok & Komoditas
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
    chartWrap.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  selGrup.addEventListener("change", populateKomoditas);
  selKomoditas.addEventListener("change", () => {
    btnPrediksi.disabled = !selKomoditas.value;
  });
  populateGrup();

  // ----------------------------------------------------------------
  // 2. Jangka Hari
  // ----------------------------------------------------------------
  sliderHari.addEventListener("change", () => {
    if (sudahAdaHasil) {
      clearTimeout(debounceSlider);
      debounceSlider = setTimeout(jalankanPrediksi, 350);
    }
  });

  // ----------------------------------------------------------------
  // 3. Ringkasan Naik/Turun
  // ----------------------------------------------------------------
  function renderMoverList(containerId, items, tanda) {
    const wrap = document.getElementById(containerId);
    if (!items || !items.length) {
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
  // 4. Grafik & Helper
  // ----------------------------------------------------------------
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

  function formatSumbuY(angka) {
    return "Rp " + Math.round(angka).toLocaleString("id-ID");
  }

  function pathMonoton(pts) {
    const n = pts.length;
    if (n === 0) return "";
    if (n === 1) return `M ${pts[0].x},${pts[0].y}`;
    if (n === 2) return `M ${pts[0].x},${pts[0].y} L ${pts[1].x},${pts[1].y}`;
    const dx = [],
      dSekan = [];
    for (let i = 0; i < n - 1; i++) {
      dx.push(pts[i + 1].x - pts[i].x);
      dSekan.push((pts[i + 1].y - pts[i].y) / (dx[i] || 1));
    }
    const m = new Array(n);
    m[0] = dSekan[0];
    m[n - 1] = dSekan[n - 2];
    for (let i = 1; i < n - 1; i++) {
      if (dSekan[i - 1] * dSekan[i] <= 0) {
        m[i] = 0;
      } else {
        m[i] = (dSekan[i - 1] + dSekan[i]) / 2;
      }
    }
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

  // RenderChart
  function renderChart(riwayat, prediksi) {
    if (!riwayat || riwayat.length === 0) {
      chartCanvas.innerHTML =
        '<div style="text-align:center; padding:40px; color:#94a3b8;">Data historis tidak tersedia.</div>';
      return;
    }

    const selWaktu = document.getElementById("filter-waktu");
    if (!selWaktu) {
      chartCanvas.innerHTML =
        '<div style="text-align:center; padding:40px; color:#94a3b8;">Elemen filter waktu tidak ditemukan di HTML.</div>';
      return;
    }

    function gambarGrafik(hariKeBelakang) {
      let riwayatFilter = riwayat;
      if (hariKeBelakang !== "all") {
        const batasHari = parseInt(hariKeBelakang);
        const tanggalTerakhir = new Date(riwayat[riwayat.length - 1].tanggal);
        const batasWaktu = new Date(tanggalTerakhir);
        batasWaktu.setDate(batasWaktu.getDate() - batasHari);
        riwayatFilter = riwayat.filter(
          (r) => new Date(r.tanggal) >= batasWaktu,
        );
      }

      if (riwayatFilter.length === 0) {
        chartCanvas.innerHTML =
          '<div style="text-align:center; padding:40px; color:#94a3b8;">Tidak ada data untuk rentang waktu ini.</div>';
        return;
      }

      const titik = [
        ...riwayatFilter.map((r) => ({
          tanggal: r.tanggal,
          harga: r.harga,
          prediksi: false,
        })),
        ...(prediksi || []).map((p) => ({
          tanggal: p.tanggal,
          harga: p.harga_prediksi,
          prediksi: true,
        })),
      ];

      const semuaHarga = titik.map((t) => t.harga);
      const min = Math.min(...semuaHarga);
      const max = Math.max(...semuaHarga);
      const pad = (max - min) * 0.12 || max * 0.08 || 1;
      const yMin = Math.max(0, min - pad);
      const yMax = max + pad;

      const CHART_W = 820,
        CHART_H = 320,
        CHART_PAD_L = 90,
        CHART_PAD_R = 24,
        CHART_PAD_T = 24,
        CHART_PAD_B = 44;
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

      const idxTerakhirHistoris = riwayatFilter.length - 1;
      const histPath = pathMonoton(titik.slice(0, riwayatFilter.length));
      const predPath = pathMonoton(titik.slice(idxTerakhirHistoris));

      let gridYSvg = "";
      for (let g = 0; g <= 5; g++) {
        const v = yMin + ((yMax - yMin) * g) / 5;
        const y = yPos(v);
        gridYSvg += `
          <line x1="${CHART_PAD_L}" y1="${y.toFixed(1)}" x2="${CHART_W - CHART_PAD_R}" y2="${y.toFixed(1)}" class="chart-grid-line" />
          <text x="${CHART_PAD_L - 12}" y="${(y + 4).toFixed(1)}" class="chart-grid-label" text-anchor="end">${formatSumbuY(v)}</text>`;
      }

      const maxLabel = 6;
      const stepLabel = Math.max(1, Math.ceil(n / maxLabel));
      let gridXSvg = "",
        labelXSvg = "";

      titik.forEach((t, i) => {
        if (i % stepLabel === 0 || i === n - 1) {
          if (i > 0 && i < n - 1) {
            gridXSvg += `<line x1="${t.x.toFixed(1)}" y1="${CHART_PAD_T}" x2="${t.x.toFixed(1)}" y2="${CHART_H - CHART_PAD_B}" class="chart-grid-line-vert" />`;
          }
          const d = new Date(t.tanggal + "T00:00:00");
          const opsi =
            hariKeBelakang === "all"
              ? { month: "short", year: "numeric" }
              : { day: "numeric", month: "short" };
          const teks = d.toLocaleDateString("id-ID", opsi);
          labelXSvg += `<text x="${t.x.toFixed(1)}" y="${CHART_H - 14}" class="chart-axis-x-label" text-anchor="middle">${teks}</text>`;
        }
      });

      // Titik prediksi: class dot-animate
      const dotsPrediksi = titik
        .slice(idxTerakhirHistoris + 1)
        .map(
          (t) =>
            `<circle cx="${t.x.toFixed(1)}" cy="${t.y.toFixed(1)}" r="3.5" class="chart-dot chart-dot-pred dot-animate" />`,
        )
        .join("");

      // PERUBAHAN: Dua path untuk prediksi
      const predPathBase = predPath
        ? `<path d="${predPath}" fill="none" stroke="var(--bps-oranye)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" class="path-animate-pred-base" />`
        : "";
      const predPathVisible = predPath
        ? `<path d="${predPath}" fill="none" stroke="var(--bps-oranye)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="7 5" class="path-animate-pred-visible" />`
        : "";

      // PERUBAHAN: Gunakan class path-animate-dashed untuk garis prediksi
      chartCanvas.innerHTML = `
        <svg viewBox="0 0 ${CHART_W} ${CHART_H}" width="100%" xmlns="http://www.w3.org/2000/svg">
          <rect width="${CHART_W}" height="${CHART_H}" fill="#ffffff" />
          ${gridXSvg}
          ${gridYSvg}
          ${labelXSvg}
          
          <path d="${histPath}" fill="none" stroke="var(--bps-oranye)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" class="path-animate" />
          
          ${predPathBase}
          ${predPathVisible}
          
          ${dotsPrediksi}
          
          <circle cx="${titik[idxTerakhirHistoris].x.toFixed(1)}" cy="${titik[idxTerakhirHistoris].y.toFixed(1)}" r="4.5" fill="var(--bps-oranye)" stroke="#fff" stroke-width="2" />
        </svg>`;

      chartCanvas.offsetHeight; // Paksa reflow agar animasi berjalan ulang

      const svg = chartCanvas.querySelector("svg");
      const tooltip = buatTooltipEl();

      function cariIdx(evt) {
        const rect = svg.getBoundingClientRect();
        const clientX = evt.touches ? evt.touches[0].clientX : evt.clientX;
        const xSvg = ((clientX - rect.left) / rect.width) * CHART_W;
        return Math.max(
          0,
          Math.min(n - 1, Math.round((xSvg - CHART_PAD_L) / xStep)),
        );
      }

      function tampilkanTooltipDi(idx) {
        const t = titik[idx];
        const d = new Date(t.tanggal + "T00:00:00");
        const formatTanggal = d.toLocaleDateString("id-ID", {
          day: "numeric",
          month: "short",
          year: "numeric",
        });

        const badgePrediksi = t.prediksi
          ? `<span style="background: #e0f2fe; color: #0369a1; font-size: 10px; padding: 2px 6px; border-radius: 4px; font-weight: 600; margin-left: 8px;">Prediksi</span>`
          : "";

        const warnaTitik = t.prediksi ? "#fbbf24" : "var(--bps-oranye)";
        const subTeks = t.prediksi
          ? `<div style="font-size: 10.5px; color: #94a3b8; margin-top: 2px;">Estimasi model SARIMA</div>`
          : `<div style="font-size: 10.5px; color: #94a3b8; margin-top: 2px;">Data historis pasar</div>`;

        let infoBeda = "";
        if (idx > 0) {
          const beda = t.harga - titik[idx - 1].harga;
          const tanda = beda > 0 ? "▲" : beda < 0 ? "▼" : "—";
          const warnaDelta =
            beda > 0 ? "#ef4444" : beda < 0 ? "#10b981" : "#64748b";
          const teksBeda = beda === 0 ? "Tetap" : formatRupiah(Math.abs(beda));
          infoBeda = `<div style="color: ${warnaDelta}; font-size: 11.5px; font-weight: 600; margin-top: 6px;">${tanda} ${teksBeda}</div>`;
        }

        tooltip.innerHTML = `
          <div style="display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #334155; padding-bottom: 8px; margin-bottom: 8px;">
            <div>
              <div style="font-size: 13px; font-weight: 700; color: #f8fafc;">${formatTanggal}</div>
              ${subTeks}
            </div>
            ${badgePrediksi}
          </div>
          <div style="display: flex; justify-content: space-between; align-items: center;">
            <div style="display: flex; align-items: center; gap: 8px;">
              <span style="display: inline-block; width: 8px; height: 8px; background: ${warnaTitik}; border-radius: 50%;"></span>
              <span style="font-size: 12px; color: #cbd5e1;">Harga Pasar</span>
            </div>
            <div style="font-family: var(--font-heading); font-size: 15px; font-weight: 800; color: #ffffff;">
              ${formatRupiah(t.harga)}
            </div>
          </div>
          ${infoBeda}
        `;

        tooltip.style.display = "block";
        const posKiri = (t.x / CHART_W) * 100;
        tooltip.style.left = `${posKiri}%`;
        tooltip.style.top = `${(t.y / CHART_H) * 100}%`;
        tooltip.classList.toggle("chart-tooltip-right", posKiri > 62);
      }

      svg.addEventListener("mousemove", (e) => tampilkanTooltipDi(cariIdx(e)));
      svg.addEventListener("mouseleave", () => {
        tooltip.style.display = "none";
      });
    }

    gambarGrafik("90");

    const newSelWaktu = selWaktu.cloneNode(true);
    selWaktu.parentNode.replaceChild(newSelWaktu, selWaktu);
    newSelWaktu.addEventListener("change", (e) => gambarGrafik(e.target.value));
  }

  // ----------------------------------------------------------------
  // 5. Kartu Rincian (Format Tabel)
  // ----------------------------------------------------------------
  function renderCards(prediksi, hargaAcuan, satuan) {
    let acuan = hargaAcuan;
    const tbody = document.getElementById("pred-cards");

    tbody.innerHTML = prediksi
      .map((p) => {
        const d = new Date(p.tanggal + "T00:00:00");
        const labelTanggal = `${d.getDate()} ${d.toLocaleDateString("id-ID", { month: "short" })} ${d.getFullYear()}`;

        const beda = p.harga_prediksi - acuan;
        acuan = p.harga_prediksi;

        const warnaTeks =
          beda > 0 ? "#dc2626" : beda < 0 ? "#059669" : "#64748b";
        const panah = beda > 0 ? "&#9650;" : beda < 0 ? "&#9660;" : "&#8212;";
        const teksBeda =
          beda === 0
            ? "Tetap"
            : `${panah} Rp ${Math.abs(beda).toLocaleString("id-ID")}`;

        const adaRentang = p.batas_bawah != null && p.batas_atas != null;
        const teksRentang = adaRentang
          ? `Rp ${Number(p.batas_bawah).toLocaleString("id-ID")} &ndash; Rp ${Number(p.batas_atas).toLocaleString("id-ID")}`
          : "—";

        return `
          <tr>
            <td>${labelTanggal}</td>
            <td class="text-right font-bold">
              Rp ${Number(p.harga_prediksi).toLocaleString("id-ID")} 
              <span class="unit">/${escapeHtml(satuan || "Kg")}</span>
            </td>
            <td class="text-right font-bold" style="color: ${warnaTeks};">
              ${teksBeda}
            </td>
            <td class="text-right text-muted">
              ${teksRentang}
            </td>
          </tr>`;
      })
      .join("");
  }

  // ----------------------------------------------------------------
  // 6. Animasi Angka
  // ----------------------------------------------------------------
  function animasikanAngka(el, target, formatFn, durasiMs = 500) {
    const mulai = 0;
    const waktuMulai = performance.now();
    function frame(sekarang) {
      const progres = Math.min(1, (sekarang - waktuMulai) / durasiMs);
      const halus = 1 - Math.pow(1 - progres, 3);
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
    btnPrediksi.innerHTML = `<span class="spinner"></span> Memproses...`;

    summaryZone.innerHTML = `
      <div class="result-empty" style="display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 20px;">
        <div class="spinner" style="width: 28px; height: 28px; border-width: 3px; border-top-color: var(--bps-biru-muda); margin: 0;"></div>
        <div class="loading-dots" style="font-size: 14px; font-weight: 500; color: #475569;">
          Menganalisis data historis
        </div>
      </div>
    `;

    try {
      const res = await fetch(
        `/api/prediksi?nama=${encodeURIComponent(nama)}&hari=${encodeURIComponent(hari)}`,
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal memuat prediksi.");

      const satuan = data.satuan || "Kg";
      const tglAwal = formatTanggalAngka(data.riwayat[0].tanggal);
      const tglAkhir = formatTanggalAngka(data.tanggal_terakhir);

      summaryZone.innerHTML = `
        <div class="result-detail">
          <span class="komname">${escapeHtml(data.nama)}</span>
          Satuan Harga: Rp/${escapeHtml(satuan)}<br>
          Periode Data: <b>${tglAwal}</b> s.d. <b>${tglAkhir}</b> (<b>${data.riwayat.length} hari</b>)<br>
          <span style="font-size: 12px; color: #64748b; margin-top: 4px; display: block;">
            Analisis dilakukan berdasarkan pola pergerakan harga harian.
          </span>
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
      cardsTitle.style.padding = "0 24px 16px 24px";

      const totalBeda =
        data.prediksi[data.prediksi.length - 1].harga_prediksi -
        data.harga_terakhir;
      const persenTotal = ((totalBeda / data.harga_terakhir) * 100).toFixed(1);
      const kelasTotal =
        totalBeda > 0 ? "naik" : totalBeda < 0 ? "turun" : "stabil";
      const tandaTotal = totalBeda > 0 ? "▲" : totalBeda < 0 ? "▼" : "—";
      document.getElementById("pred-cards-summary").innerHTML = `
        <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
          <span style="color: #64748b; font-size: 13px;">Total perubahan:</span>
          <b style="font-size: 14px; display: inline-flex; align-items: center; gap: 4px; color: ${totalBeda > 0 ? "#dc2626" : totalBeda < 0 ? "#059669" : "#64748b"};">
            ${tandaTotal} ${formatRupiah(Math.abs(totalBeda))} (${persenTotal}%)
          </b>
          <span style="color: #64748b; font-size: 13px;">dari harga awal <b>${formatRupiah(data.harga_terakhir)}</b></span>
        </div>
      `;

      chartWrap.style.display = "block";
      cardsWrap.style.display = "block";

      renderChart(data.riwayat, data.prediksi);
      renderCards(data.prediksi, data.harga_terakhir, satuan);
      sudahAdaHasil = true;
    } catch (e) {
      summaryZone.innerHTML = `<div class="result-empty">${e.message}</div>`;
    } finally {
      btnPrediksi.disabled = false;
      btnPrediksi.innerHTML = "Jalankan Prediksi";
    }
  }
  btnPrediksi.addEventListener("click", jalankanPrediksi);
});
