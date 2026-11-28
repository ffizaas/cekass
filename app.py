"""
Alat Cek Kewajaran Harga Komoditas - Susenas
------------------------------------------------------
Cara jalanin (lokal):
    pip install -r requirements.txt
    python app.py
Lalu buka http://127.0.0.1:5000 di browser.
"""
import hashlib
from io import BytesIO

from dotenv import load_dotenv
load_dotenv()

import json
import os
import requests
import shutil
import datetime
import threading
from pathlib import Path

from flask import (
    Flask, render_template, jsonify, request,
    redirect, url_for, flash, send_from_directory,
    send_file, session
)

import storage
from satuan import tentukan_satuan
from import_master_data import baca_master_data_dari_excel

app = Flask(__name__)

# ─── Validasi konfigurasi wajib ─────────────────────
if not os.environ.get("UPLOAD_PASSWORD"):
    raise RuntimeError(
        "UPLOAD_PASSWORD belum di-set di file .env!\n"
        "Copy file .env.example menjadi .env, lalu isi UPLOAD_PASSWORD "
        "dengan password yang kuat (minimal 8 karakter)."
    )

if not os.environ.get("SECRET_KEY"):
    raise RuntimeError(
        "SECRET_KEY belum di-set di file .env!\n"
        "Generate dengan: python -c \"import secrets; print(secrets.token_hex(32))\"\n"
        "Lalu isi di file .env: SECRET_KEY=<hasil-generate>"
    )

if len(os.environ.get("UPLOAD_PASSWORD", "")) < 8:
    raise RuntimeError(
        "UPLOAD_PASSWORD terlalu pendek (minimal 8 karakter). "
        "Ganti di file .env dengan password yang lebih kuat."
    )

# ──────────────────────────────────────────────────────────────
app.secret_key = os.environ["SECRET_KEY"]
UPLOAD_PASSWORD = os.environ["UPLOAD_PASSWORD"]

# ──────────────────────────────────────────────────────────────

# ---------------------------------------------------------------
# 1. Load data master sekali aja pas server nyala (bukan tiap request,
#    biar cepat -- ini kayak "cache" sederhana di memori).
# ---------------------------------------------------------------
MASTER_XLSX_PATH = Path(__file__).parent / "data" / "RH_KABU__SUSENAS_MARET_.xlsx"
MASTER_JSON_PATH = Path(__file__).parent / "data" / "master_data.json"

# Folder buat nyimpen cadangan versi lama tiap kali data ditimpa lewat
# halaman "Kelola Data" -- biar petugas tetap bisa lihat/download/pulihkan
# data Susenas versi sebelumnya, gak hilang begitu aja pas upload baru.
RIWAYAT_MASTER_DIR = Path(__file__).parent / "data" / "riwayat_master_data"
MAKS_RIWAYAT_MASTER = 20  # simpan 20 cadangan terbaru aja, biar folder gak numpuk

# versi_aktif.json nyimpen NAMA VERSI (mis. "Susenas 2026") yang lagi dipakai
# sekarang -- diisi petugas sendiri pas upload, cuma label, gak ngaruh ke
# validasi/perhitungan apa pun.
VERSI_AKTIF_PATH = Path(__file__).parent / "data" / "versi_aktif.json"
# riwayat_master_meta.json nyimpen nama versi buat tiap file cadangan di
# RIWAYAT_MASTER_DIR (dipisah dari file .xlsx-nya sendiri, biar gak perlu
# ngutak-atik nama file / lebih gampang di-parse balik).
RIWAYAT_META_PATH = Path(__file__).parent / "data" / "riwayat_master_meta.json"


def _muat_versi_aktif():
    if os.environ.get("VERCEL") == "1":
        try:
            isi = storage.download_file("master/versi_aktif.json")
            return json.loads(isi.decode("utf-8"))
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                pass
            else:
                raise
        except Exception:
            pass

    elif VERSI_AKTIF_PATH.exists():
        try:
            return json.loads(VERSI_AKTIF_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass

    return {"label": "Belum diberi nama versi", "diperbarui": None}


def _simpan_versi_aktif(label):
    isi = json.dumps(
        {
            "label": label,
            "diperbarui": datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S"),
        },
        ensure_ascii=False,
    ).encode("utf-8")

    if os.environ.get("VERCEL") == "1":
        storage.upload_file(
            "master/versi_aktif.json",
            isi,
            "application/json"
        )
    else:
        VERSI_AKTIF_PATH.write_text(
            isi.decode("utf-8"),
            encoding="utf-8"
        )


def _muat_meta_riwayat():
    if os.environ.get("VERCEL") == "1":
        try:
            isi = storage.download_file("master/riwayat_master_meta.json")
            return json.loads(isi.decode("utf-8"))
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return []
            raise

    if RIWAYAT_META_PATH.exists():
        try:
            return json.loads(RIWAYAT_META_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass

    return []


def _catat_meta_riwayat(nama_file, label):
    daftar = _muat_meta_riwayat()
    daftar.append({
        "nama_file": nama_file,
        "label": label or "Tanpa nama"
    })

    if os.environ.get("VERCEL") == "1":
        isi = json.dumps(daftar, ensure_ascii=False).encode("utf-8")
        storage.upload_file(
            "master/riwayat_master_meta.json",
            isi,
            "application/json"
        )
    else:
        daftar = [
            d for d in daftar
            if (RIWAYAT_MASTER_DIR / d["nama_file"]).exists()
        ]
        RIWAYAT_META_PATH.write_text(
            json.dumps(daftar, ensure_ascii=False),
            encoding="utf-8"
        )

def _backup_master_xlsx(label=None):
    """Mencadangkan file Excel aktif sebelum diganti."""

    if os.environ.get("VERCEL") == "1":
        try:
            isi = storage.download_file(
                "master/RH_KABU__SUSENAS_MARET_.xlsx"
            )
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return
            raise

        stempel = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
        nama_file = f"master_data_{stempel}.xlsx"
        path_riwayat = f"master/riwayat/{nama_file}"

        storage.upload_file(
            path_riwayat,
            isi,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        # Batasi jumlah riwayat menjadi 20 file terbaru.
        semua = storage.list_files("master/riwayat")
        semua = [
            f for f in semua
            if f.get("name", "").endswith(".xlsx")
        ]

        semua.sort(
            key=lambda f: f.get("created_at") or f.get("updated_at") or "",
            reverse=True
        )

        for file_lama in semua[MAKS_RIWAYAT_MASTER:]:
            storage.delete_file(
                f"master/riwayat/{file_lama['name']}"
            )

        _catat_meta_riwayat(nama_file, label)

        # Sinkronkan metadata dengan file yang masih tersedia.
        nama_valid = {
            f["name"] for f in semua[:MAKS_RIWAYAT_MASTER]
        }
        daftar = [
            d for d in _muat_meta_riwayat()
            if d.get("nama_file") in nama_valid
        ]

        storage.upload_file(
            "master/riwayat_master_meta.json",
            json.dumps(daftar, ensure_ascii=False).encode("utf-8"),
            "application/json"
        )

    else:
        if not MASTER_XLSX_PATH.exists():
            return

        RIWAYAT_MASTER_DIR.mkdir(parents=True, exist_ok=True)

        stempel = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
        nama_file = f"master_data_{stempel}.xlsx"

        shutil.copy2(
            MASTER_XLSX_PATH,
            RIWAYAT_MASTER_DIR / nama_file
        )

        semua = sorted(
            RIWAYAT_MASTER_DIR.glob("*.xlsx"),
            key=lambda p: p.stat().st_mtime
        )

        for f in semua[:-MAKS_RIWAYAT_MASTER]:
            f.unlink(missing_ok=True)

        _catat_meta_riwayat(nama_file, label)


def _daftar_riwayat_master():
    """Menampilkan daftar cadangan data master."""

    label_per_file = {
        d["nama_file"]: d["label"]
        for d in _muat_meta_riwayat()
    }

    if os.environ.get("VERCEL") == "1":
        files = storage.list_files("master/riwayat")

        files = [
            f for f in files
            if f.get("name", "").endswith(".xlsx")
        ]

        files.sort(
            key=lambda f: f.get("created_at") or f.get("updated_at") or "",
            reverse=True
        )

        hasil = []

        for f in files:
            waktu = f.get("created_at") or f.get("updated_at")
            ukuran = (f.get("metadata") or {}).get("size", 0)

            tanggal = ""
            if waktu:
                try:
                    tanggal = datetime.datetime.fromisoformat(
                        waktu.replace("Z", "+00:00")
                    ).strftime("%d-%m-%Y")
                except (ValueError, TypeError):
                    pass

            hasil.append({
                "nama_file": f["name"],
                "label": label_per_file.get(
                    f["name"], "Tanpa nama"
                ),
                "waktu": tanggal,
                "ukuran_kb": round(int(ukuran) / 1024, 1)
            })

        return hasil

    if not RIWAYAT_MASTER_DIR.exists():
        return []

    files = sorted(
        RIWAYAT_MASTER_DIR.glob("*.xlsx"),
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )

    return [
        {
            "nama_file": f.name,
            "label": label_per_file.get(f.name, "Tanpa nama"),
            "waktu": datetime.datetime.fromtimestamp(
                f.stat().st_mtime
            ).strftime("%d-%m-%Y"),
            "ukuran_kb": round(f.stat().st_size / 1024, 1),
        }
        for f in files
    ]


def _muat_master_data():

    # MODE VERCEL: baca dari Supabase Storage
    if os.environ.get("VERCEL") == "1":

        try:
            isi_json = storage.download_file("master/master_data.json")
            data = json.loads(isi_json.decode("utf-8"))

            if not isinstance(data, list):
                raise ValueError("Format master_data.json harus berupa list.")

            print(
                f"[master_data] Memuat {len(data)} komoditas dari Supabase."
            )
            return data

        except requests.exceptions.HTTPError as e:
            if e.response is None or e.response.status_code != 404:
                raise

            print(
                "[master_data] JSON belum tersedia. "
                "Membaca ulang dari Excel Supabase."
            )

            isi_xlsx = storage.download_file(
                "master/RH_KABU__SUSENAS_MARET_.xlsx"
            )

            data = baca_master_data_dari_excel(BytesIO(isi_xlsx))

            storage.upload_file(
                "master/master_data.json",
                json.dumps(
                    data,
                    ensure_ascii=False,
                    indent=None
                ).encode("utf-8"),
                "application/json"
            )

            return data

    # MODE LOKAL: tetap gunakan folder data seperti sebelumnya
    xlsx_ada = MASTER_XLSX_PATH.exists()
    json_ada = MASTER_JSON_PATH.exists()

    xlsx_lebih_baru = (
        xlsx_ada
        and json_ada
        and MASTER_XLSX_PATH.stat().st_mtime
        > MASTER_JSON_PATH.stat().st_mtime
    )

    if xlsx_ada and (not json_ada or xlsx_lebih_baru):
        print("[master_data] Membaca ulang dari Excel:", MASTER_XLSX_PATH)

        data = baca_master_data_dari_excel(MASTER_XLSX_PATH)

        MASTER_JSON_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=None),
            encoding="utf-8"
        )

        return data

    if json_ada:
        with open(MASTER_JSON_PATH, "r", encoding="utf-8") as f:
            return json.load(f)

    print(
        "[master_data] Tidak ada data master -- "
        "fitur Cek Kewajaran & Referensi Harga bakal kosong."
    )

    return []


MASTER_DATA = _muat_master_data()

# Bikin "index" cepat: Label -> data komoditas, biar lookup gak perlu
# looping semua item tiap kali ada request (mirip fungsi MATCH di Excel).
DATA_BY_LABEL = {item["Label"]: item for item in MASTER_DATA}

# ---------------------------------------------------------------
# 1b. Data harga pasar harian (buat fitur Prediksi Harga).
#
#     Agar "python app.py" langsung jalan tanpa langkah manual tambahan,
#     import-nya dipanggil otomatis di sini kalau perlu:
#       - Kalau data/harga_harian.json belum ada -> generate dari Excel.
#       - Kalau Excel-nya lebih baru dari json (misal abis diupdate)
#         -> generate ulang, biar datanya gak basi.
#       - Kalau json udah ada & masih up-to-date -> cukup baca json-nya
#         (lebih cepat, gak perlu buka Excel tiap kali server nyala).
#     Fungsi baca Excel-nya sendiri ada di import_harga_harian.py biar
#     bisa juga dijalanin manual ("python import_harga_harian.py") kalau
#     mau, misalnya buat debug tanpa nyalain server.
#     Kalau dua-duanya (json maupun Excel sumber) gak ada, fitur
#     prediksi otomatis nonaktif (lihat inject_page_flags di bawah).
HARGA_HARIAN_PATH = Path(__file__).parent / "data" / "harga_harian.json"
HARGA_HARIAN_XLSX_PATH = Path(__file__).parent / "data" / "Tabel_Harga_Berdasarkan_Daerah.xlsx"


def _muat_harga_harian():

    if os.environ.get("VERCEL") == "1":
        try:
            isi = storage.download_file("harga/harga_harian.json")
            data = json.loads(isi.decode("utf-8"))

            if not isinstance(data, list):
                raise ValueError(
                    "Format harga_harian.json harus berupa list."
                )

            print(
                f"[harga_harian] Memuat {len(data)} record dari Supabase."
            )
            return data

        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                print(
                    "[harga_harian] File tidak tersedia di Supabase -- "
                    "fitur Prediksi Harga nonaktif."
                )
                return []
            raise

    if HARGA_HARIAN_PATH.exists():
        with open(HARGA_HARIAN_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        print(
            f"[harga_harian] Memuat {len(data)} record dari harga_harian.json"
        )
        return data

    print(
        "[harga_harian] Tidak ada data/harga_harian.json -- "
        "fitur Prediksi Harga nonaktif."
    )

    return []

def _bangun_index_harga_harian(harga_harian):
    """Dari list record harga_harian.json, bangun 3 index yang dipakai di
    seluruh app: HARGA_PER_NAMA, GRUP_PER_NAMA, SATUAN_PER_NAMA. Dipisah
    jadi fungsi (bukan kode lurus di level modul) biar bisa dipanggil ULANG
    tiap ada update data harian otomatis (lihat _update_harga_harian_otomatis
    di bawah), tanpa perlu restart server."""
    harga_per_nama = {}
    for baris in harga_harian:
        harga_per_nama.setdefault(baris["nama"], []).append(
            {"tanggal": baris["tanggal"], "harga": baris["harga"]}
        )
    for nama in harga_per_nama:
        harga_per_nama[nama].sort(key=lambda p: p["tanggal"])

    grup_per_nama = {b["nama"]: b["grup"] for b in harga_harian}

    # Fallback ke tentukan_satuan() kalau ada record lama yang belum sempat
    # dimigrasi dan belum punya field "satuan" di JSON-nya.
    satuan_per_nama = {}
    for _baris in harga_harian:
        if _baris["nama"] not in satuan_per_nama:
            satuan_per_nama[_baris["nama"]] = _baris.get("satuan") or tentukan_satuan(
                _baris["nama"]
            )

    return harga_per_nama, grup_per_nama, satuan_per_nama


HARGA_HARIAN = _muat_harga_harian()
HARGA_PER_NAMA, GRUP_PER_NAMA, SATUAN_PER_NAMA = _bangun_index_harga_harian(HARGA_HARIAN)

# ---------------------------------------------------------------
# 1c. Prediksi harga -- SEKARANG MURNI PAKAI SARIMA (statsmodels), metode
#     tren-linear manual yang dulu ada di sini udah dihapus/diganti.
#     Lihat sarima.py buat detail tahapannya (uji ADF, differencing,
#     grid search order, dst).
#
#     PENTING soal performa: SARIMA itu berat -- grid search order per
#     komoditas makan waktu ~1 detik. Kalau dihitung ulang tiap kali
#     halaman Prediksi dibuka buat SEMUA komoditas sekaligus (buat daftar
#     "Naik/Turun Tertinggi"), itu bisa bikin loading puluhan detik.
#     Makanya ringkasannya dihitung SEKALI di sini pas server nyala
#     (sama kayak pola MASTER_DATA di atas), bukan tiap ada request.
#     Konsekuensinya: waktu startup server jadi lebih lama (~1 detik x
#     jumlah komoditas), tapi halaman Prediksi sendiri jadi instan.
from sarima import prediksi_sarima, ringkasan_sarima

MIN_TITIK_SARIMA = 40  # minimal titik data biar SARIMA bisa dilatih (lihat sarima.py)


def ringkas_arah_sarima(seri, jumlah_hari=7):
    return ringkasan_sarima(seri, jumlah_hari=jumlah_hari)


def _hitung_ringkasan_prediksi():
    hasil = []
    for nama, seri in HARGA_PER_NAMA.items():
        if len(seri) < MIN_TITIK_SARIMA:
            continue
        try:
            harga_terakhir, harga_prediksi, persen, status = ringkas_arah_sarima(seri)
        except Exception as e:
            # Kalau SARIMA gagal konvergen buat komoditas tertentu, lewati
            # aja komoditas itu di ringkasan -- jangan bikin server gagal start.
            print(f"[prediksi] Lewati '{nama}' dari ringkasan, SARIMA gagal: {e}")
            continue
        hasil.append(
            {
                "nama": nama,
                "grup": GRUP_PER_NAMA[nama],
                "satuan": SATUAN_PER_NAMA.get(nama, "Kg"),
                "harga_terakhir": harga_terakhir,
                "harga_prediksi": harga_prediksi,
                "persen_perubahan": persen,
                "status": status,
            }
        )
    return hasil

# Ringkasan SARIMA dihitung secara lazy saat endpoint dipanggil.
# Tujuannya agar aplikasi tidak lambat saat startup.
RINGKASAN_PREDIKSI = None
RINGKASAN_PREDIKSI_PATH = "prediksi/ringkasan_prediksi.json"

def _tanggal_terakhir_harga():
    tanggal = [
        baris.get("tanggal")
        for baris in HARGA_HARIAN
        if baris.get("tanggal")
    ]

    return max(tanggal) if tanggal else None


def _muat_ringkasan_prediksi():
    if os.environ.get("VERCEL") == "1":
        try:
            isi = storage.download_file(RINGKASAN_PREDIKSI_PATH)
            cache = json.loads(isi.decode("utf-8"))

            if cache.get("tanggal_data_terakhir") != _tanggal_terakhir_harga():
                print("[prediksi] Cache sudah kedaluwarsa.")
                return None

            return cache.get("ringkasan")

        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return None
            raise
        except Exception as e:
            print(f"[prediksi] Gagal memuat cache: {e}")
            return None

    return None


def _simpan_ringkasan_prediksi(data):
    cache = {
        "tanggal_data_terakhir": _tanggal_terakhir_harga(),
        "ringkasan": data
    }

    isi = json.dumps(
        cache,
        ensure_ascii=False,
        indent=2
    ).encode("utf-8")

    if os.environ.get("VERCEL") == "1":
        storage.upload_file(
            RINGKASAN_PREDIKSI_PATH,
            isi,
            "application/json"
        )


# ---------------------------------------------------------------
# 1d. Update data harga harian OTOMATIS setiap hari, langsung dari server
#     yang lagi jalan -- gak perlu jalanin update_pihps.py manual atau
#     Task Scheduler/cron di luar. Alurnya:
#       1. Tiap hari jam UPDATE_HARIAN_JAM:UPDATE_HARIAN_MENIT, ambil data
#          harga terbaru dari PIHPS (pakai fungsi yang sama persis dengan
#          update_pihps.py, lihat import di bawah).
#       2. harga_harian.json ditulis ulang.
#       3. HARGA_HARIAN, HARGA_PER_NAMA, GRUP_PER_NAMA, SATUAN_PER_NAMA
#          di-reload dari file yang baru.
#       4. RINGKASAN_PREDIKSI dihitung ULANG (SARIMA buat semua komoditas)
#          -- ini yang paling berat (~1 detik x jumlah komoditas), makanya
#          dijadwalin dini hari (jam sepi) biar gak kena pas ada yang lagi
#          buka menu Prediksi Harga.
#     Kalau proses ini gagal (mis. PIHPS lagi down), data yang lama TETAP
#     dipakai -- gak ada apa pun yang ketimpa sebelum proses baru selesai
#     dengan sukses.
# ---------------------------------------------------------------
import update_pihps

# Default jam 15:30 WIB -- PIHPS sendiri baru publish data hari itu mulai
# jam 10.00, tiap 2 jam, sampai jam 13.00 WIB (asumsi gak ada kendala
# teknis), khusus hari kerja. Jam 15:30 dipilih biar ada buffer ~2.5 jam
# kalau publish-nya telat atau ada revisi data setelah jam 13.00.
UPDATE_HARIAN_JAM = int(os.environ.get("UPDATE_HARIAN_JAM", 15))
UPDATE_HARIAN_MENIT = int(os.environ.get("UPDATE_HARIAN_MENIT", 30))


def _update_harga_harian_otomatis():
    global HARGA_HARIAN, HARGA_PER_NAMA, GRUP_PER_NAMA, SATUAN_PER_NAMA, RINGKASAN_PREDIKSI

    print("[update-harian] Mulai ambil data PIHPS terbaru...")

    # Pastikan update_pihps.py baca/tulis ke file yang SAMA dengan yang
    # dipakai app ini (path absolut) -- bawaannya dia pakai path relatif
    # "data/harga_harian.json", yang bisa salah folder kalau server
    # dijalanin dari direktori kerja yang beda.
    update_pihps.JSON_FILE = str(HARGA_HARIAN_PATH)

    try:
        update_pihps.main()
    except Exception as e:
        print(f"[update-harian] GAGAL ambil/update data PIHPS: {e}")
        print("[update-harian] Data yang lama tetap dipakai, coba lagi besok.")
        return False

    # Reload data + index dari file yang baru aja ditulis update_pihps.main()
    HARGA_HARIAN = _muat_harga_harian()
    HARGA_PER_NAMA, GRUP_PER_NAMA, SATUAN_PER_NAMA = _bangun_index_harga_harian(
        HARGA_HARIAN
    )

    # Hitung ulang ringkasan berdasarkan data harga terbaru.
    RINGKASAN_PREDIKSI = None

    try:
        print("[update-harian] Menghitung ulang ringkasan SARIMA...")
        _t0 = datetime.datetime.now()

        RINGKASAN_PREDIKSI = _hitung_ringkasan_prediksi()
        _simpan_ringkasan_prediksi(RINGKASAN_PREDIKSI)

        _detik = (datetime.datetime.now() - _t0).total_seconds()
        print(f"[update-harian] Ringkasan SARIMA diperbarui dalam {_detik:.1f} detik.")

    except Exception as e:
        RINGKASAN_PREDIKSI = None
        print(f"[update-harian] Gagal memperbarui ringkasan SARIMA: {e}")

    print("[update-harian] Data harga berhasil diperbarui.")
    return True


def _mulai_scheduler_harian():
    """Menjalankan scheduler hanya pada lingkungan lokal."""

    # Vercel menggunakan mekanisme Cron, bukan background scheduler.
    if os.environ.get("VERCEL") == "1":
        print(
            "[update-harian] APScheduler NONAKTIF di Vercel. "
            "Pembaruan akan menggunakan Vercel Cron."
        )
        return

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:
        print(
            "[update-harian] Package 'apscheduler' belum terinstall -- "
            "update harga harian otomatis NONAKTIF."
        )
        return

    scheduler = BackgroundScheduler(timezone="Asia/Jakarta")
    scheduler.add_job(
        _update_harga_harian_otomatis,
        trigger="cron",
        day_of_week="mon-fri",
        hour=UPDATE_HARIAN_JAM,
        minute=UPDATE_HARIAN_MENIT,
        id="update_harga_harian",
    )
    scheduler.start()
    print(
        f"[update-harian] Scheduler aktif -- update otomatis Senin-Jumat jam "
        f"{UPDATE_HARIAN_JAM:02d}:{UPDATE_HARIAN_MENIT:02d} WIB."
    )


def _hari_kerja_sebelumnya(dari_tanggal):
    """Mundur 1 hari kalender dari dari_tanggal, terus mundur terus kalau
    kena Sabtu/Minggu -- dipakai buat nentuin 'hari kerja terakhir yang
    seharusnya udah ada datanya' relatif ke hari ini."""
    d = dari_tanggal - datetime.timedelta(days=1)
    while d.weekday() >= 5:  # 5=Sabtu, 6=Minggu
        d -= datetime.timedelta(days=1)
    return d


def _perlu_catch_up():
    """True kalau data harga_harian.json udah ketinggalan LEBIH dari 1 hari
    kerja dari hari ini -- artinya kemungkinan besar jadwal jam tetap
    (15:30 WIB) kelewat karena server sempat mati pas jam segitu (skenario
    umum kalau masih dites manual buka-tutup 'python app.py', beda sama
    kondisi deploy yang server-nya nyala nonstop)."""
    if not HARGA_HARIAN:
        return True
    tanggal_terakhir_str = max(
        (item["tanggal"] for item in HARGA_HARIAN if item.get("tanggal")), default=None
    )
    if tanggal_terakhir_str is None:
        return True
    tanggal_terakhir = datetime.date.fromisoformat(tanggal_terakhir_str)
    hari_ini = datetime.date.today()
    batas_wajar = _hari_kerja_sebelumnya(hari_ini)  # hari kerja terakhir sebelum hari ini
    return tanggal_terakhir < batas_wajar


_mulai_scheduler_harian()

# Selain jadwal jam tetap di atas (buat server yang nyala nonstop pas
# deploy), cek juga di sini SETIAP KALI "python app.py"/gunicorn baru
# nyala: kalau datanya udah ketinggalan lebih dari 1 hari kerja, langsung
# update SEKARANG JUGA -- gak perlu nunggu jam 15:30. Ini nutup celah
# yang bikin data bisa nyangkut berhari-hari kalau server cuma dinyalain
# sebentar-sebentar pas testing manual.
# Dijalanin di THREAD terpisah (bukan langsung/blocking) biar halaman web
# tetap bisa langsung diakses sementara update+hitung ulang SARIMA (bisa
# ~30-45 detik) jalan di belakang layar.
if os.environ.get("VERCEL") != "1" and _perlu_catch_up():
    print(
        "[update-harian] Data lebih dari 1 hari kerja ketinggalan -- "
        "catch-up otomatis sekarang (gak nunggu jam 15:30)..."
    )
    threading.Thread(target=_update_harga_harian_otomatis, daemon=True).start()


# ---------------------------------------------------------------
# 2. Flag halaman yang sudah/belum dibangun -- dipakai base.html
#    buat nge-nonaktifin link navbar yang halamannya belum ada.
#    Ganti jadi True kalau halamannya sudah dibuat.
# ---------------------------------------------------------------
@app.context_processor
def inject_page_flags():
    return {
        "komoditas_ready": True,
        "about_ready": True,
        "prediksi_ready": len(HARGA_HARIAN) > 0,
    }


# ---------------------------------------------------------------
# 3. Halaman-halaman
# ---------------------------------------------------------------
@app.route("/")
def home():
    return render_template(
        "home.html",
        active_page="home",
        jumlah_komoditas_susenas=len(MASTER_DATA),
        jumlah_komoditas_prediksi=len(HARGA_PER_NAMA),
    )


@app.route("/cek-kewajaran")
def cek_kewajaran():
    return render_template("cek_kewajaran.html", active_page="cek")


@app.route("/komoditas")
def komoditas():
    # Data versi AKTIF langsung di-embed ke halaman (lihat komoditas.html),
    # jadi buat versi aktif frontend gak perlu manggil API terpisah. Buat
    # versi LAMA (dipilih lewat dropdown), baru diambil on-demand lewat
    # /api/referensi/<nama_file> -- lihat komentar di route itu.
    versi_aktif = _muat_versi_aktif()
    daftar_versi = [{"nama_file": "aktif", "label": f"{versi_aktif['label']} (Aktif)"}]
    for item in _daftar_riwayat_master():
        daftar_versi.append(
            {
                "nama_file": item["nama_file"],
                "label": f"{item['label']} \u00b7 (Arsip)",
            }
        )
    return render_template(
        "komoditas.html",
        active_page="komoditas",
        data=MASTER_DATA,
        daftar_versi=daftar_versi,
    )


# ---------------------------------------------------------------
# 3c. Ambil data komoditas dari versi LAMA (dipilih di dropdown "Versi
#     Data" halaman Referensi Harga). Ini READ-ONLY -- cuma mem-parsing
#     file cadangan on-demand terus dikirim ke frontend, SAMA SEKALI
#     GAK NGUBAH MASTER_DATA/DATA_BY_LABEL yang lagi aktif dipakai menu
#     Cek Kewajaran. Kalau mau versi lama itu jadi AKTIF, pakai tombol
#     "Pulihkan" di halaman Kelola Data, bukan lewat sini.
# ---------------------------------------------------------------

@app.route("/api/referensi/<nama_file>")
def api_referensi_versi(nama_file):
    if nama_file == "aktif":
        return jsonify(MASTER_DATA)

    # Pastikan hanya nama file Excel yang diizinkan.
    if (
        not nama_file.endswith(".xlsx")
        or "/" in nama_file
        or "\\" in nama_file
        or nama_file in (".", "..")
    ):
        return jsonify({"error": "Versi data tidak ditemukan."}), 404

    try:
        if os.environ.get("VERCEL") == "1":
            isi = storage.download_file(
                f"master/riwayat/{nama_file}"
            )
            data = baca_master_data_dari_excel(BytesIO(isi))

        else:
            sumber_path = (
                RIWAYAT_MASTER_DIR / nama_file
            ).resolve()

            if (
                RIWAYAT_MASTER_DIR.resolve() not in sumber_path.parents
                or not sumber_path.exists()
            ):
                return jsonify(
                    {"error": "Versi data tidak ditemukan."}
                ), 404

            data = baca_master_data_dari_excel(sumber_path)

    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return jsonify(
                {"error": "Versi data tidak ditemukan."}
            ), 404

        return jsonify(
            {"error": "Gagal mengambil file versi dari penyimpanan."}
        ), 500

    except Exception as e:
        print(f"[referensi] Gagal membaca versi {nama_file}: {e}")
        return jsonify(
            {"error": "Gagal membaca file versi ini."}
        ), 500

    return jsonify(data)



@app.route("/about")
def about():
    return render_template(
        "about.html", 
        active_page="about",
        jumlah_komoditas_susenas=len(MASTER_DATA),
        jumlah_komoditas_prediksi=len(HARGA_PER_NAMA)
    )

@app.route("/login", methods=["GET", "POST"])
def login():
    # Jika sudah login, langsung ke halaman kelola data
    if session.get("is_admin"):
        return redirect(url_for("kelola_data"))
        
    if request.method == "POST":
        password = request.form.get("password", "")
        if password == UPLOAD_PASSWORD:
            session["is_admin"] = True
            flash("Login berhasil! Selamat datang, Pengelola Data.", "success")
            return redirect(url_for("kelola_data"))
        else:
            flash("Kata sandi salah. Silakan coba lagi.", "error")
            return redirect(url_for("login"))
            
    return render_template("login.html", active_page="login")

@app.route("/logout")
def logout():
    session.pop("is_admin", None)
    session.pop('_flashes', None) 
    flash("Anda telah berhasil logout.", "success")
    return redirect(url_for("login")) 

# ---------------------------------------------------------------
# 3b. Kelola Data -- petugas upload file Excel batas kewajaran (format
#     sama seperti RH_KABU__SUSENAS_MARET_.xlsx) langsung lewat browser,
#     tanpa perlu buka terminal / jalanin import_master_data.py manual.
#
#     Alurnya:
#       1. File yang diupload disimpan sementara dulu (BUKAN langsung
#          menimpa file lama), lalu dicoba dibaca pakai fungsi yang sama
#          dengan import_master_data.py.
#       2. Kalau berhasil dibaca DAN ada minimal 1 komoditas valid, baru
#          file lama ditimpa + master_data.json ditulis ulang + data di
#          memori (MASTER_DATA, DATA_BY_LABEL) di-reload langsung -- jadi
#          server GAK PERLU di-restart, perubahan langsung aktif.
#       3. Kalau gagal (format salah, kosong, dll), file lama TIDAK
#          disentuh sama sekali -- aman dari upload yang salah/rusak.
#
#     CATATAN PENTING: reload di memori ini cuma jalan bersih kalau
#     Gunicorn/servernya pakai 1 worker (lihat Procfile: --workers 1).
#     Kalau nanti workers ditambah, MASTER_DATA di tiap worker gak
#     otomatis ikut ke-update semua -- perlu restart proses biar semua
#     worker baca file yang baru.
# ---------------------------------------------------------------

@app.route("/kelola-data", methods=["GET", "POST"])
def kelola_data():
    global MASTER_DATA, DATA_BY_LABEL

    if not session.get("is_admin"):
        flash("Anda harus login untuk mengakses halaman ini.", "error")
        return redirect(url_for("login"))

    if request.method == "POST":
        file_upload = request.files.get("file_excel")

        if not file_upload or file_upload.filename == "":
            flash("Pilih file Excel (.xlsx) terlebih dahulu.", "error")
            return redirect(url_for("kelola_data"))

        if not file_upload.filename.lower().endswith(".xlsx"):
            flash("File harus berformat .xlsx.", "error")
            return redirect(url_for("kelola_data"))

        label_versi = request.form.get("label_versi", "").strip()

        if not label_versi:
            flash("Isi dulu nama versinya (misal: Susenas 2026).", "error")
            return redirect(url_for("kelola_data"))

        # Periksa apakah nama versi sudah pernah digunakan.
        versi_aktif_sekarang = _muat_versi_aktif()

        label_sudah_dipakai = (
            versi_aktif_sekarang.get("label") == label_versi
            or any(
                d.get("label") == label_versi
                for d in _muat_meta_riwayat()
            )
        )

        if label_sudah_dipakai:
            flash(
                f'Versi "{label_versi}" sudah pernah dipakai. '
                "Gunakan nama versi yang berbeda.",
                "error",
            )
            return redirect(url_for("kelola_data"))

        # Baca file upload ke memori.
        file_baru = file_upload.read()

        if not file_baru:
            flash("File Excel kosong.", "error")
            return redirect(url_for("kelola_data"))

        # Validasi struktur dan isi Excel sebelum mengubah data aktif.
        try:
            data_baru = baca_master_data_dari_excel(BytesIO(file_baru))
        except Exception as e:
            flash(
                f"Gagal membaca file ({e}). Pastikan strukturnya benar. "
                "Data lama tidak berubah.",
                "error",
            )
            return redirect(url_for("kelola_data"))

        if not data_baru:
            flash(
                "Tidak ada komoditas valid ditemukan. Data lama tidak berubah.",
                "error",
            )
            return redirect(url_for("kelola_data"))

        # Bandingkan hash file baru dengan Excel aktif.
        hash_baru = hashlib.md5(file_baru).hexdigest()
        file_lama = None

        try:
            if os.environ.get("VERCEL") == "1":
                try:
                    file_lama = storage.download_file(
                        "master/RH_KABU__SUSENAS_MARET_.xlsx"
                    )
                except requests.exceptions.HTTPError as e:
                    if e.response is None or e.response.status_code != 404:
                        raise
            elif MASTER_XLSX_PATH.exists():
                file_lama = MASTER_XLSX_PATH.read_bytes()

        except Exception as e:
            print(f"[kelola-data] Gagal membaca Excel aktif: {e}")
            flash(
                "Gagal memeriksa data aktif. Upload dibatalkan.",
                "error",
            )
            return redirect(url_for("kelola_data"))

        if file_lama is not None:
            hash_lama = hashlib.md5(file_lama).hexdigest()

            if hash_lama == hash_baru:
                flash(
                    "File ini identik dengan data yang sedang aktif. "
                    "Tidak ada perubahan yang dilakukan.",
                    "error",
                )
                return redirect(url_for("kelola_data"))

        # Cadangkan versi lama sebelum mengganti data aktif.
        versi_lama = _muat_versi_aktif()

        try:
            _backup_master_xlsx(label=versi_lama.get("label"))

            isi_json = json.dumps(
                data_baru,
                ensure_ascii=False,
                indent=None,
            ).encode("utf-8")

            if os.environ.get("VERCEL") == "1":
                storage.upload_file(
                    "master/RH_KABU__SUSENAS_MARET_.xlsx",
                    file_baru,
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet",
                )

                storage.upload_file(
                    "master/master_data.json",
                    isi_json,
                    "application/json",
                )

            else:
                MASTER_XLSX_PATH.write_bytes(file_baru)
                MASTER_JSON_PATH.write_bytes(isi_json)

            # Perbarui data aktif di memori.
            MASTER_DATA = data_baru
            DATA_BY_LABEL = {
                item["Label"]: item for item in MASTER_DATA
            }

            _simpan_versi_aktif(label_versi)

        except Exception as e:
            print(f"[kelola-data] Gagal menyimpan versi baru: {e}")
            flash(
                "Gagal menyimpan data baru. Periksa koneksi penyimpanan "
                "dan log server sebelum mencoba kembali.",
                "error",
            )
            return redirect(url_for("kelola_data"))

        flash(
            f'Berhasil! Versi "{label_versi}" ({len(data_baru)} komoditas) '
            "langsung aktif di menu Cek Kewajaran & Referensi Harga. "
            "Versi sebelumnya tersimpan di Riwayat.",
            "success",
        )
        return redirect(url_for("kelola_data"))

    return render_template(
        "kelola_data.html",
        active_page="kelola",
        versi_aktif=_muat_versi_aktif(),
        jumlah_komoditas=len(MASTER_DATA),
        riwayat=_daftar_riwayat_master(),
        maks_riwayat=MAKS_RIWAYAT_MASTER,
    )


@app.route("/kelola-data/template")
def unduh_template():
    """Mengirim file template Excel kosong untuk diisi pengguna."""

    if not session.get("is_admin"):
        flash("Anda harus login untuk mengunduh template.", "error")
        return redirect(url_for("login"))

    try:
        if os.environ.get("VERCEL") == "1":
            isi = storage.download_file(
                "template/template_batas_kewajaran.xlsx"
            )

            return send_file(
                BytesIO(isi),
                as_attachment=True,
                download_name="Template_Batas_Kewajaran.xlsx",
                mimetype=(
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
            )

        template_path = (
            Path(__file__).parent
            / "data"
            / "template_batas_kewajaran.xlsx"
        )

        if not template_path.exists():
            flash(
                "File template tidak ditemukan di server. "
                "Hubungi administrator.",
                "error",
            )
            return redirect(url_for("kelola_data"))

        return send_from_directory(
            template_path.parent,
            template_path.name,
            as_attachment=True,
            download_name="Template_Batas_Kewajaran.xlsx",
        )

    except Exception as e:
        print(f"[template] Gagal mengunduh template: {e}")
        flash("Gagal mengunduh template Excel.", "error")
        return redirect(url_for("kelola_data"))



@app.route("/kelola-data/unduh/<nama_file>")
def unduh_riwayat_master(nama_file):
    if not session.get("is_admin"):
        flash("Anda harus login untuk mengunduh file ini.", "error")
        return redirect(url_for("login"))

    # Validasi nama file.
    if (
        not nama_file.endswith(".xlsx")
        or "/" in nama_file
        or "\\" in nama_file
        or nama_file in (".", "..")
    ):
        flash("File riwayat tidak valid.", "error")
        return redirect(url_for("kelola_data"))

    try:
        if os.environ.get("VERCEL") == "1":
            isi = storage.download_file(
                f"master/riwayat/{nama_file}"
            )

            return send_file(
                BytesIO(isi),
                as_attachment=True,
                download_name=nama_file,
                mimetype=(
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
            )

        sumber_path = (
            RIWAYAT_MASTER_DIR / nama_file
        ).resolve()

        if (
            RIWAYAT_MASTER_DIR.resolve() not in sumber_path.parents
            or not sumber_path.is_file()
        ):
            flash("File riwayat tidak ditemukan.", "error")
            return redirect(url_for("kelola_data"))

        return send_from_directory(
            RIWAYAT_MASTER_DIR,
            nama_file,
            as_attachment=True,
        )

    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            flash("File riwayat tidak ditemukan.", "error")
        else:
            print(f"[riwayat] Gagal mengunduh file: {e}")
            flash("Gagal mengunduh file riwayat.", "error")

    except Exception as e:
        print(f"[riwayat] Gagal mengunduh file: {e}")
        flash("Gagal mengunduh file riwayat.", "error")

    return redirect(url_for("kelola_data"))



@app.route("/kelola-data/hapus", methods=["POST"])
def hapus_riwayat_master():
    """Hapus satu file backup dari riwayat."""

    if not session.get("is_admin"):
        flash("Anda harus login untuk menghapus data.", "error")
        return redirect(url_for("login"))

    nama_file = request.form.get("nama_file", "")

    # Validasi nama file agar tidak bisa mengakses lokasi lain.
    if (
        not nama_file.endswith(".xlsx")
        or "/" in nama_file
        or "\\" in nama_file
        or nama_file in (".", "..")
    ):
        flash("Nama file riwayat tidak valid.", "error")
        return redirect(url_for("kelola_data"))

    try:
        if os.environ.get("VERCEL") == "1":
            # Pastikan file tersedia sebelum dihapus.
            storage.download_file(
                f"master/riwayat/{nama_file}"
            )

            storage.delete_file(
                f"master/riwayat/{nama_file}"
            )

        else:
            sumber_path = (
                RIWAYAT_MASTER_DIR / nama_file
            ).resolve()

            if (
                RIWAYAT_MASTER_DIR.resolve() not in sumber_path.parents
                or not sumber_path.is_file()
            ):
                flash("File riwayat tidak ditemukan.", "error")
                return redirect(url_for("kelola_data"))

            sumber_path.unlink()

        # Perbarui metadata setelah file berhasil dihapus.
        daftar_meta = _muat_meta_riwayat()

        daftar_meta = [
            d for d in daftar_meta
            if d.get("nama_file") != nama_file
        ]

        isi_meta = json.dumps(
            daftar_meta,
            ensure_ascii=False
        ).encode("utf-8")

        if os.environ.get("VERCEL") == "1":
            storage.upload_file(
                "master/riwayat_master_meta.json",
                isi_meta,
                "application/json"
            )
        else:
            RIWAYAT_META_PATH.write_bytes(isi_meta)

        flash("File riwayat berhasil dihapus.", "success")

    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            flash("File riwayat tidak ditemukan.", "error")
        else:
            print(f"[riwayat] Gagal menghapus file: {e}")
            flash("Gagal menghapus file riwayat.", "error")

    except Exception as e:
        print(f"[riwayat] Gagal menghapus file: {e}")
        flash("Terjadi kesalahan saat menghapus file riwayat.", "error")

    return redirect(url_for("kelola_data"))



@app.route("/kelola-data/pulihkan", methods=["POST"])
def pulihkan_riwayat_master():
    global MASTER_DATA, DATA_BY_LABEL

    if not session.get("is_admin"):
        flash("Anda harus login untuk memulihkan data.", "error")
        return redirect(url_for("login"))

    nama_file = request.form.get("nama_file", "")

    # Validasi nama file.
    if (
        not nama_file.endswith(".xlsx")
        or "/" in nama_file
        or "\\" in nama_file
        or nama_file in (".", "..")
    ):
        flash("Nama file riwayat tidak valid.", "error")
        return redirect(url_for("kelola_data"))

    try:
        # Ambil file riwayat dari penyimpanan.
        if os.environ.get("VERCEL") == "1":
            file_pulihkan = storage.download_file(
                f"master/riwayat/{nama_file}"
            )
            sumber_excel = BytesIO(file_pulihkan)

        else:
            sumber_path = (
                RIWAYAT_MASTER_DIR / nama_file
            ).resolve()

            if (
                RIWAYAT_MASTER_DIR.resolve() not in sumber_path.parents
                or not sumber_path.is_file()
            ):
                flash("File riwayat tidak ditemukan.", "error")
                return redirect(url_for("kelola_data"))

            file_pulihkan = sumber_path.read_bytes()
            sumber_excel = BytesIO(file_pulihkan)

        data_pulihkan = baca_master_data_dari_excel(sumber_excel)

        if not data_pulihkan:
            flash("File riwayat ini tidak berisi komoditas valid.", "error")
            return redirect(url_for("kelola_data"))

        # Ambil label versi dari metadata.
        daftar_meta = _muat_meta_riwayat()

        label_dipulihkan = next(
            (
                d.get("label", "Tanpa nama")
                for d in daftar_meta
                if d.get("nama_file") == nama_file
            ),
            "Tanpa nama",
        )

        # Backup versi aktif sebelum pemulihan.
        versi_lama = _muat_versi_aktif()
        _backup_master_xlsx(label=versi_lama.get("label"))

        isi_json = json.dumps(
            data_pulihkan,
            ensure_ascii=False,
            indent=None
        ).encode("utf-8")

        if os.environ.get("VERCEL") == "1":
            # Simpan versi yang dipulihkan ke Supabase.
            storage.upload_file(
                "master/RH_KABU__SUSENAS_MARET_.xlsx",
                file_pulihkan,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

            storage.upload_file(
                "master/master_data.json",
                isi_json,
                "application/json"
            )

        else:
            MASTER_XLSX_PATH.write_bytes(file_pulihkan)
            MASTER_JSON_PATH.write_bytes(isi_json)

        # Perbarui data aktif di memori aplikasi.
        MASTER_DATA = data_pulihkan
        DATA_BY_LABEL = {
            item["Label"]: item for item in MASTER_DATA
        }

        _simpan_versi_aktif(label_dipulihkan)

        flash(
            f'Berhasil dipulihkan ke versi "{label_dipulihkan}" '
            f"({len(data_pulihkan)} komoditas).",
            "success",
        )

    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            flash("File riwayat tidak ditemukan.", "error")
        else:
            print(f"[pulihkan] Kesalahan penyimpanan: {e}")
            flash("Gagal memulihkan versi. Periksa penyimpanan dan log server.", "error")

    except Exception as e:
        print(f"[pulihkan] Gagal memulihkan versi: {e}")
        flash("Terjadi kesalahan saat memulihkan versi data.", "error")

    return redirect(url_for("kelola_data"))



@app.route("/prediksi")
def prediksi():
    daftar_komoditas = sorted(
        (
            {
                "nama": nama,
                "grup": GRUP_PER_NAMA[nama],
                "satuan": SATUAN_PER_NAMA.get(nama, "Kg"),
                "jumlah_titik": len(pts),
            }
            for nama, pts in HARGA_PER_NAMA.items()
        ),
        key=lambda k: (k["grup"], k["nama"]),
    )
    # Ambil tanggal data harga yang paling baru
    tanggal_terakhir = max(
        (item["tanggal"] for item in HARGA_HARIAN if item.get("tanggal")),
        default=None,
    )
    return render_template(
        "prediksi.html", active_page="prediksi", daftar_komoditas=daftar_komoditas, tanggal_terakhir=tanggal_terakhir,
    )


# ---------------------------------------------------------------
# 3. Endpoint pencarian komoditas (dipanggil dari JS pas user ngetik)
#    Contoh: GET /api/komoditas?q=beras
#
#    Parameter "sumber" dibiarin ada (walau sekarang MASTER_DATA cuma
#    Susenas) biar gampang diaktifin lagi kalau nanti cakupan Seruti
#    ditambahin balik -- filter sumber tetap dilakukan SEBELUM dipotong
#    ke 20 hasil, bukan sesudahnya (biar hasil dari satu sumber gak
#    "ketutup" duluan sama sumber lain kalau nanti ada >1 sumber lagi).
# ---------------------------------------------------------------
@app.route("/api/komoditas")
def cari_komoditas():
    query = request.args.get("q", "").strip().lower()
    sumber = request.args.get("sumber", "").strip()

    if not query:
        # Kalau kosong, jangan kirim semua item sekaligus, biar ringan.
        return jsonify([])

    hasil = [
        item for item in MASTER_DATA
        if query in item["Label"].lower()
        and (not sumber or item["Sumber"] == sumber)
    ]

    # Batasi maksimal 20 hasil biar dropdown gak kepanjangan
    return jsonify(hasil[:20])


# ---------------------------------------------------------------
# 4. Endpoint cek kewajaran harga
#    Contoh: GET /api/cek?label=Susenas - Beras ... (Kg)&harga=15000
# ---------------------------------------------------------------
@app.route("/api/cek")
def api_cek_harga():
    label = request.args.get("label", "")
    harga_raw = request.args.get("harga", "")

    item = DATA_BY_LABEL.get(label)
    if item is None:
        return jsonify({"error": "Komoditas tidak ditemukan"}), 404

    try:
        harga = float(harga_raw)
    except ValueError:
        return jsonify({"error": "Harga harus berupa angka"}), 400

    is_wajar = item["Min"] <= harga <= item["Max"]

    return jsonify({
        "nama": item["Nama"],
        "sumber": item["Sumber"],
        "satuan": item["Satuan"],
        "min": item["Min"],
        "max": item["Max"],
        "harga": harga,
        "status": "WAJAR" if is_wajar else "TIDAK WAJAR - CEK ULANG KE RESPONDEN",
        "wajar": is_wajar,
    })


# ---------------------------------------------------------------
# 5. Prediksi harga (menu "Prediksi Harga") -- murni SARIMA (statsmodels).
#    Implementasi lengkapnya (uji ADF, differencing, grid search order,
#    evaluasi RMSE holdout) ada di sarima.py lewat prediksi_sarima();
#    di sini cuma nge-wire ke endpoint + pakai cache RINGKASAN_PREDIKSI
#    yang udah dihitung di awal (lihat bagian 1c di atas).
# ---------------------------------------------------------------

@app.route("/api/prediksi/ringkasan")
def api_prediksi_ringkasan():
    global RINGKASAN_PREDIKSI

    if RINGKASAN_PREDIKSI is None:
        # 1. Coba ambil ringkasan yang sudah tersimpan di Supabase.
        RINGKASAN_PREDIKSI = _muat_ringkasan_prediksi()

    if RINGKASAN_PREDIKSI is None:
        # 2. Jika cache belum tersedia, hitung menggunakan SARIMA.
        print("[prediksi] Cache tidak ditemukan. Menghitung ringkasan SARIMA...")
        _t0 = datetime.datetime.now()

        RINGKASAN_PREDIKSI = _hitung_ringkasan_prediksi()

        _detik = (datetime.datetime.now() - _t0).total_seconds()
        print(f"[prediksi] Ringkasan selesai dalam {_detik:.1f} detik.")

        # 3. Simpan hasil perhitungan ke Supabase.
        try:
            _simpan_ringkasan_prediksi(RINGKASAN_PREDIKSI)
            print("[prediksi] Ringkasan berhasil disimpan ke cache.")
        except Exception as e:
            print(f"[prediksi] Gagal menyimpan cache: {e}")

    naik = sorted(
        (h for h in RINGKASAN_PREDIKSI if h["status"] == "naik"),
        key=lambda h: -h["persen_perubahan"],
    )[:5]

    turun = sorted(
        (h for h in RINGKASAN_PREDIKSI if h["status"] == "turun"),
        key=lambda h: h["persen_perubahan"],
    )[:5]

    return jsonify({
        "naik_tertinggi": naik,
        "turun_tertinggi": turun
    })

@app.route("/api/prediksi")
def api_prediksi():
    nama = request.args.get("nama", "")
    hari = min(max(int(request.args.get("hari", 7) or 7), 1), 14)

    seri = HARGA_PER_NAMA.get(nama)
    if not seri:
        return jsonify({"error": "Komoditas tidak ditemukan."}), 404
    if len(seri) < MIN_TITIK_SARIMA:
        return jsonify(
            {"error": f"Riwayat harga komoditas ini belum cukup untuk SARIMA (minimal {MIN_TITIK_SARIMA} titik)."}
        ), 422

    try:
        hasil = prediksi_sarima(seri, jumlah_hari=hari)
    except Exception as e:
        return jsonify({"error": f"Gagal melatih model SARIMA: {e}"}), 500

    hasil["nama"] = nama
    hasil["satuan"] = SATUAN_PER_NAMA.get(nama, "Kg")
    return jsonify(hasil)


@app.route("/api/cron/update-harian", methods=["GET"])
def cron_update_harian():
    cron_secret = os.environ.get("CRON_SECRET", "")

    if not cron_secret:
        return jsonify({
            "error": "CRON_SECRET belum dikonfigurasi."
        }), 500

    authorization = request.headers.get("Authorization", "")

    if authorization != f"Bearer {cron_secret}":
        return jsonify({
            "error": "Unauthorized."
        }), 401

    try:
        berhasil = _update_harga_harian_otomatis()

        if not berhasil:
            return jsonify({
                "success": False,
                "message": "Pembaruan harga PIHPS gagal."
            }), 500

        return jsonify({
            "success": True,
            "message": "Pembaruan harga PIHPS berhasil."
        }), 200

    except Exception as e:
        print(f"[cron] Kesalahan pembaruan harga: {e}")
        return jsonify({
            "success": False,
            "message": "Terjadi kesalahan saat memperbarui harga."
        }), 500


if __name__ == "__main__":
    # debug diambil dari env var FLASK_DEBUG, default MATI. Ini biar pas
    # deploy ke produksi (lewat Gunicorn) gak ada resiko ke-on gak sengaja
    # -- debug=True JANGAN PERNAH dipakai di server publik (bisa bocorin
    # source code lewat halaman error).
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    port = int(os.environ.get("PORT", 5000))

    # use_reloader=False: SENGAJA dimatikan. Reloader Flask default bakal
    # nge-restart & re-import app.py dua kali (proses "monitor" + proses
    # "child" yang beneran serve request) -- dan karena sekarang ada
    # perhitungan berat (ringkasan SARIMA buat semua komoditas) di level
    # modul, itu artinya dihitung 2x, dobelin waktu tunggu startup jadi
    # ~2 menit. Konsekuensinya: kalau ngedit kode pas development, perlu
    # stop (CTRL+C) & jalanin ulang manual "python app.py", gak auto-restart.
    #
    # CATATAN: blok ini cuma kepake kalau app dijalanin langsung
    # ("python app.py"), yaitu buat development lokal. Pas di-deploy ke
    # produksi, dijalanin lewat Gunicorn ("gunicorn app:app ..."), jadi
    # blok if __name__ == "__main__" ini gak pernah kesentuh sama sekali
    # -- Gunicorn yang atur host/port/worker-nya (lihat Procfile).
    app.run(host="0.0.0.0", port=port, debug=debug_mode, use_reloader=False)