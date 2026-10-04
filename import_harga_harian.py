"""
Import Data Harga Pasar Harian (buat fitur Prediksi)
------------------------------------------------------
Cara jalanin:
    python import_harga_harian.py

Baca data/Tabel_Harga_Berdasarkan_Daerah.xlsx (harga pasar harian riil,
hari kerja, per komoditas) lalu tulis ulang data/harga_harian.json.
Hasil JSON ini yang dibaca app.py -- xlsx-nya sendiri gak dibuka lagi
pas server jalan (biar startup cepat).

Aturan pembacaan file sumber:
  - Baris 1  : header. Kolom A = "No", kolom B = "Komoditas (Rp)",
               kolom C dst = tanggal (format "dd/ mm/ yyyy" dengan spasi).
  - Kolom A angka Romawi (I, II, ...) = baris KELOMPOK -- dilewati
    sebagai komoditas (cuma dipakai buat nandain grup buat baris item
    di bawahnya). Sumber harga sekarang murni dari PIHPS (update_pihps.py)
    yang cuma pernah nyentuh baris level 2 (kode angka), jadi baris
    KELOMPOK ini gak akan pernah keupdate lagi kalau tetap diimpor
    sebagai komoditas sendiri -- datanya bakal basi/stuck.
  - Kolom A angka biasa (1, 2, ...) = baris ITEM, mewarisi grup dari
    baris kelompok terakhir yang dilihat.
  - PENTING: file sumber ini salah mendeklarasikan dimensi sheet-nya
    (metadata bilang cuma sampai kolom C, padahal datanya sampai kolom
    FS / baris 32). openpyxl baca semua sel apa adanya jadi gak
    kepengaruh masalah itu (beda dari SheetJS/Node.js yang percaya
    metadata dimensi) -- tapi tetap dicek di sini biar aman.
"""

import json
import re
from pathlib import Path
from openpyxl import load_workbook

from satuan import tentukan_satuan

DATA_DIR = Path(__file__).parent / "data"
SUMBER_XLSX = DATA_DIR / "Tabel_Harga_Berdasarkan_Daerah.xlsx"
TUJUAN_JSON = DATA_DIR / "harga_harian.json"

ROMAWI = re.compile(r"^[IVXLCDM]+$")


def parse_tanggal(raw):
    # "01/ 01/ 2026" -> "2026-01-01"
    bersih = re.sub(r"\s+", "", str(raw))
    dd, mm, yyyy = bersih.split("/")
    return f"{yyyy}-{mm.zfill(2)}-{dd.zfill(2)}"


def parse_harga(raw):
    bersih = re.sub(r"[.,]", "", str(raw))
    return int(bersih)


def baca_harga_dari_excel(path_xlsx):
    """Baca file Excel sumber dan kembalikan list titik harga (dict).

    Dipakai baik oleh CLI (main() di bawah) maupun langsung oleh app.py
    saat startup, jadi logic pembacaannya cuma ada di satu tempat.
    """
    wb = load_workbook(path_xlsx, data_only=True)
    ws = wb.active

    header = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    kolom_tanggal = [
        (c, parse_tanggal(header[c - 1]))
        for c in range(3, ws.max_column + 1)
        if header[c - 1]
    ]

    hasil = []
    grup_saat_ini = None

    for r in range(2, ws.max_row + 1):
        kode_asli = ws.cell(row=r, column=1).value
        nama = ws.cell(row=r, column=2).value
        if not nama:
            continue

        is_grup = bool(ROMAWI.match(str(kode_asli or "").strip()))
        if is_grup:
            grup_saat_ini = str(nama).strip()
            # Baris KELOMPOK cuma buat nandain grup, bukan komoditas
            # sendiri -- lewati, jangan diimpor (lihat catatan di atas).
            continue

        for kolom, tanggal in kolom_tanggal:
            nilai = ws.cell(row=r, column=kolom).value
            if nilai in (None, ""):
                continue
            nama_bersih = str(nama).strip()
            hasil.append(
                {
                    "kode": str(kode_asli),
                    "grup": grup_saat_ini or nama_bersih,
                    "nama": nama_bersih,
                    "tanggal": tanggal,
                    "harga": parse_harga(nilai),
                    "satuan": tentukan_satuan(nama_bersih),
                }
            )

    return hasil


def main():
    hasil = baca_harga_dari_excel(SUMBER_XLSX)

    TUJUAN_JSON.write_text(
        json.dumps(hasil, ensure_ascii=False, indent=None), encoding="utf-8"
    )

    nama_unik = sorted({h["nama"] for h in hasil})
    kolom_tanggal_unik = sorted({h["tanggal"] for h in hasil})
    print("Import harga pasar harian selesai.")
    print(f"  Komoditas   : {len(nama_unik)}")
    print(f"  Titik harga : {len(hasil)}")
    print(f"  Rentang tgl : {kolom_tanggal_unik[0]} s.d. {kolom_tanggal_unik[-1]}")
    print(f"  Ditulis ke  : {TUJUAN_JSON}")


if __name__ == "__main__":
    main()