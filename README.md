# CEKAS – Cek Kewajaran dan Prediksi Harga

CEKAS merupakan aplikasi berbasis web yang dikembangkan untuk membantu proses pengecekan kewajaran harga komoditas, penyediaan referensi harga, serta prediksi perkembangan harga menggunakan metode **Seasonal Autoregressive Integrated Moving Average (SARIMA)**.

Aplikasi ini dikembangkan menggunakan Python dengan framework Flask dan ditujukan untuk mendukung pengelolaan serta pemantauan data harga komoditas, khususnya dalam lingkup kegiatan Susenas di Kota Tasikmalaya.

## Fitur Utama

### 1. Cek Kewajaran Harga

Digunakan untuk memeriksa kewajaran harga komoditas berdasarkan rentang harga minimum dan maksimum yang telah ditentukan.

Pengguna dapat:

- Mencari dan memilih komoditas.
- Melihat satuan serta batas kewajaran harga.
- Memasukkan harga hasil wawancara.
- Mengetahui status kewajaran harga secara otomatis.

### 2. Referensi Harga

Menyediakan informasi referensi harga komoditas yang dapat digunakan sebagai acuan dalam proses pengecekan harga.

Informasi yang ditampilkan meliputi nama komoditas, satuan, serta rentang harga minimum dan maksimum.

### 3. Prediksi Harga

Digunakan untuk memperkirakan perkembangan harga komoditas berdasarkan data historis harga pasar menggunakan metode SARIMA.

Fitur ini mencakup:

- Prediksi harga komoditas secara manual.
- Pembaruan hasil prediksi secara otomatis.
- Visualisasi data historis dan hasil prediksi.
- Ringkasan komoditas dengan perubahan harga tertinggi.

Pemilihan parameter SARIMA dilakukan melalui pengujian stasioneritas menggunakan Augmented Dickey-Fuller (ADF) dan pencarian kombinasi parameter berdasarkan nilai Akaike Information Criterion (AIC).

### 4. Kelola Data

Digunakan oleh Pengelola Data untuk mengelola data yang digunakan dalam aplikasi.

Fitur ini mencakup:

- Memperbarui data master komoditas.
- Mengunggah data terbaru.
- Mengelola data batas kewajaran harga.
- Menyimpan riwayat dan versi data.
- Mengunduh serta memulihkan versi data sebelumnya.

### 5. Hak Akses Pengguna

Aplikasi memiliki dua jenis pengguna dengan hak akses yang berbeda:

| Pengguna         | Hak Akses                                                 |
| ---------------- | --------------------------------------------------------- |
| Petugas Lapangan | Cek Kewajaran Harga, Referensi Harga, dan Prediksi Harga. |
| Pengelola Data   | Seluruh fitur Petugas Lapangan serta Kelola Data.         |

## Teknologi yang Digunakan

- **Python** – bahasa pemrograman utama.
- **Flask** – framework backend aplikasi web.
- **Jinja2** – template engine untuk menampilkan halaman web.
- **HTML, CSS, dan JavaScript** – pengembangan antarmuka dan interaksi pengguna.
- **Statsmodels** – implementasi metode SARIMA dan pengujian statistik.
- **Pandas** – pengolahan data.
- **JSON** – penyimpanan data master, harga harian, dan metadata riwayat.
- **APScheduler** – penjadwalan proses pembaruan data otomatis.
- **Gunicorn** – server aplikasi untuk deployment.

## Struktur Project

```text
webapp/
├── app.py
├── sarima.py
├── update_pihps.py
├── import_harga_harian.py
├── import_master_data.py
├── bersihkan_harga_harian.py
├── satuan.py
├── tambah_satuan.py
├── requirements.txt
├── Procfile
├── README.md
│
├── data/
│   ├── harga_harian.json
│   ├── master_data.json
│   ├── RH_KABU__SUSENAS_MARET_.xlsx
│   ├── riwayat_master_meta.json
│   ├── template_batas_kewajaran.xlsx
│   ├── versi_aktif.json
│   └── riwayat_master_data/
│
├── data_seed/
│   ├── harga_harian.json
│   ├── master_data.json
│   ├── RH_KABU__SUSENAS_MARET_.xlsx
│   ├── riwayat_master_meta.json
│   ├── template_batas_kewajaran.xlsx
│   ├── versi_aktif.json
│   └── riwayat_master_data/
│
├── templates/
│   ├── base.html
│   ├── home.html
│   ├── about.html
│   ├── login.html
│   ├── cek_kewajaran.html
│   ├── komoditas.html
│   ├── prediksi.html
│   └── kelola_data.html
│
└── static/
    ├── style.css
    ├── script.js
    ├── komoditas.js
    ├── prediksi.js
    └── images/
        └── logo-cekas.png
```

**Keterangan:**

- `app.py`: backend utama, routing, autentikasi, dan pengelolaan fitur aplikasi.
- `sarima.py`: implementasi proses analisis dan prediksi menggunakan SARIMA.
- `update_pihps.py`: proses pembaruan data harga pasar dari PIHPS.
- `import_harga_harian.py`: pengolahan dan impor data harga harian.
- `import_master_data.py`: proses pengolahan data master komoditas.
- `bersihkan_harga_harian.py`: proses pembersihan data harga harian.
- `satuan.py` dan `tambah_satuan.py`: modul pendukung pengelolaan satuan.
- `data/`: penyimpanan data utama yang digunakan dan diperbarui oleh aplikasi.
- `data_seed/`: salinan data awal untuk inisialisasi penyimpanan saat deployment.
- `riwayat_master_meta.json`: penyimpanan metadata riwayat perubahan master data.
- `riwayat_master_data/`: penyimpanan berkas versi atau cadangan master data.
- `templates/`: kumpulan halaman HTML aplikasi.
- `static/`: berkas CSS, JavaScript, dan gambar.

## Persyaratan Sistem

Sebelum menjalankan aplikasi secara lokal, pastikan perangkat telah memiliki:

1. Python 3.
2. Pip untuk instalasi library Python.
3. Browser untuk mengakses aplikasi.

## Cara Menjalankan Aplikasi Secara Lokal

1. Buka terminal atau Command Prompt.
2. Masuk ke direktori project:

   ```bash
   cd webapp
   ```

3. Buat virtual environment:

   ```bash
   python -m venv venv
   ```

4. Aktifkan virtual environment.

   **Windows:**

   ```bash
   venv\Scripts\activate
   ```

   **Mac/Linux:**

   ```bash
   source venv/bin/activate
   ```

5. Instal seluruh library yang dibutuhkan:

   ```bash
   pip install -r requirements.txt
   ```

6. Jalankan aplikasi:

   ```bash
   python app.py
   ```

7. Buka browser dan akses alamat berikut:

   ```text
   http://127.0.0.1:5000
   ```

8. Untuk menghentikan aplikasi, tekan `CTRL + C` pada terminal.

## Pengelolaan dan Pembaruan Data

Aplikasi menggunakan file JSON sebagai media penyimpanan data. Data utama yang digunakan meliputi:

- `master_data.json`: data master komoditas dan batas kewajaran harga.
- `harga_harian.json`: data historis harga pasar harian.
- `riwayat_master_meta.json`: metadata riwayat perubahan data master.
- `versi_aktif.json`: informasi versi master data yang sedang digunakan.

Data master komoditas digunakan pada fitur Cek Kewajaran Harga dan Referensi Harga, sedangkan data historis harga harian digunakan pada fitur Prediksi Harga.

Pembaruan data master dapat dilakukan melalui fitur Kelola Data oleh Pengelola Data. Aplikasi juga menyediakan mekanisme penyimpanan versi dan pemulihan data sebelumnya.

## Pembaruan Harga Otomatis

Aplikasi dilengkapi mekanisme penjadwalan pembaruan data harga pasar menggunakan APScheduler.

Proses pembaruan dijadwalkan pada hari kerja pukul 15.30 WIB melalui modul `update_pihps.py`.

Data harga yang diperbarui digunakan sebagai sumber data historis untuk mendukung proses prediksi harga menggunakan SARIMA.

Proses penjadwalan berjalan selama aplikasi aktif. Apabila aplikasi mengalami penghentian sementara, mekanisme pengecekan pembaruan saat aplikasi dijalankan kembali dapat membantu menangani pembaruan yang terlewat sesuai implementasinya.

## Metode Prediksi Harga

Prediksi harga pada aplikasi CEKAS menggunakan metode **SARIMA**.

Secara umum, tahapan proses prediksi meliputi:

1. Mengambil data historis harga komoditas.
2. Melakukan pengujian stasioneritas menggunakan ADF.
3. Melakukan differencing apabila diperlukan.
4. Menentukan kombinasi parameter SARIMA melalui grid search.
5. Memilih model berdasarkan nilai AIC.
6. Menghasilkan prediksi harga berdasarkan model terpilih.

Parameter model dinyatakan dalam bentuk:

```text
SARIMA (p,d,q)(P,D,Q)s
```

Hasil prediksi digunakan untuk memberikan gambaran perkembangan harga komoditas berdasarkan pola historis yang tersedia.

## Deployment

Aplikasi CEKAS dapat dijalankan pada server hosting yang mendukung aplikasi Python dan Flask.

Untuk deployment, project ini menggunakan konfigurasi Gunicorn melalui file `Procfile`.

Penyimpanan data menggunakan persistent storage agar perubahan data dan riwayat versi tetap tersimpan ketika aplikasi mengalami restart atau deployment ulang.

Variabel lingkungan seperti `SECRET_KEY` dan `UPLOAD_PASSWORD` perlu dikonfigurasi melalui pengaturan environment pada layanan hosting.

## Catatan Pengembangan

- Aplikasi dikembangkan menggunakan Flask dengan template Jinja2.
- Penyimpanan data menggunakan file JSON, bukan DBMS seperti MySQL atau PostgreSQL.
- Data master komoditas difokuskan pada cakupan Susenas untuk kebutuhan pengembangan aplikasi ini.
- Data historis harga pasar digunakan sebagai masukan dalam proses prediksi SARIMA.
- Folder `data_seed/` digunakan sebagai sumber data awal ketika melakukan inisialisasi persistent storage.
- File `.env`, virtual environment, dan folder `__pycache__/` tidak perlu disertakan dalam repository.

---

**CEKAS – Cek Kewajaran dan Prediksi Harga**

Aplikasi berbasis web untuk mendukung pengecekan kewajaran harga, penyediaan referensi harga, pengelolaan data, dan prediksi harga komoditas.
