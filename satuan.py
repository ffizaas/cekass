"""
satuan.py — Pemetaan satuan komoditas harga harian
------------------------------------------------------------------
PIHPS Bank Indonesia gak ngirim field satuan secara eksplisit di
respons API-nya (lihat test_pihps.py -- field yang ada cuma "no",
"name", "level", dan kolom-kolom tanggal). Berdasarkan situs PIHPS
sendiri, hampir semua komoditas pangan dilaporkan "per Kg", KECUALI
minyak goreng yang dilaporkan "per Liter".

Jadi satuan ditentukan manual di sini berdasarkan nama komoditas,
dipakai bareng oleh import_harga_harian.py (baca dari Excel) dan
update_pihps.py (baca dari PIHPS) biar konsisten -- satu tempat aja
buat nambah pengecualian kalau suatu saat ada komoditas baru yang
satuannya bukan Kg.
"""

KATA_KUNCI_LITER = ("minyak goreng",)


def tentukan_satuan(nama):
    nama_lower = str(nama).lower()
    if any(kata in nama_lower for kata in KATA_KUNCI_LITER):
        return "Liter"
    return "Kg"