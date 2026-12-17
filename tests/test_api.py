"""Tes integrasi API (FastAPI + MongoDB palsu).

Butuh:  pip install -r requirements-dev.txt     lalu:  pytest -v
"""
import io
import os
import random
from datetime import datetime, timezone

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("mongomock")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app import db as dbm  # noqa: E402
from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services import KELAS, buat_data_dummy  # noqa: E402


def _png(warna=(30, 140, 60)):
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), warna).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture()
def client():
    with TestClient(app) as c:  # menjalankan lifespan (indeks, harga default, classifier)
        db = dbm.get_db()
        for nama in ("setoran", "warga", "log_api"):
            db[nama].delete_many({})
        warga, setoran = buat_data_dummy(random.Random(7), datetime.now(timezone.utc), dbm.ambil_harga(db))
        db.warga.insert_many(warga)
        db.setoran.insert_many(setoran)
        yield c


def _kirim(c, id_warga="W001", berat="2.5", data=None, tipe="image/png", headers=None):
    return c.post("/predict", data={"id_warga": id_warga, "berat_kg": berat},
                  files={"file": ("foto.png", data if data is not None else _png(), tipe)}, headers=headers or {})


def test_health(client):
    j = client.get("/health").json()
    assert j["mode_model"] == "dummy" and j["kelas"] == KELAS


def test_daftar_warga_dan_harga(client):
    assert len(client.get("/warga").json()) == 12
    assert {h["kelas"] for h in client.get("/harga").json()} == set(KELAS)


def test_predict_sukses_tersimpan_dan_nilai_benar(client):
    r = _kirim(client)
    assert r.status_code == 201
    j = r.json()
    assert j["kelas"] in KELAS and 0 < j["confidence"] <= 1 and j["mode_model"] == "dummy"
    assert j["nilai_estimasi"] == round(2.5 * j["harga_per_kg"])
    assert dbm.get_db().setoran.count_documents({"_id": {"$exists": True}, "mode_model": "dummy"}) == 1
    assert client.get(f"/{j['foto']}").status_code == 200  # foto bisa diakses


@pytest.mark.parametrize("kwargs,kode", [
    ({"id_warga": "TIDAKADA"}, 404),
    ({"berat": "0"}, 400),
    ({"berat": "-3"}, 400),
    ({"berat": "9999"}, 400),
    ({"tipe": "image/gif"}, 415),
    ({"data": b"bukan gambar"}, 400),
])
def test_predict_validasi(client, kwargs, kode):
    assert _kirim(client, **kwargs).status_code == kode


def test_predict_file_terlalu_besar(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0.001)  # ~1 KB
    buf = io.BytesIO()  # gambar noise acak tidak terkompresi, jadi jauh di atas 1 KB
    Image.frombytes("RGB", (100, 100), os.urandom(30000)).save(buf, "PNG")
    assert _kirim(client, data=buf.getvalue()).status_code == 413


def test_api_key_wajib_bila_diset(client, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "rahasia")
    assert _kirim(client).status_code == 401
    assert _kirim(client, headers={"X-API-Key": "salah"}).status_code == 401
    assert _kirim(client, headers={"X-API-Key": "rahasia"}).status_code == 201
    assert client.get("/statistik").status_code == 200  # endpoint baca tetap terbuka


def test_setoran_filter_dan_paginasi(client):
    semua = client.get("/setoran?limit=5").json()
    assert len(semua["items"]) == 5 and semua["total"] > 100
    satu = client.get("/setoran?id_warga=W002&limit=200").json()
    assert satu["total"] > 0 and all(i["id_warga"] == "W002" for i in satu["items"])
    waktu = [i["waktu"] for i in semua["items"]]
    assert waktu == sorted(waktu, reverse=True)


def test_riwayat_warga(client):
    r = client.get("/warga/W001/riwayat").json()
    assert r["warga"]["id_warga"] == "W001" and r["total_setoran"] > 0
    assert client.get("/warga/XXX/riwayat").status_code == 404


def test_koreksi_label_mengubah_statistik(client):
    j = _kirim(client, berat="2").json()
    r = client.patch(f"/setoran/{j['id']}/koreksi", json={"kelas_benar": "logam"})
    assert r.status_code == 200
    assert r.json()["kelas_final"] == "logam" and r.json()["kelas"] == j["kelas"]
    assert r.json()["nilai_estimasi"] == 12000
    assert client.patch(f"/setoran/{j['id']}/koreksi", json={"kelas_benar": "kayu"}).status_code == 400
    assert client.patch("/setoran/bukan-id/koreksi", json={"kelas_benar": "logam"}).status_code == 400
    assert client.patch("/setoran/" + "a" * 24 + "/koreksi", json={"kelas_benar": "logam"}).status_code == 404


def test_statistik(client):
    st = client.get("/statistik").json()
    assert st["kelas"] == KELAS and len(st["per_bulan"]) >= 6
    assert st["bulan_terbaru"] == st["per_bulan"][-1]["bulan"]
    assert st["top_warga"] and st["top_warga"][0]["nama"].startswith("Warga Dummy")
    assert st["kualitas_model"]["total"] > 100 and st["rekomendasi"]


def test_middleware_mencatat_log(client):
    client.get("/health")
    log = dbm.get_db().log_api.find_one({"path": "/health"})
    assert log and log["status"] == 200 and "durasi_ms" in log
