"""Titik masuk aplikasi.  Jalankan:  uvicorn app.main:app --reload"""
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import db as dbm
from .config import settings
from .ml import Classifier
from .routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bank_sampah")


@asynccontextmanager
async def lifespan(app: FastAPI):
    dbm.siapkan_db(dbm.get_db())
    app.state.classifier = Classifier(settings.MODEL_PATH, settings.LABELS_PATH, settings.REQUIRE_MODEL)
    yield


app = FastAPI(title="API Bank Sampah Desa", version="1.0", lifespan=lifespan,
              description="Klasifikasi jenis sampah, pencatatan setoran, dan statistik untuk dashboard.")


@app.middleware("http")
async def middleware_log_dan_validasi(request: Request, call_next):
    """(1) Tolak upload yang jelas terlalu besar sebelum dibaca, (2) catat tiap request ke log_api."""
    mulai = time.perf_counter()
    rid = uuid.uuid4().hex[:8]
    path = request.url.path

    cl = request.headers.get("content-length")
    if request.method == "POST" and cl and cl.isdigit() and int(cl) > settings.max_upload_bytes + 1_000_000:
        response = JSONResponse({"detail": f"Ukuran request melebihi {settings.MAX_UPLOAD_MB:g} MB."}, status_code=413)
    else:
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001
            log.exception("Error tak tertangani [%s] %s %s", rid, request.method, path)
            response = JSONResponse({"detail": "Terjadi kesalahan pada server."}, status_code=500)

    durasi_ms = round((time.perf_counter() - mulai) * 1000, 1)
    response.headers["X-Request-ID"] = rid
    log.info("[%s] %s %s -> %s (%s ms)", rid, request.method, path, response.status_code, durasi_ms)
    if not path.startswith(("/static", "/uploads", "/favicon")):
        await run_in_threadpool(dbm.catat_log, dbm.get_db(), {
            "request_id": rid, "metode": request.method, "path": path,
            "status": response.status_code, "durasi_ms": durasi_ms,
            "ip": request.client.host if request.client else None})
    return response


app.include_router(router)

settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")
# Mount "/" harus PALING AKHIR agar tidak menimpa rute API
app.mount("/", StaticFiles(directory=str(Path(__file__).parent / "static"), html=True), name="web")
