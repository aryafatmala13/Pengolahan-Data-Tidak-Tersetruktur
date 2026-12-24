"""Penghubung halaman web ke REST API (FastAPI)."""
import os
from pathlib import Path

import requests

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

ALAMAT = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")
KUNCI = os.environ.get("API_KEY", "")


class GalatAPI(Exception):
    """Pesan kesalahan yang siap ditampilkan ke pengguna."""


def _minta(metode: str, jalur: str, **kw):
    if KUNCI:
        kw["headers"] = {"X-API-Key": KUNCI}
    try:
        r = requests.request(metode, ALAMAT + jalur, timeout=60, **kw)
    except requests.RequestException:
        raise GalatAPI("Server API tidak terhubung. Jalankan dulu: uvicorn app.main:app")
    try:
        isi = r.json()
    except ValueError:
        isi = None
    if not r.ok:
        detail = isi.get("detail") if isinstance(isi, dict) else None
        raise GalatAPI(detail if isinstance(detail, str) else f"Kesalahan server ({r.status_code}).")
    return isi


def status():
    return _minta("GET", "/health")


def daftar_warga():
    return _minta("GET", "/warga")


def harga():
    return _minta("GET", "/harga")


def klasifikasi(id_warga, berat_kg, nama_berkas, isi_berkas, tipe):
    return _minta("POST", "/predict", data={"id_warga": id_warga, "berat_kg": berat_kg},
                  files={"file": (nama_berkas, isi_berkas, tipe)})


def koreksi(id_setoran, kelas_benar):
    return _minta("PATCH", f"/setoran/{id_setoran}/koreksi", json={"kelas_benar": kelas_benar})


def setoran(limit=50):
    return _minta("GET", "/setoran", params={"limit": limit})


def riwayat_warga(id_warga):
    return _minta("GET", f"/warga/{id_warga}/riwayat")


def statistik():
    return _minta("GET", "/statistik")
