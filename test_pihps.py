import requests
import json

URL = "https://www.bi.go.id/hargapangan/Website/TabelHarga/GetGridDataDaerah"

params = {
    "price_type_id": 1,
    "comcat_id": (
        "cat_1,com_1,com_2,com_3,com_4,com_5,com_6,"
        "cat_2,com_7,cat_10,com_20,com_21,cat_9,com_17,"
        "com_18,com_19,com_16,com_15,cat_8,com_14,com_13,"
        "cat_7,com_12,cat_6,com_11,cat_5,com_10,cat_4,"
        "cat_3,com_8,com_9"
    ),
    "province_id": 12,
    "regency_id": 29,
    "market_id": "",
    "tipe_laporan": 1,
    "start_date": "2026-09-01",
    "end_date": "2026-09-17"
}

response = requests.get(URL, params=params, timeout=60)

print("Status:", response.status_code)

result = response.json()

print("\nKEY RESPONSE:")
print(result.keys())

data = result.get("data", [])

print("\nJUMLAH DATA:", len(data))

if data:
    print("\nDATA PERTAMA:")
    print(json.dumps(data[0], indent=2, ensure_ascii=False))

    print("\nDATA KEDUA:")
    print(json.dumps(data[1], indent=2, ensure_ascii=False))

    print("\nFIELD:")
    print(data[0].keys())