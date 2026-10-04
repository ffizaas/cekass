"""
Import Data Batas Kewajaran Harga (buat fitur Cek Kewajaran & Referensi Harga)
------------------------------------------------------------------------------
Cara jalanin:
    python import_master_data.py

Baca data/RH_KABU__SUSENAS_MARET_.xlsx (batas MIN/MAX harga per komoditas
hasil rentang harga kabupaten Susenas) lalu tulis ulang data/master_data.json.
Hasil JSON ini yang dibaca app.py -- xlsx-nya sendiri gak dibuka lagi pas
server jalan (biar startup cepat), sama kayak pola import_harga_harian.py.

Kenapa perlu di-"bersihin" dulu (bukan tinggal dump apa adanya):
  - File sumbernya itu bukan tabel referensi yang udah rapi, tapi lebih
    mirip rekap mentah: satu KODE komoditas bisa muncul BERKALI-KALI kayak
    baris duplikat, sebagian isinya "#NULL!" (gak ada batas kewajaran
    tercatat), dan kadang satuan-nya rusak/kepotong (misal "……", "!!",
    "Bungkus (80" -- kelihatannya sisa dari sistem lama yang field-nya
    kepotong). Kalau di-dump mentah-mentah, banyak baris gak kepake atau
    malah bikin bentrok data.
  - Ada juga baris "header kelompok" kayak "PADI-PADIAN", "IKAN", "DAGING"
    dst -- ini BUKAN komoditas asli, cuma penanda kelompok di kuesioner,
    jadi gak punya satuan/batas harga (selalu #NULL!) dan harus dibuang.

Aturan pembersihan yang dipakai di sini:
  1. Baris dianggap "valid" kalau MIN dan MAX-nya angka asli (bukan
     "#NULL!"/kosong) DAN satuannya masih mengandung huruf (buang yang
     isinya cuma simbol kayak "……" atau "!!").
  2. Kalau satu KODE gak punya satu pun baris valid (kebanyakan ini
     header kelompok, atau memang komoditas yang di sumbernya belum ada
     batas kewajarannya) -- KODE itu dilewati, gak masuk ke hasil akhir.
  3. Kalau satu KODE punya lebih dari satu variasi (Nama, Satuan) yang
     valid (contoh: kesalahan input bikin satu kode kepake buat dua nama
     komoditas beda), dipilih pasangan (Nama, Satuan) yang paling sering
     muncul, baru MIN/MAX-nya diambil dari batas paling longgar (Min
     paling kecil, Max paling besar) di antara baris-baris yang cocok
     pasangan itu -- biar batas kewajarannya gak sengaja jadi lebih
     sempit dari yang seharusnya.
"""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from openpyxl import load_workbook

DATA_DIR = Path(__file__).parent / "data"
SUMBER_XLSX = DATA_DIR / "RH_KABU__SUSENAS_MARET_.xlsx"
TUJUAN_JSON = DATA_DIR / "master_data.json"

SUMBER_LABEL = "Susenas"


def _satuan_valid(satuan):
    # Satuan dianggap valid kalau mengandung minimal 1 huruf -- buang
    # sampah kayak "……", "!!", sel kosong, dst.
    return isinstance(satuan, str) and re.search(r"[A-Za-z]", satuan) is not None


def _rapikan_satuan(satuan):
    satuan = satuan.strip()
    # Cuma rapiin kapitalisasi buat satuan satu-kata biasa (kg -> Kg).
    # Satuan yang punya angka/tanda kurung/dll (mis. "100 ml") dibiarin
    # apa adanya, gak coba ditebak-tebak.
    if satuan.isalpha() and satuan == satuan.lower():
        return satuan.capitalize()
    return satuan


def baca_master_data_dari_excel(path_xlsx):
    """Baca file Excel sumber dan kembalikan list komoditas (dict) yang
    udah dibersihin, siap dipakai app.py.

    Dipakai baik oleh CLI (main() di bawah) maupun langsung oleh app.py
    saat startup, jadi logic pembacaan & pembersihannya cuma ada di satu
    tempat (sama kayak pola baca_harga_dari_excel() di
    import_harga_harian.py).
    """
    wb = load_workbook(path_xlsx, data_only=True)
    ws = wb.active

    per_kode = defaultdict(list)
    for r in range(2, ws.max_row + 1):
        kode = ws.cell(row=r, column=4).value
        nama = ws.cell(row=r, column=5).value
        satuan = ws.cell(row=r, column=6).value
        mn = ws.cell(row=r, column=7).value
        mx = ws.cell(row=r, column=8).value
        if kode is None or nama is None:
            continue
        per_kode[kode].append((str(nama).strip(), satuan, mn, mx))

    hasil = []
    for kode, baris in sorted(per_kode.items()):
        valid = [
            (nama, satuan, mn, mx)
            for (nama, satuan, mn, mx) in baris
            if isinstance(mn, (int, float)) and isinstance(mx, (int, float)) and _satuan_valid(satuan)
        ]
        if not valid:
            continue  # header kelompok atau komoditas tanpa batas kewajaran tercatat

        pasangan_terbanyak = Counter((nama, satuan) for (nama, satuan, mn, mx) in valid)
        nama_final, satuan_final = pasangan_terbanyak.most_common(1)[0][0]
        cocok = [(mn, mx) for (nama, satuan, mn, mx) in valid if nama == nama_final and satuan == satuan_final]

        satuan_final = _rapikan_satuan(satuan_final)
        min_final = float(min(mn for mn, mx in cocok))
        max_final = float(max(mx for mn, mx in cocok))

        hasil.append(
            {
                "Sumber": SUMBER_LABEL,
                "Kode": int(kode),
                "Nama": nama_final,
                "Satuan": satuan_final,
                "Min": min_final,
                "Max": max_final,
                "Label": f"{SUMBER_LABEL} - {nama_final} ({satuan_final})",
            }
        )

    return hasil


def main():
    hasil = baca_master_data_dari_excel(SUMBER_XLSX)

    TUJUAN_JSON.write_text(
        json.dumps(hasil, ensure_ascii=False, indent=None), encoding="utf-8"
    )

    print("Import master data (batas kewajaran) selesai.")
    print(f"  Komoditas ditulis : {len(hasil)}")
    print(f"  Ditulis ke        : {TUJUAN_JSON}")


if __name__ == "__main__":
    main()