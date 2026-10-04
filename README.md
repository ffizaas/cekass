# Alat Cek Kewajaran & Prediksi Harga (versi Web)

Versi web dari alat cek kewajaran harga komoditas Susenas — Kota Tasikmalaya (32/78).
Ini masih **prototype lokal**, belum di-hosting kemana-mana.

> **Catatan scope:** `data/master_data.json` sumbernya sebenarnya berisi
> komoditas Susenas DAN Seruti sekaligus (345 item), tapi KP ini fokusnya
> cuma Susenas -- makanya di `app.py` datanya di-filter cuma yang
> `Sumber == "Susenas"` pas di-load, tanpa perlu bikin file JSON baru.
> Kalau nanti mau balikin cakupan ke Seruti lagi, tinggal hapus baris
> filter itu.

## Struktur project

```
webapp/
├── app.py                     # backend Flask - routing & logic utama (prediksi murni SARIMA)
├── sarima.py                  # implementasi SARIMA (statsmodels): ADF, differencing, grid search order
├── import_harga_harian.py     # baca Tabel_Harga_Berdasarkan_Daerah.xlsx -> harga_harian.json
├── requirements.txt           # daftar library Python yang dibutuhkan
├── data/
│   ├── master_data.json                     # 345 komoditas Susenas+Seruti (di-filter jadi Susenas doang di app.py)
│   ├── harga_harian.json                    # harga pasar harian (di-generate otomatis dari Excel)
│   └── Tabel_Harga_Berdasarkan_Daerah.xlsx  # sumber data harga harian
├── templates/
│   ├── base.html               # layout dasar + navbar (semua halaman extend ini)
│   ├── home.html                # beranda
│   ├── cek_kewajaran.html       # menu "Cek Kewajaran Harga"
│   ├── komoditas.html           # menu "Referensi Harga"
│   ├── prediksi.html            # menu "Prediksi Harga"
│   └── about.html               # menu "Tentang"
└── static/
    ├── style.css        # tampilan
    ├── script.js         # logic halaman Cek Kewajaran
    ├── komoditas.js       # logic halaman Referensi Harga
    └── prediksi.js         # logic halaman Prediksi Harga (chart, dsb.)
```

Catatan: `data/harga_harian.json` dan file `.pyc` di folder `__pycache__/`
gak perlu ikut disertakan/dikirim manual — yang pertama otomatis
di-generate ulang dari Excel saat `app.py` dijalankan kalau belum ada,
dan yang kedua otomatis dibuat ulang Python sendiri.

## Cara menjalankan (lokal)

1. Pastikan Python 3 sudah terinstall di komputer.
2. Buka terminal, masuk ke folder `webapp`:
   ```
   cd webapp
   ```
3. (Opsional tapi disarankan) buat virtual environment biar library-nya
   gak nyampur sama project Python lain:
   ```
   python -m venv venv
   source venv/bin/activate      # Mac/Linux
   venv\Scripts\activate         # Windows
   ```
4. Install library yang dibutuhkan:
   ```
   pip install -r requirements.txt
   ```
5. Jalankan server:
   ```
   python app.py
   ```
6. Buka browser, akses:
   ```
   http://127.0.0.1:5000
   ```
7. Buat berhenti, tekan `CTRL + C` di terminal.

# langkah termudah kalo yg di atas gak ngerti

**Syarat:** Python sudah terinstall di komputer. Cek dengan buka Command Prompt/Terminal, ketik `python --version` — kalau muncul angka versi, berarti udah ada.

**Langkah-langkah:**

1. Extract file zip project-nya ke folder mana aja (misal Desktop)
2. Buka Command Prompt/Terminal
3. Masuk ke folder `webapp` di dalam hasil extract-an:
   ```
   cd /d [path ke folder webapp] (cara nemu path tinggal buka aja folder webapp-nya di File Explorer terus copy address yg di atas itu, klik kanan aja. habis itu tinggal paste di cmd, abis cd /d atau cd /c)
   ```
   (di Windows kalau beda drive, pakai `/d` biar bisa lompat drive)
4. Install library yang dibutuhkan (cukup sekali aja per komputer):
   ```
   pip install -r requirements.txt
   ```
5. Jalankan server:
   ```
   python app.py
   ```
6. Buka browser, akses:
   ```
   http://127.0.0.1:5000
   ```
7. Buat berhentiin server, tekan `CTRL + C` di terminal, atau tutup aja jendela terminal-nya

**Penting buat diinget:**

- Selama terminal itu kebuka dan `python app.py` masih jalan (ada tulisan `Running on http://127.0.0.1:5000`), web-nya bisa diakses
- Begitu terminal ditutup, web-nya otomatis gak bisa diakses lagi — ini masih versi lokal, belum di-hosting ke mana-mana, jadi cuma bisa diakses dari komputer yang lagi jalanin `python app.py` itu.

## Cara pakai

1. Ketik nama komoditas di kolom pencarian (misal "beras", "cabai", "listrik").
2. Pilih salah satu dari daftar saran yang muncul.
3. Batas wajar (min-max) dan satuan otomatis muncul.
4. Isi harga hasil wawancara di kolom "Harga hasil wawancara".
5. Status otomatis muncul: **WAJAR** atau **TIDAK WAJAR — CEK ULANG**.

## Update data

Kalau ada data komoditas baru/revisi, tinggal update file `data/master_data.json`
(atau generate ulang dari file Excel master pakai pandas: `df.to_json(...)`),
tidak perlu ubah kode `app.py` sama sekali, asal struktur kolomnya
(`Sumber`, `Kode`, `Nama`, `Satuan`, `Min`, `Max`, `Label`) tetap sama.

## Catatan buat yang lanjutin project ini

- Ini masih development server bawaan Flask (`debug=True`), **jangan dipakai
  buat production/publik** — kalau nanti mau dipakai banyak orang di kantor,
  perlu pakai server yang lebih proper (misal Gunicorn) dan didiskusikan ke
  bagian IT soal hosting di jaringan internal.
- Data `master_data.json` (batas wajar min-max) sumbernya dari file Excel
  batas kewajaran `RH_KABU.xlsx` (Susenas) — dipakai untuk fitur "Cek
  Kewajaran Harga" & "Referensi Harga". File itu sendiri sebenarnya gabungan
  Susenas + Seruti (dari `RH_KABU.xlsx` & `3278_RH_SERUTI.xlsx`), tapi
  item Seruti-nya di-filter keluar di `app.py` karena KP ini fokusnya cuma
  Susenas.
- Data `harga_harian.json` (harga pasar harian per hari kerja, Jan–Agu 2026)
  sumbernya dari `Tabel_Harga_Berdasarkan_Daerah.xlsx`, dibaca ulang otomatis
  lewat `import_harga_harian.py` — dipakai untuk fitur "Prediksi Harga".
  Prediksinya murni pakai **SARIMA** (`statsmodels`, di `sarima.py`): order
  `(p,d,q)(P,D,Q)s` dipilih otomatis lewat uji stasioner (ADF) + grid search
  AIC terendah.
- **PENTING soal waktu startup:** daftar "Naik/Turun Tertinggi" di halaman
  Prediksi butuh hasil SARIMA buat SEMUA komoditas sekaligus. Karena SARIMA
  berat (~1-2 detik/komoditas buat grid search), ringkasan ini dihitung
  **sekali pas `python app.py` dijalankan** (bukan tiap halaman dibuka) —
  jadi begitu server dinyalain, tunggu dulu sampai muncul log
  `[prediksi] Selesai dalam ... detik` di terminal (biasanya ~1 menit
  untuk 31 komoditas) sebelum buka browser. Kalau dibuka lebih awal,
  request ke halaman Prediksi bakal nunggu sampai perhitungan itu kelar.
  Reloader Flask (auto-restart pas ganti kode) juga sengaja dimatikan
  (`use_reloader=False`) biar perhitungan berat ini gak kehitung dua kali
  tiap kali coding — jadi kalau lagi develop dan ubah `app.py`, servernya
  perlu di-stop (CTRL+C) & dijalanin ulang manual, gak auto-restart sendiri.
