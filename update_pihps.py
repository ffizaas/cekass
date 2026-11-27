import requests
import json
import os
import storage
from datetime import datetime, timedelta

from satuan import tentukan_satuan

# ============================================================
# KONFIGURASI
# ============================================================

JSON_FILE = "data/harga_harian.json"

URL = (
    "https://www.bi.go.id/hargapangan/"
    "Website/TabelHarga/GetGridDataDaerah"
)

PROVINCE_ID = 12       # Jawa Barat
REGENCY_ID = 29        # Kota Tasikmalaya
PRICE_TYPE_ID = 1
TIPE_LAPORAN = 1

COMCAT_ID = (
    "cat_1,com_1,com_2,com_3,com_4,com_5,com_6,"
    "cat_2,com_7,cat_10,com_20,com_21,cat_9,com_17,"
    "com_18,com_19,com_16,com_15,cat_8,com_14,com_13,"
    "cat_7,com_12,cat_6,com_11,cat_5,com_10,cat_4,"
    "cat_3,com_8,com_9"
)


# ============================================================
# PEMETAAN NAMA KOMODITAS
# ============================================================

PEMETAAN_NAMA = {
    # Nama dari PIHPS             : Nama yang digunakan aplikasi
    "Telur Ayam Ras Segar": "Telur Ayam",
}


def normalisasi_nama(nama):
    """
    Menyesuaikan nama komoditas dari PIHPS
    dengan nama komoditas yang sudah digunakan
    oleh aplikasi.
    """

    if nama is None:
        return ""

    nama = str(nama).strip()

    return PEMETAAN_NAMA.get(nama, nama)



# ============================================================
# BACA DATA LAMA
# ============================================================

def load_data():

    if os.environ.get("VERCEL") == "1":
        try:
            isi = storage.download_file("harga/harga_harian.json")
            data = json.loads(isi.decode("utf-8"))
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                print("File harga harian belum tersedia di Supabase.")
                return []
            raise

    else:
        if not os.path.exists(JSON_FILE):
            print(f"File tidak ditemukan: {JSON_FILE}")
            return []

        with open(JSON_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

    if not isinstance(data, list):
        raise ValueError("Format JSON harus berupa list/array.")

    return data


# ============================================================
# SIMPAN DATA
# ============================================================

def save_data(data):

    isi = json.dumps(
        data,
        ensure_ascii=False,
        indent=2
    ).encode("utf-8")

    if os.environ.get("VERCEL") == "1":
        storage.upload_file(
            "harga/harga_harian.json",
            isi,
            "application/json"
        )
        print("\nData harga berhasil disimpan ke Supabase Storage.")

    else:
        with open(JSON_FILE, "w", encoding="utf-8") as f:
            f.write(isi.decode("utf-8"))

        print("\nFile berhasil disimpan:")
        print(os.path.abspath(JSON_FILE))


# ============================================================
# AMBIL DATA PIHPS
# ============================================================

def get_pihps(start_date, end_date):

    params = {
        "price_type_id": PRICE_TYPE_ID,
        "comcat_id": COMCAT_ID,
        "province_id": PROVINCE_ID,
        "regency_id": REGENCY_ID,
        "market_id": "",
        "tipe_laporan": TIPE_LAPORAN,
        "start_date": start_date,
        "end_date": end_date
    }

    print("\nMengambil data PIHPS...")
    print(f"Periode: {start_date} s/d {end_date}")

    response = requests.get(
        URL,
        params=params,
        timeout=60
    )

    print("Status:", response.status_code)

    response.raise_for_status()

    result = response.json()

    data = result.get("data", [])

    print(f"Jumlah baris PIHPS: {len(data)}")

    return data


# ============================================================
# KONVERSI HARGA
# ============================================================

def convert_price(value):

    if value is None:
        return None

    value = str(value).strip()

    if value == "" or value == "-":
        return None

    try:
        return int(value.replace(",", ""))
    except ValueError:
        return None


# ============================================================
# KONVERSI TANGGAL
# ============================================================

def convert_date(date_string):

    try:

        date_obj = datetime.strptime(
            date_string,
            "%d/%m/%Y"
        )

        return date_obj.strftime("%Y-%m-%d")

    except ValueError:

        return None


# ============================================================
# PROSES DATA PIHPS
# LEVEL 2 SAJA
# ============================================================

def process_pihps_data(pihps_data):

    hasil = []

    # Menyimpan grup dari level 1
    current_grup = None

    for row in pihps_data:

        level = row.get("level")
        no = row.get("no")
        name = row.get("name")

        # ----------------------------------------------------
        # LEVEL 1
        # Tidak dimasukkan ke dataset.
        # Hanya digunakan untuk mengetahui grup.
        # ----------------------------------------------------

        if level == 1:

            current_grup = name

            continue

        # ----------------------------------------------------
        # LEVEL 2 SAJA
        # ----------------------------------------------------

        if level != 2:
            continue

        # ----------------------------------------------------
        # NORMALISASI NAMA
        # ----------------------------------------------------

        nama_asli = str(name).strip()
        nama = normalisasi_nama(nama_asli)

        # Tampilkan jika nama mengalami perubahan
        if nama_asli != nama:

            print(
                f"  Pemetaan nama: "
                f"'{nama_asli}' -> '{nama}'"
            )

        # ----------------------------------------------------
        # Ambil setiap kolom tanggal
        # ----------------------------------------------------

        for kolom, nilai in row.items():

            # Field metadata dilewati
            if kolom in ["no", "name", "level"]:
                continue

            # Kolom harus berupa tanggal DD/MM/YYYY
            tanggal = convert_date(kolom)

            if tanggal is None:
                continue

            # Konversi harga
            harga = convert_price(nilai)

            # Kalau "-"
            if harga is None:
                continue

            hasil.append({
                "kode": str(no),
                "grup": current_grup,
                "nama": nama,
                "tanggal": tanggal,
                "harga": harga,
                "satuan": tentukan_satuan(nama)
            })

    return hasil


# ============================================================
# UPDATE DATA LAMA
# ============================================================

def update_data(data_lama, data_baru):

    # --------------------------------------------------------
    # Index data lama
    # --------------------------------------------------------

    index = {}

    for item in data_lama:

        key = (
            item.get("grup"),
            item.get("nama"),
            item.get("tanggal")
        )

        index[key] = item

    jumlah_baru = 0
    jumlah_update = 0

    # --------------------------------------------------------
    # Masukkan data dari PIHPS
    # --------------------------------------------------------

    for item in data_baru:

        key = (
            item["grup"],
            item["nama"],
            item["tanggal"]
        )

        # ----------------------------------------------------
        # Kalau sudah ada -> update harga
        # ----------------------------------------------------

        if key in index:

            harga_lama = index[key].get("harga")
            harga_baru = item["harga"]

            if harga_lama != harga_baru:

                index[key]["harga"] = harga_baru

                jumlah_update += 1

            # Backfill satuan kalau record lama belum punya (mis. belum
            # sempat dimigrasi), atau refresh kalau pemetaannya berubah.
            index[key]["satuan"] = item.get("satuan")

        # ----------------------------------------------------
        # Kalau belum ada -> tambahkan
        # ----------------------------------------------------

        else:

            index[key] = item

            jumlah_baru += 1

    return list(index.values()), jumlah_baru, jumlah_update


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 60)
    print("UPDATE DATA HARGA PIHPS")
    print("KOTA TASIKMALAYA - LEVEL 2 SAJA")
    print("=" * 60)

    # --------------------------------------------------------
    # 1. Baca data lama
    # --------------------------------------------------------

    data_lama = load_data()

    print(f"\nData lama: {len(data_lama)} record")

    if not data_lama:
        print("Data lama kosong.")
        return

    # --------------------------------------------------------
    # 2. Cari tanggal terakhir
    # --------------------------------------------------------

    tanggal_list = []

    for item in data_lama:

        tanggal = item.get("tanggal")

        if tanggal:

            try:

                tanggal_obj = datetime.strptime(
                    tanggal,
                    "%Y-%m-%d"
                ).date()

                tanggal_list.append(tanggal_obj)

            except ValueError:
                pass

    if not tanggal_list:

        print("Tidak menemukan tanggal pada data lama.")
        return

    tanggal_terakhir = max(tanggal_list)

    # --------------------------------------------------------
    # 3. Ambil 7 hari sebelumnya untuk mengantisipasi revisi
    # --------------------------------------------------------

    tanggal_mulai = tanggal_terakhir - timedelta(days=7)

    tanggal_sekarang = datetime.now().date()

    print(f"Tanggal terakhir : {tanggal_terakhir}")
    print(f"Mulai update     : {tanggal_mulai}")
    print(f"Sampai           : {tanggal_sekarang}")

    # --------------------------------------------------------
    # 4. Ambil data PIHPS
    # --------------------------------------------------------

    pihps_data = get_pihps(
        tanggal_mulai.strftime("%Y-%m-%d"),
        tanggal_sekarang.strftime("%Y-%m-%d")
    )

    if not pihps_data:

        print("\nTidak ada data dari PIHPS.")
        return

    # --------------------------------------------------------
    # 5. Proses LEVEL 2
    # --------------------------------------------------------

    data_baru = process_pihps_data(
        pihps_data
    )

    print(
        f"Data level 2 hasil proses: "
        f"{len(data_baru)} record"
    )

    if not data_baru:

        print("\nTidak ada data level 2 yang berhasil diproses.")
        return

    # --------------------------------------------------------
    # 6. Update data lama
    # --------------------------------------------------------

    data_final, jumlah_baru, jumlah_update = update_data(
        data_lama,
        data_baru
    )

    # --------------------------------------------------------
    # 7. Urutkan berdasarkan tanggal dan nama
    # --------------------------------------------------------

    data_final.sort(
        key=lambda x: (
            x.get("tanggal", ""),
            x.get("grup", ""),
            x.get("nama", "")
        )
    )

    # --------------------------------------------------------
    # 8. Simpan
    # --------------------------------------------------------

    save_data(data_final)

    # --------------------------------------------------------
    # 9. Statistik
    # --------------------------------------------------------

    print("\n" + "=" * 60)
    print("UPDATE SELESAI")
    print("=" * 60)

    print(f"Data sebelum update : {len(data_lama)}")
    print(f"Data baru           : {jumlah_baru}")
    print(f"Data diperbarui     : {jumlah_update}")
    print(f"Data setelah update : {len(data_final)}")

    print("=" * 60)


if __name__ == "__main__":
    main()