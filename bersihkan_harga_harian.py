"""
bersihkan_harga_harian.py
------------------------------------------------------------------
Sekali-jalan: buang entry grup lama (peninggalan import Excel, kode
Romawi -- I, II, III, ...) yang sudah gak pernah diupdate lagi sejak
pindah ke PIHPS (update_pihps.py cuma proses level==2 / kode angka).

Entry-entry ini bikin dropdown "Prediksi" punya nama komoditas
duplikat/basi (mis. "Beras" mentok 31 Agustus, padahal "Beras Kualitas
Bawah I" dst terus update). Juga rapikan nama yang kepeleset ada spasi
di ujung (mis. "Cabai Merah Keriting " != "Cabai Merah Keriting").

Cara jalanin:
    python bersihkan_harga_harian.py
"""

import json
import re
from pathlib import Path

JSON_FILE = Path("data/harga_harian.json")
ROMAWI = re.compile(r"^[IVXLCDM]+$")


def main():
    data = json.loads(JSON_FILE.read_text(encoding="utf-8"))
    print(f"Data awal: {len(data)} record")

    # 1. Rapikan nama yang ada spasi nyangkut
    for item in data:
        item["nama"] = str(item["nama"]).strip()

    # 2. Buang entry grup lama (kode Romawi -- gak pernah diupdate PIHPS)
    dibuang = [d for d in data if ROMAWI.match(str(d["kode"]).strip())]
    nama_dibuang = sorted({d["nama"] for d in dibuang})
    data = [d for d in data if not ROMAWI.match(str(d["kode"]).strip())]

    print(f"Dibuang  : {len(dibuang)} record, komoditas: {nama_dibuang}")
    print(f"Sisa     : {len(data)} record")

    data.sort(key=lambda x: (x.get("tanggal", ""), x.get("grup", ""), x.get("nama", "")))

    JSON_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=None), encoding="utf-8"
    )
    print(f"Ditulis ke {JSON_FILE}")


if __name__ == "__main__":
    main()