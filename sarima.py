"""
sarima.py — Prediksi harga pakai SARIMA beneran (statsmodels)
------------------------------------------------------------------
Ini implementasi metode yang dipakai di paper rujukan (SARIMA lewat
statsmodels), BEDA dari fungsi di app.py (dekomposisi tren-linear +
musiman manual). Sengaja dipisah ke file ini sendiri sesuai catatan di
README.md ("taruh logic prediksi ARIMA di file Python terpisah") --
biar app.py yang sudah ada gak perlu diubah-ubah lagi, tinggal panggil
fungsi prediksi_sarima() dari sini lewat endpoint baru.

Tahapan yang dilakukan (mengikuti alur di paper, Gambar 1):
  1. Data cleaning   -> reindex ke kalender hari-kerja penuh (freq='B'),
                         isi tanggal yang bolong (mis. hari libur nasional
                         yang jatuh di hari kerja) pakai interpolasi linier.
  2. Stationarity check -> uji ADF (Augmented Dickey-Fuller). Kalau
                         belum stasioner, differencing non-musiman (d)
                         dinaikkan sampai stasioner (maks d=2). Musiman
                         (D) dicek serupa lewat differencing lag-s.
  3. Model training   -> grid search kombinasi (p,q) x (P,Q) kecil,
                         s=5 (musiman mingguan, 5 hari kerja/minggu),
                         d & D dari langkah 2 (tetap, gak ikut di-grid
                         biar jumlah kombinasi gak meledak). Model
                         terbaik dipilih dari AIC terendah -- sama
                         seperti kriteria yang dipakai paper.
  4. Evaluasi         -> data historis dibagi 80% latih / 20% uji
                         (walk-forward, kronologis -- bukan diacak),
                         dihitung RMSE data uji.
  5. Prediction       -> model terbaik dilatih ulang pakai SEMUA data,
                         lalu dipakai forecast N hari kerja ke depan.

CATATAN JUJUR: ini masih grid search sederhana (bukan auto_arima
pmdarima yang lebih canggih), dan analisis ACF/PACF di paper dipakai
manual buat MEMPERSEMPIT kandidat awal -- di sini kandidatnya dites
semua lewat AIC langsung (lebih kasar, tapi hasilnya sama-sama "model
dengan AIC terendah" seperti kriteria akhir yang dipakai paper).
Runtime-nya juga jauh lebih lama daripada metode tren-linear di app.py
(butuh beberapa detik per komoditas), makanya dipanggil on-demand lewat
tombol terpisah, bukan otomatis buat semua 31 komoditas sekaligus.
"""

import warnings
import datetime

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller
from statsmodels.tsa.statespace.sarimax import SARIMAX

warnings.filterwarnings("ignore")  # statsmodels berisik soal convergence warning

MUSIMAN_S = 5  # 5 hari kerja/minggu (Senin-Jumat) -> musiman "mingguan"
MAKS_D = 2

# Kandidat kecil biar grid search-nya gak meledak jumlah kombinasinya.
KANDIDAT_PQ = [0, 1, 2]
KANDIDAT_PQ_MUSIMAN = [0, 1]


def _seri_ke_pandas(seri):
    """List [{tanggal, harga}] -> pandas Series harian (freq='B'), bolong diisi interpolasi."""
    df = pd.DataFrame(seri)
    df["tanggal"] = pd.to_datetime(df["tanggal"])
    df = df.set_index("tanggal").sort_index()

    # Jaga-jaga kalau data sumber punya baris duplikat buat tanggal yang
    # sama (pernah kejadian nyata: "Cabai Merah Keriting" dari update
    # PIHPS punya beberapa tanggal ke-input dua kali persis) -- reindex()
    # di bawah bakal error "cannot reindex on an axis with duplicate
    # labels" kalau ini gak dibersihin dulu. keep="last" karena kalau
    # ternyata suatu saat harganya beda (bukan duplikat persis), versi
    # terakhir yang lebih dipercaya (biasanya hasil revisi/koreksi).
    if df.index.duplicated().any():
        df = df[~df.index.duplicated(keep="last")]

    idx_penuh = pd.date_range(df.index.min(), df.index.max(), freq="B")
    y = df["harga"].reindex(idx_penuh)
    y = y.interpolate(method="linear").ffill().bfill()
    return y


def _uji_stasioner(y, alpha=0.05):
    try:
        p_value = adfuller(y.dropna(), autolag="AIC")[1]
        return p_value < alpha
    except Exception:
        return False


def _tentukan_d(y):
    """Differencing non-musiman berulang sampai stasioner (uji ADF), maks MAKS_D."""
    d = 0
    seri = y.copy()
    while d < MAKS_D and not _uji_stasioner(seri):
        seri = seri.diff().dropna()
        d += 1
    return d


def _tentukan_D(y, s):
    """Differencing musiman (lag=s) sekali, cek apakah bikin lebih stasioner."""
    if len(y) < s * 3:
        return 0
    seri_musiman = y.diff(s).dropna()
    return 1 if _uji_stasioner(seri_musiman) else 0


def _grid_search(y_latih, d, D, s):
    """Cari kombinasi (p,q)(P,Q) dengan AIC terendah lewat SARIMAX."""
    terbaik = None
    for p in KANDIDAT_PQ:
        for q in KANDIDAT_PQ:
            for P in KANDIDAT_PQ_MUSIMAN:
                for Q in KANDIDAT_PQ_MUSIMAN:
                    if p == 0 and q == 0 and P == 0 and Q == 0:
                        continue
                    try:
                        model = SARIMAX(
                            y_latih,
                            order=(p, d, q),
                            seasonal_order=(P, D, Q, s),
                            enforce_stationarity=False,
                            enforce_invertibility=False,
                        )
                        hasil = model.fit(disp=False, maxiter=50)
                        if terbaik is None or hasil.aic < terbaik["aic"]:
                            terbaik = {
                                "order": (p, d, q),
                                "seasonal_order": (P, D, Q, s),
                                "aic": hasil.aic,
                                "hasil_fit": hasil,
                            }
                    except Exception:
                        continue  # kombinasi ini gagal konvergen -- lewati
    return terbaik


def ringkasan_sarima(seri, jumlah_hari=7):
    """
    Menghasilkan ringkasan arah harga menggunakan SARIMA.
    Grid search dan pemilihan model berdasarkan AIC tetap digunakan.
    """
    if len(seri) < 40:
        raise ValueError("Riwayat harga terlalu pendek untuk SARIMA.")

    y = _seri_ke_pandas(seri)

    d = _tentukan_d(y)
    D = _tentukan_D(y, MUSIMAN_S)

    # Menggunakan seluruh data untuk pemilihan model AIC.
    model_terbaik = _grid_search(y, d, D, MUSIMAN_S)

    if model_terbaik is None:
        raise RuntimeError("Semua kombinasi SARIMA gagal konvergen.")

    # Forecast langsung dari model terbaik, tanpa fitting ulang.
    ramalan = model_terbaik["hasil_fit"].get_forecast(
        steps=jumlah_hari
    )

    harga_terakhir = int(y.iloc[-1])
    harga_prediksi = max(0, round(float(ramalan.predicted_mean.iloc[-1])))

    persen = (
        round(((harga_prediksi - harga_terakhir) / harga_terakhir) * 1000) / 10
        if harga_terakhir else 0
    )

    status = "naik" if persen > 1 else "turun" if persen < -1 else "stabil"

    return harga_terakhir, harga_prediksi, persen, status


def prediksi_sarima(seri, jumlah_hari=7):
    """
    seri        : list [{"tanggal": "YYYY-MM-DD", "harga": angka}, ...] terurut naik
    jumlah_hari : berapa hari KERJA ke depan yang mau diprediksi

    Return dict siap di-jsonify, formatnya disamakan dengan endpoint
    /api/prediksi yang sudah ada (riwayat, prediksi, rmse, arah, metode)
    supaya frontend bisa pakai kode render yang sama.
    """
    if len(seri) < 40:
        raise ValueError("Riwayat harga terlalu pendek untuk SARIMA (minimal 40 titik).")

    y = _seri_ke_pandas(seri)

    d = _tentukan_d(y)
    D = _tentukan_D(y, MUSIMAN_S)

    # --- Evaluasi: split 80% latih / 20% uji (kronologis, bukan acak) ---
    n_uji = max(5, min(14, int(len(y) * 0.2)))
    y_latih_eval = y.iloc[:-n_uji]
    y_uji = y.iloc[-n_uji:]

    model_eval = _grid_search(y_latih_eval, d, D, MUSIMAN_S)
    if model_eval is None:
        raise RuntimeError("Semua kombinasi SARIMA gagal konvergen untuk komoditas ini.")

    ramalan_uji = model_eval["hasil_fit"].get_forecast(steps=n_uji).predicted_mean
    rmse = float(np.sqrt(np.mean((y_uji.values - ramalan_uji.values) ** 2)))

    # --- Model final: order sama, tapi dilatih ulang pakai SEMUA data ---
    order = model_eval["order"]
    seasonal_order = model_eval["seasonal_order"]
    model_final = SARIMAX(
        y, order=order, seasonal_order=seasonal_order,
        enforce_stationarity=False, enforce_invertibility=False,
    ).fit(disp=False, maxiter=50)

    ramalan = model_final.get_forecast(steps=jumlah_hari)
    pred_mean = ramalan.predicted_mean
    ci = ramalan.conf_int(alpha=0.2)  # interval keyakinan 80%

    prediksi = []
    for tgl, nilai, (lo, hi) in zip(pred_mean.index, pred_mean.values, ci.values):
        prediksi.append({
            "tanggal": tgl.date().isoformat(),
            "harga_prediksi": max(0, round(nilai)),
            "batas_bawah": max(0, round(lo)),
            "batas_atas": max(0, round(hi)),
        })

    harga_terakhir = int(y.iloc[-1])
    harga_akhir_prediksi = prediksi[-1]["harga_prediksi"]
    arah = (
        "naik" if harga_akhir_prediksi > harga_terakhir
        else "turun" if harga_akhir_prediksi < harga_terakhir
        else "stabil"
    )

    p, d_, q = order
    P, D_, Q, s = seasonal_order

    return {
        "riwayat": seri,
        "prediksi": prediksi,
        "rmse": round(rmse, 2),
        "harga_terakhir": harga_terakhir,
        "tanggal_terakhir": y.index[-1].date().isoformat(),
        "arah": arah,
        "order": f"({p},{d_},{q})({P},{D_},{Q}){s}",
        "aic": round(model_eval["aic"], 2),
        "metode": f"SARIMA{(p, d_, q)}x{(P, D_, Q, s)} — statsmodels, order dipilih via grid search + AIC terendah",
    }