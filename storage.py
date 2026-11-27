import os
from dotenv import load_dotenv
import requests
from urllib.parse import quote

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY", "")
SUPABASE_BUCKET = "cekas-data"


def _headers():
    if not SUPABASE_URL or not SUPABASE_SECRET_KEY:
        raise RuntimeError(
            "SUPABASE_URL atau SUPABASE_SECRET_KEY belum dikonfigurasi."
        )

    return {
        "apikey": SUPABASE_SECRET_KEY,
        "Authorization": f"Bearer {SUPABASE_SECRET_KEY}",
    }


def _object_url(path):
    safe_path = quote(path.lstrip("/"), safe="/")
    return (
        f"{SUPABASE_URL}/storage/v1/object/"
        f"{SUPABASE_BUCKET}/{safe_path}"
    )


def upload_file(path, content, content_type="application/octet-stream"):
    headers = _headers()
    headers["Content-Type"] = content_type
    headers["x-upsert"] = "true"

    response = requests.post(
        _object_url(path),
        headers=headers,
        data=content,
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def download_file(path):
    response = requests.get(
        _object_url(path),
        headers=_headers(),
        timeout=60,
    )
    response.raise_for_status()
    return response.content


def delete_file(path):
    response = requests.delete(
        _object_url(path),
        headers=_headers(),
        timeout=60,
    )
    response.raise_for_status()
    return True


def list_files(folder=""):
    response = requests.post(
        f"{SUPABASE_URL}/storage/v1/object/list/{SUPABASE_BUCKET}",
        headers={
            **_headers(),
            "Content-Type": "application/json",
        },
        json={
            "prefix": folder.strip("/"),
            "limit": 100,
            "offset": 0,
            "sortBy": {"column": "name", "order": "asc"},
        },
        timeout=60,
    )
    response.raise_for_status()
    return response.json()
