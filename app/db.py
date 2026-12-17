"""Koneksi MongoDB, indeks, dan pipeline agregasi.

Koleksi:
  setoran       : satu dokumen per setoran (hasil prediksi + berat + nilai)
  warga         : data warga (DUMMY / anonim)
  harga_sampah  : harga per kg tiap kelas (bisa diedit)
  log_api       : log setiap request API (dihapus otomatis setelah 30 hari)
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from functools import lru_cache

from .config import settings
from .services import HARGA_DEFAULT, KELAS, ringkas_statistik

log = logging.getLogger("bank_sampah.db")


@lru_cache(maxsize=1)
def get_client():
    uri = settings.MONGO_URI
    if uri.startswith("mongomock"):  # hanya untuk pengujian otomatis
        import mongomock
        return mongomock.MongoClient(tz_aware=True)
    from pymongo import MongoClient
    return MongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=5000)


def get_db():
    return get_client()[settings.DB_NAME]


def siapkan_db(db) -> None:
    """Dipanggil saat server start: buat indeks dan isi harga default bila kosong."""
    db.setoran.create_index([("id_warga", 1), ("waktu", -1)])
    db.setoran.create_index([("bulan", 1), ("kelas_final", 1)])
    db.warga.create_index("id_warga", unique=True)
    db.harga_sampah.create_index("kelas", unique=True)
    try:
        db.log_api.create_index("waktu", expireAfterSeconds=30 * 24 * 3600)
    except Exception as e:  # noqa: BLE001
        log.warning("Indeks TTL log_api tidak dibuat: %s", e)
    if db.harga_sampah.count_documents({}) == 0:
        db.harga_sampah.insert_many([{"kelas": k, "harga_per_kg": HARGA_DEFAULT[k]} for k in KELAS])


def ambil_harga(db) -> dict:
    harga = {d["kelas"]: d["harga_per_kg"] for d in db.harga_sampah.find({}, {"_id": 0})}
    return {k: harga.get(k, HARGA_DEFAULT[k]) for k in KELAS}


def catat_log(db, entri: dict) -> None:
    """Logging tidak boleh menggagalkan request, jadi semua error ditelan."""
    try:
        entri["waktu"] = datetime.now(timezone.utc)
        db.log_api.insert_one(entri)
    except Exception as e:  # noqa: BLE001
        log.warning("Gagal menulis log_api: %s", e)


# ------------------------------------------------------------------ pipeline agregasi
def pipeline_komposisi() -> list[dict]:
    """Total berat, jumlah, dan nilai per bulan per kelas (memakai kelas setelah koreksi)."""
    return [
        {"$group": {"_id": {"bulan": "$bulan", "kelas": "$kelas_final"},
                    "berat": {"$sum": "$berat_kg"},
                    "jumlah": {"$sum": 1},
                    "nilai": {"$sum": "$nilai_estimasi"}}},
        {"$sort": {"_id.bulan": 1, "_id.kelas": 1}},
    ]


def pipeline_top_warga(limit: int = 5) -> list[dict]:
    return [
        {"$group": {"_id": "$id_warga",
                    "berat": {"$sum": "$berat_kg"},
                    "nilai": {"$sum": "$nilai_estimasi"},
                    "setoran": {"$sum": 1}}},
        {"$sort": {"berat": -1}},
        {"$limit": limit},
    ]


def pipeline_kualitas_model(ambang_conf: float) -> list[dict]:
    """Indikator kesehatan model. `kelas_koreksi` selalu disimpan (None bila belum diperiksa)."""
    diperiksa = {"$ne": ["$kelas_koreksi", None]}
    salah = {"$and": [diperiksa, {"$ne": ["$kelas_koreksi", "$kelas"]}]}
    return [{"$group": {
        "_id": None,
        "total": {"$sum": 1},
        "rata_conf": {"$avg": "$confidence"},
        "ragu": {"$sum": {"$cond": [{"$lt": ["$confidence", ambang_conf]}, 1, 0]}},
        "diperiksa": {"$sum": {"$cond": [diperiksa, 1, 0]}},
        "salah": {"$sum": {"$cond": [salah, 1, 0]}},
    }}]


def hitung_statistik(db) -> dict:
    komposisi = list(db.setoran.aggregate(pipeline_komposisi()))
    top = list(db.setoran.aggregate(pipeline_top_warga()))
    kualitas = next(iter(db.setoran.aggregate(pipeline_kualitas_model(settings.CONF_THRESHOLD))), None)
    nama = {w["id_warga"]: w["nama"] for w in db.warga.find({"id_warga": {"$in": [t["_id"] for t in top]}})}
    return ringkas_statistik(komposisi, top, kualitas, nama, settings.CONF_THRESHOLD, datetime.now(timezone.utc))
