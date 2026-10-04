"""
tambah_satuan.py — Backfill field "satuan" ke data lama
------------------------------------------------------------------
Sekali-jalan. update_pihps.py & import_harga_harian.py sekarang udah
nulis field "satuan" buat record BARU, tapi record LAMA di
data/harga_harian.json (yang ditulis sebelum patch ini) belum punya
field itu. Script ini nambahin "satuan" ke semua record lama
berdasarkan nama komoditasnya (lihat satuan.py).

Cara jalanin:
    python tambah_satuan.py
"""

import json
from pathlib import Path

from satuan import tentukan_satuan

JSON_FILE = Path("data/harga_harian.json")


def main():
    data = json.loads(JSON_FILE.read_text(encoding="utf-8"))
    print(f"Total record: {len(data)}")

    ditambah = 0
    for item in data:
        if not item.get("satuan"):
            item["satuan"] = tentukan_satuan(item["nama"])
            ditambah += 1

    print(f"Record yang ditambahin satuan: {ditambah}")

    JSON_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=None), encoding="utf-8"
    )
    print(f"Ditulis ke {JSON_FILE}")


if __name__ == "__main__":
    main()