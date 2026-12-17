"""Endpoint REST API."""
from __future__ import annotations

import hmac
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel

from . import db as dbm
from .config import settings
from .services import (KELAS, baca_gambar, buat_dokumen_setoran, serialisasi,
                       simpan_foto, terapkan_koreksi)

router = APIRouter()
TIPE_DIIZINKAN = {"image/jpeg", "image/png", "image/webp"}
MAKS_BERAT_KG = 500


def cek_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Bila API_KEY diset, endpoint yang mengubah data wajib menyertakan header X-API-Key."""
    if settings.API_KEY and not hmac.compare_digest(x_api_key or "", settings.API_KEY):
        raise HTTPException(401, "API key tidak valid.")


class Koreksi(BaseModel):
    kelas_benar: str


@router.get("/health")
def health(request: Request):
    try:
        dbm.get_db().command("ping")
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    c = request.app.state.classifier
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "mode_model": c.mode,
            "kelas": c.labels, "api_key_required": bool(settings.API_KEY),
            "maks_upload_mb": settings.MAX_UPLOAD_MB, "ambang_confidence": settings.CONF_THRESHOLD}


@router.get("/warga")
def daftar_warga():
    return [{"id_warga": w["id_warga"], "nama": w["nama"], "banjar": w.get("banjar")}
            for w in dbm.get_db().warga.find({}, {"_id": 0}).sort("id_warga", 1)]


@router.get("/harga")
def daftar_harga():
    h = dbm.ambil_harga(dbm.get_db())
    return [{"kelas": k, "harga_per_kg": h[k]} for k in KELAS]


@router.post("/predict", status_code=201, dependencies=[Depends(cek_api_key)])
def predict(request: Request, id_warga: str = Form(...), berat_kg: float = Form(...),
            file: UploadFile = File(...)):
    """Unggah foto -> klasifikasi -> simpan setoran -> kembalikan hasil."""
    db = dbm.get_db()
    if not (0 < berat_kg <= MAKS_BERAT_KG):
        raise HTTPException(400, f"Berat harus lebih dari 0 dan maksimal {MAKS_BERAT_KG} kg.")
    if db.warga.find_one({"id_warga": id_warga}, {"_id": 1}) is None:
        raise HTTPException(404, "Warga tidak ditemukan.")
    if file.content_type not in TIPE_DIIZINKAN:
        raise HTTPException(415, "Tipe file harus JPEG, PNG, atau WEBP.")
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"Ukuran file melebihi {settings.MAX_UPLOAD_MB:g} MB.")
    try:
        img = baca_gambar(data)
    except ValueError as e:
        raise HTTPException(400, str(e))

    c = request.app.state.classifier
    kelas, conf, probs = c.predict(img)
    doc = buat_dokumen_setoran(
        id_warga=id_warga, foto=simpan_foto(img, settings.UPLOAD_DIR), kelas=kelas, confidence=conf,
        probabilitas=probs, berat_kg=berat_kg, harga=dbm.ambil_harga(db),
        waktu=datetime.now(timezone.utc), mode_model=c.mode)
    doc["_id"] = db.setoran.insert_one(doc).inserted_id
    return serialisasi(doc)


@router.get("/setoran")
def daftar_setoran(id_warga: str | None = None, limit: int = Query(50, ge=1, le=200),
                   skip: int = Query(0, ge=0)):
    db = dbm.get_db()
    q = {"id_warga": id_warga} if id_warga else {}
    items = db.setoran.find(q).sort("waktu", -1).skip(skip).limit(limit)
    return {"total": db.setoran.count_documents(q), "items": [serialisasi(d) for d in items]}


@router.get("/warga/{id_warga}/riwayat")
def riwayat_warga(id_warga: str, limit: int = Query(50, ge=1, le=200)):
    db = dbm.get_db()
    w = db.warga.find_one({"id_warga": id_warga}, {"_id": 0})
    if not w:
        raise HTTPException(404, "Warga tidak ditemukan.")
    ringkas = next(iter(db.setoran.aggregate([
        {"$match": {"id_warga": id_warga}},
        {"$group": {"_id": None, "berat": {"$sum": "$berat_kg"}, "nilai": {"$sum": "$nilai_estimasi"},
                    "setoran": {"$sum": 1}}}])), None) or {"berat": 0, "nilai": 0, "setoran": 0}
    items = db.setoran.find({"id_warga": id_warga}).sort("waktu", -1).limit(limit)
    return {"warga": w, "total_berat": round(ringkas["berat"], 2), "total_nilai": int(ringkas["nilai"]),
            "total_setoran": ringkas["setoran"], "items": [serialisasi(d) for d in items]}


@router.patch("/setoran/{id_setoran}/koreksi", dependencies=[Depends(cek_api_key)])
def koreksi_label(id_setoran: str, body: Koreksi):
    """Petugas mengoreksi (atau mengonfirmasi) kelas hasil prediksi."""
    db = dbm.get_db()
    if not ObjectId.is_valid(id_setoran):
        raise HTTPException(400, "ID setoran tidak valid.")
    doc = db.setoran.find_one({"_id": ObjectId(id_setoran)})
    if not doc:
        raise HTTPException(404, "Setoran tidak ditemukan.")
    try:
        perubahan = terapkan_koreksi(doc["berat_kg"], body.kelas_benar, dbm.ambil_harga(db))
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.setoran.update_one({"_id": doc["_id"]}, {"$set": perubahan})
    doc.update(perubahan)
    return serialisasi(doc)


@router.get("/statistik")
def statistik():
    return dbm.hitung_statistik(dbm.get_db())
